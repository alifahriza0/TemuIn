"""Logika autentikasi TemuIn tanpa ketergantungan pada Pygame.

Fitur Phase 1.1:

* Login dengan hash PBKDF2-HMAC-SHA256 600.000 iterasi yang sama dengan
  akun lama.
* Registrasi dua tahap: data disimpan sementara di
  ``runtime/pending_registrations.json`` dan baru menjadi akun permanen
  setelah OTP email berhasil diverifikasi.
* Email enrollment untuk akun lama hanya dapat dilakukan setelah login
  berhasil; token sesi diverifikasi di lapisan layanan.
* Pembatasan percobaan login yang persisten per akun.
* Pemulihan password hanya melalui OTP ke email yang sudah terverifikasi.
* Status verifikasi KTM tetap ``UNVERIFIED`` setelah email terverifikasi;
  verifikasi KTM adalah pekerjaan Phase 2.

Modul ini tidak pernah menyimpan atau mencetak password/OTP dalam bentuk
teks asli. Penulisan ``akun.json``, pendaftaran sementara, dan state
keamanan dilakukan secara atomik.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
import time
import uuid
from dataclasses import dataclass, replace
from typing import Callable

from temuin_email import (
    EmailGagalTerkirim,
    KesalahanEmail,
    PengirimEmail,
    buat_pengirim_dari_env,
)
from temuin_otp import (
    TUJUAN_PEMULIHAN,
    TUJUAN_REGISTRASI,
    TUJUAN_VERIFIKASI_EMAIL,
    KesalahanOTP,
    PenyimpananOTP,
)
from temuin_storage import pastikan_folder, sekarang_iso
from temuin_validation import (
    normalisasi_email,
    normalisasi_telepon,
    validasi_email,
    validasi_nama,
    validasi_nim,
    validasi_password,
    validasi_registrasi,
    validasi_telepon,
)

ENCODING = "utf-8"
ITERASI_PASSWORD = 600_000
MAKS_GAGAL_LOGIN = 5
LAMA_KUNCI_LOGIN = 300  # detik
MASA_BERLAKU_PENDAFTARAN = 1800  # 30 menit
MASA_BERLAKU_SESI = 1800  # 30 menit

PESAN_KREDENSIAL = "NIM atau password salah."
PESAN_PEMULIHAN = (
    "Jika akun memiliki email terverifikasi, kode pemulihan telah dikirim."
)
PESAN_OTP_UMUM = "Kode OTP tidak valid atau sudah kedaluwarsa."
PESAN_PENDAFTARAN_KEDALUWARSA = (
    "Pendaftaran tidak ditemukan atau sudah kedaluwarsa. Silakan daftar ulang."
)

ROLE_VALID = {"user", "admin", "custodian"}
STATUS_KTM_BAWAAN = "UNVERIFIED"
STATUS_KTM_VALID = {"UNVERIFIED", "PENDING", "VERIFIED", "REJECTED"}

_SALT_DUMMY = "00112233445566778899aabbccddeeff"
_HASH_DUMMY = hashlib.pbkdf2_hmac(
    "sha256", b"temuin-dummy-password", bytes.fromhex(_SALT_DUMMY), ITERASI_PASSWORD
).hex()


class KesalahanAuth(Exception):
    """Kesalahan autentikasi yang aman ditampilkan ke pengguna."""


class ValidasiGagal(KesalahanAuth):
    """Data pendaftaran tidak lolos validasi."""


class NimSudahTerdaftar(KesalahanAuth):
    """NIM sudah dipakai akun lain."""


class EmailSudahDipakai(KesalahanAuth):
    """Email sudah dipakai akun lain (perbandingan tanpa huruf besar/kecil)."""


class PendaftaranSedangBerlangsung(KesalahanAuth):
    """Masih ada pendaftaran aktif untuk NIM yang sama."""


class PendaftaranKedaluwarsa(KesalahanAuth):
    """Pendaftaran sementara tidak ada atau sudah kedaluwarsa."""


class SesiTidakValid(KesalahanAuth):
    """Token sesi tidak cocok dengan akun atau sudah berakhir."""


class EmailBelumTerverifikasi(KesalahanAuth):
    """Akun belum boleh masuk ke menu utama sebelum email terverifikasi."""


class KredensialSalah(KesalahanAuth):
    """Pesan login generik; tidak membedakan NIM salah dan password salah."""


class AkunTerkunci(KesalahanAuth):
    """Percobaan login melebihi batas."""

    def __init__(self, sisa: int) -> None:
        self.sisa = sisa
        super().__init__(
            f"Terlalu banyak percobaan. Coba lagi dalam {sisa} detik."
        )


class AkunTidakDitemukan(KesalahanAuth):
    """Akun tidak ditemukan pada operasi yang sudah terautentikasi."""


class PemulihanTidakTersedia(KesalahanAuth):
    """Akun tidak memiliki email terverifikasi untuk pemulihan."""


@dataclass(frozen=True)
class AkunPublik:
    """Data akun yang aman diberikan ke lapisan UI."""

    nim: str
    nama: str
    kontak: str
    email: str
    email_verified: bool
    verification_status: str
    role: str
    sesi_token: str = ""
    account_id: str = ""

    def sebagai_dict(self) -> dict[str, object]:
        # Token sesi sengaja tidak dimasukkan agar tidak tersimpan ke log
        # atau berkas apa pun.
        return {
            "account_id": self.account_id,
            "nim": self.nim,
            "nama": self.nama,
            "kontak": self.kontak,
            "email": self.email,
            "email_verified": self.email_verified,
            "verification_status": self.verification_status,
            "role": self.role,
        }


def hash_password(password: str, salt: str) -> str:
    """Hash PBKDF2-HMAC-SHA256 yang identik dengan akun lama."""
    return hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(ENCODING),
        bytes.fromhex(salt),
        ITERASI_PASSWORD,
    ).hex()


def buat_account_id() -> str:
    """UUID4 lengkap sebagai identitas akun yang tidak bergantung pada NIM."""
    return str(uuid.uuid4())


def pastikan_account_id(akun: dict) -> bool:
    """True bila akun sudah punya account_id; bila belum, isi (belum disimpan).

    account_id yang sudah ada tidak pernah diganti.
    """
    nilai = str(akun.get("account_id") or "")
    try:
        if nilai and str(uuid.UUID(nilai, version=4)) == nilai:
            return True
    except ValueError:
        pass
    if nilai:
        # Nilai rusak dibiarkan apa adanya agar riwayat tidak berpindah akun.
        return True
    akun["account_id"] = buat_account_id()
    return False


def _hash_kunci(nim: str) -> str:
    return hashlib.sha256(nim.strip().encode(ENCODING)).hexdigest()


def _normalisasi_status(nilai: object) -> str:
    status = str(nilai or "").strip().upper()
    if status in STATUS_KTM_VALID:
        return status
    return STATUS_KTM_BAWAAN


def _tulis_json_atomic(path: str, data: dict) -> None:
    pastikan_folder(path)
    sementara = f"{path}.tmp-{uuid.uuid4().hex}"
    try:
        with open(sementara, "w", encoding=ENCODING) as file:
            json.dump(data, file, indent=2, ensure_ascii=False)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())
        os.replace(sementara, path)
    except Exception:
        try:
            os.remove(sementara)
        except OSError:
            pass
        raise


def _baca_json(path: str, pesan: str) -> dict:
    try:
        with open(path, encoding=ENCODING) as file:
            data = json.load(file)
    except (OSError, ValueError) as error:
        raise KesalahanAuth(pesan) from error
    if not isinstance(data, dict):
        raise KesalahanAuth(pesan)
    return data


class LayananAuth:
    """Layanan autentikasi yang dapat diuji tanpa Pygame."""

    def __init__(
        self,
        path_akun: str,
        penyimpanan_otp: PenyimpananOTP,
        pengirim_email: PengirimEmail | None = None,
        path_security: str | None = None,
        detik_sekarang: Callable[[], float] | None = None,
        path_pending: str | None = None,
    ) -> None:
        self.path_akun = path_akun
        self.otp = penyimpanan_otp
        self.pengirim_email = pengirim_email
        folder_akun = os.path.dirname(os.path.abspath(path_akun))
        if path_security is None:
            path_security = os.path.join(
                folder_akun, "runtime", "security_state.json"
            )
        if path_pending is None:
            path_pending = os.path.join(
                folder_akun, "runtime", "pending_registrations.json"
            )
        self.path_security = path_security
        self.path_pending = path_pending
        self._sekarang = detik_sekarang
        self._kunci = threading.RLock()
        # Token sesi hanya hidup di memori proses. Aplikasi yang dimulai
        # ulang meminta pengguna login kembali sebelum enrollment email.
        self._sesi: dict[str, tuple[str, float]] = {}

    # ------------------------------------------------------------------
    # Utilitas internal
    # ------------------------------------------------------------------
    def _sekarang_epoch(self) -> float:
        return self._sekarang() if self._sekarang else time.time()

    def _pengirim(self) -> PengirimEmail:
        return self.pengirim_email or buat_pengirim_dari_env()

    def _muat(self) -> dict:
        if not os.path.isfile(self.path_akun):
            return {}
        data = _baca_json(
            self.path_akun, "Data akun (akun.json) tidak bisa dibaca."
        )
        # Akun lama tidak memiliki field baru; jangan menulis apa pun saat
        # sekadar membaca agar data asli tetap utuh.
        return data

    def _simpan(self, data: dict) -> None:
        _tulis_json_atomic(self.path_akun, data)

    def _muat_pending(self) -> dict:
        if not os.path.isfile(self.path_pending):
            return {"versi": 1, "pendaftaran": {}}
        data = _baca_json(
            self.path_pending,
            "Data pendaftaran sementara tidak bisa dibaca.",
        )
        if not isinstance(data.get("pendaftaran"), dict):
            data["pendaftaran"] = {}
        data.setdefault("versi", 1)
        return data

    def _simpan_pending(self, data: dict) -> None:
        _tulis_json_atomic(self.path_pending, data)

    @staticmethod
    def _hapus_pending_kedaluwarsa(data: dict, sekarang: float) -> bool:
        berubah = False
        for nim, catatan in list(data["pendaftaran"].items()):
            if not isinstance(catatan, dict) or float(
                catatan.get("kedaluwarsa", 0) or 0
            ) <= sekarang:
                data["pendaftaran"].pop(nim, None)
                berubah = True
        return berubah

    @staticmethod
    def _pending_aktif(data: dict, sekarang: float) -> dict[str, dict]:
        aktif: dict[str, dict] = {}
        for nim, catatan in data["pendaftaran"].items():
            if not isinstance(catatan, dict):
                continue
            if float(catatan.get("kedaluwarsa", 0) or 0) > sekarang:
                aktif[nim] = catatan
        return aktif

    @staticmethod
    def _publik(nim: str, akun: dict) -> AkunPublik:
        role = str(akun.get("role") or "user")
        if role not in ROLE_VALID:
            role = "user"
        return AkunPublik(
            nim=nim,
            nama=str(akun.get("nama") or ""),
            kontak=str(akun.get("kontak") or ""),
            email=normalisasi_email(str(akun.get("email") or "")),
            email_verified=bool(akun.get("email_verified", False)),
            verification_status=_normalisasi_status(
                akun.get("verification_status")
            ),
            role=role,
            account_id=str(akun.get("account_id") or ""),
        )

    @staticmethod
    def _email_dipakai(
        data: dict, email: str, kecuali_nim: str | None = None
    ) -> bool:
        target = normalisasi_email(email)
        if not target:
            return False
        for nim, akun in data.items():
            if nim == kecuali_nim or not isinstance(akun, dict):
                continue
            if normalisasi_email(str(akun.get("email") or "")) == target:
                return True
        return False

    def _email_dipakai_pending(
        self,
        data: dict,
        email: str,
        sekarang: float,
        kecuali_nim: str | None = None,
    ) -> bool:
        target = normalisasi_email(email)
        if not target:
            return False
        for nim, catatan in self._pending_aktif(data, sekarang).items():
            if nim == kecuali_nim:
                continue
            if normalisasi_email(str(catatan.get("email") or "")) == target:
                return True
        return False

    def _buat_sesi(self, nim: str, sekarang: float) -> str:
        token = secrets.token_urlsafe(32)
        self._sesi[token] = (nim, sekarang + MASA_BERLAKU_SESI)
        for kunci, (_, kedaluwarsa) in list(self._sesi.items()):
            if kedaluwarsa <= sekarang:
                self._sesi.pop(kunci, None)
        return token

    def _periksa_sesi(
        self, nim: str, token: str, sekarang: float
    ) -> None:
        catatan = self._sesi.get(token or "")
        if (
            not catatan
            or catatan[0] != nim
            or catatan[1] <= sekarang
        ):
            if token:
                self._sesi.pop(token, None)
            raise SesiTidakValid(
                "Sesi login tidak valid atau sudah berakhir. "
                "Silakan masuk kembali."
            )

    def _kirim_otp(
        self,
        akun: str,
        email: str,
        tujuan: str,
        detik_sekarang: float | None = None,
    ) -> str:
        """Menerbitkan lalu mengirim OTP. Kode tidak pernah dikembalikan ke UI."""
        kode = self.otp.terbitkan(akun, email, tujuan, detik_sekarang)
        subjek, isi = _template_email(tujuan, kode)
        try:
            self._pengirim().kirim(email, subjek, isi)
        except KesalahanEmail:
            # Kode yang tidak sampai tidak boleh tetap dianggap aktif.
            self.otp.batalkan(akun, email, tujuan)
            raise
        return kode

    # ------------------------------------------------------------------
    # Pembatasan login persisten
    # ------------------------------------------------------------------
    def _muat_security(self) -> dict:
        if not os.path.isfile(self.path_security):
            return {"versi": 1, "akun": {}}
        data = _baca_json(
            self.path_security, "Data keamanan login tidak bisa dibaca."
        )
        if not isinstance(data.get("akun"), dict):
            data["akun"] = {}
        data.setdefault("versi", 1)
        return data

    def sisa_kunci(self, nim: str, detik_sekarang: float | None = None) -> int:
        sekarang = (
            self._sekarang_epoch()
            if detik_sekarang is None
            else float(detik_sekarang)
        )
        with self._kunci:
            data = self._muat_security()
            catatan = data["akun"].get(_hash_kunci(nim))
            if not isinstance(catatan, dict):
                return 0
            sampai = float(catatan.get("sampai", 0) or 0)
            return max(0, int(-(-(sampai - sekarang) // 1)))

    def _catat_gagal(self, nim: str, sekarang: float) -> int:
        data = self._muat_security()
        kunci = _hash_kunci(nim)
        catatan = data["akun"].get(kunci)
        if not isinstance(catatan, dict):
            catatan = {"gagal": 0, "sampai": 0}
        catatan["gagal"] = int(catatan.get("gagal", 0) or 0) + 1
        if catatan["gagal"] >= MAKS_GAGAL_LOGIN:
            catatan["gagal"] = 0
            catatan["sampai"] = sekarang + LAMA_KUNCI_LOGIN
        data["akun"][kunci] = catatan
        _tulis_json_atomic(self.path_security, data)
        return self.sisa_kunci(nim, sekarang)

    def _hapus_gagal(self, nim: str) -> None:
        data = self._muat_security()
        kunci = _hash_kunci(nim)
        if kunci in data["akun"]:
            data["akun"].pop(kunci, None)
            _tulis_json_atomic(self.path_security, data)

    # ------------------------------------------------------------------
    # Login
    # ------------------------------------------------------------------
    def masuk(
        self, nim: str, password: str, detik_sekarang: float | None = None
    ) -> AkunPublik:
        """Login dengan pesan gagal generik dan batas percobaan persisten.

        Hasil yang berhasil membawa ``sesi_token`` yang wajib dikirim ulang
        saat enrollment email. Token tidak pernah ditulis ke disk.
        """
        nim = (nim or "").strip()
        password = password or ""
        sekarang = (
            self._sekarang_epoch()
            if detik_sekarang is None
            else float(detik_sekarang)
        )

        if not nim or not password:
            raise KredensialSalah(PESAN_KREDENSIAL)

        with self._kunci:
            sisa = self.sisa_kunci(nim, sekarang)
            if sisa:
                raise AkunTerkunci(sisa)

            data = self._muat()
            akun = data.get(nim)
            if not isinstance(akun, dict):
                # Tetap lakukan PBKDF2 agar waktu respons tidak membocorkan
                # apakah NIM terdaftar.
                hmac.compare_digest(
                    _HASH_DUMMY, hash_password(password, _SALT_DUMMY)
                )
                sisa = self._catat_gagal(nim, sekarang)
                if sisa:
                    raise AkunTerkunci(sisa)
                raise KredensialSalah(PESAN_KREDENSIAL)

            salt = akun.get("salt")
            tersimpan = akun.get("hash")
            if not isinstance(salt, str) or not isinstance(tersimpan, str):
                sisa = self._catat_gagal(nim, sekarang)
                if sisa:
                    raise AkunTerkunci(sisa)
                raise KredensialSalah(PESAN_KREDENSIAL)

            try:
                dihitung = hash_password(password, salt)
            except (ValueError, TypeError):
                dihitung = ""
            if not hmac.compare_digest(tersimpan, dihitung):
                sisa = self._catat_gagal(nim, sekarang)
                if sisa:
                    raise AkunTerkunci(sisa)
                raise KredensialSalah(PESAN_KREDENSIAL)

            self._hapus_gagal(nim)
            if not pastikan_account_id(akun):
                # Akun lama (sebelum Phase 4) mendapat account_id permanen
                # sekali saja, saat login pertama yang berhasil.
                self._simpan(data)
            token = self._buat_sesi(nim, sekarang)
            return replace(self._publik(nim, akun), sesi_token=token)

    def ambil_akun(self, nim: str) -> AkunPublik:
        """Mengambil data publik akun tanpa memverifikasi password."""
        data = self._muat()
        akun = data.get((nim or "").strip())
        if not isinstance(akun, dict):
            raise AkunTidakDitemukan("Akun tidak ditemukan.")
        return self._publik(nim.strip(), akun)

    def perlu_verifikasi_email(self, akun: AkunPublik) -> bool:
        return not akun.email_verified or not akun.email

    def pastikan_akses_utama(self, akun: AkunPublik) -> None:
        """Penjaga layanan agar akun tanpa email terverifikasi tidak masuk."""
        if self.perlu_verifikasi_email(akun):
            raise EmailBelumTerverifikasi(
                "Verifikasi email diperlukan sebelum membuka menu utama."
            )

    # ------------------------------------------------------------------
    # Registrasi dua tahap + OTP email
    # ------------------------------------------------------------------
    def daftar_akun(
        self,
        nama: str,
        nim: str,
        email: str,
        kontak: str,
        password: str,
        konfirmasi: str,
    ) -> AkunPublik:
        """Menyimpan pendaftaran sementara lalu mengirim OTP.

        Akun permanen belum dibuat pada tahap ini. Data sementara kedaluwarsa
        setelah ``MASA_BERLAKU_PENDAFTARAN`` dan password tetap disimpan
        sebagai hash PBKDF2, bukan teks asli.
        """
        error = validasi_registrasi(
            nama, nim, email, kontak, password, konfirmasi
        )
        if error:
            raise ValidasiGagal(error)

        nim = nim.strip()
        email_bersih = normalisasi_email(email)
        kontak_bersih = normalisasi_telepon(kontak)
        if kontak_bersih is None:  # sudah dicek, ini pengaman tambahan
            raise ValidasiGagal(
                validasi_telepon(kontak) or "Nomor tidak valid."
            )

        # Gagal lebih awal bila SMTP belum dikonfigurasi, sehingga tidak ada
        # pendaftaran sementara yang tertinggal hanya karena konfigurasi.
        self._pengirim()

        sekarang = self._sekarang_epoch()
        with self._kunci:
            data = self._muat()
            if nim in data:
                raise NimSudahTerdaftar(
                    "NIM sudah terdaftar. Silakan masuk."
                )
            if self._email_dipakai(data, email_bersih):
                raise EmailSudahDipakai(
                    "Email sudah terdaftar. Gunakan email lain."
                )

            pending = self._muat_pending()
            if self._hapus_pending_kedaluwarsa(pending, sekarang):
                self._simpan_pending(pending)

            if nim in self._pending_aktif(pending, sekarang):
                raise PendaftaranSedangBerlangsung(
                    "Pendaftaran dengan NIM ini masih menunggu verifikasi. "
                    "Gunakan kirim ulang kode atau tunggu hingga kedaluwarsa."
                )
            if self._email_dipakai_pending(pending, email_bersih, sekarang):
                raise EmailSudahDipakai(
                    "Email sedang dipakai pendaftaran lain yang belum "
                    "diverifikasi. Gunakan email lain atau tunggu hingga "
                    "pendaftaran itu kedaluwarsa."
                )

            salt = os.urandom(16).hex()
            pending["pendaftaran"][nim] = {
                "nama": nama.strip(),
                "nim": nim,
                "kontak": kontak_bersih,
                "email": email_bersih,
                "salt": salt,
                "hash": hash_password(password, salt),
                "dibuat": sekarang_iso(),
                "kedaluwarsa": sekarang + MASA_BERLAKU_PENDAFTARAN,
            }
            self._simpan_pending(pending)

        # Bila SMTP gagal, data sementara tetap ada dan dapat dikirim ulang.
        # Akun permanen tidak pernah dibuat sebelum OTP diverifikasi.
        self._kirim_otp(nim, email_bersih, TUJUAN_REGISTRASI, sekarang)
        return AkunPublik(
            nim=nim,
            nama=nama.strip(),
            kontak=kontak_bersih,
            email=email_bersih,
            email_verified=False,
            verification_status=STATUS_KTM_BAWAAN,
            role="user",
        )

    def kirim_ulang_registrasi(self, nim: str) -> None:
        """Mengirim ulang OTP untuk pendaftaran sementara yang masih aktif."""
        nim = (nim or "").strip()
        sekarang = self._sekarang_epoch()
        with self._kunci:
            pending = self._muat_pending()
            if self._hapus_pending_kedaluwarsa(pending, sekarang):
                self._simpan_pending(pending)
            catatan = pending["pendaftaran"].get(nim)
            if not isinstance(catatan, dict):
                raise PendaftaranKedaluwarsa(PESAN_PENDAFTARAN_KEDALUWARSA)

            data = self._muat()
            if nim in data:
                raise PendaftaranKedaluwarsa(
                    "Pendaftaran sudah selesai. Silakan masuk."
                )
            email = normalisasi_email(str(catatan.get("email") or ""))
            if not email:
                raise PendaftaranKedaluwarsa(PESAN_PENDAFTARAN_KEDALUWARSA)
            self._kirim_otp(nim, email, TUJUAN_REGISTRASI, sekarang)

    def verifikasi_registrasi(
        self, nim: str, kode: str, detik_sekarang: float | None = None
    ) -> AkunPublik:
        """Memverifikasi OTP lalu baru membuat akun permanen.

        Kode lama, akun yang sudah ada, dan email yang sudah dipakai
        diperiksa ulang tepat sebelum penulisan ``akun.json``.
        """
        nim = (nim or "").strip()
        sekarang = (
            self._sekarang_epoch()
            if detik_sekarang is None
            else float(detik_sekarang)
        )
        with self._kunci:
            pending = self._muat_pending()
            if self._hapus_pending_kedaluwarsa(pending, sekarang):
                self._simpan_pending(pending)
            catatan = pending["pendaftaran"].get(nim)
            if not isinstance(catatan, dict):
                raise PendaftaranKedaluwarsa(PESAN_PENDAFTARAN_KEDALUWARSA)

            email = normalisasi_email(str(catatan.get("email") or ""))
            nama = str(catatan.get("nama") or "").strip()
            kontak = str(catatan.get("kontak") or "")
            salt = catatan.get("salt")
            hash_tersimpan = catatan.get("hash")
            if (
                not email
                or not isinstance(salt, str)
                or not isinstance(hash_tersimpan, str)
                or validasi_nim(nim)
                or validasi_nama(nama)
                or validasi_email(email)
                or validasi_telepon(kontak)
            ):
                pending["pendaftaran"].pop(nim, None)
                self._simpan_pending(pending)
                raise PendaftaranKedaluwarsa(PESAN_PENDAFTARAN_KEDALUWARSA)

            self.otp.verifikasi(
                nim, email, TUJUAN_REGISTRASI, kode, sekarang
            )

            data = self._muat()
            if nim in data:
                raise NimSudahTerdaftar(
                    "NIM sudah terdaftar. Silakan masuk."
                )
            if self._email_dipakai(data, email):
                raise EmailSudahDipakai(
                    "Email sudah terdaftar pada akun lain."
                )
            if self._email_dipakai_pending(
                pending, email, sekarang, kecuali_nim=nim
            ):
                raise EmailSudahDipakai(
                    "Email sudah dipakai pendaftaran lain."
                )

            akun = {
                # Identitas permanen; tidak pernah berubah walau NIM dilepas.
                "account_id": buat_account_id(),
                "nama": nama,
                "kontak": kontak,
                "email": email,
                "email_verified": True,
                # Email terverifikasi bukan berarti KTM terverifikasi.
                "verification_status": STATUS_KTM_BAWAAN,
                "role": "user",
                "salt": salt,
                "hash": hash_tersimpan,
                "dibuat": str(catatan.get("dibuat") or sekarang_iso()),
            }
            data[nim] = akun
            self._simpan(data)

            pending["pendaftaran"].pop(nim, None)
            try:
                self._simpan_pending(pending)
            except OSError:
                # Akun permanen sudah tersimpan; sisa pending yang gagal
                # dihapus tidak boleh membuat operasi utama dianggap gagal.
                pass
            return self._publik(nim, akun)

    # ------------------------------------------------------------------
    # Pendaftaran email untuk akun lama (wajib login)
    # ------------------------------------------------------------------
    def kirim_otp_verifikasi_email(
        self,
        nim: str,
        email: str,
        sesi_token: str,
        detik_sekarang: float | None = None,
    ) -> None:
        """Menyimpan email kandidat lalu mengirim OTP.

        Hanya boleh dipanggil dengan token sesi hasil login untuk NIM yang
        sama. Email yang sudah terverifikasi tidak dapat diganti melalui
        alur ini.
        """
        nim = (nim or "").strip()
        error = validasi_email(email)
        if error:
            raise ValidasiGagal(error)
        email_bersih = normalisasi_email(email)
        sekarang = (
            self._sekarang_epoch()
            if detik_sekarang is None
            else float(detik_sekarang)
        )

        # Preflight konfigurasi sebelum mengubah data akun.
        self._pengirim()

        with self._kunci:
            self._periksa_sesi(nim, sesi_token, sekarang)
            data = self._muat()
            akun = data.get(nim)
            if not isinstance(akun, dict):
                raise AkunTidakDitemukan("Akun tidak ditemukan.")
            if self._email_dipakai(data, email_bersih, kecuali_nim=nim):
                raise EmailSudahDipakai(
                    "Email sudah terdaftar pada akun lain."
                )
            pending = self._muat_pending()
            if self._hapus_pending_kedaluwarsa(pending, sekarang):
                self._simpan_pending(pending)
            if self._email_dipakai_pending(
                pending, email_bersih, sekarang, kecuali_nim=nim
            ):
                raise EmailSudahDipakai(
                    "Email sedang dipakai pendaftaran lain yang belum "
                    "diverifikasi."
                )

            email_lama = normalisasi_email(str(akun.get("email") or ""))
            terverifikasi = bool(akun.get("email_verified")) and bool(
                email_lama
            )
            if terverifikasi:
                if email_lama == email_bersih:
                    raise KesalahanAuth("Email sudah terverifikasi.")
                raise KesalahanAuth(
                    "Email sudah terverifikasi dan tidak dapat diganti "
                    "melalui alur ini."
                )

            email_sebelum = akun.get("email")
            verified_sebelum = bool(akun.get("email_verified", False))
            status_sebelum = akun.get("verification_status")
            akun["email"] = email_bersih
            akun["email_verified"] = False
            akun["verification_status"] = _normalisasi_status(
                akun.get("verification_status")
            )
            self._simpan(data)

        try:
            self._kirim_otp(
                nim, email_bersih, TUJUAN_VERIFIKASI_EMAIL, sekarang
            )
        except Exception:
            # Jangan biarkan email kandidat berubah bila kode tidak terkirim.
            try:
                with self._kunci:
                    data = self._muat()
                    akun = data.get(nim)
                    if isinstance(akun, dict):
                        if email_sebelum is None:
                            akun.pop("email", None)
                        else:
                            akun["email"] = email_sebelum
                        akun["email_verified"] = verified_sebelum
                        if status_sebelum is None:
                            akun.pop("verification_status", None)
                        else:
                            akun["verification_status"] = status_sebelum
                        self._simpan(data)
            except Exception:
                # Kegagalan pemulihan keadaan tidak boleh menutupi error
                # pengiriman yang sebenarnya.
                pass
            raise

    def kirim_ulang_verifikasi_email(
        self,
        nim: str,
        sesi_token: str,
        detik_sekarang: float | None = None,
    ) -> None:
        nim = (nim or "").strip()
        sekarang = (
            self._sekarang_epoch()
            if detik_sekarang is None
            else float(detik_sekarang)
        )
        with self._kunci:
            self._periksa_sesi(nim, sesi_token, sekarang)
            data = self._muat()
            akun = data.get(nim)
            if not isinstance(akun, dict):
                raise AkunTidakDitemukan("Akun tidak ditemukan.")
            email = normalisasi_email(str(akun.get("email") or ""))
            if not email:
                raise KesalahanAuth("Email akun belum diisi.")
            if bool(akun.get("email_verified")):
                raise KesalahanAuth("Email sudah terverifikasi.")
            self._kirim_otp(
                nim, email, TUJUAN_VERIFIKASI_EMAIL, sekarang
            )

    def verifikasi_email(
        self,
        nim: str,
        kode: str,
        sesi_token: str,
        tujuan: str = TUJUAN_VERIFIKASI_EMAIL,
        detik_sekarang: float | None = None,
    ) -> AkunPublik:
        """Memverifikasi email akun lama dengan token sesi dan OTP.

        Hanya tujuan ``verifikasi_email`` yang diterima. OTP registrasi atau
        pemulihan tidak dapat dipakai di sini.
        """
        if tujuan != TUJUAN_VERIFIKASI_EMAIL:
            raise KesalahanAuth("Tujuan verifikasi email tidak valid.")

        nim = (nim or "").strip()
        sekarang = (
            self._sekarang_epoch()
            if detik_sekarang is None
            else float(detik_sekarang)
        )
        with self._kunci:
            self._periksa_sesi(nim, sesi_token, sekarang)
            data = self._muat()
            akun = data.get(nim)
            if not isinstance(akun, dict):
                raise AkunTidakDitemukan("Akun tidak ditemukan.")
            email = normalisasi_email(str(akun.get("email") or ""))
            if not email:
                raise KesalahanAuth("Email akun belum diisi.")
            if bool(akun.get("email_verified")):
                raise KesalahanAuth("Email sudah terverifikasi.")

            self.otp.verifikasi(
                nim, email, TUJUAN_VERIFIKASI_EMAIL, kode, sekarang
            )
            akun["email_verified"] = True
            akun["email"] = email
            akun["verification_status"] = _normalisasi_status(
                akun.get("verification_status")
            )
            self._simpan(data)
            return self._publik(nim, akun)

    # ------------------------------------------------------------------
    # Pemulihan password
    # ------------------------------------------------------------------
    def minta_pemulihan(
        self, nim: str, detik_sekarang: float | None = None
    ) -> bool:
        """Mengirim OTP hanya ke email terverifikasi.

        Selalu memberi respons generik di UI. Nilai ``True`` berarti kode
        benar-benar terbit dan dikirim; ``False`` dapat berarti akun tidak
        ada, email belum terverifikasi, atau batas kirim tercapai.
        """
        nim = (nim or "").strip()
        try:
            data = self._muat()
            akun = data.get(nim)
            if not isinstance(akun, dict):
                return False
            email = normalisasi_email(str(akun.get("email") or ""))
            if not email or not bool(akun.get("email_verified")):
                return False
            if validasi_email(email):
                return False
            self._kirim_otp(
                nim, email, TUJUAN_PEMULIHAN, detik_sekarang
            )
            return True
        except (KesalahanEmail, KesalahanOTP, KesalahanAuth, OSError, ValueError):
            return False

    def reset_password(
        self,
        nim: str,
        kode: str,
        password: str,
        konfirmasi: str,
        detik_sekarang: float | None = None,
    ) -> AkunPublik:
        """Mengganti password setelah OTP pemulihan yang sah.

        Email terdaftar tidak pernah diubah oleh alur pemulihan.
        """
        error = validasi_password(password, konfirmasi)
        if error:
            raise ValidasiGagal(error)

        nim = (nim or "").strip()
        with self._kunci:
            data = self._muat()
            akun = data.get(nim)
            if not isinstance(akun, dict):
                raise PemulihanTidakTersedia(PESAN_OTP_UMUM)
            email = normalisasi_email(str(akun.get("email") or ""))
            if not email or not bool(akun.get("email_verified")):
                raise PemulihanTidakTersedia(PESAN_OTP_UMUM)

            self.otp.verifikasi(
                nim, email, TUJUAN_PEMULIHAN, kode, detik_sekarang
            )
            salt = os.urandom(16).hex()
            akun["salt"] = salt
            akun["hash"] = hash_password(password, salt)
            akun["password_diubah"] = sekarang_iso()
            # Sengaja tidak menyentuh email/email_verified/role.
            self._simpan(data)

        self._hapus_gagal(nim)
        return self._publik(nim, akun)


def _template_email(tujuan: str, kode: str) -> tuple[str, str]:
    """Isi email tanpa data pribadi selain kode dan tujuan."""
    if tujuan == TUJUAN_REGISTRASI:
        judul = "Verifikasi Email Registrasi TemuIn"
        keterangan = "Kode verifikasi pendaftaran akun TemuIn Anda"
    elif tujuan == TUJUAN_VERIFIKASI_EMAIL:
        judul = "Verifikasi Email TemuIn"
        keterangan = "Kode verifikasi email akun TemuIn Anda"
    else:
        judul = "Kode Pemulihan Password TemuIn"
        keterangan = "Kode pemulihan password akun TemuIn Anda"

    isi = (
        f"{keterangan} adalah: {kode}\n\n"
        "Kode berlaku selama 5 menit dan hanya dapat dipakai satu kali.\n"
        "Jika Anda tidak meminta kode ini, abaikan email ini.\n"
    )
    return judul, isi

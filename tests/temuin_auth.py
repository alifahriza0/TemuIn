"""Autentikasi lokal NIM/password, tanpa email; pemulihan khusus prototipe."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
import time
import uuid
import unicodedata
from dataclasses import dataclass, replace
from typing import Callable

from temuin_storage import pastikan_folder, sekarang_iso
from temuin_validation import (
    normalisasi_telepon,
    validasi_nama,
    validasi_nim,
    validasi_password,
    validasi_telepon,
)

ENCODING = "utf-8"
ITERASI_PASSWORD = 600_000
MAKS_GAGAL_LOGIN = 5
LAMA_KUNCI_LOGIN = 300  # detik
MASA_BERLAKU_SESI = 1800  # 30 menit

PESAN_KREDENSIAL = "NIM atau password salah."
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








class SesiTidakValid(KesalahanAuth):
    """Token sesi tidak cocok dengan akun atau sudah berakhir."""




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




@dataclass(frozen=True)
class AkunPublik:
    """Data akun yang aman diberikan ke lapisan UI."""

    nim: str
    nama: str
    kontak: str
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
    def __init__(self, path_akun, path_security=None, detik_sekarang=None):
        self.path_akun = path_akun
        self.path_security = path_security or os.path.join(os.path.dirname(os.path.abspath(path_akun)), "runtime", "security_state.json")
        self._sekarang = detik_sekarang
        self._kunci = threading.RLock()
        self._sesi = {}

    def _sekarang_epoch(self) -> float:
        return self._sekarang() if self._sekarang else time.time()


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


    @staticmethod
    def _publik(nim: str, akun: dict) -> AkunPublik:
        return AkunPublik(
            nim=nim,
            nama=str(akun.get("nama") or ""),
            kontak=str(akun.get("kontak") or ""),
            verification_status=_normalisasi_status(
                akun.get("verification_status")
            ),
            role="user",
            account_id=str(akun.get("account_id") or ""),
        )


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


    def masuk(
        self, nim: str, password: str, detik_sekarang: float | None = None
    ) -> AkunPublik:
        """Login dengan pesan gagal generik dan batas percobaan persisten.

        Hasil yang berhasil membawa ``sesi_token`` yang wajib dikirim ulang
        saat melakukan tindakan. Token tidak pernah ditulis ke disk.
        """
        nim = (nim or "").strip()
        password = password or ""
        sekarang = (
            self._sekarang_epoch()
            if detik_sekarang is None
            else float(detik_sekarang)
        )

        if validasi_nim(nim) or not password:
            raise KredensialSalah(PESAN_KREDENSIAL)

        with self._kunci:
            sisa = self.sisa_kunci(nim, sekarang)
            if sisa:
                raise AkunTerkunci(sisa)

            data = self._muat()
            akun = data.get(nim)
            if not isinstance(akun, dict) or akun.get("role") == "admin":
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


    def daftar_akun(self, nama, nim, kontak, password, konfirmasi, path_ktm):
        """Registrasi langsung; KTM disimpan privat, tanpa verifikasi identitas."""
        from temuin_ktm import proses_gambar_ktm
        for error in (validasi_nama(nama), validasi_nim(nim), validasi_telepon(kontak), validasi_password(password, konfirmasi)):
            if error:
                raise ValidasiGagal(error)
        nim = nim.strip()
        folder = os.path.join(os.path.dirname(os.path.abspath(self.path_akun)), "private", "ktm")
        with self._kunci:
            data = self._muat()
            if nim in data:
                raise NimSudahTerdaftar("NIM sudah terdaftar. Silakan masuk.")
            salt = secrets.token_hex(16)
            sandi = hash_password(password, salt)
            file_ktm = proses_gambar_ktm(path_ktm, folder)
            akun = {"account_id": buat_account_id(), "nama": nama.strip(), "kontak": normalisasi_telepon(kontak),
                    "salt": salt, "hash": sandi, "role": "user", "verification_status": "UNVERIFIED",
                    "ktm_file": file_ktm, "ktm_diajukan": sekarang_iso(), "dibuat": sekarang_iso()}
            data[nim] = akun
            try:
                self._simpan(data)
            except Exception:
                try:
                    os.remove(os.path.join(folder, file_ktm))
                except OSError:
                    pass
                raise
            return self._publik(nim, akun)

    def buat_kode_pemulihan(self, nim, sesi_token):
        """Kode baru bila akun belum punya (disimpan sebagai hash); selain itu None."""
        with self._kunci:
            self._periksa_sesi(nim, sesi_token, self._sekarang_epoch())
            data = self._muat()
            akun = data.get(nim)
            if not isinstance(akun, dict) or akun.get("kode_hash"):
                return None
            # shortcut: kode hanya tampil sekali; tambah "buat ulang kode" bila banyak yang kehilangan.
            kode = secrets.token_hex(5).upper()
            akun["kode_salt"] = secrets.token_hex(16)
            akun["kode_hash"] = hash_password(kode, akun["kode_salt"])
            self._simpan(data)
            return kode

    def reset_password(self, nim, nama, kontak, password, konfirmasi, kode):
        """Data akun saja diketahui pihak transaksi, jadi kode pemulihan wajib."""
        nim = (nim or "").strip()
        for error in (validasi_nim(nim), validasi_nama(nama), validasi_telepon(kontak),
                      validasi_password(password, konfirmasi)):
            if error:
                raise ValidasiGagal(error)
        def nama_kanonik(teks):
            return " ".join(unicodedata.normalize("NFC", str(teks or "")).casefold().split())
        nomor = normalisasi_telepon(kontak)
        kunci_reset = "reset-password:" + nim
        with self._kunci:
            sekarang = self._sekarang_epoch()
            sisa = self.sisa_kunci(kunci_reset, sekarang)
            if sisa:
                raise AkunTerkunci(sisa)
            data = self._muat()
            akun = data.get(nim)
            if (not isinstance(akun, dict) or akun.get("role") == "admin"
                    or not akun.get("kode_hash")
                    or not hmac.compare_digest(akun["kode_hash"],
                                               hash_password((kode or "").strip().upper(), akun["kode_salt"]))
                    or nama_kanonik(akun.get("nama")) != nama_kanonik(nama)
                    or normalisasi_telepon(akun.get("kontak")) != nomor):
                sisa = self._catat_gagal(kunci_reset, sekarang)
                if sisa:
                    raise AkunTerkunci(sisa)
                raise KredensialSalah("Data akun tidak cocok. Periksa NIM, nama, nomor WhatsApp dan kode pemulihan.")
            salt = secrets.token_hex(16)
            akun["salt"] = salt
            akun["hash"] = hash_password(password, salt)
            self._simpan(data)
            for token, (nim_sesi, _) in list(self._sesi.items()):
                if nim_sesi == nim:
                    self._sesi.pop(token, None)
            self._hapus_gagal(kunci_reset)
            self._hapus_gagal(nim)

    def keluar(self, token):
        with self._kunci:
            self._sesi.pop(token, None)

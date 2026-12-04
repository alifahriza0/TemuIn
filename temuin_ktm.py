"""Verifikasi KTM (Kartu Tanda Mahasiswa) dan peninjauan admin - Phase 2.

Modul ini tidak memakai Pygame sehingga mudah diuji. Alurnya:

1. Mahasiswa yang emailnya sudah terverifikasi mengunggah foto KTM
   (JPG/JPEG/PNG, maksimal 5 MB). Status berubah ``UNVERIFIED``/``REJECTED``
   menjadi ``PENDING``.
2. Gambar dibuka dengan Pillow untuk memastikan isinya benar-benar gambar,
   lalu disimpan ulang sebagai JPEG baru tanpa metadata (EXIF, GPS, ICC)
   dengan nama file acak di folder privat ``private/ktm``.
3. Admin membandingkan nama/NIM akun dengan foto KTM lalu menyetujui
   (``VERIFIED``) atau menolak dengan alasan (``REJECTED``). Mahasiswa yang
   ditolak boleh mengunggah ulang.
4. Admin dapat membuka sengketa kepemilikan NIM. Selama sengketa, akun tidak
   boleh membuat laporan. Sengketa diselesaikan dengan mempertahankan akun
   atau melepaskan NIM (akun diarsipkan, bukan dihapus begitu saja) agar
   pemilik asli dapat mendaftar.

Semua aturan hak akses diperiksa di sini (lapisan logika), bukan hanya di UI.
"""

from __future__ import annotations

import os
import secrets
import uuid
from typing import Iterable

from temuin_auth import (
    AkunTidakDitemukan,
    KesalahanAuth,
    LayananAuth,
    _baca_json,
    _tulis_json_atomic,
)
from temuin_storage import catat_aktivitas, pastikan_folder, sekarang_iso

STATUS_UNVERIFIED = "UNVERIFIED"
STATUS_PENDING = "PENDING"
STATUS_VERIFIED = "VERIFIED"
STATUS_REJECTED = "REJECTED"

EKSTENSI_KTM = (".jpg", ".jpeg", ".png")
FORMAT_KTM = {"JPEG", "PNG"}
UKURAN_MAKS_KTM = 5 * 1024 * 1024  # 5 MB
PIKSEL_MAKS = 40_000_000           # cegah "decompression bomb"
SISI_MIN = 200                     # foto terlalu kecil tidak terbaca
MIN_ALASAN = 5


class KesalahanKTM(KesalahanAuth):
    """Kesalahan verifikasi KTM yang aman ditampilkan ke pengguna."""


class GambarKTMTidakValid(KesalahanKTM):
    """File bukan gambar JPG/PNG yang sah atau melebihi batas."""


class TidakBerwenang(KesalahanKTM):
    """Peran/status akun tidak mengizinkan aksi ini."""


class StatusTidakSesuai(KesalahanKTM):
    """Aksi tidak cocok dengan status verifikasi saat ini."""


# ----------------------------------------------------------------------
# Pemrosesan gambar
# ----------------------------------------------------------------------
def proses_gambar_ktm(path_sumber: str, folder_tujuan: str) -> str:
    """Memeriksa lalu menyimpan ulang gambar KTM tanpa metadata.

    Mengembalikan nama file acak (bukan path lengkap). Nama file asli,
    NIM, atau nama pengguna tidak pernah dipakai sebagai nama file.
    """
    try:
        from PIL import Image, ImageOps, UnidentifiedImageError
    except ImportError as error:  # pragma: no cover - bergantung instalasi
        raise KesalahanKTM(
            "Pillow belum terpasang. Jalankan: pip install -r requirements.txt"
        ) from error

    if not path_sumber or not os.path.isfile(path_sumber):
        raise GambarKTMTidakValid("File KTM tidak ditemukan.")
    if not path_sumber.lower().endswith(EKSTENSI_KTM):
        raise GambarKTMTidakValid("Format KTM harus JPG, JPEG, atau PNG.")
    ukuran = os.path.getsize(path_sumber)
    if ukuran <= 0:
        raise GambarKTMTidakValid("File KTM kosong.")
    if ukuran > UKURAN_MAKS_KTM:
        raise GambarKTMTidakValid("Ukuran file KTM maksimal 5 MB.")

    pesan_rusak = "File bukan gambar JPG/PNG yang valid."
    try:
        # Tahap 1: verify() memeriksa struktur file tanpa memuat piksel.
        with Image.open(path_sumber) as gambar:
            if gambar.format not in FORMAT_KTM:
                raise GambarKTMTidakValid(pesan_rusak)
            lebar, tinggi = gambar.size
            if lebar * tinggi > PIKSEL_MAKS:
                raise GambarKTMTidakValid("Resolusi gambar terlalu besar.")
            if min(lebar, tinggi) < SISI_MIN:
                raise GambarKTMTidakValid(
                    f"Gambar terlalu kecil (minimal {SISI_MIN} piksel per sisi)."
                )
            gambar.verify()

        # Tahap 2: buka ulang (verify() membuat objek tidak bisa dipakai),
        # muat piksel, putar sesuai orientasi kamera, lalu salin piksel ke
        # gambar baru agar semua metadata tertinggal.
        with Image.open(path_sumber) as gambar:
            gambar.load()
            tegak = ImageOps.exif_transpose(gambar)
            rgb = tegak.convert("RGB")
            bersih = Image.new("RGB", rgb.size)
            bersih.paste(rgb)
    except GambarKTMTidakValid:
        raise
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError) as error:
        raise GambarKTMTidakValid(pesan_rusak) from error
    except Image.DecompressionBombError as error:
        raise GambarKTMTidakValid("Resolusi gambar terlalu besar.") from error

    os.makedirs(folder_tujuan, exist_ok=True)
    nama = f"{secrets.token_hex(16)}.jpg"
    tujuan = os.path.join(folder_tujuan, nama)
    sementara = f"{tujuan}.tmp-{uuid.uuid4().hex}"
    try:
        # Tidak ada parameter exif/icc_profile: file hasil bebas metadata.
        bersih.save(sementara, "JPEG", quality=90)
        os.replace(sementara, tujuan)
    except Exception:
        try:
            os.remove(sementara)
        except OSError:
            pass
        raise
    return nama


# ----------------------------------------------------------------------
# Aturan hak akses (dipakai fase berikutnya juga)
# ----------------------------------------------------------------------
def _status(akun: dict) -> str:
    nilai = str(akun.get("verification_status") or "").strip().upper()
    if nilai in (STATUS_PENDING, STATUS_VERIFIED, STATUS_REJECTED):
        return nilai
    return STATUS_UNVERIFIED


def _role(akun: dict) -> str:
    return str(akun.get("role") or "user")


def boleh_membuat_laporan(akun: dict) -> bool:
    """Mahasiswa dengan email terverifikasi dan KTM PENDING/VERIFIED."""
    return (
        _role(akun) == "user"
        and bool(akun.get("email_verified"))
        and _status(akun) in (STATUS_PENDING, STATUS_VERIFIED)
        and not akun.get("sengketa_nim")
    )


def boleh_klaim_barang(akun: dict) -> bool:
    """Hanya mahasiswa VERIFIED yang boleh mengklaim barang (Phase 4)."""
    return (
        _role(akun) == "user"
        and bool(akun.get("email_verified"))
        and _status(akun) == STATUS_VERIFIED
        and not akun.get("sengketa_nim")
    )


def perlu_unggah_ktm(akun: dict) -> bool:
    """True bila mahasiswa wajib mengunggah KTM sebelum masuk menu utama."""
    return _role(akun) == "user" and _status(akun) in (
        STATUS_UNVERIFIED,
        STATUS_REJECTED,
    )


# ----------------------------------------------------------------------
# Layanan
# ----------------------------------------------------------------------
class LayananKTM:
    """Operasi KTM yang memakai data akun dan sesi milik ``LayananAuth``."""

    def __init__(
        self,
        auth: LayananAuth,
        folder_ktm: str | None = None,
        path_log: str | None = None,
        path_arsip: str | None = None,
    ) -> None:
        self.auth = auth
        folder_app = os.path.dirname(os.path.abspath(auth.path_akun))
        self.folder_ktm = folder_ktm or os.path.join(folder_app, "private", "ktm")
        self.path_log = path_log or os.path.join(
            folder_app, "runtime", "activity_log.csv"
        )
        self.path_arsip = path_arsip or os.path.join(
            folder_app, "private", "arsip_sengketa_nim.json"
        )

    # ------------------------------------------------------------------
    # Utilitas
    # ------------------------------------------------------------------
    def _sekarang(self) -> float:
        return self.auth._sekarang_epoch()

    def _log(self, aktor: str, aksi: str, nim: str, detail: str = "") -> None:
        try:
            catat_aktivitas(self.path_log, aktor, aksi, "akun", nim, detail)
        except Exception:
            # Log gagal tidak boleh membatalkan keputusan yang sudah tersimpan.
            pass

    def _path_file(self, nama_file: str) -> str | None:
        """Path aman di dalam folder KTM. Menolak nama berisi folder."""
        nama = os.path.basename(str(nama_file or ""))
        if not nama or nama != nama_file:
            return None
        return os.path.join(self.folder_ktm, nama)

    def _hapus_file(self, nama_file: str) -> None:
        path = self._path_file(nama_file)
        if path and os.path.isfile(path):
            try:
                os.remove(path)
            except OSError:
                pass

    @staticmethod
    def _riwayat(akun: dict, aksi: str, oleh: str, alasan: str = "") -> None:
        riwayat = akun.get("ktm_riwayat")
        if not isinstance(riwayat, list):
            riwayat = []
        catatan = {"waktu": sekarang_iso(), "aksi": aksi, "oleh": oleh}
        if alasan:
            catatan["alasan"] = alasan
        riwayat.append(catatan)
        akun["ktm_riwayat"] = riwayat[-20:]

    def _akun_sesi(self, nim: str, sesi_token: str) -> tuple[dict, dict]:
        """Memeriksa sesi lalu mengembalikan (semua_data, akun). Wajib di dalam kunci."""
        nim = (nim or "").strip()
        self.auth._periksa_sesi(nim, sesi_token, self._sekarang())
        data = self.auth._muat()
        akun = data.get(nim)
        if not isinstance(akun, dict):
            raise AkunTidakDitemukan("Akun tidak ditemukan.")
        return data, akun

    def _admin(self, admin_nim: str, sesi_token: str) -> dict:
        """Peran dibaca ulang dari akun.json setiap aksi admin."""
        data, akun = self._akun_sesi(admin_nim, sesi_token)
        if _role(akun) != "admin":
            raise TidakBerwenang("Hanya admin yang boleh melakukan aksi ini.")
        return data

    @staticmethod
    def _target_mahasiswa(data: dict, nim: str, admin_nim: str) -> dict:
        nim = (nim or "").strip()
        akun = data.get(nim)
        if not isinstance(akun, dict):
            raise AkunTidakDitemukan("Akun mahasiswa tidak ditemukan.")
        if nim == admin_nim:
            raise TidakBerwenang("Admin tidak boleh meninjau akunnya sendiri.")
        if _role(akun) != "user":
            raise TidakBerwenang("Akun ini bukan akun mahasiswa.")
        return akun

    @staticmethod
    def _wajib_alasan(alasan: str, label: str = "Alasan") -> str:
        alasan = " ".join(str(alasan or "").split())
        if len(alasan) < MIN_ALASAN:
            raise KesalahanKTM(f"{label} wajib diisi (minimal {MIN_ALASAN} karakter).")
        return alasan[:200]

    # ------------------------------------------------------------------
    # Mahasiswa
    # ------------------------------------------------------------------
    def kirim_ktm(self, nim: str, sesi_token: str, path_gambar: str) -> str:
        """Mengunggah KTM. Hanya dari status UNVERIFIED atau REJECTED."""
        nim = (nim or "").strip()
        with self.auth._kunci:
            data, akun = self._akun_sesi(nim, sesi_token)
            if _role(akun) != "user":
                raise TidakBerwenang("Hanya akun mahasiswa yang mengunggah KTM.")
            if not akun.get("email_verified"):
                raise TidakBerwenang("Verifikasi email terlebih dahulu.")
            if akun.get("sengketa_nim"):
                raise TidakBerwenang(
                    "Akun sedang dalam sengketa NIM. Hubungi admin."
                )
            status = _status(akun)
            if status == STATUS_PENDING:
                raise StatusTidakSesuai("KTM Anda sedang ditinjau admin.")
            if status == STATUS_VERIFIED:
                raise StatusTidakSesuai("KTM Anda sudah terverifikasi.")

            nama_baru = proses_gambar_ktm(path_gambar, self.folder_ktm)
            nama_lama = str(akun.get("ktm_file") or "")
            akun["verification_status"] = STATUS_PENDING
            akun["ktm_file"] = nama_baru
            akun["ktm_diajukan"] = sekarang_iso()
            akun.pop("ktm_alasan_tolak", None)
            self._riwayat(akun, "AJUKAN", nim)
            try:
                self.auth._simpan(data)
            except Exception:
                self._hapus_file(nama_baru)
                raise
            if nama_lama and nama_lama != nama_baru:
                # Foto lama yang ditolak tidak perlu disimpan lebih lama.
                self._hapus_file(nama_lama)
        self._log(nim, "KTM_DIAJUKAN", nim)
        return nama_baru

    def info_ktm(self, nim: str) -> dict:
        """Status dan alasan penolakan terakhir untuk ditampilkan ke pemilik."""
        data = self.auth._muat()
        akun = data.get((nim or "").strip())
        if not isinstance(akun, dict):
            raise AkunTidakDitemukan("Akun tidak ditemukan.")
        return {
            "status": _status(akun),
            "alasan_tolak": str(akun.get("ktm_alasan_tolak") or ""),
            "sengketa": bool(akun.get("sengketa_nim")),
            "role": _role(akun),
        }

    def pastikan_boleh_membuat_laporan(self, nim: str, sesi_token: str) -> None:
        with self.auth._kunci:
            _, akun = self._akun_sesi(nim, sesi_token)
        if not boleh_membuat_laporan(akun):
            raise TidakBerwenang(
                "Laporan hanya dapat dibuat oleh mahasiswa dengan email "
                "terverifikasi dan KTM yang sudah diajukan/terverifikasi."
            )

    def pastikan_boleh_klaim(self, nim: str, sesi_token: str) -> None:
        with self.auth._kunci:
            _, akun = self._akun_sesi(nim, sesi_token)
        if not boleh_klaim_barang(akun):
            raise TidakBerwenang(
                "Hanya mahasiswa dengan KTM terverifikasi yang boleh mengklaim."
            )

    # ------------------------------------------------------------------
    # Admin
    # ------------------------------------------------------------------
    def daftar_mahasiswa(
        self,
        admin_nim: str,
        sesi_token: str,
        status: Iterable[str] | None = None,
        hanya_sengketa: bool = False,
    ) -> list[dict]:
        """Daftar ringkas akun mahasiswa untuk panel admin."""
        with self.auth._kunci:
            data = self._admin(admin_nim, sesi_token)
        filter_status = set(status) if status else None
        hasil = []
        for nim, akun in data.items():
            if not isinstance(akun, dict) or _role(akun) != "user":
                continue
            st = _status(akun)
            if filter_status and st not in filter_status:
                continue
            sengketa = akun.get("sengketa_nim")
            if hanya_sengketa and not sengketa:
                continue
            hasil.append({
                "nim": nim,
                "nama": str(akun.get("nama") or ""),
                "email": str(akun.get("email") or ""),
                "status": st,
                "diajukan": str(akun.get("ktm_diajukan") or ""),
                "alasan_tolak": str(akun.get("ktm_alasan_tolak") or ""),
                "ada_ktm": bool(akun.get("ktm_file")),
                "sengketa": (
                    str(sengketa.get("catatan") or "")
                    if isinstance(sengketa, dict) else ""
                ),
            })
        hasil.sort(key=lambda x: (x["diajukan"] or "~", x["nim"]))
        return hasil

    def path_ktm(self, admin_nim: str, sesi_token: str, nim: str) -> str | None:
        """Path foto KTM untuk ditampilkan di panel admin saja."""
        with self.auth._kunci:
            data = self._admin(admin_nim, sesi_token)
            akun = self._target_mahasiswa(data, nim, admin_nim.strip())
        path = self._path_file(str(akun.get("ktm_file") or ""))
        return path if path and os.path.isfile(path) else None

    def setujui(self, admin_nim: str, sesi_token: str, nim: str) -> None:
        admin_nim = (admin_nim or "").strip()
        with self.auth._kunci:
            data = self._admin(admin_nim, sesi_token)
            akun = self._target_mahasiswa(data, nim, admin_nim)
            if _status(akun) != STATUS_PENDING:
                raise StatusTidakSesuai("Hanya pengajuan PENDING yang dapat disetujui.")
            if akun.get("sengketa_nim"):
                raise StatusTidakSesuai("Selesaikan sengketa NIM terlebih dahulu.")
            akun["verification_status"] = STATUS_VERIFIED
            akun["ktm_ditinjau"] = sekarang_iso()
            akun["ktm_ditinjau_oleh"] = admin_nim
            akun.pop("ktm_alasan_tolak", None)
            self._riwayat(akun, "SETUJUI", admin_nim)
            self.auth._simpan(data)
        self._log(admin_nim, "KTM_DISETUJUI", nim.strip())

    def tolak(self, admin_nim: str, sesi_token: str, nim: str, alasan: str) -> None:
        admin_nim = (admin_nim or "").strip()
        alasan = self._wajib_alasan(alasan, "Alasan penolakan")
        with self.auth._kunci:
            data = self._admin(admin_nim, sesi_token)
            akun = self._target_mahasiswa(data, nim, admin_nim)
            if _status(akun) != STATUS_PENDING:
                raise StatusTidakSesuai("Hanya pengajuan PENDING yang dapat ditolak.")
            akun["verification_status"] = STATUS_REJECTED
            akun["ktm_ditinjau"] = sekarang_iso()
            akun["ktm_ditinjau_oleh"] = admin_nim
            akun["ktm_alasan_tolak"] = alasan
            self._riwayat(akun, "TOLAK", admin_nim, alasan)
            self.auth._simpan(data)
        self._log(admin_nim, "KTM_DITOLAK", nim.strip(), alasan)

    # ------------------------------------------------------------------
    # Sengketa kepemilikan NIM
    # ------------------------------------------------------------------
    def buka_sengketa(
        self, admin_nim: str, sesi_token: str, nim: str, catatan: str
    ) -> None:
        """Membekukan hak membuat laporan/klaim selama NIM disengketakan."""
        admin_nim = (admin_nim or "").strip()
        catatan = self._wajib_alasan(catatan, "Catatan sengketa")
        with self.auth._kunci:
            data = self._admin(admin_nim, sesi_token)
            akun = self._target_mahasiswa(data, nim, admin_nim)
            if akun.get("sengketa_nim"):
                raise StatusTidakSesuai("NIM ini sudah dalam sengketa.")
            akun["sengketa_nim"] = {
                "catatan": catatan,
                "oleh": admin_nim,
                "waktu": sekarang_iso(),
            }
            self._riwayat(akun, "BUKA_SENGKETA", admin_nim, catatan)
            self.auth._simpan(data)
        self._log(admin_nim, "SENGKETA_NIM_DIBUKA", nim.strip(), catatan)

    def pertahankan_akun(
        self, admin_nim: str, sesi_token: str, nim: str, catatan: str
    ) -> None:
        """Sengketa selesai: akun terbukti milik pemegang NIM sekarang."""
        admin_nim = (admin_nim or "").strip()
        catatan = self._wajib_alasan(catatan, "Catatan keputusan")
        with self.auth._kunci:
            data = self._admin(admin_nim, sesi_token)
            akun = self._target_mahasiswa(data, nim, admin_nim)
            if not akun.get("sengketa_nim"):
                raise StatusTidakSesuai("NIM ini tidak sedang disengketakan.")
            akun.pop("sengketa_nim", None)
            self._riwayat(akun, "PERTAHANKAN", admin_nim, catatan)
            self.auth._simpan(data)
        self._log(admin_nim, "SENGKETA_NIM_DIPERTAHANKAN", nim.strip(), catatan)

    def lepaskan_nim(
        self, admin_nim: str, sesi_token: str, nim: str, catatan: str
    ) -> None:
        """Sengketa selesai: akun bukan milik pemegang NIM asli.

        Data akun dipindah ke arsip privat (tanpa hash password), foto KTM
        dihapus, sesi akun dicabut, lalu NIM bebas didaftarkan pemilik asli.
        Hanya bisa setelah sengketa dibuka (dua langkah, mencegah salah klik).
        """
        admin_nim = (admin_nim or "").strip()
        nim = (nim or "").strip()
        catatan = self._wajib_alasan(catatan, "Catatan keputusan")
        with self.auth._kunci:
            data = self._admin(admin_nim, sesi_token)
            akun = self._target_mahasiswa(data, nim, admin_nim)
            if not akun.get("sengketa_nim"):
                raise StatusTidakSesuai("Buka sengketa terlebih dahulu.")

            arsip = {"versi": 1, "akun": []}
            if os.path.isfile(self.path_arsip):
                arsip = _baca_json(self.path_arsip, "Arsip sengketa tidak bisa dibaca.")
                if not isinstance(arsip.get("akun"), list):
                    arsip["akun"] = []
            salinan = {
                k: v for k, v in akun.items() if k not in ("hash", "salt", "ktm_file")
            }
            salinan["nim"] = nim
            salinan["dilepas"] = sekarang_iso()
            salinan["dilepas_oleh"] = admin_nim
            salinan["catatan_keputusan"] = catatan
            arsip["akun"].append(salinan)
            pastikan_folder(self.path_arsip)
            _tulis_json_atomic(self.path_arsip, arsip)

            nama_ktm = str(akun.get("ktm_file") or "")
            data.pop(nim, None)
            self.auth._simpan(data)
            for token, (pemilik, _) in list(self.auth._sesi.items()):
                if pemilik == nim:
                    self.auth._sesi.pop(token, None)
        self._hapus_file(nama_ktm)
        self._log(admin_nim, "SENGKETA_NIM_DILEPAS", nim, catatan)

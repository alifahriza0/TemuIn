"""Penyimpanan foto KTM privat; tidak memverifikasi keaslian KTM."""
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
def boleh_membuat_laporan(akun):
    return bool(akun.get("account_id")) and not akun.get("sengketa_nim") and akun.get("role", "user") != "admin"


def boleh_klaim_barang(akun):
    return boleh_membuat_laporan(akun)


class LayananKTM:
    def __init__(self, auth):
        self.auth = auth

    def pastikan_boleh_membuat_laporan(self, nim, sesi_token):
        with self.auth._kunci:
            self.auth._periksa_sesi(nim, sesi_token, self.auth._sekarang_epoch())
            akun = self.auth._muat().get(nim, {})
            if not boleh_membuat_laporan(akun):
                raise TidakBerwenang("Akun tidak dapat membuat laporan.")

    def pastikan_boleh_klaim(self, nim, sesi_token):
        self.pastikan_boleh_membuat_laporan(nim, sesi_token)

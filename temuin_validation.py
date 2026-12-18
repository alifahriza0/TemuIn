"""Validasi data pendaftaran TemuIn.

Modul ini murni aturan validasi: tidak membaca file, tidak memakai Pygame,
dan tidak menyimpan data. Semua fungsi mengembalikan pesan kesalahan dalam
Bahasa Indonesia, atau ``None`` bila nilai dianggap valid.
"""

from __future__ import annotations

import re
import unicodedata

PANJANG_NIM = 8
MIN_PASSWORD = 8
MAKS_PASSWORD = 128
MAKS_NAMA = 100
MAKS_EMAIL = 254

POLA_NIM = re.compile(r"^[0-9]{8}$")
POLA_EMAIL = re.compile(
    r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+"
    r"@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$"
)

# Tanda baca yang lazim dan sah di dalam nama orang.
TANDA_NAMA = set(" -'’.")


def normalisasi_email(email: str) -> str:
    """Email disimpan dalam bentuk huruf kecil tanpa spasi tepi."""
    return (email or "").strip().lower()


def validasi_nim(nim: str) -> str | None:
    """NIM harus tepat 8 digit ASCII."""
    if not nim or not str(nim).strip():
        return "NIM wajib diisi."
    if not POLA_NIM.fullmatch(str(nim).strip()):
        return "NIM harus terdiri dari tepat 8 angka."
    return None


def validasi_nama(nama: str) -> str | None:
    """Nama tidak boleh mengandung angka.

    Huruf Unicode, spasi, tanda hubung, apostrof, dan titik diperbolehkan.
    """
    teks = (nama or "").strip()
    if not teks:
        return "Nama lengkap wajib diisi."
    if len(teks) > MAKS_NAMA:
        return f"Nama lengkap maksimal {MAKS_NAMA} karakter."

    teks = unicodedata.normalize("NFC", teks)
    ada_huruf = False
    for karakter in teks:
        if karakter.isalpha():
            ada_huruf = True
            continue
        if karakter in TANDA_NAMA:
            continue
        if unicodedata.combining(karakter):
            continue
        if karakter.isdigit():
            return "Nama lengkap tidak boleh mengandung angka."
        return (
            "Nama lengkap hanya boleh berisi huruf, spasi, "
            "tanda hubung, apostrof, dan titik."
        )

    if not ada_huruf:
        return "Nama lengkap harus mengandung huruf."
    return None


def normalisasi_telepon(kontak: str) -> str | None:
    """Mengubah nomor Indonesia menjadi bentuk kanonik ``+628...``.

    Menerima awalan ``+62``, ``62``, ``0``, atau nomor lokal yang sudah
    dimulai dengan ``8``. Spasi, tanda hubung, titik, dan tanda kurung
    diabaikan. Mengembalikan ``None`` bila nomor tidak valid.
    """
    if not isinstance(kontak, str):
        return None

    """
    re.sub()	Mengganti karakter yang cocok
    ""	Menggantinya dengan string kosong
    strip() untuk hilangin 
    \s	Whitespace, termasuk spasi
    \-	Tanda hubung
    ( )	Tanda kurung
    .	Titik
    """
    bersih = re.sub(r"[\s\-().]", "", kontak.strip())
    if not bersih:
        return None

    if bersih.startswith("+"):
        if not bersih.startswith("+62"):
            return None
        sisa = bersih[3:]
    elif bersih.startswith("62"):
        sisa = bersih[2:]
    elif bersih.startswith("0"):
        sisa = bersih[1:]
    else:
        sisa = bersih

    if not sisa.isascii() or not sisa.isdigit():
        return None
    if not sisa.startswith("8"):
        return None
    if not 9 <= len(sisa) <= 12:
        return None
    return "+62" + sisa


def validasi_telepon(kontak: str) -> str | None:
    if not kontak or not str(kontak).strip():
        return "Nomor telepon wajib diisi."
    if normalisasi_telepon(str(kontak)) is None:
        return (
            "Nomor telepon tidak valid. Gunakan nomor Indonesia yang "
            "diawali 8 setelah +62, misalnya 081234567890."
        )
    return None


def validasi_email(email: str) -> str | None:
    teks = (email or "").strip()
    if not teks:
        return "Email wajib diisi."
    if len(teks) > MAKS_EMAIL:
        return f"Email maksimal {MAKS_EMAIL} karakter."
    if any(karakter.isspace() for karakter in teks):
        return "Email tidak boleh mengandung spasi."
    lokal, _, domain = teks.rpartition("@")
    if not lokal or not domain or "." not in domain:
        return "Format email tidak valid."
    if len(lokal) > 64:
        return "Bagian lokal email terlalu panjang."
    if not POLA_EMAIL.fullmatch(teks):
        return "Format email tidak valid."
    tld = domain.rsplit(".", 1)[-1]
    if len(tld) < 2 or not tld.isalpha():
        return "Format email tidak valid."
    return None


def validasi_password(password: str, konfirmasi: str) -> str | None:
    """Password baru minimal MIN_PASSWORD karakter dan harus sama dengan konfirmasi."""
    sandi = password or ""
    if len(sandi) < MIN_PASSWORD:
        return f"Password minimal {MIN_PASSWORD} karakter."
    if len(sandi) > MAKS_PASSWORD:
        return f"Password maksimal {MAKS_PASSWORD} karakter."
    if sandi != (konfirmasi or ""):
        return "Konfirmasi password tidak sama."
    return None


def validasi_registrasi(
    nama: str,
    nim: str,
    email: str,
    kontak: str,
    password: str,
    konfirmasi: str,
) -> str | None:
    """Memeriksa seluruh kolom registrasi dan mengembalikan error pertama."""
    for error in (
        validasi_nama(nama),
        validasi_nim(nim),
        validasi_email(email),
        validasi_telepon(kontak),
        validasi_password(password, konfirmasi),
    ):
        if error:
            return error
    return None

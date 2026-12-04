"""Bootstrap akun admin TemuIn secara lokal (tanpa kredensial bawaan).

Cara pakai (dari terminal di komputer yang menyimpan data aplikasi):

    python temuin_admin.py buat-admin

* Admin pertama boleh dibuat hanya jika belum ada admin sama sekali.
* Admin berikutnya wajib disetujui admin lama: skrip meminta ID dan
  password admin yang sudah ada.
* Password diketik lewat ``getpass`` (tidak tampil di layar, tidak masuk
  riwayat shell) dan disimpan sebagai hash PBKDF2, sama seperti akun lain.
* ID admin harus mengandung huruf (mis. ``admin01``) sehingga tidak pernah
  bentrok dengan NIM mahasiswa (8 digit angka).
* Skrip menolak berjalan tanpa terminal interaktif agar tidak bisa
  dipanggil diam-diam dari program lain.
"""

from __future__ import annotations

import argparse
import getpass
import os
import re
import sys

from temuin_auth import KesalahanAuth, LayananAuth, buat_account_id, hash_password
from temuin_otp import PenyimpananOTP
from temuin_storage import catat_aktivitas, sekarang_iso
from temuin_validation import validasi_nama, validasi_password

FOLDER_APP = os.path.dirname(os.path.abspath(__file__))
POLA_ID_ADMIN = re.compile(r"^(?=.*[a-z])[a-z0-9_]{4,20}$")


class BootstrapGagal(Exception):
    """Pembuatan admin ditolak."""


def validasi_id_admin(admin_id: str) -> str | None:
    if not POLA_ID_ADMIN.fullmatch(admin_id or ""):
        return (
            "ID admin 4-20 karakter huruf kecil/angka/garis bawah dan "
            "wajib mengandung minimal satu huruf."
        )
    return None


def ada_admin(auth: LayananAuth) -> bool:
    data = auth._muat()
    return any(
        isinstance(a, dict) and a.get("role") == "admin" for a in data.values()
    )


def buat_admin(
    auth: LayananAuth,
    admin_id: str,
    nama: str,
    password: str,
    konfirmasi: str,
    penyetuju_id: str = "",
    penyetuju_password: str = "",
    path_log: str | None = None,
) -> None:
    """Logika bootstrap yang dapat diuji tanpa terminal."""
    admin_id = (admin_id or "").strip().lower()
    nama = (nama or "").strip()
    for error in (
        validasi_id_admin(admin_id),
        validasi_nama(nama),
        validasi_password(password, konfirmasi),
    ):
        if error:
            raise BootstrapGagal(error)

    if ada_admin(auth):
        if not penyetuju_id or not penyetuju_password:
            raise BootstrapGagal(
                "Admin sudah ada. Admin baru wajib disetujui admin lama."
            )
        try:
            penyetuju = auth.masuk(penyetuju_id, penyetuju_password)
        except KesalahanAuth as error:
            raise BootstrapGagal(str(error)) from error
        if penyetuju.role != "admin":
            raise BootstrapGagal("Penyetuju bukan admin.")
    else:
        penyetuju_id = "bootstrap-lokal"

    with auth._kunci:
        data = auth._muat()
        if admin_id in data:
            raise BootstrapGagal("ID tersebut sudah dipakai.")
        salt = os.urandom(16).hex()
        data[admin_id] = {
            "account_id": buat_account_id(),
            "nama": nama,
            "kontak": "",
            "email": "",
            "email_verified": False,
            "verification_status": "UNVERIFIED",
            "role": "admin",
            "salt": salt,
            "hash": hash_password(password, salt),
            "dibuat": sekarang_iso(),
            "dibuat_oleh": penyetuju_id,
        }
        auth._simpan(data)

    try:
        catat_aktivitas(
            path_log or os.path.join(
                os.path.dirname(os.path.abspath(auth.path_akun)),
                "runtime", "activity_log.csv",
            ),
            penyetuju_id, "ADMIN_DIBUAT", "akun", admin_id,
        )
    except Exception:
        pass


def atur_petugas_interaktif(auth: LayananAuth) -> int:
    """Admin menetapkan / mencabut petugas penitipan (Phase 4).

    Petugas adalah akun mahasiswa individual yang ditugaskan ke lokasi
    penitipan resmi (id lokasi di temuin_peta, mis. "GKU 1", "DITSAMA").
    """
    from temuin_klaim import LayananKlaim
    from temuin_ktm import LayananKTM

    admin_id = input("ID admin: ").strip()
    password = getpass.getpass("Password admin: ")
    try:
        token = auth.masuk(admin_id, password).sesi_token
        klaim = LayananKlaim(auth, LayananKTM(auth))
        nim = input("NIM akun petugas: ").strip()
        lokasi = input("ID lokasi dipisah koma (kosong = cabut petugas): ").strip()
        if lokasi:
            klaim.tetapkan_petugas(admin_id, token, nim, lokasi.split(","))
            print("Petugas ditetapkan.")
        else:
            klaim.cabut_petugas(admin_id, token, nim)
            print("Penugasan petugas dicabut.")
    except (KesalahanAuth, OSError) as error:
        print(f"Gagal: {error}")
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Alat admin lokal TemuIn")
    parser.add_argument("perintah", choices=["buat-admin", "atur-petugas"])
    args = parser.parse_args(argv)

    if not sys.stdin.isatty():
        print("Perintah ini hanya bisa dijalankan dari terminal interaktif.")
        return 2

    auth = LayananAuth(
        os.path.join(FOLDER_APP, "akun.json"),
        PenyimpananOTP(os.path.join(FOLDER_APP, "runtime", "otp.json")),
        path_security=os.path.join(FOLDER_APP, "runtime", "security_state.json"),
    )
    if args.perintah == "atur-petugas":
        return atur_petugas_interaktif(auth)

    penyetuju_id = penyetuju_pw = ""
    if ada_admin(auth):
        print("Admin sudah ada. Masukkan kredensial admin lama untuk menyetujui.")
        penyetuju_id = input("ID admin penyetuju: ").strip()
        penyetuju_pw = getpass.getpass("Password admin penyetuju: ")

    admin_id = input("ID admin baru (mis. admin01): ").strip()
    nama = input("Nama admin: ").strip()
    password = getpass.getpass("Password (min. 15 karakter): ")
    konfirmasi = getpass.getpass("Ulangi password: ")
    try:
        buat_admin(
            auth, admin_id, nama, password, konfirmasi,
            penyetuju_id, penyetuju_pw,
        )
    except (BootstrapGagal, OSError) as error:
        print(f"Gagal: {error}")
        return 1
    print(f"Admin '{admin_id.lower()}' berhasil dibuat. Masuk lewat layar login.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Fixture sintetis untuk pengujian Phase 0.

Semua nama, NIM, kontak, dan deskripsi di sini fiktif. Tidak ada data
mahasiswa nyata, gambar KTM, password, atau kredensial.
"""

from __future__ import annotations

import csv
import os

KOLOM_PELAPORAN = [
    "nama_lengkap",
    "nim",
    "kontak",
    "ID",
    "kategori",
    "keyword",
    "deskripsi",
    "waktu",
    "loc_found",
    "loc_pick",
    "path_gambar",
    "status",
]

KOLOM_PENGADUAN = [
    "nama_lengkap",
    "nim",
    "kontak",
    "ID",
    "kategori",
    "keyword",
    "deskripsi",
    "waktu",
    "lokasi",
    "path_gambar",
    "status",
]

BARIS_PELAPORAN = [
    {
        "nama_lengkap": "Mahasiswa Uji Satu",
        "nim": "00000001",
        "kontak": "80000000001",
        "ID": "LTEST1",
        "kategori": "Dompet",
        "keyword": "Dompet Uji",
        "deskripsi": "Barang sintetis untuk pengujian.",
        "waktu": "01/01/2026 08.00",
        "loc_found": "GKU 1",
        "loc_pick": "Sekretariat Ditsama",
        "path_gambar": "uji_LTEST1.jpg",
        "status": "",
    },
    {
        "nama_lengkap": "Mahasiswa Uji Dua",
        "nim": "00000002",
        "kontak": "80000000002",
        "ID": "LTEST2",
        "kategori": "Elektronik",
        "keyword": "Powerbank Uji",
        "deskripsi": "Barang sintetis kedua.",
        "waktu": "02/01/2026 09.30",
        "loc_found": "Gedung E",
        "loc_pick": "GKU 1",
        "path_gambar": "uji_LTEST2.jpg",
        "status": "Dikembalikan",
    },
]

BARIS_PENGADUAN = [
    {
        "nama_lengkap": "Mahasiswa Uji Tiga",
        "nim": "00000003",
        "kontak": "80000000003",
        "ID": "ATEST1",
        "kategori": "Kunci",
        "keyword": "Kunci Uji",
        "deskripsi": "Laporan kehilangan sintetis.",
        "waktu": "03/01/2026 10.00",
        "lokasi": "GKU 2",
        "path_gambar": "uji_ATEST1.jpg",
        "status": "",
    },
    {
        "nama_lengkap": "Mahasiswa Uji Empat",
        "nim": "00000004",
        "kontak": "80000000004",
        "ID": "ATEST2",
        "kategori": "Buku",
        "keyword": "Buku Uji",
        "deskripsi": "Laporan kehilangan sintetis kedua.",
        "waktu": "04/01/2026 11.15",
        "lokasi": "GKU 3",
        "path_gambar": "uji_ATEST2.jpg",
        "status": "Dikembalikan",
    },
]


def tulis_csv_sintetis(
    folder: str,
    nama: str,
    kolom: list[str],
    baris: list[dict[str, str]],
) -> str:
    """Menulis fixture CSV tanpa memakai modul yang sedang diuji."""
    path = os.path.join(folder, nama)
    with open(path, "w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=kolom)
        writer.writeheader()
        for isi in baris:
            writer.writerow(isi)
    return path


def siapkan_data_sintetis(folder: str) -> tuple[str, str]:
    """Membuat kedua CSV sintetis di dalam folder yang diberikan."""
    temuan = tulis_csv_sintetis(folder, "pelaporan.csv", KOLOM_PELAPORAN, BARIS_PELAPORAN)
    aduan = tulis_csv_sintetis(folder, "pengaduan.csv", KOLOM_PENGADUAN, BARIS_PENGADUAN)
    return temuan, aduan

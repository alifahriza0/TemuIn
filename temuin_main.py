import csv
import math
import os
import shutil
import sys
import uuid
from datetime import datetime

import pygame
from PIL import Image

from temuin_login import (
    ABU_BORDER,
    ABU_TEKS,
    BIRU_AKSEN,
    BIRU_HOVER,
    BIRU_ITB,
    BIRU_MUDA,
    BIRU_TEKAN,
    HIJAU,
    HITAM,
    INPUT_BG,
    MERAH,
    PUTIH,
    TEKS_SUB,
    TEKS_UTAMA,
    UKURAN_JENDELA,
    UKURAN_MINIMUM,
    bayangan_lembut,
    buat_logo,
    bungkus_teks,
    font,
    potong_teks,
)

CLOCK = pygame.time.Clock()

# Warna tambahan sesuai infografis peta ITB Jatinangor & tema biru
LATAR_LUAR = (234, 240, 248)
PETA_BG_ATAS = (22, 34, 112)
PETA_BG_BAWAH = (22, 20, 84)
JALAN_KUNING = (244, 206, 62)
JALAN_TEPI = (186, 150, 32)
AIR_SITU = (165, 222, 248)
AIR_TEPI = (225, 245, 255)
GEDUNG_PUTIH = (244, 247, 252)
GEDUNG_BAYANG = (12, 16, 58)
KUNING_IKONIK = (245, 166, 35)
HIJAU_MAKAN = (46, 184, 114)
ABU_PARKIR = (195, 206, 224)

# Legenda kampus. Warna legenda DAN warna di peta mengambil konstanta yang sama
# (mis. Saraga memakai HIJAU_MAKAN karena termasuk "Olahraga"), jadi tidak bisa berbeda.
JUDUL_LEGENDA = "LEGENDA KAMPUS ITB"
ITEM_LEGENDA = [
    (GEDUNG_PUTIH, "Gedung Kuliah & Fasilitas"),
    (HIJAU_MAKAN, "Asrama, Kantin & Olahraga"),
    (KUNING_IKONIK, "Pos Ditsama & Spot Ikonik"),
    (AIR_SITU, "Situ 1 & Situ 2"),
]

# Warna marker data di atas peta
WARNA_MARKER_TEMUAN = (60, 220, 120)   # segitiga = barang ditemukan
WARNA_MARKER_ADUAN = (255, 90, 90)     # lingkaran = barang dicari/hilang
ORANYE_FILTER = (215, 130, 35)

KATEGORI_LIST = [
    "Elektronik", "ATK", "Dompet", "Kartu",
    "Pakaian & Aksesoris", "Kunci", "Alat Ibadah", "Wadah Konsumsi",
]
LOKASI_PENITIPAN = [
    "GKU 1", "GKU 2", "GKU 3", "Gedung A/E", "Gedung Utama", "Sekretariat Ditsama",
]

# ----------------------------------------------------------------------------
# DATA AWAL (fallback jika pelaporan.csv / pengaduan.csv belum ada di folder)
# ----------------------------------------------------------------------------
DATA_TEMUAN_DEFAULT = [
    {"nama_lengkap": "Atika", "nim": "13524012", "kontak": "82087322249", "ID": "LEFF1B", "kategori": "Dompet", "keyword": "Dompet Biru", "deskripsi": "Dompet warna biru tua yang memuat identitas pemilik", "waktu": "20/10/2026 10.00", "loc_found": "Area kampus Jatinangor", "loc_pick": "Sekretariat Ditsama", "path_gambar": "foto_pelaporan_LEFF1B.jpg"},
    {"nama_lengkap": "Aulia", "nim": "12825055", "kontak": "85046289201", "ID": "LF08AA", "kategori": "Pakaian & Aksesoris", "keyword": "Pouch Pink", "deskripsi": "Pouch make up warna pink", "waktu": "14/10/2026 11.00", "loc_found": "Lab Terpadu Coworking Space", "loc_pick": "Sekretariat Ditsama", "path_gambar": "foto_pelaporan_LF08AA.jpg"},
    {"nama_lengkap": "Ayu", "nim": "13123072", "kontak": "87144897096", "ID": "LF1234", "kategori": "Elektronik", "keyword": "Laptop Lenovo", "deskripsi": "Laptop Lenovo warna hitam", "waktu": "15/10/2026 14.00", "loc_found": "GKU 2", "loc_pick": "Sekretariat Ditsama", "path_gambar": "foto_pelaporan_LF1234.jpg"},
    {"nama_lengkap": "Ayuningtyas", "nim": "14425011", "kontak": "88131908110", "ID": "LF1BBE", "kategori": "Pakaian & Aksesoris", "keyword": "Jepit Rambut Hitam", "deskripsi": "Jepit rambut hitam ditemukan di sofa GKU 3", "waktu": "16/10/2026 15.30", "loc_found": "Sofa GKU 3", "loc_pick": "GKU 3", "path_gambar": "foto_pelaporan_LF1BBE.jpg"},
    {"nama_lengkap": "Azhar", "nim": "16026170", "kontak": "81331753929", "ID": "LF2548", "kategori": "Wadah Konsumsi", "keyword": "Tumbler Putih", "deskripsi": "Tumbler warna putih di Mushola Lab Terpadu", "waktu": "16/10/2026 12.30", "loc_found": "Mushola Lab Terpadu", "loc_pick": "Sekretariat Ditsama", "path_gambar": "foto_pelaporan_LF2548.jpg"},
    {"nama_lengkap": "Azmi", "nim": "16226200", "kontak": "86011980724", "ID": "LF54FA", "kategori": "Elektronik", "keyword": "Kalkulator Casio", "deskripsi": "Kalkulator Casio warna hitam", "waktu": "14/10/2026 13.00", "loc_found": "GKU 2", "loc_pick": "Sekretariat Ditsama", "path_gambar": "foto_pelaporan_LF54FA.jpg"},
    {"nama_lengkap": "Bagus", "nim": "15525055", "kontak": "88939059362", "ID": "LF5E84", "kategori": "Pakaian & Aksesoris", "keyword": "Kacamata Coklat", "deskripsi": "Kacamata bingkai coklat di Gedung E", "waktu": "15/10/2026 10.30", "loc_found": "Gedung E Ruang Kelas E2.9652", "loc_pick": "Sekretariat Ditsama", "path_gambar": "foto_pelaporan_LF5E84.jpg"},
    {"nama_lengkap": "Bahri", "nim": "18024054", "kontak": "89665992042", "ID": "LF680E", "kategori": "Elektronik", "keyword": "Flashdisk Hitam", "deskripsi": "Flashdisk warna hitam", "waktu": "15/10/2026 11.30", "loc_found": "Lab Terpadu", "loc_pick": "Sekretariat Ditsama", "path_gambar": "foto_pelaporan_LF680E.jpg"},
    {"nama_lengkap": "Darma", "nim": "19926020", "kontak": "85046289201", "ID": "LFA0B7", "kategori": "Kunci", "keyword": "Kunci Kost Sawerigading", "deskripsi": "Kunci kamar kost dengan gantungan", "waktu": "21/10/2026 13.30", "loc_found": "Dekat Gerbang Utama", "loc_pick": "Sekretariat Ditsama", "path_gambar": "foto_pelaporan_LFA0B7.jpg"},
    {"nama_lengkap": "Darmawan", "nim": "13123072", "kontak": "87144897096", "ID": "LFAA40", "kategori": "Elektronik", "keyword": "Laptop Asus", "deskripsi": "Laptop ASUS warna abu-abu", "waktu": "19/10/2026 09.30", "loc_found": "Ruang kelas GKU 1", "loc_pick": "Sekretariat Ditsama", "path_gambar": "foto_pelaporan_LFAA40.jpg"},
    {"nama_lengkap": "David", "nim": "14425011", "kontak": "88131908110", "ID": "LFB3CA", "kategori": "Wadah Konsumsi", "keyword": "Botol Minum Hitam", "deskripsi": "Botol minum hitam ditemukan saat UTS Kimia", "waktu": "10/10/2026 08.00", "loc_found": "Gedung A Ruang A2.9607", "loc_pick": "Sekretariat Ditsama", "path_gambar": "foto_pelaporan_LFB3CA.jpg"},
    {"nama_lengkap": "Fatmawati", "nim": "16926189", "kontak": "88738394621", "ID": "LFC6DF", "kategori": "Wadah Konsumsi", "keyword": "Botol Minum LocknLock", "deskripsi": "Botol minum LocknLock biru muda", "waktu": "19/10/2026 11.00", "loc_found": "GKU 1 Ruang 9679A", "loc_pick": "Sekretariat Ditsama", "path_gambar": "foto_pelaporan_LFC6DF.jpg"},
    {"nama_lengkap": "Reza", "nim": "19626202", "kontak": "12345", "ID": "L03514", "kategori": "ATK", "keyword": "Tas Hitam", "deskripsi": "Tas hitam merk Nike", "waktu": "10/10/26 16.00", "loc_found": "GKU 1", "loc_pick": "Gedung A/E", "path_gambar": "foto_pelaporan_L03514.png"},
    {"nama_lengkap": "Reza", "nim": "19626202", "kontak": "12931", "ID": "LEA890", "kategori": "ATK", "keyword": "Kotak Pensil Hitam", "deskripsi": "Kotak pensil hitam Joyko", "waktu": "10/11/26 11.00", "loc_found": "Rektorat", "loc_pick": "Gedung A/E", "path_gambar": "foto_pelaporan_LEA890.jpg"},
]

DATA_ADUAN_DEFAULT = [
    {"nama_lengkap": "Ema", "nim": "16426091", "kontak": "82087322249", "ID": "A5001B", "kategori": "Wadah Konsumsi", "keyword": "Tumbler Owala", "deskripsi": "Tumbler Owala warna pink 24oz", "waktu": "22/10/2026 07.50", "lokasi": "Labtek 1A / Lab Terpadu", "path_gambar": "foto_pengaduan_A5001B.jpg"},
    {"nama_lengkap": "Endah", "nim": "16226192", "kontak": "88131908110", "ID": "A5198D", "kategori": "Wadah Konsumsi", "keyword": "Botol Minum Ecentio", "deskripsi": "Botol minum Ecentio biru tosca", "waktu": "19/10/2026 16.00", "lokasi": "Toilet GKU 3 Lantai 2 / GOR Tennis", "path_gambar": "foto_pengaduan_A5198D.jpg"},
    {"nama_lengkap": "Endang", "nim": "15525051", "kontak": "81331753929", "ID": "A52318", "kategori": "Wadah Konsumsi", "keyword": "Tumbler Kopi Kenangan", "deskripsi": "Tumbler Kopi Kenangan biru tua", "waktu": "21/10/2026 10.00", "lokasi": "GKU 3 Lantai 2 Ruang 202", "path_gambar": "foto_pengaduan_A52318.jpg"},
    {"nama_lengkap": "Eni", "nim": "16226192", "kontak": "88738394621", "ID": "A52CA2", "kategori": "ATK", "keyword": "Kotak Pensil Biru", "deskripsi": "Kotak pensil biru muda logo sepeda", "waktu": "20/10/2026 13.30", "lokasi": "Gedung A Lantai 2 Ruang 9608", "path_gambar": "foto_pengaduan_A52CA2.jpg"},
    {"nama_lengkap": "Era", "nim": "16426091", "kontak": "83009025801", "ID": "A53FB6", "kategori": "Elektronik", "keyword": "Pen Tablet Infinix", "deskripsi": "Pen tablet merek Infinix putih", "waktu": "22/10/2026 19.01", "lokasi": "GKU 3 Ruang K302", "path_gambar": "foto_pengaduan_A53FB6.jpg"},
    {"nama_lengkap": "Erik", "nim": "15525057", "kontak": "86011980724", "ID": "A552CA", "kategori": "Kartu", "keyword": "KTM SBM", "deskripsi": "Kartu Tanda Mahasiswa Fakultas SBM", "waktu": "23/10/2026 14.00", "lokasi": "Lab Terpadu Rooftop", "path_gambar": "foto_pengaduan_A552CA.jpg"},
    {"nama_lengkap": "Fuad", "nim": "19025091", "kontak": "82087322249", "ID": "A578F3", "kategori": "Elektronik", "keyword": "Kipas Goojodoq", "deskripsi": "Kipas portabel Goojodoq putih", "waktu": "17/10/2026 10.00", "lokasi": "Auditorium Lantai 3 GKU 2", "path_gambar": "foto_pengaduan_A578F3.jpg"},
    {"nama_lengkap": "Galih", "nim": "19626201", "kontak": "85046289201", "ID": "A5827D", "kategori": "Elektronik", "keyword": "Charger Xiaomi", "deskripsi": "Charger Xiaomi warna putih", "waktu": "23/10/2026 10.00", "lokasi": "Gedung E Ruang E2.9652", "path_gambar": "foto_pengaduan_A5827D.jpg"},
    {"nama_lengkap": "Lisa", "nim": "14425011", "kontak": "83009025801", "ID": "A5BBBA", "kategori": "ATK", "keyword": "Binder Biru", "deskripsi": "Binder biru dengan nama pemilik", "waktu": "23/10/2026 11.00", "lokasi": "GKU 1 Ruang K1 9680A", "path_gambar": "foto_pengaduan_A5BBBA.jpg"},
    {"nama_lengkap": "Listya", "nim": "16026170", "kontak": "88019328867", "ID": "A5C544", "kategori": "Elektronik", "keyword": "Stylus Pen Lenovo", "deskripsi": "Stylus pen Lenovo warna hitam", "waktu": "21/10/2026 15.00", "lokasi": "GKU 2 Lantai 3 / Kantin GKU 2", "path_gambar": "foto_pengaduan_A5C544.jpg"},
    {"nama_lengkap": "Nasution", "nim": "14425011", "kontak": "82087322249", "ID": "A5F4F7", "kategori": "Kartu", "keyword": "KTM ITB", "deskripsi": "KTM ITB terjatuh saat OHU", "waktu": "05/09/2026 09.00", "lokasi": "GSG / Rektorat", "path_gambar": "foto_pengaduan_A5F4F7.jpg"},
    {"nama_lengkap": "Pradipta", "nim": "16926176", "kontak": "88738394621", "ID": "A6408A", "kategori": "Kartu", "keyword": "Kartu Parkir Asrama", "deskripsi": "Kartu parkir asrama nomor 502", "waktu": "20/10/2026 16.30", "lokasi": "Area Asrama", "path_gambar": "foto_pengaduan_A6408A.jpg"},
]

# ----------------------------------------------------------------------------
# ZONA LOKASI PADA INFOGRAFIS PETA ITB JATINANGOR (koordinat ternormalisasi 0..1)
# Disesuaikan dengan tata letak brosur infografis ITB Jatinangor
# ----------------------------------------------------------------------------
ZONA_PETA = [
    {
        "id": "GERBANG",
        "nama": "Gerbang Utama & Rektorat",
        "kode": "1 / 18",
        "pos": (0.72, 0.16),
        "rect": (0.63, 0.10, 0.18, 0.12),
        "warna": GEDUNG_PUTIH,
        "kata_kunci": ["gerbang", "rektorat", "gsg", "kampung geulis", "shuttle"],
    },
    {
        "id": "MASJID",
        "nama": "Masjid Al-Jabbar & Parkir",
        "kode": "28",
        "pos": (0.31, 0.23),
        "rect": (0.24, 0.18, 0.14, 0.10),
        "warna": GEDUNG_PUTIH,
        "kata_kunci": ["masjid", "al-jabbar", "parkir"],
    },
    {
        "id": "GKU 1",
        "nama": "GKU 1 (Gedung Kuliah Umum 1)",
        "kode": "GKU 1",
        "pos": (0.53, 0.53),   # ditukar dengan GKU 2 (sebelumnya juga ditukar dengan Lab Terpadu)
        "rect": (0.47, 0.49, 0.12, 0.08),
        "warna": GEDUNG_PUTIH,
        "kata_kunci": ["gku 1"],
    },
    {
        "id": "GKU 2",
        "nama": "GKU 2 & Kantin Al-Wasath",
        "kode": "GKU 2",
        "pos": (0.62, 0.49),   # ditukar dengan GKU 1
        "rect": (0.56, 0.44, 0.13, 0.10),
        "warna": GEDUNG_PUTIH,
        "kata_kunci": ["gku 2", "al-wasath", "kantin gku 2"],
    },
    {
        "id": "GKU 3",
        "nama": "GKU 3 & Gedung C/D",
        "kode": "GKU 3",
        "pos": (0.33, 0.56),
        "rect": (0.26, 0.50, 0.13, 0.12),
        "warna": GEDUNG_PUTIH,
        "kata_kunci": ["gku 3", "gedung c", "gedung d"],
    },
    {
        "id": "LAB TERPADU",
        "nama": "Lab Terpadu (K, L, H)",
        "kode": "LAB",
        "pos": (0.48, 0.43),   # posisi lama GKU 1
        "rect": (0.42, 0.39, 0.12, 0.08),
        "warna": GEDUNG_PUTIH,
        "kata_kunci": ["lab terpadu", "labtek", "mushola"],
    },
    {
        "id": "GEDUNG A/E",
        "nama": "Gedung A, E, F & FTI",
        "kode": "A / E",
        "pos": (0.55, 0.64),
        "rect": (0.48, 0.59, 0.15, 0.10),
        "warna": GEDUNG_PUTIH,
        "kata_kunci": ["gedung a", "gedung e", "gedung f", "fti"],
    },
    {
        "id": "DITSAMA",
        "nama": "Sekretariat Ditsama / Gedung Utama",
        "kode": "30",
        "pos": (0.46, 0.62),
        "rect": (0.41, 0.58, 0.09, 0.08),
        "warna": KUNING_IKONIK,
        "kata_kunci": ["ditsama", "gedung utama", "tempat jj"],
    },
    {
        "id": "ASRAMA",
        "nama": "Area Asrama (TB 1 - TB 5)",
        "kode": "TB",
        "pos": (0.45, 0.75),
        "rect": (0.36, 0.70, 0.18, 0.10),
        "warna": HIJAU_MAKAN,
        "kata_kunci": ["asrama", "tokema", "tb 1", "tb 2", "tb 3", "tb 5"],
    },
    {
        "id": "SARAGA",
        "nama": "Saraga & Lapangan Bola",
        "kode": "24",
        "pos": (0.56, 0.87),
        "rect": (0.48, 0.81, 0.16, 0.11),
        "warna": HIJAU_MAKAN,
        "kata_kunci": ["saraga", "lapangan", "gor", "tennis"],
    },
]

# Label singkat untuk chip filter (kode angka pada peta kurang jelas bagi pengguna)
LABEL_CHIP = {
    "GERBANG": "Gerbang",
    "MASJID": "Masjid",
    "GKU 1": "GKU 1",
    "GKU 2": "GKU 2",
    "GKU 3": "GKU 3",
    "LAB TERPADU": "Lab Terpadu",
    "GEDUNG A/E": "Gedung A/E",
    "DITSAMA": "Ditsama",
    "ASRAMA": "Asrama",
    "SARAGA": "Saraga",
}


def deteksi_zona_dari_teks(teks_lokasi):
    t = (teks_lokasi or "").lower()
    for z in ZONA_PETA:
        if any(k in t for k in z["kata_kunci"]):
            return z
    return None


# ----------------------------------------------------------------------------
# HELPER DATA UNTUK PETA INTERAKTIF (marker, filter waktu, pencocokan)
# ----------------------------------------------------------------------------
def umur_hari(teks_waktu):
    """Umur laporan dalam hari; None jika format waktu tidak dikenali."""
    for fmt in ("%d/%m/%Y %H.%M", "%d/%m/%y %H.%M"):
        try:
            return (datetime.now() - datetime.strptime((teks_waktu or "").strip(), fmt)).days
        except ValueError:
            continue
    return None


def lolos_waktu(item, rentang_hari):
    """rentang_hari 0 = semua waktu. Data dengan waktu tak terbaca tetap ditampilkan."""
    if rentang_hari <= 0:
        return True
    u = umur_hari(item.get("waktu"))
    return u is None or u <= rentang_hari


def masih_aktif(item):
    """Laporan yang sudah ditandai 'Dikembalikan' tidak lagi tampil di peta / browse."""
    return item.get("status", "Aktif") != "Dikembalikan"


def status_laporan(tipe, item, temuan_aktif):
    """Label status + warna untuk halaman 'My reports & status'."""
    if not masih_aktif(item):
        return "Dikembalikan", HIJAU
    if tipe == "Aduan":
        z = deteksi_zona_dari_teks(item.get("lokasi", ""))
        total, _ = hitung_kecocokan(item.get("kategori"), z, temuan_aktif, "loc_found")
        if total:
            return "Ada kecocokan", ORANYE_FILTER
        return "Masih dicari", ABU_TEKS
    return "Menunggu pemilik", BIRU_AKSEN


def hitung_marker(daftar_temuan, daftar_aduan):
    """Mengelompokkan item per zona -> {id_zona: [jumlah_temuan, jumlah_aduan]} (clustering)."""
    hasil = {}
    for it in daftar_temuan:
        z = deteksi_zona_dari_teks(it.get("loc_found", ""))
        if z:
            hasil.setdefault(z["id"], [0, 0])[0] += 1
    for it in daftar_aduan:
        z = deteksi_zona_dari_teks(it.get("lokasi", ""))
        if z:
            hasil.setdefault(z["id"], [0, 0])[1] += 1
    return hasil


def hitung_kecocokan(kategori, zona, daftar, kunci_lokasi):
    """Mengembalikan (jumlah sekategori, jumlah sekategori + zona yang sama)."""
    total = sama = 0
    for it in daftar:
        if it.get("kategori") != kategori:
            continue
        total += 1
        z_it = deteksi_zona_dari_teks(it.get(kunci_lokasi, ""))
        if zona is not None and z_it is not None and z_it["id"] == zona["id"]:
            sama += 1
    return total, sama


def gambar_marker(surface, bentuk, x, y, jumlah, s, r=None):
    """Segitiga hijau = ditemukan, lingkaran merah = dicari. jumlah=None -> tanpa angka."""
    r = r or max(8, int(11 * s))
    if bentuk == "temuan":
        pts = [(x, y - r), (x - r, y + int(r * 0.8)), (x + r, y + int(r * 0.8))]
        pygame.draw.polygon(surface, WARNA_MARKER_TEMUAN, pts)
        pygame.draw.polygon(surface, PUTIH, pts, 2)
        ty = y + int(r * 0.2)
        warna_teks = HITAM
    else:
        pygame.draw.circle(surface, WARNA_MARKER_ADUAN, (x, y), r)
        pygame.draw.circle(surface, PUTIH, (x, y), r, 2)
        ty = y
        warna_teks = PUTIH
    if jumlah is not None:
        t = font(max(9, int(11 * s)), True).render(str(jumlah), True, warna_teks)
        surface.blit(t, (x - t.get_width() // 2, ty - t.get_height() // 2))


# ----------------------------------------------------------------------------
# BACA / SIMPAN CSV (kompatibel dengan pelaporan.csv & pengaduan.csv asli)
# ----------------------------------------------------------------------------
def generate_id(list_data, mode):
    """ID unik: huruf awal L (Pelaporan) / A (Pengaduan) + 5 karakter dari uuid1.
    list_data boleh berupa list of dict (dipakai program ini) atau DataFrame pandas."""
    prefix = "L" if mode == "Pelaporan" else "A"
    if hasattr(list_data, "columns"):  # pandas DataFrame
        sudah_ada = {str(x).upper() for x in list_data["ID"]}
    else:
        sudah_ada = {str(d.get("ID", "")).upper() for d in list_data}

    id_baru = (prefix + str(uuid.uuid1())[0:5]).upper()
    # Ulangi jika ID sudah ada di database
    while id_baru in sudah_ada:
        id_baru = (prefix + str(uuid.uuid1())[0:5]).upper()
    return id_baru


def muat_data_csv():
    folder = os.path.dirname(os.path.abspath(__file__))
    path_pelaporan = os.path.join(folder, "pelaporan.csv")
    path_pengaduan = os.path.join(folder, "pengaduan.csv")

    temuan = []
    if os.path.isfile(path_pelaporan):
        try:
            with open(path_pelaporan, mode="r", encoding="utf-8", newline="") as f:
                for row in csv.DictReader(f):
                    if row.get("ID"):
                        temuan.append(dict(row))
        except Exception:
            temuan = [dict(x) for x in DATA_TEMUAN_DEFAULT]
    else:
        temuan = [dict(x) for x in DATA_TEMUAN_DEFAULT]

    aduan = []
    if os.path.isfile(path_pengaduan):
        try:
            with open(path_pengaduan, mode="r", encoding="utf-8", newline="") as f:
                for row in csv.DictReader(f):
                    if row.get("ID"):
                        aduan.append(dict(row))
        except Exception:
            aduan = [dict(x) for x in DATA_ADUAN_DEFAULT]
    else:
        aduan = [dict(x) for x in DATA_ADUAN_DEFAULT]

    return temuan, aduan


def simpan_data_csv(temuan, aduan):
    folder = os.path.dirname(os.path.abspath(__file__))
    path_pelaporan = os.path.join(folder, "pelaporan.csv")
    path_pengaduan = os.path.join(folder, "pengaduan.csv")

    field_temuan = [
        "nama_lengkap", "nim", "kontak", "ID", "kategori",
        "keyword", "deskripsi", "waktu", "loc_found", "loc_pick", "path_gambar", "status",
    ]
    field_aduan = [
        "nama_lengkap", "nim", "kontak", "ID", "kategori",
        "keyword", "deskripsi", "waktu", "lokasi", "path_gambar", "status",
    ]
    try:
        with open(path_pelaporan, mode="w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=field_temuan, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(temuan)
        with open(path_pengaduan, mode="w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=field_aduan, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(aduan)
    except Exception:
        pass


# ----------------------------------------------------------------------------
# GAMBAR: cari, muat (cache), skala, pilih file
# ----------------------------------------------------------------------------
EKSTENSI_GAMBAR = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp")
_CACHE_ASLI = {}
_CACHE_SKALA = {}


# Foto disimpan di dua folder (di sebelah file program):
#   gambar_pelaporan/foto_pelaporan_<ID>.<ext>   (ID diawali L)
#   gambar_pengaduan/foto_pengaduan_<ID>.<ext>   (ID diawali A)
# ID = 6 karakter terakhir pada nama file (sebelum ekstensi).
FOLDER_GAMBAR = {"pelaporan": "gambar_pelaporan", "pengaduan": "gambar_pengaduan"}
_INDEKS_GAMBAR = {}
_WAKTU_INDEKS = {}


def _folder_program():
    return os.path.dirname(os.path.abspath(__file__))


def indeks_gambar(jenis, ulang=False):
    """Peta {ID: path file} dari isi folder gambar_<jenis>/ (dibangun sekali, di-cache)."""
    if ulang or jenis not in _INDEKS_GAMBAR:
        indeks = {}
        folder = os.path.join(_folder_program(), FOLDER_GAMBAR[jenis])
        if os.path.isdir(folder):
            for nama in sorted(os.listdir(folder)):
                base, ext = os.path.splitext(nama)
                if ext.lower() in EKSTENSI_GAMBAR and len(base) >= 6:
                    indeks[base[-6:].upper()] = os.path.join(folder, nama)
        _INDEKS_GAMBAR[jenis] = indeks
        _WAKTU_INDEKS[jenis] = pygame.time.get_ticks() / 1000.0
    return _INDEKS_GAMBAR[jenis]


def cari_path_gambar(nama):
    """Mencari file dari nama/path (path penuh, folder program, atau kedua folder gambar)."""
    if not nama or nama == "-":
        return None
    if os.path.isabs(nama) and os.path.isfile(nama):
        return nama
    folder = _folder_program()
    kandidat = [os.path.join(folder, nama)] + [
        os.path.join(folder, sub, nama) for sub in FOLDER_GAMBAR.values()]
    for k in kandidat:
        if os.path.isfile(k):
            return k
    return None


def cari_gambar_item(item, tipe):
    """Foto sebuah laporan/aduan: dari kolom path_gambar, jika tidak ada cari lewat ID di folder."""
    jenis = "pelaporan" if tipe == "Temuan" else "pengaduan"
    path = cari_path_gambar(item.get("path_gambar"))
    if path:
        return path
    id_item = str(item.get("ID", "")).strip().upper()
    if not id_item:
        return None
    indeks = indeks_gambar(jenis)
    # file bisa ditambahkan dari luar saat program jalan: muat ulang indeks sesekali
    if id_item not in indeks and pygame.time.get_ticks() / 1000.0 - _WAKTU_INDEKS.get(jenis, 0) > 3:
        indeks = indeks_gambar(jenis, ulang=True)
    return indeks.get(id_item)



def muat_gambar(path):
    """Memuat gambar menggunakan Pillow, lalu mengubahnya menjadi Pygame Surface."""
    if not path:
        return None

    if path in _CACHE_ASLI:
        return _CACHE_ASLI[path]

    surf = None

    try:
        with Image.open(path) as image:
            image = image.convert("RGBA")

            surf = pygame.image.frombytes(
                image.tobytes(),
                image.size,
                "RGBA"
            )

        terbesar = max(surf.get_size())

        if terbesar > 1400:
            k = 1400 / terbesar
            surf = pygame.transform.smoothscale(
                surf,
                (
                    max(1, int(surf.get_width() * k)),
                    max(1, int(surf.get_height() * k))
                )
            )

    except Exception as e:
        print(f"Gagal memuat gambar {path}: {e}")
        surf = None

    _CACHE_ASLI[path] = surf
    return surf



def gambar_skala_fit(path, surf, w, h):
    """Skala gambar agar muat di w x h dengan rasio asli (di-cache)."""
    kunci = (path, w, h)
    if kunci not in _CACHE_SKALA:
        if len(_CACHE_SKALA) > 60:
            _CACHE_SKALA.clear()
        sw, sh = surf.get_size()
        k = min(w / sw, h / sh)
        _CACHE_SKALA[kunci] = pygame.transform.smoothscale(
            surf, (max(1, int(sw * k)), max(1, int(sh * k))))
    return _CACHE_SKALA[kunci]


def gambar_ke_kotak(surface, path, box, s):
    """Menggambar foto (fit) di dalam kotak. Return True jika foto berhasil ditampilkan."""
    rad = int(12 * s)
    pygame.draw.rect(surface, INPUT_BG, box, border_radius=rad)
    surf = muat_gambar(path) if path else None
    if surf is not None:
        img = gambar_skala_fit(path, surf, max(10, box.w - 8), max(10, box.h - 8))
        surface.blit(img, img.get_rect(center=box.center))
    else:
        t = font(max(9, int(12 * s))).render("Tidak ada foto", True, ABU_TEKS)
        surface.blit(t, (box.centerx - t.get_width() // 2, box.centery - t.get_height() // 2))
    pygame.draw.rect(surface, BIRU_AKSEN, box, 2, border_radius=rad)
    return surf is not None


def pilih_file_gambar():
    """Dialog pilih file. Return (path, tersedia). path kosong = dibatalkan."""
    try:
        import tkinter as tk
        from tkinter import filedialog
    except Exception:
        return None, False
    try:
        root = tk.Tk()
        root.withdraw()
        try:
            root.attributes("-topmost", True)
        except Exception:
            pass
        path = filedialog.askopenfilename(
            title="Pilih foto barang",
            filetypes=[("Gambar", "*.png *.jpg *.jpeg *.bmp *.gif *.webp"), ("Semua file", "*.*")],
        )
        root.destroy()
        return (path or ""), True
    except Exception:
        return None, False


def simpan_foto(path_sumber, new_id, jenis):
    """Menyalin foto ke gambar_<jenis>/ dengan nama foto_<jenis>_<ID>.<ext>. Return nama file / None."""
    try:
        folder = os.path.join(_folder_program(), FOLDER_GAMBAR[jenis])
        os.makedirs(folder, exist_ok=True)
        ext = os.path.splitext(path_sumber)[1].lower() or ".jpg"
        nama = f"foto_{jenis}_{new_id}{ext}"
        shutil.copy2(path_sumber, os.path.join(folder, nama))
        indeks_gambar(jenis, ulang=True)
        return nama
    except Exception:
        return None


# ----------------------------------------------------------------------------
# WIDGET DROPDOWN (kotak pilihan + daftar yang bisa di-scroll)
# ----------------------------------------------------------------------------
class Dropdown:
    def __init__(self, label, opsi):
        self.label = label
        self.opsi = list(opsi)
        self.rect = pygame.Rect(0, 0, 0, 0)
        self.rect_list = pygame.Rect(0, 0, 0, 0)
        self.terbuka = False
        self.scroll = 0
        self.baris_h = 26
        self.maks_baris = 6

    def n_tampil(self):
        return min(self.maks_baris, len(self.opsi))

    def hitung_list(self, s, batas_kanan, lebar_min):
        self.baris_h = max(18, int(26 * s))
        lw = max(self.rect.w, int(lebar_min * s))
        lx = min(self.rect.x, batas_kanan - lw)
        self.rect_list = pygame.Rect(lx, self.rect.bottom + 2, lw, self.n_tampil() * self.baris_h + 8)
        self.scroll = max(0, min(self.scroll, len(self.opsi) - self.n_tampil()))

    def opsi_di(self, pos):
        if not self.rect_list.collidepoint(pos):
            return None
        baris = (pos[1] - self.rect_list.y - 4) // self.baris_h
        if baris < 0 or baris >= self.n_tampil():
            return None
        idx = baris + self.scroll
        return idx if idx < len(self.opsi) else None

    def gulir(self, dy):
        maks = max(0, len(self.opsi) - self.n_tampil())
        self.scroll = max(0, min(maks, self.scroll - dy))

    def draw_kotak(self, surface, s, teks_terpilih):
        f_lbl = font(13 * s, True)
        f_in = font(14 * s)
        surface.blit(f_lbl.render(self.label, True, HITAM), (self.rect.x, self.rect.y - int(19 * s)))
        rad = int(8 * s)
        pygame.draw.rect(surface, PUTIH if self.terbuka else INPUT_BG, self.rect, border_radius=rad)
        pygame.draw.rect(surface, BIRU_AKSEN if self.terbuka else ABU_BORDER, self.rect, 2, border_radius=rad)
        pad = int(10 * s)
        teks = potong_teks(teks_terpilih, f_in, self.rect.w - 2 * pad - int(20 * s))
        surface.blit(f_in.render(teks, True, HITAM), (self.rect.x + pad, self.rect.centery - f_in.get_height() // 2))
        ax, ay, r = self.rect.right - int(16 * s), self.rect.centery, max(3, int(5 * s))
        if self.terbuka:
            pts = [(ax - r, ay + r // 2), (ax + r, ay + r // 2), (ax, ay - r // 2 - 1)]
        else:
            pts = [(ax - r, ay - r // 2), (ax + r, ay - r // 2), (ax, ay + r // 2 + 1)]
        pygame.draw.polygon(surface, BIRU_AKSEN, pts)

    def draw_list(self, surface, s, idx_terpilih, mouse_pos):
        if not self.terbuka:
            return
        rad = int(8 * s)
        pygame.draw.rect(surface, (196, 206, 226), self.rect_list.move(0, int(4 * s)), border_radius=rad)
        pygame.draw.rect(surface, PUTIH, self.rect_list, border_radius=rad)
        pygame.draw.rect(surface, BIRU_AKSEN, self.rect_list, 2, border_radius=rad)
        f_op = font(13 * s)
        for baris in range(self.n_tampil()):
            idx = baris + self.scroll
            r_row = pygame.Rect(self.rect_list.x + 4, self.rect_list.y + 4 + baris * self.baris_h,
                                self.rect_list.w - 14, self.baris_h)
            if idx == idx_terpilih:
                pygame.draw.rect(surface, (214, 228, 252), r_row, border_radius=int(6 * s))
            elif r_row.collidepoint(mouse_pos):
                pygame.draw.rect(surface, (236, 243, 254), r_row, border_radius=int(6 * s))
            teks = potong_teks(self.opsi[idx], f_op, r_row.w - int(16 * s))
            surface.blit(f_op.render(teks, True, BIRU_ITB if idx == idx_terpilih else HITAM),
                         (r_row.x + int(8 * s), r_row.centery - f_op.get_height() // 2))
        if len(self.opsi) > self.n_tampil():  # scrollbar tipis
            tinggi_track = self.rect_list.h - 8
            tinggi_thumb = max(int(14 * s), int(tinggi_track * self.n_tampil() / len(self.opsi)))
            maks = len(self.opsi) - self.n_tampil()
            y_thumb = self.rect_list.y + 4 + int((tinggi_track - tinggi_thumb) * (self.scroll / maks))
            pygame.draw.rect(surface, ABU_BORDER,
                             (self.rect_list.right - int(8 * s), y_thumb, int(4 * s), tinggi_thumb),
                             border_radius=int(2 * s))


# ----------------------------------------------------------------------------
# GENERATOR PETA INFOGRAFIS ITB JATINANGOR (Resolusi Tinggi untuk Zoom Halus)
# ----------------------------------------------------------------------------
def buat_kanvas_peta_infografis(w=1100, h=1240):
    """Menggambar ulang peta kampus ITB Jatinangor sesuai infografis & tema biru."""
    surf = pygame.Surface((w, h))

    # 1. Gradasi latar biru royal sesuai brosur infografis ITB Jatinangor
    for y in range(h):
        t = y / max(1, h - 1)
        r = int(PETA_BG_ATAS[0] * (1 - t) + PETA_BG_BAWAH[0] * t)
        g = int(PETA_BG_ATAS[1] * (1 - t) + PETA_BG_BAWAH[1] * t)
        b = int(PETA_BG_ATAS[2] * (1 - t) + PETA_BG_BAWAH[2] * t)
        pygame.draw.line(surf, (r, g, b), (0, y), (w, y))

    # Grid koordinat tipis khas peta infografis
    for gx in range(0, w, 55):
        pygame.draw.line(surf, (34, 48, 128), (gx, 0), (gx, h), 1)
    for gy in range(0, h, 55):
        pygame.draw.line(surf, (34, 48, 128), (0, gy), (w, gy), 1)

    px = lambda nx: int(nx * w)
    py = lambda ny: int(ny * h)
    k = w / 1100  # skala teks & garis agar tetap proporsional bila ukuran kanvas diubah

    # 2. Batas kawasan kampus (kontur biru lebih terang)
    batas_kampus = [
        (px(0.16), py(0.08)), (px(0.86), py(0.08)), (px(0.88), py(0.45)),
        (px(0.84), py(0.75)), (px(0.68), py(0.95)), (px(0.40), py(0.94)),
        (px(0.22), py(0.72)), (px(0.18), py(0.32)),
    ]
    pygame.draw.polygon(surf, (28, 52, 145), batas_kampus)
    pygame.draw.polygon(surf, (68, 118, 210), batas_kampus, 3)

    # 3. Situ 1 (kanan tengah - memanjang) & Situ 2 (dekat gerbang atas)
    situ2 = pygame.Rect(px(0.56), py(0.11), px(0.11), py(0.08))
    pygame.draw.ellipse(surf, AIR_TEPI, situ2.inflate(10, 10))
    pygame.draw.ellipse(surf, AIR_SITU, situ2)

    situ1_pts = [
        (px(0.75), py(0.42)), (px(0.82), py(0.44)), (px(0.84), py(0.56)),
        (px(0.81), py(0.69)), (px(0.76), py(0.67)), (px(0.74), py(0.53)),
    ]
    pygame.draw.polygon(surf, AIR_TEPI, situ1_pts)
    pygame.draw.polygon(surf, AIR_SITU, [(x + 3, y + 3) for x, y in situ1_pts])

    # 4. Jalan Raya Utama (Jl. Bandung - Palimanan di atas) & Jaringan Jalan Kuning
    pygame.draw.rect(surf, (44, 62, 130), (0, py(0.035), w, py(0.038)))
    pygame.draw.line(surf, (140, 175, 235), (0, py(0.035)), (w, py(0.035)), 2)
    pygame.draw.line(surf, (140, 175, 235), (0, py(0.073)), (w, py(0.073)), 2)

    jaringan_jalan = [
        # Masuk dari Gerbang Utama -> Bundaran -> Poros Tengah
        [(px(0.76), py(0.073)), (px(0.72), py(0.16)), (px(0.63), py(0.24)), (px(0.62), py(0.35))],
        # Lingkar Barat menuju Masjid Al-Jabbar & GKU 3
        [(px(0.62), py(0.26)), (px(0.36), py(0.29)), (px(0.30), py(0.46)), (px(0.26), py(0.58)), (px(0.36), py(0.75))],
        # Poros Tengah Kawasan Kuliah (Lab Terpadu - GKU 1 - Gedung A/E - Asrama)
        [(px(0.62), py(0.35)), (px(0.54), py(0.45)), (px(0.50), py(0.58)), (px(0.45), py(0.72)), (px(0.48), py(0.84))],
        # Cabang GKU 2 & Lingkar Timur Situ 1
        [(px(0.62), py(0.35)), (px(0.68), py(0.48)), (px(0.68), py(0.68)), (px(0.62), py(0.78)), (px(0.45), py(0.72))],
        # Penghubung GKU 3 ke GKU 2
        [(px(0.30), py(0.54)), (px(0.50), py(0.56)), (px(0.68), py(0.54))],
    ]
    for jalur in jaringan_jalan:
        pygame.draw.lines(surf, JALAN_TEPI, False, jalur, 18)
        pygame.draw.lines(surf, JALAN_KUNING, False, jalur, 12)

    # Bundaran Utama (Robot Ambatron #33)
    pygame.draw.circle(surf, JALAN_TEPI, (px(0.62), py(0.26)), 24)
    pygame.draw.circle(surf, JALAN_KUNING, (px(0.62), py(0.26)), 19)
    pygame.draw.circle(surf, PETA_BG_ATAS, (px(0.62), py(0.26)), 9)

    # 5. Lapangan Bola & Jogging Track Saraga (#24)
    saraga_rect = pygame.Rect(px(0.49), py(0.81), px(0.14), py(0.10))
    pygame.draw.rect(surf, (230, 245, 235), saraga_rect.inflate(8, 8), border_radius=14)
    pygame.draw.rect(surf, HIJAU_MAKAN, saraga_rect, border_radius=10)  # = warna legenda (Olahraga)
    pygame.draw.rect(surf, PUTIH, saraga_rect.inflate(-14, -14), 2)
    pygame.draw.line(surf, PUTIH, (saraga_rect.centerx, saraga_rect.top + 7),
                     (saraga_rect.centerx, saraga_rect.bottom - 7), 2)

    # 6. Gambar blok-blok gedung sesuai infografis
    blok_gedung = [
        # (x, y, w, h, warna)
        (0.66, 0.12, 0.11, 0.06, GEDUNG_PUTIH),   # Gerbang / Rektorat
        (0.26, 0.19, 0.10, 0.07, GEDUNG_PUTIH),   # Masjid Al-Jabbar
        (0.43, 0.39, 0.10, 0.06, GEDUNG_PUTIH),   # Lab Terpadu K, L, H (posisi lama GKU 1)
        (0.48, 0.49, 0.10, 0.06, GEDUNG_PUTIH),   # GKU 1 (ditukar dengan GKU 2)
        (0.28, 0.51, 0.09, 0.09, GEDUNG_PUTIH),   # GKU 3 / Ged C & D
        (0.57, 0.45, 0.10, 0.08, GEDUNG_PUTIH),   # GKU 2 (ditukar dengan GKU 1)
        (0.49, 0.60, 0.12, 0.07, GEDUNG_PUTIH),   # Gedung A, E, F, FTI
        (0.42, 0.59, 0.06, 0.05, KUNING_IKONIK),  # Ditsama / Tempat JJ
        (0.38, 0.71, 0.15, 0.07, HIJAU_MAKAN),    # Area Asrama TB 1-5
    ]
    for bx, by, bw, bh, col in blok_gedung:
        r = pygame.Rect(px(bx), py(by), px(bw), py(bh))
        pygame.draw.rect(surf, GEDUNG_BAYANG, r.move(5, 6), border_radius=8)
        pygame.draw.rect(surf, col, r, border_radius=8)
        pygame.draw.rect(surf, (18, 28, 72), r, 2, border_radius=8)

    # 7. Label teks peta & penanda nomor/kode infografis
    # Kanvas ini diperkecil sekitar 0,6x saat ditampilkan di panel kiri, jadi font di sini
    # dibuat ~1,5x lebih besar daripada sebelumnya agar hasil akhirnya tetap terbaca.
    f_jalan = font(26 * k, True)
    f_area = font(23 * k, True)
    f_area_kecil = font(19 * k, True)
    f_badge = font(21 * k, True)

    lbl_jalan = f_jalan.render("JL. BANDUNG - PALIMANAN", True, PUTIH)
    surf.blit(lbl_jalan, (px(0.35), py(0.035) + (py(0.038) - lbl_jalan.get_height()) // 2))
    surf.blit(f_area.render("Situ 2", True, (25, 65, 120)), (px(0.59), py(0.14)))
    surf.blit(f_area.render("Situ 1", True, (25, 65, 120)), (px(0.76), py(0.54)))
    surf.blit(f_area_kecil.render("Jogging Track Situ 1", True, (180, 215, 255)), (px(0.70), py(0.71)))
    lbl_saraga = f_area.render("Saraga (24)", True, PUTIH)  # di bagian atas lapangan, di atas pill "24"
    surf.blit(lbl_saraga, (saraga_rect.centerx - lbl_saraga.get_width() // 2, saraga_rect.top + int(18 * k)))

    for z in ZONA_PETA:
        cx, cy = px(z["pos"][0]), py(z["pos"][1])
        # Pill label gedung
        lbl = f_badge.render(z["kode"], True, HITAM)
        pill = pygame.Rect(0, 0, lbl.get_width() + int(22 * k), lbl.get_height() + int(10 * k))
        pill.center = (cx, cy)
        rad_pill = int(14 * k)
        pygame.draw.rect(surf, GEDUNG_BAYANG, pill.move(int(3 * k), int(4 * k)), border_radius=rad_pill)
        pygame.draw.rect(surf, z["warna"], pill, border_radius=rad_pill)
        pygame.draw.rect(surf, HITAM, pill, max(2, int(3 * k)), border_radius=rad_pill)
        surf.blit(lbl, (pill.centerx - lbl.get_width() // 2, pill.centery - lbl.get_height() // 2))

    # 8. Legenda kampus TIDAK digambar di kanvas ini lagi: kanvas diperkecil saat tampil,
    #    sehingga teks legenda ikut mengecil. Lihat buat_legenda_kampus() di bawah.
    return surf


# ----------------------------------------------------------------------------
# LEGENDA KAMPUS ITB (digambar langsung pada resolusi layar, di atas peta)
# ----------------------------------------------------------------------------
_CACHE_LEGENDA = {}


def buat_legenda_kampus(s):
    """Surface legenda untuk skala layar `s`. Ukurannya mengikuti jendela (bukan kanvas peta)."""
    kunci = int(15 * s)  # dikuantisasi: hanya belasan varian cache saat jendela diubah ukurannya
    if kunci not in _CACHE_LEGENDA:
        sk = kunci / 15
        g = lambda v: int(v * sk)
        f_judul = font(17 * sk, True)
        f_item = font(15 * sk)
        pad = g(14)
        r_dot = g(8)
        x_teks = pad + 2 * r_dot + g(10)
        h_baris = max(f_item.get_linesize() + g(6), g(28))
        y_item = pad + f_judul.get_linesize() + g(10)
        lebar = max(2 * pad + f_judul.size(JUDUL_LEGENDA)[0],
                    x_teks + pad + max(f_item.size(nama)[0] for _, nama in ITEM_LEGENDA))
        tinggi = y_item + len(ITEM_LEGENDA) * h_baris + g(10)

        leg = pygame.Surface((lebar, tinggi), pygame.SRCALPHA)
        pygame.draw.rect(leg, (*BIRU_ITB, 235), (0, 0, lebar, tinggi), border_radius=g(14))
        pygame.draw.rect(leg, (*BIRU_MUDA, 200), (0, 0, lebar, tinggi), 2, border_radius=g(14))
        leg.blit(f_judul.render(JUDUL_LEGENDA, True, PUTIH), (pad, pad))
        for idx, (warna, nama) in enumerate(ITEM_LEGENDA):
            y_baris = y_item + idx * h_baris
            cy = y_baris + h_baris // 2
            pygame.draw.circle(leg, warna, (pad + r_dot, cy), r_dot)
            pygame.draw.circle(leg, HITAM, (pad + r_dot, cy), r_dot, 1)
            leg.blit(f_item.render(nama, True, TEKS_UTAMA),
                     (x_teks, cy - f_item.get_height() // 2))
        _CACHE_LEGENDA[kunci] = leg
    return _CACHE_LEGENDA[kunci]


# ----------------------------------------------------------------------------
# WIDGET INPUT SEDERHANA UNTUK FORM DI PANEL KANAN
# ----------------------------------------------------------------------------
class FieldTeks:
    def __init__(self, label, placeholder):
        self.label = label
        self.placeholder = placeholder
        self.rect = pygame.Rect(0, 0, 0, 0)
        self.text = ""
        self.active = False

    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.active = self.rect.collidepoint(event.pos)
        elif event.type == pygame.KEYDOWN and self.active:
            if event.key == pygame.K_BACKSPACE:
                self.text = self.text[:-1]
            elif event.key not in (pygame.K_RETURN, pygame.K_TAB, pygame.K_ESCAPE, pygame.K_F11):
                if event.unicode and event.unicode.isprintable() and len(self.text) < 55:
                    self.text += event.unicode

    def draw(self, surface, s):
        f_lbl = font(13 * s, True)
        f_in = font(15 * s)
        surface.blit(f_lbl.render(self.label, True, HITAM), (self.rect.x, self.rect.y - int(19 * s)))

        rad = int(8 * s)
        pygame.draw.rect(surface, PUTIH if self.active else INPUT_BG, self.rect, border_radius=rad)
        pygame.draw.rect(surface, BIRU_AKSEN if self.active else ABU_BORDER, self.rect, 2, border_radius=rad)

        pad = int(10 * s)
        area_w = max(10, self.rect.w - 2 * pad)
        tampil = self.text if self.text else self.placeholder
        surf_t = f_in.render(tampil, True, HITAM if self.text else ABU_TEKS)
        ty = self.rect.centery - surf_t.get_height() // 2

        if surf_t.get_width() > area_w:
            crop = pygame.Rect(surf_t.get_width() - area_w, 0, area_w, surf_t.get_height())
            surface.blit(surf_t, (self.rect.x + pad, ty), area=crop)
            ux = self.rect.x + pad + area_w
        else:
            surface.blit(surf_t, (self.rect.x + pad, ty))
            ux = self.rect.x + pad + (surf_t.get_width() if self.text else 0)

        if self.active and (pygame.time.get_ticks() // 500) % 2 == 0:
            pygame.draw.line(surface, HITAM, (ux + 2, self.rect.y + 7), (ux + 2, self.rect.bottom - 7), 2)


# ----------------------------------------------------------------------------
# PROGRAM UTAMA (MAIN MENU)
# ----------------------------------------------------------------------------
def jalankan_main_menu(layar, nama_user="Mahasiswa ITB", nim_user="19626166", layar_penuh=False):
    pygame.display.set_caption("TemuIn - Main Menu Peta Kampus ITB")
    temuan_list, aduan_list = muat_data_csv()
    kanvas_peta = buat_kanvas_peta_infografis(1100, 1240)

    # State navigasi opsi kanan:
    # "MENU", "ADUAN", "LAPOR", "BROWSE", "SAYA"
    mode = "MENU"

    # State zoom peta: statis (1.0) di menu utama, membesar saat pencarian/lokasi aktif
    zoom_saat_ini = 1.0
    fokus_x_saat_ini = 0.5
    fokus_y_saat_ini = 0.5
    zona_aktif = None

    # State filter & pilihan item
    kat_terpilih = "SEMUA"
    zona_filter = None
    rentang_hari = 0          # 0 = semua waktu, 7 / 30 = batasi umur laporan
    hasil_cocok = None        # info kecocokan setelah menyimpan laporan/aduan
    browse_tab = "Temuan"     # tab di Browse: "Temuan" (found items) / "Aduan" (lost reports)
    dd_kat = Dropdown("Kategori", KATEGORI_LIST)
    dd_zona = Dropdown("Area Peta", [z["nama"] for z in ZONA_PETA])
    foto_pending_path = None  # foto yang dipilih di form (belum disimpan)
    foto_besar_path = None    # foto yang sedang diperbesar (lightbox)
    item_terpilih = None      # Item yang diklik untuk ditampilkan di kotak gambar bawah
    tipe_item_terpilih = ""   # "Temuan" atau "Aduan"
    scroll_idx = 0
    pesan_notif = ""
    warna_notif = HIJAU

    # Field input untuk Pencarian
    inp_cari_kw = FieldTeks("Kata Kunci Barang", "Contoh: Tumbler, Laptop, KTM...")

    # Field input untuk Pelaporan & Pengaduan
    inp_form_kw = FieldTeks("Keyword Barang", "Contoh: Laptop Lenovo / Tumbler Biru")
    inp_form_desc = FieldTeks("Deskripsi Singkat", "Ciri-ciri warna, merek, kondisi...")
    inp_form_lok = FieldTeks("Detail Lokasi (Ruang/Gedung)", "Contoh: GKU 2 Lt 3 / Lab Terpadu")
    inp_form_kontak = FieldTeks("Nomor Kontak (WA/HP)", "Contoh: 081234567890")
    form_kat_idx = 0
    form_zona_idx = 2  # default GKU 1

    # Field input untuk Konfirmasi Status
    konf_jenis = "Temuan"
    inp_konf_id = FieldTeks("ID Barang / Aduan", "Contoh: LF1234 atau A5001B")
    inp_konf_nim = FieldTeks("NIM Pelapor / Pengadu", "Masukkan NIM untuk verifikasi")
    sisa_percobaan = 3

    ukuran_jendela = layar.get_size()

    def set_fokus_peta(zona, zoom=2.15):
        nonlocal zona_aktif
        zona_aktif = zona
        if zona is None:
            return (0.5, 0.5, 1.0)
        return (zona["pos"][0], zona["pos"][1], zoom)

    target_fx, target_fy, target_zoom = 0.5, 0.5, 1.0

    def reset_ke_menu():
        nonlocal mode, zona_filter, scroll_idx, pesan_notif, target_fx, target_fy, target_zoom, zona_aktif
        nonlocal kat_terpilih, rentang_hari, hasil_cocok, foto_pending_path
        mode = "MENU"
        foto_pending_path = None
        dd_kat.terbuka = False
        dd_zona.terbuka = False
        kat_terpilih = "SEMUA"
        rentang_hari = 0
        hasil_cocok = None
        zona_filter = None
        zona_aktif = None
        scroll_idx = 0
        pesan_notif = ""
        target_fx, target_fy, target_zoom = 0.5, 0.5, 1.0

    def set_foto_pending(path):
        nonlocal foto_pending_path, pesan_notif, warna_notif, hasil_cocok
        if not path:
            return
        hasil_cocok = None
        if not path.lower().endswith(EKSTENSI_GAMBAR) or muat_gambar(path) is None:
            pesan_notif = "Gagal membuka gambar. Gunakan file PNG / JPG."
            warna_notif = MERAH
            return
        foto_pending_path = path
        pesan_notif = f"Foto dipilih: {os.path.basename(path)}"
        warna_notif = HIJAU

    while True:
        dt = CLOCK.tick(60) / 1000.0
        layar = pygame.display.get_surface()
        lebar, tinggi = layar.get_size()

        if not layar_penuh and (lebar < UKURAN_MINIMUM[0] or tinggi < UKURAN_MINIMUM[1]):
            lebar = max(lebar, UKURAN_MINIMUM[0])
            tinggi = max(tinggi, UKURAN_MINIMUM[1])
            layar = pygame.display.set_mode((lebar, tinggi), pygame.RESIZABLE)
        if not layar_penuh:
            ukuran_jendela = (lebar, tinggi)

        s = max(0.78, min(1.5, lebar / 1280, tinggi / 760))
        g = lambda v: int(v * s)

        # Interpolasi halus untuk zoom & posisi peta
        kecepatan = min(1.0, dt * 6.5)
        zoom_saat_ini += (target_zoom - zoom_saat_ini) * kecepatan
        fokus_x_saat_ini += (target_fx - fokus_x_saat_ini) * kecepatan
        fokus_y_saat_ini += (target_fy - fokus_y_saat_ini) * kecepatan

        # Geometri Tata Letak (sesuai sketsa: Peta di kiri, TemuIn + Opsi + Gambar di kanan)
        pad_luar = g(20)
        gap = g(20)
        lebar_peta = int((lebar - 2 * pad_luar - gap) * 0.56)
        lebar_kanan = lebar - 2 * pad_luar - gap - lebar_peta

        rect_peta = pygame.Rect(pad_luar, pad_luar, lebar_peta, tinggi - 2 * pad_luar)

        x_kanan = rect_peta.right + gap
        h_header = g(64)
        h_gambar = int((tinggi - 2 * pad_luar - h_header - 2 * g(14)) * 0.30)
        h_opsi = tinggi - 2 * pad_luar - h_header - h_gambar - 2 * g(14)

        rect_header = pygame.Rect(x_kanan, pad_luar, lebar_kanan, h_header)
        rect_opsi = pygame.Rect(x_kanan, rect_header.bottom + g(14), lebar_kanan, h_opsi)
        rect_gambar = pygame.Rect(x_kanan, rect_opsi.bottom + g(14), lebar_kanan, h_gambar)

        mouse_pos = pygame.mouse.get_pos()

        # Siapkan data terfilter. Daftar kanan dan marker peta memakai sumber yang sama,
        # sehingga filter di daftar otomatis mengubah marker di peta.
        marker_temuan = [it for it in temuan_list if masih_aktif(it)]
        marker_aduan = [it for it in aduan_list if masih_aktif(it)]
        daftar_saya = []
        if mode == "BROWSE":
            kw = inp_cari_kw.text.strip().lower()

            def lolos(it):
                cocok_kat = (kat_terpilih == "SEMUA" or it.get("kategori", "").lower() == kat_terpilih.lower())
                cocok_kw = (not kw or kw in it.get("keyword", "").lower() or kw in it.get("deskripsi", "").lower())
                return cocok_kat and cocok_kw and lolos_waktu(it, rentang_hari)

            marker_temuan = [it for it in marker_temuan if lolos(it)] if browse_tab == "Temuan" else []
            marker_aduan = [it for it in marker_aduan if lolos(it)] if browse_tab == "Aduan" else []
        elif mode == "SAYA":
            daftar_saya = ([("Aduan", it) for it in aduan_list if it.get("nim") == nim_user] +
                           [("Temuan", it) for it in temuan_list if it.get("nim") == nim_user])
            marker_temuan = [it for t, it in daftar_saya if t == "Temuan" and masih_aktif(it)]
            marker_aduan = [it for t, it in daftar_saya if t == "Aduan" and masih_aktif(it)]

        def di_zona(lok):
            return zona_filter is None or any(k in (lok or "").lower() for k in zona_filter["kata_kunci"])

        daftar_tampil = []
        if mode == "BROWSE":
            daftar_tampil += [("Temuan", it) for it in marker_temuan if di_zona(it.get("loc_found", ""))]
            daftar_tampil += [("Aduan", it) for it in marker_aduan if di_zona(it.get("lokasi", ""))]
        elif mode == "SAYA":
            daftar_tampil = daftar_saya

        # --------------------------------------------------------------------
        # EVENT HANDLING
        # --------------------------------------------------------------------
        klik_kiri = False
        pos_klik = (0, 0)
        tombol_angka = -1  # pintasan keyboard 1-7 di menu utama

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()

            # Lightbox foto: klik / Esc menutup
            if foto_besar_path and (event.type == pygame.MOUSEBUTTONDOWN or
                                    (event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE)):
                foto_besar_path = None
                continue

            # Seret file gambar ke jendela = pilih foto (alternatif dialog file)
            if event.type == pygame.DROPFILE and mode in ("LAPOR", "ADUAN"):
                set_foto_pending(event.file)
                continue

            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_F11:
                    layar_penuh = not layar_penuh
                    if layar_penuh:
                        pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
                    else:
                        pygame.display.set_mode(ukuran_jendela, pygame.RESIZABLE)
                    continue
                if mode == "MENU" and event.key in (pygame.K_0, pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4):
                    tombol_angka = 4 if event.key == pygame.K_0 else event.key - pygame.K_1
                    continue
                if event.key == pygame.K_ESCAPE:
                    if dd_kat.terbuka or dd_zona.terbuka:
                        dd_kat.terbuka = False
                        dd_zona.terbuka = False
                    elif mode != "MENU":
                        reset_ke_menu()
                    elif layar_penuh:
                        layar_penuh = False
                        pygame.display.set_mode(ukuran_jendela, pygame.RESIZABLE)
                    continue

            if event.type == pygame.MOUSEWHEEL:
                ditangani = False
                for dd in (dd_kat, dd_zona):
                    if dd.terbuka and dd.rect_list.collidepoint(mouse_pos):
                        dd.gulir(event.y)
                        ditangani = True
                if not ditangani and rect_opsi.collidepoint(mouse_pos):
                    maks_scroll = max(0, len(daftar_tampil) - 4)
                    scroll_idx = max(0, min(maks_scroll, scroll_idx - event.y))

            if mode == "BROWSE":
                inp_cari_kw.handle_event(event)
            elif mode in ("LAPOR", "ADUAN"):
                inp_form_kw.handle_event(event)
                inp_form_desc.handle_event(event)
                inp_form_lok.handle_event(event)
                inp_form_kontak.handle_event(event)

            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                klik_kiri = True
                pos_klik = event.pos

        # --------------------------------------------------------------------
        # RENDER LATAR & PETA STATIS / ZOOM DI SEBELAH KIRI
        # --------------------------------------------------------------------
        layar.fill(LATAR_LUAR)

        # Panel Peta Kiri
        bayang_p, tepi_p = bayangan_lembut(rect_peta.w, rect_peta.h, g(22))
        layar.blit(bayang_p, (rect_peta.x - tepi_p, rect_peta.y - tepi_p + g(8)))
        pygame.draw.rect(layar, BIRU_ITB, rect_peta, border_radius=g(22))

        # Crop area peta sesuai zoom_saat_ini & fokus (x, y)
        mw, mh = kanvas_peta.get_size()
        crop_w = int(mw / zoom_saat_ini)
        crop_h = int(mh / zoom_saat_ini)
        cx_peta = int(fokus_x_saat_ini * mw)
        cy_peta = int(fokus_y_saat_ini * mh)

        x0 = max(0, min(mw - crop_w, cx_peta - crop_w // 2))
        y0 = max(0, min(mh - crop_h, cy_peta - crop_h // 2))
        potongan_peta = kanvas_peta.subsurface(pygame.Rect(x0, y0, crop_w, crop_h))
        peta_scaled = pygame.transform.smoothscale(potongan_peta, (rect_peta.w, rect_peta.h))

        # Masking sudut membulat untuk peta
        mask_peta = pygame.Surface((rect_peta.w, rect_peta.h), pygame.SRCALPHA)
        pygame.draw.rect(mask_peta, (255, 255, 255, 255), (0, 0, rect_peta.w, rect_peta.h), border_radius=g(22))
        peta_final = peta_scaled.convert_alpha()
        peta_final.blit(mask_peta, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        layar.blit(peta_final, rect_peta.topleft)

        # Legenda kampus (resolusi layar). Memudar saat peta diperbesar agar tidak menutupi zona fokus.
        alpha_leg = int(255 * max(0.0, min(1.0, (1.35 - zoom_saat_ini) / 0.30)))
        if alpha_leg > 0:
            leg_surf = buat_legenda_kampus(s)
            leg_surf.set_alpha(alpha_leg)
            layar.blit(leg_surf, (rect_peta.x + g(14), rect_peta.bottom - g(14) - leg_surf.get_height()))

        # ---- Konversi posisi zona (koordinat peta) -> posisi layar saat ini ----
        def pos_layar_zona(z):
            zx_px = int(z["pos"][0] * mw)
            zy_px = int(z["pos"][1] * mh)
            return (rect_peta.x + int(((zx_px - x0) / crop_w) * rect_peta.w),
                    rect_peta.y + int(((zy_px - y0) / crop_h) * rect_peta.h))

        def zona_dekat(pos, radius):
            if not rect_peta.collidepoint(pos):
                return None
            terbaik, jarak_min = None, radius
            for z_c in ZONA_PETA:
                zx_c, zy_c = pos_layar_zona(z_c)
                d = math.hypot(pos[0] - zx_c, pos[1] - zy_c)
                if d < jarak_min:
                    terbaik, jarak_min = z_c, d
            return terbaik

        # ---- Marker data di atas peta: ▲ ditemukan, ● dicari, angka = jumlah (cluster per zona) ----
        hitung = hitung_marker(marker_temuan, marker_aduan)
        for z in ZONA_PETA:
            nt, na = hitung.get(z["id"], (0, 0))
            if nt + na == 0:
                continue
            sx, sy = pos_layar_zona(z)
            if not rect_peta.collidepoint(sx, sy):
                continue
            # Zona rawan: lingkaran redup, makin besar jika laporan makin banyak
            rad_glow = g(20) + min(nt + na, 8) * g(4)
            glow = pygame.Surface((rad_glow * 2, rad_glow * 2), pygame.SRCALPHA)
            pygame.draw.circle(glow, (255, 120, 60, 55), (rad_glow, rad_glow), rad_glow)
            layar.blit(glow, (sx - rad_glow, sy - rad_glow))

            by = sy - g(26)
            if nt:
                gambar_marker(layar, "temuan", sx - (g(14) if na else 0), by, nt, s)
            if na:
                gambar_marker(layar, "aduan", sx + (g(14) if nt else 0), by, na, s)

        # ---- Legenda marker (pojok kanan bawah peta) ----
        f_lg = font(max(9, int(12 * s)), True)
        r_leg = pygame.Rect(0, 0, g(200), g(30))
        r_leg.bottomright = (rect_peta.right - g(14), rect_peta.bottom - g(14))
        leg_bg = pygame.Surface(r_leg.size, pygame.SRCALPHA)
        pygame.draw.rect(leg_bg, (*BIRU_ITB, 225), leg_bg.get_rect(), border_radius=g(10))
        layar.blit(leg_bg, r_leg.topleft)
        gambar_marker(layar, "temuan", r_leg.x + g(18), r_leg.centery, None, s, g(8))
        layar.blit(f_lg.render("Ditemukan", True, PUTIH), (r_leg.x + g(32), r_leg.centery - f_lg.get_height() // 2))
        gambar_marker(layar, "aduan", r_leg.x + g(118), r_leg.centery, None, s, g(8))
        layar.blit(f_lg.render("Dicari", True, PUTIH), (r_leg.x + g(132), r_leg.centery - f_lg.get_height() // 2))

        # Efek highlight berdenyut pada zona yang sedang diperbesar
        if zona_aktif is not None and zoom_saat_ini > 1.15:
            sx_layar, sy_layar = pos_layar_zona(zona_aktif)

            denyut = int(8 * math.sin(pygame.time.get_ticks() / 220))
            rad_ring = g(36) + denyut
            ring_surf = pygame.Surface((rad_ring * 2 + 12, rad_ring * 2 + 12), pygame.SRCALPHA)
            pygame.draw.circle(ring_surf, (255, 215, 64, 70), (rad_ring + 6, rad_ring + 6), rad_ring)
            pygame.draw.circle(ring_surf, (255, 230, 90, 235), (rad_ring + 6, rad_ring + 6), rad_ring, 3)
            layar.blit(ring_surf, (sx_layar - rad_ring - 6, sy_layar - rad_ring - 6))

            # Banner info lokasi di atas peta saat membesar
            banner_peta = pygame.Rect(rect_peta.x + g(16), rect_peta.y + g(16), rect_peta.w - g(32), g(44))
            b_surf = pygame.Surface((banner_peta.w, banner_peta.h), pygame.SRCALPHA)
            pygame.draw.rect(b_surf, (*BIRU_ITB, 225), (0, 0, banner_peta.w, banner_peta.h), border_radius=g(12))
            pygame.draw.rect(b_surf, BIRU_MUDA, (0, 0, banner_peta.w, banner_peta.h), 2, border_radius=g(12))
            layar.blit(b_surf, banner_peta.topleft)

            f_bp = font(15 * s, True)
            layar.blit(
                f_bp.render(f"Fokus Lokasi: {zona_aktif['nama']}", True, PUTIH),
                (banner_peta.x + g(14), banner_peta.centery - f_bp.get_height() // 2),
            )

            btn_reset_peta = pygame.Rect(banner_peta.right - g(132), banner_peta.y + g(7), g(120), banner_peta.h - g(14))
            pygame.draw.rect(layar, BIRU_AKSEN, btn_reset_peta, border_radius=g(8))
            t_rst = font(13 * s, True).render("Reset Peta", True, PUTIH)
            layar.blit(t_rst, (btn_reset_peta.centerx - t_rst.get_width() // 2,
                               btn_reset_peta.centery - t_rst.get_height() // 2))
            if klik_kiri and btn_reset_peta.collidepoint(pos_klik):
                zona_filter = None
                zona_aktif = None
                target_fx, target_fy, target_zoom = 0.5, 0.5, 1.0

        # --------------------------------------------------------------------
        # PETA INTERAKTIF: tooltip saat hover + klik zona pada peta
        # --------------------------------------------------------------------
        zona_hover = zona_dekat(mouse_pos, g(34))
        if zona_hover is not None:
            nt_h, na_h = hitung.get(zona_hover["id"], (0, 0))
            f_tt = font(max(9, int(12 * s)), True)
            surf_tt = f_tt.render(f"{zona_hover['nama']}  |  {nt_h} ditemukan, {na_h} dicari", True, PUTIH)
            r_tt = pygame.Rect(0, 0, surf_tt.get_width() + g(20), surf_tt.get_height() + g(12))
            hx, hy = pos_layar_zona(zona_hover)
            r_tt.midbottom = (hx, hy - g(44))
            r_tt.clamp_ip(rect_peta.inflate(-g(10), -g(10)))
            pygame.draw.rect(layar, BIRU_ITB, r_tt, border_radius=g(8))
            pygame.draw.rect(layar, BIRU_MUDA, r_tt, 2, border_radius=g(8))
            layar.blit(surf_tt, (r_tt.x + g(10), r_tt.centery - surf_tt.get_height() // 2))

        klik_di_banner = (zona_aktif is not None and zoom_saat_ini > 1.15
                          and pos_klik[1] < rect_peta.y + g(62))
        if klik_kiri and rect_peta.collidepoint(pos_klik) and not klik_di_banner:
            z_klik = zona_dekat(pos_klik, g(34))
            if z_klik is not None:
                if mode == "BROWSE":
                    zona_filter = z_klik
                    scroll_idx = 0
                elif mode in ("LAPOR", "ADUAN"):
                    form_zona_idx = ZONA_PETA.index(z_klik)
                target_fx, target_fy, target_zoom = set_fokus_peta(z_klik, 2.15)

        # --------------------------------------------------------------------
        # HEADER KANAN ATAS: LOGO TemuIn + IDENTITAS MAHASISWA
        # --------------------------------------------------------------------
        bayang_h, tepi_h = bayangan_lembut(rect_header.w, rect_header.h, g(18), blur=18, alpha=55)
        layar.blit(bayang_h, (rect_header.x - tepi_h, rect_header.y - tepi_h + g(5)))
        pygame.draw.rect(layar, BIRU_ITB, rect_header, border_radius=g(18))

        logo_hdr = buat_logo(font(30 * s, True), PUTIH)
        layar.blit(logo_hdr, (rect_header.x + g(20), rect_header.centery - logo_hdr.get_height() // 2))

        f_usr = font(14 * s, True)
        f_nim = font(13 * s)
        info_nama = potong_teks(nama_user, f_usr, rect_header.w - logo_hdr.get_width() - g(60))
        layar.blit(f_usr.render(info_nama, True, PUTIH),
                   (rect_header.right - g(18) - f_usr.size(info_nama)[0], rect_header.y + g(13)))
        nim_txt = f"NIM: {nim_user}"
        layar.blit(f_nim.render(nim_txt, True, TEKS_SUB),
                   (rect_header.right - g(18) - f_nim.size(nim_txt)[0], rect_header.y + g(34)))

        # --------------------------------------------------------------------
        # PANEL KANAN TENGAH: OPSI / TABEL INTERAKTIF
        # --------------------------------------------------------------------
        bayang_o, tepi_o = bayangan_lembut(rect_opsi.w, rect_opsi.h, g(22), blur=22, alpha=65)
        layar.blit(bayang_o, (rect_opsi.x - tepi_o, rect_opsi.y - tepi_o + g(6)))
        pygame.draw.rect(layar, PUTIH, rect_opsi, border_radius=g(22))

        ox = rect_opsi.x + g(24)
        oy = rect_opsi.y + g(20)
        ow = rect_opsi.w - g(48)

        # Tombol Kembali ke Main Menu jika sedang di sub-opsi
        if mode != "MENU":
            btn_back = pygame.Rect(ox, oy, g(115), g(32))
            hov_b = btn_back.collidepoint(mouse_pos)
            pygame.draw.rect(layar, BIRU_HOVER if hov_b else BIRU_ITB, btn_back, border_radius=g(8))
            tb = font(13 * s, True).render("<- Main Menu", True, PUTIH)
            layar.blit(tb, (btn_back.centerx - tb.get_width() // 2, btn_back.centery - tb.get_height() // 2))
            if klik_kiri and btn_back.collidepoint(pos_klik):
                reset_ke_menu()

        # ==================== MODE 0: MAIN MENU OPSI ====================
        if mode == "MENU":
            layar.blit(font(24 * s, True).render("Apa yang terjadi?", True, BIRU_ITB), (ox, oy))
            layar.blit(font(13 * s).render("Choose 0-4 or click  |  Esc = back  |  Click the map to zoom",
                                           True, ABU_TEKS),
                       (ox, oy + g(30)))

            daftar_opsi = [
                ("1", "Aku kehilangan barang", "ADUAN", BIRU_AKSEN),
                ("2", "Aku menemukan barang hilang", "LAPOR", HIJAU),
                ("3", "Jelajahi daftar barang", "BROWSE", BIRU_ITB),
                ("4", "Status Laporan", "SAYA", ORANYE_FILTER),
                ("0", "Exit", "LOGOUT", MERAH),
            ]

            start_y = oy + g(58)
            tersedia_h = rect_opsi.bottom - g(18) - start_y
            gap_grup = g(14)  # jarak antar kelompok: [1][2] / [3][4] / [0]
            item_h = max(g(34), (tersedia_h - (len(daftar_opsi) - 1) * g(8) - 2 * gap_grup) // len(daftar_opsi))
            item_h = min(item_h, g(58))

            for idx, (no, judul_opsi, target_mode, warna_badge) in enumerate(daftar_opsi):
                tambahan_y = gap_grup * (0 if idx < 2 else 1 if idx < 4 else 2)
                r_btn = pygame.Rect(ox, start_y + idx * (item_h + g(8)) + tambahan_y, ow, item_h)
                hov = r_btn.collidepoint(mouse_pos)
                pygame.draw.rect(layar, (236, 243, 254) if hov else INPUT_BG, r_btn, border_radius=g(11))
                pygame.draw.rect(layar, BIRU_AKSEN if hov else ABU_BORDER, r_btn, 2 if hov else 1, border_radius=g(11))

                # Nomor badge
                b_size = item_h - g(10)
                b_rect = pygame.Rect(r_btn.x + g(8), r_btn.y + g(5), b_size, b_size)
                pygame.draw.rect(layar, warna_badge, b_rect, border_radius=g(8))
                t_no = font(14 * s, True).render(no, True, PUTIH)
                layar.blit(t_no, (b_rect.centerx - t_no.get_width() // 2, b_rect.centery - t_no.get_height() // 2))

                t_op = font(15 * s, True).render(judul_opsi, True, HITAM)
                layar.blit(t_op, (b_rect.right + g(12), r_btn.centery - t_op.get_height() // 2))

                panah = font(16 * s, True).render(">", True, BIRU_AKSEN if hov else ABU_TEKS)
                layar.blit(panah, (r_btn.right - g(18), r_btn.centery - panah.get_height() // 2))

                if (klik_kiri and r_btn.collidepoint(pos_klik)) or tombol_angka == idx:
                    if target_mode == "LOGOUT":
                        return "LOGOUT"
                    mode = target_mode
                    scroll_idx = 0
                    pesan_notif = ""
                    hasil_cocok = None
                    if mode == "BROWSE":
                        inp_cari_kw.active = True
                        zona_filter = None
                    elif mode == "SAYA":
                        item_terpilih = None
                    elif mode in ("LAPOR", "ADUAN"):
                        inp_form_kw.text = ""
                        inp_form_desc.text = ""
                        inp_form_lok.text = ""
                        inp_form_kw.active = True
                        foto_pending_path = None
                        dd_kat.terbuka = False
                        dd_zona.terbuka = False
                        target_fx, target_fy, target_zoom = set_fokus_peta(ZONA_PETA[form_zona_idx], 2.05)

        # ==================== MODE: BROWSE (FOUND ITEMS / LOST REPORTS) ====================
        elif mode == "BROWSE":
            # Tab: Found items / Lost reports (menggantikan 2 menu daftar yang terpisah)
            tab_x = ox + g(124)
            tab_w = (ox + ow - tab_x - g(6)) // 2
            for idx_t, (kunci_t, lbl_t) in enumerate([("Temuan", "Found items"), ("Aduan", "Lost reports")]):
                r_tab = pygame.Rect(tab_x + idx_t * (tab_w + g(6)), oy, tab_w, g(32))
                aktif_t = (browse_tab == kunci_t)
                pygame.draw.rect(layar, BIRU_ITB if aktif_t else INPUT_BG, r_tab, border_radius=g(8))
                pygame.draw.rect(layar, BIRU_ITB if aktif_t else ABU_BORDER, r_tab, 1, border_radius=g(8))
                tt = font(13 * s, True).render(lbl_t, True, PUTIH if aktif_t else HITAM)
                layar.blit(tt, (r_tab.centerx - tt.get_width() // 2, r_tab.centery - tt.get_height() // 2))
                if klik_kiri and r_tab.collidepoint(pos_klik):
                    browse_tab = kunci_t
                    scroll_idx = 0
                    item_terpilih = None

            cur_y = oy + g(44)

            # Filter Gedung / Daerah Lokasi (menggerakkan & memperbesar peta di kiri!)
            layar.blit(font(13 * s, True).render("Filter Lokasi (atau klik langsung di peta):", True, HITAM), (ox, cur_y))
            cur_y += g(20)

            chip_w = (ow - 3 * g(6)) // 4
            chip_h = g(24)
            pilihan_zona = [None] + ZONA_PETA  # Semua + 10 zona
            for idx_z, z_obj in enumerate(pilihan_zona):
                cx = ox + (idx_z % 4) * (chip_w + g(6))
                cy = cur_y + (idx_z // 4) * (chip_h + g(5))
                r_chip = pygame.Rect(cx, cy, chip_w, chip_h)
                aktif_c = (zona_filter == z_obj)
                pygame.draw.rect(layar, BIRU_AKSEN if aktif_c else INPUT_BG, r_chip, border_radius=g(7))
                pygame.draw.rect(layar, BIRU_AKSEN if aktif_c else ABU_BORDER, r_chip, 1, border_radius=g(7))
                lbl_c = "Semua" if z_obj is None else LABEL_CHIP.get(z_obj["id"], z_obj["kode"])
                tc = font(12 * s, True).render(lbl_c, True, PUTIH if aktif_c else HITAM)
                layar.blit(tc, (r_chip.centerx - tc.get_width() // 2, r_chip.centery - tc.get_height() // 2))

                if klik_kiri and r_chip.collidepoint(pos_klik):
                    zona_filter = z_obj
                    scroll_idx = 0
                    if z_obj is None:
                        target_fx, target_fy, target_zoom = set_fokus_peta(None, 1.0)
                    else:
                        target_fx, target_fy, target_zoom = set_fokus_peta(z_obj, 2.2)

            baris_zona = (len(pilihan_zona) + 3) // 4
            cur_y += baris_zona * (chip_h + g(5)) + g(4)

            # Filter waktu (+ chip kategori aktif di slot ke-4)
            pilihan_waktu = [(0, "Semua waktu"), (7, "7 hari"), (30, "30 hari")]
            for idx_w, (hari, lbl_w) in enumerate(pilihan_waktu):
                r_w = pygame.Rect(ox + idx_w * (chip_w + g(6)), cur_y, chip_w, chip_h)
                aktif_w = (rentang_hari == hari)
                pygame.draw.rect(layar, BIRU_ITB if aktif_w else INPUT_BG, r_w, border_radius=g(7))
                pygame.draw.rect(layar, BIRU_ITB if aktif_w else ABU_BORDER, r_w, 1, border_radius=g(7))
                tw = font(12 * s, True).render(lbl_w, True, PUTIH if aktif_w else HITAM)
                layar.blit(tw, (r_w.centerx - tw.get_width() // 2, r_w.centery - tw.get_height() // 2))
                if klik_kiri and r_w.collidepoint(pos_klik):
                    rentang_hari = hari
                    scroll_idx = 0
            if kat_terpilih != "SEMUA":
                r_k = pygame.Rect(ox + 3 * (chip_w + g(6)), cur_y, chip_w, chip_h)
                pygame.draw.rect(layar, ORANYE_FILTER, r_k, border_radius=g(7))
                f_k = font(11 * s, True)
                tk_txt = potong_teks(f"x {kat_terpilih}", f_k, chip_w - g(10))
                tk = f_k.render(tk_txt, True, PUTIH)
                layar.blit(tk, (r_k.centerx - tk.get_width() // 2, r_k.centery - tk.get_height() // 2))
                if klik_kiri and r_k.collidepoint(pos_klik):
                    kat_terpilih = "SEMUA"
                    scroll_idx = 0
            cur_y += chip_h + g(20)

            # Input kata kunci pencarian
            inp_cari_kw.rect = pygame.Rect(ox, cur_y, ow, g(36))
            inp_cari_kw.draw(layar, s)
            cur_y += g(44)

            # Header Tabel
            hdr_tbl = pygame.Rect(ox, cur_y, ow, g(28))
            pygame.draw.rect(layar, BIRU_ITB, hdr_tbl, border_radius=g(7))
            f_th = font(12 * s, True)
            layar.blit(f_th.render("ID", True, PUTIH), (hdr_tbl.x + g(10), hdr_tbl.centery - f_th.get_height() // 2))
            layar.blit(f_th.render("Barang & Kategori", True, PUTIH), (hdr_tbl.x + g(82), hdr_tbl.centery - f_th.get_height() // 2))
            layar.blit(f_th.render("Lokasi", True, PUTIH), (hdr_tbl.right - g(135), hdr_tbl.centery - f_th.get_height() // 2))
            cur_y += g(32)

            # Baris Tabel Hasil
            sisa_tinggi = rect_opsi.bottom - g(16) - cur_y
            baris_h = g(36)
            maks_baris = max(2, sisa_tinggi // (baris_h + g(5)))
            tampil_slice = daftar_tampil[scroll_idx:scroll_idx + maks_baris]

            if not tampil_slice:
                layar.blit(font(14 * s).render("Tidak ada data barang yang sesuai.", True, ABU_TEKS),
                           (ox + g(8), cur_y + g(12)))
            else:
                for idx_r, (tipe_it, it) in enumerate(tampil_slice):
                    r_row = pygame.Rect(ox, cur_y + idx_r * (baris_h + g(5)), ow, baris_h)
                    dipilih = (item_terpilih is not None and item_terpilih.get("ID") == it.get("ID"))
                    hov_r = r_row.collidepoint(mouse_pos)
                    bg_r = (224, 236, 255) if dipilih else ((240, 245, 252) if hov_r else INPUT_BG)
                    pygame.draw.rect(layar, bg_r, r_row, border_radius=g(8))
                    pygame.draw.rect(layar, BIRU_AKSEN if dipilih else ABU_BORDER, r_row, 2 if dipilih else 1, border_radius=g(8))

                    lok_asli = it.get("loc_found") if tipe_it == "Temuan" else it.get("lokasi", "-")
                    f_td = font(13 * s, True)
                    f_td_sub = font(12 * s)

                    layar.blit(f_td.render(it.get("ID", "-"), True, BIRU_AKSEN),
                               (r_row.x + g(10), r_row.centery - f_td.get_height() // 2))
                    kw_short = potong_teks(it.get("keyword", "-"), f_td, ow - g(225))
                    layar.blit(f_td.render(kw_short, True, HITAM),
                               (r_row.x + g(82), r_row.centery - f_td.get_height() // 2))
                    lok_short = potong_teks(lok_asli, f_td_sub, g(125))
                    layar.blit(f_td_sub.render(lok_short, True, ABU_TEKS),
                               (r_row.right - g(135), r_row.centery - f_td_sub.get_height() // 2))

                    # Saat baris diklik: zoom peta ke lokasi item & tampilkan kotak gambar di bawah!
                    if klik_kiri and r_row.collidepoint(pos_klik):
                        item_terpilih = it
                        tipe_item_terpilih = tipe_it
                        z_cocok = deteksi_zona_dari_teks(lok_asli)
                        if z_cocok:
                            target_fx, target_fy, target_zoom = set_fokus_peta(z_cocok, 2.25)

        # ==================== MODE 1 & 3: FORM LAPORAN / ADUAN ====================
        elif mode in ("LAPOR", "ADUAN"):
            judul_f = "Laporkan Barang Temuan" if mode == "LAPOR" else "Adukan Barang Hilang"
            layar.blit(font(20 * s, True).render(judul_f, True, BIRU_ITB), (ox + g(128), oy + g(3)))

            # ---- Tata letak form ----
            fy = oy + g(58)
            gap_dd = g(10)
            w_kat = int((ow - gap_dd) * 0.40)
            dd_kat.rect = pygame.Rect(ox, fy, w_kat, g(34))
            dd_zona.rect = pygame.Rect(ox + w_kat + gap_dd, fy, ow - w_kat - gap_dd, g(34))
            dd_kat.hitung_list(s, rect_opsi.right - g(12), 170)
            dd_zona.hitung_list(s, rect_opsi.right - g(12), 290)
            inp_form_kw.rect = pygame.Rect(ox, fy + g(54), ow, g(36))
            inp_form_desc.rect = pygame.Rect(ox, fy + g(108), ow, g(36))
            inp_form_lok.rect = pygame.Rect(ox, fy + g(162), ow, g(36))
            fy_foto = fy + g(216)
            r_foto_btn = pygame.Rect(ox, fy_foto, g(130), g(32))
            r_foto_x = pygame.Rect(ox + ow - g(32), fy_foto, g(32), g(32))
            btn_simpan = pygame.Rect(ox, fy_foto + g(44), ow, g(36))

            # ---- Klik: dropdown yang terbuka menangkap klik lebih dulu ----
            klik_f = klik_kiri
            if klik_kiri:
                for dd in (dd_kat, dd_zona):
                    if not dd.terbuka:
                        continue
                    if dd.rect_list.collidepoint(pos_klik):
                        pilih = dd.opsi_di(pos_klik)
                        if pilih is not None:
                            if dd is dd_kat:
                                form_kat_idx = pilih
                            else:
                                form_zona_idx = pilih
                                target_fx, target_fy, target_zoom = set_fokus_peta(ZONA_PETA[pilih], 2.15)
                            inp_form_kw.active = True
                        dd.terbuka = False
                        klik_f = False
                    elif dd.rect.collidepoint(pos_klik):
                        dd.terbuka = False
                        klik_f = False
                    else:
                        dd.terbuka = False
                if klik_f:
                    for dd, lain in ((dd_kat, dd_zona), (dd_zona, dd_kat)):
                        if dd.rect.collidepoint(pos_klik):
                            dd.terbuka = True
                            lain.terbuka = False
                            klik_f = False

            # ---- Gambar dropdown (kotak) & field teks ----
            dd_kat.draw_kotak(layar, s, KATEGORI_LIST[form_kat_idx])
            dd_zona.draw_kotak(layar, s, ZONA_PETA[form_zona_idx]["nama"])
            inp_form_kw.draw(layar, s)
            inp_form_desc.draw(layar, s)
            inp_form_lok.draw(layar, s)

            # ---- Foto barang (opsional): dialog file atau seret file ke jendela ----
            layar.blit(font(13 * s, True).render("Foto Barang (opsional)", True, HITAM), (ox, fy_foto - g(19)))
            hov_f = r_foto_btn.collidepoint(mouse_pos)
            pygame.draw.rect(layar, BIRU_HOVER if hov_f else BIRU_ITB, r_foto_btn, border_radius=g(8))
            tf = font(13 * s, True).render("Pilih Foto...", True, PUTIH)
            layar.blit(tf, (r_foto_btn.centerx - tf.get_width() // 2, r_foto_btn.centery - tf.get_height() // 2))
            f_nf = font(12 * s)
            nama_f = os.path.basename(foto_pending_path) if foto_pending_path else "Belum ada foto (bisa juga seret file ke jendela)"
            teks_nf = potong_teks(nama_f, f_nf, ow - g(130) - g(32) - g(28))
            layar.blit(f_nf.render(teks_nf, True, HITAM if foto_pending_path else ABU_TEKS),
                       (r_foto_btn.right + g(10), r_foto_btn.centery - f_nf.get_height() // 2))
            if foto_pending_path:
                pygame.draw.rect(layar, MERAH, r_foto_x, border_radius=g(8))
                tx = font(14 * s, True).render("x", True, PUTIH)
                layar.blit(tx, (r_foto_x.centerx - tx.get_width() // 2, r_foto_x.centery - tx.get_height() // 2))
            if klik_f and r_foto_btn.collidepoint(pos_klik):
                path_pilih, tersedia = pilih_file_gambar()
                if not tersedia:
                    pesan_notif = "Dialog file tidak tersedia. Seret file gambar ke jendela ini."
                    warna_notif = MERAH
                    hasil_cocok = None
                elif path_pilih:
                    set_foto_pending(path_pilih)
            elif foto_pending_path and klik_f and r_foto_x.collidepoint(pos_klik):
                foto_pending_path = None
                pesan_notif = ""

            # ---- Simpan ----
            pygame.draw.rect(layar, HIJAU if mode == "LAPOR" else BIRU_AKSEN, btn_simpan, border_radius=g(10))
            ts = font(15 * s, True).render("Simpan Data ke Sistem", True, PUTIH)
            layar.blit(ts, (btn_simpan.centerx - ts.get_width() // 2, btn_simpan.centery - ts.get_height() // 2))

            if klik_f and btn_simpan.collidepoint(pos_klik):
                if inp_form_kw.text.strip():
                    new_id = generate_id(temuan_list if mode == "LAPOR" else aduan_list,
                                         "Pelaporan" if mode == "LAPOR" else "Pengaduan")
                    waktu_skrg = datetime.now().strftime("%d/%m/%y %H.%M")
                    # Pakai nama zona (bukan kode angka) agar lokasi selalu terdeteksi ke zona yang benar
                    lok_gabung = f"{ZONA_PETA[form_zona_idx]['nama']} - {inp_form_lok.text.strip()}".strip(" -")
                    nama_foto = None
                    if foto_pending_path:
                        nama_foto = simpan_foto(foto_pending_path, new_id,
                                                "pelaporan" if mode == "LAPOR" else "pengaduan")
                    if mode == "LAPOR":
                        baru = {
                            "nama_lengkap": nama_user,
                            "nim": nim_user,
                            "kontak": inp_form_kontak.text.strip() or "-",
                            "ID": new_id,
                            "kategori": KATEGORI_LIST[form_kat_idx],
                            "keyword": inp_form_kw.text.strip(),
                            "deskripsi": inp_form_desc.text.strip() or "-",
                            "waktu": waktu_skrg,
                            "loc_found": lok_gabung,
                            "loc_pick": "Sekretariat Ditsama",
                            "path_gambar": nama_foto or f"foto_pelaporan_{new_id}.jpg",
                            "status": "Aktif",
                        }
                        temuan_list.insert(0, baru)
                        item_terpilih = baru
                        tipe_item_terpilih = "Temuan"
                    else:
                        baru = {
                            "nama_lengkap": nama_user,
                            "nim": nim_user,
                            "kontak": inp_form_kontak.text.strip() or "-",
                            "ID": new_id,
                            "kategori": KATEGORI_LIST[form_kat_idx],
                            "keyword": inp_form_kw.text.strip(),
                            "deskripsi": inp_form_desc.text.strip() or "-",
                            "waktu": waktu_skrg,
                            "lokasi": lok_gabung,
                            "path_gambar": nama_foto or f"foto_pengaduan_{new_id}.jpg",
                            "status": "Aktif",
                        }
                        aduan_list.insert(0, baru)
                        item_terpilih = baru
                        tipe_item_terpilih = "Aduan"

                    simpan_data_csv(temuan_list, aduan_list)
                    pesan_notif = f"Tersimpan dengan ID {new_id}!"
                    warna_notif = HIJAU
                    foto_pending_path = None

                    # Pencocokan otomatis: aduan -> cari di barang temuan, temuan -> cari di aduan
                    z_simpan = ZONA_PETA[form_zona_idx]
                    kat_simpan = KATEGORI_LIST[form_kat_idx]
                    if mode == "ADUAN":
                        total_c, sama_c = hitung_kecocokan(
                            kat_simpan, z_simpan, [x for x in temuan_list if masih_aktif(x)], "loc_found")
                        tujuan_c = "Temuan"
                    else:
                        total_c, sama_c = hitung_kecocokan(
                            kat_simpan, z_simpan, [x for x in aduan_list if masih_aktif(x)], "lokasi")
                        tujuan_c = "Aduan"
                    hasil_cocok = ({"kat": kat_simpan, "zona": z_simpan, "n": total_c,
                                    "sama": sama_c, "mode": tujuan_c} if total_c else None)

                    inp_form_kw.text = ""
                    inp_form_desc.text = ""
                else:
                    pesan_notif = "Keyword barang wajib diisi."
                    warna_notif = MERAH
                    hasil_cocok = None

            if pesan_notif:
                layar.blit(font(13 * s, True).render(pesan_notif, True, warna_notif), (ox, btn_simpan.bottom + g(6)))

            if hasil_cocok and warna_notif == HIJAU:
                btn_cocok = pygame.Rect(ox, btn_simpan.bottom + g(28), ow, g(30))
                hov_c = btn_cocok.collidepoint(mouse_pos)
                pygame.draw.rect(layar, ORANYE_FILTER if hov_c else (230, 150, 55), btn_cocok, border_radius=g(9))
                jenis_c = "barang temuan" if hasil_cocok["mode"] == "Temuan" else "aduan"
                f_c = font(13 * s, True)
                txt_c = potong_teks(
                    f"Lihat {hasil_cocok['n']} {jenis_c} sekategori ({hasil_cocok['sama']} di area yang sama)",
                    f_c, ow - g(20))
                tcc = f_c.render(txt_c, True, PUTIH)
                layar.blit(tcc, (btn_cocok.centerx - tcc.get_width() // 2, btn_cocok.centery - tcc.get_height() // 2))
                if klik_f and btn_cocok.collidepoint(pos_klik):
                    kat_terpilih = hasil_cocok["kat"]
                    mode = "BROWSE"
                    browse_tab = hasil_cocok["mode"]
                    zona_filter = None
                    scroll_idx = 0
                    pesan_notif = ""
                    target_fx, target_fy, target_zoom = set_fokus_peta(hasil_cocok["zona"], 2.0)
                    hasil_cocok = None

            # ---- Daftar dropdown digambar paling akhir agar menimpa elemen lain ----
            dd_kat.draw_list(layar, s, form_kat_idx, mouse_pos)
            dd_zona.draw_list(layar, s, form_zona_idx, mouse_pos)

        # ==================== MODE: MY REPORTS & STATUS ====================
        elif mode == "SAYA":
            layar.blit(font(20 * s, True).render("My reports & status", True, BIRU_ITB), (ox + g(128), oy + g(3)))
            cur_y = oy + g(44)
            layar.blit(font(12 * s).render("Hanya laporan milikmu. Klik baris untuk melihatnya di peta.", True, ABU_TEKS),
                       (ox, cur_y))
            cur_y += g(24)

            hdr_tbl = pygame.Rect(ox, cur_y, ow, g(28))
            pygame.draw.rect(layar, BIRU_ITB, hdr_tbl, border_radius=g(7))
            f_th = font(12 * s, True)
            for x_off, lbl_h in ((g(10), "ID"), (g(82), "Barang"), (ow - g(250), "Tipe"), (ow - g(170), "Status")):
                layar.blit(f_th.render(lbl_h, True, PUTIH), (hdr_tbl.x + x_off, hdr_tbl.centery - f_th.get_height() // 2))
            cur_y += g(32)

            btn_balik = pygame.Rect(ox, rect_opsi.bottom - g(16) - g(38), ow, g(38))
            sisa_tinggi = btn_balik.y - g(26) - cur_y
            baris_h = g(36)
            maks_baris = max(2, sisa_tinggi // (baris_h + g(5)))
            tampil_slice = daftar_tampil[scroll_idx:scroll_idx + maks_baris]
            temuan_aktif = [x for x in temuan_list if masih_aktif(x)]

            if not tampil_slice:
                layar.blit(font(14 * s).render("Belum ada laporan atas namamu.", True, ABU_TEKS),
                           (ox + g(8), cur_y + g(12)))
            else:
                f_td = font(13 * s, True)
                for idx_r, (tipe_it, it) in enumerate(tampil_slice):
                    r_row = pygame.Rect(ox, cur_y + idx_r * (baris_h + g(5)), ow, baris_h)
                    dipilih = (item_terpilih is not None and item_terpilih.get("ID") == it.get("ID"))
                    hov_r = r_row.collidepoint(mouse_pos)
                    bg_r = (224, 236, 255) if dipilih else ((240, 245, 252) if hov_r else INPUT_BG)
                    pygame.draw.rect(layar, bg_r, r_row, border_radius=g(8))
                    pygame.draw.rect(layar, BIRU_AKSEN if dipilih else ABU_BORDER, r_row, 2 if dipilih else 1, border_radius=g(8))

                    label_st, warna_st = status_laporan(tipe_it, it, temuan_aktif)
                    cy_r = r_row.centery
                    layar.blit(f_td.render(it.get("ID", "-"), True, BIRU_AKSEN),
                               (r_row.x + g(10), cy_r - f_td.get_height() // 2))
                    kw_short = potong_teks(it.get("keyword", "-"), f_td, ow - g(340))
                    layar.blit(f_td.render(kw_short, True, HITAM), (r_row.x + g(82), cy_r - f_td.get_height() // 2))
                    layar.blit(f_td.render("Found" if tipe_it == "Temuan" else "Lost", True, HITAM),
                               (r_row.x + ow - g(250), cy_r - f_td.get_height() // 2))
                    layar.blit(f_td.render(label_st, True, warna_st),
                               (r_row.x + ow - g(170), cy_r - f_td.get_height() // 2))

                    if klik_kiri and r_row.collidepoint(pos_klik):
                        item_terpilih = it
                        tipe_item_terpilih = tipe_it
                        lok_s = it.get("loc_found") if tipe_it == "Temuan" else it.get("lokasi", "")
                        z_cocok = deteksi_zona_dari_teks(lok_s)
                        if z_cocok:
                            target_fx, target_fy, target_zoom = set_fokus_peta(z_cocok, 2.25)

            # Konfirmasi: tandai laporan milik sendiri sebagai sudah dikembalikan
            bisa_tandai = (item_terpilih is not None and item_terpilih.get("nim") == nim_user
                           and masih_aktif(item_terpilih))
            if pesan_notif:
                layar.blit(font(13 * s, True).render(pesan_notif, True, warna_notif), (ox, btn_balik.y - g(22)))
            pygame.draw.rect(layar, HIJAU if bisa_tandai else ABU_BORDER, btn_balik, border_radius=g(10))
            lbl_b = "Tandai sudah dikembalikan" if bisa_tandai else "Pilih laporanmu yang masih aktif"
            tb2 = font(14 * s, True).render(lbl_b, True, PUTIH if bisa_tandai else ABU_TEKS)
            layar.blit(tb2, (btn_balik.centerx - tb2.get_width() // 2, btn_balik.centery - tb2.get_height() // 2))
            if klik_kiri and bisa_tandai and btn_balik.collidepoint(pos_klik):
                item_terpilih["status"] = "Dikembalikan"
                simpan_data_csv(temuan_list, aduan_list)
                pesan_notif = f"ID {item_terpilih.get('ID')} ditandai sudah dikembalikan."
                warna_notif = HIJAU

        # --------------------------------------------------------------------
        # PANEL KANAN BAWAH: KOTAK GAMBAR BARANG (KOSONG DULU SAAT INI)
        # --------------------------------------------------------------------
        bayang_g, tepi_g = bayangan_lembut(rect_gambar.w, rect_gambar.h, g(22), blur=20, alpha=60)
        layar.blit(bayang_g, (rect_gambar.x - tepi_g, rect_gambar.y - tepi_g + g(6)))
        pygame.draw.rect(layar, PUTIH, rect_gambar, border_radius=g(22))

        gx = rect_gambar.x + g(20)
        gy = rect_gambar.y + g(14)
        gw = rect_gambar.w - g(40)
        gh = rect_gambar.h - g(28)

        f_dt_j = font(16 * s, True)
        f_dt = font(13 * s)

        if mode in ("LAPOR", "ADUAN") and foto_pending_path:
            # Preview foto yang akan dilampirkan (belum disimpan)
            sisi_img = min(gh, int(gw * 0.42))
            box_img = pygame.Rect(gx, gy, sisi_img, gh)
            if gambar_ke_kotak(layar, foto_pending_path, box_img, s) and klik_kiri and box_img.collidepoint(pos_klik):
                foto_besar_path = foto_pending_path
            dx = box_img.right + g(16)
            dw = rect_gambar.right - g(20) - dx
            layar.blit(f_dt_j.render("Preview foto", True, BIRU_ITB), (dx, gy + g(2)))
            for idx_d, txt_d in enumerate([os.path.basename(foto_pending_path),
                                           "Belum disimpan: klik Simpan",
                                           "Klik gambar untuk memperbesar",
                                           "Klik 'x' untuk membatalkan foto"]):
                layar.blit(f_dt.render(potong_teks(txt_d, f_dt, dw), True, HITAM if idx_d == 0 else ABU_TEKS),
                           (dx, gy + g(28) + idx_d * g(21)))
        elif item_terpilih is None:
            kotak_kosong = pygame.Rect(gx, gy, gw, gh)
            pygame.draw.rect(layar, INPUT_BG, kotak_kosong, border_radius=g(14))
            pygame.draw.rect(layar, ABU_BORDER, kotak_kosong, 2, border_radius=g(14))
            t_info = font(14 * s, True).render("Preview Gambar Barang", True, BIRU_ITB)
            t_sub = font(12 * s).render("Klik barang pada daftar di atas untuk menampilkan fotonya", True, ABU_TEKS)
            layar.blit(t_info, (kotak_kosong.centerx - t_info.get_width() // 2, kotak_kosong.centery - g(16)))
            layar.blit(t_sub, (kotak_kosong.centerx - t_sub.get_width() // 2, kotak_kosong.centery + g(6)))
        else:
            sisi_img = min(gh, int(gw * 0.42))
            box_img = pygame.Rect(gx, gy, sisi_img, gh)
            path_item = cari_gambar_item(item_terpilih, tipe_item_terpilih)
            if gambar_ke_kotak(layar, path_item, box_img, s) and klik_kiri and box_img.collidepoint(pos_klik):
                foto_besar_path = path_item

            dx = box_img.right + g(16)
            dw = rect_gambar.right - g(20) - dx

            judul_brg = potong_teks(f"{item_terpilih.get('keyword')} ({item_terpilih.get('ID')})", f_dt_j, dw)
            layar.blit(f_dt_j.render(judul_brg, True, BIRU_ITB), (dx, gy + g(2)))

            lok_brg = item_terpilih.get("loc_found") if tipe_item_terpilih == "Temuan" else item_terpilih.get("lokasi", "-")
            baris_detail = [
                f"Status : {tipe_item_terpilih} ({item_terpilih.get('kategori', '-')})",
                f"Lokasi : {lok_brg}",
                f"Waktu  : {item_terpilih.get('waktu', '-')}",
                f"Kontak : {item_terpilih.get('nama_lengkap', '-')} ({item_terpilih.get('kontak', '-')})",
            ]
            for idx_d, txt_d in enumerate(baris_detail):
                layar.blit(f_dt.render(potong_teks(txt_d, f_dt, dw), True, HITAM),
                           (dx, gy + g(28) + idx_d * g(21)))
            if path_item:
                layar.blit(font(11 * s).render("Klik gambar untuk memperbesar", True, ABU_TEKS),
                           (dx, gy + g(28) + len(baris_detail) * g(21)))

        # ---- Lightbox: foto diperbesar di atas semua elemen ----
        if foto_besar_path:
            surf_b = muat_gambar(foto_besar_path)
            if surf_b is not None:
                gelap = pygame.Surface((lebar, tinggi), pygame.SRCALPHA)
                gelap.fill((8, 12, 40, 225))
                layar.blit(gelap, (0, 0))
                img_b = gambar_skala_fit(foto_besar_path, surf_b, int(lebar * 0.86), int(tinggi * 0.80))
                r_img_b = img_b.get_rect(center=(lebar // 2, tinggi // 2 - g(10)))
                pygame.draw.rect(layar, PUTIH, r_img_b.inflate(g(16), g(16)), border_radius=g(10))
                layar.blit(img_b, r_img_b)
                t_tutup = font(13 * s, True).render("Klik di mana saja atau tekan Esc untuk menutup", True, PUTIH)
                layar.blit(t_tutup, (lebar // 2 - t_tutup.get_width() // 2, r_img_b.bottom + g(20)))

        pygame.display.flip()


if __name__ == "__main__":
    layar_uji = pygame.display.set_mode(UKURAN_JENDELA, pygame.RESIZABLE)
    jalankan_main_menu(layar_uji, "Rasya Syamil Mumtaz", "19626166", False)

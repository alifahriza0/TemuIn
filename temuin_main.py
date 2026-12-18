import csv
import math
import os
import shutil
import sys
import uuid
import webbrowser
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
    UKURAN_JENDELA,
    UKURAN_MINIMUM,
    bayangan_lembut,
    buat_logo,
    bungkus_teks,
    font,
    potong_teks,
)
from temuin_peta import (
    FILE_PETA_PNG,
    LOKASI_PENITIPAN_BARU,
    LOKASI_PETA,
    MODE_PENEMUAN,
    MODE_PENITIPAN,
    ZOOM_MAKS,
    ZOOM_MIN,
    KameraPeta,
    bangunan_di,
    deteksi_lokasi,
    hitung_per_bangunan,
    hitung_per_lokasi,
    lokasi_by_id,
    lokasi_di_bangunan,
    muat_koordinat,
    teks_lokasi_item,
)
from temuin_auth import KesalahanAuth
from temuin_validation import normalisasi_telepon
from temuin_ui_state import batas_daftar
from temuin_klaim import (
    DIAJUKAN,
    DIBATALKAN,
    DISETUJUI,
    DITOLAK,
    KOLOM_PELAPORAN,
    KOLOM_PENGADUAN,
    LAPORAN_AKTIF,
    LAPORAN_MENUNGGU,
    PEMBATALAN_DIAJUKAN,
    MENUNGGU_PENGEMBALIAN,
    BUKTI_PENGEMBALIAN_DIAJUKAN,
    STATUS_PEMBATALAN,
    SELESAI,
    laporan_selesai,
    nama_depan,
    samarkan_nim,
)
from temuin_storage import KesalahanData, tulis_csv_pertahankan_kolom

CLOCK = pygame.time.Clock()

# Warna tambahan sesuai infografis peta ITB Jatinangor & tema biru
LATAR_LUAR = (243, 245, 250)      # #F3F5FA
PETA_BG_ATAS = (22, 34, 112)
PETA_BG_BAWAH = (22, 20, 84)
JALAN_KUNING = (244, 206, 62)
JALAN_TEPI = (186, 150, 32)
AIR_SITU = (165, 222, 248)
AIR_TEPI = (225, 245, 255)
HIJAU_LAPANG = (52, 168, 102)
GEDUNG_PUTIH = (244, 247, 252)
GEDUNG_BAYANG = (12, 16, 58)
KUNING_IKONIK = (245, 166, 35)
HIJAU_MAKAN = (46, 184, 114)
ABU_PARKIR = (195, 206, 224)

# Warna marker data di atas peta
# Palet redesign: Found Green #32B879, Missing Red #E85D65
WARNA_MARKER_TEMUAN = (50, 184, 121)   # ikon centang = barang ditemukan
WARNA_MARKER_ADUAN = (232, 93, 101)    # ikon tanda tanya = barang dicari/hilang
ORANYE_FILTER = (215, 130, 35)

# Warna bantu Phase 5 (UI/UX): teks sekunder lebih gelap agar kontras di atas
# panel putih, serta latar tombol nonaktif yang tetap terbaca.
TEKS_GELAP = (70, 80, 98)
ABU_NONAKTIF = (234, 238, 244)
HIJAU_TAB = (22, 118, 66)   # hijau lebih gelap khusus teks/tab agar kontras >= 4.5:1

# Token desain redesign UI (identitas navy-kuning)
NAVY = (23, 27, 85)             # Primary Navy #171B55
NAVY_PETA = (41, 57, 111)       # Map Navy #29396F
KUNING = (245, 213, 45)         # Accent Yellow #F5D52D
CYAN_GEDUNG = (140, 203, 229)   # Building Cyan #8CCBE5
HIJAU_TEMUAN = (50, 184, 121)   # Found Green #32B879
MERAH_ADUAN = (232, 93, 101)    # Missing Red #E85D65
PANEL_GELAP = (14, 18, 68)      # latar kontrol di atas peta
ABU_NETRAL = (96, 108, 138)
WARNA_GEDUNG_PETA = (146, 195, 220)   # warna blok gedung pada campus_map.png
WARNA_JALAN_PETA = (245, 222, 46)     # warna jalan pada campus_map.png

KATEGORI_LIST = [
    "Elektronik", "ATK", "Dompet", "Kartu",
    "Pakaian & Aksesoris", "Kunci", "Alat Ibadah", "Wadah Konsumsi",
]
LOKASI_PENITIPAN = [
    "GKU 1", "GKU 2", "GKU 3", "Gedung A/E", "Gedung Utama", "Sekretariat Ditsama",
]

# ----------------------------------------------------------------------------
# Data hanya berasal dari CSV asli. Tidak ada data contoh tersembunyi.
# ----------------------------------------------------------------------------

# ----------------------------------------------------------------------------
# LOKASI LOGIS PETA (definisi lengkap di temuin_peta.py)
# Bangunan A berisi dua lokasi penitipan: GKU 1 (OB) dan Sekretariat Ditsama.
# Lokasi lama yang tidak ada di peta baru tetap dipertahankan tanpa koordinat.
# ----------------------------------------------------------------------------
ZONA_PETA = LOKASI_PETA

# Label singkat untuk chip filter
LABEL_CHIP = {
    "GEDUNG A/E": "Ged. A/E*",
    "GKU 1": "GKU 1",
    "DITSAMA": "Ditsama",
    "GKU 2": "GKU 2",
    "GKU 3": "GKU 3",
    "GEDUNG UTAMA": "Ged. Utama",
    "GEDUNG A": "Gedung A",
    "GEDUNG E": "Gedung E",
    "GERBANG": "Gerbang*",
    "MASJID": "Masjid*",
    "LAB TERPADU": "Lab Terpadu*",
    "GEDUNG C/D/F": "Ged. C/D/F*",
    "ASRAMA": "Asrama*",
    "SARAGA": "Saraga*",
}

WARNA_LATAR_PETA = (38, 52, 111)  # sama dengan latar campus_map.png (#26346f)
WARNA_RESET = (245, 213, 45)      # Accent Yellow #F5D52D, kontras dengan biru


def deteksi_zona_dari_teks(teks_lokasi):
    return deteksi_lokasi(teks_lokasi)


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


def baca_waktu_kejadian(teks):
    """Isian waktu hilang/ditemukan; kosong = sekarang, None = tidak valid."""
    teks = " ".join((teks or "").replace(":", ".").split())
    if not teks:
        return datetime.now().strftime("%d/%m/%y %H.%M")
    for fmt in ("%d/%m/%y %H.%M", "%d/%m/%Y %H.%M", "%d/%m/%y", "%d/%m/%Y"):
        try:
            waktu = datetime.strptime(teks, fmt)
        except ValueError:
            continue
        return waktu.strftime("%d/%m/%y %H.%M") if waktu <= datetime.now() else None
    return None


def lolos_waktu(item, rentang_hari):
    """rentang_hari 0 = semua waktu. Data dengan waktu tak terbaca tetap ditampilkan."""
    if rentang_hari <= 0:
        return True
    u = umur_hari(item.get("waktu"))
    return u is None or u <= rentang_hari


def masih_aktif(item):
    """Permintaan baru tidak mengubah status aktif sampai penemu menyetujui."""
    return (item.get("status") or LAPORAN_AKTIF) == LAPORAN_AKTIF


def status_laporan(tipe, item, temuan_aktif):
    """Label status + warna untuk halaman 'My reports & status'."""
    if laporan_selesai(item):
        return "Selesai", HIJAU
    if item.get("status") == LAPORAN_MENUNGGU:
        return "Siap diambil", ORANYE_FILTER
    if tipe == "Aduan":
        z = deteksi_zona_dari_teks(item.get("lokasi", ""))
        kata = set(item.get("keyword", "").lower().split())
        mirip = [t for t in temuan_aktif if kata & set(t.get("keyword", "").lower().split())]
        total, _ = hitung_kecocokan(item.get("kategori"), z, mirip, "loc_found")
        if total:
            return "Ada kecocokan", ORANYE_FILTER
        return "Masih dicari", ABU_TEKS
    return "Menunggu pemilik", BIRU_AKSEN


KUNCI_TAB_SAYA = {
    "Pengambilanku": "klaim_saya",
    "Persetujuan": "perlu_persetujuan",
    "Pembatalan": "pengambilan",
    "Riwayat": "riwayat",
}
LABEL_KLAIM = {
    DIAJUKAN: "Menunggu konfirmasi",
    DITOLAK: "Ditolak",
    DISETUJUI: "Transaksi lama",
    SELESAI: "Selesai",
    PEMBATALAN_DIAJUKAN: "Pembatalan diajukan",
    MENUNGGU_PENGEMBALIAN: "Menunggu pengembalian",
    BUKTI_PENGEMBALIAN_DIAJUKAN: "Bukti kembali diajukan",
    DIBATALKAN: "Dibatalkan",
}
LABEL_PERAN = {"klaiman": "Pengambil", "penemu": "Penemu"}
METODE_BERALASAN = {"putuskan_klaim", "tolak_pembatalan", "ajukan_pembatalan", "buka_kembali_aduan", "putuskan_pengembalian"}


def label_klaim(k):
    if k["status"] == DISETUJUI and k.get("klaiman_ambil"):
        return "Menunggu serah terima"
    return LABEL_KLAIM.get(k["status"], k["status"])


def label_status_item(item, tipe=None):
    """Label status laporan yang konsisten dengan tabel 'Status Laporan & Klaim'.

    Sengaja tidak menghitung kecocokan lintas laporan agar halaman publik tidak
    membocorkan aktivitas klaim. Hanya status barang itu sendiri yang ditampilkan.
    """
    if laporan_selesai(item):
        return "Selesai"
    status = item.get("status") or LAPORAN_AKTIF
    if status == LAPORAN_MENUNGGU:
        return "Transaksi lama"
    if status == LAPORAN_AKTIF and tipe:
        return "Menunggu pemilik" if tipe == "Temuan" else "Masih dicari"
    return status


def warna_klaim(k):
    """Warna indikator status transaksi; teks status tetap ditampilkan."""
    status = k.get("status")
    if status == SELESAI:
        return HIJAU
    if status in (DITOLAK, PEMBATALAN_DIAJUKAN):
        return MERAH
    if status == DIBATALKAN:
        return (116, 124, 138)
    if status == DISETUJUI:
        return BIRU_AKSEN if k.get("klaiman_ambil") else HIJAU
    return ORANYE_FILTER


def _campur_warna(warna_a, warna_b, rasio):
    """Campur dua warna RGB; rasio 0 = warna_a, 1 = warna_b."""
    return tuple(max(0, min(255, int(a + (b - a) * rasio)))
                 for a, b in zip(warna_a, warna_b))


def gambar_tombol(layar, rect, label, warna, s, aktif=True, hover=False):
    """Tombol aksi dengan keadaan aktif, hover, dan nonaktif yang jelas.

    Nonaktif tidak hanya berubah warna: teks ikut diredupkan dan bingkai tetap
    terlihat, sehingga status tombol terbaca tanpa mengandalkan warna saja.
    """
    rad = int(9 * s)
    f_b = font(12 * s, True)
    teks = potong_teks(label, f_b, rect.w - int(14 * s))
    if not aktif:
        pygame.draw.rect(layar, ABU_NONAKTIF, rect, border_radius=rad)
        pygame.draw.rect(layar, ABU_BORDER, rect, 1, border_radius=rad)
        t = f_b.render(teks, True, (132, 140, 154))
        layar.blit(t, (rect.centerx - t.get_width() // 2,
                       rect.centery - t.get_height() // 2))
        return
    isi = _campur_warna(warna, PUTIH, 0.16) if hover else warna
    pygame.draw.rect(layar, isi, rect, border_radius=rad)
    pygame.draw.rect(layar, _campur_warna(warna, HITAM, 0.24), rect,
                     2 if hover else 1, border_radius=rad)
    t = f_b.render(teks, True, PUTIH)
    layar.blit(t, (rect.centerx - t.get_width() // 2,
                   rect.centery - t.get_height() // 2))


def gambar_tab(layar, rect, judul, s, aktif=False, hover=False, warna=BIRU_ITB,
               subjudul=None, ikon=None, jumlah=None):
    """Tab konsisten: aktif, hover, dan tidak aktif dibedakan bentuk + teks."""
    rad = int(9 * s)
    pad = int(10 * s)
    if aktif:
        isi, garis, warna_teks = warna, warna, PUTIH
        # Subjudul nyaris putih (bukan tint pekat) supaya teks kecil tetap kontras.
        warna_sub = _campur_warna(PUTIH, warna, 0.10)
        tebal = 2
    elif hover:
        isi = _campur_warna(warna, PUTIH, 0.92)
        garis = warna
        warna_teks, warna_sub = warna, TEKS_GELAP
        tebal = 2
    else:
        isi, garis = INPUT_BG, ABU_BORDER
        warna_teks, warna_sub = HITAM, TEKS_GELAP
        tebal = 1
    pygame.draw.rect(layar, isi, rect, border_radius=rad)
    pygame.draw.rect(layar, garis, rect, tebal, border_radius=rad)

    kiri = rect.x + pad
    if ikon in ("temuan", "aduan"):
        r_ikon = max(6, int(min(rect.h * 0.20, 11 * s)))
        gambar_marker(layar, ikon, kiri + r_ikon, rect.centery, None, s, r_ikon)
        kiri += 2 * r_ikon + int(8 * s)

    kanan = rect.right - pad
    if jumlah is not None:
        f_jml = font(10 * s, True)
        teks_jml = str(jumlah)
        w_jml = max(int(20 * s), f_jml.size(teks_jml)[0] + int(12 * s))
        h_jml = max(int(16 * s), int(20 * s))
        r_jml = pygame.Rect(kanan - w_jml, rect.centery - h_jml // 2, w_jml, h_jml)
        pygame.draw.rect(layar, PUTIH if aktif else _campur_warna(warna, PUTIH, 0.84),
                         r_jml, border_radius=h_jml // 2)
        if not aktif:
            pygame.draw.rect(layar, _campur_warna(warna, PUTIH, 0.52), r_jml, 1,
                             border_radius=h_jml // 2)
        t_jml = f_jml.render(teks_jml, True, warna)
        layar.blit(t_jml, (r_jml.centerx - t_jml.get_width() // 2,
                           r_jml.centery - t_jml.get_height() // 2))
        kanan = r_jml.x - int(6 * s)

    lebar_teks = max(10, kanan - kiri)
    f_judul = font(13 * s, True)
    for ukuran_f in (12, 11):   # kecilkan font bila judul tidak muat (panel lebih sempit)
        if f_judul.size(judul)[0] <= lebar_teks:
            break
        f_judul = font(ukuran_f * s, True)
    if subjudul:
        f_sub = font(10 * s)
        tinggi = f_judul.get_height() + f_sub.get_height() + int(1 * s)
        y = rect.centery - tinggi // 2
        t_judul = f_judul.render(potong_teks(judul, f_judul, lebar_teks), True, warna_teks)
        t_sub = f_sub.render(potong_teks(subjudul, f_sub, lebar_teks), True, warna_sub)
        layar.blit(t_judul, (kiri, y))
        layar.blit(t_sub, (kiri, y + f_judul.get_height() + int(1 * s)))
    else:
        t_judul = f_judul.render(potong_teks(judul, f_judul, lebar_teks), True, warna_teks)
        layar.blit(t_judul, (kiri, rect.centery - t_judul.get_height() // 2))


def gambar_badge_status(layar, rect, label, warna, s):
    """Badge status: titik warna + teks gelap. Teks tetap jelas tanpa warna."""
    rad = max(4, rect.h // 2)
    latar = _campur_warna(warna, PUTIH, 0.86)
    garis = _campur_warna(warna, PUTIH, 0.56)
    pygame.draw.rect(layar, latar, rect, border_radius=rad)
    pygame.draw.rect(layar, garis, rect, 1, border_radius=rad)
    r_titik = max(3, int(3.2 * s))
    cx = rect.x + int(11 * s)
    pygame.draw.circle(layar, warna, (cx, rect.centery), r_titik)
    f_b = font(11 * s, True)
    x_teks = rect.x + int(20 * s)
    lebar = max(8, rect.right - int(7 * s) - x_teks)
    teks = potong_teks(label, f_b, lebar)
    t = f_b.render(teks, True, HITAM)
    layar.blit(t, (x_teks, rect.centery - t.get_height() // 2))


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


_CACHE_IKON = {}


def _surface_ikon(nama, ukuran, warna):
    """Ikon vektor sederhana, digambar 4x lalu diperkecil agar tepinya halus."""
    kunci = (nama, ukuran, warna)
    if kunci in _CACHE_IKON:
        return _CACHE_IKON[kunci]
    ss = 4
    d = ukuran * ss
    surf = pygame.Surface((d, d), pygame.SRCALPHA)
    k = d / 100.0
    P = lambda x, y: (int(x * k), int(y * k))
    tebal = max(2, int(8 * k))

    def garis(a, b, t=tebal):
        pygame.draw.line(surf, warna, P(*a), P(*b), t)
        pygame.draw.circle(surf, warna, P(*a), t // 2)
        pygame.draw.circle(surf, warna, P(*b), t // 2)

    def poli(*titik, t=tebal):
        for a, b in zip(titik, titik[1:]):
            garis(a, b, t)

    if nama == "cari":          # kaca pembesar
        pygame.draw.circle(surf, warna, P(42, 42), int(26 * k), tebal)
        garis((62, 62), (84, 84), int(11 * k))
    elif nama == "temu":        # kotak dengan centang
        pygame.draw.rect(surf, warna, pygame.Rect(P(18, 38), (int(64 * k), int(46 * k))), tebal,
                         border_radius=int(6 * k))
        poli((18, 38), (30, 20), (70, 20), (82, 38))
        poli((36, 62), (46, 72), (66, 50))
    elif nama == "daftar":      # daftar
        for y in (28, 50, 72):
            pygame.draw.circle(surf, warna, P(22, y), int(5.5 * k))
            garis((38, y), (82, y), int(8 * k))
    elif nama == "status":      # papan klip dengan centang
        pygame.draw.rect(surf, warna, pygame.Rect(P(24, 22), (int(52 * k), int(66 * k))), tebal,
                         border_radius=int(8 * k))
        pygame.draw.rect(surf, warna, pygame.Rect(P(37, 12), (int(26 * k), int(18 * k))),
                         border_radius=int(5 * k))
        poli((38, 58), (47, 67), (64, 46))
    elif nama == "keluar":      # pintu dan panah keluar
        poli((54, 18), (24, 18), (24, 82), (54, 82))
        garis((42, 50), (86, 50))
        poli((70, 34), (86, 50), (70, 66))
    elif nama == "kamera":      # kamera / foto
        pygame.draw.rect(surf, warna, pygame.Rect(P(12, 30), (int(76 * k), int(54 * k))), tebal,
                         border_radius=int(9 * k))
        pygame.draw.circle(surf, warna, P(50, 57), int(15 * k), tebal)
        poli((33, 30), (40, 17), (60, 17), (67, 30))
    elif nama == "plus":
        garis((50, 22), (50, 78))
        garis((22, 50), (78, 50))
    elif nama == "minus":
        garis((22, 50), (78, 50))
    elif nama == "layar_penuh":  # sudut keluar
        poli((20, 40), (20, 20), (40, 20))
        poli((60, 20), (80, 20), (80, 40))
        poli((20, 60), (20, 80), (40, 80))
        poli((60, 80), (80, 80), (80, 60))
    elif nama == "ciut_penuh":   # sudut masuk
        poli((40, 20), (40, 40), (20, 40))
        poli((60, 20), (60, 40), (80, 40))
        poli((40, 80), (40, 60), (20, 60))
        poli((60, 80), (60, 60), (80, 60))
    hasil = pygame.transform.smoothscale(surf, (ukuran, ukuran))
    _CACHE_IKON[kunci] = hasil
    return hasil


def gambar_ikon(layar, nama, cx, cy, ukuran, warna):
    """Menggambar ikon bernama di tengah (cx, cy)."""
    ukuran = max(8, int(ukuran))
    surf = _surface_ikon(nama, ukuran, tuple(warna))
    layar.blit(surf, (int(cx - ukuran / 2), int(cy - ukuran / 2)))


_CACHE_MARKER = {}


def _surface_marker(bentuk, r):
    kunci = (bentuk, r)
    if kunci in _CACHE_MARKER:
        return _CACHE_MARKER[kunci]
    ss = 4
    ukuran = 2 * r + 4
    d = ukuran * ss
    surf = pygame.Surface((d, d), pygame.SRCALPHA)
    c, rr = d // 2, r * ss
    warna = WARNA_MARKER_TEMUAN if bentuk == "temuan" else WARNA_MARKER_ADUAN
    pygame.draw.circle(surf, PUTIH, (c, c), rr)
    pygame.draw.circle(surf, warna, (c, c), rr - max(2, int(r * 0.18 * ss)))
    t = max(3, int(rr * 0.2))
    if bentuk == "temuan":      # centang
        titik = [(c - 0.42 * rr, c + 0.02 * rr), (c - 0.10 * rr, c + 0.36 * rr), (c + 0.44 * rr, c - 0.30 * rr)]
        pygame.draw.lines(surf, PUTIH, False, titik, t)
        for p in titik:
            pygame.draw.circle(surf, PUTIH, (int(p[0]), int(p[1])), t // 2)
    else:                       # tanda tanya = sedang dicari
        glif = font(max(8, int(rr * 1.25)), True).render("?", True, PUTIH)
        surf.blit(glif, (c - glif.get_width() // 2, c - glif.get_height() // 2))
    hasil = pygame.transform.smoothscale(surf, (ukuran, ukuran))
    _CACHE_MARKER[kunci] = hasil
    return hasil


def gambar_marker(surface, bentuk, x, y, jumlah, s, r=None):
    """Ikon status: lingkaran hijau + centang = ditemukan, merah + ? = dicari.

    jumlah=None menampilkan glif ikon; bila diisi, angka ditampilkan di dalam lingkaran.
    """
    r = int(r or max(8, int(11 * s)))
    surf = _surface_marker(bentuk, r)
    surface.blit(surf, (int(x - surf.get_width() / 2), int(y - surf.get_height() / 2)))
    if jumlah is not None:
        pygame.draw.circle(surface, WARNA_MARKER_TEMUAN if bentuk == "temuan" else WARNA_MARKER_ADUAN,
                           (int(x), int(y)), max(2, r - 2))
        t = font(max(9, int(11 * s)), True).render(str(jumlah), True, NAVY if bentuk == "temuan" else PUTIH)
        surface.blit(t, (x - t.get_width() // 2, y - t.get_height() // 2))


def _ukuran_pill(nt, na, s):
    f = font(max(10, int(12 * s)), True)
    pad, r_ikon, celah, sekat = int(7 * s), int(8 * s), int(5 * s), int(10 * s)
    segmen = [n for n in (nt, na) if n]
    lebar = 2 * pad + sum(2 * r_ikon + celah + f.size(str(n))[0] for n in segmen) + sekat * max(0, len(segmen) - 1)
    return lebar, int(27 * s)


_CACHE_MASK_RECT = {}


def buat_mask_label(gambar_peta):
    """Mask piksel putih (label teks yang tertanam di campus_map.png) agar marker tidak menimpanya."""
    try:
        return pygame.mask.from_threshold(gambar_peta, (255, 255, 255, 255), (14, 14, 14, 255))
    except Exception:
        return None


def overlap_label(mask_label, kamera, rect_layar):
    """Jumlah piksel label peta yang tertutup rect (koordinat layar). 0 bila aman."""
    if mask_label is None:
        return 0
    x0, y0 = kamera.layar_ke_peta(rect_layar.left, rect_layar.top)
    x1, y1 = kamera.layar_ke_peta(rect_layar.right, rect_layar.bottom)
    w, h = int(x1 - x0), int(y1 - y0)
    if w < 1 or h < 1:
        return 0
    kunci = (min(w, 1500), min(h, 800))
    kotak = _CACHE_MASK_RECT.get(kunci)
    if kotak is None:
        if len(_CACHE_MASK_RECT) > 300:
            _CACHE_MASK_RECT.clear()
        kotak = pygame.mask.Mask(kunci, fill=True)
        _CACHE_MASK_RECT[kunci] = kotak
    return mask_label.overlap_area(kotak, (int(x0), int(y0)))

#s=ukuran jendela
def gambar_pill(layar, rect, nt, na, s, hover=False, selected=False, arah="bawah"):
    """Marker bangunan: pill putih dengan ikon + angka per kategori, pemisah tipis, dan penunjuk."""
    f = font(max(10, int(12 * s)), True)
    pad, r_ikon, celah, sekat = int(7 * s), int(8 * s), int(5 * s), int(10 * s)
    rad = rect.h // 2
    #SRCALPHA= biar ada bayangan. R,G,B,A(transparansi)
    bayang = pygame.Surface((rect.w + 10, rect.h + 12), pygame.SRCALPHA)
    pygame.draw.rect(bayang, (6, 8, 36, 95), (5, 6, rect.w, rect.h), border_radius=rad)
    layar.blit(bayang, (rect.x - 5, rect.y - 3))
    isi = (255, 247, 205) if selected else ((236, 244, 255) if hover else PUTIH)
    garis_w, tebal = ((KUNING, 3) if selected else (BIRU_AKSEN, 2) if hover else ((190, 199, 220), 1))
    pygame.draw.rect(layar, isi, rect, border_radius=rad)
    pygame.draw.rect(layar, garis_w, rect, tebal, border_radius=rad)
    pt = int(5 * s)
    # Penunjuk mengarah ke bangunan: "bawah" = pill di atas bangunan, "atas" = di bawahnya,
    # "kanan" = pill di kiri bangunan, "kiri" = pill di kanan bangunan.
    if arah == "atas":
        p1, p2, ujung = (rect.centerx - pt, rect.top + 1), (rect.centerx + pt, rect.top + 1), (rect.centerx, rect.top - pt)
    elif arah == "kanan":
        p1, p2, ujung = (rect.right - 1, rect.centery - pt), (rect.right - 1, rect.centery + pt), (rect.right + pt, rect.centery)
    elif arah == "kiri":
        p1, p2, ujung = (rect.left + 1, rect.centery - pt), (rect.left + 1, rect.centery + pt), (rect.left - pt, rect.centery)
    else:
        p1, p2, ujung = (rect.centerx - pt, rect.bottom - 1), (rect.centerx + pt, rect.bottom - 1), (rect.centerx, rect.bottom + pt)
    pygame.draw.polygon(layar, isi, [p1, p2, ujung])
    pygame.draw.line(layar, garis_w, p1, ujung, max(1, tebal - 1))
    pygame.draw.line(layar, garis_w, p2, ujung, max(1, tebal - 1))
    x, cy = rect.x + pad, rect.centery
    segmen = [(b, n) for b, n in (("temuan", nt), ("aduan", na)) if n]
    for i, (bentuk, n) in enumerate(segmen):
        gambar_marker(layar, bentuk, x + r_ikon, cy, None, s, r_ikon)
        t = f.render(str(n), True, NAVY)
        layar.blit(t, (x + 2 * r_ikon + celah, cy - t.get_height() // 2))
        x += 2 * r_ikon + celah + t.get_width()
        if i < len(segmen) - 1:
            pygame.draw.line(layar, (200, 207, 224), (x + sekat // 2, cy - rect.h // 3),
                             (x + sekat // 2, cy + rect.h // 3), 1)
            x += sekat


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


def _folder_data_aktif():
    return os.path.dirname(os.path.abspath(__file__))


def muat_data_csv():
    from temuin_storage import baca_csv
    def muat(nama):
        path=os.path.join(_folder_data_aktif(),nama)
        if not os.path.isfile(path):
            return []
        return [dict(row) for row in baca_csv(path)[1] if row.get("ID")]
    return muat("pelaporan.csv"),muat("pengaduan.csv")


def simpan_data_csv(temuan, aduan):
    folder = _folder_data_aktif()
    path_pelaporan = os.path.join(folder, "pelaporan.csv")
    path_pengaduan = os.path.join(folder, "pengaduan.csv")

    # Phase 4: semua kolom lama & tambahan (owner_account_id, transaksi_id,
    # schema_version, kolom buatan pengguna) dipertahankan; ditulis atomik.
    # Laporan baru dan perubahan status kini lewat temuin_klaim.LayananKlaim.
    tulis_csv_pertahankan_kolom(path_pelaporan, temuan, KOLOM_PELAPORAN)
    tulis_csv_pertahankan_kolom(path_pengaduan, aduan, KOLOM_PENGADUAN)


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
    """Folder data aktif (default folder program; demo memakai TEMUIN_DATA_DIR)."""
    return _folder_data_aktif()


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
# PETA KAMPUS (campus_map.png apa adanya, tanpa digambar ulang)
# ----------------------------------------------------------------------------
def muat_gambar_peta():
    """Memuat campus_map.png. Bila gagal, pakai bidang polos seukuran peta."""
    data = muat_koordinat()
    ukuran = (data["canvas"]["width"], data["canvas"]["height"])
    try:
        gambar = pygame.image.load(FILE_PETA_PNG).convert()
        if gambar.get_size() != ukuran:
            gambar = None
    except Exception:
        gambar = None
    if gambar is None:
        gambar = pygame.Surface(ukuran)
        gambar.fill(WARNA_LATAR_PETA)
    return gambar, data["markers"]


_CACHE_PETA = {}


def render_peta(gambar_peta, kamera, ukuran_viewport):
    """Potongan peta yang terlihat, diskalakan dengan transformasi kamera yang sama."""
    vx, vy, _, _ = kamera.viewport
    x0, y0, x1, y1 = kamera.area_tampil()
    sx0, sy0 = int(math.floor(x0)), int(math.floor(y0))
    sx1, sy1 = int(math.ceil(x1)), int(math.ceil(y1))
    kunci = (sx0, sy0, sx1, sy1, round(kamera.skala(), 5), ukuran_viewport)
    if _CACHE_PETA.get("kunci") == kunci:
        return _CACHE_PETA["surf"]
    surf = pygame.Surface(ukuran_viewport)
    surf.fill(WARNA_LATAR_PETA)
    if sx1 > sx0 and sy1 > sy0:
        potongan = gambar_peta.subsurface(pygame.Rect(sx0, sy0, sx1 - sx0, sy1 - sy0))
        kiri, atas = kamera.peta_ke_layar(sx0, sy0)
        kanan, bawah = kamera.peta_ke_layar(sx1, sy1)
        ukuran = (max(1, round(kanan - kiri)), max(1, round(bawah - atas)))
        surf.blit(pygame.transform.smoothscale(potongan, ukuran), (round(kiri - vx), round(atas - vy)))
    _CACHE_PETA["kunci"], _CACHE_PETA["surf"] = kunci, surf
    return surf


# ----------------------------------------------------------------------------
# WIDGET INPUT SEDERHANA UNTUK FORM DI PANEL KANAN
# ----------------------------------------------------------------------------
class FieldTeks:
    def __init__(self, label, placeholder, maks=55):
        self.label = label
        self.placeholder = placeholder
        self.rect = pygame.Rect(0, 0, 0, 0)
        self.text = ""
        self.active = False
        self.maks = maks

    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.active = self.rect.collidepoint(event.pos)
        elif event.type == pygame.KEYDOWN and self.active:
            if event.key == pygame.K_BACKSPACE:
                self.text = self.text[:-1]
            elif event.key not in (pygame.K_RETURN, pygame.K_TAB, pygame.K_ESCAPE, pygame.K_F11):
                if event.unicode and event.unicode.isprintable() and len(self.text) < self.maks:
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
def jalankan_main_menu(layar, nama_user, nim_user, layar_penuh=False, sesi_token=""):
    """Menu utama. Wajib dipanggil dari temuin_login setelah login berhasil.

    ``sesi_token`` dipakai lapisan logika (temuin_ktm) untuk memastikan
    hanya mahasiswa berizin yang dapat menyimpan laporan baru.
    """
    pygame.display.set_caption("TemuIn - Main Menu Peta Kampus ITB")

    def cek_izin_lapor():
        """Return pesan error bila akun tidak boleh membuat laporan, atau None."""
        from temuin_auth import KesalahanAuth
        from temuin_login import layanan_ktm

        try:
            layanan_ktm().pastikan_boleh_membuat_laporan(nim_user, sesi_token)
        except KesalahanAuth as error:
            return str(error)
        except OSError:
            return "Data akun tidak bisa dibaca."
        return None

    temuan_list, aduan_list = muat_data_csv()
    gambar_peta, bangunan_peta = muat_gambar_peta()
    mask_label_peta = buat_mask_label(gambar_peta)
    kamera = KameraPeta(*gambar_peta.get_size())

    # State navigasi opsi kanan:
    # "MENU", "ADUAN", "LAPOR", "BROWSE", "SAYA"
    mode = "MENU"

    # State peta: zoom/geser lewat kamera, filter lokasi penemuan/penitipan
    zona_aktif = None
    mode_lokasi = MODE_PENEMUAN
    popup_bangunan = None      # kode bangunan yang lokasi logisnya sedang dipilih (A)
    drag_awal = None           # posisi mouse saat tombol ditekan di peta
    drag_terakhir = None
    sedang_drag = False
    kontrol_peta = []          # rect tombol di atas peta (frame sebelumnya)
    peta_penuh = False         # True = peta memenuhi jendela (tombol kontrol peta / Esc)
    pill_state = {}            # kode bangunan -> posisi marker terpilih (stabil antar frame)

    # State filter & pilihan item
    kat_terpilih = "SEMUA"
    zona_filter = None
    rentang_hari = 0          # 0 = semua waktu, 7 / 30 = batasi umur laporan
    hasil_cocok = None        # info kecocokan setelah menyimpan laporan/aduan
    browse_tab = "Temuan"     # tab di Browse: "Temuan" (found items) / "Aduan" (lost reports)
    browse_choice = True      # tampilkan pemilih mode dulu saat membuka Jelajahi
    dd_kat = Dropdown("Kategori", KATEGORI_LIST)
    dd_zona = Dropdown("Lokasi (klik peta)", [z["nama"] + ("" if z["bangunan"] else " *") for z in ZONA_PETA])
    opsi_titip = [lokasi_by_id(i) for i in LOKASI_PENITIPAN_BARU]
    dd_titip = Dropdown("Dititipkan di", [
        f"{z['nama']} ({z['penyimpan']})"
        if z.get("penyimpan") else z["nama"]
        for z in opsi_titip
    ])
    form_titip_idx = 1  # default Sekretariat Ditsama (sama seperti versi sebelumnya)
    foto_pending_path = None  # foto yang dipilih di form (belum disimpan)
    foto_besar_path = None    # foto yang sedang diperbesar (lightbox)
    bukti_preview_id, bukti_preview_path, bukti_kembali_preview_path = None, None, None
    item_terpilih = None      # Item yang diklik untuk ditampilkan di kotak gambar bawah
    tipe_item_terpilih = ""   # "Temuan" atau "Aduan"
    scroll_idx = 0
    pesan_notif = ""
    warna_notif = HIJAU

    # State Phase 4: klaim & transaksi
    klaim_item = None         # laporan temuan yang sedang diklaim (mode "KLAIM")
    cek_klaim = (None, "")    # (ID laporan, alasan tidak bisa klaim) untuk tombol klaim
    saya_tab = "Laporanku"
    ringkasan = None          # hasil layanan_klaim().ringkasan_saya()
    pilih_klaim = None        # ringkasan transaksi yang dipilih di halaman status
    inp_bukti = FieldTeks("Keterangan (opsional)", "Barang sudah saya ambil...", maks=300)
    foto_bukti_pending = ""
    foto_kembali_pending = {}  # file terpilih per transaksi, belum disimpan
    inp_alasan = FieldTeks("Alasan (untuk tolak / pembatalan / buka kembali)",
                           "Tulis alasan singkat", maks=200)

    def klaim_srv():
        from temuin_login import layanan_klaim

        return layanan_klaim()

    def muat_ulang():
        """Membaca ulang CSV & ringkasan transaksi setelah setiap aksi."""
        nonlocal temuan_list, aduan_list, ringkasan, item_terpilih, pilih_klaim, cek_klaim
        nonlocal saya_tab, scroll_idx, bukti_preview_id, bukti_preview_path, bukti_kembali_preview_path
        bukti_preview_id, bukti_preview_path, bukti_kembali_preview_path = None, None, None
        temuan_list, aduan_list = muat_data_csv()
        cek_klaim = (None, "")
        ringkasan = None
        if mode == "SAYA":
            try:
                ringkasan = klaim_srv().ringkasan_saya(nim_user, sesi_token)
            except (KesalahanAuth, KesalahanData, OSError, ValueError) as error:
                ringkasan = {"error": str(error)}
        if item_terpilih is not None:
            sumber = temuan_list if tipe_item_terpilih == "Temuan" else aduan_list
            item_terpilih = next((x for x in sumber if x.get("ID") == item_terpilih.get("ID")), None)
        if pilih_klaim is not None:
            ident = pilih_klaim["id"]
            pilih_klaim = None
            if ringkasan and "error" not in ringkasan:
                for tab, kunci in KUNCI_TAB_SAYA.items():
                    cocok = next((k for k in ringkasan[kunci] if k["id"] == ident), None)
                    if cocok is not None:
                        pilih_klaim = cocok
                        if saya_tab != tab:
                            saya_tab, scroll_idx = tab, 0
                        break

    def aksi(nama, *args, sukses=""):
        """Menjalankan aksi LayananKlaim; semua otorisasi dicek di layanan."""
        nonlocal pesan_notif, warna_notif
        try:
            hasil = getattr(klaim_srv(), nama)(nim_user, sesi_token, *args)
        except (KesalahanAuth, KesalahanData, OSError, ValueError) as error:
            pesan_notif, warna_notif = (str(error) or "Aksi gagal."), MERAH
            return None
        pesan_notif, warna_notif = sukses, HIJAU
        inp_alasan.text = ""
        muat_ulang()
        return True if hasil is None else hasil

    # Field input untuk Pencarian
    inp_cari_kw = FieldTeks("Kata Kunci Barang", "Contoh: Tumbler, Laptop, KTM...")

    def buka_browse(kunci):
        """Masuk ke daftar barang setelah pengguna memilih salah satu mode."""
        nonlocal browse_tab, browse_choice, scroll_idx, item_terpilih, tipe_item_terpilih
        browse_tab = kunci
        browse_choice = False
        scroll_idx = 0
        item_terpilih = None
        tipe_item_terpilih = ""
        inp_cari_kw.active = True

    # Field input untuk Pelaporan & Pengaduan
    inp_form_kw = FieldTeks("Keyword Barang", "Contoh: Laptop Lenovo / Tumbler Biru")
    inp_form_desc = FieldTeks("Deskripsi Singkat", "Ciri-ciri warna, merek, kondisi...")
    inp_form_lok = FieldTeks("Detail Lokasi (Ruang/Gedung)", "Contoh: GKU 2 Lt 3 / Lab Terpadu")
    inp_form_waktu = FieldTeks("Waktu Kejadian", "tgl/bln/thn jam.mnt", maks=16)
    form_kat_idx = 0
    form_zona_idx = ZONA_PETA.index(lokasi_by_id("GKU 1"))

    # Field input untuk Konfirmasi Status
    konf_jenis = "Temuan"
    inp_konf_id = FieldTeks("ID Barang / Aduan", "Contoh: LF1234 atau A5001B")
    inp_konf_nim = FieldTeks("NIM Pelapor / Pengadu", "Masukkan NIM untuk verifikasi")
    sisa_percobaan = 3

    ukuran_jendela = layar.get_size()

    def fokus_lokasi(zona, zoom=2.5):
        """Memperbesar peta ke bangunan lokasi. Lokasi lama (tanpa koordinat) tidak menggeser peta."""
        nonlocal zona_aktif
        zona_aktif = zona
        if zona is None:
            kamera.reset()
        elif zona["bangunan"]:
            b = bangunan_peta[zona["bangunan"]]
            kamera.fokus(b["x"], b["y"], zoom)

    def reset_peta():
        nonlocal zona_filter, zona_aktif, popup_bangunan, scroll_idx
        zona_filter = None
        zona_aktif = None
        popup_bangunan = None
        scroll_idx = 0
        kamera.reset()

    def pilih_lokasi(zona):
        """Lokasi logis dipilih dari peta (bangunan / opsi A / lokasi lama)."""
        nonlocal zona_filter, scroll_idx, form_zona_idx, form_titip_idx, popup_bangunan
        popup_bangunan = None
        if mode == "BROWSE":
            zona_filter = zona
            scroll_idx = 0
        elif mode == "LAPOR" and mode_lokasi == MODE_PENITIPAN and zona["id"] in LOKASI_PENITIPAN_BARU:
            form_titip_idx = LOKASI_PENITIPAN_BARU.index(zona["id"])
        elif mode in ("LAPOR", "ADUAN"):
            form_zona_idx = ZONA_PETA.index(zona)
        fokus_lokasi(zona, 2.5)

    def reset_ke_menu():
        nonlocal mode, zona_filter, scroll_idx, pesan_notif, zona_aktif, popup_bangunan
        nonlocal kat_terpilih, rentang_hari, hasil_cocok, foto_pending_path, pilih_klaim
        mode = "MENU"
        pilih_klaim = None
        foto_pending_path = None
        popup_bangunan = None
        dd_kat.terbuka = False
        dd_zona.terbuka = False
        dd_titip.terbuka = False
        kat_terpilih = "SEMUA"
        rentang_hari = 0
        hasil_cocok = None
        zona_filter = None
        zona_aktif = None
        scroll_idx = 0
        pesan_notif = ""
        kamera.reset()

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

        # Geometri Tata Letak (sesuai sketsa: Peta di kiri, TemuIn + Opsi + Gambar di kanan)
        pad_luar = g(20)
        gap = g(20)
        lebar_peta = int((lebar - 2 * pad_luar - gap) * 0.59)   # peta ~59% area konten
        lebar_kanan = lebar - 2 * pad_luar - gap - lebar_peta

        if peta_penuh:
            # Peta penuh: peta mengisi jendela; panel kanan sengaja digeser ke luar
            # layar sehingga seluruh logika panel tetap utuh tetapi tidak tampak/tak bisa diklik.
            rect_peta = pygame.Rect(pad_luar, pad_luar, lebar - 2 * pad_luar, tinggi - 2 * pad_luar)
            x_kanan = lebar + gap
        else:
            rect_peta = pygame.Rect(pad_luar, pad_luar, lebar_peta, tinggi - 2 * pad_luar)
            x_kanan = rect_peta.right + gap
        h_header = g(58)
        h_gambar = int((tinggi - 2 * pad_luar - h_header - 2 * g(14)) * 0.30)
        h_opsi = tinggi - 2 * pad_luar - h_header - h_gambar - 2 * g(14)

        rect_header = pygame.Rect(x_kanan, pad_luar, lebar_kanan, h_header)
        rect_opsi = pygame.Rect(x_kanan, rect_header.bottom + g(14), lebar_kanan, h_opsi)
        rect_gambar = pygame.Rect(x_kanan, rect_opsi.bottom + g(14), lebar_kanan, h_gambar)

        mouse_pos = pygame.mouse.get_pos()

        # Kamera peta memakai viewport = panel peta; zoom/geser dianimasikan halus.
        kamera.atur_viewport(*rect_peta)
        kamera.perbarui(dt)

        # Siapkan data terfilter. Daftar kanan dan marker peta memakai sumber yang sama,
        # sehingga filter di daftar otomatis mengubah marker di peta.
        marker_temuan = [it for it in temuan_list if masih_aktif(it)]
        marker_aduan = [it for it in aduan_list if masih_aktif(it)]
        r_ok = ringkasan if (mode == "SAYA" and ringkasan and "error" not in ringkasan) else None
        if mode == "BROWSE":
            kw = inp_cari_kw.text.strip().lower()

            def lolos(it):
                cocok_kat = (kat_terpilih == "SEMUA" or it.get("kategori", "").lower() == kat_terpilih.lower())
                cocok_kw = (not kw or kw in it.get("keyword", "").lower() or kw in it.get("deskripsi", "").lower())
                return cocok_kat and cocok_kw and lolos_waktu(it, rentang_hari)

            marker_temuan = [it for it in marker_temuan if lolos(it)] if browse_tab == "Temuan" else []
            marker_aduan = [it for it in marker_aduan if lolos(it)] if browse_tab == "Aduan" else []
        elif mode == "SAYA":
            # Kepemilikan hanya lewat owner_account_id (bukan NIM) - lihat temuin_klaim.
            lap_saya = r_ok["laporan"] if r_ok else []
            marker_temuan = [it for t, it in lap_saya if t == "Temuan" and masih_aktif(it)]
            marker_aduan = [it for t, it in lap_saya if t == "Aduan" and masih_aktif(it)]

        def di_zona(it, tipe):
            """Filter lokasi memakai deteksi yang sama dengan hitungan marker di peta."""
            if zona_filter is None:
                return True
            teks = teks_lokasi_item(it, tipe, mode_lokasi)
            lok = deteksi_lokasi(teks) if teks is not None else None
            return lok is not None and lok["id"] == zona_filter["id"]

        daftar_tampil = []
        if mode == "BROWSE":
            daftar_tampil += [("Temuan", it) for it in marker_temuan if di_zona(it, "Temuan")]
            daftar_tampil += [("Aduan", it) for it in marker_aduan if di_zona(it, "Aduan")]
        elif mode == "SAYA":
            if saya_tab == "Laporanku":
                daftar_tampil = lap_saya
            elif r_ok:
                daftar_tampil = [("Klaim", k) for k in r_ok[KUNCI_TAB_SAYA[saya_tab]]]

        # Hitungan per lokasi logis & per bangunan fisik sesuai mode filter peta
        hitung_lok, _ = hitung_per_lokasi(marker_temuan, marker_aduan, mode_lokasi)
        hitung_bgn = hitung_per_bangunan(hitung_lok)

        # --------------------------------------------------------------------
        # EVENT HANDLING
        # --------------------------------------------------------------------
        klik_kiri = False
        pos_klik = (0, 0)
        klik_peta = None   # klik (tanpa drag) di badan peta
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
            if (event.type == pygame.DROPFILE and mode == "SAYA" and pilih_klaim
                    and pilih_klaim["status"] == MENUNGGU_PENGEMBALIAN and pilih_klaim["peran"] == "klaiman"):
                foto_kembali_pending[pilih_klaim["id"]] = event.file
                continue
            if event.type == pygame.DROPFILE and mode == "KLAIM":
                foto_bukti_pending = event.file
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
                if mode == "BROWSE" and browse_choice and event.key in (pygame.K_1, pygame.K_2):
                    buka_browse("Temuan" if event.key == pygame.K_1 else "Aduan")
                    continue
                if event.key == pygame.K_ESCAPE:
                    if peta_penuh:
                        peta_penuh = False
                    elif popup_bangunan is not None:
                        popup_bangunan = None
                    elif dd_kat.terbuka or dd_zona.terbuka or dd_titip.terbuka:
                        dd_kat.terbuka = False
                        dd_zona.terbuka = False
                        dd_titip.terbuka = False
                    elif mode == "BROWSE" and not browse_choice:
                        # Kembali ke pemilih mode sebelum keluar ke menu utama.
                        browse_choice = True
                        item_terpilih = None
                        scroll_idx = 0
                        inp_cari_kw.active = False
                    elif mode != "MENU":
                        reset_ke_menu()
                    elif layar_penuh:
                        layar_penuh = False
                        pygame.display.set_mode(ukuran_jendela, pygame.RESIZABLE)
                    continue

            if event.type == pygame.MOUSEWHEEL:
                ditangani = False
                for dd in (dd_kat, dd_zona, dd_titip):
                    if dd.terbuka and dd.rect_list.collidepoint(mouse_pos):
                        dd.gulir(event.y)
                        ditangani = True
                if not ditangani and rect_opsi.collidepoint(mouse_pos):
                    maks_scroll = max(0, len(daftar_tampil) - 1)
                    scroll_idx = max(0, min(maks_scroll, scroll_idx - event.y))
                elif not ditangani and rect_peta.collidepoint(mouse_pos):
                    # Zoom halus berpusat di kursor
                    kamera.zoom_di(1.25 ** event.y, *mouse_pos)

            # Geser peta dengan drag. Klik tanpa geser = memilih bangunan.
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                di_kontrol = any(r.collidepoint(event.pos) for r in kontrol_peta)
                if rect_peta.collidepoint(event.pos) and not di_kontrol:
                    drag_awal = drag_terakhir = event.pos
                    sedang_drag = False
            elif event.type == pygame.MOUSEMOTION and drag_awal is not None:
                if math.hypot(event.pos[0] - drag_awal[0], event.pos[1] - drag_awal[1]) > 5:
                    sedang_drag = True
                if sedang_drag:
                    kamera.geser(event.pos[0] - drag_terakhir[0], event.pos[1] - drag_terakhir[1])
                drag_terakhir = event.pos
            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1 and drag_awal is not None:
                if not sedang_drag:
                    klik_peta = event.pos
                drag_awal = drag_terakhir = None
                sedang_drag = False

            if mode == "BROWSE":
                inp_cari_kw.handle_event(event)
            elif mode in ("LAPOR", "ADUAN"):
                inp_form_kw.handle_event(event)
                inp_form_desc.handle_event(event)
                inp_form_lok.handle_event(event)
                inp_form_waktu.handle_event(event)
            elif mode == "KLAIM":
                inp_bukti.handle_event(event)
            elif mode == "SAYA":
                inp_alasan.handle_event(event)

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

        # Peta asli (campus_map.png) diskalakan dengan transformasi kamera yang sama
        # dengan hitbox, jadi area klik selalu sejajar di semua zoom & ukuran jendela.
        mask_peta = pygame.Surface(rect_peta.size, pygame.SRCALPHA)
        pygame.draw.rect(mask_peta, (255, 255, 255, 255), mask_peta.get_rect(), border_radius=g(22))
        peta_final = render_peta(gambar_peta, kamera, rect_peta.size).convert_alpha()
        peta_final.blit(mask_peta, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        layar.blit(peta_final, rect_peta.topleft)

        def poligon_layar(kode):
            return [kamera.peta_ke_layar(x, y) for x, y in bangunan_peta[kode]["hitbox"]["polygon"]]

        # ---- Kontrol yang tetap di posisi layar (tidak ikut zoom/geser) ----
        kontrol_baru = []
        btn_reset_peta = pygame.Rect(0, 0, g(124), g(42))
        btn_reset_peta.topright = (rect_peta.right - g(14), rect_peta.y + g(14))
        kontrol_baru.append(btn_reset_peta)
        # Grup zoom in / zoom out / peta penuh (satu kolom, konsisten)
        r_grup = pygame.Rect(0, 0, g(44), 3 * g(38) + g(8))
        r_grup.topright = (rect_peta.right - g(14), btn_reset_peta.bottom + g(10))
        btn_zin = pygame.Rect(r_grup.x + g(4), r_grup.y + g(4), g(36), g(38))
        btn_zout = btn_zin.move(0, g(38))
        btn_full = btn_zin.move(0, 2 * g(38))
        kontrol_baru.append(r_grup)

        tombol_mode = []
        mx = rect_peta.x + g(19)
        for kode_m, lbl_m in ((MODE_PENEMUAN, "Lokasi Penemuan"), (MODE_PENITIPAN, "Lokasi Penitipan")):
            r_m = pygame.Rect(mx, rect_peta.y + g(19), font(12 * s, True).size(lbl_m)[0] + g(24), g(32))
            tombol_mode.append((r_m, kode_m, lbl_m))
            kontrol_baru.append(r_m)
            mx = r_m.right + g(4)
        wadah_mode = tombol_mode[0][0].unionall([r for r, _, _ in tombol_mode[1:]]).inflate(g(10), g(10))
        kontrol_baru.append(wadah_mode)

        # Legenda di kanan bawah. Lokasi lama tetap ada di data, tanpa strip peta.
        f_lg = font(max(9, int(12 * s)), True)
        r_leg = pygame.Rect(0, 0, g(240), g(76))
        r_leg.bottomright = (rect_peta.right - g(14), rect_peta.bottom - g(14))
        kontrol_baru.append(r_leg)

        # Popup bangunan dengan beberapa lokasi logis (bangunan A)
        popup_rect, popup_opsi = None, []
        if popup_bangunan is not None:
            opsi_lok = lokasi_di_bangunan(popup_bangunan)
            px_b, py_b = kamera.peta_ke_layar(bangunan_peta[popup_bangunan]["x"], bangunan_peta[popup_bangunan]["y"])
            popup_rect = pygame.Rect(0, 0, g(300), g(52) + len(opsi_lok) * g(56))
            popup_rect.midleft = (px_b + g(46), py_b)
            popup_rect.clamp_ip(pygame.Rect(rect_peta.x + g(10), rect_peta.y + g(62),
                                            rect_peta.w - g(20), rect_peta.h - g(110)))
            for i, lok in enumerate(opsi_lok):
                popup_opsi.append((pygame.Rect(popup_rect.x + g(10), popup_rect.y + g(44) + i * g(56),
                                               popup_rect.w - g(20), g(50)), lok))
            kontrol_baru.append(popup_rect)

        # ---- Susun marker (pill) per bangunan: dipakai untuk hover, klik, dan gambar ----
        # Tiap pill mencoba beberapa posisi di sekeliling bangunannya (atas, kiri, bawah, kanan)
        # dan memilih yang tidak menimpa pill lain, bangunan lain, label peta, atau kontrol.
        pill_layout = {}
        kotak_bangunan = {}
        for kode in hitung_bgn:
            poli = poligon_layar(kode)
            xs, ys = [x for x, _ in poli], [y for _, y in poli]
            kotak_bangunan[kode] = pygame.Rect(int(min(xs)), int(min(ys)),
                                               int(max(xs) - min(xs)), int(max(ys) - min(ys)))
        area_aman = rect_peta.inflate(-g(8), -g(8))
        terpasang = []
        urutan = sorted((k for k, (nt, na) in hitung_bgn.items() if nt + na > 0),
                        key=lambda k: kotak_bangunan[k].top)
        for kode in urutan:
            nt, na = hitung_bgn[kode]
            bb = kotak_bangunan[kode]
            w_p, h_p = _ukuran_pill(nt, na, s)
            gp = g(9)
            kandidat = []
            for arah_p, titik_p in (
                    ("bawah", ("midbottom", (bb.centerx, bb.top - gp))),
                    ("kanan", ("midright", (bb.left - gp, bb.centery))),
                    ("bawah", ("midbottom", (bb.centerx - g(30), bb.top - gp))),
                    ("bawah", ("midbottom", (bb.centerx + g(30), bb.top - gp))),
                    ("atas", ("midtop", (bb.centerx, bb.bottom + gp))),
                    ("kiri", ("midleft", (bb.right + gp, bb.centery))),
                    ("bawah", ("midbottom", (bb.centerx, bb.top - gp - h_p - g(8))))):
                r_c = pygame.Rect(0, 0, w_p, h_p)
                setattr(r_c, titik_p[0], titik_p[1])
                kandidat.append((r_c, arah_p))
            def hitung_konflik(r_c):
                luas = r_c.inflate(g(10), g(10))
                konflik = 0
                if any(r.inflate(g(6), g(6)).colliderect(r_c) for r, _ in terpasang):
                    konflik += 3
                if any(k2 != kode and kotak_bangunan[k2].inflate(g(4), g(4)).colliderect(luas)
                       for k2 in kotak_bangunan):
                    konflik += 2
                if any(r.colliderect(luas) for r in kontrol_baru):
                    konflik += 3
                if not area_aman.contains(r_c):
                    konflik += 4
                if overlap_label(mask_label_peta, kamera, luas) > 0:
                    konflik += 2
                return konflik

            konflik_kand = [hitung_konflik(r_c) for r_c, _ in kandidat]
            idx_terbaik = min(range(len(kandidat)), key=lambda i: (konflik_kand[i], i))
            st = pill_state.setdefault(kode, {"idx": idx_terbaik, "off": (0.0, 0.0), "pusat": None, "jeda": 0.0})
            st["jeda"] = max(0.0, st["jeda"] - dt)
            idx_p = st["idx"]
            # Histeresis: tetap di posisi sebelumnya selama masih sama baiknya, agar marker tidak
            # loncat tiap kali posisi lain kebetulan ikut bebas saat zoom. Setelah berpindah ada jeda
            # singkat; selama jeda hanya pindah bila posisi sekarang benar-benar bertabrakan
            # (dengan marker lain, kontrol, atau di luar peta).
            if idx_p >= len(kandidat) or (konflik_kand[idx_p] > konflik_kand[idx_terbaik]
                                          and (st["jeda"] <= 0 or konflik_kand[idx_p] >= 3)):
                idx_p = idx_terbaik
            r_c, arah_p = kandidat[idx_p]
            if idx_p != st["idx"] and st["pusat"] is not None:
                # Terpaksa pindah: mulai dari posisi yang terakhir tampil lalu meluncur ke posisi baru.
                st["off"] = (st["pusat"][0] - r_c.centerx, st["pusat"][1] - r_c.centery)
            if idx_p != st["idx"]:
                st["jeda"] = 0.35
            st["idx"] = idx_p
            faktor_pel = math.exp(-dt * 11)
            off_x, off_y = st["off"][0] * faktor_pel, st["off"][1] * faktor_pel
            if abs(off_x) < 0.6 and abs(off_y) < 0.6:
                off_x = off_y = 0.0
            st["off"] = (off_x, off_y)
            r_p = r_c.move(round(off_x), round(off_y))
            st["pusat"] = r_p.center
            terpasang.append((r_c, arah_p))   # pengecekan tabrakan memakai posisi tujuan yang stabil
            pill_layout[kode] = (r_p, nt, na, arah_p)
        for kode_lama in [k for k in pill_state if k not in pill_layout]:
            del pill_state[kode_lama]

        di_atas_kontrol = any(r.collidepoint(mouse_pos) for r in kontrol_baru)
        bangunan_hover = None
        if rect_peta.collidepoint(mouse_pos) and not di_atas_kontrol and not sedang_drag:
            bangunan_hover = next((k for k, (r_p, _, _, _) in pill_layout.items()
                                   if r_p.collidepoint(mouse_pos)), None)
            if bangunan_hover is None:
                bangunan_hover = bangunan_di(bangunan_peta, *kamera.layar_ke_peta(*mouse_pos))

        # ---- Sorot blok bangunan (poligon persegi berotasi, sama dengan hitbox) ----
        layar.set_clip(rect_peta)
        bangunan_dipilih = {z["bangunan"] for z in (zona_filter, zona_aktif) if z and z["bangunan"]}
        if popup_bangunan:
            bangunan_dipilih.add(popup_bangunan)
        lapisan = pygame.Surface(rect_peta.size, pygame.SRCALPHA)
        geser_v = (-rect_peta.x, -rect_peta.y)
        for kode in bangunan_peta:
            if kode not in bangunan_dipilih and kode != bangunan_hover:
                continue
            poli = [(x + geser_v[0], y + geser_v[1]) for x, y in poligon_layar(kode)]
            if kode == bangunan_hover:
                pygame.draw.polygon(lapisan, (255, 255, 255, 70), poli)
            if kode in bangunan_dipilih:
                pygame.draw.polygon(lapisan, (245, 222, 46, 80), poli)
                pygame.draw.polygon(lapisan, (245, 222, 46, 255), poli, max(3, g(3)))
            else:
                pygame.draw.polygon(lapisan, (255, 255, 255, 235), poli, max(2, g(2)))
        layar.blit(lapisan, rect_peta.topleft)

        # ---- Marker pill per bangunan: ikon + jumlah ditemukan / dicari ----
        for kode, (r_p, nt, na, arah_p) in pill_layout.items():
            if r_p.colliderect(rect_peta):
                gambar_pill(layar, r_p, nt, na, s, hover=(kode == bangunan_hover),
                            selected=(kode in bangunan_dipilih), arah=arah_p)

        # ---- Tooltip saat kursor di atas blok bangunan ----
        if bangunan_hover is not None and popup_rect is None:
            lok_h = lokasi_di_bangunan(bangunan_hover)
            nt_h, na_h = hitung_bgn.get(bangunan_hover, (0, 0))
            if len(lok_h) > 1:
                teks_tt = f"{bangunan_hover} · " + " + ".join(z["nama"] for z in lok_h) + "  |  klik untuk memilih"
            elif mode_lokasi == MODE_PENITIPAN:
                teks_tt = f"{bangunan_hover} · {lok_h[0]['nama']}  |  {nt_h} barang dititipkan"
            else:
                teks_tt = f"{bangunan_hover} · {lok_h[0]['nama']}  |  {nt_h} ditemukan, {na_h} dicari"
            f_tt = font(max(9, int(12 * s)), True)
            surf_tt = f_tt.render(teks_tt, True, PUTIH)
            r_tt = pygame.Rect(0, 0, surf_tt.get_width() + g(20), surf_tt.get_height() + g(12))
            r_tt.midbottom = (mouse_pos[0], mouse_pos[1] - g(18))
            r_tt.clamp_ip(rect_peta.inflate(-g(10), -g(10)))
            pygame.draw.rect(layar, (16, 20, 74), r_tt, border_radius=g(8))
            pygame.draw.rect(layar, BIRU_MUDA, r_tt, 2, border_radius=g(8))
            layar.blit(surf_tt, (r_tt.x + g(10), r_tt.centery - surf_tt.get_height() // 2))

        # ---- Popup pilihan lokasi bangunan A (GKU 1 / Sekretariat Ditsama) ----
        if popup_rect is not None:
            pygame.draw.rect(layar, (14, 18, 68), popup_rect, border_radius=g(12))
            pygame.draw.rect(layar, WARNA_RESET, popup_rect, 2, border_radius=g(12))
            layar.blit(font(14 * s, True).render(f"Bangunan {popup_bangunan} - pilih lokasi", True, PUTIH),
                       (popup_rect.x + g(14), popup_rect.y + g(12)))
            for r_o, lok in popup_opsi:
                hov_o = r_o.collidepoint(mouse_pos)
                pygame.draw.rect(layar, (236, 243, 254) if hov_o else PUTIH, r_o, border_radius=g(9))
                nt_o, na_o = hitung_lok.get(lok["id"], (0, 0))
                layar.blit(font(14 * s, True).render(lok["nama"], True, BIRU_ITB), (r_o.x + g(10), r_o.y + g(6)))
                jumlah_o = (f"{nt_o} dititipkan" if mode_lokasi == MODE_PENITIPAN
                            else f"{nt_o} ditemukan, {na_o} dicari")
                layar.blit(font(12 * s).render(f"Barang disimpan {lok['penyimpan']}  |  {jumlah_o}", True, HITAM),
                           (r_o.x + g(10), r_o.y + g(27)))
                if klik_kiri and r_o.collidepoint(pos_klik):
                    pilih_lokasi(lok)

        # ---- Kontrol mode lokasi (segmented control, kiri atas) ----
        wadah_surf = pygame.Surface(wadah_mode.size, pygame.SRCALPHA)
        pygame.draw.rect(wadah_surf, (*PANEL_GELAP, 232), wadah_surf.get_rect(), border_radius=g(14))
        pygame.draw.rect(wadah_surf, (95, 150, 240, 150), wadah_surf.get_rect(), 1, border_radius=g(14))
        layar.blit(wadah_surf, wadah_mode.topleft)
        for r_m, kode_m, lbl_m in tombol_mode:
            aktif_m = mode_lokasi == kode_m
            hov_m = r_m.collidepoint(mouse_pos)
            if aktif_m:
                pygame.draw.rect(layar, PUTIH, r_m, border_radius=g(10))
            elif hov_m:
                pygame.draw.rect(layar, (46, 62, 140), r_m, border_radius=g(10))
            t_m = font(12 * s, True).render(lbl_m, True, NAVY if aktif_m else (PUTIH if hov_m else (206, 220, 250)))
            layar.blit(t_m, t_m.get_rect(center=r_m.center))
            if klik_kiri and r_m.collidepoint(pos_klik) and not aktif_m:
                mode_lokasi = kode_m
                scroll_idx = 0

        # Info lokasi yang sedang dipilih (chip di bawah kontrol mode)
        if zona_aktif is not None:
            info_l = zona_aktif["nama"]
            if zona_aktif.get("penyimpan"):
                info_l += f" (disimpan {zona_aktif['penyimpan']})"
            f_info = font(12 * s, True)
            t_info = f_info.render(potong_teks(f"Lokasi: {info_l}", f_info, rect_peta.w - g(220)), True, PUTIH)
            r_info = pygame.Rect(rect_peta.x + g(14), wadah_mode.bottom + g(8), t_info.get_width() + g(36), g(28))
            chip_surf = pygame.Surface(r_info.size, pygame.SRCALPHA)
            pygame.draw.rect(chip_surf, (*PANEL_GELAP, 238), chip_surf.get_rect(), border_radius=g(10))
            layar.blit(chip_surf, r_info.topleft)
            pygame.draw.circle(layar, KUNING, (r_info.x + g(14), r_info.centery), g(4))
            layar.blit(t_info, (r_info.x + g(26), r_info.centery - t_info.get_height() // 2))

        # ---- Legenda: ditemukan, dicari, gedung, jalan + petunjuk gestur ----
        leg_bg = pygame.Surface(r_leg.size, pygame.SRCALPHA)
        pygame.draw.rect(leg_bg, (*PANEL_GELAP, 232), leg_bg.get_rect(), border_radius=g(12))
        pygame.draw.rect(leg_bg, (95, 150, 240, 150), leg_bg.get_rect(), 1, border_radius=g(12))
        layar.blit(leg_bg, r_leg.topleft)
        kol_w = r_leg.w // 2
        for i_l, (jenis_l, lbl_l) in enumerate((("temuan", "Ditemukan"), ("aduan", "Dicari"),
                                                ("gedung", "Gedung"), ("jalan", "Jalan"))):
            cx_l = r_leg.x + g(14) + (i_l % 2) * kol_w
            cy_l = r_leg.y + g(19) + (i_l // 2) * g(23)
            if jenis_l in ("temuan", "aduan"):
                gambar_marker(layar, jenis_l, cx_l + g(8), cy_l, None, s, g(8))
            elif jenis_l == "gedung":
                pygame.draw.rect(layar, WARNA_GEDUNG_PETA, (cx_l, cy_l - g(6), g(18), g(12)), border_radius=g(3))
            else:
                pygame.draw.line(layar, WARNA_JALAN_PETA, (cx_l + g(2), cy_l), (cx_l + g(16), cy_l), g(5))
            layar.blit(f_lg.render(lbl_l, True, PUTIH), (cx_l + g(26), cy_l - f_lg.get_height() // 2))
        f_hint = font(max(9, int(11 * s)))
        layar.blit(f_hint.render("Scroll = zoom   |   seret = geser peta", True, (176, 196, 238)),
                   (r_leg.x + g(14), r_leg.bottom - g(20)))

        # ---- Tombol Reset Peta: selalu tampil, posisi tetap, kontras tinggi ----
        hov_rst = btn_reset_peta.collidepoint(mouse_pos)
        pygame.draw.rect(layar, (6, 8, 36), btn_reset_peta.move(0, g(3)), border_radius=g(11))
        pygame.draw.rect(layar, PUTIH if hov_rst else WARNA_RESET, btn_reset_peta, border_radius=g(11))
        pygame.draw.rect(layar, NAVY, btn_reset_peta, 2, border_radius=g(11))
        t_rst = font(14 * s, True).render("Reset Peta", True, NAVY)
        layar.blit(t_rst, t_rst.get_rect(center=btn_reset_peta.center))

        # ---- Grup zoom in / zoom out / peta penuh ----
        grup_surf = pygame.Surface(r_grup.size, pygame.SRCALPHA)
        pygame.draw.rect(grup_surf, (*PANEL_GELAP, 236), grup_surf.get_rect(), border_radius=g(12))
        pygame.draw.rect(grup_surf, (95, 150, 240, 150), grup_surf.get_rect(), 1, border_radius=g(12))
        layar.blit(grup_surf, r_grup.topleft)
        for r_b, ikon_b, aktif_b in (
                (btn_zin, "plus", kamera.target_zoom < ZOOM_MAKS - 1e-6),
                (btn_zout, "minus", kamera.target_zoom > ZOOM_MIN + 1e-6),
                (btn_full, "ciut_penuh" if peta_penuh else "layar_penuh", True)):
            if aktif_b and r_b.collidepoint(mouse_pos):
                pygame.draw.rect(layar, (52, 70, 150), r_b.inflate(-g(2), -g(4)), border_radius=g(9))
            gambar_ikon(layar, ikon_b, r_b.centerx, r_b.centery, g(18), PUTIH if aktif_b else (110, 124, 170))
        for r_b in (btn_zin, btn_zout):
            pygame.draw.line(layar, (60, 78, 150), (r_b.x + g(6), r_b.bottom), (r_b.right - g(6), r_b.bottom), 1)
        if peta_penuh:
            f_pp = font(12 * s, True)
            t_pp = f_pp.render("Peta penuh  |  Esc atau tombol di kanan untuk kembali", True, PUTIH)
            r_pp = pygame.Rect(0, 0, t_pp.get_width() + g(28), g(30))
            r_pp.midtop = (rect_peta.centerx, rect_peta.y + g(19))
            pp_surf = pygame.Surface(r_pp.size, pygame.SRCALPHA)
            pygame.draw.rect(pp_surf, (*PANEL_GELAP, 236), pp_surf.get_rect(), border_radius=g(10))
            layar.blit(pp_surf, r_pp.topleft)
            layar.blit(t_pp, (r_pp.x + g(14), r_pp.centery - t_pp.get_height() // 2))
        layar.set_clip(None)

        # ---- Klik kontrol & klik bangunan / marker ----
        if klik_kiri and btn_reset_peta.collidepoint(pos_klik):
            reset_peta()
        elif klik_kiri and btn_zin.collidepoint(pos_klik):
            if kamera.target_zoom < ZOOM_MAKS - 1e-6:
                kamera.zoom_di(1.5, *rect_peta.center)
        elif klik_kiri and btn_zout.collidepoint(pos_klik):
            if kamera.target_zoom > ZOOM_MIN + 1e-6:
                kamera.zoom_di(1 / 1.5, *rect_peta.center)
        elif klik_kiri and btn_full.collidepoint(pos_klik):
            peta_penuh = not peta_penuh
        elif klik_kiri and popup_rect is not None and rect_peta.collidepoint(pos_klik) \
                and not popup_rect.collidepoint(pos_klik):
            popup_bangunan = None
        if klik_peta is not None:
            # Klik pada marker (pill) setara dengan klik pada bangunannya.
            kode_klik = next((k for k, (r_p, _, _, _) in pill_layout.items() if r_p.collidepoint(klik_peta)), None)
            if kode_klik is None:
                kode_klik = bangunan_di(bangunan_peta, *kamera.layar_ke_peta(*klik_peta))
            if kode_klik is not None:
                lok_klik = lokasi_di_bangunan(kode_klik)
                if len(lok_klik) > 1:
                    # Satu bangunan fisik, beberapa lokasi logis: pengguna wajib memilih.
                    popup_bangunan = kode_klik
                    b_k = bangunan_peta[kode_klik]
                    kamera.fokus(b_k["x"], b_k["y"], max(kamera.target_zoom, 2.0))
                else:
                    pilih_lokasi(lok_klik[0])
        kontrol_peta = kontrol_baru

        # --------------------------------------------------------------------
        # HEADER KANAN ATAS: LOGO TemuIn + IDENTITAS MAHASISWA
        # --------------------------------------------------------------------
        bayang_h, tepi_h = bayangan_lembut(rect_header.w, rect_header.h, g(18), blur=18, alpha=55)
        layar.blit(bayang_h, (rect_header.x - tepi_h, rect_header.y - tepi_h + g(5)))
        pygame.draw.rect(layar, BIRU_ITB, rect_header, border_radius=g(18))

        logo_hdr = buat_logo(font(27 * s, True), PUTIH)
        layar.blit(logo_hdr, (rect_header.x + g(18), rect_header.centery - logo_hdr.get_height() // 2))

        # Avatar inisial (kuning) + nama (tebal) + NIM (lebih kecil dan redup)
        inisial = "".join(kata[0] for kata in nama_user.split()[:2]).upper() or "?"
        r_av = g(18)
        av_cx = rect_header.right - g(18) - r_av
        pygame.draw.circle(layar, KUNING, (av_cx, rect_header.centery), r_av)
        t_ini = font(14 * s, True).render(inisial, True, NAVY)
        layar.blit(t_ini, t_ini.get_rect(center=(av_cx, rect_header.centery)))
        f_usr = font(14 * s, True)
        f_nim = font(12 * s)
        kanan_teks = av_cx - r_av - g(12)
        info_nama = potong_teks(nama_user, f_usr, max(g(40), kanan_teks - (rect_header.x + g(18) + logo_hdr.get_width() + g(18))))
        nim_txt = f"NIM {nim_user}"
        tinggi_blok = f_usr.get_height() + f_nim.get_height() + g(1)
        y_blok = rect_header.centery - tinggi_blok // 2
        layar.blit(f_usr.render(info_nama, True, PUTIH), (kanan_teks - f_usr.size(info_nama)[0], y_blok))
        layar.blit(f_nim.render(nim_txt, True, TEKS_SUB),
                   (kanan_teks - f_nim.size(nim_txt)[0], y_blok + f_usr.get_height() + g(1)))

        # --------------------------------------------------------------------
        # PANEL KANAN TENGAH: OPSI / TABEL INTERAKTIF
        # --------------------------------------------------------------------
        bayang_o, tepi_o = bayangan_lembut(rect_opsi.w, rect_opsi.h, g(22), blur=22, alpha=65)
        layar.blit(bayang_o, (rect_opsi.x - tepi_o, rect_opsi.y - tepi_o + g(6)))
        pygame.draw.rect(layar, PUTIH, rect_opsi, border_radius=g(22))

        ox = rect_opsi.x + g(24)
        oy = rect_opsi.y + g(20)
        ow = rect_opsi.w - g(48)

        # Tombol Kembali: dari daftar barang kembali ke pemilih mode, dari mode
        # lain kembali ke menu utama. Ukuran, hover, dan label dibuat konsisten.
        if mode != "MENU":
            ke_pemilih = (mode == "BROWSE" and not browse_choice)
            btn_back = pygame.Rect(ox, oy, g(124), g(34))
            hov_b = btn_back.collidepoint(mouse_pos)
            label_back = "< Pilih Mode" if ke_pemilih else "< Main Menu"
            gambar_tombol(layar, btn_back, label_back, BIRU_ITB, s, True, hov_b)
            if klik_kiri and btn_back.collidepoint(pos_klik):
                if ke_pemilih:
                    browse_choice = True
                    item_terpilih = None
                    scroll_idx = 0
                    inp_cari_kw.active = False
                else:
                    reset_ke_menu()
                klik_kiri = False

        # ==================== MODE 0: MAIN MENU OPSI ====================
        if mode == "MENU":
            layar.blit(font(24 * s, True).render("Apa yang terjadi?", True, BIRU_ITB), (ox, oy))
            layar.blit(font(13 * s).render("Pilih menu atau tekan angka 0-4  |  Esc = kembali",
                                           True, ABU_TEKS),
                       (ox, oy + g(30)))

            daftar_opsi = [
                ("1", "Aku kehilangan barang", "ADUAN", MERAH_ADUAN, PUTIH, "cari",
                 "Laporkan barang milikmu yang hilang"),
                ("2", "Aku menemukan barang hilang", "LAPOR", HIJAU_TEMUAN, PUTIH, "temu",
                 "Bantu pemiliknya menemukan kembali"),
                ("3", "Jelajahi daftar barang", "BROWSE", NAVY, PUTIH, "daftar",
                 "Lihat barang temuan dan laporan kehilangan"),
                ("4", "Status Laporan", "SAYA", KUNING, NAVY, "status",
                 "Pantau laporan dan klaim milikmu"),
                ("0", "Exit", "LOGOUT", ABU_NETRAL, PUTIH, "keluar",
                 "Kembali ke halaman login"),
            ]

            start_y = oy + g(58)
            tersedia_h = rect_opsi.bottom - g(18) - start_y
            gap_grup = g(14)  # jarak antar kelompok: [1][2] / [3][4] / [0]
            item_h = max(g(34), (tersedia_h - (len(daftar_opsi) - 1) * g(8) - 2 * gap_grup) // len(daftar_opsi))
            item_h = min(item_h, g(60))
            tampil_sub = item_h >= g(46)

            for idx, (no, judul_opsi, target_mode, warna_tile, warna_ikon_t, nama_ikon, sub_opsi) in enumerate(daftar_opsi):
                tambahan_y = gap_grup * (0 if idx < 2 else 1 if idx < 4 else 2)
                r_btn = pygame.Rect(ox, start_y + idx * (item_h + g(8)) + tambahan_y, ow, item_h)
                hov = r_btn.collidepoint(mouse_pos)
                tekan = hov and pygame.mouse.get_pressed()[0]
                rad_b = g(14)
                if not tekan:  # bayangan tipis; hilang saat ditekan agar terasa "masuk"
                    pygame.draw.rect(layar, (226, 231, 241), r_btn.move(0, g(2)), border_radius=rad_b)
                r_isi = r_btn.move(0, g(1)) if tekan else r_btn
                if hov or tekan:
                    latar_b = _campur_warna(warna_tile, PUTIH, 0.80 if tekan else 0.92)
                    garis_b = (214, 178, 50) if warna_tile == KUNING else _campur_warna(warna_tile, HITAM, 0.08)
                else:
                    latar_b, garis_b = PUTIH, ABU_BORDER
                pygame.draw.rect(layar, latar_b, r_isi, border_radius=rad_b)
                pygame.draw.rect(layar, garis_b, r_isi, 2 if (hov or tekan) else 1, border_radius=rad_b)

                s_tile = item_h - g(16)
                r_tile = pygame.Rect(r_isi.x + g(10), r_isi.centery - s_tile // 2, s_tile, s_tile)
                pygame.draw.rect(layar, warna_tile, r_tile, border_radius=g(12))
                gambar_ikon(layar, nama_ikon, r_tile.centerx, r_tile.centery, int(s_tile * 0.64), warna_ikon_t)

                f_ju, f_su = font(15 * s, True), font(11 * s)
                teks_x = r_tile.right + g(14)
                lebar_t = max(g(40), r_isi.right - g(58) - teks_x)
                if tampil_sub:
                    tinggi_t = f_ju.get_height() + f_su.get_height() + g(2)
                    y_t = r_isi.centery - tinggi_t // 2
                    layar.blit(f_ju.render(potong_teks(judul_opsi, f_ju, lebar_t), True, HITAM), (teks_x, y_t))
                    layar.blit(f_su.render(potong_teks(sub_opsi, f_su, lebar_t), True, TEKS_GELAP),
                               (teks_x, y_t + f_ju.get_height() + g(2)))
                else:
                    t_op = f_ju.render(potong_teks(judul_opsi, f_ju, lebar_t), True, HITAM)
                    layar.blit(t_op, (teks_x, r_isi.centery - t_op.get_height() // 2))

                s_key = g(26)  # kunci pintasan keyboard
                r_key = pygame.Rect(r_isi.right - g(14) - s_key, r_isi.centery - s_key // 2, s_key, s_key)
                pygame.draw.rect(layar, PUTIH if hov else INPUT_BG, r_key, border_radius=g(7))
                pygame.draw.rect(layar, ABU_BORDER, r_key, 1, border_radius=g(7))
                t_no = font(13 * s, True).render(no, True, TEKS_GELAP)
                layar.blit(t_no, t_no.get_rect(center=r_key.center))

                if (klik_kiri and r_btn.collidepoint(pos_klik)) or tombol_angka == idx:
                    if target_mode == "LOGOUT":
                        return "LOGOUT"
                    mode = target_mode
                    scroll_idx = 0
                    pesan_notif = ""
                    hasil_cocok = None
                    if mode == "BROWSE":
                        browse_choice = True
                        inp_cari_kw.active = False
                        zona_filter = None
                        scroll_idx = 0
                    elif mode == "SAYA":
                        item_terpilih = None
                        pilih_klaim = None
                        saya_tab = "Laporanku"
                        inp_alasan.text = ""
                        muat_ulang()
                    elif mode in ("LAPOR", "ADUAN"):
                        inp_form_kw.text = ""
                        inp_form_desc.text = ""
                        inp_form_lok.text = ""
                        inp_form_kw.active = True
                        foto_pending_path = None
                        dd_kat.terbuka = False
                        dd_zona.terbuka = False
                        fokus_lokasi(ZONA_PETA[form_zona_idx], 2.5)

        # ==================== MODE: BROWSE (FOUND ITEMS / LOST REPORTS) ====================
        elif mode == "BROWSE":
            if browse_choice:
                # Langkah pertama: dua pilihan besar dan jelas sebelum daftar dibuka.
                layar.blit(font(20 * s, True).render("Jelajahi Daftar Barang", True, BIRU_ITB),
                           (ox + g(132), oy + g(4)))
                layar.blit(font(12 * s).render("Pilih jenis daftar yang ingin kamu lihat.", True, TEKS_GELAP),
                           (ox + g(132), oy + g(34)))

                pilihan_mode = [
                    ("Temuan", "Barang Temuan", "Found Items",
                     "Saya mencari barang saya yang hilang.",
                     "Lihat daftar barang temuan", HIJAU, "temuan"),
                    ("Aduan", "Laporan Kehilangan", "Lost Reports",
                     "Saya menemukan barang dan mencari pemiliknya.",
                     "Lihat laporan kehilangan", MERAH, "aduan"),
                ]
                start_kartu = oy + g(68)
                tersedia_kartu = rect_opsi.bottom - g(16) - start_kartu
                jarak_kartu = g(14)
                tinggi_kartu = max(g(82), (tersedia_kartu - jarak_kartu) // 2)
                for idx_m, (kunci_m, judul_m, inggris_m, desk_m, cta_m, warna_m, ikon_m) in enumerate(pilihan_mode):
                    r_kartu = pygame.Rect(ox, start_kartu + idx_m * (tinggi_kartu + jarak_kartu),
                                          ow, tinggi_kartu)
                    hov_m = r_kartu.collidepoint(mouse_pos)
                    latar_m = _campur_warna(warna_m, PUTIH, 0.95) if hov_m else PUTIH
                    garis_m = warna_m if hov_m else _campur_warna(warna_m, PUTIH, 0.45)
                    pygame.draw.rect(layar, latar_m, r_kartu, border_radius=g(14))
                    pygame.draw.rect(layar, garis_m, r_kartu, 3 if hov_m else 2, border_radius=g(14))
                    pygame.draw.rect(layar, warna_m,
                                     pygame.Rect(r_kartu.x + g(3), r_kartu.y + g(3),
                                                 max(g(6), int(r_kartu.w * 0.015)), r_kartu.h - g(6)),
                                     border_radius=g(4))

                    r_ling = max(g(14), min(g(28), r_kartu.h // 4))
                    ikon_cx = r_kartu.x + g(18) + r_ling
                    pygame.draw.circle(layar, _campur_warna(warna_m, PUTIH, 0.86),
                                       (ikon_cx, r_kartu.centery), r_ling)
                    pygame.draw.circle(layar, _campur_warna(warna_m, PUTIH, 0.52),
                                       (ikon_cx, r_kartu.centery), r_ling, 1)
                    gambar_marker(layar, ikon_m, ikon_cx, r_kartu.centery, None, s,
                                  max(g(8), r_ling // 2))

                    teks_x = ikon_cx + r_ling + g(18)
                    lebar_teks_kartu = max(g(60), r_kartu.right - g(18) - teks_x)
                    warna_teks_m = HIJAU_TAB if warna_m == HIJAU else warna_m
                    f_judul = font(17 * s, True)
                    f_inggris = font(10 * s, True)
                    f_desk = font(12 * s)
                    f_cta = font(10 * s, True)
                    baris_desk = bungkus_teks(desk_m, f_desk, lebar_teks_kartu)[:2]
                    tinggi_teks = (f_judul.get_height() + g(2) + f_inggris.get_height()
                                   + g(7) + len(baris_desk) * f_desk.get_height()
                                   + g(8) + f_cta.get_height())
                    y_teks = r_kartu.centery - tinggi_teks // 2
                    layar.blit(f_judul.render(potong_teks(judul_m, f_judul, lebar_teks_kartu),
                                              True, HITAM), (teks_x, y_teks))
                    y_teks += f_judul.get_height() + g(2)
                    layar.blit(f_inggris.render(potong_teks(inggris_m, f_inggris, lebar_teks_kartu),
                                                True, warna_teks_m), (teks_x, y_teks))
                    y_teks += f_inggris.get_height() + g(7)
                    for baris in baris_desk:
                        layar.blit(f_desk.render(potong_teks(baris, f_desk, lebar_teks_kartu),
                                                 True, TEKS_GELAP), (teks_x, y_teks))
                        y_teks += f_desk.get_height()
                    y_teks += g(8)
                    cta_txt = potong_teks(cta_m + "  >", f_cta, lebar_teks_kartu)
                    layar.blit(f_cta.render(cta_txt, True, warna_teks_m), (teks_x, y_teks))

                    if klik_kiri and r_kartu.collidepoint(pos_klik):
                        buka_browse(kunci_m)
            else:
                # Tab Found Items / Lost Reports: dua baris teks + ikon agar jelas.
                tab_x = ox + g(132)
                tab_w = max(g(80), (ox + ow - tab_x - g(6)) // 2)
                opsi_tab = [
                    ("Temuan", "Barang Temuan", "Found Items", "temuan", HIJAU_TAB),
                    ("Aduan", "Laporan Kehilangan", "Lost Reports", "aduan", MERAH),
                ]
                for idx_t, (kunci_t, lbl_t, sub_t, ikon_t, warna_t) in enumerate(opsi_tab):
                    r_tab = pygame.Rect(tab_x + idx_t * (tab_w + g(6)), oy - g(3),
                                        tab_w, g(40))
                    aktif_t = (browse_tab == kunci_t)
                    hov_t = r_tab.collidepoint(mouse_pos)
                    gambar_tab(layar, r_tab, lbl_t, s, aktif_t, hov_t and not aktif_t,
                               warna_t if aktif_t else BIRU_ITB, sub_t, ikon_t)
                    if klik_kiri and r_tab.collidepoint(pos_klik):
                        buka_browse(kunci_t)

                cur_y = oy + g(48)

                # Filter Gedung / Daerah Lokasi (menggerakkan & memperbesar peta di kiri!)
                jenis_filter = "Lokasi Penitipan" if mode_lokasi == MODE_PENITIPAN else "Lokasi Penemuan"
                layar.blit(font(13 * s, True).render(f"Filter {jenis_filter} (klik peta):",
                                                     True, HITAM), (ox, cur_y))
                cur_y += g(20)

                chip_w = (ow - 3 * g(6)) // 4
                chip_wz = (ow - 4 * g(6)) // 5
                chip_h = g(24)
                pilihan_zona = [None] + [z for z in ZONA_PETA if z["bangunan"]]  # Data lama tetap tampil lewat Semua
                for idx_z, z_obj in enumerate(pilihan_zona):
                    cx = ox + (idx_z % 5) * (chip_wz + g(6))
                    cy = cur_y + (idx_z // 5) * (chip_h + g(5))
                    r_chip = pygame.Rect(cx, cy, chip_wz, chip_h)
                    aktif_c = (zona_filter == z_obj)
                    hov_c = r_chip.collidepoint(mouse_pos)
                    pygame.draw.rect(layar, BIRU_AKSEN if aktif_c else (
                        PUTIH if hov_c else INPUT_BG), r_chip, border_radius=g(7))
                    pygame.draw.rect(layar, BIRU_AKSEN if (aktif_c or hov_c) else ABU_BORDER,
                                     r_chip, 2 if (aktif_c or hov_c) else 1, border_radius=g(7))
                    lbl_c = "Semua" if z_obj is None else LABEL_CHIP.get(z_obj["id"], z_obj["kode"])
                    f_chip = font(11 * s, True)
                    tc = f_chip.render(potong_teks(lbl_c, f_chip, chip_wz - g(6)), True,
                                       PUTIH if aktif_c else (BIRU_ITB if hov_c else HITAM))
                    layar.blit(tc, (r_chip.centerx - tc.get_width() // 2, r_chip.centery - tc.get_height() // 2))

                    if klik_kiri and r_chip.collidepoint(pos_klik):
                        zona_filter = z_obj
                        scroll_idx = 0
                        if z_obj is None:
                            fokus_lokasi(None, 2.5)
                        else:
                            fokus_lokasi(z_obj, 2.5)

                baris_zona = (len(pilihan_zona) + 4) // 5
                cur_y += baris_zona * (chip_h + g(5)) + g(4)

                # Filter waktu (+ chip kategori aktif di slot ke-4)
                pilihan_waktu = [(0, "Semua waktu"), (7, "7 hari"), (30, "30 hari")]
                for idx_w, (hari, lbl_w) in enumerate(pilihan_waktu):
                    r_w = pygame.Rect(ox + idx_w * (chip_w + g(6)), cur_y, chip_w, chip_h)
                    aktif_w = (rentang_hari == hari)
                    hov_w = r_w.collidepoint(mouse_pos)
                    pygame.draw.rect(layar, BIRU_ITB if aktif_w else (
                        PUTIH if hov_w else INPUT_BG), r_w, border_radius=g(7))
                    pygame.draw.rect(layar, BIRU_ITB if (aktif_w or hov_w) else ABU_BORDER,
                                     r_w, 2 if (aktif_w or hov_w) else 1, border_radius=g(7))
                    tw = font(12 * s, True).render(lbl_w, True,
                                                   PUTIH if aktif_w else (BIRU_ITB if hov_w else HITAM))
                    layar.blit(tw, (r_w.centerx - tw.get_width() // 2, r_w.centery - tw.get_height() // 2))
                    if klik_kiri and r_w.collidepoint(pos_klik):
                        rentang_hari = hari
                        scroll_idx = 0
                if kat_terpilih != "SEMUA":
                    r_k = pygame.Rect(ox + 3 * (chip_w + g(6)), cur_y, chip_w, chip_h)
                    hov_k = r_k.collidepoint(mouse_pos)
                    pygame.draw.rect(layar, _campur_warna(ORANYE_FILTER, PUTIH, 0.14) if hov_k
                                     else ORANYE_FILTER, r_k, border_radius=g(7))
                    pygame.draw.rect(layar, _campur_warna(ORANYE_FILTER, HITAM, 0.20), r_k,
                                     2 if hov_k else 1, border_radius=g(7))
                    f_k = font(11 * s, True)
                    tk_txt = potong_teks(f"x {kat_terpilih}", f_k, chip_w - g(10))
                    # Teks gelap di atas oranye: rasio kontras jauh lebih baik dari putih.
                    tk = f_k.render(tk_txt, True, HITAM)
                    layar.blit(tk, (r_k.centerx - tk.get_width() // 2, r_k.centery - tk.get_height() // 2))
                    if klik_kiri and r_k.collidepoint(pos_klik):
                        kat_terpilih = "SEMUA"
                        scroll_idx = 0
                cur_y += chip_h + g(25)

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
                maks_baris = max(1, sisa_tinggi // (baris_h + g(5)))
                scroll_idx, akhir_baris, _ = batas_daftar(len(daftar_tampil), maks_baris, scroll_idx)
                tampil_slice = daftar_tampil[scroll_idx:akhir_baris]

                if not tampil_slice:
                    layar.blit(font(14 * s, True).render("Tidak ada data barang yang sesuai.", True, TEKS_GELAP),
                               (ox + g(8), cur_y + g(12)))
                    layar.blit(font(11 * s).render("Coba ubah kata kunci, kategori, atau filter lokasi.",
                                                   True, ABU_TEKS),
                               (ox + g(8), cur_y + g(34)))
                else:
                    for idx_r, (tipe_it, it) in enumerate(tampil_slice):
                        r_row = pygame.Rect(ox, cur_y + idx_r * (baris_h + g(5)), ow, baris_h)
                        dipilih = (item_terpilih is not None and item_terpilih.get("ID") == it.get("ID"))
                        hov_r = r_row.collidepoint(mouse_pos)
                        bg_r = (224, 236, 255) if dipilih else ((240, 245, 252) if hov_r else INPUT_BG)
                        pygame.draw.rect(layar, bg_r, r_row, border_radius=g(8))
                        pygame.draw.rect(layar, BIRU_AKSEN if dipilih else ABU_BORDER, r_row, 2 if dipilih else 1, border_radius=g(8))

                        # Kolom lokasi mengikuti mode filter peta (penemuan / penitipan)
                        lok_asli = teks_lokasi_item(it, tipe_it, mode_lokasi)
                        if lok_asli is None:
                            lok_asli = it.get("lokasi", "-")
                        lok_asli = lok_asli or "-"
                        f_td = font(13 * s, True)
                        f_td_sub = font(12 * s)

                        layar.blit(f_td.render(it.get("ID", "-"), True, BIRU_AKSEN),
                                   (r_row.x + g(10), r_row.centery - f_td.get_height() // 2))
                        kw_short = potong_teks(it.get("keyword", "-"), f_td, ow - g(225))
                        layar.blit(f_td.render(kw_short, True, HITAM),
                                   (r_row.x + g(82), r_row.centery - f_td.get_height() // 2))
                        lok_short = potong_teks(lok_asli, f_td_sub, g(125))
                        layar.blit(f_td_sub.render(lok_short, True, TEKS_GELAP),
                                   (r_row.right - g(135), r_row.centery - f_td_sub.get_height() // 2))

                        # Saat baris diklik: zoom peta ke lokasi item & tampilkan kotak gambar di bawah!
                        if klik_kiri and r_row.collidepoint(pos_klik):
                            item_terpilih = it
                            tipe_item_terpilih = tipe_it
                            z_cocok = deteksi_zona_dari_teks(lok_asli)
                            if z_cocok:
                                fokus_lokasi(z_cocok, 2.5)

        # ==================== MODE 1 & 3: FORM LAPORAN / ADUAN ====================
        elif mode in ("LAPOR", "ADUAN"):
            judul_f = "Laporkan Barang Temuan" if mode == "LAPOR" else "Adukan Barang Hilang"
            layar.blit(font(20 * s, True).render(judul_f, True, BIRU_ITB), (ox + g(132), oy + g(4)))

            # ---- Tata letak form ----
            fy = oy + g(60)
            gap_dd = g(10)
            w_kat = int((ow - gap_dd) * 0.40)
            dd_kat.rect = pygame.Rect(ox, fy, w_kat, g(34))
            dd_zona.rect = pygame.Rect(ox + w_kat + gap_dd, fy, ow - w_kat - gap_dd, g(34))
            dd_kat.hitung_list(s, rect_opsi.right - g(12), 170)
            dd_zona.hitung_list(s, rect_opsi.right - g(12), 290)
            w_waktu = int(ow * 0.36)
            inp_form_kw.rect = pygame.Rect(ox, fy + g(56), ow - w_waktu - gap_dd, g(34))
            inp_form_waktu.rect = pygame.Rect(ox + ow - w_waktu, fy + g(56), w_waktu, g(34))
            inp_form_desc.rect = pygame.Rect(ox, fy + g(112), ow, g(34))
            inp_form_lok.rect = pygame.Rect(ox, fy + g(168), ow, g(34))
            daftar_dd = [dd_kat, dd_zona]
            if mode == "LAPOR":
                # Barang temuan: pilih lokasi penitipan (dua lokasi logis di bangunan A)
                w_lok = int((ow - gap_dd) * 0.52)
                inp_form_lok.rect.w = w_lok
                dd_titip.rect = pygame.Rect(ox + w_lok + gap_dd, fy + g(168), ow - w_lok - gap_dd, g(34))
                dd_titip.hitung_list(s, rect_opsi.right - g(12), 250)
                daftar_dd.append(dd_titip)
            fy_foto = fy + g(224)
            r_foto_btn = pygame.Rect(ox, fy_foto, g(130), g(32))
            r_foto_x = pygame.Rect(ox + ow - g(32), fy_foto, g(32), g(32))
            btn_simpan = pygame.Rect(ox, fy_foto + g(44), ow, g(36))

            # ---- Klik: dropdown yang terbuka menangkap klik lebih dulu ----
            klik_f = klik_kiri
            if klik_kiri:
                for dd in daftar_dd:
                    if not dd.terbuka:
                        continue
                    if dd.rect_list.collidepoint(pos_klik):
                        pilih = dd.opsi_di(pos_klik)
                        if pilih is not None:
                            if dd is dd_kat:
                                form_kat_idx = pilih
                            elif dd is dd_titip:
                                form_titip_idx = pilih
                                fokus_lokasi(opsi_titip[pilih], 2.5)
                            else:
                                form_zona_idx = pilih
                                fokus_lokasi(ZONA_PETA[pilih], 2.5)
                            inp_form_kw.active = True
                        dd.terbuka = False
                        klik_f = False
                    elif dd.rect.collidepoint(pos_klik):
                        dd.terbuka = False
                        klik_f = False
                    else:
                        dd.terbuka = False
                if klik_f:
                    for dd in daftar_dd:
                        if dd.rect.collidepoint(pos_klik):
                            for lain in daftar_dd:
                                lain.terbuka = lain is dd
                            klik_f = False

            # ---- Gambar dropdown (kotak) & field teks ----
            dd_kat.draw_kotak(layar, s, KATEGORI_LIST[form_kat_idx])
            dd_zona.draw_kotak(layar, s, ZONA_PETA[form_zona_idx]["nama"])
            if mode == "LAPOR":
                dd_titip.draw_kotak(layar, s, dd_titip.opsi[form_titip_idx])
            inp_form_kw.draw(layar, s)
            inp_form_desc.draw(layar, s)
            inp_form_lok.draw(layar, s)
            inp_form_waktu.draw(layar, s)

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
            warna_simpan = HIJAU if mode == "LAPOR" else BIRU_AKSEN
            gambar_tombol(layar, btn_simpan, "Simpan Data ke Sistem", warna_simpan, s, True,
                          btn_simpan.collidepoint(mouse_pos))

            if klik_f and btn_simpan.collidepoint(pos_klik):
                error_izin = cek_izin_lapor()
                if error_izin:
                    pesan_notif = error_izin
                    warna_notif = MERAH
                    hasil_cocok = None
                elif not baca_waktu_kejadian(inp_form_waktu.text):
                    pesan_notif = "Waktu: tgl/bln/thn jam.mnt, tidak boleh di masa depan."
                    warna_notif = MERAH
                    hasil_cocok = None
                elif inp_form_kw.text.strip():
                    waktu_kejadian = baca_waktu_kejadian(inp_form_waktu.text)
                    # Pakai nama zona (bukan kode angka) agar lokasi selalu terdeteksi ke zona yang benar
                    lok_gabung = f"{ZONA_PETA[form_zona_idx]['nama']} - {inp_form_lok.text.strip()}".strip(" -")
                    tipe_baru = "Temuan" if mode == "LAPOR" else "Aduan"
                    isi = {
                        
                        "kategori": KATEGORI_LIST[form_kat_idx],
                        "keyword": inp_form_kw.text.strip(),
                        "deskripsi": inp_form_desc.text.strip() or "-",
                        "waktu": waktu_kejadian,
                        "ekstensi_foto": os.path.splitext(foto_pending_path or ".jpg")[1],
                    }
                    if mode == "LAPOR":
                        isi["loc_found"] = lok_gabung
                        isi["loc_pick"] = opsi_titip[form_titip_idx]["nama"]
                    else:
                        isi["lokasi"] = lok_gabung
                    # ID, nama, NIM, status, dan owner_account_id ditetapkan oleh layanan.
                    baru = aksi("buat_laporan", tipe_baru, isi)
                    if not baru:
                        continue
                    new_id = baru["ID"]
                    if foto_pending_path:
                        simpan_foto(foto_pending_path, new_id,
                                    "pelaporan" if mode == "LAPOR" else "pengaduan")
                    sumber_baru = temuan_list if mode == "LAPOR" else aduan_list
                    item_terpilih = next((x for x in sumber_baru if x.get("ID") == new_id), baru)
                    tipe_item_terpilih = tipe_baru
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
                    inp_form_waktu.text = ""
                else:
                    pesan_notif = "Keyword barang wajib diisi."
                    warna_notif = MERAH
                    hasil_cocok = None

            if pesan_notif:
                layar.blit(font(13 * s, True).render(pesan_notif, True, warna_notif), (ox, btn_simpan.bottom + g(6)))

            if hasil_cocok and warna_notif == HIJAU:
                btn_cocok = pygame.Rect(ox, btn_simpan.bottom + g(26), ow, g(28))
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
                    browse_choice = False
                    browse_tab = hasil_cocok["mode"]
                    zona_filter = None
                    scroll_idx = 0
                    pesan_notif = ""
                    fokus_lokasi(hasil_cocok["zona"], 2.5)
                    hasil_cocok = None

            # ---- Daftar dropdown digambar paling akhir agar menimpa elemen lain ----
            dd_kat.draw_list(layar, s, form_kat_idx, mouse_pos)
            dd_zona.draw_list(layar, s, form_zona_idx, mouse_pos)
            if mode == "LAPOR":
                dd_titip.draw_list(layar, s, form_titip_idx, mouse_pos)

        # ==================== MODE: KLAIM BARANG TEMUAN ====================
        elif mode == "KLAIM":
            layar.blit(font(20*s, True).render("Konfirmasi Pengambilan", True, BIRU_ITB), (ox+g(132),oy+g(4)))
            cur_y=oy+g(48); f_k=font(13*s)
            for teks in (f"Barang: {klaim_item.get('keyword','-')} ({klaim_item.get('ID','-')})",
                         f"Ambil di: {klaim_item.get('loc_pick') or '-'}",
                         "Ajukan setelah barang benar-benar diambil.",
                         "Bukti foto hanya dapat dilihat kamu dan penemu."):
                layar.blit(f_k.render(potong_teks(teks,f_k,ow),True,HITAM),(ox,cur_y)); cur_y+=g(21)
            cur_y+=g(22)
            inp_bukti.rect=pygame.Rect(ox,cur_y,ow,g(38)); inp_bukti.draw(layar,s)
            cur_y+=g(52)
            btn_foto=pygame.Rect(ox,cur_y,ow,g(38))
            gambar_tombol(layar,btn_foto,"Ganti foto bukti" if foto_bukti_pending else "Pilih / seret foto bukti",BIRU_AKSEN,s,True,btn_foto.collidepoint(mouse_pos))
            if klik_kiri and btn_foto.collidepoint(pos_klik):
                path, tersedia = pilih_file_gambar()
                if path: foto_bukti_pending=path
                elif not tersedia: pesan_notif="Seret foto ke jendela."; warna_notif=MERAH
            if foto_bukti_pending:
                layar.blit(f_k.render(potong_teks(os.path.basename(foto_bukti_pending),f_k,ow),True,HITAM),(ox,btn_foto.bottom+g(5)))
            btn_kirim=pygame.Rect(ox,rect_opsi.bottom-g(56),ow,g(40))
            if pesan_notif:
                layar.blit(f_k.render(potong_teks(pesan_notif,f_k,ow),True,warna_notif),(ox,btn_kirim.y-g(22)))
            gambar_tombol(layar,btn_kirim,"Ajukan Bukti Pengambilan",HIJAU,s,bool(foto_bukti_pending),btn_kirim.collidepoint(mouse_pos))
            if klik_kiri and foto_bukti_pending and btn_kirim.collidepoint(pos_klik):
                ident=aksi("ajukan_klaim",klaim_item.get("ID",""),inp_bukti.text,foto_bukti_pending,sukses="Bukti tersimpan. Hubungi penemu lewat WhatsApp.")
                if ident:
                    inp_bukti.text=""; foto_bukti_pending=""; mode="SAYA"; saya_tab="Pengambilanku"; item_terpilih=None; scroll_idx=0
                    muat_ulang()
                    pilih_klaim=next((k for k in (ringkasan or {}).get("klaim_saya",[]) if k["id"]==ident),None)

        # ==================== MODE: MY REPORTS & STATUS (PHASE 4) ====================
        elif mode == "SAYA":
            layar.blit(font(20 * s, True).render("Status Laporan & Klaim", True, BIRU_ITB),
                       (ox + g(132), oy + g(4)))
            cur_y = oy + g(42)

            # Lima tab disusun 3 + 2 baris agar label dan jumlah tidak bertumpuk
            # saat jendela diperkecil. Warna aktif seragam; jumlah tampil sebagai badge.
            nama_tab = ["Laporanku"] + list(KUNCI_TAB_SAYA)
            ket_tab = {
                "Laporanku": "Laporan temuan & kehilangan yang kamu buat.",
                "Pengambilanku": "Sebagai pengambil: menunggu keputusan penemu.",
                "Persetujuan": "Sebagai penemu: periksa bukti pengambilan orang lain.",
                "Pembatalan": "Permintaan pembatalan, pengembalian, dan pemeriksaan bukti.",
                "Riwayat": "Transaksi selesai, ditolak, atau dibatalkan.",
            }
            gap_t = g(6)
            tab_w = max(g(76), (ow - 2 * gap_t) // 3)
            tab_h = g(36)
            for idx_t, nm_t in enumerate(nama_tab):
                baris_t, kolom_t = (0, idx_t) if idx_t < 3 else (1, idx_t - 3)
                if baris_t == 0:
                    x_t = ox + kolom_t * (tab_w + gap_t)
                else:
                    lebar_baris = 2 * tab_w + gap_t
                    x_t = ox + max(0, (ow - lebar_baris) // 2) + kolom_t * (tab_w + gap_t)
                r_tab = pygame.Rect(x_t, cur_y + baris_t * (tab_h + gap_t), tab_w, tab_h)
                n_t = len(r_ok["laporan"]) if (r_ok and nm_t == "Laporanku") else (
                    len(r_ok[KUNCI_TAB_SAYA[nm_t]]) if r_ok else 0)
                aktif_t = (saya_tab == nm_t)
                hov_t = r_tab.collidepoint(mouse_pos)
                gambar_tab(layar, r_tab, nm_t, s, aktif_t, hov_t and not aktif_t,
                           BIRU_ITB, None, None, n_t)
                if klik_kiri and r_tab.collidepoint(pos_klik):
                    saya_tab = nm_t
                    scroll_idx = 0
                    item_terpilih = None
                    pilih_klaim = None
                    inp_alasan.text = ""
                    pesan_notif = ""
            # Tab yang baru diklik harus memakai daftar dan hitungan yang sama.
            if r_ok:
                daftar_tampil = (r_ok["laporan"] if saya_tab == "Laporanku" else
                                 [("Klaim", k) for k in r_ok[KUNCI_TAB_SAYA[saya_tab]]])
            cur_y += 2 * tab_h + gap_t + g(6)

            f_ket = font(11 * s)
            ket_aktif = f"{saya_tab}: {ket_tab.get(saya_tab, '')}"
            layar.blit(f_ket.render(potong_teks(ket_aktif, f_ket, ow), True, TEKS_GELAP),
                       (ox, cur_y))
            cur_y += g(20)

            hdr_tbl = pygame.Rect(ox, cur_y, ow, g(26))
            pygame.draw.rect(layar, BIRU_ITB, hdr_tbl, border_radius=g(7))
            f_th = font(12 * s, True)
            x_tipe_hdr = ow - g(250)
            x_status_hdr = ow - g(174)
            kolom_hdr = ((g(10), "ID"), (g(82), "Barang"),
                         (x_tipe_hdr, "Jenis" if saya_tab == "Laporanku" else "Peran"),
                         (x_status_hdr, "Status"))
            for x_off, lbl_h in kolom_hdr:
                layar.blit(f_th.render(lbl_h, True, PUTIH), (hdr_tbl.x + x_off, hdr_tbl.centery - f_th.get_height() // 2))
            cur_y += g(30)

            # Area aksi di bawah: input alasan + tombol sesuai peran & status
            btn_y = rect_opsi.bottom - g(14) - g(34)
            alasan_y = btn_y - g(8) - g(34)
            sisa_tinggi = alasan_y - g(44) - cur_y
            baris_h = g(34)
            maks_baris = max(1, sisa_tinggi // (baris_h + g(4)))
            total_baris = len(daftar_tampil)
            scroll_idx, _, maks_scroll = batas_daftar(total_baris, maks_baris, scroll_idx)
            # Navigasi eksplisit mengikuti kapasitas nyata, bukan asumsi empat baris.
            if total_baris > maks_baris:
                nav_y = cur_y + maks_baris * (baris_h + g(4))
                prev_r = pygame.Rect(ox, nav_y, g(55), g(24))
                next_r = pygame.Rect(ox + ow - g(55), nav_y, g(55), g(24))
                if klik_kiri and prev_r.collidepoint(pos_klik):
                    scroll_idx = max(0, scroll_idx - maks_baris)
                if klik_kiri and next_r.collidepoint(pos_klik):
                    scroll_idx = min(maks_scroll, scroll_idx + maks_baris)
                gambar_tombol(layar, prev_r, "<", BIRU_AKSEN, s, scroll_idx > 0, prev_r.collidepoint(mouse_pos))
                gambar_tombol(layar, next_r, ">", BIRU_AKSEN, s, scroll_idx < maks_scroll, next_r.collidepoint(mouse_pos))
                txt_nav = font(11*s).render(f"{scroll_idx+1}-{min(total_baris, scroll_idx+maks_baris)} dari {total_baris}", True, TEKS_GELAP)
                layar.blit(txt_nav, (ox + (ow-txt_nav.get_width())//2, nav_y + g(5)))
            scroll_idx, akhir_baris, _ = batas_daftar(total_baris, maks_baris, scroll_idx)
            tampil_slice = daftar_tampil[scroll_idx:akhir_baris]
            temuan_aktif = [x for x in temuan_list if masih_aktif(x)]

            if ringkasan and "error" in ringkasan:
                layar.blit(font(13 * s).render(potong_teks(ringkasan["error"], font(13 * s), ow), True, MERAH),
                           (ox + g(8), cur_y + g(10)))
            elif not tampil_slice:
                kosong = ("Belum ada laporan milik akunmu." if saya_tab == "Laporanku"
                          else "Belum ada bukti pengambilan." if saya_tab == "Pengambilanku"
                          else "Belum ada transaksi di tab ini.")
                layar.blit(font(14 * s, True).render(kosong, True, TEKS_GELAP), (ox + g(8), cur_y + g(10)))
                layar.blit(font(11 * s).render(ket_tab.get(saya_tab, ""), True, ABU_TEKS),
                           (ox + g(8), cur_y + g(32)))
            else:
                f_td = font(12 * s, True)
                for idx_r, (tipe_it, it) in enumerate(tampil_slice):
                    r_row = pygame.Rect(ox, cur_y + idx_r * (baris_h + g(4)), ow, baris_h)
                    if tipe_it == "Klaim":
                        dipilih = pilih_klaim is not None and pilih_klaim["id"] == it["id"]
                        id_row, kw_row = it["report_id"], it["keyword"]
                        kol3 = LABEL_PERAN.get(it["peran"], it["peran"])
                        label_st = label_klaim(it)
                        if it["status"] == PEMBATALAN_DIAJUKAN:
                            label_st = "Perlu keputusanmu" if it.get("boleh_putus_pembatalan") else "Menunggu pihak lain"
                        warna_st = warna_klaim(it)
                    else:
                        dipilih = (pilih_klaim is None and item_terpilih is not None
                                   and item_terpilih.get("ID") == it.get("ID"))
                        id_row, kw_row = it.get("ID", "-"), it.get("keyword", "-")
                        kol3 = "Temuan" if tipe_it == "Temuan" else "Kehilangan"
                        label_st, warna_st = status_laporan(tipe_it, it, temuan_aktif)
                    hov_r = r_row.collidepoint(mouse_pos)
                    bg_r = (224, 236, 255) if dipilih else ((240, 245, 252) if hov_r else INPUT_BG)
                    pygame.draw.rect(layar, bg_r, r_row, border_radius=g(8))
                    pygame.draw.rect(layar, BIRU_AKSEN if dipilih else ABU_BORDER, r_row, 2 if dipilih else 1,
                                     border_radius=g(8))
                    cy_r = r_row.centery - f_td.get_height() // 2
                    layar.blit(f_td.render(id_row, True, BIRU_AKSEN), (r_row.x + g(10), cy_r))
                    lebar_kw = max(g(42), ow - g(340))
                    layar.blit(f_td.render(potong_teks(kw_row, f_td, lebar_kw), True, HITAM),
                               (r_row.x + g(82), cy_r))
                    layar.blit(f_td.render(potong_teks(kol3, f_td, g(72)), True, HITAM),
                               (r_row.x + x_tipe_hdr, cy_r))
                    r_badge = pygame.Rect(r_row.x + x_status_hdr, r_row.y + g(5),
                                          g(166), baris_h - g(10))
                    gambar_badge_status(layar, r_badge, label_st, warna_st, s)

                    if klik_kiri and r_row.collidepoint(pos_klik):
                        pesan_notif = ""
                        inp_alasan.text = ""
                        if tipe_it == "Klaim":
                            pilih_klaim = it
                            item_terpilih = None
                            z_cocok = deteksi_zona_dari_teks(it.get("loc_pick", ""))
                        else:
                            pilih_klaim = None
                            item_terpilih = it
                            tipe_item_terpilih = tipe_it
                            z_cocok = deteksi_zona_dari_teks(
                                it.get("loc_found") if tipe_it == "Temuan" else it.get("lokasi", ""))
                        if z_cocok:
                            fokus_lokasi(z_cocok, 2.5)

            # ---- Aksi yang tersedia (tombol hanya pemandu; hak akses dicek di layanan) ----
            daftar_aksi = []   # (label, warna, aktif, nama_metode, argumen, pesan_sukses)
            petunjuk = "Pilih baris untuk melihat aksi yang tersedia."
            alasan = inp_alasan.text
            if pilih_klaim is not None:
                k_id, st_k, peran_k = pilih_klaim["id"], pilih_klaim["status"], pilih_klaim["peran"]
                petunjuk = ""
                if st_k in (DIAJUKAN,DISETUJUI):
                    if peran_k == "klaiman":
                        if st_k == DIAJUKAN and pilih_klaim.get("foto_bukti"):
                            daftar_aksi.append(("Hubungi Penemu (WA)",HIJAU,True,"tautan_whatsapp",(k_id,),"Lampirkan foto bukti secara manual di WhatsApp."))
                        daftar_aksi.append(("Tarik Permintaan",MERAH,True,"tarik_klaim",(k_id,),"Permintaan ditarik."))
                        petunjuk="Menunggu konfirmasi penemu; laporan tetap aktif."
                    elif peran_k == "penemu":
                        daftar_aksi.append(("Setujui Pengambilan",HIJAU,bool(pilih_klaim.get("foto_bukti")),"putuskan_klaim",(k_id,True,""),"Pengambilan selesai."))
                        daftar_aksi.append(("Tolak Bukti",MERAH,True,"putuskan_klaim",(k_id,False,alasan),"Bukti ditolak."))
                        petunjuk="Periksa foto bukti sebelum menyetujui."
                elif st_k == PEMBATALAN_DIAJUKAN:
                    if pilih_klaim.get("boleh_putus_pembatalan"):
                        daftar_aksi.append(("Terima Pembatalan",HIJAU,True,"konfirmasi_pembatalan",(k_id,),"Pembatalan diterima. Barang belum tersedia."))
                        daftar_aksi.append(("Tolak Pembatalan",MERAH,True,"tolak_pembatalan",(k_id,alasan),"Pembatalan ditolak; transaksi tetap selesai."))
                        petunjuk="Terima untuk memulai pengembalian; barang belum tersedia."
                    else:
                        petunjuk="Menunggu persetujuan pihak lainnya."
                elif st_k == MENUNGGU_PENGEMBALIAN:
                    lokasi = pilih_klaim.get("lokasi_kembali") or "Lokasi belum tersedia"
                    if peran_k == "klaiman":
                        file_kembali = foto_kembali_pending.get(k_id, "")
                        daftar_aksi.append(("Ganti Foto" if file_kembali else "Pilih Foto Kembali", BIRU_AKSEN, True, "pilih_foto_kembali", (k_id,), ""))
                        daftar_aksi.append(("Kirim Bukti Kembali", HIJAU, bool(file_kembali), "ajukan_bukti_pengembalian", (k_id, file_kembali), "Bukti terkirim. Hubungi penemu lewat WA."))
                        petunjuk = "Kembalikan ke: " + lokasi + ". Pilih foto setelah barang dititipkan."
                    else:
                        petunjuk = "Menunggu pengambil mengembalikan barang ke: " + lokasi
                elif st_k == BUKTI_PENGEMBALIAN_DIAJUKAN:
                    if peran_k == "penemu":
                        daftar_aksi.append(("Setujui Pengembalian", HIJAU, bool(pilih_klaim.get("foto_bukti_kembali")), "putuskan_pengembalian", (k_id, True, ""), "Pengembalian disetujui. Barang aktif kembali."))
                        daftar_aksi.append(("Tolak Bukti Kembali", MERAH, True, "putuskan_pengembalian", (k_id, False, alasan), "Bukti ditolak. Pengambil harus mengirim ulang."))
                        petunjuk = "Periksa bukti pengembalian dan lokasi penitipan awal."
                    else:
                        daftar_aksi.append(("Hubungi Penemu (WA)", HIJAU, True, "tautan_whatsapp", (k_id,), "Lampirkan foto bukti pengembalian secara manual."))
                        petunjuk = "Menunggu penemu menyetujui bukti pengembalian."
                elif st_k == SELESAI:
                    daftar_aksi.append(("Ajukan Pembatalan",ORANYE_FILTER,True,"ajukan_pembatalan",(k_id,alasan),"Menunggu konfirmasi pihak lainnya."))
            elif item_terpilih is not None and saya_tab == "Laporanku":
                petunjuk = ""
                if tipe_item_terpilih == "Aduan":
                    if laporan_selesai(item_terpilih):
                        daftar_aksi.append(("Buka Kembali Aduan", BIRU_AKSEN, True, "buka_kembali_aduan",
                                            (item_terpilih["ID"], alasan), "Aduan dibuka kembali."))
                    else:
                        daftar_aksi.append(("Tandai Aduan Selesai (barang ketemu)", HIJAU, True,
                                            "selesaikan_aduan", (item_terpilih["ID"],), "Aduan ditandai selesai."))
                else:
                    petunjuk = "Periksa bukti pengambilan di tab Persetujuan."

            perlu_alasan = any(a[3] in METODE_BERALASAN for a in daftar_aksi)
            if perlu_alasan:
                inp_alasan.rect = pygame.Rect(ox, alasan_y, ow, g(34))
                inp_alasan.draw(layar, s)
                if petunjuk and not pesan_notif:
                    f_hint = font(11*s)
                    layar.blit(f_hint.render(potong_teks(petunjuk, f_hint, ow), True, TEKS_GELAP), (ox, alasan_y-g(16)))
            elif petunjuk:
                layar.blit(font(12 * s).render(potong_teks(petunjuk, font(12 * s), ow), True, ABU_TEKS),
                           (ox, alasan_y + g(8)))
            if pesan_notif:
                f_n = font(12 * s, True)
                layar.blit(f_n.render(potong_teks(pesan_notif, f_n, ow), True, warna_notif),
                           (ox, alasan_y - g(40) if perlu_alasan else alasan_y - g(14)))
            if daftar_aksi:
                lebar_b = (ow - g(6) * (len(daftar_aksi) - 1)) // len(daftar_aksi)
                for idx_a, (lbl_a, warna_a, aktif_a, metode_a, arg_a, sukses_a) in enumerate(daftar_aksi):
                    r_a = pygame.Rect(ox + idx_a * (lebar_b + g(6)), btn_y, lebar_b, g(34))
                    hov_a = aktif_a and r_a.collidepoint(mouse_pos)
                    gambar_tombol(layar, r_a, lbl_a, warna_a, s, aktif_a, hov_a)
                    if klik_kiri and aktif_a and r_a.collidepoint(pos_klik):
                        if metode_a == "pilih_foto_kembali":
                            path, tersedia = pilih_file_gambar()
                            if path:
                                foto_kembali_pending[arg_a[0]] = path
                                pesan_notif, warna_notif = "Foto dipilih. Periksa preview sebelum mengirim.", HIJAU
                            elif not tersedia:
                                pesan_notif, warna_notif = "Seret foto ke jendela.", MERAH
                            break
                        hasil_aksi=aksi(metode_a, *arg_a, sukses=sukses_a)
                        if metode_a == "ajukan_bukti_pengembalian" and hasil_aksi:
                            foto_kembali_pending.pop(arg_a[0], None)
                        if metode_a=="tautan_whatsapp" and isinstance(hasil_aksi,str):
                            try:
                                if not webbrowser.open(hasil_aksi):
                                    pesan_notif="Browser tidak dapat dibuka."; warna_notif=MERAH
                            except OSError:
                                pesan_notif="Browser tidak dapat dibuka."; warna_notif=MERAH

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
        elif mode == "KLAIM" and foto_bukti_pending:
            kotak=pygame.Rect(gx,gy,min(gw,gh*2),gh)
            if gambar_ke_kotak(layar,foto_bukti_pending,kotak,s) and klik_kiri and kotak.collidepoint(pos_klik):
                foto_besar_path=foto_bukti_pending
        elif mode == "SAYA" and pilih_klaim is not None:
            # Preview foto bukti otomatis, setelah layanan memeriksa hak akses.
            k = pilih_klaim
            preview_key = (k["id"], k["status"])
            if bukti_preview_id != preview_key:
                bukti_preview_id, bukti_preview_path, bukti_kembali_preview_path = preview_key, None, None
                if k.get("foto_bukti"):
                    try:
                        bukti_preview_path = klaim_srv().path_bukti(nim_user, sesi_token, k["id"])
                    except (KesalahanAuth, KesalahanData, OSError, ValueError):
                        pass
                if k.get("foto_bukti_kembali"):
                    try:
                        bukti_kembali_preview_path = klaim_srv().path_bukti_pengembalian(nim_user, sesi_token, k["id"])
                    except (KesalahanAuth, KesalahanData, OSError, ValueError):
                        pass
            sisi_img = min(gh, int(gw * 0.39))
            box_img = pygame.Rect(gx, gy, sisi_img, gh)
            path_preview = bukti_preview_path
            label_preview = "Bukti pengambilan"
            if k["status"] == MENUNGGU_PENGEMBALIAN and k["peran"] == "klaiman" and foto_kembali_pending.get(k["id"]):
                path_preview = foto_kembali_pending[k["id"]]
                label_preview = "Bukti kembali (belum dikirim)"
            elif k.get("foto_bukti_kembali"):
                path_preview = bukti_kembali_preview_path
                label_preview = "Bukti pengembalian" if k["status"] != MENUNGGU_PENGEMBALIAN else "Bukti kembali ditolak"
            if gambar_ke_kotak(layar, path_preview, box_img, s):
                if klik_kiri and box_img.collidepoint(pos_klik):
                    foto_besar_path = path_preview
            dx = box_img.right + g(12)
            dw = max(g(30), gx + gw - dx)
            judul_k = potong_teks(f"{k['report_id']} - {k['keyword']}", f_dt_j, dw)
            layar.blit(f_dt_j.render(judul_k, True, BIRU_ITB), (dx, gy))
            r_badge_k = pygame.Rect(dx, gy+g(24), min(dw,g(175)), g(22))
            gambar_badge_status(layar, r_badge_k, label_klaim(k), warna_klaim(k), s)
            baris_k = [f"Peran: {LABEL_PERAN.get(k['peran'], k['peran'])}"]
            if k["status"] in STATUS_PEMBATALAN or k.get("foto_bukti_kembali"):
                baris_k.insert(0, f"Kembali ke: {k.get('lokasi_kembali') or '-'}")
            if k.get("alasan_bukti_kembali_ditolak") and k["status"] == MENUNGGU_PENGEMBALIAN:
                baris_k.insert(1, f"Bukti ditolak: {k['alasan_bukti_kembali_ditolak']}")
            if k.get("pembatalan") and k["status"] in STATUS_PEMBATALAN:
                baris_k.append(f"Alasan pembatalan: {k['pembatalan']}")
            if k.get("alasan") and k["status"] == DITOLAK:
                baris_k.append(f"Alasan ditolak: {k['alasan']}")
            if k.get("klaiman"):
                baris_k.append(f"Pengambil: {k['klaiman']}")
            if k.get("penemu"):
                baris_k.append(f"Penemu: {k['penemu']}")
            if k.get("loc_pick"):
                baris_k.append(f"Ambil di: {k['loc_pick']}")
            if k.get("bukti"):
                baris_k.append(f"Bukti: {k['bukti']}")
            if k.get("riwayat"):
                baris_k.append(f"Catatan terakhir: {k['riwayat'][-1]['catatan']}")
            f_k2 = font(11 * s)
            maks_k = max(0, (gh - g(53) - g(15)) // g(16))
            baris_bungkus = [baris for teks in baris_k for baris in bungkus_teks(teks, f_k2, dw)]
            for idx_d, txt_d in enumerate(baris_bungkus[:maks_k]):
                layar.blit(f_k2.render(potong_teks(txt_d, f_k2, dw), True, HITAM), (dx, gy+g(53)+idx_d*g(16)))
            if path_preview:
                layar.blit(f_k2.render(potong_teks(label_preview + " (klik foto)", f_k2, dw), True, BIRU_AKSEN), (dx, gy+gh-g(14)))
        elif item_terpilih is None:
            # Empty state: ikon kamera + instruksi singkat
            kotak_kosong = pygame.Rect(gx, gy, gw, gh)
            pygame.draw.rect(layar, INPUT_BG, kotak_kosong, border_radius=g(16))
            pygame.draw.rect(layar, ABU_BORDER, kotak_kosong, 2, border_radius=g(16))
            f_e1, f_e2 = font(14 * s, True), font(12 * s)
            baris_e = bungkus_teks("Pilih barang dari daftar, atau klik gedung di peta, untuk melihat fotonya.",
                                   f_e2, max(g(80), gw - g(60)))[:2]
            r_ik = max(g(18), min(g(30), gh // 5))
            tinggi_e = 2 * r_ik + g(10) + f_e1.get_height() + g(4) + len(baris_e) * f_e2.get_height()
            y_e = kotak_kosong.centery - tinggi_e // 2
            pygame.draw.circle(layar, (226, 233, 247), (kotak_kosong.centerx, y_e + r_ik), r_ik)
            gambar_ikon(layar, "kamera", kotak_kosong.centerx, y_e + r_ik, int(r_ik * 1.15), NAVY)
            y_e += 2 * r_ik + g(10)
            t_e1 = f_e1.render("Preview Gambar Barang", True, NAVY)
            layar.blit(t_e1, (kotak_kosong.centerx - t_e1.get_width() // 2, y_e))
            y_e += f_e1.get_height() + g(4)
            for bar_e in baris_e:
                t_e2 = f_e2.render(bar_e, True, TEKS_GELAP)
                layar.blit(t_e2, (kotak_kosong.centerx - t_e2.get_width() // 2, y_e))
                y_e += f_e2.get_height()
        else:
            sisi_img = min(gh, int(gw * 0.42))
            box_img = pygame.Rect(gx, gy, sisi_img, gh)
            path_item = cari_gambar_item(item_terpilih, tipe_item_terpilih)
            if gambar_ke_kotak(layar, path_item, box_img, s) and klik_kiri and box_img.collidepoint(pos_klik):
                foto_besar_path = path_item

            dx = box_img.right + g(16)
            dw = rect_gambar.right - g(20) - dx

            label_st_item = label_status_item(item_terpilih, tipe_item_terpilih)
            status_item = item_terpilih.get("status") or LAPORAN_AKTIF
            if laporan_selesai(item_terpilih):
                warna_st_item = HIJAU
            elif status_item == LAPORAN_MENUNGGU:
                warna_st_item = ORANYE_FILTER
            elif status_item == LAPORAN_AKTIF and tipe_item_terpilih == "Aduan":
                warna_st_item = ABU_TEKS
            else:
                warna_st_item = BIRU_AKSEN
            # Judul memakai lebar penuh; badge status + ID di baris berikutnya (panel lebih sempit).
            r_badge_item = pygame.Rect(dx, gy + g(27), min(g(150), dw), g(22))
            judul_brg = potong_teks(f"{item_terpilih.get('keyword')}", f_dt_j, max(g(40), dw))
            layar.blit(f_dt_j.render(judul_brg, True, BIRU_ITB), (dx, gy + g(2)))
            gambar_badge_status(layar, r_badge_item, label_st_item, warna_st_item, s)
            f_id_item = font(11 * s, True)
            x_id_item = r_badge_item.right + g(8)
            if rect_gambar.right - g(20) - x_id_item > g(44):
                layar.blit(f_id_item.render(f"ID {item_terpilih.get('ID')}", True, TEKS_GELAP),
                           (x_id_item, r_badge_item.centery - f_id_item.get_height() // 2))

            lok_brg = item_terpilih.get("loc_found") if tipe_item_terpilih == "Temuan" else item_terpilih.get("lokasi", "-")
            # Privasi (Phase 4): tanpa nomor kontak & NIM lengkap di detail publik.
            # Kontak hanya dibuka ke pihak transaksi lewat halaman status klaim.
            baris_detail = [
                f"Jenis : {tipe_item_terpilih} ({item_terpilih.get('kategori', '-')})",
                f"Lokasi : {lok_brg}",
                (f"Ambil di : {item_terpilih.get('loc_pick') or '-'}" if tipe_item_terpilih == "Temuan"
                 else f"Waktu  : {item_terpilih.get('waktu', '-')}"),
                *([f"Ditemukan: {item_terpilih.get('waktu', '-')}"] if tipe_item_terpilih == "Temuan" else []),
                f"Pelapor : {nama_depan(item_terpilih.get('nama_lengkap'))} "
                f"({samarkan_nim(item_terpilih.get('nim'))})",
            ]

            # Tombol klaim: hanya untuk barang temuan aktif di halaman Browse.
            tampil_klaim = (mode == "BROWSE" and tipe_item_terpilih == "Temuan" and masih_aktif(item_terpilih))
            tampil_aduan = mode == "BROWSE" and tipe_item_terpilih == "Aduan" and masih_aktif(item_terpilih)
            ruang_detail = gh - g(52) - (g(51) if tampil_klaim or tampil_aduan else g(6))
            maks_detail = max(1, ruang_detail // g(18))
            for idx_d, txt_d in enumerate(baris_detail[:maks_detail]):
                layar.blit(f_dt.render(potong_teks(txt_d, f_dt, dw), True, HITAM),
                           (dx, gy + g(52) + idx_d * g(18)))

            if tampil_aduan:
                btn_temu = pygame.Rect(dx, gy + gh - g(30), dw, g(30))
                gambar_tombol(layar, btn_temu, "Saya Menemukan Ini (WA)", HIJAU, s, True,
                              btn_temu.collidepoint(mouse_pos))
                if klik_kiri and btn_temu.collidepoint(pos_klik):
                    try:
                        url = klaim_srv().tautan_whatsapp_aduan(nim_user, sesi_token, item_terpilih["ID"])
                        if not webbrowser.open(url):
                            pesan_notif, warna_notif = "Browser tidak dapat dibuka.", MERAH
                    except (KesalahanAuth, KesalahanData, OSError, ValueError) as error:
                        pesan_notif, warna_notif = str(error), MERAH
                if pesan_notif:
                    layar.blit(font(10 * s).render(potong_teks(pesan_notif, font(10 * s), dw), True, warna_notif),
                               (dx, btn_temu.y - g(13)))
            elif tampil_klaim:
                if cek_klaim[0] != item_terpilih.get("ID"):
                    try:
                        cek_klaim = (item_terpilih.get("ID"),
                                     klaim_srv().status_publik_klaim(nim_user, sesi_token, item_terpilih.get("ID")))
                    except (KesalahanAuth, KesalahanData, OSError, ValueError):
                        cek_klaim = (item_terpilih.get("ID"), "Data klaim tidak bisa dibaca.")
                bisa_klaim = cek_klaim[1] == ""
                kontak_lama = cek_klaim[1] == "Penemu belum terhubung"
                bisa_hubungi = kontak_lama and not item_terpilih.get("owner_account_id") and bool(normalisasi_telepon(item_terpilih.get("kontak", "")))
                btn_klaim = pygame.Rect(dx, gy + gh - g(30), dw, g(30))
                label_aksi = "Konfirmasi Pengambilan" if bisa_klaim else "Hubungi Penemu (WA)" if bisa_hubungi else cek_klaim[1]
                gambar_tombol(layar, btn_klaim, label_aksi, HIJAU, s, bisa_klaim or bisa_hubungi,
                              (bisa_klaim or bisa_hubungi) and btn_klaim.collidepoint(mouse_pos))
                if klik_kiri and bisa_hubungi and btn_klaim.collidepoint(pos_klik):
                    try:
                        #ini penting bwat gweh
                        url = klaim_srv().tautan_whatsapp_lama(nim_user, sesi_token, item_terpilih["ID"])
                        if not webbrowser.open(url):
                            pesan_notif, warna_notif = "Browser tidak dapat dibuka.", MERAH
                        else:
                            pesan_notif, warna_notif = "Kirim bukti di WA; status tetap aktif.", HIJAU
                    except (KesalahanAuth, KesalahanData, OSError, ValueError) as error:
                        pesan_notif, warna_notif = str(error), MERAH
                if kontak_lama:
                    # Pesan ringkas agar status tidak dianggap selesai setelah membuka WA.
                    hint = "Status tetap aktif; penemu belum terhubung." if bisa_hubungi else "Penemu belum terhubung / kontak tidak tersedia."
                    if pesan_notif and klik_kiri and btn_klaim.collidepoint(pos_klik):
                        hint = pesan_notif
                    fh = font(10*s)
                    layar.blit(fh.render(potong_teks(hint, fh, dw), True, ABU_TEKS), (dx, btn_klaim.y - g(13)))
                if klik_kiri and bisa_klaim and btn_klaim.collidepoint(pos_klik):
                    klaim_item = item_terpilih
                    foto_bukti_pending = ""
                    inp_bukti.text = ""
                    inp_bukti.active = True
                    pesan_notif = ""
                    mode = "KLAIM"
            elif path_item:
                y_hint = gy + g(52) + min(len(baris_detail), maks_detail) * g(18)
                if y_hint < gy + gh - g(14):
                    layar.blit(font(11 * s).render("Klik gambar untuk memperbesar", True, ABU_TEKS),
                               (dx, y_hint))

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
    # Entry point demo tanpa login dinonaktifkan (Phase 2): menu utama hanya
    # boleh dibuka melalui temuin_login.py setelah autentikasi.
    print("Menu utama tidak bisa dibuka langsung. Jalankan: python temuin_login.py")
    sys.exit(1)
"""Layar Pygame Phase 2: unggah KTM (mahasiswa) dan panel admin.

Semua keputusan hak akses tetap dijalankan oleh ``temuin_ktm.LayananKTM``;
layar ini hanya menampilkan data dan meneruskan klik pengguna.
Gaya visual memakai palet, font, logo, dan latar yang sama dengan
``temuin_login.py`` / ``temuin_main.py``.
"""

from __future__ import annotations

import os
import sys

import pygame

from temuin_auth import AkunPublik, KesalahanAuth, SesiTidakValid
from temuin_ktm import (
    EKSTENSI_KTM,
    STATUS_PENDING,
    STATUS_REJECTED,
    STATUS_VERIFIED,
    LayananKTM,
)
from temuin_login import (
    ABU_BORDER,
    ABU_TEKS,
    BIRU_AKSEN,
    BIRU_HOVER,
    BIRU_ITB,
    HIJAU,
    HITAM,
    INPUT_BG,
    MERAH,
    PUTIH,
    TEKS_SUB,
    bayangan_lembut,
    buat_latar,
    buat_logo,
    bungkus_teks,
    font,
    muat_foto,
    potong_teks,
)

CLOCK = pygame.time.Clock()
ORANYE = (215, 130, 35)
WARNA_STATUS = {
    "UNVERIFIED": ABU_TEKS,
    STATUS_PENDING: ORANYE,
    STATUS_VERIFIED: HIJAU,
    STATUS_REJECTED: MERAH,
}


# ----------------------------------------------------------------------
# Utilitas kecil
# ----------------------------------------------------------------------
def _keluar_program():
    pygame.quit()
    sys.exit()


def pilih_file_ktm():
    """Dialog pilih file KTM. Return path, "" jika batal, None jika tidak tersedia."""
    try:
        import tkinter as tk
        from tkinter import filedialog
    except Exception:
        return None
    try:
        root = tk.Tk()
        root.withdraw()
        try:
            root.attributes("-topmost", True)
        except Exception:
            pass
        path = filedialog.askopenfilename(
            title="Pilih foto KTM",
            filetypes=[("Gambar KTM", "*.jpg *.jpeg *.png")],
        )
        root.destroy()
        return path or ""
    except Exception:
        return None


def muat_pratinjau(path):
    try:
        return pygame.image.load(path).convert()
    except Exception:
        return None


def gambar_fit(surface, gambar, kotak):
    """Menggambar ``gambar`` di tengah ``kotak`` tanpa mengubah rasio."""
    gw, gh = gambar.get_size()
    skala = min(kotak.w / gw, kotak.h / gh)
    ukuran = (max(1, int(gw * skala)), max(1, int(gh * skala)))
    kecil = pygame.transform.smoothscale(gambar, ukuran)
    surface.blit(kecil, kecil.get_rect(center=kotak.center))


def tombol(surface, rect, label, warna, mouse, s, aktif=True, garis=False):
    radius = int(10 * s)
    hover = aktif and rect.collidepoint(mouse)
    if not aktif:
        pygame.draw.rect(surface, ABU_BORDER, rect, border_radius=radius)
        warna_teks = ABU_TEKS
    elif garis:
        pygame.draw.rect(surface, (236, 243, 254) if hover else PUTIH, rect, border_radius=radius)
        pygame.draw.rect(surface, warna, rect, 2, border_radius=radius)
        warna_teks = warna
    else:
        isi = tuple(min(255, c + 22) for c in warna) if hover else warna
        pygame.draw.rect(surface, isi, rect, border_radius=radius)
        warna_teks = PUTIH
    teks = font(15 * s, True).render(potong_teks(label, font(15 * s, True), rect.w - 12), True, warna_teks)
    surface.blit(teks, teks.get_rect(center=rect.center))


def tulis_baris(surface, teks, fnt, warna, x, y, lebar, maks=3):
    for baris in bungkus_teks(teks, fnt, lebar)[:maks]:
        surface.blit(fnt.render(baris, True, warna), (x, y))
        y += fnt.get_linesize()
    return y


class KolomTeks:
    """Kolom teks satu baris untuk alasan/catatan admin."""

    def __init__(self, placeholder):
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
            elif event.unicode and event.unicode.isprintable() and len(self.text) < 200:
                self.text += event.unicode

    def draw(self, surface, s):
        rad = int(8 * s)
        pygame.draw.rect(surface, PUTIH if self.active else INPUT_BG, self.rect, border_radius=rad)
        pygame.draw.rect(surface, BIRU_AKSEN if self.active else ABU_BORDER, self.rect, 2, border_radius=rad)
        fnt = font(14 * s)
        isi = self.text or self.placeholder
        surf = fnt.render(isi, True, HITAM if self.text else ABU_TEKS)
        area = self.rect.w - int(20 * s)
        x = self.rect.x + int(10 * s)
        y = self.rect.centery - surf.get_height() // 2
        if surf.get_width() > area:
            surface.blit(surf, (x, y), area=pygame.Rect(surf.get_width() - area, 0, area, surf.get_height()))
        else:
            surface.blit(surf, (x, y))


# ----------------------------------------------------------------------
# Layar unggah KTM (mahasiswa)
# ----------------------------------------------------------------------
def jalankan_unggah_ktm(layar, layanan: LayananKTM, akun: AkunPublik, sesi_token: str):
    """Return "LANJUT" (boleh ke menu utama) atau "LOGOUT"."""
    pygame.display.set_caption("TemuIn - Verifikasi KTM")
    foto_latar = muat_foto()
    cache_latar = {"ukuran": None, "surf": None}
    path_dipilih = ""
    pratinjau = None
    pesan, warna_pesan = "", BIRU_AKSEN

    def info():
        return layanan.info_ktm(akun.nim)

    data_info = info()

    def pilih(path):
        nonlocal path_dipilih, pratinjau, pesan, warna_pesan
        if not path:
            return
        if not path.lower().endswith(EKSTENSI_KTM):
            pesan, warna_pesan = "Format KTM harus JPG, JPEG, atau PNG.", MERAH
            return
        path_dipilih = path
        pratinjau = muat_pratinjau(path)
        pesan, warna_pesan = f"Dipilih: {os.path.basename(path)}", HIJAU

    while True:
        layar = pygame.display.get_surface()
        lebar, tinggi = layar.get_size()
        s = max(0.8, min(1.5, lebar / 1280, tinggi / 760))
        g = lambda v: int(v * s)
        mouse = pygame.mouse.get_pos()
        status = data_info["status"]
        boleh_unggah = status in ("UNVERIFIED", STATUS_REJECTED) and not data_info["sengketa"]

        if cache_latar["ukuran"] != (lebar, tinggi):
            cache_latar["surf"] = buat_latar(lebar, tinggi, foto_latar)
            cache_latar["ukuran"] = (lebar, tinggi)

        kartu = pygame.Rect(0, 0, min(g(620), lebar - g(40)), min(g(640), tinggi - g(40)))
        kartu.center = (lebar // 2, tinggi // 2)
        pad = g(30)
        x, w = kartu.x + pad, kartu.w - 2 * pad
        kotak_foto = pygame.Rect(x, kartu.y + g(190), w, kartu.h - g(370))
        btn_pilih = pygame.Rect(x, kotak_foto.bottom + g(16), (w - g(12)) // 2, g(46))
        btn_kirim = pygame.Rect(btn_pilih.right + g(12), btn_pilih.y, btn_pilih.w, g(46))
        btn_lanjut = pygame.Rect(x, kotak_foto.bottom + g(16), w, g(46))
        link_keluar = pygame.Rect(x, btn_pilih.bottom + g(14), w, g(24))

        klik = None
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                _keluar_program()
            if event.type == pygame.DROPFILE and boleh_unggah:
                pilih(event.file)
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                klik = event.pos
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                return "LOGOUT"

        if klik:
            if link_keluar.collidepoint(klik):
                return "LOGOUT"
            if boleh_unggah and btn_pilih.collidepoint(klik):
                hasil = pilih_file_ktm()
                if hasil is None:
                    pesan, warna_pesan = "Dialog file tidak tersedia. Seret file KTM ke jendela ini.", MERAH
                else:
                    pilih(hasil)
            elif boleh_unggah and btn_kirim.collidepoint(klik):
                if not path_dipilih:
                    pesan, warna_pesan = "Pilih foto KTM terlebih dahulu.", MERAH
                else:
                    try:
                        layanan.kirim_ktm(akun.nim, sesi_token, path_dipilih)
                        pesan, warna_pesan = "KTM terkirim. Menunggu peninjauan admin.", HIJAU
                        path_dipilih, pratinjau = "", None
                    except SesiTidakValid:
                        return "LOGOUT"
                    except KesalahanAuth as error:
                        pesan, warna_pesan = str(error), MERAH
                    except OSError:
                        pesan, warna_pesan = "KTM tidak bisa disimpan. Coba lagi.", MERAH
                    data_info = info()
            elif not boleh_unggah and btn_lanjut.collidepoint(klik) and status in (STATUS_PENDING, STATUS_VERIFIED):
                return "LANJUT"

        # ---- Gambar ----
        layar.blit(cache_latar["surf"], (0, 0))
        bayang, tepi = bayangan_lembut(kartu.w, kartu.h, g(22))
        layar.blit(bayang, (kartu.x - tepi, kartu.y - tepi + g(10)))
        pygame.draw.rect(layar, PUTIH, kartu, border_radius=g(22))

        y = kartu.y + pad
        layar.blit(font(34 * s, True).render("Verifikasi KTM", True, BIRU_ITB), (x, y))
        y += g(46)
        layar.blit(font(15 * s).render(potong_teks(f"{akun.nama}  |  NIM {akun.nim}", font(15 * s), w),
                                       True, ABU_TEKS), (x, y))
        y += g(30)
        label_status = {
            "UNVERIFIED": "Belum mengunggah KTM",
            STATUS_PENDING: "Menunggu peninjauan admin",
            STATUS_VERIFIED: "KTM terverifikasi",
            STATUS_REJECTED: "KTM ditolak - silakan unggah ulang",
        }[status]
        badge = font(14 * s, True).render(f"Status: {label_status}", True, PUTIH)
        r_badge = badge.get_rect(topleft=(x, y)).inflate(g(20), g(10))
        r_badge.topleft = (x, y)
        pygame.draw.rect(layar, WARNA_STATUS[status], r_badge, border_radius=g(8))
        layar.blit(badge, badge.get_rect(center=r_badge.center))
        y = r_badge.bottom + g(10)

        f_info = font(14 * s)
        if data_info["sengketa"]:
            tulis_baris(layar, "Akun sedang dalam sengketa NIM. Hubungi admin.", f_info, MERAH, x, y, w, 2)
        elif status == STATUS_REJECTED and data_info["alasan_tolak"]:
            tulis_baris(layar, f"Alasan: {data_info['alasan_tolak']}", f_info, MERAH, x, y, w, 2)
        elif status == STATUS_PENDING:
            tulis_baris(layar, "Anda sudah boleh membuat laporan. Klaim barang temuan "
                               "baru bisa setelah KTM diverifikasi.", f_info, HITAM, x, y, w, 2)
        else:
            tulis_baris(layar, "Unggah foto KTM ITB (JPG/PNG, maks. 5 MB). Nama dan NIM "
                               "harus terbaca jelas.", f_info, HITAM, x, y, w, 2)

        pygame.draw.rect(layar, INPUT_BG, kotak_foto, border_radius=g(12))
        pygame.draw.rect(layar, ABU_BORDER, kotak_foto, 2, border_radius=g(12))
        if pratinjau is not None:
            gambar_fit(layar, pratinjau, kotak_foto.inflate(-g(16), -g(16)))
        else:
            teks_kosong = ("Klik 'Pilih Foto KTM' atau seret file ke sini" if boleh_unggah
                           else "Foto KTM disimpan privat dan hanya dilihat admin")
            t = font(14 * s).render(teks_kosong, True, ABU_TEKS)
            layar.blit(t, t.get_rect(center=kotak_foto.center))

        if boleh_unggah:
            tombol(layar, btn_pilih, "Pilih Foto KTM", BIRU_AKSEN, mouse, s, garis=True)
            tombol(layar, btn_kirim, "Kirim untuk Ditinjau", BIRU_AKSEN, mouse, s, aktif=bool(path_dipilih))
        else:
            tombol(layar, btn_lanjut, "Lanjut ke Menu Utama", HIJAU, mouse, s,
                   aktif=status in (STATUS_PENDING, STATUS_VERIFIED))

        warna_link = BIRU_HOVER if link_keluar.collidepoint(mouse) else BIRU_AKSEN
        t_link = font(14 * s, True).render("Keluar (logout)", True, warna_link)
        layar.blit(t_link, t_link.get_rect(center=link_keluar.center))
        if pesan:
            tulis_baris(layar, pesan, font(14 * s), warna_pesan, x, link_keluar.bottom + g(6), w, 2)

        pygame.display.flip()
        CLOCK.tick(60)


# ----------------------------------------------------------------------
# Panel admin
# ----------------------------------------------------------------------
TAB_ADMIN = [
    ("Menunggu", "PENDING"),
    ("Semua Mahasiswa", "SEMUA"),
    ("Sengketa NIM", "SENGKETA"),
]


def jalankan_panel_admin(layar, layanan: LayananKTM, admin: AkunPublik, sesi_token: str):
    """Panel peninjauan KTM. Return "LOGOUT" saat admin keluar/sesi habis."""
    pygame.display.set_caption("TemuIn - Panel Admin KTM")
    tab = "PENDING"
    daftar = []
    terpilih = None
    gambar_ktm = None
    scroll = 0
    kolom = KolomTeks("Alasan penolakan / catatan sengketa (wajib untuk tolak & sengketa)")
    konfirmasi_lepas = False
    pesan, warna_pesan = "", BIRU_AKSEN

    def muat_ulang(pertahankan=None):
        nonlocal daftar, terpilih, gambar_ktm, konfirmasi_lepas
        if tab == "PENDING":
            daftar = layanan.daftar_mahasiswa(admin.nim, sesi_token, status=[STATUS_PENDING])
        elif tab == "SENGKETA":
            daftar = layanan.daftar_mahasiswa(admin.nim, sesi_token, hanya_sengketa=True)
        else:
            daftar = layanan.daftar_mahasiswa(admin.nim, sesi_token)
        terpilih = next((d for d in daftar if d["nim"] == pertahankan), None)
        gambar_ktm = None
        konfirmasi_lepas = False
        if terpilih and terpilih["ada_ktm"]:
            path = layanan.path_ktm(admin.nim, sesi_token, terpilih["nim"])
            gambar_ktm = muat_pratinjau(path) if path else None

    def aksi(fungsi, pesan_sukses):
        nonlocal pesan, warna_pesan
        nim = terpilih["nim"]
        try:
            fungsi()
        except SesiTidakValid:
            raise
        except KesalahanAuth as error:
            pesan, warna_pesan = str(error), MERAH
            return
        except OSError:
            pesan, warna_pesan = "Data tidak bisa disimpan. Coba lagi.", MERAH
            return
        kolom.text = ""
        pesan, warna_pesan = pesan_sukses, HIJAU
        muat_ulang(nim)

    try:
        muat_ulang()
    except SesiTidakValid:
        return "LOGOUT"
    except KesalahanAuth:
        return "LOGOUT"

    while True:
        layar = pygame.display.get_surface()
        lebar, tinggi = layar.get_size()
        s = max(0.8, min(1.5, lebar / 1280, tinggi / 760))
        g = lambda v: int(v * s)
        mouse = pygame.mouse.get_pos()

        header = pygame.Rect(0, 0, lebar, g(72))
        btn_keluar = pygame.Rect(lebar - g(130), g(18), g(110), g(38))
        tab_rects = []
        tx = g(24)
        for label, kode in TAB_ADMIN:
            w_tab = font(14 * s, True).size(label)[0] + g(32)
            tab_rects.append((pygame.Rect(tx, header.bottom + g(14), w_tab, g(36)), kode, label))
            tx += w_tab + g(8)
        panel_kiri = pygame.Rect(g(24), header.bottom + g(62), int(lebar * 0.32), tinggi - header.bottom - g(86))
        panel_kanan = pygame.Rect(panel_kiri.right + g(18), panel_kiri.y,
                                  lebar - panel_kiri.right - g(42), panel_kiri.h)
        tinggi_item = g(58)
        muat_per_hal = max(1, (panel_kiri.h - g(16)) // (tinggi_item + g(6)))
        scroll = max(0, min(scroll, max(0, len(daftar) - muat_per_hal)))

        px, pw = panel_kanan.x + g(20), panel_kanan.w - g(40)
        kotak_ktm = pygame.Rect(px, panel_kanan.y + g(150), pw, panel_kanan.h - g(330))
        kolom.rect = pygame.Rect(px, kotak_ktm.bottom + g(14), pw, g(40))
        lebar_btn = (pw - g(24)) // 3
        y_btn = kolom.rect.bottom + g(12)
        btn_a = pygame.Rect(px, y_btn, lebar_btn, g(44))
        btn_b = pygame.Rect(btn_a.right + g(12), y_btn, lebar_btn, g(44))
        btn_c = pygame.Rect(btn_b.right + g(12), y_btn, lebar_btn, g(44))

        sengketa = bool(terpilih and terpilih["sengketa"])
        bisa_tinjau = bool(terpilih and terpilih["status"] == STATUS_PENDING and not sengketa)

        klik = None
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                _keluar_program()
            kolom.handle_event(event)
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                klik = event.pos
            if event.type == pygame.MOUSEWHEEL and panel_kiri.collidepoint(mouse):
                scroll -= event.y
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE and not kolom.active:
                return "LOGOUT"

        try:
            if klik:
                if btn_keluar.collidepoint(klik):
                    return "LOGOUT"
                for rect, kode, _ in tab_rects:
                    if rect.collidepoint(klik) and kode != tab:
                        tab, scroll, pesan = kode, 0, ""
                        muat_ulang()
                for i, item in enumerate(daftar[scroll:scroll + muat_per_hal]):
                    r = pygame.Rect(panel_kiri.x + g(8), panel_kiri.y + g(8) + i * (tinggi_item + g(6)),
                                    panel_kiri.w - g(16), tinggi_item)
                    if r.collidepoint(klik):
                        pesan = ""
                        muat_ulang(item["nim"])
                if terpilih:
                    nim = terpilih["nim"]
                    if not sengketa:
                        if bisa_tinjau and btn_a.collidepoint(klik):
                            aksi(lambda: layanan.setujui(admin.nim, sesi_token, nim),
                                 f"KTM {nim} disetujui (VERIFIED).")
                        elif bisa_tinjau and btn_b.collidepoint(klik):
                            aksi(lambda: layanan.tolak(admin.nim, sesi_token, nim, kolom.text),
                                 f"KTM {nim} ditolak. Mahasiswa dapat mengunggah ulang.")
                        elif btn_c.collidepoint(klik):
                            aksi(lambda: layanan.buka_sengketa(admin.nim, sesi_token, nim, kolom.text),
                                 f"Sengketa NIM {nim} dibuka. Hak lapor/klaim dibekukan.")
                    else:
                        if btn_a.collidepoint(klik):
                            aksi(lambda: layanan.pertahankan_akun(admin.nim, sesi_token, nim, kolom.text),
                                 f"Sengketa selesai: akun {nim} dipertahankan.")
                        elif btn_b.collidepoint(klik):
                            if not konfirmasi_lepas:
                                konfirmasi_lepas = True
                                pesan, warna_pesan = ("Klik 'Lepaskan NIM' sekali lagi untuk konfirmasi. "
                                                      "Akun akan diarsipkan dan NIM bebas didaftarkan."), ORANYE
                            else:
                                aksi(lambda: layanan.lepaskan_nim(admin.nim, sesi_token, nim, kolom.text),
                                     f"NIM {nim} dilepas. Akun lama diarsipkan.")
        except SesiTidakValid:
            return "LOGOUT"

        # ---- Header ----
        layar.fill((234, 240, 248))
        pygame.draw.rect(layar, BIRU_ITB, header)
        logo = buat_logo(font(30 * s, True), PUTIH)
        layar.blit(logo, (g(24), header.centery - logo.get_height() // 2))
        judul = font(18 * s, True).render("Panel Admin - Verifikasi KTM", True, PUTIH)
        layar.blit(judul, (g(40) + logo.get_width(), header.centery - judul.get_height() // 2 - g(8)))
        sub = font(13 * s).render(f"Masuk sebagai {admin.nama} ({admin.nim})", True, TEKS_SUB)
        layar.blit(sub, (g(40) + logo.get_width(), header.centery + g(4)))
        tombol(layar, btn_keluar, "Keluar", MERAH, mouse, s)

        for rect, kode, label in tab_rects:
            aktif = kode == tab
            pygame.draw.rect(layar, BIRU_AKSEN if aktif else PUTIH, rect, border_radius=g(10))
            pygame.draw.rect(layar, BIRU_AKSEN, rect, 2, border_radius=g(10))
            t = font(14 * s, True).render(label, True, PUTIH if aktif else BIRU_AKSEN)
            layar.blit(t, t.get_rect(center=rect.center))

        # ---- Daftar kiri ----
        pygame.draw.rect(layar, PUTIH, panel_kiri, border_radius=g(14))
        if not daftar:
            t = font(14 * s).render("Tidak ada data.", True, ABU_TEKS)
            layar.blit(t, (panel_kiri.x + g(16), panel_kiri.y + g(16)))
        for i, item in enumerate(daftar[scroll:scroll + muat_per_hal]):
            r = pygame.Rect(panel_kiri.x + g(8), panel_kiri.y + g(8) + i * (tinggi_item + g(6)),
                            panel_kiri.w - g(16), tinggi_item)
            dipilih = terpilih is not None and terpilih["nim"] == item["nim"]
            pygame.draw.rect(layar, (236, 243, 254) if dipilih or r.collidepoint(mouse) else INPUT_BG,
                             r, border_radius=g(10))
            pygame.draw.rect(layar, BIRU_AKSEN if dipilih else ABU_BORDER, r, 2 if dipilih else 1,
                             border_radius=g(10))
            f1, f2 = font(14 * s, True), font(12 * s)
            layar.blit(f1.render(potong_teks(item["nama"], f1, r.w - g(110)), True, HITAM),
                       (r.x + g(12), r.y + g(8)))
            layar.blit(f2.render(f"NIM {item['nim']}", True, ABU_TEKS), (r.x + g(12), r.y + g(32)))
            label_st = "SENGKETA" if item["sengketa"] else item["status"]
            warna_st = MERAH if item["sengketa"] else WARNA_STATUS[item["status"]]
            t_st = font(11 * s, True).render(label_st, True, warna_st)
            layar.blit(t_st, (r.right - t_st.get_width() - g(10), r.y + g(10)))

        # ---- Detail kanan ----
        pygame.draw.rect(layar, PUTIH, panel_kanan, border_radius=g(14))
        if terpilih is None:
            t = font(16 * s).render("Pilih mahasiswa di daftar kiri untuk meninjau KTM.", True, ABU_TEKS)
            layar.blit(t, (px, panel_kanan.y + g(24)))
        else:
            y = panel_kanan.y + g(18)
            layar.blit(font(13 * s, True).render("DATA AKUN (bandingkan dengan foto KTM)", True, ABU_TEKS), (px, y))
            y += g(22)
            layar.blit(font(22 * s, True).render(potong_teks(terpilih["nama"], font(22 * s, True), pw),
                                                 True, BIRU_ITB), (px, y))
            y += g(32)
            layar.blit(font(20 * s, True).render(f"NIM {terpilih['nim']}", True, HITAM), (px, y))
            y += g(30)
            f_kecil = font(13 * s)
            detail = f"Email: {terpilih['email'] or '-'}   |   Status: {terpilih['status']}"
            if terpilih["diajukan"]:
                detail += f"   |   Diajukan: {terpilih['diajukan']}"
            layar.blit(f_kecil.render(potong_teks(detail, f_kecil, pw), True, ABU_TEKS), (px, y))
            y += g(20)
            catatan = ""
            if sengketa:
                catatan = f"Sengketa: {terpilih['sengketa']}"
            elif terpilih["alasan_tolak"]:
                catatan = f"Alasan tolak terakhir: {terpilih['alasan_tolak']}"
            if catatan:
                layar.blit(f_kecil.render(potong_teks(catatan, f_kecil, pw), True, MERAH), (px, y))

            pygame.draw.rect(layar, INPUT_BG, kotak_ktm, border_radius=g(12))
            pygame.draw.rect(layar, ABU_BORDER, kotak_ktm, 2, border_radius=g(12))
            if gambar_ktm is not None:
                gambar_fit(layar, gambar_ktm, kotak_ktm.inflate(-g(12), -g(12)))
            else:
                t = font(14 * s).render("Belum ada foto KTM.", True, ABU_TEKS)
                layar.blit(t, t.get_rect(center=kotak_ktm.center))

            kolom.draw(layar, s)
            if not sengketa:
                tombol(layar, btn_a, "Setujui", HIJAU, mouse, s, aktif=bisa_tinjau)
                tombol(layar, btn_b, "Tolak", MERAH, mouse, s, aktif=bisa_tinjau)
                tombol(layar, btn_c, "Buka Sengketa NIM", ORANYE, mouse, s, garis=True)
            else:
                tombol(layar, btn_a, "Pertahankan Akun", HIJAU, mouse, s)
                tombol(layar, btn_b, "Konfirmasi Lepas" if konfirmasi_lepas else "Lepaskan NIM",
                       MERAH, mouse, s)

            if pesan:
                tulis_baris(layar, pesan, font(14 * s), warna_pesan, px, btn_a.bottom + g(10), pw, 2)

        if terpilih is None and pesan:
            tulis_baris(layar, pesan, font(14 * s), warna_pesan, px, panel_kanan.y + g(60), pw, 2)

        pygame.display.flip()
        CLOCK.tick(60)

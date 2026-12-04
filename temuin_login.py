import math
import os
import queue
import sys
import threading
import time
from types import SimpleNamespace

import pygame
from PIL import Image

from temuin_auth import (
    PESAN_OTP_UMUM,
    PESAN_PEMULIHAN,
    EmailBelumTerverifikasi,
    KesalahanAuth,
    LayananAuth,
    PemulihanTidakTersedia,
    SesiTidakValid,
    ValidasiGagal,
)
from temuin_email import (
    EmailGagalTerkirim,
    EmailTidakTerkonfigurasi,
    KesalahanEmail,
    konfigurasi_smtp_lengkap,
)
from temuin_otp import (
    TUJUAN_VERIFIKASI_EMAIL,
    BatasKirimTercapai,
    CooldownAktif,
    KesalahanOTP,
    PenyimpananOTP,
)
from temuin_validation import MIN_PASSWORD, normalisasi_email

pygame.init()
pygame.display.set_caption("TemuIn - Login Menu")
pygame.key.set_repeat(400, 35)
CLOCK = pygame.time.Clock()

# ----------------------------------------------------------------------------
# PENGATURAN
# ----------------------------------------------------------------------------
UKURAN_JENDELA = (1280, 760)
UKURAN_MINIMUM = (960, 620)

GRADASI_ALPHA_MAKS = 230
GRADASI_MULAI = 0.25

KANDIDAT_GAMBAR = ["gambar_itb.jpg", "gambar_itb.png", "itb.jpg", "itb.png"]

# Palet warna tema utama (dipakai juga oleh temuin_main.py)
BIRU_ITB = (22, 20, 84)         # #161454
BIRU_AKSEN = (30, 96, 180)
BIRU_HOVER = (45, 118, 212)
BIRU_TEKAN = (24, 80, 154)
BIRU_MUDA = (90, 165, 255)
PUTIH = (255, 255, 255)
HITAM = (20, 24, 32)
ABU_TEKS = (120, 128, 142)
ABU_BORDER = (210, 216, 226)
INPUT_BG = (248, 250, 253)
HIJAU = (28, 145, 82)
MERAH = (210, 55, 65)
TEKS_UTAMA = (236, 241, 251)
TEKS_SUB = (176, 212, 255)
BAYANGAN_TEKS = (6, 8, 36)

JUDUL = "WELCOME"
SUBJUDUL = "Sistem Lost & Found ITB Jatinangor"
DESKRIPSI = ("Platform pencarian dan pelaporan barang hilang "
             "di lingkungan kampus Institut Teknologi Bandung.")
INSTRUKSI = "Silakan masuk atau daftar akun untuk melanjutkan."

NAMA_FONT = "segoeui,arial,helvetica,dejavusans,freesans"
PIN_MARGIN = 2

FOLDER_APP = os.path.dirname(os.path.abspath(__file__))
FILE_AKUN = os.path.join(FOLDER_APP, "akun.json")
FILE_OTP = os.path.join(FOLDER_APP, "runtime", "otp.json")
FILE_SECURITY = os.path.join(FOLDER_APP, "runtime", "security_state.json")

_LAYANAN_AUTH = None
_LAYANAN_KTM = None


def layanan_auth() -> LayananAuth:
    """Membuat layanan autentikasi sekali saja (lazy)."""
    global _LAYANAN_AUTH
    if _LAYANAN_AUTH is None:
        _LAYANAN_AUTH = LayananAuth(
            FILE_AKUN,
            PenyimpananOTP(FILE_OTP),
            path_security=FILE_SECURITY,
        )
    return _LAYANAN_AUTH


def layanan_ktm():
    """Layanan KTM berbagi data akun dan sesi dengan layanan_auth()."""
    global _LAYANAN_KTM
    if _LAYANAN_KTM is None:
        from temuin_ktm import LayananKTM

        _LAYANAN_KTM = LayananKTM(layanan_auth())
    return _LAYANAN_KTM


_LAYANAN_KLAIM = None


def layanan_klaim():
    """Layanan klaim & transaksi (Phase 4), berbagi akun/sesi dengan layanan_auth()."""
    global _LAYANAN_KLAIM
    if _LAYANAN_KLAIM is None:
        from temuin_klaim import LayananKlaim

        _LAYANAN_KLAIM = LayananKlaim(layanan_auth(), layanan_ktm())
    return _LAYANAN_KLAIM


def _email_siap() -> bool:
    return konfigurasi_smtp_lengkap()


# ----------------------------------------------------------------------------
# FONT & TEKS
# ----------------------------------------------------------------------------
_cache_font = {}


def font(ukuran, bold=False):
    kunci = (max(8, int(ukuran)), bold)
    if kunci not in _cache_font:
        _cache_font[kunci] = pygame.font.SysFont(NAMA_FONT, kunci[0], bold=bold)
    return _cache_font[kunci]


def bungkus_teks(teks, fnt, lebar_maks):
    baris, sekarang = [], ""
    for kata in teks.split():
        uji = kata if not sekarang else sekarang + " " + kata
        if not sekarang or fnt.size(uji)[0] <= lebar_maks:
            sekarang = uji
        else:
            baris.append(sekarang)
            sekarang = kata
    if sekarang:
        baris.append(sekarang)
    return baris


def potong_teks(teks, fnt, lebar_maks):
    if fnt.size(teks)[0] <= lebar_maks:
        return teks
    while len(teks) > 1 and fnt.size(teks + "...")[0] > lebar_maks:
        teks = teks[:-1]
    return teks + "..."


def teks_bayangan(surface, teks, fnt, warna, pos, offset=2, alpha=120):
    bayang = fnt.render(teks, True, BAYANGAN_TEKS)
    bayang.set_alpha(alpha)
    surface.blit(bayang, (pos[0] + offset, pos[1] + offset))
    surface.blit(fnt.render(teks, True, warna), pos)


# ----------------------------------------------------------------------------
# LOGO TEMUIN (huruf "I" diganti ikon pin lokasi)
# ----------------------------------------------------------------------------
def buat_pin(tinggi, warna):
    k = 4
    r = tinggi * k / 3
    m = PIN_MARGIN * k
    lebar_s, tinggi_s = int(2 * r + 2 * m), int(3 * r + 2 * m)
    s = pygame.Surface((lebar_s, tinggi_s), pygame.SRCALPHA)
    cx, cy = lebar_s / 2, m + r
    pygame.draw.circle(s, warna, (cx, cy), r)
    pygame.draw.polygon(
        s, warna,
        [(cx - r * 0.866, cy + r * 0.5), (cx + r * 0.866, cy + r * 0.5), (cx, cy + 2 * r)],
    )
    pygame.draw.circle(s, (0, 0, 0, 0), (cx, cy), r * 0.42)
    return pygame.transform.smoothscale(s, (max(1, lebar_s // k), max(1, tinggi_s // k)))


def buat_logo(fnt, warna):
    kiri = fnt.render("Temu", True, warna)
    kanan = fnt.render("n", True, warna)
    kotak_t = fnt.render("T", True, warna).get_bounding_rect()
    pin = buat_pin(int(kotak_t.height * 1.1), warna)
    jarak = max(2, int(fnt.get_height() * 0.05))

    lebar = kiri.get_width() + jarak + pin.get_width() + jarak + kanan.get_width()
    kanvas = pygame.Surface((lebar, fnt.get_height()), pygame.SRCALPHA)
    kanvas.blit(kiri, (0, 0))

    px = kiri.get_width() + jarak
    py = kotak_t.bottom - (pin.get_height() - PIN_MARGIN)
    kanvas.blit(pin, (px, py))
    kanvas.blit(kanan, (px + pin.get_width() + jarak, 0))
    return kanvas


# ----------------------------------------------------------------------------
# LATAR BELAKANG & BAYANGAN
# ----------------------------------------------------------------------------

def muat_foto():
    folder = os.path.dirname(os.path.abspath(__file__))

    for nama in KANDIDAT_GAMBAR:
        for dasar in (folder, os.getcwd()):
            path = os.path.join(dasar, nama)

            if os.path.isfile(path):
                try:
                    with Image.open(path) as image:
                        image = image.convert("RGBA")

                        foto = pygame.image.frombytes(
                            image.tobytes(),
                            image.size,
                            "RGBA"
                        )

                    return foto.convert()

                except Exception as e:
                    print(f"Gagal memuat foto {path}: {e}")
                    continue

    return None



def buat_gradasi(lebar, tinggi):
    garis = pygame.Surface((lebar, 1), pygame.SRCALPHA)
    for x in range(lebar):
        t = x / max(1, lebar - 1)
        u = min(1.0, max(0.0, (t - GRADASI_MULAI) / (1.0 - GRADASI_MULAI)))
        halus = u * u * (3 - 2 * u)
        garis.set_at((x, 0), (*BIRU_ITB, int(GRADASI_ALPHA_MAKS * (1 - halus))))
    return pygame.transform.scale(garis, (lebar, tinggi))


def buat_latar(lebar, tinggi, foto):
    kanvas = pygame.Surface((lebar, tinggi))
    if foto is not None:
        fw, fh = foto.get_size()
        skala = max(lebar / fw, tinggi / fh)
        nw, nh = int(fw * skala) + 1, int(fh * skala) + 1
        hasil = pygame.transform.smoothscale(foto, (nw, nh))
        kanvas.blit(hasil, (-int((nw - lebar) * 0.5), -int((nh - tinggi) * 0.6)))
    else:
        for y in range(tinggi):
            t = y / tinggi
            pygame.draw.line(kanvas, (int(88 + 120 * t), int(150 + 80 * t), int(220 + 20 * t)),
                             (0, y), (lebar, y))
        batas = int(tinggi * 0.78)
        pygame.draw.rect(kanvas, (68, 130, 74), (0, batas, lebar, tinggi - batas))
    kanvas.blit(buat_gradasi(lebar, tinggi), (0, 0))
    return kanvas


def bayangan_lembut(lebar, tinggi, radius, blur=30, alpha=95):
    tepi = blur * 2
    lapis = pygame.Surface((lebar + tepi * 2, tinggi + tepi * 2), pygame.SRCALPHA)
    pygame.draw.rect(lapis, (8, 10, 40, alpha), (tepi, tepi, lebar, tinggi), border_radius=radius)
    kecil = pygame.transform.smoothscale(
        lapis, (max(1, lapis.get_width() // 10), max(1, lapis.get_height() // 10)))
    return pygame.transform.smoothscale(kecil, lapis.get_size()), tepi


# ----------------------------------------------------------------------------
# INPUT BOX
# ----------------------------------------------------------------------------
class InputBox:
    def __init__(self, label, placeholder, rahasia=False):
        self.label = label
        self.placeholder = placeholder
        self.rahasia = rahasia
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
                if event.unicode and event.unicode.isprintable() and len(self.text) < 60:
                    self.text += event.unicode

    def draw(self, surface, s):
        radius = int(11 * s)
        pygame.draw.rect(surface, PUTIH if self.active else INPUT_BG, self.rect, border_radius=radius)
        pygame.draw.rect(surface, BIRU_AKSEN if self.active else ABU_BORDER,
                         self.rect, 2, border_radius=radius)

        fnt = font(19 * s)
        pad = int(16 * s)
        area_w = self.rect.w - 2 * pad
        isi = "•" * len(self.text) if self.rahasia else self.text
        tampil = isi if isi else self.placeholder
        teks = fnt.render(tampil, True, HITAM if isi else ABU_TEKS)
        y = self.rect.centery - teks.get_height() // 2

        if teks.get_width() > area_w:
            potongan = pygame.Rect(teks.get_width() - area_w, 0, area_w, teks.get_height())
            surface.blit(teks, (self.rect.x + pad, y), area=potongan)
            ujung = self.rect.x + pad + area_w
        else:
            surface.blit(teks, (self.rect.x + pad, y))
            ujung = self.rect.x + pad + (teks.get_width() if isi else 0)

        if self.active and (pygame.time.get_ticks() // 500) % 2 == 0:
            inset = self.rect.h // 4
            pygame.draw.line(surface, HITAM, (ujung + 2, self.rect.y + inset),
                             (ujung + 2, self.rect.bottom - inset), 2)


# ----------------------------------------------------------------------------
# TATA LETAK LOGIN, REGISTER & LUPA PASSWORD
# ----------------------------------------------------------------------------
def susun(lebar, tinggi, layar_penuh, foto, halaman, inputs):
    s = max(0.8, min(1.6, lebar / 1280, tinggi / 760))
    g = lambda v: int(v * s)
    masuk = halaman == "login"
    rapat = not masuk  # register & lupa password punya lebih banyak kolom

    statis = buat_latar(lebar, tinggi, foto)
    margin_x = int(lebar * 0.07)

    f_judul = font(38 * s, True)
    f_sub = font(16 * s)
    f_label = font(15 * s, True)
    f_btn = font(19 * s, True)
    f_status = font(15 * s)

    kartu_w = int(max(360, min(470 * s, lebar * 0.36)))
    pad = g(28 if rapat else 40)
    t_input = g(42 if rapat else 52)
    t_btn = g(46 if rapat else 54)
    gap_label = g(2 if rapat else 8)
    gap_kolom = g(8 if rapat else 22)

    y = pad
    y_judul = y
    y += f_judul.get_linesize() + g(4)
    y_sub = y
    y += f_sub.get_linesize() + g(12 if rapat else 30)
    posisi = []
    for _ in inputs:
        y_label = y
        y += f_label.get_linesize() + gap_label
        posisi.append((y_label, y))
        y += t_input + gap_kolom
    y += g(0 if rapat else 8)
    y_lupa = y - g(14)  # tepat di bawah kolom password
    if masuk:
        y += f_status.get_linesize()
    ada_resend = halaman in ("otp_register", "otp_lupa", "verifikasi_email")
    y_resend = None
    if ada_resend:
        y_resend = y
        y += f_status.get_linesize() + g(8)
    y_btn = y
    y += t_btn + g(10)
    y_link = y
    y += f_status.get_linesize() + g(6)
    y_status = y
    y += f_status.get_linesize() * 3 + pad
    kartu_h = y

    kartu_x = lebar - margin_x - kartu_w
    kartu_y = (tinggi - kartu_h) // 2
    kartu = pygame.Rect(kartu_x, kartu_y, kartu_w, kartu_h)
    radius = g(22)

    bayang, tepi = bayangan_lembut(kartu_w, kartu_h, radius)
    statis.blit(bayang, (kartu_x - tepi, kartu_y - tepi + g(10)))
    pygame.draw.rect(statis, PUTIH, kartu, border_radius=radius)

    x_dalam = kartu_x + pad
    lebar_dalam = kartu_w - 2 * pad
    judul_kartu, sub_kartu = {
        "login": ("Sign in", "Masuk dengan NIM dan password Anda"),
        "register": ("Register", "Buat akun baru dengan email terverifikasi"),
        "lupa": ("Lupa Password", "Kode dikirim ke email terverifikasi"),
        "otp_register": ("Verifikasi Email", "Masukkan kode 6 digit dari email"),
        "otp_lupa": ("Reset Password", "Masukkan kode dan password baru"),
        "verifikasi_email": ("Verifikasi Email", "Lengkapi email akun Anda"),
    }[halaman]
    statis.blit(f_judul.render(judul_kartu, True, BIRU_ITB), (x_dalam, kartu_y + y_judul))
    statis.blit(f_sub.render(sub_kartu, True, ABU_TEKS), (x_dalam, kartu_y + y_sub))

    for box, (y_label, y_input) in zip(inputs, posisi):
        statis.blit(f_label.render(box.label, True, HITAM), (x_dalam, kartu_y + y_label))
        box.rect = pygame.Rect(x_dalam, kartu_y + y_input, lebar_dalam, t_input)
    btn = pygame.Rect(x_dalam, kartu_y + y_btn, lebar_dalam, t_btn)

    # Tulisan pindah halaman: bagian biru bisa diklik
    tanya, ajakan = {
        "login": ("Belum punya akun? ", "Silakan register!"),
        "register": ("Sudah punya akun? ", "Masuk di sini"),
        "lupa": ("Sudah ingat? ", "Masuk di sini"),
        "otp_register": ("Sudah verifikasi? ", "Masuk di sini"),
        "otp_lupa": ("Sudah ingat? ", "Masuk di sini"),
        "verifikasi_email": ("Ingin keluar? ", "Batalkan dan masuk"),
    }[halaman]
    lebar_tanya = f_status.size(tanya)[0]
    lebar_ajakan, tinggi_ajakan = f_status.size(ajakan)
    x_tanya = kartu.centerx - (lebar_tanya + lebar_ajakan) // 2
    statis.blit(f_status.render(tanya, True, ABU_TEKS), (x_tanya, kartu_y + y_link))
    link = pygame.Rect(x_tanya + lebar_tanya, kartu_y + y_link, lebar_ajakan, tinggi_ajakan)

    link_lupa = pygame.Rect((0, 0), f_status.size("Lupa password?"))
    link_lupa.topright = (x_dalam + lebar_dalam, kartu_y + y_lupa)
    if not masuk:
        link_lupa.size = (0, 0)  # tidak bisa diklik di halaman lain

    link_resend = pygame.Rect((0, 0), (0, 0))
    if ada_resend:
        link_resend = pygame.Rect(
            x_dalam, kartu_y + y_resend, lebar_dalam, f_status.get_linesize()
        )

    # Sisi kiri
    teks_x = margin_x
    teks_w = min(g(600), kartu_x - teks_x - g(48))

    f_logo = font(58 * s, True)
    f_welcome = font(88 * s, True)
    f_subjudul = font(22 * s, True)
    f_isi = font(19 * s)
    lh_sub = int(f_subjudul.get_linesize() * 1.25)
    lh_isi = int(f_isi.get_linesize() * 1.3)
    indent = g(18)

    baris_sub = bungkus_teks(SUBJUDUL, f_subjudul, teks_w)
    baris_isi = bungkus_teks(DESKRIPSI, f_isi, teks_w)
    baris_inst = bungkus_teks(INSTRUKSI, f_isi, teks_w - indent)

    h_logo = f_logo.get_height()
    h_welcome = int(f_welcome.get_height() * 0.95)
    tinggi_aksen = max(4, g(5))
    total = (h_logo + g(30) + h_welcome + g(8) + tinggi_aksen + g(24)
             + len(baris_sub) * lh_sub + g(20)
             + len(baris_isi) * lh_isi + g(22)
             + len(baris_inst) * lh_isi)
    y = max(int(tinggi * 0.08), (tinggi - total) // 2)

    logo_putih = buat_logo(f_logo, PUTIH)
    logo_gelap = buat_logo(f_logo, BAYANGAN_TEKS)
    logo_gelap.set_alpha(120)
    statis.blit(logo_gelap, (teks_x + 2, y + 2))
    statis.blit(logo_putih, (teks_x, y))
    y += h_logo + g(30)

    teks_bayangan(statis, JUDUL, f_welcome, PUTIH, (teks_x, y), offset=3)
    y += h_welcome + g(8)

    pygame.draw.rect(statis, BIRU_MUDA, (teks_x, y, g(84), tinggi_aksen), border_radius=g(3))
    y += tinggi_aksen + g(24)

    for baris in baris_sub:
        teks_bayangan(statis, baris, f_subjudul, TEKS_SUB, (teks_x, y))
        y += lh_sub
    y += g(20)

    for baris in baris_isi:
        teks_bayangan(statis, baris, f_isi, TEKS_UTAMA, (teks_x, y))
        y += lh_isi
    y += g(22)

    tinggi_inst = len(baris_inst) * lh_isi
    pygame.draw.rect(statis, BIRU_MUDA, (teks_x, y + 2, max(3, g(4)), tinggi_inst - 4),
                     border_radius=g(2))
    for baris in baris_inst:
        teks_bayangan(statis, baris, f_isi, PUTIH, (teks_x + indent, y))
        y += lh_isi

    f_hint = font(14 * s)
    hint = ("Tekan F11 atau Esc untuk keluar dari layar penuh" if layar_penuh
            else "Tekan F11 untuk layar penuh")
    teks_bayangan(statis, hint, f_hint, (205, 218, 240),
                  (teks_x, tinggi - g(28) - f_hint.get_height()), offset=1)

    return SimpleNamespace(
        s=s, statis=statis, btn=btn, f_btn=f_btn, f_status=f_status,
        link=link, ajakan=ajakan, link_lupa=link_lupa, link_resend=link_resend,
        status_pos=(x_dalam, kartu_y + y_status), status_w=lebar_dalam,
    )


# ----------------------------------------------------------------------------
# PROGRAM LOGIN
# ----------------------------------------------------------------------------

def main():
    layar = pygame.display.set_mode(UKURAN_JENDELA, pygame.RESIZABLE)
    foto = muat_foto()

    login_nim = InputBox("NIM", "Masukkan NIM (cth: 19626166)")
    login_pw = InputBox("Password", "Masukkan password", rahasia=True)
    reg_nama = InputBox("Nama Lengkap", "Masukkan nama lengkap")
    reg_nim = InputBox("NIM", "Masukkan NIM (cth: 19626166)")
    reg_email = InputBox("Email", "nama@contoh.com")
    reg_kontak = InputBox("Kontak", "No. HP / WhatsApp (cth: 0812...)")
    reg_pw = InputBox("Password", f"Minimal {MIN_PASSWORD} karakter", rahasia=True)
    reg_konfirmasi = InputBox("Konfirmasi Password", "Ulangi password", rahasia=True)
    lupa_nim = InputBox("NIM", "Masukkan NIM terdaftar")
    otp_reg_kode = InputBox("Kode OTP", "6 digit dari email")
    otp_lupa_kode = InputBox("Kode OTP", "6 digit dari email")
    lupa_pw = InputBox("Password Baru", f"Minimal {MIN_PASSWORD} karakter", rahasia=True)
    lupa_konfirmasi = InputBox("Konfirmasi Password", "Ulangi password baru", rahasia=True)
    ver_email = InputBox("Email", "nama@contoh.com")
    ver_kode = InputBox("Kode OTP", "6 digit dari email")

    form = {
        "login": [login_nim, login_pw],
        "register": [reg_nama, reg_nim, reg_email, reg_kontak, reg_pw, reg_konfirmasi],
        "lupa": [lupa_nim],
        "otp_register": [otp_reg_kode],
        "otp_lupa": [otp_lupa_kode, lupa_pw, lupa_konfirmasi],
        "verifikasi_email": [ver_email, ver_kode],
    }

    halaman = "login"
    login_nim.active = True
    layar_penuh = False
    ukuran_jendela = UKURAN_JENDELA
    kunci_tata = None
    tata = None
    status = {"teks": "", "warna": BIRU_AKSEN}
    antrean = queue.Queue()
    sesi = {
        "nim": "",
        "nama": "",
        "email": "",
        "token": "",
        "otp_aktif": False,
        "cooldown_sampai": 0.0,
        "sibuk": False,
    }

    JUDUL_HALAMAN = {
        "login": "Login Menu",
        "register": "Register",
        "lupa": "Lupa Password",
        "otp_register": "Verifikasi Email",
        "otp_lupa": "Reset Password",
        "verifikasi_email": "Verifikasi Email",
    }

    def ganti_layar_penuh():
        nonlocal layar_penuh
        layar_penuh = not layar_penuh
        if layar_penuh:
            pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        else:
            pygame.display.set_mode(ukuran_jendela, pygame.RESIZABLE)

    def pindah(tujuan, pesan="", warna=BIRU_AKSEN):
        nonlocal halaman, kunci_tata
        halaman = tujuan
        if tujuan in ("login", "register", "lupa", "otp_register", "otp_lupa"):
            # Token hanya diperlukan pada layar verifikasi email akun lama.
            sesi["token"] = ""
        for daftar_box in form.values():
            for box in daftar_box:
                box.text = ""
                box.active = False
        form[tujuan][0].active = True
        status["teks"], status["warna"] = pesan, warna
        kunci_tata = None
        pygame.display.set_caption("TemuIn - " + JUDUL_HALAMAN[tujuan])

    def tampilkan_error(pesan):
        status["teks"], status["warna"] = pesan, MERAH

    def pesan_kesalahan(error):
        if isinstance(error, EmailTidakTerkonfigurasi):
            return str(error)
        if isinstance(error, EmailGagalTerkirim):
            return str(error)
        if isinstance(error, (KesalahanAuth, KesalahanOTP, KesalahanEmail)):
            return str(error)
        return "Terjadi kesalahan. Silakan coba lagi."

    def sisa_cooldown():
        return max(0, int(math.ceil(sesi["cooldown_sampai"] - time.monotonic())))

    def tandai_terkirim():
        sesi["otp_aktif"] = True
        sesi["cooldown_sampai"] = time.monotonic() + 60

    def jalankan_latar(kerja, sukses, gagal):
        if sesi["sibuk"]:
            return
        sesi["sibuk"] = True
        status["teks"], status["warna"] = "Memproses, mohon tunggu...", BIRU_AKSEN

        def target():
            try:
                hasil = kerja()
            except Exception as error:  # dilaporkan ke thread utama
                antrean.put((gagal, error))
            else:
                antrean.put((sukses, hasil))

        threading.Thread(target=target, daemon=True).start()

    def buka_aplikasi(akun):
        from temuin_ktm_ui import jalankan_panel_admin, jalankan_unggah_ktm

        token = sesi["token"]
        if akun.role == "admin":
            # Admin dibuat lewat bootstrap lokal; tidak melalui alur email/KTM.
            jalankan_panel_admin(layar, layanan_ktm(), akun, token)
            sesi["token"] = ""
            pindah("login", "Anda telah keluar dari panel admin.")
            return

        try:
            layanan_auth().pastikan_akses_utama(akun)
        except EmailBelumTerverifikasi:
            sesi["nim"], sesi["email"] = akun.nim, akun.email
            sesi["otp_aktif"] = False
            pindah(
                "verifikasi_email",
                "Verifikasi email diperlukan sebelum membuka menu utama.",
                MERAH,
            )
            ver_email.text = akun.email
            return

        sesi["nama"], sesi["nim"] = akun.nama, akun.nim
        from temuin_ktm import perlu_unggah_ktm

        try:
            data_ktm = layanan_ktm().info_ktm(akun.nim)
        except (KesalahanAuth, OSError):
            pindah("login", "Data akun tidak bisa dibaca. Silakan masuk kembali.", MERAH)
            return
        if data_ktm["sengketa"] or perlu_unggah_ktm(
            {"role": akun.role, "verification_status": data_ktm["status"]}
        ):
            # KTM wajib diajukan setelah email terverifikasi.
            if jalankan_unggah_ktm(layar, layanan_ktm(), akun, token) != "LANJUT":
                sesi["token"] = ""
                pindah("login", "Anda telah keluar dari sesi.")
                return

        from temuin_main import jalankan_main_menu

        hasil = jalankan_main_menu(
            layar, akun.nama, akun.nim, layar_penuh, sesi_token=token
        )
        if hasil == "LOGOUT":
            sesi["token"] = ""
            pindah("login", "Anda telah keluar dari sesi.")

    def proses_login():
        nim, password = login_nim.text.strip(), login_pw.text
        sesi["token"] = ""
        if not (nim and password):
            tampilkan_error("Harap isi NIM dan password terlebih dahulu.")
            return
        try:
            akun = layanan_auth().masuk(nim, password)
        except KesalahanAuth as error:
            tampilkan_error(str(error))
            return
        except OSError:
            tampilkan_error("Data akun/keamanan tidak bisa dibaca atau disimpan.")
            return

        login_pw.text = ""
        sesi["nim"], sesi["nama"] = akun.nim, akun.nama
        sesi["token"] = akun.sesi_token
        if akun.role != "admin" and layanan_auth().perlu_verifikasi_email(akun):
            sesi["email"] = akun.email
            sesi["otp_aktif"] = False
            pindah(
                "verifikasi_email",
                "Masuk berhasil. Verifikasi email untuk melanjutkan.",
                BIRU_AKSEN,
            )
            ver_email.text = akun.email
            return
        buka_aplikasi(akun)

    def proses_register():
        if sesi["sibuk"]:
            return
        if not _email_siap():
            tampilkan_error(
                "Layanan email belum dikonfigurasi. Hubungi pengelola sistem."
            )
            return

        nama = reg_nama.text.strip()
        nim = reg_nim.text.strip()
        email = reg_email.text.strip()
        kontak = reg_kontak.text.strip()
        password, konfirmasi = reg_pw.text, reg_konfirmasi.text
        sesi["nim"], sesi["email"] = nim, normalisasi_email(email)

        def sukses(akun):
            sesi["nama"] = akun.nama
            sesi["email"] = akun.email
            tandai_terkirim()
            pindah(
                "otp_register",
                f"Kode dikirim ke {akun.email}. Berlaku 5 menit.",
                HIJAU,
            )

        def gagal(error):
            if isinstance(error, EmailGagalTerkirim):
                # Pendaftaran sementara sudah tersimpan, akun permanen belum.
                tandai_terkirim()
                pindah(
                    "otp_register",
                    "Pendaftaran tersimpan sementara, tetapi email gagal "
                    "dikirim. Klik Kirim ulang kode.",
                    MERAH,
                )
            elif isinstance(error, (CooldownAktif, BatasKirimTercapai)):
                # Pendaftaran sementara sudah tersimpan; kode belum terkirim.
                tandai_terkirim()
                pindah("otp_register", pesan_kesalahan(error), MERAH)
            else:
                tampilkan_error(pesan_kesalahan(error))

        jalankan_latar(
            lambda: layanan_auth().daftar_akun(
                nama, nim, email, kontak, password, konfirmasi
            ),
            sukses,
            gagal,
        )

    def proses_otp_register():
        if sesi["sibuk"]:
            return
        kode = otp_reg_kode.text.strip()
        if not kode:
            tampilkan_error("Masukkan kode OTP dari email.")
            return
        try:
            layanan_auth().verifikasi_registrasi(sesi["nim"], kode)
        except (KesalahanOTP, KesalahanAuth) as error:
            tampilkan_error(pesan_kesalahan(error))
            return
        except OSError:
            tampilkan_error("Data verifikasi tidak bisa disimpan.")
            return
        nim = sesi["nim"]
        pindah("login", "Email berhasil diverifikasi. Silakan masuk.", HIJAU)
        login_nim.text = nim
        login_nim.active, login_pw.active = False, True

    def proses_lupa():
        if sesi["sibuk"]:
            return
        if not _email_siap():
            tampilkan_error(
                "Layanan email belum dikonfigurasi. Hubungi pengelola sistem."
            )
            return
        nim = lupa_nim.text.strip()
        if not nim:
            tampilkan_error("Masukkan NIM terdaftar.")
            return
        sesi["nim"] = nim

        def selesai(_hasil):
            tandai_terkirim()
            pindah("otp_lupa", PESAN_PEMULIHAN, BIRU_AKSEN)

        def gagal(_error):
            # Respons tetap generik agar tidak membocorkan keberadaan akun.
            tandai_terkirim()
            pindah("otp_lupa", PESAN_PEMULIHAN, BIRU_AKSEN)

        jalankan_latar(lambda: layanan_auth().minta_pemulihan(nim), selesai, gagal)

    def proses_otp_lupa():
        if sesi["sibuk"]:
            return
        kode = otp_lupa_kode.text.strip()
        if not kode:
            tampilkan_error("Masukkan kode OTP dari email.")
            return
        try:
            akun = layanan_auth().reset_password(
                sesi["nim"], kode, lupa_pw.text, lupa_konfirmasi.text
            )
        except ValidasiGagal as error:
            tampilkan_error(str(error))
            return
        except (KesalahanOTP, PemulihanTidakTersedia, KesalahanAuth):
            tampilkan_error(PESAN_OTP_UMUM)
            return
        except OSError:
            tampilkan_error("Data password tidak bisa disimpan.")
            return

        nim = akun.nim
        pindah("login", "Password berhasil diubah. Silakan masuk.", HIJAU)
        login_nim.text = nim
        login_nim.active, login_pw.active = False, True

    def proses_verifikasi_email():
        if sesi["sibuk"]:
            return
        nim = sesi["nim"]
        token = sesi["token"]
        if not token:
            pindah(
                "login",
                "Sesi login berakhir. Silakan masuk kembali.",
                MERAH,
            )
            return
        if not sesi["otp_aktif"]:
            if not _email_siap():
                tampilkan_error(
                    "Layanan email belum dikonfigurasi. "
                    "Hubungi pengelola sistem."
                )
                return
            email = ver_email.text.strip()
            sesi["email"] = normalisasi_email(email)

            def sukses(_hasil):
                tandai_terkirim()
                status["teks"], status["warna"] = (
                    f"Kode dikirim ke {sesi['email']}. Berlaku 5 menit.",
                    HIJAU,
                )

            def gagal(error):
                if isinstance(error, SesiTidakValid):
                    pindah("login", str(error), MERAH)
                else:
                    tampilkan_error(pesan_kesalahan(error))

            jalankan_latar(
                lambda: layanan_auth().kirim_otp_verifikasi_email(
                    nim, email, token
                ),
                sukses,
                gagal,
            )
            return

        if normalisasi_email(ver_email.text) != sesi["email"]:
            sesi["otp_aktif"] = False
            tampilkan_error("Email berubah. Klik Kirim Kode untuk kode baru.")
            return

        kode = ver_kode.text.strip()
        if not kode:
            tampilkan_error("Masukkan kode OTP dari email.")
            return
        try:
            akun = layanan_auth().verifikasi_email(
                nim, kode, token, TUJUAN_VERIFIKASI_EMAIL
            )
        except SesiTidakValid as error:
            pindah("login", str(error), MERAH)
            return
        except (KesalahanOTP, KesalahanAuth) as error:
            tampilkan_error(pesan_kesalahan(error))
            return
        except OSError:
            tampilkan_error("Data verifikasi tidak bisa disimpan.")
            return
        buka_aplikasi(akun)

    def kirim_ulang():
        if sesi["sibuk"]:
            return
        sisa = sisa_cooldown()
        if sisa:
            tampilkan_error(f"Tunggu {sisa} detik sebelum mengirim ulang.")
            return
        if not _email_siap():
            tampilkan_error(
                "Layanan email belum dikonfigurasi. Hubungi pengelola sistem."
            )
            return

        if halaman == "otp_register":
            kerja = lambda: layanan_auth().kirim_ulang_registrasi(sesi["nim"])
            pesan = "Kode baru dikirim ke email terdaftar."
        elif halaman == "otp_lupa":
            kerja = lambda: layanan_auth().minta_pemulihan(sesi["nim"])
            pesan = PESAN_PEMULIHAN
        else:
            if not sesi["otp_aktif"]:
                proses_verifikasi_email()
                return
            token = sesi["token"]
            if not token:
                pindah(
                    "login",
                    "Sesi login berakhir. Silakan masuk kembali.",
                    MERAH,
                )
                return
            kerja = lambda: layanan_auth().kirim_ulang_verifikasi_email(
                sesi["nim"], token
            )
            pesan = "Kode baru dikirim ke email terdaftar."

        def sukses(_hasil):
            tandai_terkirim()
            status["teks"], status["warna"] = pesan, HIJAU

        def gagal(error):
            if isinstance(error, SesiTidakValid):
                pindah("login", str(error), MERAH)
                return
            if isinstance(error, CooldownAktif):
                sesi["cooldown_sampai"] = time.monotonic() + error.sisa
            tampilkan_error(pesan_kesalahan(error))

        jalankan_latar(kerja, sukses, gagal)

    def kirim():
        if sesi["sibuk"]:
            return
        aksi = {
            "login": proses_login,
            "register": proses_register,
            "lupa": proses_lupa,
            "otp_register": proses_otp_register,
            "otp_lupa": proses_otp_lupa,
            "verifikasi_email": proses_verifikasi_email,
        }.get(halaman)
        if aksi:
            aksi()

    def proses_antrean():
        try:
            while True:
                penangan, hasil = antrean.get_nowait()
                sesi["sibuk"] = False
                try:
                    penangan(hasil)
                except Exception:
                    tampilkan_error("Terjadi kesalahan. Silakan coba lagi.")
        except queue.Empty:
            pass

    while True:
        layar = pygame.display.get_surface()
        ukuran = layar.get_size()

        proses_antrean()

        if not layar_penuh and (ukuran[0] < UKURAN_MINIMUM[0] or ukuran[1] < UKURAN_MINIMUM[1]):
            ukuran = (max(ukuran[0], UKURAN_MINIMUM[0]), max(ukuran[1], UKURAN_MINIMUM[1]))
            layar = pygame.display.set_mode(ukuran, pygame.RESIZABLE)
        if not layar_penuh:
            ukuran_jendela = ukuran

        if (ukuran, layar_penuh, halaman) != kunci_tata:
            tata = susun(ukuran[0], ukuran[1], layar_penuh, foto, halaman, form[halaman])
            kunci_tata = (ukuran, layar_penuh, halaman)

        mouse_pos = pygame.mouse.get_pos()

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()

            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_F11:
                    ganti_layar_penuh()
                    continue
                if event.key == pygame.K_ESCAPE and layar_penuh:
                    ganti_layar_penuh()
                    continue

            if sesi["sibuk"]:
                continue  # jangan menerima input saat operasi latar berjalan

            inputs = form[halaman]
            for box in inputs:
                box.handle_event(event)

            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_TAB:
                    idx = next((i for i, b in enumerate(inputs) if b.active), -1)
                    for b in inputs:
                        b.active = False
                    inputs[(idx + 1) % len(inputs)].active = True
                elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    kirim()

            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if tata.btn.collidepoint(event.pos):
                    kirim()
                elif tata.link.collidepoint(event.pos):
                    pindah("register" if halaman == "login" else "login")
                elif tata.link_lupa.collidepoint(event.pos):
                    pindah("lupa")
                elif tata.link_resend.collidepoint(event.pos):
                    kirim_ulang()

            if kunci_tata is None:
                break  # halaman berubah, susun ulang dulu

        if kunci_tata is None:
            continue

        layar.blit(tata.statis, (0, 0))
        for box in form[halaman]:
            box.draw(layar, tata.s)

        hover = tata.btn.collidepoint(mouse_pos)
        if hover and pygame.mouse.get_pressed()[0]:
            warna_btn = BIRU_TEKAN
        else:
            warna_btn = BIRU_HOVER if hover else BIRU_AKSEN
        pygame.draw.rect(layar, warna_btn, tata.btn, border_radius=int(12 * tata.s))
        label_btn = {
            "login": "Masuk",
            "register": "Daftar",
            "lupa": "Kirim Kode",
            "otp_register": "Verifikasi",
            "otp_lupa": "Ubah Password",
            "verifikasi_email": "Verifikasi" if sesi["otp_aktif"] else "Kirim Kode",
        }[halaman]
        if sesi["sibuk"]:
            label_btn = "Memproses..."
        teks_btn = tata.f_btn.render(label_btn, True, PUTIH)
        layar.blit(teks_btn, (tata.btn.centerx - teks_btn.get_width() // 2,
                              tata.btn.centery - teks_btn.get_height() // 2))

        warna_link = BIRU_HOVER if tata.link.collidepoint(mouse_pos) else BIRU_AKSEN
        layar.blit(tata.f_status.render(tata.ajakan, True, warna_link), tata.link.topleft)
        pygame.draw.line(layar, warna_link, (tata.link.left, tata.link.bottom - 1),
                         (tata.link.right, tata.link.bottom - 1))

        if halaman == "login":
            warna_lupa = BIRU_HOVER if tata.link_lupa.collidepoint(mouse_pos) else BIRU_AKSEN
            layar.blit(tata.f_status.render("Lupa password?", True, warna_lupa),
                       tata.link_lupa.topleft)

        if tata.link_resend.width:
            sisa = sisa_cooldown()
            label_resend = (
                f"Kirim ulang kode ({sisa}s)" if sisa else "Kirim ulang kode"
            )
            warna_resend = ABU_TEKS if sisa else BIRU_AKSEN
            if tata.link_resend.collidepoint(mouse_pos) and not sisa:
                warna_resend = BIRU_HOVER
            layar.blit(
                tata.f_status.render(label_resend, True, warna_resend),
                tata.link_resend.topleft,
            )
            if not sisa:
                pygame.draw.line(
                    layar,
                    warna_resend,
                    (tata.link_resend.left, tata.link_resend.bottom - 1),
                    (tata.link_resend.left + tata.f_status.size(label_resend)[0],
                     tata.link_resend.bottom - 1),
                )

        if status["teks"]:
            baris = bungkus_teks(status["teks"], tata.f_status, tata.status_w)[:3]
            sx, sy = tata.status_pos
            for i, b in enumerate(baris):
                b = potong_teks(b, tata.f_status, tata.status_w)
                layar.blit(tata.f_status.render(b, True, status["warna"]),
                           (sx, sy + i * tata.f_status.get_linesize()))

        pygame.display.flip()
        CLOCK.tick(60)


if __name__ == "__main__":
    main()

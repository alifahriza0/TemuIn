import os
import sys
from types import SimpleNamespace

import pygame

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
INSTRUKSI = "Silakan masukkan Nama dan NIM untuk melanjutkan."

NAMA_FONT = "segoeui,arial,helvetica,dejavusans,freesans"
PIN_MARGIN = 2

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
                    return pygame.image.load(path).convert()
                except pygame.error:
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
        tampil = self.text if self.text else self.placeholder
        teks = fnt.render(tampil, True, HITAM if self.text else ABU_TEKS)
        y = self.rect.centery - teks.get_height() // 2

        if teks.get_width() > area_w:
            potongan = pygame.Rect(teks.get_width() - area_w, 0, area_w, teks.get_height())
            surface.blit(teks, (self.rect.x + pad, y), area=potongan)
            ujung = self.rect.x + pad + area_w
        else:
            surface.blit(teks, (self.rect.x + pad, y))
            ujung = self.rect.x + pad + (teks.get_width() if self.text else 0)

        if self.active and (pygame.time.get_ticks() // 500) % 2 == 0:
            pygame.draw.line(surface, HITAM, (ujung + 2, self.rect.y + int(12 * s)),
                             (ujung + 2, self.rect.bottom - int(12 * s)), 2)


# ----------------------------------------------------------------------------
# TATA LETAK LOGIN
# ----------------------------------------------------------------------------
def susun(lebar, tinggi, layar_penuh, foto, inp_nama, inp_nim):
    s = max(0.8, min(1.6, lebar / 1280, tinggi / 760))
    g = lambda v: int(v * s)

    statis = buat_latar(lebar, tinggi, foto)
    margin_x = int(lebar * 0.07)

    f_judul = font(38 * s, True)
    f_sub = font(16 * s)
    f_label = font(15 * s, True)
    f_btn = font(19 * s, True)
    f_status = font(15 * s)

    kartu_w = int(max(360, min(470 * s, lebar * 0.36)))
    pad = g(40)
    t_input = g(52)
    t_btn = g(54)

    y = pad
    y_judul = y
    y += f_judul.get_linesize() + g(4)
    y_sub = y
    y += f_sub.get_linesize() + g(30)
    y_label1 = y
    y += f_label.get_linesize() + g(8)
    y_in1 = y
    y += t_input + g(22)
    y_label2 = y
    y += f_label.get_linesize() + g(8)
    y_in2 = y
    y += t_input + g(30)
    y_btn = y
    y += t_btn + g(16)
    y_status = y
    y += f_status.get_linesize() * 2 + pad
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
    statis.blit(f_judul.render("Sign in", True, BIRU_ITB), (x_dalam, kartu_y + y_judul))
    statis.blit(f_sub.render("Gunakan identitas mahasiswa ITB Anda", True, ABU_TEKS),
                (x_dalam, kartu_y + y_sub))
    statis.blit(f_label.render(inp_nama.label, True, HITAM), (x_dalam, kartu_y + y_label1))
    statis.blit(f_label.render(inp_nim.label, True, HITAM), (x_dalam, kartu_y + y_label2))

    inp_nama.rect = pygame.Rect(x_dalam, kartu_y + y_in1, lebar_dalam, t_input)
    inp_nim.rect = pygame.Rect(x_dalam, kartu_y + y_in2, lebar_dalam, t_input)
    btn = pygame.Rect(x_dalam, kartu_y + y_btn, lebar_dalam, t_btn)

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
        status_pos=(x_dalam, kartu_y + y_status), status_w=lebar_dalam,
    )


# ----------------------------------------------------------------------------
# PROGRAM LOGIN
# ----------------------------------------------------------------------------
def main():
    layar = pygame.display.set_mode(UKURAN_JENDELA, pygame.RESIZABLE)
    foto = muat_foto()

    inp_nama = InputBox("Nama", "Masukkan Nama Lengkap")
    inp_nim = InputBox("NIM", "Masukkan NIM (cth: 19626166)")
    inp_nama.active = True
    inputs = [inp_nama, inp_nim]

    layar_penuh = False
    ukuran_jendela = UKURAN_JENDELA
    kunci_tata = None
    tata = None
    status = {"teks": "", "warna": BIRU_AKSEN}

    def ganti_layar_penuh():
        nonlocal layar_penuh
        layar_penuh = not layar_penuh
        if layar_penuh:
            pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        else:
            pygame.display.set_mode(ukuran_jendela, pygame.RESIZABLE)

    def proses_login():
        nonlocal kunci_tata, layar_penuh
        nama, nim = inp_nama.text.strip(), inp_nim.text.strip()
        if nama and nim:
            # Pindah ke file terpisah temuin_main.py
            from temuin_main import jalankan_main_menu
            hasil = jalankan_main_menu(layar, nama, nim, layar_penuh)
            if hasil == "LOGOUT":
                pygame.display.set_caption("TemuIn - Login Menu")
                inp_nama.text = ""
                inp_nim.text = ""
                inp_nama.active = True
                inp_nim.active = False
                status["teks"] = "Anda telah keluar dari sesi."
                status["warna"] = BIRU_AKSEN
                kunci_tata = None
        else:
            status["teks"] = "Harap isi Nama dan NIM terlebih dahulu."
            status["warna"] = MERAH

    while True:
        layar = pygame.display.get_surface()
        ukuran = layar.get_size()

        if not layar_penuh and (ukuran[0] < UKURAN_MINIMUM[0] or ukuran[1] < UKURAN_MINIMUM[1]):
            ukuran = (max(ukuran[0], UKURAN_MINIMUM[0]), max(ukuran[1], UKURAN_MINIMUM[1]))
            layar = pygame.display.set_mode(ukuran, pygame.RESIZABLE)
        if not layar_penuh:
            ukuran_jendela = ukuran

        if (ukuran, layar_penuh) != kunci_tata:
            tata = susun(ukuran[0], ukuran[1], layar_penuh, foto, inp_nama, inp_nim)
            kunci_tata = (ukuran, layar_penuh)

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

            for box in inputs:
                box.handle_event(event)

            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_TAB:
                    idx = next((i for i, b in enumerate(inputs) if b.active), -1)
                    for b in inputs:
                        b.active = False
                    inputs[(idx + 1) % len(inputs)].active = True
                elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    proses_login()

            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if tata.btn.collidepoint(event.pos):
                    proses_login()

        layar.blit(tata.statis, (0, 0))
        inp_nama.draw(layar, tata.s)
        inp_nim.draw(layar, tata.s)

        hover = tata.btn.collidepoint(mouse_pos)
        if hover and pygame.mouse.get_pressed()[0]:
            warna_btn = BIRU_TEKAN
        else:
            warna_btn = BIRU_HOVER if hover else BIRU_AKSEN
        pygame.draw.rect(layar, warna_btn, tata.btn, border_radius=int(12 * tata.s))
        teks_btn = tata.f_btn.render("Masuk", True, PUTIH)
        layar.blit(teks_btn, (tata.btn.centerx - teks_btn.get_width() // 2,
                              tata.btn.centery - teks_btn.get_height() // 2))

        if status["teks"]:
            baris = bungkus_teks(status["teks"], tata.f_status, tata.status_w)[:2]
            sx, sy = tata.status_pos
            for i, b in enumerate(baris):
                b = potong_teks(b, tata.f_status, tata.status_w)
                layar.blit(tata.f_status.render(b, True, status["warna"]),
                           (sx, sy + i * tata.f_status.get_linesize()))

        pygame.display.flip()
        CLOCK.tick(60)


if __name__ == "__main__":
    main()
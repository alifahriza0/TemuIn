import math
import os
import sys
from types import SimpleNamespace

import pygame
from PIL import Image

from temuin_auth import KesalahanAuth, LayananAuth
from temuin_storage import KesalahanData
from temuin_validation import MIN_PASSWORD

# Entry point and imports from temuin_main must share the same session service.
if __name__ == "__main__":
    sys.modules["temuin_login"] = sys.modules[__name__]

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
# Normal mode always reads the project folder.
FOLDER_DATA = FOLDER_APP
FILE_AKUN = os.path.join(FOLDER_DATA, "akun.json")
FILE_SECURITY = os.path.join(FOLDER_DATA, "runtime", "security_state.json")

_LAYANAN_AUTH = None
_LAYANAN_KTM = None


def layanan_auth():
    global _LAYANAN_AUTH
    if _LAYANAN_AUTH is None:
        _LAYANAN_AUTH = LayananAuth(FILE_AKUN, path_security=FILE_SECURITY)
    return _LAYANAN_AUTH


def layanan_ktm():
    global _LAYANAN_KTM
    if _LAYANAN_KTM is None:
        from temuin_ktm import LayananKTM
        _LAYANAN_KTM = LayananKTM(layanan_auth())
    return _LAYANAN_KTM


_LAYANAN_KLAIM = None

def layanan_klaim():
    global _LAYANAN_KLAIM
    if _LAYANAN_KLAIM is None:
        from temuin_klaim import LayananKlaim
        _LAYANAN_KLAIM = LayananKlaim(layanan_auth(), layanan_ktm())
    return _LAYANAN_KLAIM


# -----------------------------------------------------------------------------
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
                if event.unicode and event.unicode.isprintable() and len(self.text) < 128:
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
    daftar = halaman == "register"
    reset = halaman == "reset"
    ringkas = daftar or reset
    s = min(1.35, lebar / 1280, tinggi / (760 if ringkas else 650))
    g = lambda v: max(1, int(v * s))
    statis = buat_latar(lebar, tinggi, foto)
    cw = min(int(lebar * .49), g(555))
    pad = g(25)
    f_label, f_status, f_btn = font(16*s, True), font(15*s), font(19*s, True)
    y = pad + g(66)
    posisi = []
    for i, box in enumerate(inputs):
        if daftar and i == 3:
            y += g(82)
        posisi.append((y, y+g(19)))
        y += g(62 if ringkas else 86)
    y_btn = y+g(4)
    y_link = y_btn+g(53)
    y_status = y_link+g(25 if ringkas else 54)
    ch = y_status+g(53)
    cx = lebar - int(lebar*.06) - cw
    cy = max(5,(tinggi-ch)//2)
    card = pygame.Rect(cx,cy,cw,ch)
    pygame.draw.rect(statis, PUTIH, card, border_radius=g(22))
    x = cx+pad; w = cw-2*pad
    judul = "Register" if daftar else "Reset Password" if reset else "Sign in"
    statis.blit(font(34*s,True).render(judul,True,BIRU_ITB),(x,cy+pad))
    statis.blit(f_status.render("Buat akun mahasiswa ITB" if daftar else "Cocokkan data akun yang terdaftar" if reset else "Masuk dengan NIM dan password",True,ABU_TEKS),(x,cy+pad+g(40)))
    for box,(yl,yi) in zip(inputs,posisi):
        statis.blit(f_label.render(box.label,True,HITAM),(x,cy+yl))
        box.rect=pygame.Rect(x,cy+yi,w,g(37 if ringkas else 48))
    ktm = pygame.Rect(x,cy+posisi[3][0]-g(61),w,g(50)) if daftar else pygame.Rect(0,0,0,0)
    if daftar:
        statis.blit(f_label.render("Foto KTM ITB (wajib, JPG/PNG maks. 5 MB)",True,HITAM),(x,ktm.y-g(20)))
    btn=pygame.Rect(x,cy+y_btn,w,g(44))
    ajakan="Sudah punya akun? Masuk di sini" if daftar else "Kembali ke halaman login" if reset else "Belum punya akun? Silakan register!"
    link=pygame.Rect(x,cy+y_link,*f_status.size(ajakan))
    reset_link=pygame.Rect(x,cy+y_link+g(26),*f_status.size("Lupa password?")) if halaman=="login" else pygame.Rect(0,0,0,0)
    lx=int(lebar*.06); lw=max(g(100),cx-lx-g(30)); ly=int(tinggi*.29)
    logo=buat_logo(font(56*s,True),PUTIH); statis.blit(logo,(lx,ly)); ly+=logo.get_height()+g(24)
    f=font(68*s,True); statis.blit(f.render(JUDUL,True,PUTIH),(lx,ly)); ly+=f.get_height()+g(12)
    for teks in (SUBJUDUL,DESKRIPSI,INSTRUKSI):
        f=font(20*s)
        for baris in bungkus_teks(teks,f,lw):
            statis.blit(f.render(baris,True,PUTIH),(lx,ly)); ly+=f.get_linesize()
        ly+=g(18)
    return SimpleNamespace(s=s,statis=statis,btn=btn,link=link,reset_link=reset_link,ajakan=ajakan,ktm=ktm,
        f_btn=f_btn,f_status=f_status,status_pos=(x,cy+y_status),status_w=w)


def pilih_ktm():
    import tkinter as tk
    from tkinter import filedialog
    root=tk.Tk(); root.withdraw()
    try:
        root.attributes("-topmost",True)
        return filedialog.askopenfilename(title="Pilih foto KTM",filetypes=[("JPG/PNG","*.jpg *.jpeg *.png")])
    finally:
        root.destroy()


def main():
    layar=pygame.display.set_mode(UKURAN_JENDELA,pygame.RESIZABLE)
    foto=muat_foto()
    form={"login":[InputBox("NIM","8 digit NIM"),InputBox("Password","Password",True)],
          "register":[InputBox("Nama Lengkap","Nama lengkap"),InputBox("NIM","8 digit NIM"),
              InputBox("WhatsApp (+62)","81729378277"),InputBox("Password",f"Minimal {MIN_PASSWORD} karakter",True),
              InputBox("Konfirmasi Password","Ulangi password",True)],
          "reset":[InputBox("NIM","8 digit NIM"),InputBox("Nama Lengkap","Sesuai akun terdaftar"),
              InputBox("WhatsApp (+62)","81729378277"),
              InputBox("Password Baru",f"Minimal {MIN_PASSWORD} karakter",True),
              InputBox("Konfirmasi Password Baru","Ulangi password baru",True),
              InputBox("Kode Pemulihan","10 karakter, muncul saat login pertama")]}
    halaman="login"; penuh=False; ukuran_jendela=UKURAN_JENDELA; kunci=None; pesan=""; warna=MERAH
    path_ktm=""; preview=None; form[halaman][0].active=True
    def pindah(tujuan,info=""):
        nonlocal halaman,kunci,pesan,warna,path_ktm,preview
        halaman=tujuan; kunci=None; pesan=info; warna=HIJAU; path_ktm=""; preview=None
        pygame.display.set_caption("TemuIn - " + ("Register" if tujuan=="register" else "Reset Password" if tujuan=="reset" else "Login Menu"))
        for boxes in form.values():
            for b in boxes: b.text=""; b.active=False
        form[halaman][0].active=True
    def set_ktm(path):
        nonlocal path_ktm,preview,pesan,warna
        if not path: return
        try:
            from temuin_ktm import proses_gambar_ktm
            import tempfile
            with tempfile.TemporaryDirectory() as tmp:
                nama=proses_gambar_ktm(path,tmp)
                preview=pygame.image.load(os.path.join(tmp,nama)).convert()
            path_ktm=path; pesan="Foto KTM dipilih."; warna=HIJAU
        except (KesalahanAuth,OSError,ValueError,pygame.error) as e:
            path_ktm=""; preview=None; pesan=str(e); warna=MERAH
    def kirim():
        nonlocal pesan,warna,kunci,layar
        try:
            vals=[b.text for b in form[halaman]]
            if halaman=="register":
                if not path_ktm: raise KesalahanAuth("Upload foto KTM terlebih dahulu.")
                if not vals[2].startswith("8"): raise KesalahanAuth("Nomor WhatsApp harus diawali 8 setelah +62.")
                layanan_auth().daftar_akun(*vals,path_ktm)
                pindah("login","Registrasi berhasil. Silakan masuk.")
            elif halaman=="reset":
                if not vals[2].isascii() or not vals[2].isdigit() or not vals[2].startswith("8"):
                    raise KesalahanAuth("Isi nomor setelah +62, contoh: 81729378277.")
                layanan_auth().reset_password(*vals)
                pindah("login","Password berhasil diubah. Silakan masuk.")
            else:
                akun=layanan_auth().masuk(*vals)
                kode=layanan_auth().buat_kode_pemulihan(akun.nim,akun.sesi_token)
                if kode:
                    layanan_auth().keluar(akun.sesi_token)
                    pesan=f"CATAT kode pemulihan: {kode} (hanya tampil sekali, untuk lupa password). Lalu klik Masuk lagi."; warna=HIJAU
                    return
                form["login"][1].text=""
                from temuin_main import jalankan_main_menu
                try:
                    jalankan_main_menu(layar,akun.nama,akun.nim,penuh,sesi_token=akun.sesi_token)
                finally:
                    layanan_auth().keluar(akun.sesi_token)
                pindah("login","Anda telah keluar.")
                layar=pygame.display.get_surface()
        except (KesalahanAuth,KesalahanData,OSError,ValueError) as e:
            pesan=str(e); warna=MERAH
    while True:
        layar=pygame.display.get_surface(); ukuran=layar.get_size()
        if not penuh and (ukuran[0]<UKURAN_MINIMUM[0] or ukuran[1]<UKURAN_MINIMUM[1]):
            ukuran=(max(ukuran[0],UKURAN_MINIMUM[0]),max(ukuran[1],UKURAN_MINIMUM[1])); layar=pygame.display.set_mode(ukuran,pygame.RESIZABLE)
        if not penuh: ukuran_jendela=ukuran
        if kunci!=(ukuran,penuh,halaman):
            tata=susun(*ukuran,penuh,foto,halaman,form[halaman]); kunci=(ukuran,penuh,halaman)
        for event in pygame.event.get():
            if event.type==pygame.QUIT: pygame.quit(); return
            if event.type==pygame.KEYDOWN and (event.key==pygame.K_F11 or (event.key==pygame.K_ESCAPE and penuh)):
                penuh=not penuh; pygame.display.set_mode((0,0) if penuh else ukuran_jendela,pygame.FULLSCREEN if penuh else pygame.RESIZABLE); kunci=None; break
            if event.type==pygame.DROPFILE and halaman=="register": set_ktm(event.file); continue
            inputs=form[halaman]
            for box in inputs: box.handle_event(event)
            if event.type==pygame.KEYDOWN:
                if event.key==pygame.K_TAB:
                    idx=next((i for i,b in enumerate(inputs) if b.active),-1)
                    for b in inputs: b.active=False
                    inputs[(idx+1)%len(inputs)].active=True
                elif event.key in (pygame.K_RETURN,pygame.K_KP_ENTER): kirim()
            if event.type==pygame.MOUSEBUTTONDOWN and event.button==1:
                if tata.ktm.collidepoint(event.pos):
                    try: set_ktm(pilih_ktm())
                    except Exception: pesan="Dialog tidak tersedia. Seret foto ke jendela."; warna=MERAH
                elif tata.btn.collidepoint(event.pos): kirim()
                elif tata.link.collidepoint(event.pos): pindah("register" if halaman=="login" else "login")
                elif tata.reset_link.collidepoint(event.pos): pindah("reset")
            if kunci is None: break
        if kunci is None: continue
        layar.blit(tata.statis,(0,0))
        for box in form[halaman]: box.draw(layar,tata.s)
        def tombol(rect,teks):
            pygame.draw.rect(layar,BIRU_HOVER if rect.collidepoint(pygame.mouse.get_pos()) else BIRU_AKSEN,rect,border_radius=8)
            txt=tata.f_btn.render(teks,True,PUTIH); layar.blit(txt,txt.get_rect(center=rect.center))
        if halaman=="register":
            tombol(tata.ktm,"Ganti foto KTM" if path_ktm else "Pilih / seret foto KTM")
            if preview:
                img=preview.copy(); factor=min(55/img.get_width(),(tata.ktm.h-6)/img.get_height()); img=pygame.transform.smoothscale(img,(max(1,int(img.get_width()*factor)),max(1,int(img.get_height()*factor))))
                layar.blit(img,(tata.ktm.x+4,tata.ktm.centery-img.get_height()//2))
        tombol(tata.btn,"Daftar" if halaman=="register" else "Ubah Password" if halaman=="reset" else "Masuk")
        layar.blit(tata.f_status.render(tata.ajakan,True,BIRU_AKSEN),tata.link.topleft)
        if halaman=="login":
            layar.blit(tata.f_status.render("Lupa password?",True,BIRU_AKSEN),tata.reset_link.topleft)
        for i,b in enumerate(bungkus_teks(pesan,tata.f_status,tata.status_w)[:3]):
            layar.blit(tata.f_status.render(b,True,warna),(tata.status_pos[0],tata.status_pos[1]+i*tata.f_status.get_linesize()))
        pygame.display.flip(); CLOCK.tick(60)


if __name__ == "__main__":
    main()

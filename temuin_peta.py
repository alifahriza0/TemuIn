"""Geometri peta kampus TemuIn (Phase 3) tanpa ketergantungan Pygame.

Isi modul:

* Membaca ``assets/map_coordinates.json`` (pusat bangunan + hitbox).
* Membaca kotak bangunan langsung dari ``assets/campus_map.svg`` (dipakai
  untuk mengisi/menguji hitbox di JSON).
* Hitbox berbentuk persegi panjang berotasi, persis seperti ``<rect>`` di
  SVG; tidak ada hitbox lingkaran.
* ``KameraPeta``: transformasi koordinat peta <-> layar yang sama untuk
  menggambar peta, menggambar hitbox, dan mendeteksi klik. Rasio aspek peta
  selalu dipertahankan.
* Daftar lokasi logis. Bangunan A berisi dua lokasi penitipan berbeda
  (GKU 1 oleh OB, Sekretariat Ditsama oleh Ditsama). Lokasi lama yang tidak
  ada di peta baru tetap ada, tetapi tanpa koordinat (``bangunan`` None).
"""

#atasi error krn def kan biasanya di atas jadi rawan error klo class baru ditulis di bawah fungsinya
from __future__ import annotations

import json
import math
#os=lokasi file dalam komputer
import os

#baca xml dari image svg, regular expression
import re

#mempersingkat librarynya
import xml.etree.ElementTree as ET

#lokasi file yg dimuat, di cari path absolutenya, trus diambil nama foldernya (dir) tanpa nama file 
FOLDER_APP = os.path.dirname(os.path.abspath(__file__))


FILE_KOORDINAT = os.path.join(FOLDER_APP, "assets", "map_coordinates.json")
FILE_PETA_PNG = os.path.join(FOLDER_APP, "assets", "campus_map.png")
FILE_PETA_SVG = os.path.join(FOLDER_APP, "assets", "campus_map.svg")

MODE_PENEMUAN = "penemuan"    # filter berdasarkan lokasi barang ditemukan/hilang
MODE_PENITIPAN = "penitipan"  # filter berdasarkan lokasi barang dititipkan

ZOOM_MIN = 1.0
#ngezoom petanya
ZOOM_MAKS = 5.0


# ----------------------------------------------------------------------
# Geometri persegi panjang berotasi
# ----------------------------------------------------------------------
def sudut_persegi(cx, cy, lebar, tinggi, rotasi_derajat):
    """Empat titik sudut (kiri-atas, kanan-atas, kanan-bawah, kiri-bawah).

    Rotasi mengikuti SVG ``rotate(a cx cy)``: sumbu y ke bawah, sehingga
    sudut negatif tampak berlawanan arah jarum jam.
    """
    a = math.radians(rotasi_derajat)
    cos_a, sin_a = math.cos(a), math.sin(a)
    hasil = [] #list menampung 4 titik sudut tuple (x, y)
    for dx, dy in ((-lebar / 2, -tinggi / 2), (lebar / 2, -tinggi / 2),
                   (lebar / 2, tinggi / 2), (-lebar / 2, tinggi / 2)):
        #rumus rotasi terhadap titik (centre_x, centre_y)
        hasil.append((cx + dx * cos_a - dy * sin_a, cy + dx * sin_a + dy * cos_a))
    return hasil


def titik_dalam_bangunan(bangunan, x, y): #x, y itu koordinat titik peta
    """True jika titik peta (x, y) berada di dalam persegi berotasi bangunan.

    Titik diputar balik ke sistem lokal bangunan lalu dibandingkan dengan
    setengah lebar/tinggi. Ini persis bentuk blok di gambar peta.
    """
    hb = bangunan["hitbox"]
    a = math.radians(hb["rotation_deg"])

    #hitung jarak titik kursor dengan pusat
    dx, dy = x - bangunan["x"], y - bangunan["y"]
    
    #invers rotasinya jadi normal lagi
    lokal_x = dx * math.cos(a) + dy * math.sin(a)
    lokal_y = -dx * math.sin(a) + dy * math.cos(a)
    #dibandingkan dengan 1/2*width bangunan yang normal sblm diortasi
    return abs(lokal_x) <= hb["width"] / 2 and abs(lokal_y) <= hb["height"] / 2


def bangunan_di(daftar_bangunan, x, y):
    """Kode bangunan (mis. "A") pada titik peta, atau None."""
    for kode, bangunan in daftar_bangunan.items():
        #cek satu satu apakah ada yang sesuai koordinatnya dgn titik di bangunan tertentu
        if titik_dalam_bangunan(bangunan, x, y):
            return kode
    return None


# ----------------------------------------------------------------------
# Membaca aset
# ----------------------------------------------------------------------

'''
r"..."	Raw string Python, sehingga backslash dipertahankan.
rotate	Mencari tulisan rotate.
\(	Mencari karakter kurung buka secara literal.
\s	Karakter whitespace, misalnya spasi atau tab.
*	Boleh muncul nol kali atau lebih.
(...)	Capture group, menyimpan bagian teks yang cocok.
-?	Tanda minus bersifat opsional.
\d	Karakter digit.
[\d.]	Digit atau titik desimal.
+	Harus muncul minimal sekali.
[\s,]+	Satu atau lebih spasi maupun koma.
\)	Mencari karakter kurung tutup secara literal.
'''

#untuk validasi bacaan XML apakah sesuai format berikut
_POLA_ROTASI = re.compile(
    #rotasi, pusat rotasi_x, pusat roasi_y
    r"rotate\(\s*(-?[\d.]+)[\s,]+(-?[\d.]+)[\s,]+(-?[\d.]+)\s*\)"
)


def baca_bangunan_svg(path_svg=FILE_PETA_SVG):
    """Mengambil ukuran, rotasi, dan pusat rotasi tiap ``rect#building-X``."""
    pohon = ET.parse(path_svg)
    hasil = {} #dictionary kosong, klo list itu cocoknya diakses berurutan
    for elemen in pohon.iter():
        if not elemen.tag.endswith("rect"):
            continue
        #"" --> klo gadapet id, program secara default ngasih string kosong, bukan None
        ident = elemen.get("id", "")
        if not ident.startswith("building-"):
            continue
        #karena dibaca string, jd hrs diganti jd float dulu
        x, y = float(elemen.get("x")), float(elemen.get("y"))
        w, h = float(elemen.get("width")), float(elemen.get("height"))
        #default rotasi dibuat 0.0, klo ternyata cocok/ada rotasinya, baru direvisi
        rotasi, pusat_x, pusat_y = 0.0, x + w / 2, y + h / 2
        #.search ini mngmbalikan Match/None
        cocok = _POLA_ROTASI.search(elemen.get("transform", ""))
        if cocok:
            rotasi = float(cocok.group(1))
            pusat_x, pusat_y = float(cocok.group(2)), float(cocok.group(3))
        #split ini pisahin building-A jadi ["building", "A"], split sbanyak 1 kali, dan ambil indeks ke 1
        hasil[ident.split("-", 1)[1]] = {
            "x": x, "y": y, "width": w, "height": h,
            "rotation_deg": rotasi, "pivot_x": pusat_x, "pivot_y": pusat_y,
        }
    return hasil


def muat_koordinat(path=FILE_KOORDINAT):
    """Membaca JSON peta lalu memastikan setiap marker punya hitbox persegi."""
    #mode read klo ga dideklarasikan, memastikan file dpt dibaca pke uutf-8, 
    with open(path, encoding="utf-8") as file:
        #ubah json jadi dictionary
        data = json.load(file)
    for kode, bangunan in data["markers"].items():
        #pakai .get biar klo gaada hitbox bukan keyError, tapi None
        hb = bangunan.get("hitbox")
        #mengecek apakah hitbox itu bertipe dictionary
        if not isinstance(hb, dict) or hb.get("shape") != "rotated_rect":
            raise ValueError(f"Bangunan {kode} belum punya hitbox persegi.")
    return data


# ----------------------------------------------------------------------
# Kamera: zoom, geser, reset, dan transformasi koordinat
# ----------------------------------------------------------------------

#pake CLASS untuk nginget tiap perubahan elemen terakhir, atau 1 objek mau dipakaikan berbagai fungsi
class KameraPeta:
    """Mengubah koordinat peta (piksel PNG asli) <-> koordinat layar.

    Satu skala yang sama dipakai untuk sumbu x dan y sehingga rasio aspek
    peta tidak pernah berubah. Zoom 1.0 = seluruh peta pas di viewport
    (sisa ruang diisi warna latar peta).
    """

    #otomatis awalan ckass buat isi nilai awal di objek itu
    def __init__(self, lebar_peta, tinggi_peta):
        #self=objek itu sendiri yg pake class KameraPeta
        #map width, map height
        self.mw, self.mh = float(lebar_peta), float(tinggi_peta)
        #viewport=area peta ditampilih di layar
        self.viewport = (0.0, 0.0, 1.0, 1.0) #x (bukan pusat), y, lebar, tinggi
        self.zoom = self.target_zoom = ZOOM_MIN
        #centre camera. awal2 pake pembagian 
        self.cx = self.target_cx = self.mw / 2
        self.cy = self.target_cy = self.mh / 2

    # ---- dasar ----
    def atur_viewport(self, x, y, lebar, tinggi):
        self.viewport = (float(x), float(y), max(1.0, float(lebar)), max(1.0, float(tinggi)))
        self.cx, self.cy = self._batasi(self.zoom, self.cx, self.cy)
        self.target_cx, self.target_cy = self._batasi(self.target_zoom, self.target_cx, self.target_cy)

    def skala_dasar(self):
        #ga peduli x, y
        _, _, vw, vh = self.viewport
        #agar skalanya yg dipake yg minimum untuk mw, mh agar gaada yg terpotong
        return min(vw / self.mw, vh / self.mh)

    def skala(self, zoom=None):
        return self.skala_dasar() * (self.zoom if zoom is None else zoom)

    #sesuaikan posisi gedung asli (px, py) saat layarnya skalanya berubah
    def peta_ke_layar(self, px, py):
        vx, vy, vw, vh = self.viewport
        sk = self.skala()
        #pusat view point + jarak titik gedung ke pusat PETA kali skala
        return (vx + vw / 2 + (px - self.cx) * sk, vy + vh / 2 + (py - self.cy) * sk)

    #deteksi mouse (sx, sy) dan lokasi relatif terhadap peta skarang
    #bisa true/false target zoomnya
    def layar_ke_peta(self, sx, sy, target=False):
        vx, vy, vw, vh = self.viewport
        zoom, cx, cy = ((self.target_zoom, self.target_cx, self.target_cy) if target
                        else (self.zoom, self.cx, self.cy))
        sk = self.skala(zoom)
        #rumusnya dari pindah ruas rumus sblmnya sx=... jadi px=...
        return (cx + (sx - vx - vw / 2) / sk, cy + (sy - vy - vh / 2) / sk)

    #untuk penggunaan internal class, pake _
    #batasi centre camera
    def _batasi(self, zoom, cx, cy):
        """Peta tidak bisa digeser sampai keluar viewport."""
        _, _, vw, vh = self.viewport
        sk = self.skala(zoom)
        #smakin besar skalanya, zoomnya makin membuat viewnya mengecil
        setengah_w, setengah_h = vw / 2 / sk, vh / 2 / sk
        
        if self.mw * sk <= vw:
            cx = self.mw / 2
        else: #dipaksa agar ga keluar batas. max() itu batas kiri maunya max jgn kecil2, trs scr keseluruhan maunya minimum
            cx = min(max(cx, setengah_w), self.mw - setengah_w)
        if self.mh * sk <= vh:
            cy = self.mh / 2
        else:
            cy = min(max(cy, setengah_h), self.mh - setengah_h)
        return cx, cy

    # ---- aksi pengguna ----
    def zoom_di(self, faktor, sx, sy):
        """Zoom halus dengan titik di bawah kursor tetap di tempatnya."""
        vx, vy, vw, vh = self.viewport
        px, py = self.layar_ke_peta(sx, sy, target=True)
        zoom_baru = min(ZOOM_MAKS, max(ZOOM_MIN, self.target_zoom * faktor))
        sk = self.skala(zoom_baru)
        #pindah ruas untuk cari pusat kamera
        cx = px - (sx - vx - vw / 2) / sk
        cy = py - (sy - vy - vh / 2) / sk
        #batasi zoom
        self.target_zoom = zoom_baru
        self.target_cx, self.target_cy = self._batasi(zoom_baru, cx, cy)

    def geser(self, dx_layar, dy_layar):
        """Geser (drag) langsung mengikuti mouse, tanpa animasi karena gaada faktor kecepatan."""
        sk = self.skala()
        self.cx, self.cy = self._batasi(self.zoom, self.cx - dx_layar / sk, self.cy - dy_layar / sk)
        self.target_cx, self.target_cy = self._batasi(
            self.target_zoom, self.target_cx - dx_layar / self.skala(self.target_zoom),
            self.target_cy - dy_layar / self.skala(self.target_zoom))

    #ketika user pencet bangunan tertentu
    def fokus(self, px, py, zoom=2.5):
        self.target_zoom = min(ZOOM_MAKS, max(ZOOM_MIN, zoom))
        self.target_cx, self.target_cy = self._batasi(self.target_zoom, px, py)

    #mau reset zoomnya, dan ini ke target cx jd ga langsung ke cx -- ada animasinya
    def reset(self):
        self.target_zoom = ZOOM_MIN
        self.target_cx, self.target_cy = self.mw / 2, self.mh / 2

    #ini bikin transisinya dari semula ke target mulus 
    def perbarui(self, dt): #delta time
        """Interpolasi menuju target (dipanggil sekali per frame)."""
        k = min(1.0, max(0.0, dt) * 10.0) #ubah skala 10 ini, klo 1 itu artinya lgsg ke target, klo 20 itu mempercepat, 5 memperlambat
        #lajunya kyk eksponensial gitu
        self.zoom += (self.target_zoom - self.zoom) * k
        self.cx += (self.target_cx - self.cx) * k
        self.cy += (self.target_cy - self.cy) * k
        #batas kedekatannya untuk menyudahi pergeseran perbaruannya
        if (abs(self.zoom - self.target_zoom) < 1e-3 and abs(self.cx - self.target_cx) < 0.05
                and abs(self.cy - self.target_cy) < 0.05):
            self.zoom, self.cx, self.cy = self.target_zoom, self.target_cx, self.target_cy
        self.cx, self.cy = self._batasi(self.zoom, self.cx, self.cy)

    #return true/false
    def selesai_animasi(self):
        return (self.zoom, self.cx, self.cy) == (self.target_zoom, self.target_cx, self.target_cy)

    def area_tampil(self):
        """Persegi peta (x0, y0, x1, y1) yang terlihat, dipotong ke batas peta."""
        vx, vy, vw, vh = self.viewport
        #vx itu ujung kiri atas, bukan pusat
        x0, y0 = self.layar_ke_peta(vx, vy)
        x1, y1 = self.layar_ke_peta(vx + vw, vy + vh)
        #batas pemotongan ga boleh melebihi ukuran gambar asli
        return (max(0.0, x0), max(0.0, y0), min(self.mw, x1), min(self.mh, y1))


# ----------------------------------------------------------------------
# Lokasi logis
# ----------------------------------------------------------------------
# Urutan menentukan prioritas deteksi teks: "Gedung A/E" (data lama yang
# ambigu) diperiksa lebih dulu agar tidak dianggap "Gedung A".

#menyimpannnya ke csv
LOKASI_PETA = [
    {"id": "GEDUNG A/E", "nama": "Gedung A/E (data lama)", "kode": "A/E", "bangunan": None,
     "kata_kunci": ["gedung a/e", "gedung a, e"]},
    {"id": "GKU 1", "nama": "GKU 1", "kode": "A", "bangunan": "A",
     "penyimpan": "OB", "kata_kunci": ["gku 1"]},
    {"id": "DITSAMA", "nama": "Sekretariat Ditsama", "kode": "A", "bangunan": "A",
     "penyimpan": "Ditsama", "kata_kunci": ["ditsama", "sekretariat", "tempat jj"]},
    {"id": "GKU 2", "nama": "GKU 2", "kode": "B", "bangunan": "B",
     "kata_kunci": ["gku 2", "al-wasath", "kantin gku 2"]},
    {"id": "GKU 3", "nama": "GKU 3", "kode": "C", "bangunan": "C", "kata_kunci": ["gku 3"]},
    {"id": "GEDUNG UTAMA", "nama": "Gedung Utama", "kode": "D", "bangunan": "D",
     "kata_kunci": ["gedung utama"]},
    {"id": "GEDUNG A", "nama": "Gedung A", "kode": "E", "bangunan": "E", "kata_kunci": ["gedung a"]},
    {"id": "GEDUNG E", "nama": "Gedung E", "kode": "H", "bangunan": "H", "kata_kunci": ["gedung e"]},
    # ---- Lokasi lama yang tidak tergambar di peta baru (tanpa koordinat) ----
    {"id": "GERBANG", "nama": "Gerbang Utama & Rektorat", "kode": "-", "bangunan": None,
     "kata_kunci": ["gerbang", "rektorat", "gsg", "kampung geulis", "shuttle"]},
    {"id": "MASJID", "nama": "Masjid Al-Jabbar & Parkir", "kode": "-", "bangunan": None,
     "kata_kunci": ["masjid", "al-jabbar", "parkir"]},
    {"id": "LAB TERPADU", "nama": "Lab Terpadu (K, L, H)", "kode": "-", "bangunan": None,
     "kata_kunci": ["lab terpadu", "labtek", "mushola"]},
    {"id": "GEDUNG C/D/F", "nama": "Gedung C, D, F & FTI", "kode": "-", "bangunan": None,
     "kata_kunci": ["gedung c", "gedung d", "gedung f", "fti"]},
    {"id": "ASRAMA", "nama": "Area Asrama (TB 1 - TB 5)", "kode": "-", "bangunan": None,
     "kata_kunci": ["asrama", "tokema", "tb 1", "tb 2", "tb 3", "tb 5"]},
    {"id": "SARAGA", "nama": "Saraga & Lapangan Bola", "kode": "-", "bangunan": None,
     "kata_kunci": ["saraga", "lapangan", "gor", "tennis"]},
]

LOKASI_PENITIPAN_BARU = [
    "GKU 1",
    "DITSAMA",
    "GKU 2",
    "GKU 3",
    "GEDUNG UTAMA",
    "GEDUNG A",
    "GEDUNG E",
]  # pilihan penitipan untuk laporan baru


def _ada_kata(kata, teks):
    '''
    (?<![a-z0-9])	Sebelum kata kunci tidak boleh ada huruf a–z atau angka.
    re.escape(kata)	Memperlakukan karakter pada kata kunci sebagai teks literal.
    (?![a-z0-9])	Setelah kata kunci tidak boleh ada huruf a–z atau angka.
    re.search()	Mencari kecocokan pola dalam teks.
    is not None	Menghasilkan Boolean apakah pola ditemukan.
    '''
    return re.search(r"(?<![a-z0-9])" + re.escape(kata) + r"(?![a-z0-9])", teks) is not None

#2. mencocokkan teks dengan kata kunci
def deteksi_lokasi(teks):
    """Lokasi logis pertama yang kata kuncinya muncul di teks, atau None."""
    t = (teks or "").lower()
    #cari kecocokan pertama dan return 
    for lokasi in LOKASI_PETA:
        if any(_ada_kata(k, t) for k in lokasi["kata_kunci"]):
            return lokasi
    return None


def lokasi_by_id(ident):
    #return lok if lok["id"] == ident
    #next itu klo ga ktmu, return None, dan next itu cari nilai dari list/iterator
    return next((lok for lok in LOKASI_PETA if lok["id"] == ident), None)


def lokasi_di_bangunan(kode_bangunan):
    """Semua lokasi logis dalam satu bangunan fisik (A berisi dua)."""
    #ini return list 
    return [lok for lok in LOKASI_PETA if lok["bangunan"] == kode_bangunan]


def lokasi_lama():
    return [lok for lok in LOKASI_PETA if lok["bangunan"] is None]


#1. mengambil data lokasi berdasarkan mode
def teks_lokasi_item(item, tipe, mode):
    """Teks lokasi yang dipakai filter. Aduan tidak punya lokasi penitipan."""
    if mode == MODE_PENITIPAN:
        return item.get("loc_pick", "") if tipe == "Temuan" else None
    
    #ini mode penemuan (nemu barang di mana)
    return item.get("loc_found", "") if tipe == "Temuan" else item.get("lokasi", "")

#hitung berdasarkan jumlah temuan dan jumlah aduan
def hitung_per_lokasi(temuan, aduan, mode):
    """{id_lokasi: [jumlah_temuan, jumlah_aduan]} dan jumlah yang tak dikenali.
    {
    "GKU 1": [3, 5],
    "GKU 2": [2, 7]
    posisi 0 di array=jumlah temuan, 1=jumah aduan.
    }
    """
    hasil, tidak_dikenal = {}, 0
    for tipe, daftar, posisi in (("Temuan", temuan, 0), ("Aduan", aduan, 1)):
        for item in daftar:
            teks = teks_lokasi_item(item, tipe, mode)
            if teks is None:
                continue
            lok = deteksi_lokasi(teks)
            if lok is None:
                tidak_dikenal += 1
            else:
                #set default buat ttp hitung apabila blm tersedia dgn [0,0], tp klo ada ya dijumlah gitu
                hasil.setdefault(lok["id"], [0, 0])[posisi] += 1
    return hasil, tidak_dikenal

#merge hitungan untuk yg GKU1 dan Ditsama krn gedungnya sama 
def hitung_per_bangunan(hitung_lokasi):
    hasil = {}
    #ID, jumlah temuan, jumlah aduan kehilangan
    for ident, (nt, na) in hitung_lokasi.items():
        lok = lokasi_by_id(ident)
        #memastikan tidak None
        if lok and lok["bangunan"]:
            total = hasil.setdefault(lok["bangunan"], [0, 0])
            total[0] += nt
            total[1] += na
    return hasil

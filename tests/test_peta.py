"""Pengujian Phase 3: geometri peta, hitbox persegi, kamera, dan lokasi logis.

Hanya memakai aset peta (assets/) dan data laporan sintetis.
"""

from __future__ import annotations

import json
import math
import unittest

from temuin_peta import (
    FILE_KOORDINAT,
    FILE_PETA_PNG,
    LOKASI_PENITIPAN_BARU,
    MODE_PENEMUAN,
    MODE_PENITIPAN,
    ZOOM_MAKS,
    KameraPeta,
    bangunan_di,
    baca_bangunan_svg,
    deteksi_lokasi,
    hitung_per_bangunan,
    hitung_per_lokasi,
    lokasi_by_id,
    lokasi_di_bangunan,
    lokasi_lama,
    muat_koordinat,
    sudut_persegi,
    titik_dalam_bangunan,
)

PUSAT_ASLI = {  # pusat bangunan sebelum Phase 3; tidak boleh berubah
    "A": (944, 541), "B": (841, 312), "C": (1299, 782),
    "D": (1087, 750), "E": (1316, 386), "H": (1031, 450),
}


class TestGeometriPeta(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = muat_koordinat()
        cls.bangunan = cls.data["markers"]
        cls.svg = baca_bangunan_svg()

    def test_pusat_bangunan_tidak_berubah(self):
        self.assertEqual({k: (b["x"], b["y"]) for k, b in self.bangunan.items()}, PUSAT_ASLI)

    def test_hitbox_sama_dengan_svg(self):
        self.assertEqual(set(self.svg), set(self.bangunan))
        for kode, b in self.bangunan.items():
            hb, r = b["hitbox"], self.svg[kode]
            self.assertEqual(hb["shape"], "rotated_rect")
            self.assertEqual((hb["width"], hb["height"], hb["rotation_deg"]),
                             (r["width"], r["height"], r["rotation_deg"]))
            # Pusat rotasi SVG = pusat kotak = marker JSON
            self.assertEqual((r["pivot_x"], r["pivot_y"]), (b["x"], b["y"]))
            self.assertAlmostEqual(r["x"] + r["width"] / 2, b["x"])
            self.assertAlmostEqual(r["y"] + r["height"] / 2, b["y"])
            harapan = sudut_persegi(b["x"], b["y"], r["width"], r["height"], r["rotation_deg"])
            for (x1, y1), (x2, y2) in zip(hb["polygon"], harapan):
                self.assertAlmostEqual(x1, x2, places=1)
                self.assertAlmostEqual(y1, y2, places=1)

    def test_poligon_adalah_persegi_panjang(self):
        for b in self.bangunan.values():
            p = b["hitbox"]["polygon"]
            sisi = [math.dist(p[i], p[(i + 1) % 4]) for i in range(4)]
            self.assertAlmostEqual(sisi[0], b["hitbox"]["width"], places=1)
            self.assertAlmostEqual(sisi[1], b["hitbox"]["height"], places=1)
            self.assertAlmostEqual(sisi[0], sisi[2], places=1)
            v1 = (p[1][0] - p[0][0], p[1][1] - p[0][1])
            v2 = (p[3][0] - p[0][0], p[3][1] - p[0][1])
            cos_sudut = (v1[0] * v2[0] + v1[1] * v2[1]) / (math.hypot(*v1) * math.hypot(*v2))
            self.assertLess(abs(cos_sudut), 1e-3)  # sudut 90 derajat (koordinat dibulatkan 2 desimal)

    def test_ukuran_png_sama_dengan_kanvas(self):
        with open(FILE_PETA_PNG, "rb") as f:
            kepala = f.read(24)
        lebar = int.from_bytes(kepala[16:20], "big")
        tinggi = int.from_bytes(kepala[20:24], "big")
        self.assertEqual((lebar, tinggi), (self.data["canvas"]["width"], self.data["canvas"]["height"]))

    def test_json_tetap_berisi_opsi_penitipan_a(self):
        with open(FILE_KOORDINAT, encoding="utf-8") as f:
            mentah = json.load(f)
        opsi = mentah["markers"]["A"]["pickup_options"]
        self.assertEqual([(o["name"], o["stored_by"]) for o in opsi],
                         [("GKU 1", "OB"), ("Sekretariat Ditsama", "Ditsama")])


class TestHitboxPersegi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bangunan = muat_koordinat()["markers"]

    def test_pusat_dan_sudut_dalam(self):
        for kode, b in self.bangunan.items():
            self.assertEqual(bangunan_di(self.bangunan, b["x"], b["y"]), kode)
            for x, y in b["hitbox"]["polygon"]:
                # Sedikit ke arah pusat dari tiap sudut tetap di dalam
                self.assertTrue(titik_dalam_bangunan(b, x + (b["x"] - x) * 0.05, y + (b["y"] - y) * 0.05))

    def test_bukan_hitbox_lingkaran(self):
        # Titik di luar persegi tetapi dekat pusat (masuk radius lingkaran
        # setengah diagonal) harus DITOLAK.
        d = self.bangunan["D"]  # 164 x 70
        a = math.radians(d["hitbox"]["rotation_deg"])
        jarak = 50  # di sumbu pendek: 50 > 35 (setengah tinggi), < 89 (setengah diagonal)
        x = d["x"] - jarak * math.sin(a)
        y = d["y"] + jarak * math.cos(a)
        self.assertFalse(titik_dalam_bangunan(d, x, y))
        # Di sumbu panjang jarak yang sama masih di dalam
        self.assertTrue(titik_dalam_bangunan(d, d["x"] + jarak * math.cos(a), d["y"] + jarak * math.sin(a)))

    def test_kotak_tak_berotasi_tidak_dipakai(self):
        # Sudut bounding box sejajar sumbu berada di luar blok berotasi.
        a = self.bangunan["A"]
        hb = a["hitbox"]
        self.assertFalse(titik_dalam_bangunan(a, a["x"] - hb["width"] / 2 + 1, a["y"] - hb["height"] / 2 + 1))

    def test_area_kosong_dan_label(self):
        self.assertIsNone(bangunan_di(self.bangunan, 100, 100))
        self.assertIsNone(bangunan_di(self.bangunan, 1100, 525))  # teks label A, bukan blok


class TestKamera(unittest.TestCase):
    def setUp(self):
        self.k = KameraPeta(1800, 960)
        self.k.atur_viewport(20, 20, 683, 720)

    def selesai(self):
        for _ in range(400):
            self.k.perbarui(1 / 60)

    def test_bolak_balik_di_berbagai_zoom_dan_ukuran(self):
        for viewport in ((20, 20, 683, 720), (0, 0, 1800, 400), (50, 10, 300, 900)):
            self.k.atur_viewport(*viewport)
            for zoom in (1.0, 1.7, 3.3, ZOOM_MAKS):
                self.k.fokus(944, 541, zoom)
                self.selesai()
                for px, py in ((944, 541), (0, 0), (1800, 960), (1299, 782)):
                    sx, sy = self.k.peta_ke_layar(px, py)
                    bx, by = self.k.layar_ke_peta(sx, sy)
                    self.assertAlmostEqual(bx, px, places=6)
                    self.assertAlmostEqual(by, py, places=6)

    def test_hitbox_selaras_dengan_layar_saat_zoom(self):
        bangunan = muat_koordinat()["markers"]
        for zoom in (1.0, 2.0, 4.0):
            self.k.fokus(1087, 750, zoom)
            self.selesai()
            sx, sy = self.k.peta_ke_layar(1087, 750)
            self.assertEqual(bangunan_di(bangunan, *self.k.layar_ke_peta(sx, sy)), "D")

    def test_rasio_aspek_tetap(self):
        for viewport in ((0, 0, 683, 720), (0, 0, 1600, 300), (0, 0, 500, 500)):
            self.k.atur_viewport(*viewport)
            x0, y0 = self.k.peta_ke_layar(0, 0)
            x1, y1 = self.k.peta_ke_layar(1800, 960)
            self.assertAlmostEqual((x1 - x0) / (y1 - y0), 1800 / 960, places=6)
            # Zoom 1: seluruh peta muat di viewport
            self.assertLessEqual(x1 - x0, viewport[2] + 1e-6)
            self.assertLessEqual(y1 - y0, viewport[3] + 1e-6)

    def test_zoom_halus_bertahap(self):
        self.k.zoom_di(2.0, 361, 380)
        self.k.perbarui(1 / 60)
        self.assertGreater(self.k.zoom, 1.0)
        self.assertLess(self.k.zoom, 2.0)
        self.selesai()
        self.assertAlmostEqual(self.k.zoom, 2.0)

    def test_zoom_menjaga_titik_di_bawah_kursor(self):
        # Mulai dari zoom 2.5 agar peta lebih besar dari viewport di kedua sumbu
        # (di bawah itu, sumbu yang lebih kecil sengaja dipusatkan).
        self.k.fokus(900, 480, 2.5)
        self.selesai()
        kursor = (300, 420)
        sebelum = self.k.layar_ke_peta(*kursor)
        self.k.zoom_di(1.5, *kursor)
        self.selesai()
        sesudah = self.k.layar_ke_peta(*kursor)
        self.assertAlmostEqual(sebelum[0], sesudah[0], places=3)
        self.assertAlmostEqual(sebelum[1], sesudah[1], places=3)

    def test_batas_zoom(self):
        for _ in range(30):
            self.k.zoom_di(1.5, 300, 300)
        self.selesai()
        self.assertEqual(self.k.zoom, ZOOM_MAKS)
        for _ in range(30):
            self.k.zoom_di(0.5, 300, 300)
        self.selesai()
        self.assertEqual(self.k.zoom, 1.0)

    def test_geser_dan_batas_tepi(self):
        self.k.fokus(900, 480, 3.0)
        self.selesai()
        cx = self.k.cx
        self.k.geser(-50, 0)  # seret ke kiri = melihat ke kanan
        self.assertGreater(self.k.cx, cx)
        self.k.geser(100000, 100000)
        x0, y0 = self.k.peta_ke_layar(0, 0)
        self.assertAlmostEqual(x0, 20)  # tepi peta menempel tepi viewport, tidak lewat
        self.assertAlmostEqual(y0, 20)

    def test_reset(self):
        self.k.fokus(1316, 386, 4.0)
        self.selesai()
        self.k.reset()
        self.selesai()
        self.assertEqual((self.k.zoom, self.k.cx, self.k.cy), (1.0, 900.0, 480.0))

    def test_resize_jendela_tetap_selaras(self):
        self.k.fokus(841, 312, 2.5)
        self.selesai()
        self.k.atur_viewport(30, 40, 1000, 600)
        sx, sy = self.k.peta_ke_layar(841, 312)
        bangunan = muat_koordinat()["markers"]
        self.assertEqual(bangunan_di(bangunan, *self.k.layar_ke_peta(sx, sy)), "B")


class TestLokasiLogis(unittest.TestCase):
    def test_bangunan_a_punya_dua_lokasi_penitipan(self):
        lok = lokasi_di_bangunan("A")
        self.assertEqual([(z["nama"], z["penyimpan"]) for z in lok],
                         [("GKU 1", "OB"), ("Sekretariat Ditsama", "Ditsama")])
        self.assertNotEqual(lok[0]["id"], lok[1]["id"])
        self.assertEqual(LOKASI_PENITIPAN_BARU, ["GKU 1", "DITSAMA"])

    def test_bangunan_lain(self):
        harapan = {"B": "GKU 2", "C": "GKU 3", "D": "Gedung Utama", "E": "Gedung A", "H": "Gedung E"}
        for kode, nama in harapan.items():
            self.assertEqual([z["nama"] for z in lokasi_di_bangunan(kode)], [nama])

    def test_deteksi_teks(self):
        kasus = {
            "Ruang kelas GKU 1": "GKU 1",
            "Sekretariat Ditsama": "DITSAMA",
            "GKU 2 Lantai 3 / Kantin GKU 2": "GKU 2",
            "Gedung A Ruang A2.9607": "GEDUNG A",
            "Gedung E Ruang Kelas E2.9652": "GEDUNG E",
            "Gedung A/E": "GEDUNG A/E",
            "Gedung Utama": "GEDUNG UTAMA",
            "Mushola Lab Terpadu": "LAB TERPADU",
            "GKU 10": None,
            "Area kampus Jatinangor": None,
        }
        for teks, ident in kasus.items():
            lok = deteksi_lokasi(teks)
            self.assertEqual(lok["id"] if lok else None, ident, teks)

    def test_lokasi_lama_tanpa_koordinat(self):
        lama = lokasi_lama()
        self.assertIn("LAB TERPADU", [z["id"] for z in lama])
        self.assertTrue(all(z["bangunan"] is None for z in lama))

    def test_hitung_mode_penemuan_dan_penitipan(self):
        temuan = [
            {"loc_found": "GKU 2", "loc_pick": "GKU 1"},
            {"loc_found": "Lab Terpadu", "loc_pick": "Sekretariat Ditsama"},
            {"loc_found": "Ruang GKU 1", "loc_pick": "Sekretariat Ditsama"},
        ]
        aduan = [{"lokasi": "GKU 1"}, {"lokasi": "Tidak jelas"}]
        h, tak = hitung_per_lokasi(temuan, aduan, MODE_PENEMUAN)
        self.assertEqual(h, {"GKU 2": [1, 0], "LAB TERPADU": [1, 0], "GKU 1": [1, 1]})
        self.assertEqual(tak, 1)
        self.assertEqual(hitung_per_bangunan(h), {"B": [1, 0], "A": [1, 1]})

        h2, tak2 = hitung_per_lokasi(temuan, aduan, MODE_PENITIPAN)
        self.assertEqual(h2, {"GKU 1": [1, 0], "DITSAMA": [2, 0]})
        self.assertEqual(tak2, 0)
        # Dua lokasi logis tetap terpisah walau satu bangunan fisik
        self.assertEqual(hitung_per_bangunan(h2), {"A": [3, 0]})
        self.assertEqual(lokasi_by_id("DITSAMA")["bangunan"], "A")


if __name__ == "__main__":
    unittest.main()

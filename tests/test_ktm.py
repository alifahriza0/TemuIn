"""Pengujian Phase 2: verifikasi KTM, peninjauan admin, sengketa NIM.

Semua akun dan gambar dibuat sintetis di direktori sementara. Tidak ada
data asli, foto KTM asli, atau email sungguhan.
"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from unittest import mock

from PIL import Image

from temuin_admin import BootstrapGagal, buat_admin
from temuin_auth import LayananAuth, SesiTidakValid, hash_password
from temuin_email import PengirimPalsu
from temuin_ktm import (
    UKURAN_MAKS_KTM,
    GambarKTMTidakValid,
    KesalahanKTM,
    LayananKTM,
    StatusTidakSesuai,
    TidakBerwenang,
    boleh_klaim_barang,
    boleh_membuat_laporan,
    perlu_unggah_ktm,
    proses_gambar_ktm,
)
from temuin_otp import PenyimpananOTP

PASSWORD = "password-yang-cukup-panjang"
PASSWORD_ADMIN = "admin-password-sangat-panjang"


def buat_gambar(path, fmt="JPEG", ukuran=(640, 400), exif=True):
    gambar = Image.new("RGB", ukuran, (30, 96, 180))
    kwargs = {}
    if exif and fmt == "JPEG":
        data_exif = Image.Exif()
        data_exif[0x010F] = "KameraRahasia"  # Make
        data_exif[0x0131] = "PerangkatLunakRahasia"  # Software
        kwargs["exif"] = data_exif.tobytes()
    gambar.save(path, fmt, **kwargs)
    return path


class DasarKTM(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = self._tmp.name
        self.path_akun = os.path.join(self.folder, "akun.json")
        self.auth = LayananAuth(
            self.path_akun,
            PenyimpananOTP(os.path.join(self.folder, "runtime", "otp.json")),
            PengirimPalsu(),
            path_security=os.path.join(self.folder, "runtime", "security.json"),
            path_pending=os.path.join(self.folder, "runtime", "pending.json"),
        )
        self.ktm = LayananKTM(self.auth)
        self.folder_ktm = os.path.join(self.folder, "private", "ktm")
        self.nim = "19626166"
        self._tulis_akun(self.nim, "Mahasiswa Uji", email_verified=True)
        buat_admin(self.auth, "admin01", "Admin Uji", PASSWORD_ADMIN, PASSWORD_ADMIN)
        self.token = self.auth.masuk(self.nim, PASSWORD).sesi_token
        self.admin_token = self.auth.masuk("admin01", PASSWORD_ADMIN).sesi_token
        self.jpg = buat_gambar(os.path.join(self.folder, "ktm_asli.jpg"))

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _tulis_akun(self, nim, nama, email_verified=True, status="UNVERIFIED"):
        data = {}
        if os.path.isfile(self.path_akun):
            with open(self.path_akun, encoding="utf-8") as f:
                data = json.load(f)
        salt = os.urandom(16).hex()
        data[nim] = {
            "nama": nama,
            "kontak": "+6281234567890",
            "email": f"{nim}@contoh.com",
            "email_verified": email_verified,
            "verification_status": status,
            "role": "user",
            "salt": salt,
            "hash": hash_password(PASSWORD, salt),
        }
        with open(self.path_akun, "w", encoding="utf-8") as f:
            json.dump(data, f)

    def _akun(self, nim=None):
        with open(self.path_akun, encoding="utf-8") as f:
            return json.load(f).get(nim or self.nim)


class TestGambarKTM(DasarKTM):
    def test_jpg_dibersihkan_dari_metadata_dan_nama_acak(self):
        nama = proses_gambar_ktm(self.jpg, self.folder_ktm)
        self.assertRegex(nama, r"^[0-9a-f]{32}\.jpg$")
        self.assertNotIn(self.nim, nama)
        with Image.open(os.path.join(self.folder_ktm, nama)) as hasil:
            self.assertEqual(hasil.format, "JPEG")
            self.assertEqual(len(hasil.getexif()), 0)
            self.assertNotIn("icc_profile", hasil.info)
        with open(os.path.join(self.folder_ktm, nama), "rb") as f:
            self.assertNotIn(b"KameraRahasia", f.read())

    def test_png_diterima(self):
        png = buat_gambar(os.path.join(self.folder, "ktm.png"), "PNG")
        self.assertTrue(proses_gambar_ktm(png, self.folder_ktm).endswith(".jpg"))

    def test_ekstensi_lain_ditolak(self):
        gif = os.path.join(self.folder, "ktm.gif")
        Image.new("RGB", (400, 400)).save(gif, "GIF")
        with self.assertRaises(GambarKTMTidakValid):
            proses_gambar_ktm(gif, self.folder_ktm)

    def test_isi_palsu_dengan_ekstensi_jpg_ditolak(self):
        palsu = os.path.join(self.folder, "bukan_gambar.jpg")
        with open(palsu, "wb") as f:
            f.write(b"MZ" + b"\x00" * 2048)
        with self.assertRaises(GambarKTMTidakValid):
            proses_gambar_ktm(palsu, self.folder_ktm)

    def test_png_berekstensi_jpg_tetap_diterima_karena_isi_valid(self):
        path = os.path.join(self.folder, "sebenarnya_png.jpg")
        Image.new("RGB", (400, 300)).save(path, "PNG")
        self.assertTrue(proses_gambar_ktm(path, self.folder_ktm))

    def test_gif_berekstensi_png_ditolak(self):
        path = os.path.join(self.folder, "gif_menyamar.png")
        Image.new("RGB", (400, 300)).save(path, "GIF")
        with self.assertRaises(GambarKTMTidakValid):
            proses_gambar_ktm(path, self.folder_ktm)

    def test_file_lebih_dari_5mb_ditolak(self):
        besar = os.path.join(self.folder, "besar.jpg")
        with open(besar, "wb") as f:
            f.write(b"\xff" * (UKURAN_MAKS_KTM + 1))
        with self.assertRaises(GambarKTMTidakValid) as ctx:
            proses_gambar_ktm(besar, self.folder_ktm)
        self.assertIn("5 MB", str(ctx.exception))

    def test_gambar_terlalu_kecil_ditolak(self):
        kecil = buat_gambar(os.path.join(self.folder, "kecil.jpg"), ukuran=(50, 50))
        with self.assertRaises(GambarKTMTidakValid):
            proses_gambar_ktm(kecil, self.folder_ktm)

    def test_file_terpotong_ditolak(self):
        with open(self.jpg, "rb") as f:
            isi = f.read()
        rusak = os.path.join(self.folder, "rusak.jpg")
        with open(rusak, "wb") as f:
            f.write(isi[: len(isi) // 3])
        with self.assertRaises(GambarKTMTidakValid):
            proses_gambar_ktm(rusak, self.folder_ktm)


class TestAlurMahasiswa(DasarKTM):
    def test_unggah_mengubah_status_pending(self):
        nama = self.ktm.kirim_ktm(self.nim, self.token, self.jpg)
        akun = self._akun()
        self.assertEqual(akun["verification_status"], "PENDING")
        self.assertEqual(akun["ktm_file"], nama)
        self.assertTrue(os.path.isfile(os.path.join(self.folder_ktm, nama)))

    def test_unggah_wajib_sesi_valid(self):
        with self.assertRaises(SesiTidakValid):
            self.ktm.kirim_ktm(self.nim, "token-palsu", self.jpg)
        with self.assertRaises(SesiTidakValid):
            self.ktm.kirim_ktm(self.nim, self.admin_token, self.jpg)

    def test_email_belum_verifikasi_tidak_boleh_unggah(self):
        self._tulis_akun("19626167", "Belum Email", email_verified=False)
        token = self.auth.masuk("19626167", PASSWORD).sesi_token
        with self.assertRaises(TidakBerwenang):
            self.ktm.kirim_ktm("19626167", token, self.jpg)

    def test_tidak_boleh_unggah_ulang_saat_pending(self):
        self.ktm.kirim_ktm(self.nim, self.token, self.jpg)
        with self.assertRaises(StatusTidakSesuai):
            self.ktm.kirim_ktm(self.nim, self.token, self.jpg)

    def test_gambar_tidak_valid_tidak_mengubah_status(self):
        palsu = os.path.join(self.folder, "palsu.png")
        with open(palsu, "wb") as f:
            f.write(b"bukan gambar")
        with self.assertRaises(GambarKTMTidakValid):
            self.ktm.kirim_ktm(self.nim, self.token, palsu)
        self.assertEqual(self._akun()["verification_status"], "UNVERIFIED")

    def test_ditolak_lalu_unggah_ulang(self):
        lama = self.ktm.kirim_ktm(self.nim, self.token, self.jpg)
        self.ktm.tolak("admin01", self.admin_token, self.nim, "Foto buram, NIM tidak terbaca")
        akun = self._akun()
        self.assertEqual(akun["verification_status"], "REJECTED")
        self.assertEqual(self.ktm.info_ktm(self.nim)["alasan_tolak"],
                         "Foto buram, NIM tidak terbaca")
        baru = self.ktm.kirim_ktm(self.nim, self.token, self.jpg)
        self.assertNotEqual(lama, baru)
        self.assertFalse(os.path.exists(os.path.join(self.folder_ktm, lama)))
        akun = self._akun()
        self.assertEqual(akun["verification_status"], "PENDING")
        self.assertNotIn("ktm_alasan_tolak", akun)

    def test_admin_tidak_mengunggah_ktm(self):
        with self.assertRaises(TidakBerwenang):
            self.ktm.kirim_ktm("admin01", self.admin_token, self.jpg)


class TestReviewAdmin(DasarKTM):
    def setUp(self) -> None:
        super().setUp()
        self.ktm.kirim_ktm(self.nim, self.token, self.jpg)

    def test_admin_melihat_daftar_dan_gambar(self):
        daftar = self.ktm.daftar_mahasiswa("admin01", self.admin_token, status=["PENDING"])
        self.assertEqual([d["nim"] for d in daftar], [self.nim])
        self.assertEqual(daftar[0]["nama"], "Mahasiswa Uji")
        path = self.ktm.path_ktm("admin01", self.admin_token, self.nim)
        self.assertTrue(path.startswith(self.folder_ktm))

    def test_setujui(self):
        self.ktm.setujui("admin01", self.admin_token, self.nim)
        akun = self._akun()
        self.assertEqual(akun["verification_status"], "VERIFIED")
        self.assertEqual(akun["ktm_ditinjau_oleh"], "admin01")
        self.assertEqual(akun["ktm_riwayat"][-1]["aksi"], "SETUJUI")
        log = os.path.join(self.folder, "runtime", "activity_log.csv")
        with open(log, encoding="utf-8") as f:
            self.assertIn("KTM_DISETUJUI", f.read())

    def test_tolak_wajib_alasan(self):
        with self.assertRaises(KesalahanKTM):
            self.ktm.tolak("admin01", self.admin_token, self.nim, "  ")
        self.assertEqual(self._akun()["verification_status"], "PENDING")

    def test_mahasiswa_tidak_bisa_memakai_fungsi_admin(self):
        self._tulis_akun("19626168", "Mahasiswa Lain")
        token_lain = self.auth.masuk("19626168", PASSWORD).sesi_token
        with self.assertRaises(TidakBerwenang):
            self.ktm.setujui("19626168", token_lain, self.nim)
        with self.assertRaises(TidakBerwenang):
            self.ktm.daftar_mahasiswa("19626168", token_lain)
        with self.assertRaises(TidakBerwenang):
            self.ktm.path_ktm("19626168", token_lain, self.nim)
        self.assertEqual(self._akun()["verification_status"], "PENDING")

    def test_admin_wajib_sesi(self):
        with self.assertRaises(SesiTidakValid):
            self.ktm.setujui("admin01", "token-palsu", self.nim)

    def test_peran_dibaca_ulang_dari_file(self):
        # Admin yang diturunkan perannya langsung kehilangan akses.
        with open(self.path_akun, encoding="utf-8") as f:
            data = json.load(f)
        data["admin01"]["role"] = "user"
        with open(self.path_akun, "w", encoding="utf-8") as f:
            json.dump(data, f)
        with self.assertRaises(TidakBerwenang):
            self.ktm.setujui("admin01", self.admin_token, self.nim)

    def test_tidak_bisa_setujui_yang_bukan_pending(self):
        self.ktm.setujui("admin01", self.admin_token, self.nim)
        with self.assertRaises(StatusTidakSesuai):
            self.ktm.setujui("admin01", self.admin_token, self.nim)
        with self.assertRaises(StatusTidakSesuai):
            self.ktm.tolak("admin01", self.admin_token, self.nim, "alasan cukup")


class TestHakAkses(DasarKTM):
    def test_aturan_laporan_dan_klaim(self):
        dasar = {"role": "user", "email_verified": True}
        self.assertFalse(boleh_membuat_laporan({**dasar, "verification_status": "UNVERIFIED"}))
        self.assertFalse(boleh_membuat_laporan({**dasar, "verification_status": "REJECTED"}))
        self.assertTrue(boleh_membuat_laporan({**dasar, "verification_status": "PENDING"}))
        self.assertTrue(boleh_membuat_laporan({**dasar, "verification_status": "VERIFIED"}))
        self.assertFalse(boleh_klaim_barang({**dasar, "verification_status": "PENDING"}))
        self.assertTrue(boleh_klaim_barang({**dasar, "verification_status": "VERIFIED"}))
        self.assertFalse(boleh_membuat_laporan(
            {"role": "user", "email_verified": False, "verification_status": "VERIFIED"}))
        self.assertFalse(boleh_membuat_laporan({"role": "admin", "email_verified": True,
                                                "verification_status": "VERIFIED"}))
        self.assertTrue(perlu_unggah_ktm({"role": "user"}))
        self.assertFalse(perlu_unggah_ktm({"role": "admin"}))

    def test_layanan_izin_laporan(self):
        with self.assertRaises(TidakBerwenang):
            self.ktm.pastikan_boleh_membuat_laporan(self.nim, self.token)
        self.ktm.kirim_ktm(self.nim, self.token, self.jpg)
        self.ktm.pastikan_boleh_membuat_laporan(self.nim, self.token)
        with self.assertRaises(TidakBerwenang):
            self.ktm.pastikan_boleh_klaim(self.nim, self.token)
        self.ktm.setujui("admin01", self.admin_token, self.nim)
        self.ktm.pastikan_boleh_klaim(self.nim, self.token)
        with self.assertRaises(SesiTidakValid):
            self.ktm.pastikan_boleh_membuat_laporan(self.nim, "")


class TestSengketaNIM(DasarKTM):
    def setUp(self) -> None:
        super().setUp()
        self.ktm.kirim_ktm(self.nim, self.token, self.jpg)
        self.ktm.setujui("admin01", self.admin_token, self.nim)

    def test_sengketa_membekukan_hak(self):
        self.ktm.buka_sengketa("admin01", self.admin_token, self.nim, "Pemilik asli melapor")
        with self.assertRaises(TidakBerwenang):
            self.ktm.pastikan_boleh_membuat_laporan(self.nim, self.token)
        with self.assertRaises(TidakBerwenang):
            self.ktm.pastikan_boleh_klaim(self.nim, self.token)
        daftar = self.ktm.daftar_mahasiswa("admin01", self.admin_token, hanya_sengketa=True)
        self.assertEqual([d["nim"] for d in daftar], [self.nim])

    def test_pertahankan_akun(self):
        self.ktm.buka_sengketa("admin01", self.admin_token, self.nim, "Pemilik asli melapor")
        self.ktm.pertahankan_akun("admin01", self.admin_token, self.nim, "KTM fisik dicek, sah")
        self.ktm.pastikan_boleh_klaim(self.nim, self.token)

    def test_lepaskan_wajib_sengketa_dulu(self):
        with self.assertRaises(StatusTidakSesuai):
            self.ktm.lepaskan_nim("admin01", self.admin_token, self.nim, "langsung lepas")
        self.assertIsNotNone(self._akun())

    def test_lepaskan_nim_mengarsipkan_akun(self):
        nama_file = self._akun()["ktm_file"]
        self.ktm.buka_sengketa("admin01", self.admin_token, self.nim, "Pemilik asli melapor")
        self.ktm.lepaskan_nim("admin01", self.admin_token, self.nim, "Terbukti bukan pemilik")
        self.assertIsNone(self._akun())
        self.assertFalse(os.path.exists(os.path.join(self.folder_ktm, nama_file)))
        with open(os.path.join(self.folder, "private", "arsip_sengketa_nim.json"),
                  encoding="utf-8") as f:
            arsip = json.load(f)
        self.assertEqual(arsip["akun"][0]["nim"], self.nim)
        self.assertNotIn("hash", arsip["akun"][0])
        self.assertNotIn("salt", arsip["akun"][0])
        with self.assertRaises(SesiTidakValid):
            self.ktm.pastikan_boleh_membuat_laporan(self.nim, self.token)

    def test_admin_tidak_bisa_menyentuh_admin_lain(self):
        with self.assertRaises(TidakBerwenang):
            self.ktm.buka_sengketa("admin01", self.admin_token, "admin01", "uji diri sendiri")


class TestBootstrapAdmin(DasarKTM):
    def test_tidak_ada_kredensial_bawaan(self):
        import temuin_admin

        with open(temuin_admin.__file__, encoding="utf-8") as f:
            isi = f.read()
        self.assertNotIn(PASSWORD_ADMIN, isi)

    def test_admin_kedua_wajib_persetujuan(self):
        with self.assertRaises(BootstrapGagal):
            buat_admin(self.auth, "admin02", "Admin Dua", PASSWORD_ADMIN, PASSWORD_ADMIN)
        with self.assertRaises(BootstrapGagal):
            buat_admin(self.auth, "admin02", "Admin Dua", PASSWORD_ADMIN, PASSWORD_ADMIN,
                       "admin01", "password-salah-sekali-panjang")
        with self.assertRaises(BootstrapGagal):
            buat_admin(self.auth, "admin02", "Admin Dua", PASSWORD_ADMIN, PASSWORD_ADMIN,
                       self.nim, PASSWORD)
        buat_admin(self.auth, "admin02", "Admin Dua", PASSWORD_ADMIN, PASSWORD_ADMIN,
                   "admin01", PASSWORD_ADMIN)
        self.assertEqual(self._akun("admin02")["role"], "admin")

    def test_validasi_id_dan_password(self):
        with tempfile.TemporaryDirectory() as tmp:
            auth = LayananAuth(
                os.path.join(tmp, "akun.json"),
                PenyimpananOTP(os.path.join(tmp, "otp.json")),
                PengirimPalsu(),
            )
            with self.assertRaises(BootstrapGagal):
                buat_admin(auth, "12345678", "Admin", PASSWORD_ADMIN, PASSWORD_ADMIN)
            with self.assertRaises(BootstrapGagal):
                buat_admin(auth, "admin01", "Admin", "pendek", "pendek")
            buat_admin(auth, "admin01", "Admin", PASSWORD_ADMIN, PASSWORD_ADMIN)
            with open(os.path.join(tmp, "akun.json"), encoding="utf-8") as f:
                akun = json.load(f)["admin01"]
            self.assertNotIn(PASSWORD_ADMIN, json.dumps(akun))

    def test_cli_menolak_tanpa_terminal(self):
        import temuin_admin

        with mock.patch("sys.stdin") as stdin:
            stdin.isatty.return_value = False
            self.assertEqual(temuin_admin.main(["buat-admin"]), 2)


class TestEntryPointDemo(unittest.TestCase):
    def test_main_tidak_punya_demo_tanpa_login(self):
        path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "temuin_main.py")
        with open(path, encoding="utf-8") as f:
            isi = f.read()
        bagian_main = isi.split('if __name__ == "__main__":', 1)[1]
        self.assertNotIn("jalankan_main_menu(", bagian_main)
        self.assertIn("sys.exit", bagian_main)


if __name__ == "__main__":
    unittest.main()

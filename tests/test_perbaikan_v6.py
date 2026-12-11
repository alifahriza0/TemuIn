import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from PIL import Image

from temuin_auth import LayananAuth
from temuin_klaim import LayananKlaim
from temuin_ktm import LayananKTM, TidakBerwenang
from temuin_main import baca_waktu_kejadian, status_laporan

PW = "PasswordUji2026!"


class PerbaikanV6Test(unittest.TestCase):
    def test_waktu_kejadian(self):
        self.assertEqual(baca_waktu_kejadian("1/12/2025 08:30"), "01/12/25 08.30")
        self.assertEqual(baca_waktu_kejadian("01/12/25"), "01/12/25 00.00")
        self.assertTrue(baca_waktu_kejadian(""))
        besok = (datetime.now() + timedelta(days=1)).strftime("%d/%m/%Y")
        for salah in ("kemarin", "32/01/25", besok):
            self.assertIsNone(baca_waktu_kejadian(salah))

    def test_kecocokan_butuh_kata_yang_sama(self):
        aduan = {"kategori": "Elektronik", "keyword": "Laptop Lenovo"}
        lain = [{"kategori": "Elektronik", "keyword": "Kalkulator Casio"}]
        mirip = [{"kategori": "Elektronik", "keyword": "laptop hitam"}]
        self.assertEqual(status_laporan("Aduan", aduan, lain)[0], "Masih dicari")
        self.assertEqual(status_laporan("Aduan", aduan, mirip)[0], "Ada kecocokan")

    def test_hubungi_pemilik_barang_hilang(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        folder = Path(temp.name)
        foto = str(folder / "ktm.png"); Image.new("RGB", (400, 400), "red").save(foto)
        auth = LayananAuth(str(folder / "akun.json"))
        layanan = LayananKlaim(auth, LayananKTM(auth), str(folder))
        token = {}
        for nim, kontak in (("10000001", "81200000001"), ("10000002", "81200000002")):
            auth.daftar_akun("Mahasiswa Uji", nim, kontak, PW, PW, foto)
            token[nim] = auth.masuk(nim, PW).sesi_token
        aduan = layanan.buat_laporan("10000001", token["10000001"], "Aduan", {"keyword": "Tumbler"})
        url = layanan.tautan_whatsapp_aduan("10000002", token["10000002"], aduan["ID"])
        self.assertTrue(url.startswith("https://wa.me/6281200000001?"))
        with self.assertRaises(TidakBerwenang):
            layanan.tautan_whatsapp_aduan("10000001", token["10000001"], aduan["ID"])


if __name__ == "__main__":
    unittest.main()

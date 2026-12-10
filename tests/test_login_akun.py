import tempfile
import unittest
from pathlib import Path

from temuin_auth import (AkunBelumTerdaftar, AkunTerkunci, KredensialSalah,
                         LayananAuth, _tulis_json_atomic, hash_password)

PASSWORD = 'PasswordUji2026!'
NIM = '10000001'


class LoginAkunTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = str(Path(temp.name) / 'akun.json')
        self.auth = LayananAuth(self.path, detik_sekarang=lambda: 1000)
        akun = {'nama': 'Mahasiswa Uji', 'kontak': '+6281234567890',
                'salt': '11' * 16, 'hash': hash_password(PASSWORD, '11' * 16),
                'role': 'user', 'account_id': '12345678-1234-4123-8123-123456789abc'}
        _tulis_json_atomic(self.path, {NIM: akun})

    def test_nim_belum_terdaftar_diarahkan_ke_register(self):
        with self.assertRaises(AkunBelumTerdaftar) as ctx:
            self.auth.masuk('10000099', PASSWORD)
        self.assertIn('register', str(ctx.exception).lower())

    def test_nim_belum_terdaftar_tidak_dihitung_gagal(self):
        for _ in range(10):
            with self.assertRaises(AkunBelumTerdaftar):
                self.auth.masuk('10000099', PASSWORD)
        self.assertEqual(self.auth.sisa_kunci('10000099'), 0)

    def test_password_salah_tetap_kredensial_salah_dan_terkunci(self):
        for _ in range(4):
            with self.assertRaises(KredensialSalah):
                self.auth.masuk(NIM, 'salah-salah')
        with self.assertRaises(AkunTerkunci):
            self.auth.masuk(NIM, 'salah-salah')

    def test_login_berhasil(self):
        self.assertEqual(self.auth.masuk(NIM, PASSWORD).nim, NIM)


if __name__ == '__main__':
    unittest.main()

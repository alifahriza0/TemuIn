"""Pengujian aturan validasi pendaftaran. Semua data fiktif."""

from __future__ import annotations

import unittest

from temuin_validation import (
    MIN_PASSWORD,
    normalisasi_email,
    normalisasi_telepon,
    validasi_email,
    validasi_nama,
    validasi_nim,
    validasi_password,
    validasi_registrasi,
    validasi_telepon,
)


class UjiValidasi(unittest.TestCase):
    def test_nim_valid_dan_tidak_valid(self) -> None:
        self.assertIsNone(validasi_nim("19626166"))
        self.assertIsNone(validasi_nim("00000001"))
        for nilai in ("1962616", "196261666", "1962616a", "1962 616", "１２３４５６７８", ""):
            self.assertIsNotNone(validasi_nim(nilai), nilai)

    def test_nama_tanpa_angka(self) -> None:
        for nilai in (
            "Muhammad Rizky",
            "Aisyah Nur'aini",
            "Jean-Luc Picard",
            "Ömer Yılmaz",
            "Ni Made Ayu",
        ):
            self.assertIsNone(validasi_nama(nilai), nilai)
        self.assertIn("angka", validasi_nama("Rizky 123") or "")
        self.assertIsNotNone(validasi_nama("Rizky3"))
        self.assertIsNotNone(validasi_nama("Rizky @#$"))
        self.assertIsNotNone(validasi_nama(""))

    def test_normalisasi_telepon(self) -> None:
        self.assertEqual(normalisasi_telepon("081234567890"), "+6281234567890")
        self.assertEqual(normalisasi_telepon("+62 812-3456-7890"), "+6281234567890")
        self.assertEqual(normalisasi_telepon("6281234567890"), "+6281234567890")
        self.assertEqual(normalisasi_telepon("81234567890"), "+6281234567890")
        self.assertEqual(normalisasi_telepon("0812 3456 7890"), "+6281234567890")

    def test_telepon_tidak_valid(self) -> None:
        for nilai in ("0712345678", "0812", "abc", "+60123456789", "", "0812-abc-7890"):
            self.assertIsNone(normalisasi_telepon(nilai), nilai)
            self.assertIsNotNone(validasi_telepon(nilai), nilai)
        self.assertIsNone(validasi_telepon("081234567890"))

    def test_email(self) -> None:
        for nilai in ("nama@contoh.com", "Nama.Uji+tag@sub.contoh.co.id"):
            self.assertIsNone(validasi_email(nilai), nilai)
        for nilai in ("", "tanpa-at", "a@b", "a b@contoh.com", "a@contoh..com", "a@contoh.c"):
            self.assertIsNotNone(validasi_email(nilai), nilai)
        self.assertEqual(normalisasi_email("  Nama@Contoh.COM "), "nama@contoh.com")

    def test_password_minimal_lima_belas_dan_konfirmasi(self) -> None:
        self.assertIsNone(validasi_password("x" * MIN_PASSWORD, "x" * MIN_PASSWORD))
        self.assertIsNotNone(validasi_password("x" * (MIN_PASSWORD - 1), "x" * (MIN_PASSWORD - 1)))
        self.assertIsNotNone(validasi_password("x" * MIN_PASSWORD, "y" * MIN_PASSWORD))

    def test_registrasi_lengkap(self) -> None:
        self.assertIsNone(
            validasi_registrasi(
                "Mahasiswa Uji",
                "19626166",
                "uji@contoh.com",
                "081234567890",
                "password-yang-cukup-panjang",
                "password-yang-cukup-panjang",
            )
        )
        self.assertIsNotNone(
            validasi_registrasi(
                "Mahasiswa 9",
                "19626166",
                "uji@contoh.com",
                "081234567890",
                "password-yang-cukup-panjang",
                "password-yang-cukup-panjang",
            )
        )


if __name__ == "__main__":
    unittest.main()

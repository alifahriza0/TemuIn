"""Pengujian OTP: kedaluwarsa, percobaan, kirim ulang, dan isolasi tujuan."""

from __future__ import annotations

import json
import os
import tempfile
import unittest

from temuin_otp import (
    TUJUAN_PEMULIHAN,
    TUJUAN_REGISTRASI,
    TUJUAN_VERIFIKASI_EMAIL,
    BatasKirimTercapai,
    BatasPercobaan,
    CooldownAktif,
    OTPKedaluwarsa,
    OTPSalah,
    OTPTerpakai,
    OTPTidakDitemukan,
    PenyimpananOTP,
)


class UjiOTP(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self._tmp.name, "runtime", "otp.json")
        self.otp = PenyimpananOTP(self.path)
        self.akun = "19626166"
        self.email = "uji@contoh.com"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def terbitkan(self, sekarang: float, tujuan: str = TUJUAN_REGISTRASI) -> str:
        return self.otp.terbitkan(self.akun, self.email, tujuan, sekarang)

    def test_kode_enam_digit_dan_tidak_disimpan_terbuka(self) -> None:
        kode = self.terbitkan(0)
        self.assertRegex(kode, r"^[0-9]{6}$")
        with open(self.path, encoding="utf-8") as file:
            data = json.load(file)
        self.assertEqual(len(data["otp"]), 1)
        catatan = next(iter(data["otp"].values()))
        self.assertNotEqual(catatan["hash"], kode)
        self.assertNotIn("kode", catatan)
        self.assertNotIn(kode, json.dumps(catatan))

    def test_kode_kedaluwarsa_setelah_lima_menit(self) -> None:
        kode = self.terbitkan(0)
        with self.assertRaises(OTPKedaluwarsa):
            self.otp.verifikasi(self.akun, self.email, TUJUAN_REGISTRASI, kode, 300)

    def test_kode_salah_dan_batas_percobaan(self) -> None:
        self.terbitkan(0)
        for sisa in (4, 3, 2, 1):
            with self.assertRaises(OTPSalah) as konteks:
                self.otp.verifikasi(
                    self.akun, self.email, TUJUAN_REGISTRASI, "000000", 1
                )
            self.assertEqual(konteks.exception.sisa, sisa)
        with self.assertRaises(BatasPercobaan):
            self.otp.verifikasi(
                self.akun, self.email, TUJUAN_REGISTRASI, "000000", 2
            )
        with self.assertRaises(BatasPercobaan):
            self.otp.verifikasi(
                self.akun, self.email, TUJUAN_REGISTRASI, "000000", 3
            )

    def test_kode_sekali_pakai(self) -> None:
        kode = self.terbitkan(0)
        self.assertTrue(
            self.otp.verifikasi(self.akun, self.email, TUJUAN_REGISTRASI, kode, 1)
        )
        with self.assertRaises(OTPTerpakai):
            self.otp.verifikasi(
                self.akun, self.email, TUJUAN_REGISTRASI, kode, 2
            )

    def test_kode_baru_membatalkan_kode_lama(self) -> None:
        lama = self.terbitkan(0)
        baru = self.terbitkan(60)
        self.assertNotEqual(lama, baru)
        with self.assertRaises((OTPSalah, OTPTidakDitemukan)):
            self.otp.verifikasi(
                self.akun, self.email, TUJUAN_REGISTRASI, lama, 61
            )
        self.assertTrue(
            self.otp.verifikasi(
                self.akun, self.email, TUJUAN_REGISTRASI, baru, 61
            )
        )

    def test_jeda_kirim_ulang_enam_puluh_detik(self) -> None:
        self.terbitkan(0)
        with self.assertRaises(CooldownAktif) as konteks:
            self.terbitkan(30)
        self.assertEqual(konteks.exception.sisa, 30)
        self.terbitkan(60)

    def test_maksimal_tiga_kirim_per_lima_belas_menit(self) -> None:
        self.terbitkan(0)
        self.terbitkan(61)
        self.terbitkan(122)
        with self.assertRaises(BatasKirimTercapai):
            self.terbitkan(183)
        # Setelah jendela 15 menit, kiriman lama tidak lagi dihitung.
        self.terbitkan(901)

    def test_isolasi_tujuan(self) -> None:
        kode = self.terbitkan(0, TUJUAN_REGISTRASI)
        with self.assertRaises(OTPTidakDitemukan):
            self.otp.verifikasi(
                self.akun, self.email, TUJUAN_PEMULIHAN, kode, 1
            )
        self.assertTrue(
            self.otp.verifikasi(
                self.akun, self.email, TUJUAN_REGISTRASI, kode, 1
            )
        )

    def test_terikat_akun_dan_email(self) -> None:
        kode = self.terbitkan(0, TUJUAN_VERIFIKASI_EMAIL)
        with self.assertRaises(OTPTidakDitemukan):
            self.otp.verifikasi(
                "19626167", self.email, TUJUAN_VERIFIKASI_EMAIL, kode, 1
            )
        with self.assertRaises(OTPTidakDitemukan):
            self.otp.verifikasi(
                self.akun, "lain@contoh.com", TUJUAN_VERIFIKASI_EMAIL, kode, 1
            )

    def test_ganti_email_tidak_mereset_jeda_atau_kode_lama(self) -> None:
        lama = self.terbitkan(0)
        with self.assertRaises(CooldownAktif):
            self.otp.terbitkan(self.akun, "lain@contoh.com", TUJUAN_REGISTRASI, 10)
        baru = self.otp.terbitkan(
            self.akun, "lain@contoh.com", TUJUAN_REGISTRASI, 60
        )
        with self.assertRaises(OTPTidakDitemukan):
            self.otp.verifikasi(
                self.akun, self.email, TUJUAN_REGISTRASI, lama, 61
            )
        self.assertTrue(
            self.otp.verifikasi(
                self.akun, "lain@contoh.com", TUJUAN_REGISTRASI, baru, 61
            )
        )

    def test_sisa_cooldown(self) -> None:
        self.terbitkan(0)
        self.assertEqual(
            self.otp.sisa_cooldown(self.akun, self.email, TUJUAN_REGISTRASI, 15),
            45,
        )
        self.assertEqual(
            self.otp.sisa_cooldown(self.akun, self.email, TUJUAN_REGISTRASI, 60),
            0,
        )


if __name__ == "__main__":
    unittest.main()

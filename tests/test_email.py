"""Pengujian pengirim SMTP tanpa koneksi jaringan nyata."""

from __future__ import annotations

import smtplib
import unittest
from unittest import mock

from temuin_email import EmailGagalTerkirim, PengirimSMTP


class SMTPPalsu:
    dipakai: list["SMTPPalsu"] = []

    def __init__(self, host: str, port: int, timeout: float = 20.0) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout
        self.starttls_dipanggil = False
        self.login_dipanggil = None
        self.pesan = None
        SMTPPalsu.dipakai.append(self)

    def __enter__(self) -> "SMTPPalsu":
        return self

    def __exit__(self, *args) -> None:
        return None

    def starttls(self) -> None:
        self.starttls_dipanggil = True

    def login(self, pengguna: str, password: str) -> None:
        self.login_dipanggil = (pengguna, password)

    def send_message(self, pesan) -> None:
        self.pesan = pesan


class UjiPengirimSMTP(unittest.TestCase):
    def setUp(self) -> None:
        SMTPPalsu.dipakai.clear()

    def test_mengirim_melalui_starttls_dan_login(self) -> None:
        with mock.patch("temuin_email.smtplib.SMTP", SMTPPalsu):
            pengirim = PengirimSMTP(
                "smtp.contoh.test",
                587,
                "pengirim@contoh.test",
                "pengguna-uji",
                "password-uji",
                gunakan_tls=True,
            )
            pengirim.kirim("tujuan@contoh.test", "Subjek", "Isi email")

        self.assertEqual(len(SMTPPalsu.dipakai), 1)
        smtp = SMTPPalsu.dipakai[0]
        self.assertTrue(smtp.starttls_dipanggil)
        self.assertEqual(smtp.login_dipanggil, ("pengguna-uji", "password-uji"))
        self.assertEqual(smtp.pesan["To"], "tujuan@contoh.test")

    def test_gagal_smtp_dibungkus_tanpa_kredensial(self) -> None:
        class SMTPGagal(SMTPPalsu):
            def send_message(self, pesan) -> None:
                raise smtplib.SMTPException("ditolak")

        with mock.patch("temuin_email.smtplib.SMTP", SMTPGagal):
            pengirim = PengirimSMTP(
                "smtp.contoh.test", 587, "pengirim@contoh.test"
            )
            with self.assertRaises(EmailGagalTerkirim) as konteks:
                pengirim.kirim("tujuan@contoh.test", "Subjek", "Isi")
        self.assertNotIn("password-uji", str(konteks.exception))


if __name__ == "__main__":
    unittest.main()

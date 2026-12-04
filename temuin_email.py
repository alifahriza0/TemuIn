"""Pengiriman email untuk TemuIn.

Logika autentikasi tidak boleh bergantung pada SMTP. Modul ini menyediakan
antarmuka pengirim yang bisa diganti:

* ``PengirimSMTP`` untuk produksi, dikonfigurasi lewat environment variable.
* ``PengirimPalsu`` untuk pengujian otomatis (tidak pernah mengirim email).

Kredensial SMTP tidak pernah ditulis ke log atau ke berkas proyek.
"""

from __future__ import annotations

import os
import smtplib
from email.message import EmailMessage


class KesalahanEmail(Exception):
    """Kesalahan umum pada layanan email."""


class EmailTidakTerkonfigurasi(KesalahanEmail):
    """SMTP belum dikonfigurasi dengan lengkap."""


class EmailGagalTerkirim(KesalahanEmail):
    """SMTP sudah dikonfigurasi tetapi pengiriman gagal."""


class PengirimEmail:
    """Antarmuka pengirim email."""

    def kirim(self, kepada: str, subjek: str, isi: str) -> None:
        raise NotImplementedError


class PengirimPalsu(PengirimEmail):
    """Pengirim untuk tes. Menyimpan pesan di memori, tidak mengirim apa pun."""

    def __init__(self) -> None:
        self.terkirim: list[dict[str, str]] = []

    def kirim(self, kepada: str, subjek: str, isi: str) -> None:
        self.terkirim.append(
            {"kepada": kepada, "subjek": subjek, "isi": isi}
        )

    def kosongkan(self) -> None:
        self.terkirim.clear()


class PengirimGagal(PengirimEmail):
    """Pengirim yang selalu gagal, dipakai untuk menguji penanganan error."""

    def __init__(self, pesan: str = "Pengiriman email gagal.") -> None:
        self.pesan = pesan

    def kirim(self, kepada: str, subjek: str, isi: str) -> None:
        raise EmailGagalTerkirim(self.pesan)


def _env_aktif(nama: str, bawaan: bool = False) -> bool:
    nilai = os.environ.get(nama)
    if nilai is None:
        return bawaan
    return nilai.strip().lower() in {"1", "true", "ya", "yes", "on"}


def konfigurasi_smtp_lengkap() -> bool:
    """True bila host dan alamat pengirim sudah diisi."""
    return bool(
        os.environ.get("TEMUIN_SMTP_HOST", "").strip()
        and os.environ.get("TEMUIN_SMTP_FROM", "").strip()
    )


class PengirimSMTP(PengirimEmail):
    """Pengirim email berbasis ``smtplib``.

    Environment variable yang dibaca:

    * ``TEMUIN_SMTP_HOST`` (wajib)
    * ``TEMUIN_SMTP_PORT`` (opsional, bawaan 465 untuk SSL / 587 untuk TLS)
    * ``TEMUIN_SMTP_USERNAME`` (opsional)
    * ``TEMUIN_SMTP_PASSWORD`` (opsional)
    * ``TEMUIN_SMTP_FROM`` (wajib, alamat pengirim)
    * ``TEMUIN_SMTP_TLS`` (bawaan aktif; STARTTLS)
    * ``TEMUIN_SMTP_SSL`` (bawaan nonaktif; SMTPS)
    """

    def __init__(
        self,
        host: str,
        port: int,
        pengirim: str,
        pengguna: str = "",
        password: str = "",
        gunakan_tls: bool = True,
        gunakan_ssl: bool = False,
        timeout: float = 20.0,
    ) -> None:
        self.host = host
        self.port = int(port)
        self.pengirim = pengirim
        self.pengguna = pengguna
        self._password = password
        self.gunakan_tls = gunakan_tls
        self.gunakan_ssl = gunakan_ssl
        self.timeout = timeout

    @classmethod
    def dari_env(cls) -> "PengirimSMTP":
        host = os.environ.get("TEMUIN_SMTP_HOST", "").strip()
        alamat = os.environ.get("TEMUIN_SMTP_FROM", "").strip()
        if not host or not alamat:
            raise EmailTidakTerkonfigurasi(
                "SMTP belum dikonfigurasi. Isi TEMUIN_SMTP_HOST dan "
                "TEMUIN_SMTP_FROM pada environment."
            )

        gunakan_ssl = _env_aktif("TEMUIN_SMTP_SSL", False)
        gunakan_tls = _env_aktif("TEMUIN_SMTP_TLS", True) and not gunakan_ssl
        port_bawaan = 465 if gunakan_ssl else 587
        port_teks = os.environ.get("TEMUIN_SMTP_PORT", "").strip()
        try:
            port = int(port_teks) if port_teks else port_bawaan
        except ValueError as error:
            raise EmailTidakTerkonfigurasi(
                "TEMUIN_SMTP_PORT harus berupa angka."
            ) from error

        return cls(
            host=host,
            port=port,
            pengirim=alamat,
            pengguna=os.environ.get("TEMUIN_SMTP_USERNAME", "").strip(),
            password=os.environ.get("TEMUIN_SMTP_PASSWORD", ""),
            gunakan_tls=gunakan_tls,
            gunakan_ssl=gunakan_ssl,
        )

    def kirim(self, kepada: str, subjek: str, isi: str) -> None:
        pesan = EmailMessage()
        pesan["From"] = self.pengirim
        pesan["To"] = kepada
        pesan["Subject"] = subjek
        pesan.set_content(isi)

        try:
            if self.gunakan_ssl:
                with smtplib.SMTP_SSL(
                    self.host, self.port, timeout=self.timeout
                ) as smtp:
                    self._masuk_dan_kirim(smtp, pesan)
            else:
                with smtplib.SMTP(
                    self.host, self.port, timeout=self.timeout
                ) as smtp:
                    if self.gunakan_tls:
                        smtp.starttls()
                    self._masuk_dan_kirim(smtp, pesan)
        except (smtplib.SMTPException, OSError) as error:
            # Pesan tidak memuat kredensial atau isi OTP.
            raise EmailGagalTerkirim(
                f"Email tidak dapat dikirim melalui {self.host}."
            ) from error

    def _masuk_dan_kirim(
        self, smtp: smtplib.SMTP, pesan: EmailMessage
    ) -> None:
        if self.pengguna:
            smtp.login(self.pengguna, self._password)
        smtp.send_message(pesan)


def buat_pengirim_dari_env() -> PengirimEmail:
    """Membuat pengirim sesuai environment, atau melempar error yang jelas."""
    return PengirimSMTP.dari_env()

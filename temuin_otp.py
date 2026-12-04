"""Penyimpanan dan verifikasi OTP TemuIn.

Kode OTP enam digit dibuat dengan ``secrets`` dan disimpan sebagai hash
PBKDF2-HMAC-SHA256, bukan sebagai teks asli. Penyimpanan bersifat persisten
sehingga batas kirim tidak hilang saat aplikasi dijalankan ulang.

Semua fungsi menerima ``detik_sekarang`` opsional agar dapat diuji tanpa
menunggu waktu nyata.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import os
import secrets
import threading
import time
import uuid

from temuin_storage import pastikan_folder

ENCODING = "utf-8"

TUJUAN_REGISTRASI = "registrasi"
TUJUAN_VERIFIKASI_EMAIL = "verifikasi_email"
TUJUAN_PEMULIHAN = "pemulihan"
TUJUAN_VALID = {
    TUJUAN_REGISTRASI,
    TUJUAN_VERIFIKASI_EMAIL,
    TUJUAN_PEMULIHAN,
}

MASA_BERLAKU = 300          # 5 menit
MAKS_PERCOBAAN = 5
JEDA_KIRIM = 60             # 60 detik
JENDELA_KIRIM = 900         # 15 menit
MAKS_KIRIM = 3
ITERASI_HASH = 100_000
TOLERANSI_SIMPAN = 3600     # OTP kedaluwarsa disimpan 1 jam untuk audit


class KesalahanOTP(Exception):
    """Kesalahan umum pada penyimpanan OTP."""


class OTPTidakDitemukan(KesalahanOTP):
    """Tidak ada OTP aktif yang cocok."""


class OTPKedaluwarsa(KesalahanOTP):
    """Kode OTP sudah melewati masa berlaku."""


class OTPTerpakai(KesalahanOTP):
    """Kode OTP sudah pernah dipakai."""


class OTPSalah(KesalahanOTP):
    """Kode OTP tidak cocok; menyimpan sisa percobaan."""

    def __init__(self, sisa: int) -> None:
        self.sisa = sisa
        super().__init__(f"Kode OTP salah. Sisa percobaan: {sisa}.")


class BatasPercobaan(KesalahanOTP):
    """Batas lima percobaan verifikasi sudah tercapai."""


class CooldownAktif(KesalahanOTP):
    """Pengiriman ulang masih dalam masa jeda."""

    def __init__(self, sisa: int) -> None:
        self.sisa = sisa
        super().__init__(f"Tunggu {sisa} detik sebelum mengirim ulang.")


class BatasKirimTercapai(KesalahanOTP):
    """Sudah tiga kali kirim dalam 15 menit."""

    def __init__(self, sisa: int) -> None:
        self.sisa = sisa
        super().__init__(
            f"Batas pengiriman tercapai. Coba lagi dalam {sisa} detik."
        )


def _hash_kode(kode: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256", kode.encode(ENCODING), bytes.fromhex(salt), ITERASI_HASH
    ).hex()


def _bukti_penyimpanan_kosong() -> dict:
    return {"versi": 1, "otp": {}, "kirim": {}}


class PenyimpananOTP:
    """Penyimpanan OTP berbasis JSON dengan penulisan atomik."""

    def __init__(self, path: str) -> None:
        self.path = path
        self._kunci = threading.RLock()

    # ------------------------------------------------------------------
    # Baca/tulis
    # ------------------------------------------------------------------
    def _baca(self) -> dict:
        if not os.path.isfile(self.path):
            return _bukti_penyimpanan_kosong()
        try:
            with open(self.path, encoding=ENCODING) as file:
                data = json.load(file)
        except (OSError, ValueError) as error:
            raise KesalahanOTP(
                "Penyimpanan OTP tidak dapat dibaca."
            ) from error

        if not isinstance(data, dict):
            raise KesalahanOTP("Format penyimpanan OTP tidak valid.")
        if not isinstance(data.get("otp"), dict):
            data["otp"] = {}
        if not isinstance(data.get("kirim"), dict):
            data["kirim"] = {}
        data.setdefault("versi", 1)
        return data

    def _tulis(self, data: dict) -> None:
        pastikan_folder(self.path)
        sementara = f"{self.path}.tmp-{uuid.uuid4().hex}"
        try:
            with open(sementara, "w", encoding=ENCODING) as file:
                json.dump(data, file, indent=2, ensure_ascii=False)
                file.write("\n")
                file.flush()
                os.fsync(file.fileno())
            os.replace(sementara, self.path)
        except Exception:
            try:
                os.remove(sementara)
            except OSError:
                pass
            raise

    @staticmethod
    def _kunci_kirim(akun: str, email: str, tujuan: str) -> str:
        # Batas kirim dihitung per akun dan tujuan, bukan per alamat email,
        # agar mengganti alamat email tidak mereset jeda/kuota pengiriman.
        return f"{akun}|{tujuan}"

    @staticmethod
    def _bersihkan(data: dict, sekarang: float) -> None:
        """Membuang OTP lama yang sudah tidak mungkin dipakai."""
        for identitas, catatan in list(data["otp"].items()):
            if not isinstance(catatan, dict):
                data["otp"].pop(identitas, None)
                continue
            kedaluwarsa = float(catatan.get("kedaluwarsa", 0) or 0)
            terpakai = bool(catatan.get("terpakai"))
            dibuat = float(catatan.get("dibuat", 0) or 0)
            if kedaluwarsa < sekarang - TOLERANSI_SIMPAN:
                data["otp"].pop(identitas, None)
            elif terpakai and dibuat < sekarang - 86400:
                data["otp"].pop(identitas, None)

        for kunci, catatan in list(data["kirim"].items()):
            if not isinstance(catatan, dict):
                data["kirim"].pop(kunci, None)
                continue
            waktu = [
                float(nilai)
                for nilai in catatan.get("waktu", [])
                if isinstance(nilai, (int, float))
                and float(nilai) >= sekarang - JENDELA_KIRIM
            ]
            if waktu:
                catatan["waktu"] = waktu
            else:
                data["kirim"].pop(kunci, None)

    @staticmethod
    def _cari_otp(
        data: dict, akun: str, email: str, tujuan: str
    ) -> tuple[str, dict] | tuple[None, None]:
        kandidat: list[tuple[str, dict]] = []
        for identitas, catatan in data["otp"].items():
            if not isinstance(catatan, dict):
                continue
            if (
                catatan.get("akun") == akun
                and catatan.get("email") == email
                and catatan.get("tujuan") == tujuan
            ):
                kandidat.append((identitas, catatan))
        if not kandidat:
            return None, None
        kandidat.sort(key=lambda item: float(item[1].get("dibuat", 0) or 0))
        return kandidat[-1]

    # ------------------------------------------------------------------
    # API
    # ------------------------------------------------------------------
    def terbitkan(
        self,
        akun: str,
        email: str,
        tujuan: str,
        detik_sekarang: float | None = None,
    ) -> str:
        """Menerbitkan OTP baru dan mengembalikan kode enam digit.

        OTP sebelumnya untuk akun/email/tujuan yang sama dibatalkan.
        """
        if tujuan not in TUJUAN_VALID:
            raise KesalahanOTP("Tujuan OTP tidak valid.")
        if not akun or not email:
            raise KesalahanOTP("Akun dan email wajib diisi.")

        sekarang = time.time() if detik_sekarang is None else float(detik_sekarang)
        with self._kunci:
            data = self._baca()
            self._bersihkan(data, sekarang)

            kunci = self._kunci_kirim(akun, email, tujuan)
            catatan_kirim = data["kirim"].setdefault(kunci, {"waktu": []})
            waktu_kirim = [
                float(nilai) for nilai in catatan_kirim.get("waktu", [])
            ]

            if waktu_kirim:
                sisa = JEDA_KIRIM - (sekarang - max(waktu_kirim))
                if sisa > 0:
                    raise CooldownAktif(max(1, math.ceil(sisa)))

            if len(waktu_kirim) >= MAKS_KIRIM:
                sisa = JENDELA_KIRIM - (sekarang - min(waktu_kirim))
                raise BatasKirimTercapai(max(1, math.ceil(sisa)))

            # Kode lama tidak boleh tetap berlaku setelah kode baru terbit,
            # termasuk bila alamat email baru saja diganti.
            for identitas, catatan in list(data["otp"].items()):
                if not isinstance(catatan, dict):
                    continue
                if (
                    catatan.get("akun") == akun
                    and catatan.get("tujuan") == tujuan
                ):
                    data["otp"].pop(identitas, None)

            kode = f"{secrets.randbelow(1_000_000):06d}"
            salt = secrets.token_bytes(16).hex()
            identitas = uuid.uuid4().hex

            data["otp"][identitas] = {
                "akun": akun,
                "email": email,
                "tujuan": tujuan,
                "salt": salt,
                "hash": _hash_kode(kode, salt),
                "dibuat": sekarang,
                "kedaluwarsa": sekarang + MASA_BERLAKU,
                "percobaan": 0,
                "terpakai": False,
            }
            waktu_kirim.append(sekarang)
            catatan_kirim["waktu"] = waktu_kirim
            data["kirim"][kunci] = catatan_kirim

            self._tulis(data)
            return kode

    def verifikasi(
        self,
        akun: str,
        email: str,
        tujuan: str,
        kode: str,
        detik_sekarang: float | None = None,
    ) -> bool:
        """Memverifikasi OTP sekali pakai.

        Melempar ``OTPSalah``/``BatasPercobaan`` bila kode tidak cocok,
        ``OTPKedaluwarsa`` bila lewat lima menit, dan ``OTPTerpakai`` bila
        kode sudah dipakai.
        """
        if tujuan not in TUJUAN_VALID:
            raise KesalahanOTP("Tujuan OTP tidak valid.")

        sekarang = time.time() if detik_sekarang is None else float(detik_sekarang)
        with self._kunci:
            data = self._baca()
            self._bersihkan(data, sekarang)
            identitas, catatan = self._cari_otp(data, akun, email, tujuan)
            if not identitas or not catatan:
                raise OTPTidakDitemukan(
                    "Kode OTP tidak ditemukan atau sudah tidak berlaku."
                )
            if bool(catatan.get("terpakai")):
                raise OTPTerpakai("Kode OTP sudah pernah digunakan.")
            if sekarang >= float(catatan.get("kedaluwarsa", 0) or 0):
                raise OTPKedaluwarsa("Kode OTP sudah kedaluwarsa.")
            if int(catatan.get("percobaan", 0) or 0) >= MAKS_PERCOBAAN:
                raise BatasPercobaan(
                    "Batas percobaan OTP tercapai. Minta kode baru."
                )

            cocok = hmac.compare_digest(
                str(catatan.get("hash", "")),
                _hash_kode(str(kode or ""), str(catatan.get("salt", ""))),
            )
            if not cocok:
                catatan["percobaan"] = int(catatan.get("percobaan", 0) or 0) + 1
                sisa = MAKS_PERCOBAAN - catatan["percobaan"]
                self._tulis(data)
                if sisa <= 0:
                    raise BatasPercobaan(
                        "Batas percobaan OTP tercapai. Minta kode baru."
                    )
                raise OTPSalah(sisa)

            catatan["terpakai"] = True
            self._tulis(data)
            return True

    def sisa_cooldown(
        self,
        akun: str,
        email: str,
        tujuan: str,
        detik_sekarang: float | None = None,
    ) -> int:
        """Sisa detik sebelum boleh mengirim ulang; 0 bila sudah boleh."""
        sekarang = time.time() if detik_sekarang is None else float(detik_sekarang)
        with self._kunci:
            data = self._baca()
            self._bersihkan(data, sekarang)
            catatan = data["kirim"].get(self._kunci_kirim(akun, email, tujuan))
            if not isinstance(catatan, dict):
                return 0
            waktu = [
                float(nilai)
                for nilai in catatan.get("waktu", [])
                if isinstance(nilai, (int, float))
            ]
            if not waktu:
                return 0
            sisa = JEDA_KIRIM - (sekarang - max(waktu))
            return max(0, math.ceil(sisa))

    def batalkan(
        self,
        akun: str,
        email: str,
        tujuan: str,
    ) -> None:
        """Membatalkan OTP aktif tanpa menghapus riwayat batas kirim."""
        with self._kunci:
            data = self._baca()
            for identitas, catatan in list(data["otp"].items()):
                if not isinstance(catatan, dict):
                    continue
                if (
                    catatan.get("akun") == akun
                    and catatan.get("email") == email
                    and catatan.get("tujuan") == tujuan
                ):
                    data["otp"].pop(identitas, None)
            self._tulis(data)

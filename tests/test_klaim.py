"""Pengujian Phase 4: klaim barang, serah terima, pembatalan, identitas akun.

Semua akun, laporan, dan klaim dibuat sintetis di direktori sementara.
Tidak ada data asli, email sungguhan, atau migrasi pada data asli.
"""

from __future__ import annotations

import csv
import json
import os
import re
import tempfile
import unittest
import uuid
from unittest import mock

import temuin_klaim
from temuin_admin import buat_admin
from temuin_auth import LayananAuth, SesiTidakValid, hash_password
from temuin_email import PengirimPalsu
from temuin_klaim import (
    DIAJUKAN,
    DIBATALKAN,
    DISETUJUI,
    DITOLAK,
    LAPORAN_AKTIF,
    LAPORAN_MENUNGGU,
    LAPORAN_SELESAI,
    PEMBATALAN_DIAJUKAN,
    SELESAI,
    LayananKlaim,
    tampilan_publik,
)
from temuin_ktm import KesalahanKTM, LayananKTM, StatusTidakSesuai, TidakBerwenang
from temuin_otp import PenyimpananOTP
from temuin_storage import TransaksiBerkas, baca_csv, tulis_csv_pertahankan_kolom

PASSWORD = "password-yang-cukup-panjang"
PASSWORD_ADMIN = "admin-password-sangat-panjang"
BUKTI = "Ada stiker kucing di bawah casing dan goresan di sudut kiri"

PENEMU, KLAIMAN, KLAIMAN2, PETUGAS, LAIN, BELUM_KTM = (
    "19600001", "19600002", "19600003", "19600004", "19600005", "19600006")


class DasarKlaim(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = self._tmp.name
        self.path_akun = os.path.join(self.folder, "akun.json")
        self.pengirim = PengirimPalsu()
        self.auth = LayananAuth(
            self.path_akun,
            PenyimpananOTP(os.path.join(self.folder, "runtime", "otp.json")),
            self.pengirim,
            path_security=os.path.join(self.folder, "runtime", "security.json"),
            path_pending=os.path.join(self.folder, "runtime", "pending.json"),
        )
        self.ktm = LayananKTM(self.auth)
        for nim in (PENEMU, KLAIMAN, KLAIMAN2, PETUGAS, LAIN):
            self._tulis_akun(nim, f"Mahasiswa {nim}", status="VERIFIED")
        self._tulis_akun(BELUM_KTM, "Belum KTM", status="UNVERIFIED")
        buat_admin(self.auth, "admin01", "Admin Uji", PASSWORD_ADMIN, PASSWORD_ADMIN)
        self.token = {nim: self.auth.masuk(nim, PASSWORD).sesi_token
                      for nim in (PENEMU, KLAIMAN, KLAIMAN2, PETUGAS, LAIN, BELUM_KTM)}
        self.admin = self.auth.masuk("admin01", PASSWORD_ADMIN).sesi_token
        self.klaim = LayananKlaim(self.auth, self.ktm, folder_data=self.folder)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    # -- helper --------------------------------------------------------------
    def _data_akun(self) -> dict:
        if not os.path.isfile(self.path_akun):
            return {}
        with open(self.path_akun, encoding="utf-8") as f:
            return json.load(f)

    def _tulis_akun(self, nim, nama, status="VERIFIED"):
        data = self._data_akun()
        salt = os.urandom(16).hex()
        data[nim] = {
            "nama": nama, "kontak": "+628111111" + nim[-4:], "email": f"{nim}@contoh.com",
            "email_verified": True, "verification_status": status, "role": "user",
            "salt": salt, "hash": hash_password(PASSWORD, salt),
        }
        with open(self.path_akun, "w", encoding="utf-8") as f:
            json.dump(data, f)

    def _aid(self, nim) -> str:
        return self._data_akun()[nim]["account_id"]

    def _lapor(self, nim=PENEMU, loc_pick="Sekretariat Ditsama") -> str:
        item = self.klaim.buat_laporan(nim, self.token[nim], "Temuan", {
            "kategori": "Elektronik", "keyword": "Laptop Uji", "deskripsi": "Laptop abu",
            "waktu": "01/12/26 10.00", "loc_found": "GKU 2", "loc_pick": loc_pick,
        })
        return item["ID"]

    def _temuan(self, report_id) -> dict:
        return next(b for b in baca_csv(self.klaim.path_temuan)[1] if b["ID"] == report_id)

    def _klaim(self, klaim_id) -> dict:
        with open(self.klaim.path_klaim, encoding="utf-8") as f:
            return json.load(f)["klaim"][klaim_id]

    def _ajukan(self, report_id, nim=KLAIMAN) -> str:
        return self.klaim.ajukan_klaim(nim, self.token[nim], report_id, BUKTI)

    def _sampai_disetujui(self):
        rid = self._lapor()
        kid = self._ajukan(rid)
        self.klaim.putuskan_klaim(PENEMU, self.token[PENEMU], kid, True)
        return rid, kid

    def _sampai_selesai(self):
        rid, kid = self._sampai_disetujui()
        self.klaim.klaiman_sudah_mengambil(KLAIMAN, self.token[KLAIMAN], kid)
        self.klaim.tandai_sudah_diambil(PENEMU, self.token[PENEMU], kid)
        return rid, kid


class TestIdentitasAkun(DasarKlaim):
    def test_registrasi_baru_mendapat_uuid4(self):
        self.auth.daftar_akun(nama="Mahasiswa Baru", nim="19600099", email="baru@contoh.com",
                              kontak="081234567890", password=PASSWORD, konfirmasi=PASSWORD)
        kode = re.search(r"\b([0-9]{6})\b", self.pengirim.terkirim[-1]["isi"]).group(1)
        akun = self.auth.verifikasi_registrasi("19600099", kode)
        self.assertEqual(uuid.UUID(akun.account_id).version, 4)
        self.assertEqual(self._aid("19600099"), akun.account_id)

    def test_akun_lama_mendapat_id_saat_login_dan_tidak_berubah(self):
        aid = self._aid(PENEMU)
        self.assertEqual(uuid.UUID(aid).version, 4)
        self.auth.masuk(PENEMU, PASSWORD)
        self.assertEqual(self._aid(PENEMU), aid)
        self.assertEqual(uuid.UUID(self._aid("admin01")).version, 4)

    def test_nim_dilepas_tidak_mewarisi_laporan_lama(self):
        rid = self._lapor()
        aid_lama = self._aid(PENEMU)
        self.ktm.buka_sengketa("admin01", self.admin, PENEMU, "Laporan pemilik NIM asli")
        self.ktm.lepaskan_nim("admin01", self.admin, PENEMU, "Akun bukan milik pemegang NIM")
        # Pemilik NIM asli mendaftar ulang dengan NIM yang sama
        self._tulis_akun(PENEMU, "Pemilik Asli", status="VERIFIED")
        token_baru = self.auth.masuk(PENEMU, PASSWORD).sesi_token
        self.assertNotEqual(self._aid(PENEMU), aid_lama)
        # Kepemilikan & riwayat lama tetap atas account_id lama
        self.assertEqual(self._temuan(rid)["owner_account_id"], aid_lama)
        self.assertEqual(self.klaim.ringkasan_saya(PENEMU, token_baru)["laporan"], [])
        kid = self._ajukan(rid)
        with self.assertRaises(TidakBerwenang):
            self.klaim.putuskan_klaim(PENEMU, token_baru, kid, True)
        with open(os.path.join(self.folder, "private", "arsip_sengketa_nim.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["akun"][0]["account_id"], aid_lama)

    def test_laporan_lama_tanpa_owner_tidak_ditetapkan_otomatis(self):
        tulis_csv_pertahankan_kolom(self.klaim.path_temuan, [{
            "nama_lengkap": "Lama", "nim": LAIN, "ID": "LLAMA1", "keyword": "Payung",
            "loc_pick": "GKU 1", "status": "Aktif"}], temuin_klaim.KOLOM_PELAPORAN)
        self.assertEqual(self.klaim.ringkasan_saya(LAIN, self.token[LAIN])["laporan"], [])
        kid = self._ajukan("LLAMA1")
        with self.assertRaises(TidakBerwenang):  # NIM sama tidak memberi hak penemu
            self.klaim.putuskan_klaim(LAIN, self.token[LAIN], kid, True)
        self.klaim.hubungkan_laporan_lama("admin01", self.admin, "Temuan", "LLAMA1", LAIN)
        self.assertEqual(self._temuan("LLAMA1")["owner_account_id"], self._aid(LAIN))


class TestKlaimDanOtorisasi(DasarKlaim):
    def test_laporan_baru_dimiliki_akun_login(self):
        rid = self._lapor()
        item = self._temuan(rid)
        self.assertEqual(item["owner_account_id"], self._aid(PENEMU))
        self.assertEqual(item["nim"], PENEMU)
        self.assertEqual(item["status"], LAPORAN_AKTIF)

    def test_klaim_ditolak_untuk_yang_tidak_berhak(self):
        rid = self._lapor()
        with self.assertRaises(TidakBerwenang):
            self._ajukan(rid, BELUM_KTM)
        with self.assertRaises(TidakBerwenang):
            self._ajukan(rid, PENEMU)  # tidak boleh klaim laporan sendiri
        with self.assertRaises(KesalahanKTM):
            self.klaim.ajukan_klaim(KLAIMAN, self.token[KLAIMAN], rid, "pendek")
        with self.assertRaises(SesiTidakValid):
            self.klaim.ajukan_klaim(KLAIMAN, "token-palsu", rid, BUKTI)
        self.ktm.buka_sengketa("admin01", self.admin, KLAIMAN, "Sengketa NIM uji")
        with self.assertRaises(TidakBerwenang):
            self._ajukan(rid)

    def test_klaim_menyimpan_id_dan_waktu(self):
        rid = self._lapor()
        kid = self._ajukan(rid)
        k = self._klaim(kid)
        self.assertEqual(uuid.UUID(kid).version, 4)
        self.assertEqual(k["report_id"], rid)
        self.assertEqual(k["claimant_account_id"], self._aid(KLAIMAN))
        self.assertEqual(k["finder_account_id"], self._aid(PENEMU))
        self.assertEqual(k["status"], DIAJUKAN)
        self.assertTrue(k["dibuat"])
        with self.assertRaises(StatusTidakSesuai):
            self._ajukan(rid)  # klaim ganda oleh orang yang sama

    def test_persetujuan_hanya_penemu_atau_petugas(self):
        rid = self._lapor()
        kid = self._ajukan(rid)
        for nim in (KLAIMAN, LAIN, PETUGAS):
            with self.assertRaises(TidakBerwenang):
                self.klaim.putuskan_klaim(nim, self.token[nim], kid, True)
        with self.assertRaises(TidakBerwenang):  # admin bukan penemu/petugas
            self.klaim.putuskan_klaim("admin01", self.admin, kid, True)
        self.klaim.tetapkan_petugas("admin01", self.admin, PETUGAS, ["GKU 1"])
        with self.assertRaises(TidakBerwenang):  # petugas lokasi lain
            self.klaim.putuskan_klaim(PETUGAS, self.token[PETUGAS], kid, True)
        with self.assertRaises(KesalahanKTM):  # tolak wajib beralasan
            self.klaim.putuskan_klaim(PENEMU, self.token[PENEMU], kid, False, "")
        self.klaim.putuskan_klaim(PENEMU, self.token[PENEMU], kid, False, "Ciri tidak cocok")
        self.assertEqual(self._klaim(kid)["status"], DITOLAK)
        self.assertEqual(self._temuan(rid)["status"], LAPORAN_AKTIF)

    def test_penetapan_petugas_hanya_admin(self):
        with self.assertRaises(TidakBerwenang):
            self.klaim.tetapkan_petugas(PENEMU, self.token[PENEMU], PETUGAS, ["DITSAMA"])
        with self.assertRaises(KesalahanKTM):
            self.klaim.tetapkan_petugas("admin01", self.admin, PETUGAS, ["Kantin Rahasia"])
        self.klaim.tetapkan_petugas("admin01", self.admin, PETUGAS, ["DITSAMA"])
        self.assertEqual(self.klaim.lokasi_petugas(self._aid(PETUGAS)), ["DITSAMA"])
        self.klaim.cabut_petugas("admin01", self.admin, PETUGAS)
        self.assertEqual(self.klaim.lokasi_petugas(self._aid(PETUGAS)), [])

    def test_tidak_ada_dua_klaim_berhasil(self):
        rid = self._lapor()
        k1, k2 = self._ajukan(rid, KLAIMAN), self._ajukan(rid, KLAIMAN2)
        self.klaim.putuskan_klaim(PENEMU, self.token[PENEMU], k1, True)
        with self.assertRaises(StatusTidakSesuai):
            self.klaim.putuskan_klaim(PENEMU, self.token[PENEMU], k2, True)
        with self.assertRaises(StatusTidakSesuai):
            self._ajukan(rid, LAIN)  # barang sudah menunggu pengambilan
        self.assertEqual(self._temuan(rid)["status"], LAPORAN_MENUNGGU)
        self.assertEqual(self._temuan(rid)["transaksi_id"], k1)


class TestPengambilan(DasarKlaim):
    def test_urutan_konfirmasi_pengambilan(self):
        rid, kid = self._sampai_disetujui()
        with self.assertRaises(StatusTidakSesuai):  # klaiman belum konfirmasi
            self.klaim.tandai_sudah_diambil(PENEMU, self.token[PENEMU], kid)
        with self.assertRaises(TidakBerwenang):
            self.klaim.klaiman_sudah_mengambil(LAIN, self.token[LAIN], kid)
        self.klaim.klaiman_sudah_mengambil(KLAIMAN, self.token[KLAIMAN], kid)
        with self.assertRaises(TidakBerwenang):  # klaiman tidak bisa menutup laporan
            self.klaim.tandai_sudah_diambil(KLAIMAN, self.token[KLAIMAN], kid)
        self.assertEqual(self._temuan(rid)["status"], LAPORAN_MENUNGGU)
        self.klaim.tandai_sudah_diambil(PENEMU, self.token[PENEMU], kid)
        self.assertEqual(self._klaim(kid)["status"], SELESAI)
        self.assertEqual(self._temuan(rid)["status"], LAPORAN_SELESAI)

    def test_klaim_lain_ditolak_otomatis_saat_selesai(self):
        rid = self._lapor()
        k1, k2 = self._ajukan(rid, KLAIMAN), self._ajukan(rid, KLAIMAN2)
        self.klaim.putuskan_klaim(PENEMU, self.token[PENEMU], k1, True)
        self.klaim.klaiman_sudah_mengambil(KLAIMAN, self.token[KLAIMAN], k1)
        self.klaim.tandai_sudah_diambil(PENEMU, self.token[PENEMU], k1)
        self.assertEqual(self._klaim(k2)["status"], DITOLAK)

    def test_petugas_menangani_tanpa_penemu(self):
        self.klaim.tetapkan_petugas("admin01", self.admin, PETUGAS, ["DITSAMA"])
        rid = self._lapor(loc_pick="Sekretariat Ditsama")
        kid = self._ajukan(rid)
        self.klaim.putuskan_klaim(PETUGAS, self.token[PETUGAS], kid, True)
        self.klaim.klaiman_sudah_mengambil(KLAIMAN, self.token[KLAIMAN], kid)
        self.klaim.tandai_sudah_diambil(PETUGAS, self.token[PETUGAS], kid)
        k = self._klaim(kid)
        self.assertEqual(k["status"], SELESAI)
        self.assertEqual(k["diserahkan"]["peran"], "petugas")

    def test_riwayat_transaksi_bersama_dan_privasi(self):
        rid, kid = self._sampai_selesai()
        r_penemu = self.klaim.ringkasan_saya(PENEMU, self.token[PENEMU])
        r_klaiman = self.klaim.ringkasan_saya(KLAIMAN, self.token[KLAIMAN])
        r_lain = self.klaim.ringkasan_saya(LAIN, self.token[LAIN])
        self.assertEqual([k["id"] for k in r_penemu["riwayat"]], [kid])
        self.assertEqual([k["id"] for k in r_klaiman["riwayat"]], [kid])
        self.assertEqual(r_penemu["riwayat"][0]["riwayat"], r_klaiman["riwayat"][0]["riwayat"])
        self.assertEqual(r_penemu["riwayat"][0]["bukti"], BUKTI)
        self.assertIn(KLAIMAN, r_penemu["riwayat"][0]["klaiman"])
        self.assertNotIn("klaiman", r_klaiman["klaim_saya"][0])
        self.assertTrue(all(not r_lain[kunci] for kunci in r_lain))
        publik = tampilan_publik(self._temuan(rid))
        self.assertNotIn("kontak", publik)
        self.assertNotIn(PENEMU, json.dumps(publik))
        with open(self.klaim.path_temuan, encoding="utf-8") as f:
            self.assertNotIn(BUKTI, f.read())
        self.assertTrue(self.klaim.path_klaim.startswith(os.path.join(self.folder, "private")))


class TestPembukaanKembali(DasarKlaim):
    def test_alur_pembatalan_status_selesai(self):
        rid, kid = self._sampai_selesai()
        with self.assertRaises(KesalahanKTM):
            self.klaim.ajukan_pembatalan(KLAIMAN, self.token[KLAIMAN], kid, "")
        with self.assertRaises(TidakBerwenang):
            self.klaim.ajukan_pembatalan(LAIN, self.token[LAIN], kid, "Bukan barang saya")
        self.klaim.ajukan_pembatalan(KLAIMAN, self.token[KLAIMAN], kid, "Ternyata bukan barang saya")
        with self.assertRaises(TidakBerwenang):  # klaiman tidak bisa konfirmasi sendiri
            self.klaim.konfirmasi_pembatalan(KLAIMAN, self.token[KLAIMAN], kid)
        self.klaim.konfirmasi_pembatalan(PENEMU, self.token[PENEMU], kid)
        k = self._klaim(kid)
        self.assertEqual(k["status"], DIBATALKAN)
        self.assertEqual([r["ke"] for r in k["riwayat"]],
                         [DIAJUKAN, DISETUJUI, DISETUJUI, SELESAI, PEMBATALAN_DIAJUKAN, DIBATALKAN])
        self.assertEqual(self._temuan(rid)["status"], LAPORAN_AKTIF)
        self.assertEqual(self._temuan(rid)["transaksi_id"], "")
        # laporan dibuka lagi dan bisa diklaim orang lain
        self._ajukan(rid, KLAIMAN2)

    def test_tolak_pembatalan_kembali_selesai(self):
        rid, kid = self._sampai_selesai()
        self.klaim.ajukan_pembatalan(KLAIMAN, self.token[KLAIMAN], kid, "Salah ambil barang")
        self.klaim.tolak_pembatalan(PENEMU, self.token[PENEMU], kid, "Barang belum dikembalikan")
        self.assertEqual(self._klaim(kid)["status"], SELESAI)
        self.assertEqual(self._temuan(rid)["status"], LAPORAN_SELESAI)

    def test_aduan_selesai_dan_buka_kembali_oleh_pemilik(self):
        aid = self.klaim.buat_laporan(KLAIMAN, self.token[KLAIMAN], "Aduan", {
            "kategori": "Kartu", "keyword": "KTM Uji", "lokasi": "GKU 1"})["ID"]
        with self.assertRaises(TidakBerwenang):
            self.klaim.selesaikan_aduan(LAIN, self.token[LAIN], aid)
        self.klaim.selesaikan_aduan(KLAIMAN, self.token[KLAIMAN], aid)
        with self.assertRaises(KesalahanKTM):
            self.klaim.buka_kembali_aduan(KLAIMAN, self.token[KLAIMAN], aid, "")
        self.klaim.buka_kembali_aduan(KLAIMAN, self.token[KLAIMAN], aid, "Ternyata belum ketemu")
        baris = baca_csv(self.klaim.path_aduan)[1]
        self.assertEqual([b["status"] for b in baris if b["ID"] == aid], [LAPORAN_AKTIF])
        with open(self.klaim.path_log, encoding="utf-8") as f:
            log = f.read()
        self.assertIn("Aktif -> Selesai", log)
        self.assertIn("Selesai -> Aktif", log)


class TestPenyimpanan(DasarKlaim):
    def _isi(self, path):
        with open(path, "rb") as f:
            return f.read()

    def test_gagal_sebagian_dipulihkan(self):
        rid = self._lapor()
        kid = self._ajukan(rid)
        sebelum = (self._isi(self.klaim.path_klaim), self._isi(self.klaim.path_temuan))
        with mock.patch.object(temuin_klaim, "catat_aktivitas", side_effect=OSError("disk penuh")):
            with self.assertRaises(OSError):
                self.klaim.putuskan_klaim(PENEMU, self.token[PENEMU], kid, True)
        self.assertEqual((self._isi(self.klaim.path_klaim), self._isi(self.klaim.path_temuan)), sebelum)
        self.assertFalse(os.path.exists(self.klaim.path_jurnal))
        self.assertEqual(self._klaim(kid)["status"], DIAJUKAN)

    def test_jurnal_tertinggal_dipulihkan_saat_mulai(self):
        rid = self._lapor()
        sebelum = self._isi(self.klaim.path_temuan)
        trx = TransaksiBerkas(self.klaim.path_jurnal, [self.klaim.path_temuan, self.klaim.path_klaim])
        trx.__enter__()  # simulasi program mati di tengah transaksi
        os.makedirs(os.path.dirname(self.klaim.path_klaim), exist_ok=True)
        with open(self.klaim.path_temuan, "w", encoding="utf-8") as f:
            f.write("rusak")
        with open(self.klaim.path_klaim, "w", encoding="utf-8") as f:
            f.write("{}")
        LayananKlaim(self.auth, self.ktm, folder_data=self.folder)
        self.assertEqual(self._isi(self.klaim.path_temuan), sebelum)
        self.assertFalse(os.path.exists(self.klaim.path_klaim))  # belum ada sebelum transaksi
        self.assertFalse(os.path.exists(self.klaim.path_jurnal))
        self.assertEqual(self._temuan(rid)["status"], LAPORAN_AKTIF)

    def test_kolom_tambahan_dipertahankan(self):
        with open(self.klaim.path_temuan, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["nama_lengkap", "nim", "ID", "keyword", "loc_pick", "status",
                        "schema_version", "catatan_legacy"])
            w.writerow(["Lama", LAIN, "LLAMA2", "Botol", "GKU 1", "Aktif", "1", "jangan hilang"])
        rid = self._lapor()
        kid = self._ajukan(rid)
        self.klaim.putuskan_klaim(PENEMU, self.token[PENEMU], kid, True)
        kolom, baris = baca_csv(self.klaim.path_temuan)
        self.assertEqual(kolom[:8], ["nama_lengkap", "nim", "ID", "keyword", "loc_pick", "status",
                                     "schema_version", "catatan_legacy"])
        self.assertIn("owner_account_id", kolom)
        lama = next(b for b in baris if b["ID"] == "LLAMA2")
        self.assertEqual((lama["catatan_legacy"], lama["schema_version"]), ("jangan hilang", "1"))
        self.assertEqual(len(baris), 2)  # tidak ada laporan yang terhapus

    def test_simpan_data_csv_aplikasi_mempertahankan_kolom(self):
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        import temuin_main

        path = os.path.join(self.folder, "x.csv")
        tulis_csv_pertahankan_kolom(path, [{"ID": "L1", "kolom_baru": "a"}], ["ID"])
        tulis_csv_pertahankan_kolom(path, [{"ID": "L1", "status": "Aktif"}], temuin_main.KOLOM_PELAPORAN)
        kolom, baris = baca_csv(path)
        self.assertEqual(kolom[:2], ["ID", "kolom_baru"])
        self.assertIn("transaksi_id", kolom)
        with mock.patch.object(temuin_main, "__file__", os.path.join(self.folder, "temuin_main.py")):
            temuin_main.simpan_data_csv([{"ID": "L9", "ekstra": "x"}], [{"ID": "A9"}])
        kolom_t, _ = baca_csv(os.path.join(self.folder, "pelaporan.csv"))
        self.assertIn("ekstra", kolom_t)
        self.assertIn("owner_account_id", kolom_t)


if __name__ == "__main__":
    unittest.main()

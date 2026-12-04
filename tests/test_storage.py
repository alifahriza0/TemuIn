"""Pengujian fondasi penyimpanan. Semua file berada di folder sementara."""

from __future__ import annotations

import os
import tempfile
import unittest
from unittest import mock

import temuin_storage as storage
from tests import fixtures


class UjiPenyimpanan(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = self._tmp.name
        self.path = os.path.join(self.folder, "contoh.csv")
        self.kolom = ["ID", "nama", "catatan"]
        self.baris = [
            {"ID": "L00001", "nama": "Uji Satu", "catatan": "baris satu"},
            {"ID": "L00002", "nama": "Uji Dua", "catatan": ""},
        ]

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_baca_dan_tulis_atomik(self) -> None:
        storage.tulis_csv_atomic(self.path, self.kolom, self.baris)
        kolom, baris = storage.baca_csv(self.path)
        self.assertEqual(kolom, self.kolom)
        self.assertEqual(baris, self.baris)

        sisa_tmp = [nama for nama in os.listdir(self.folder) if ".tmp-" in nama]
        self.assertEqual(sisa_tmp, [])

    def test_penulisan_gagal_tidak_merusak_file_lama(self) -> None:
        storage.tulis_csv_atomic(self.path, self.kolom, self.baris)
        isi_awal = storage.hitung_sha256(self.path)

        baris_rusak = [{"ID": "L00003", "nama": "Uji", "catatan": "x", "kolom_asing": "y"}]
        with self.assertRaises(storage.KesalahanData):
            storage.tulis_csv_atomic(self.path, self.kolom, baris_rusak)

        self.assertEqual(storage.hitung_sha256(self.path), isi_awal)
        _, baris = storage.baca_csv(self.path)
        self.assertEqual(baris, self.baris)

    def test_header_ganda_ditolak(self) -> None:
        with open(self.path, "w", encoding="utf-8", newline="") as file:
            file.write("ID,ID\n1,2\n")
        with self.assertRaises(storage.KesalahanData):
            storage.baca_csv(self.path)

    def test_baris_dengan_kolom_berlebih_ditolak(self) -> None:
        with open(self.path, "w", encoding="utf-8", newline="") as file:
            file.write("ID,nama\n1,Uji,kelebihan\n")
        with self.assertRaises(storage.KesalahanData):
            storage.baca_csv(self.path)

    def test_validasi_schema(self) -> None:
        storage.tulis_csv_atomic(self.path, self.kolom, self.baris)
        hasil = storage.validasi_schema(self.path, ["ID", "nama"])
        self.assertTrue(hasil["valid"])
        self.assertEqual(hasil["kolom_hilang"], [])
        self.assertEqual(hasil["kolom_tambahan"], ["catatan"])

        hasil = storage.validasi_schema(self.path, ["ID", "nim"])
        self.assertFalse(hasil["valid"])
        self.assertEqual(hasil["kolom_hilang"], ["nim"])

    def test_backup_menyalin_isi_dan_tidak_menimpa(self) -> None:
        storage.tulis_csv_atomic(self.path, self.kolom, self.baris)
        isi_awal = storage.hitung_sha256(self.path)

        pertama = storage.buat_backup(self.path, "backups")
        kedua = storage.buat_backup(self.path, "backups")

        self.assertTrue(os.path.isfile(pertama))
        self.assertTrue(os.path.isfile(kedua))
        self.assertNotEqual(pertama, kedua)
        self.assertEqual(storage.hitung_sha256(pertama), isi_awal)
        self.assertEqual(storage.hitung_sha256(kedua), isi_awal)

    def test_buat_id_uuid4_unik(self) -> None:
        daftar = {storage.buat_id("L") for _ in range(200)}
        self.assertEqual(len(daftar), 200)
        for nilai in daftar:
            self.assertRegex(nilai, r"^L[0-9A-F]{5}$")

    def test_activity_log_dibuat_dan_ditambah(self) -> None:
        log_path = os.path.join(self.folder, "activity_log.csv")
        self.assertFalse(os.path.isfile(log_path))

        storage.catat_aktivitas(
            log_path,
            aktor="penguji",
            aksi="uji_catat",
            entitas="laporan",
            entitas_id="L00001",
            detail="baris satu\nbaris dua",
            waktu="2026-01-01T00:00:00+00:00",
        )
        storage.catat_aktivitas(
            log_path,
            aktor="penguji",
            aksi="uji_catat",
            entitas="laporan",
            entitas_id="L00002",
        )

        kolom, baris = storage.baca_csv(log_path)
        self.assertEqual(kolom, list(storage.KOLOM_ACTIVITY_LOG))
        self.assertEqual(len(baris), 2)
        self.assertEqual(baris[0]["entitas_id"], "L00001")
        self.assertNotIn("\n", baris[0]["detail"])
        self.assertTrue(baris[1]["waktu"])

    def test_activity_log_dengan_skema_salah_ditolak(self) -> None:
        log_path = os.path.join(self.folder, "activity_log.csv")
        fixtures.tulis_csv_sintetis(self.folder, "activity_log.csv", ["waktu"], [{"waktu": "x"}])
        with self.assertRaises(storage.KesalahanData):
            storage.pastikan_activity_log(log_path)

    def test_file_tidak_ditemukan(self) -> None:
        with self.assertRaises(storage.KesalahanData):
            storage.baca_csv(os.path.join(self.folder, "tidak_ada.csv"))

    def test_kegagalan_os_replace_mempertahankan_file_lama(self) -> None:
        storage.tulis_csv_atomic(self.path, self.kolom, self.baris)
        isi_awal = storage.hitung_sha256(self.path)

        with mock.patch.object(
            storage.os, "replace", side_effect=OSError("file terkunci")
        ):
            with self.assertRaises(OSError):
                storage.tulis_csv_atomic(self.path, self.kolom, self.baris)

        self.assertEqual(storage.hitung_sha256(self.path), isi_awal)
        sisa_tmp = [nama for nama in os.listdir(self.folder) if ".tmp-" in nama]
        self.assertEqual(sisa_tmp, [])

    def test_kegagalan_backup_tidak_mengubah_file_asli(self) -> None:
        storage.tulis_csv_atomic(self.path, self.kolom, self.baris)
        isi_awal = storage.hitung_sha256(self.path)

        with mock.patch.object(
            storage.shutil, "copy2", side_effect=OSError("disk penuh")
        ):
            with self.assertRaises(OSError):
                storage.buat_backup(self.path, "backups")

        self.assertEqual(storage.hitung_sha256(self.path), isi_awal)


if __name__ == "__main__":
    unittest.main()

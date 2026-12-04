"""Pengujian migrasi aditif. Data asli tidak pernah dipakai."""

from __future__ import annotations

import contextlib
import io
import os
import tempfile
import unittest

import temuin_migrate as migrate
import temuin_storage as storage
from tests import fixtures


class UjiMigrasi(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = self._tmp.name
        fixtures.siapkan_data_sintetis(self.folder)
        self.temuan = os.path.join(self.folder, "pelaporan.csv")
        self.aduan = os.path.join(self.folder, "pengaduan.csv")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _baris(self, path: str) -> tuple[list[str], list[dict[str, str]]]:
        return storage.baca_csv(path)

    def test_dry_run_tidak_mengubah_file(self) -> None:
        isi_temuan = storage.hitung_sha256(self.temuan)
        isi_aduan = storage.hitung_sha256(self.aduan)

        hasil = migrate.jalankan_migrasi(self.folder, apply=False)

        self.assertEqual(len(hasil), 2)
        self.assertEqual({item["status"] for item in hasil}, {"rencana"})
        for item in hasil:
            self.assertEqual([kunci for kunci, _ in item["kolom_baru"]], ["schema_version", "owner_account_id", "transaksi_id"])
        self.assertEqual(storage.hitung_sha256(self.temuan), isi_temuan)
        self.assertEqual(storage.hitung_sha256(self.aduan), isi_aduan)
        self.assertFalse(os.path.isfile(os.path.join(self.folder, "activity_log.csv")))
        self.assertFalse(os.path.isdir(os.path.join(self.folder, "backups")))

    def test_apply_menjaga_kolom_nilai_dan_jumlah_baris(self) -> None:
        kolom_temuan, baris_temuan = self._baris(self.temuan)
        kolom_aduan, baris_aduan = self._baris(self.aduan)
        checksum_temuan = storage.hitung_sha256(self.temuan)
        checksum_aduan = storage.hitung_sha256(self.aduan)

        hasil = migrate.jalankan_migrasi(self.folder, apply=True)

        self.assertEqual({item["status"] for item in hasil}, {"dimigrasi"})

        for path, kolom_lama, baris_lama, checksum in (
            (self.temuan, kolom_temuan, baris_temuan, checksum_temuan),
            (self.aduan, kolom_aduan, baris_aduan, checksum_aduan),
        ):
            kolom_baru, baris_baru = self._baris(path)
            self.assertEqual(kolom_baru, kolom_lama + ["schema_version", "owner_account_id", "transaksi_id"])
            self.assertEqual(len(baris_baru), len(baris_lama))
            for lama, baru in zip(baris_lama, baris_baru):
                self.assertEqual(
                    {kunci: lama[kunci] for kunci in kolom_lama},
                    {kunci: baru[kunci] for kunci in kolom_lama},
                )
                self.assertEqual(baru["schema_version"], "1")

            backup = next(item["backup"] for item in hasil if item["path"] == path)
            self.assertTrue(os.path.isfile(backup))
            self.assertEqual(storage.hitung_sha256(backup), checksum)

        log_path = os.path.join(self.folder, "activity_log.csv")
        kolom_log, baris_log = self._baris(log_path)
        self.assertEqual(kolom_log, list(storage.KOLOM_ACTIVITY_LOG))
        self.assertEqual(len(baris_log), 2)
        self.assertEqual({baris["entitas_id"] for baris in baris_log}, {"pelaporan.csv", "pengaduan.csv"})

    def test_apply_kedua_kali_tidak_mengubah_apa_pun(self) -> None:
        migrate.jalankan_migrasi(self.folder, apply=True)
        isi_temuan = storage.hitung_sha256(self.temuan)
        isi_aduan = storage.hitung_sha256(self.aduan)

        hasil = migrate.jalankan_migrasi(self.folder, apply=True)

        self.assertEqual({item["status"] for item in hasil}, {"tidak_berubah"})
        self.assertEqual(storage.hitung_sha256(self.temuan), isi_temuan)
        self.assertEqual(storage.hitung_sha256(self.aduan), isi_aduan)
        _, baris_log = self._baris(os.path.join(self.folder, "activity_log.csv"))
        self.assertEqual(len(baris_log), 2)

    def test_kolom_wajib_hilang_ditolak_tanpa_menulis(self) -> None:
        kolom_tanpa_status = [kolom for kolom in fixtures.KOLOM_PELAPORAN if kolom != "status"]
        baris_tanpa_status = [
            {kunci: nilai for kunci, nilai in baris.items() if kunci != "status"}
            for baris in fixtures.BARIS_PELAPORAN
        ]
        fixtures.tulis_csv_sintetis(
            self.folder,
            "pelaporan.csv",
            kolom_tanpa_status,
            baris_tanpa_status,
        )
        isi_awal = storage.hitung_sha256(self.temuan)

        hasil = migrate.jalankan_migrasi(self.folder, apply=True)
        hasil_temuan = next(item for item in hasil if item["nama"] == "pelaporan.csv")
        hasil_aduan = next(item for item in hasil if item["nama"] == "pengaduan.csv")

        self.assertEqual(hasil_temuan["status"], "gagal")
        self.assertIn("status", hasil_temuan["galat"])
        self.assertEqual(storage.hitung_sha256(self.temuan), isi_awal)
        self.assertEqual(hasil_aduan["status"], "dimigrasi")
        _, baris_log = self._baris(os.path.join(self.folder, "activity_log.csv"))
        self.assertEqual(len(baris_log), 1)

    def test_file_yang_tidak_ada_dilewati(self) -> None:
        os.remove(self.aduan)
        hasil = migrate.jalankan_migrasi(self.folder, apply=True)
        status = {item["nama"]: item["status"] for item in hasil}
        self.assertEqual(status["pelaporan.csv"], "dimigrasi")
        self.assertEqual(status["pengaduan.csv"], "dilewati")

    def test_kolom_legacy_tambahan_tetap_dipertahankan(self) -> None:
        kolom, baris = self._baris(self.temuan)
        kolom_legacy = kolom + ["catatan_legacy"]
        for isi in baris:
            isi["catatan_legacy"] = "nilai lama"
        storage.tulis_csv_atomic(self.temuan, kolom_legacy, baris)

        migrate.jalankan_migrasi(self.folder, apply=True)

        kolom_baru, baris_baru = self._baris(self.temuan)
        self.assertIn("catatan_legacy", kolom_baru)
        self.assertEqual(kolom_baru[-3:], ["schema_version", "owner_account_id", "transaksi_id"])
        self.assertTrue(all(isi["catatan_legacy"] == "nilai lama" for isi in baris_baru))

    def test_cli_bawaan_adalah_dry_run(self) -> None:
        isi_awal = storage.hitung_sha256(self.temuan)
        keluaran = io.StringIO()
        with contextlib.redirect_stdout(keluaran):
            kode = migrate.main(["--data-dir", self.folder])
        self.assertEqual(kode, 0)
        self.assertEqual(storage.hitung_sha256(self.temuan), isi_awal)
        self.assertIn("DRY-RUN", keluaran.getvalue())
        self.assertFalse(os.path.isfile(os.path.join(self.folder, "activity_log.csv")))

    def test_cli_apply_menulis_perubahan(self) -> None:
        keluaran = io.StringIO()
        with contextlib.redirect_stdout(keluaran):
            kode = migrate.main(["--data-dir", self.folder, "--apply"])
        self.assertEqual(kode, 0)
        kolom, _ = self._baris(self.temuan)
        self.assertIn("schema_version", kolom)
        self.assertIn("APPLY", keluaran.getvalue())


if __name__ == "__main__":
    unittest.main()

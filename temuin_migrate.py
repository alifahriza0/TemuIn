"""Migrasi skema CSV TemuIn secara aditif.

Prinsip utama:
- Kolom lama tidak dihapus dan urutannya dipertahankan.
- Nilai lama tidak diubah.
- Jumlah baris tidak berubah.
- File asli dicadangkan sebelum ditulis.
- Tanpa argumen --apply, skrip hanya melakukan dry-run.

Catatan Phase 4:
Penulis CSV di temuin_main.py dan temuin_klaim.py kini mempertahankan
semua kolom (temuin_storage.tulis_csv_pertahankan_kolom). Kolom baru:
owner_account_id (kosong = laporan lama tanpa pemilik pasti; TIDAK
diisi otomatis dari NIM) dan transaksi_id. Uji dulu pada salinan data
sintetis; --apply pada data asli adalah keputusan pemilik proyek.

Contoh pemakaian:
    python temuin_migrate.py
    python temuin_migrate.py --apply
    python temuin_migrate.py --data-dir tests/tmp --backup-dir backups
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys

import temuin_storage as storage

NAMA_ACTIVITY_LOG = "activity_log.csv"

SPESIFIKASI: dict[str, dict[str, object]] = {
    "pelaporan.csv": {
        "kolom_wajib": [
            "nama_lengkap",
            "nim",
            "kontak",
            "ID",
            "kategori",
            "keyword",
            "deskripsi",
            "waktu",
            "loc_found",
            "loc_pick",
            "path_gambar",
            "status",
        ],
        "kolom_baru": [("schema_version", "1"), ("owner_account_id", ""), ("transaksi_id", "")],
    },
    "pengaduan.csv": {
        "kolom_wajib": [
            "nama_lengkap",
            "nim",
            "kontak",
            "ID",
            "kategori",
            "keyword",
            "deskripsi",
            "waktu",
            "lokasi",
            "path_gambar",
            "status",
        ],
        "kolom_baru": [("schema_version", "1"), ("owner_account_id", ""), ("transaksi_id", "")],
    },
}


def _nilai_kolom_lama_sama(
    baris_lama: list[dict[str, str]],
    baris_baru: list[dict[str, str]],
    kolom_lama: list[str],
) -> bool:
    if len(baris_lama) != len(baris_baru):
        return False
    for lama, baru in zip(baris_lama, baris_baru):
        if {kunci: lama.get(kunci, "") for kunci in kolom_lama} != {
            kunci: baru.get(kunci, "") for kunci in kolom_lama
        }:
            return False
    return True


def rencanakan_file(data_dir: str, nama: str) -> dict[str, object]:
    """Membuat rencana migrasi satu file tanpa menulis apa pun."""
    spesifikasi = SPESIFIKASI[nama]
    path = os.path.join(data_dir, nama)
    hasil: dict[str, object] = {
        "nama": nama,
        "path": path,
        "ada": os.path.isfile(path),
        "baris": 0,
        "kolom_baru": [],
        "kolom_hilang": [],
        "galat": None,
    }

    if not hasil["ada"]:
        return hasil

    try:
        kolom, baris = storage.baca_csv(path)
    except storage.KesalahanData as kesalahan:
        hasil["galat"] = str(kesalahan)
        return hasil

    hilang = [kunci for kunci in spesifikasi["kolom_wajib"] if kunci not in kolom]
    tambahan = [(kunci, nilai) for kunci, nilai in spesifikasi["kolom_baru"] if kunci not in kolom]

    hasil["baris"] = len(baris)
    hasil["kolom_baru"] = tambahan
    hasil["kolom_hilang"] = hilang
    if hilang:
        hasil["galat"] = "Kolom wajib hilang: " + ", ".join(hilang)

    return hasil


def _terapkan_satu_file(
    data_dir: str,
    rencana: dict[str, object],
    folder_backup: str,
) -> dict[str, object]:
    """Menerapkan migrasi satu file dan memverifikasi hasilnya."""
    nama = str(rencana["nama"])
    path = str(rencana["path"])
    tambahan = list(rencana["kolom_baru"])
    hasil = dict(rencana)
    hasil.update({"status": "tidak_berubah", "backup": None})

    if not rencana["ada"]:
        hasil["status"] = "dilewati"
        return hasil

    if rencana["galat"]:
        hasil["status"] = "gagal"
        return hasil

    if not tambahan:
        return hasil

    kolom_lama, baris_lama = storage.baca_csv(path)
    kolom_baru = kolom_lama + [kunci for kunci, _ in tambahan]
    baris_baru = [dict(isi) for isi in baris_lama]
    for isi in baris_baru:
        for kunci, nilai in tambahan:
            isi[kunci] = nilai

    backup = storage.buat_backup(path, folder_backup)
    hasil["backup"] = backup

    try:
        storage.tulis_csv_atomic(path, kolom_baru, baris_baru)
        kolom_cek, baris_cek = storage.baca_csv(path)
        if kolom_cek != kolom_baru:
            raise storage.KesalahanData("Kolom hasil migrasi tidak sesuai.")
        if not _nilai_kolom_lama_sama(baris_lama, baris_cek, kolom_lama):
            raise storage.KesalahanData("Nilai lama berubah setelah migrasi.")
    except Exception as kesalahan:
        shutil.copy2(backup, path)
        hasil["status"] = "gagal"
        hasil["galat"] = f"{kesalahan} File asli dikembalikan dari backup."
        return hasil

    hasil["status"] = "dimigrasi"
    try:
        storage.catat_aktivitas(
            os.path.join(data_dir, NAMA_ACTIVITY_LOG),
            aktor="temuin_migrate",
            aksi="migrasi_skema",
            entitas="file",
            entitas_id=nama,
            detail=(
                "kolom=" + ",".join(kunci for kunci, _ in tambahan)
                + f"; baris={len(baris_baru)}"
            ),
        )
    except Exception as kesalahan:
        hasil["status"] = "sebagian"
        hasil["galat"] = (
            "CSV berhasil dimigrasi, tetapi activity_log gagal ditulis: "
            f"{kesalahan}"
        )

    return hasil


def jalankan_migrasi(
    data_dir: str,
    folder_backup: str = "backups",
    apply: bool = False,
) -> list[dict[str, object]]:
    """Menjalankan dry-run atau apply untuk semua file yang terdaftar."""
    if not os.path.isdir(data_dir):
        raise storage.KesalahanData(f"Folder data tidak ditemukan: {data_dir}")

    hasil: list[dict[str, object]] = []
    for nama in SPESIFIKASI:
        try:
            rencana = rencanakan_file(data_dir, nama)
            if apply:
                hasil.append(_terapkan_satu_file(data_dir, rencana, folder_backup))
            else:
                hasil.append(dict(rencana, status="rencana", backup=None))
        except Exception as kesalahan:
            hasil.append(
                {
                    "nama": nama,
                    "path": os.path.join(data_dir, nama),
                    "ada": os.path.isfile(os.path.join(data_dir, nama)),
                    "baris": 0,
                    "kolom_baru": [],
                    "kolom_hilang": [],
                    "galat": str(kesalahan),
                    "status": "gagal",
                    "backup": None,
                }
            )

    if apply:
        try:
            storage.pastikan_activity_log(os.path.join(data_dir, NAMA_ACTIVITY_LOG))
        except Exception as kesalahan:
            hasil.append(
                {
                    "nama": NAMA_ACTIVITY_LOG,
                    "path": os.path.join(data_dir, NAMA_ACTIVITY_LOG),
                    "status": "gagal",
                    "galat": f"Gagal menyiapkan activity log: {kesalahan}",
                }
            )

    return hasil


def _cetak_hasil(hasil: list[dict[str, object]], apply: bool) -> None:
    print("Mode:", "APPLY" if apply else "DRY-RUN (tidak menulis file)")
    for item in hasil:
        nama = item.get("nama", "?")
        status = item.get("status", "?")
        if not item.get("ada", False):
            print(f"[LEWATI] {nama}: file tidak ditemukan.")
            continue

        print(f"[{str(status).upper()}] {nama} | baris={item.get('baris', 0)}")
        tambahan = item.get("kolom_baru") or []
        if tambahan:
            print("  kolom ditambah:", ", ".join(kunci for kunci, _ in tambahan))
        else:
            print("  kolom ditambah: (tidak ada)")
        if item.get("kolom_hilang"):
            print("  kolom hilang:", ", ".join(item["kolom_hilang"]))
        if item.get("backup"):
            print("  backup:", os.path.basename(str(item["backup"])))
        if item.get("galat"):
            print("  masalah:", item["galat"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Migrasi aditif CSV TemuIn. Bawaan hanya dry-run."
    )
    parser.add_argument(
        "--data-dir",
        default=os.path.dirname(os.path.abspath(__file__)),
        help="Folder berisi pelaporan.csv dan pengaduan.csv.",
    )
    parser.add_argument(
        "--backup-dir",
        default="backups",
        help="Folder backup, relatif terhadap folder data.",
    )
    pilihan = parser.add_mutually_exclusive_group()
    pilihan.add_argument("--dry-run", action="store_true", help="Hanya menampilkan rencana.")
    pilihan.add_argument("--apply", action="store_true", help="Menulis perubahan dan backup.")

    args = parser.parse_args(argv)
    apply = bool(args.apply)

    try:
        hasil = jalankan_migrasi(args.data_dir, args.backup_dir, apply=apply)
    except storage.KesalahanData as kesalahan:
        print("Gagal:", kesalahan, file=sys.stderr)
        return 1

    _cetak_hasil(hasil, apply)

    if apply:
        print(
            "Catatan: penulis CSV lama belum memakai temuin_storage. "
            "Terapkan migrasi ke data asli hanya setelah penulis CSV diperbarui."
        )
    else:
        log_path = os.path.join(args.data_dir, NAMA_ACTIVITY_LOG)
        print(
            "Activity log:",
            "sudah ada" if os.path.isfile(log_path) else "belum ada (dibuat saat --apply)",
        )

    ada_gagal = any(item.get("status") in {"gagal", "sebagian"} for item in hasil)
    ada_file = any(item.get("ada", False) for item in hasil)
    if ada_gagal or not ada_file:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

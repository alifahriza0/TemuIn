"""Fondasi penyimpanan data TemuIn.

Modul ini hanya menangani file: membaca CSV, menulis secara atomik,
membuat backup, memvalidasi kolom, dan menyiapkan activity log.
Belum ada aturan bisnis klaim dan belum ada perubahan pada UI Pygame.
"""

from __future__ import annotations

import csv
import hashlib
import os
import shutil
import uuid
from datetime import datetime, timezone

ENCODING = "utf-8"
KOLOM_ACTIVITY_LOG = (
    "waktu",
    "aktor",
    "aksi",
    "entitas",
    "entitas_id",
    "detail",
)


class KesalahanData(Exception):
    """Kesalahan saat membaca atau menulis data."""


def sekarang_iso() -> str:
    """Waktu UTC dalam format ISO 8601 tanpa microsecond."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def pastikan_folder(path: str) -> None:
    """Membuat folder induk dari sebuah path bila belum ada."""
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)


def hitung_sha256(path: str) -> str:
    """Menghitung checksum SHA-256 sebuah file."""
    if not os.path.isfile(path):
        raise KesalahanData(f"File tidak ditemukan: {os.path.basename(path)}")

    sha = hashlib.sha256()
    with open(path, "rb") as file:
        for blok in iter(lambda: file.read(65536), b""):
            sha.update(blok)
    return sha.hexdigest()


def buat_id(prefix: str = "L") -> str:
    """Membuat ID acak berbasis UUID4.

    Prefix bawaan "L" mengikuti format ID laporan temuan yang sudah ada,
    misalnya "L" + 5 karakter hex. ID ini tidak memakai waktu atau MAC
    address seperti UUID1.
    """
    return f"{prefix}{uuid.uuid4().hex[:5].upper()}"


def _periksa_kolom(kolom: list[str], sumber: str) -> None:
    if not kolom:
        raise KesalahanData(f"{sumber} tidak memiliki baris header.")
    if len(set(kolom)) != len(kolom):
        raise KesalahanData(f"{sumber} memiliki nama kolom ganda.")


def baca_kolom_csv(path: str) -> list[str]:
    """Membaca hanya baris header CSV tanpa memuat seluruh data."""
    if not os.path.isfile(path):
        raise KesalahanData(f"File tidak ditemukan: {os.path.basename(path)}")

    with open(path, encoding=ENCODING, newline="") as file:
        reader = csv.reader(file)
        try:
            kolom = next(reader)
        except StopIteration:
            raise KesalahanData(f"{os.path.basename(path)} kosong.") from None

    _periksa_kolom(kolom, os.path.basename(path))
    return kolom


def baca_csv(path: str) -> tuple[list[str], list[dict[str, str]]]:
    """Membaca CSV menjadi daftar kolom dan daftar baris.

    Nilai kosong selalu dikembalikan sebagai string kosong, bukan None.
    Pesan kesalahan tidak pernah memuat isi data pribadi.
    """
    if not os.path.isfile(path):
        raise KesalahanData(f"File tidak ditemukan: {os.path.basename(path)}")

    nama_file = os.path.basename(path)
    with open(path, encoding=ENCODING, newline="") as file:
        reader = csv.DictReader(file)
        kolom = list(reader.fieldnames or [])
        _periksa_kolom(kolom, nama_file)

        baris: list[dict[str, str]] = []
        for nomor, isi in enumerate(reader, start=2):
            if None in isi:
                raise KesalahanData(
                    f"{nama_file} baris {nomor} memiliki kolom melebihi header."
                )
            baris.append({kunci: ("" if nilai is None else nilai) for kunci, nilai in isi.items()})

    return kolom, baris


def tulis_csv_atomic(path: str, kolom: list[str], baris: list[dict[str, str]]) -> str:
    """Menulis CSV lewat file sementara, lalu mengganti file lama.

    Cara ini mengurangi risiko file rusak jika program berhenti di tengah
    penulisan. File sementara selalu berada di folder yang sama agar
    os.replace bersifat atomik.
    """
    kolom = list(kolom)
    _periksa_kolom(kolom, os.path.basename(path))

    pastikan_folder(path)
    sementara = f"{path}.tmp-{uuid.uuid4().hex}"
    try:
        with open(sementara, "w", encoding=ENCODING, newline="") as file:
            writer = csv.DictWriter(file, fieldnames=kolom, restval="")
            writer.writeheader()
            for nomor, isi in enumerate(baris, start=2):
                if not isinstance(isi, dict):
                    raise KesalahanData(f"Baris {nomor} bukan dictionary.")
                tambahan = set(isi) - set(kolom)
                if tambahan:
                    raise KesalahanData(
                        f"Baris {nomor} memiliki kolom di luar skema: "
                        + ", ".join(sorted(tambahan))
                    )
                writer.writerow({kunci: ("" if isi.get(kunci) is None else isi.get(kunci, "")) for kunci in kolom})
            file.flush()
            os.fsync(file.fileno())
        os.replace(sementara, path)
    except Exception:
        try:
            os.remove(sementara)
        except OSError:
            pass
        raise

    return path


def validasi_schema(path: str, kolom_wajib: list[str]) -> dict[str, object]:
    """Membandingkan kolom CSV dengan daftar kolom wajib.

    Kolom tambahan tidak dianggap gagal agar data lama tetap dapat dibaca.
    """
    kolom_aktual = baca_kolom_csv(path)
    hilang = [kolom for kolom in kolom_wajib if kolom not in kolom_aktual]
    tambahan = [kolom for kolom in kolom_aktual if kolom not in kolom_wajib]
    return {
        "valid": not hilang,
        "kolom_aktual": kolom_aktual,
        "kolom_hilang": hilang,
        "kolom_tambahan": tambahan,
    }


def buat_backup(path: str, folder_backup: str = "backups") -> str:
    """Menyalin file ke folder backup dengan nama bertimestamp."""
    if not os.path.isfile(path):
        raise KesalahanData(f"File tidak ditemukan: {os.path.basename(path)}")

    induk = os.path.dirname(os.path.abspath(path))
    folder = folder_backup
    if not os.path.isabs(folder):
        folder = os.path.join(induk, folder)
    os.makedirs(folder, exist_ok=True)

    nama = os.path.basename(path)
    cap = datetime.now().strftime("%Y%m%dT%H%M%S")
    tujuan = os.path.join(folder, f"{nama}.{cap}.bak")
    nomor = 1
    while os.path.exists(tujuan):
        tujuan = os.path.join(folder, f"{nama}.{cap}.{nomor}.bak")
        nomor += 1

    shutil.copy2(path, tujuan)
    return tujuan


def pastikan_activity_log(path: str) -> str:
    """Membuat activity_log.csv dengan header standar bila belum ada."""
    if not os.path.isfile(path):
        tulis_csv_atomic(path, list(KOLOM_ACTIVITY_LOG), [])
    else:
        validasi = validasi_schema(path, list(KOLOM_ACTIVITY_LOG))
        if not validasi["valid"]:
            raise KesalahanData(
                "activity_log.csv kehilangan kolom: "
                + ", ".join(validasi["kolom_hilang"])
            )
    return path


def _bersihkan_nilai(nilai: object) -> str:
    """Menghapus baris baru agar satu catatan tetap satu baris CSV."""
    return str(nilai if nilai is not None else "").replace("\r", " ").replace("\n", " ").strip()


def catat_aktivitas(
    path: str,
    aktor: str,
    aksi: str,
    entitas: str,
    entitas_id: str,
    detail: str = "",
    waktu: str | None = None,
) -> dict[str, str]:
    """Menambahkan satu baris ke activity_log.csv.

    Ini baru fondasi pencatatan. Belum ada aturan klaim yang memakainya.
    """
    pastikan_activity_log(path)
    isi = {
        "waktu": _bersihkan_nilai(waktu) or sekarang_iso(),
        "aktor": _bersihkan_nilai(aktor),
        "aksi": _bersihkan_nilai(aksi),
        "entitas": _bersihkan_nilai(entitas),
        "entitas_id": _bersihkan_nilai(entitas_id),
        "detail": _bersihkan_nilai(detail),
    }

    with open(path, "a", encoding=ENCODING, newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(KOLOM_ACTIVITY_LOG))
        writer.writerow(isi)
        file.flush()
        os.fsync(file.fileno())

    return isi


# ----------------------------------------------------------------------
# Phase 4: penulisan CSV yang mempertahankan kolom & transaksi multi-file
# ----------------------------------------------------------------------
def gabung_kolom(kolom_dasar: list[str], baris: list[dict[str, str]]) -> list[str]:
    """Kolom lama tetap di urutannya; kolom baru dari baris ditambahkan di akhir."""
    hasil = list(kolom_dasar)
    for isi in baris:
        for kunci in isi:
            if kunci not in hasil and kunci is not None:
                hasil.append(kunci)
    return hasil


def tulis_csv_pertahankan_kolom(
    path: str, baris: list[dict[str, str]], kolom_bawaan: list[str]
) -> str:
    """Menulis CSV tanpa pernah membuang kolom yang sudah ada di file.

    Urutan kolom: header file saat ini (atau ``kolom_bawaan`` bila file
    belum ada), lalu kolom bawaan yang belum ada, lalu kolom tambahan yang
    hanya muncul di data.
    """
    kolom = baca_kolom_csv(path) if os.path.isfile(path) else []
    kolom = gabung_kolom(kolom, [{k: "" for k in kolom_bawaan}])
    kolom = gabung_kolom(kolom, baris)
    return tulis_csv_atomic(path, kolom, baris)


class TransaksiBerkas:
    """Transaksi sederhana untuk beberapa file sekaligus (write-ahead backup).

    Cara kerja:
    1. Sebelum menulis, setiap file disalin ke ``<file>.jurnal-bak`` lalu
       daftar file dicatat di file jurnal.
    2. Bila terjadi error di dalam blok ``with``, semua file dikembalikan
       dari salinannya.
    3. Bila program mati di tengah jalan, ``pulihkan_jurnal`` (dipanggil
       saat aplikasi dibuka lagi) mengembalikan semua file ke keadaan awal.
    4. Bila sukses, jurnal dihapus lebih dulu, baru salinannya.
    """

    def __init__(self, path_jurnal: str, paths: list[str]) -> None:
        self.path_jurnal = path_jurnal
        self.paths = [os.path.abspath(p) for p in paths]

    def __enter__(self) -> "TransaksiBerkas":
        pulihkan_jurnal(self.path_jurnal)
        catatan = []
        for path in self.paths:
            ada = os.path.isfile(path)
            if ada:
                shutil.copy2(path, path + ".jurnal-bak")
            catatan.append({"path": path, "ada": ada})
        _tulis_jurnal(self.path_jurnal, {"versi": 1, "berkas": catatan})
        return self

    def __exit__(self, jenis, nilai, jejak) -> bool:
        if jenis is not None:
            pulihkan_jurnal(self.path_jurnal)
            return False
        os.remove(self.path_jurnal)
        for path in self.paths:
            try:
                os.remove(path + ".jurnal-bak")
            except OSError:
                pass
        return False


def _tulis_jurnal(path: str, data: dict) -> None:
    import json

    pastikan_folder(path)
    sementara = f"{path}.tmp-{uuid.uuid4().hex}"
    with open(sementara, "w", encoding=ENCODING) as file:
        json.dump(data, file)
        file.flush()
        os.fsync(file.fileno())
    os.replace(sementara, path)


def pulihkan_jurnal(path_jurnal: str) -> bool:
    """Mengembalikan file dari transaksi yang tidak selesai. True bila ada pemulihan."""
    import json

    if not os.path.isfile(path_jurnal):
        return False
    with open(path_jurnal, encoding=ENCODING) as file:
        data = json.load(file)
    for catatan in data.get("berkas", []):
        path = catatan["path"]
        cadangan = path + ".jurnal-bak"
        if catatan.get("ada"):
            if os.path.isfile(cadangan):
                os.replace(cadangan, path)
        elif os.path.isfile(path):
            os.remove(path)  # file yang baru dibuat oleh transaksi gagal
    os.remove(path_jurnal)
    return True

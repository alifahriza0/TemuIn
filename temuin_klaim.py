"""Klaim barang temuan dan manajemen transaksi - Phase 4.

Tanpa Pygame agar mudah diuji. Semua aturan hak akses ada di sini.

Alur klaim barang temuan::

    DIAJUKAN --(penemu/petugas setuju)--> DISETUJUI (siap diambil)
    DIAJUKAN --(penemu/petugas tolak)---> DITOLAK
    DISETUJUI: klaiman klik "Saya Sudah Mengambil Barang"
               lalu penemu/petugas klik "Tandai Sudah Diambil Pemilik"
               --> SELESAI (laporan ikut "Selesai")
    SELESAI --(siapa pun yang terlibat ajukan, dengan alasan)--> PEMBATALAN_DIAJUKAN
    PEMBATALAN_DIAJUKAN --(penemu/petugas konfirmasi barang kembali)--> DIBATALKAN
                          (laporan dibuka lagi "Aktif"; riwayat tetap ada)

Identitas:
* Kepemilikan laporan hanya lewat ``owner_account_id`` (UUID4 akun). NIM
  tidak pernah dipakai untuk menentukan pemilik, sehingga akun baru dengan
  NIM yang pernah dilepas tidak mewarisi laporan lama.
* Laporan lama tanpa ``owner_account_id`` tidak punya pemilik otomatis;
  admin dapat menghubungkannya secara manual.

Penyimpanan:
* Laporan tetap di ``pelaporan.csv`` / ``pengaduan.csv`` (semua kolom lama
  dan tambahan dipertahankan).
* Klaim, bukti kepemilikan, dan penugasan petugas berada di ``private/``
  (diabaikan Git).
* Setiap perubahan beberapa file dibungkus ``TransaksiBerkas`` sehingga
  gagal di tengah jalan tidak meninggalkan data setengah jadi.
"""

from __future__ import annotations

import os
import uuid

from temuin_auth import AkunTidakDitemukan, LayananAuth, _baca_json, _tulis_json_atomic
from temuin_ktm import (
    KesalahanKTM,
    LayananKTM,
    StatusTidakSesuai,
    TidakBerwenang,
    boleh_klaim_barang,
)
from temuin_peta import LOKASI_PETA, deteksi_lokasi
from temuin_storage import (
    KesalahanData,
    TransaksiBerkas,
    baca_csv,
    catat_aktivitas,
    pulihkan_jurnal,
    sekarang_iso,
    tulis_csv_pertahankan_kolom,
)

KOLOM_PELAPORAN = [
    "nama_lengkap", "nim", "kontak", "ID", "kategori", "keyword", "deskripsi",
    "waktu", "loc_found", "loc_pick", "path_gambar", "status",
    "owner_account_id", "transaksi_id",
]
KOLOM_PENGADUAN = [
    "nama_lengkap", "nim", "kontak", "ID", "kategori", "keyword", "deskripsi",
    "waktu", "lokasi", "path_gambar", "status",
    "owner_account_id", "transaksi_id",
]

# Status laporan (kolom "status" di CSV)
LAPORAN_AKTIF = "Aktif"
LAPORAN_MENUNGGU = "Menunggu Pengambilan"
LAPORAN_SELESAI = "Selesai"
LAPORAN_LAMA_SELESAI = "Dikembalikan"  # nilai dari versi lama, tetap dihormati

# Status klaim
DIAJUKAN = "DIAJUKAN"
DITOLAK = "DITOLAK"
DISETUJUI = "DISETUJUI"
SELESAI = "SELESAI"
PEMBATALAN_DIAJUKAN = "PEMBATALAN_DIAJUKAN"
DIBATALKAN = "DIBATALKAN"
STATUS_BERHASIL = (DISETUJUI, SELESAI, PEMBATALAN_DIAJUKAN)  # menahan barang

MIN_BUKTI = 20
MIN_ALASAN = 5


def laporan_selesai(item: dict) -> bool:
    return item.get("status") in (LAPORAN_SELESAI, LAPORAN_LAMA_SELESAI)


def samarkan_nim(nim: str) -> str:
    nim = str(nim or "")
    return (nim[:3] + "*" * max(0, len(nim) - 3)) if nim else "-"


def nama_depan(nama: str) -> str:
    bagian = str(nama or "").split()
    return bagian[0] if bagian else "-"


def tampilan_publik(item: dict) -> dict:
    """Data laporan yang aman untuk semua pengguna (tanpa kontak & NIM lengkap)."""
    aman = {k: item.get(k, "") for k in (
        "ID", "kategori", "keyword", "deskripsi", "waktu", "loc_found", "loc_pick",
        "lokasi", "path_gambar", "status")}
    aman["pelapor"] = f"{nama_depan(item.get('nama_lengkap'))} ({samarkan_nim(item.get('nim'))})"
    return aman


class LayananKlaim:
    def __init__(
        self,
        auth: LayananAuth,
        ktm: LayananKTM,
        folder_data: str | None = None,
        folder_privat: str | None = None,
    ) -> None:
        self.auth = auth
        self.ktm = ktm
        folder_data = folder_data or os.path.dirname(os.path.abspath(auth.path_akun))
        folder_privat = folder_privat or os.path.join(folder_data, "private")
        self.path_temuan = os.path.join(folder_data, "pelaporan.csv")
        self.path_aduan = os.path.join(folder_data, "pengaduan.csv")
        self.path_klaim = os.path.join(folder_privat, "klaim.json")
        self.path_petugas = os.path.join(folder_privat, "petugas.json")
        self.path_log = os.path.join(folder_data, "runtime", "activity_log.csv")
        self.path_jurnal = os.path.join(folder_data, "runtime", "transaksi.jurnal")
        # Transaksi yang terputus (mis. program ditutup paksa) dipulihkan dulu.
        pulihkan_jurnal(self.path_jurnal)

    # ------------------------------------------------------------------
    # Baca / tulis
    # ------------------------------------------------------------------
    def _baca_laporan(self, tipe: str) -> list[dict]:
        path = self.path_temuan if tipe == "Temuan" else self.path_aduan
        if not os.path.isfile(path):
            return []
        return [b for b in baca_csv(path)[1] if b.get("ID")]

    def _tulis_laporan(self, tipe: str, baris: list[dict]) -> None:
        if tipe == "Temuan":
            tulis_csv_pertahankan_kolom(self.path_temuan, baris, KOLOM_PELAPORAN)
        else:
            tulis_csv_pertahankan_kolom(self.path_aduan, baris, KOLOM_PENGADUAN)

    def _baca_klaim(self) -> dict:
        if not os.path.isfile(self.path_klaim):
            return {"versi": 1, "klaim": {}}
        data = _baca_json(self.path_klaim, "Data klaim tidak bisa dibaca.")
        data.setdefault("klaim", {})
        return data

    def _baca_petugas(self) -> dict:
        if not os.path.isfile(self.path_petugas):
            return {"versi": 1, "petugas": {}}
        data = _baca_json(self.path_petugas, "Data petugas tidak bisa dibaca.")
        data.setdefault("petugas", {})
        return data

    def _transaksi(self, *paths):
        return TransaksiBerkas(self.path_jurnal, list(paths) + [self.path_log])

    def _log(self, aktor: str, aksi: str, entitas: str, ident: str, detail: str = "") -> None:
        # Di dalam transaksi: bila log gagal ditulis, seluruh perubahan dibatalkan.
        catat_aktivitas(self.path_log, aktor, aksi, entitas, ident, detail)

    # ------------------------------------------------------------------
    # Identitas & peran
    # ------------------------------------------------------------------
    def _aktor(self, nim: str, sesi_token: str) -> dict:
        """Akun yang sedang login (sesi diperiksa). Wajib punya account_id."""
        nim = (nim or "").strip()
        self.auth._periksa_sesi(nim, sesi_token, self.auth._sekarang_epoch())
        akun = self.auth._muat().get(nim)
        if not isinstance(akun, dict) or not akun.get("account_id"):
            raise AkunTidakDitemukan("Akun tidak ditemukan. Silakan masuk kembali.")
        return dict(akun, nim=nim)

    def _akun_by_id(self, account_id: str) -> tuple[str, dict] | tuple[None, None]:
        for nim, akun in self.auth._muat().items():
            if isinstance(akun, dict) and akun.get("account_id") == account_id:
                return nim, akun
        return None, None

    def lokasi_petugas(self, account_id: str) -> list[str]:
        catatan = self._baca_petugas()["petugas"].get(account_id)
        return list(catatan.get("lokasi", [])) if isinstance(catatan, dict) else []

    def _peran(self, account_id: str, laporan: dict) -> str | None:
        """'penemu' (pemilik laporan), 'petugas' (lokasi penitipan), atau None."""
        if laporan.get("owner_account_id") and laporan.get("owner_account_id") == account_id:
            return "penemu"
        lok = deteksi_lokasi(laporan.get("loc_pick", ""))
        if lok and lok["id"] in self.lokasi_petugas(account_id):
            return "petugas"
        return None

    def _cari_laporan(self, daftar: list[dict], report_id: str) -> dict:
        for item in daftar:
            if item.get("ID", "").upper() == str(report_id or "").upper():
                return item
        raise KesalahanKTM("Laporan tidak ditemukan.")

    @staticmethod
    def _transisi(klaim: dict, ke: str, oleh: str, catatan: str = "") -> None:
        klaim["riwayat"].append({
            "waktu": sekarang_iso(), "dari": klaim["status"], "ke": ke,
            "oleh": oleh, "catatan": catatan,
        })
        klaim["status"] = ke
        klaim["diperbarui"] = sekarang_iso()

    @staticmethod
    def _wajib_teks(teks: str, minimal: int, label: str) -> str:
        teks = " ".join(str(teks or "").split())
        if len(teks) < minimal:
            raise KesalahanKTM(f"{label} wajib diisi (minimal {minimal} karakter).")
        return teks[:500]

    # ------------------------------------------------------------------
    # Laporan
    # ------------------------------------------------------------------
    def buat_laporan(self, nim: str, sesi_token: str, tipe: str, isi: dict) -> dict:
        """Membuat laporan baru milik akun yang login (owner_account_id)."""
        if tipe not in ("Temuan", "Aduan"):
            raise KesalahanKTM("Jenis laporan tidak valid.")
        self.ktm.pastikan_boleh_membuat_laporan(nim, sesi_token)
        with self.auth._kunci:
            akun = self._aktor(nim, sesi_token)
            daftar = self._baca_laporan(tipe)
            dipakai = {b.get("ID", "").upper() for b in daftar}
            awalan = "L" if tipe == "Temuan" else "A"
            ident = f"{awalan}{uuid.uuid4().hex[:5].upper()}"
            while ident in dipakai:
                ident = f"{awalan}{uuid.uuid4().hex[:5].upper()}"
            kolom = KOLOM_PELAPORAN if tipe == "Temuan" else KOLOM_PENGADUAN
            baru = {k: str(isi.get(k, "") or "") for k in kolom}
            baru.update({
                "ID": ident,
                "nama_lengkap": str(akun.get("nama") or ""),
                "nim": akun["nim"],
                "status": LAPORAN_AKTIF,
                "owner_account_id": akun["account_id"],
                "transaksi_id": "",
            })
            if not baru.get("kontak"):
                baru["kontak"] = str(akun.get("kontak") or "-")
            ext = str(isi.get("ekstensi_foto") or ".jpg").lower()
            if ext not in (".jpg", ".jpeg", ".png"):
                ext = ".jpg"
            jenis = "pelaporan" if tipe == "Temuan" else "pengaduan"
            baru["path_gambar"] = f"foto_{jenis}_{ident}{ext}"
            path = self.path_temuan if tipe == "Temuan" else self.path_aduan
            with self._transaksi(path):
                self._tulis_laporan(tipe, [baru] + daftar)
                self._log(akun["account_id"], "LAPORAN_DIBUAT", tipe, ident)
        return baru

    def selesaikan_aduan(self, nim: str, sesi_token: str, report_id: str) -> None:
        """Pemilik aduan menandai barangnya sudah ditemukan (tidak menghapus)."""
        self._ubah_status_aduan(nim, sesi_token, report_id, LAPORAN_SELESAI, "")

    def buka_kembali_aduan(self, nim: str, sesi_token: str, report_id: str, alasan: str) -> None:
        alasan = self._wajib_teks(alasan, MIN_ALASAN, "Alasan")
        self._ubah_status_aduan(nim, sesi_token, report_id, LAPORAN_AKTIF, alasan)

    def _ubah_status_aduan(self, nim, sesi_token, report_id, ke, alasan) -> None:
        with self.auth._kunci:
            akun = self._aktor(nim, sesi_token)
            daftar = self._baca_laporan("Aduan")
            item = self._cari_laporan(daftar, report_id)
            if item.get("owner_account_id") != akun["account_id"]:
                raise TidakBerwenang("Hanya pemilik aduan yang dapat mengubah statusnya.")
            dari = item.get("status") or LAPORAN_AKTIF
            if (ke == LAPORAN_SELESAI) == laporan_selesai(item):
                raise StatusTidakSesuai("Status aduan sudah seperti itu.")
            item["status"] = ke
            with self._transaksi(self.path_aduan):
                self._tulis_laporan("Aduan", daftar)
                self._log(akun["account_id"], "STATUS_ADUAN", "Aduan", item["ID"],
                          f"{dari} -> {ke}. {alasan}".strip())

    def hubungkan_laporan_lama(
        self, admin_nim: str, sesi_token: str, tipe: str, report_id: str, nim_pemilik: str
    ) -> None:
        """Admin menghubungkan laporan lama (tanpa owner) ke akun tertentu secara manual."""
        with self.auth._kunci:
            self.ktm._admin(admin_nim, sesi_token)
            akun = self.auth._muat().get((nim_pemilik or "").strip())
            if not isinstance(akun, dict) or not akun.get("account_id"):
                raise AkunTidakDitemukan("Akun tujuan belum punya account_id (belum pernah login).")
            daftar = self._baca_laporan(tipe)
            item = self._cari_laporan(daftar, report_id)
            if item.get("owner_account_id"):
                raise StatusTidakSesuai("Laporan ini sudah punya pemilik.")
            item["owner_account_id"] = akun["account_id"]
            path = self.path_temuan if tipe == "Temuan" else self.path_aduan
            with self._transaksi(path):
                self._tulis_laporan(tipe, daftar)
                self._log(admin_nim.strip(), "LAPORAN_LAMA_DIHUBUNGKAN", tipe, item["ID"],
                          akun["account_id"])

    # ------------------------------------------------------------------
    # Petugas penitipan (diatur admin)
    # ------------------------------------------------------------------
    def tetapkan_petugas(
        self, admin_nim: str, sesi_token: str, nim_petugas: str, lokasi_ids: list[str]
    ) -> None:
        valid = {lok["id"] for lok in LOKASI_PETA}
        lokasi_ids = sorted({str(x).strip() for x in lokasi_ids if str(x).strip()})
        if not lokasi_ids or any(x not in valid for x in lokasi_ids):
            raise KesalahanKTM("Lokasi penitipan tidak valid.")
        with self.auth._kunci:
            self.ktm._admin(admin_nim, sesi_token)
            akun = self.auth._muat().get((nim_petugas or "").strip())
            if not isinstance(akun, dict) or not akun.get("account_id"):
                raise AkunTidakDitemukan("Akun petugas belum ada atau belum pernah login.")
            if akun.get("role") == "admin":
                raise TidakBerwenang("Akun admin tidak dijadikan petugas.")
            data = self._baca_petugas()
            data["petugas"][akun["account_id"]] = {
                "lokasi": lokasi_ids, "oleh": admin_nim.strip(), "waktu": sekarang_iso(),
            }
            with self._transaksi(self.path_petugas):
                _tulis_json_atomic(self.path_petugas, data)
                self._log(admin_nim.strip(), "PETUGAS_DITETAPKAN", "akun", akun["account_id"],
                          ",".join(lokasi_ids))

    def cabut_petugas(self, admin_nim: str, sesi_token: str, nim_petugas: str) -> None:
        with self.auth._kunci:
            self.ktm._admin(admin_nim, sesi_token)
            akun = self.auth._muat().get((nim_petugas or "").strip()) or {}
            data = self._baca_petugas()
            if data["petugas"].pop(akun.get("account_id", ""), None) is None:
                raise StatusTidakSesuai("Akun ini bukan petugas.")
            with self._transaksi(self.path_petugas):
                _tulis_json_atomic(self.path_petugas, data)
                self._log(admin_nim.strip(), "PETUGAS_DICABUT", "akun", akun["account_id"])

    # ------------------------------------------------------------------
    # Klaim
    # ------------------------------------------------------------------
    def ajukan_klaim(self, nim: str, sesi_token: str, report_id: str, bukti: str) -> str:
        bukti = self._wajib_teks(bukti, MIN_BUKTI, "Bukti kepemilikan")
        with self.auth._kunci:
            akun = self._aktor(nim, sesi_token)
            if not boleh_klaim_barang(akun):
                raise TidakBerwenang(
                    "Klaim hanya untuk mahasiswa dengan email dan KTM terverifikasi."
                )
            temuan = self._baca_laporan("Temuan")
            item = self._cari_laporan(temuan, report_id)
            if item.get("owner_account_id") == akun["account_id"] or (
                not item.get("owner_account_id") and item.get("nim") == akun["nim"]
            ):
                raise TidakBerwenang("Anda tidak dapat mengklaim laporan temuan Anda sendiri.")
            if (item.get("status") or LAPORAN_AKTIF) != LAPORAN_AKTIF:
                raise StatusTidakSesuai("Barang ini sedang dalam proses atau sudah diambil.")
            data = self._baca_klaim()
            for k in data["klaim"].values():
                if (k["report_id"] == item["ID"] and k["claimant_account_id"] == akun["account_id"]
                        and k["status"] in (DIAJUKAN,) + STATUS_BERHASIL):
                    raise StatusTidakSesuai("Anda sudah punya klaim aktif untuk barang ini.")
            klaim_id = str(uuid.uuid4())
            waktu = sekarang_iso()
            data["klaim"][klaim_id] = {
                "id": klaim_id,
                "report_id": item["ID"],
                "claimant_account_id": akun["account_id"],
                "finder_account_id": item.get("owner_account_id", ""),
                "bukti": bukti,
                "status": DIAJUKAN,
                "dibuat": waktu,
                "diperbarui": waktu,
                "riwayat": [{"waktu": waktu, "dari": "", "ke": DIAJUKAN,
                             "oleh": akun["account_id"], "catatan": ""}],
            }
            with self._transaksi(self.path_klaim):
                _tulis_json_atomic(self.path_klaim, data)
                self._log(akun["account_id"], "KLAIM_DIAJUKAN", "klaim", klaim_id, item["ID"])
        return klaim_id

    def _siapkan_aksi(self, nim, sesi_token, klaim_id):
        """(akun, data_klaim, klaim, temuan, laporan, peran) untuk aksi pada satu klaim."""
        akun = self._aktor(nim, sesi_token)
        data = self._baca_klaim()
        klaim = data["klaim"].get(str(klaim_id or ""))
        if not klaim:
            raise KesalahanKTM("Klaim tidak ditemukan.")
        temuan = self._baca_laporan("Temuan")
        laporan = self._cari_laporan(temuan, klaim["report_id"])
        peran = self._peran(akun["account_id"], laporan)
        if akun.get("sengketa_nim"):
            peran = None  # akun dalam sengketa NIM dibekukan
        if klaim["claimant_account_id"] == akun["account_id"]:
            peran = "klaiman"  # klaiman tidak pernah dianggap penemu/petugas klaimnya sendiri
        return akun, data, klaim, temuan, laporan, peran

    def _simpan_klaim_dan_laporan(self, akun, data, temuan, aksi, klaim) -> None:
        with self._transaksi(self.path_klaim, self.path_temuan):
            _tulis_json_atomic(self.path_klaim, data)
            self._tulis_laporan("Temuan", temuan)
            self._log(akun["account_id"], aksi, "klaim", klaim["id"],
                      f"{klaim['report_id']} {klaim['status']}")

    def putuskan_klaim(self, nim, sesi_token, klaim_id, setuju: bool, alasan: str = "") -> None:
        with self.auth._kunci:
            akun, data, klaim, temuan, laporan, peran = self._siapkan_aksi(nim, sesi_token, klaim_id)
            if peran not in ("penemu", "petugas"):
                raise TidakBerwenang("Hanya penemu atau petugas penitipan yang dapat memutuskan klaim.")
            if klaim["status"] != DIAJUKAN:
                raise StatusTidakSesuai("Klaim ini sudah diputuskan.")
            if setuju:
                lain = [k for k in data["klaim"].values()
                        if k["report_id"] == klaim["report_id"] and k["id"] != klaim["id"]
                        and k["status"] in STATUS_BERHASIL]
                if lain or (laporan.get("status") or LAPORAN_AKTIF) != LAPORAN_AKTIF:
                    raise StatusTidakSesuai("Barang ini sudah disetujui untuk klaim lain.")
                self._transisi(klaim, DISETUJUI, akun["account_id"], alasan)
                klaim["keputusan"] = {"oleh": akun["account_id"], "peran": peran, "waktu": sekarang_iso()}
                laporan["status"] = LAPORAN_MENUNGGU
                laporan["transaksi_id"] = klaim["id"]
                aksi = "KLAIM_DISETUJUI"
            else:
                alasan = self._wajib_teks(alasan, MIN_ALASAN, "Alasan penolakan")
                self._transisi(klaim, DITOLAK, akun["account_id"], alasan)
                klaim["keputusan"] = {"oleh": akun["account_id"], "peran": peran,
                                      "waktu": sekarang_iso(), "alasan": alasan}
                aksi = "KLAIM_DITOLAK"
            self._simpan_klaim_dan_laporan(akun, data, temuan, aksi, klaim)

    def klaiman_sudah_mengambil(self, nim, sesi_token, klaim_id) -> None:
        """Tombol klaiman 'Saya Sudah Mengambil Barang'. Tidak menutup laporan."""
        with self.auth._kunci:
            akun, data, klaim, temuan, _, peran = self._siapkan_aksi(nim, sesi_token, klaim_id)
            if peran != "klaiman":
                raise TidakBerwenang("Hanya pengaju klaim yang dapat menekan tombol ini.")
            if klaim["status"] != DISETUJUI or klaim.get("klaiman_ambil"):
                raise StatusTidakSesuai("Klaim belum siap diambil atau sudah dikonfirmasi.")
            klaim["klaiman_ambil"] = sekarang_iso()
            klaim["riwayat"].append({"waktu": klaim["klaiman_ambil"], "dari": DISETUJUI,
                                     "ke": DISETUJUI, "oleh": akun["account_id"],
                                     "catatan": "Klaiman menyatakan sudah mengambil barang"})
            self._simpan_klaim_dan_laporan(akun, data, temuan, "KLAIMAN_KONFIRMASI_AMBIL", klaim)

    def tandai_sudah_diambil(self, nim, sesi_token, klaim_id) -> None:
        """'Tandai Sudah Diambil Pemilik' oleh penemu/petugas yang menyerahkan barang."""
        with self.auth._kunci:
            akun, data, klaim, temuan, laporan, peran = self._siapkan_aksi(nim, sesi_token, klaim_id)
            if peran not in ("penemu", "petugas"):
                raise TidakBerwenang("Hanya penemu atau petugas penitipan yang menyerahkan barang.")
            if klaim["status"] != DISETUJUI:
                raise StatusTidakSesuai("Klaim belum disetujui.")
            if not klaim.get("klaiman_ambil"):
                raise StatusTidakSesuai("Menunggu klaiman menekan 'Saya Sudah Mengambil Barang'.")
            self._transisi(klaim, SELESAI, akun["account_id"], "Barang diserahkan")
            klaim["diserahkan"] = {"oleh": akun["account_id"], "peran": peran, "waktu": sekarang_iso()}
            laporan["status"] = LAPORAN_SELESAI
            laporan["transaksi_id"] = klaim["id"]
            for lain in data["klaim"].values():
                if lain["report_id"] == klaim["report_id"] and lain["status"] == DIAJUKAN:
                    self._transisi(lain, DITOLAK, akun["account_id"], "Barang sudah diambil pemilik lain")
            self._simpan_klaim_dan_laporan(akun, data, temuan, "TRANSAKSI_SELESAI", klaim)

    def ajukan_pembatalan(self, nim, sesi_token, klaim_id, alasan: str) -> None:
        """'Ajukan Pembatalan Status Selesai' (klaiman, penemu, atau petugas)."""
        alasan = self._wajib_teks(alasan, MIN_ALASAN, "Alasan pembatalan")
        with self.auth._kunci:
            akun, data, klaim, temuan, _, peran = self._siapkan_aksi(nim, sesi_token, klaim_id)
            if peran is None:
                raise TidakBerwenang("Anda tidak terlibat dalam transaksi ini.")
            if klaim["status"] != SELESAI:
                raise StatusTidakSesuai("Hanya transaksi selesai yang dapat diajukan pembatalan.")
            self._transisi(klaim, PEMBATALAN_DIAJUKAN, akun["account_id"], alasan)
            klaim["pembatalan"] = {"oleh": akun["account_id"], "alasan": alasan, "waktu": sekarang_iso()}
            self._simpan_klaim_dan_laporan(akun, data, temuan, "PEMBATALAN_DIAJUKAN", klaim)

    def konfirmasi_pembatalan(self, nim, sesi_token, klaim_id) -> None:
        """Penemu/petugas mengonfirmasi barang fisik sudah kembali; laporan dibuka lagi."""
        with self.auth._kunci:
            akun, data, klaim, temuan, laporan, peran = self._siapkan_aksi(nim, sesi_token, klaim_id)
            if peran not in ("penemu", "petugas"):
                raise TidakBerwenang("Hanya penemu atau petugas yang dapat mengonfirmasi barang kembali.")
            if klaim["status"] != PEMBATALAN_DIAJUKAN:
                raise StatusTidakSesuai("Tidak ada pengajuan pembatalan.")
            self._transisi(klaim, DIBATALKAN, akun["account_id"], "Barang fisik sudah kembali")
            laporan["status"] = LAPORAN_AKTIF
            laporan["transaksi_id"] = ""
            self._simpan_klaim_dan_laporan(akun, data, temuan, "TRANSAKSI_DIBUKA_KEMBALI", klaim)

    def tolak_pembatalan(self, nim, sesi_token, klaim_id, alasan: str) -> None:
        alasan = self._wajib_teks(alasan, MIN_ALASAN, "Alasan")
        with self.auth._kunci:
            akun, data, klaim, temuan, _, peran = self._siapkan_aksi(nim, sesi_token, klaim_id)
            if peran not in ("penemu", "petugas"):
                raise TidakBerwenang("Hanya penemu atau petugas yang dapat menolak pembatalan.")
            if klaim["status"] != PEMBATALAN_DIAJUKAN:
                raise StatusTidakSesuai("Tidak ada pengajuan pembatalan.")
            self._transisi(klaim, SELESAI, akun["account_id"], alasan)
            self._simpan_klaim_dan_laporan(akun, data, temuan, "PEMBATALAN_DITOLAK", klaim)

    # ------------------------------------------------------------------
    # Tampilan untuk "My Reports & Status"
    # ------------------------------------------------------------------
    def _ringkas_klaim(self, klaim: dict, laporan: dict | None, peran: str) -> dict:
        """Data transaksi sesuai peran. Bukti hanya untuk penemu/petugas/klaiman."""
        hasil = {
            "id": klaim["id"], "report_id": klaim["report_id"], "status": klaim["status"],
            "peran": peran, "dibuat": klaim["dibuat"], "diperbarui": klaim["diperbarui"],
            "klaiman_ambil": bool(klaim.get("klaiman_ambil")),
            "keyword": (laporan or {}).get("keyword", "-"),
            "loc_pick": (laporan or {}).get("loc_pick", "-"),
            "alasan": (klaim.get("keputusan") or {}).get("alasan", ""),
            "pembatalan": (klaim.get("pembatalan") or {}).get("alasan", ""),
            "riwayat": [dict(r) for r in klaim["riwayat"]],
        }
        if peran in ("penemu", "petugas", "klaiman"):
            hasil["bukti"] = klaim["bukti"]
        if peran in ("penemu", "petugas"):
            nim_k, akun_k = self._akun_by_id(klaim["claimant_account_id"])
            hasil["klaiman"] = (f"{akun_k.get('nama', '-')} | NIM {nim_k} | {akun_k.get('kontak', '-')}"
                                if akun_k else "Akun klaiman sudah tidak aktif")
        if peran == "klaiman" and klaim["status"] in STATUS_BERHASIL:
            hasil["ambil_di"] = (laporan or {}).get("loc_pick", "-")
        return hasil

    def ringkasan_saya(self, nim: str, sesi_token: str) -> dict:
        with self.auth._kunci:
            akun = self._aktor(nim, sesi_token)
            temuan = self._baca_laporan("Temuan")
            aduan = self._baca_laporan("Aduan")
            klaim_semua = list(self._baca_klaim()["klaim"].values())
        saya = akun["account_id"]
        per_id = {t["ID"]: t for t in temuan}
        laporan = ([("Temuan", t) for t in temuan if t.get("owner_account_id") == saya]
                   + [("Aduan", a) for a in aduan if a.get("owner_account_id") == saya])
        hasil = {"laporan": laporan, "klaim_saya": [], "perlu_persetujuan": [],
                 "pengambilan": [], "riwayat": []}
        for klaim in sorted(klaim_semua, key=lambda k: k["diperbarui"], reverse=True):
            lap = per_id.get(klaim["report_id"])
            if klaim["claimant_account_id"] == saya:
                peran = "klaiman"
            else:
                peran = self._peran(saya, lap) if lap else None
            if peran is None:
                continue
            ringkas = self._ringkas_klaim(klaim, lap, peran)
            st = klaim["status"]
            if peran == "klaiman":
                hasil["klaim_saya"].append(ringkas)
            elif st == DIAJUKAN:
                hasil["perlu_persetujuan"].append(ringkas)
            if st in (DISETUJUI, PEMBATALAN_DIAJUKAN):
                hasil["pengambilan"].append(ringkas)
            if st in (SELESAI, PEMBATALAN_DIAJUKAN, DIBATALKAN):
                hasil["riwayat"].append(ringkas)
        return hasil

    def status_publik_klaim(self, nim: str, sesi_token: str, report_id: str) -> str:
        """Apakah akun login boleh mengklaim laporan ini: '' bila boleh, atau alasannya."""
        try:
            akun = self._aktor(nim, sesi_token)
        except Exception:
            return "Sesi berakhir."
        if not boleh_klaim_barang(akun):
            return "Klaim butuh KTM terverifikasi."
        try:
            item = self._cari_laporan(self._baca_laporan("Temuan"), report_id)
        except (KesalahanKTM, KesalahanData):
            return "Laporan tidak ditemukan."
        if item.get("owner_account_id") == akun["account_id"] or (
                not item.get("owner_account_id") and item.get("nim") == akun["nim"]):
            return "Ini laporan Anda."
        if (item.get("status") or LAPORAN_AKTIF) != LAPORAN_AKTIF:
            return "Barang sedang diproses."
        return ""

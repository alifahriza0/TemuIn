"""Konfirmasi pengambilan oleh penemu dan pengambil, dengan bukti foto privat."""
from __future__ import annotations

import os
import uuid
from urllib.parse import urlencode
from temuin_validation import normalisasi_telepon
from temuin_ktm import proses_gambar_ktm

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
MENUNGGU_PENGEMBALIAN = "MENUNGGU_PENGEMBALIAN"
BUKTI_PENGEMBALIAN_DIAJUKAN = "BUKTI_PENGEMBALIAN_DIAJUKAN"
STATUS_PEMBATALAN = (PEMBATALAN_DIAJUKAN, MENUNGGU_PENGEMBALIAN, BUKTI_PENGEMBALIAN_DIAJUKAN)
STATUS_BERHASIL = (DISETUJUI, SELESAI) + STATUS_PEMBATALAN  # menahan barang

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
        self.folder_bukti = os.path.join(folder_privat, "bukti_pengambilan")
        self.folder_bukti_kembali = os.path.join(folder_privat, "bukti_pengembalian")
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
        if not boleh_klaim_barang(akun):
            raise TidakBerwenang("Akun tidak dapat melakukan transaksi.")
        return dict(akun, nim=nim)

    def _akun_by_id(self, account_id: str) -> tuple[str, dict] | tuple[None, None]:
        for nim, akun in self.auth._muat().items():
            if isinstance(akun, dict) and akun.get("account_id") == account_id:
                return nim, akun
        return None, None

    def _peran(self, account_id, laporan):
        return "penemu" if laporan.get("owner_account_id") == account_id else None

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

    def ajukan_klaim(self, nim, sesi_token, report_id, bukti, path_foto):
        """B sudah mengambil barang; ajukan bukti, tanpa menyembunyikan laporan."""
        bukti = str(bukti or "").strip()[:500]
        with self.auth._kunci:
            akun = self._aktor(nim, sesi_token)
            alasan = self.status_publik_klaim(nim, sesi_token, report_id)
            if alasan:
                raise StatusTidakSesuai(alasan)
            item = self._cari_laporan(self._baca_laporan("Temuan"), report_id)
            data = self._baca_klaim()
            ident = str(uuid.uuid4()); waktu = sekarang_iso()
            foto = proses_gambar_ktm(path_foto, self.folder_bukti)
            klaim = {"id": ident, "report_id": item["ID"], "claimant_account_id": akun["account_id"],
                     "finder_account_id": item["owner_account_id"], "bukti": bukti, "foto_bukti": foto,
                     "status": DIAJUKAN, "lokasi_penitipan_awal": item.get("loc_pick", ""), "klaiman_ambil": waktu, "dibuat": waktu, "diperbarui": waktu,
                     "riwayat": [{"waktu": waktu, "dari": "", "ke": DIAJUKAN, "oleh": akun["account_id"], "catatan": "Bukti pengambilan diajukan"}]}
            data["klaim"][ident] = klaim
            try:
                with self._transaksi(self.path_klaim):
                    _tulis_json_atomic(self.path_klaim, data)
                    self._log(akun["account_id"], "BUKTI_DIAJUKAN", "klaim", ident, item["ID"])
            except Exception:
                try: os.remove(os.path.join(self.folder_bukti, foto))
                except OSError: pass
                raise
            return ident

    def tarik_klaim(self, nim, sesi_token, klaim_id):
        with self.auth._kunci:
            akun, data, klaim, temuan, laporan, peran = self._siapkan_aksi(nim, sesi_token, klaim_id)
            if peran != "klaiman" or klaim["status"] not in (DIAJUKAN, DISETUJUI):
                raise TidakBerwenang("Hanya pengaju permintaan aktif yang dapat menariknya.")
            if klaim["status"] == DISETUJUI and laporan.get("transaksi_id") == klaim_id:
                laporan["status"] = LAPORAN_AKTIF; laporan["transaksi_id"] = ""
            self._transisi(klaim, DIBATALKAN, akun["account_id"], "Permintaan ditarik pengambil")
            self._simpan_klaim_dan_laporan(akun,data,temuan,"PERMINTAAN_DITARIK",klaim)

    def tautan_whatsapp(self, nim, sesi_token, klaim_id):
        with self.auth._kunci:
            akun, _, klaim, _, laporan, peran = self._siapkan_aksi(nim, sesi_token, klaim_id)
            if peran != "klaiman" or klaim["status"] not in (DIAJUKAN, BUKTI_PENGEMBALIAN_DIAJUKAN):
                raise TidakBerwenang("WhatsApp hanya tersedia untuk pengaju permintaan aktif.")
            _, penemu = self._akun_by_id(laporan.get("owner_account_id"))
            nomor = normalisasi_telepon(str((penemu or {}).get("kontak") or ""))
            if not nomor:
                raise KesalahanKTM("Nomor WhatsApp penemu tidak tersedia.")
            pesan = (f"Halo, saya {akun.get('nama','')} dari TemuIn. Barang {laporan.get('keyword','')} "
                     f"(ID {laporan['ID']}) sudah saya ambil. Mohon periksa bukti dan konfirmasi pengambilan di TemuIn. Terima kasih.")
            if klaim["status"] == BUKTI_PENGEMBALIAN_DIAJUKAN:
                pesan = (f"Halo, saya {akun.get('nama','')} dari TemuIn. Barang {laporan.get('keyword','')} "
                         f"(ID {laporan['ID']}) sudah saya kembalikan ke {self._lokasi_kembali(klaim, laporan)}. "
                         "Mohon periksa bukti pengembalian di TemuIn. Terima kasih.")
                #? penanda awal query 
                #urlencode itu buat query (key=value) memasukkan pesan klo ada & jd aman (tdk disalahartikan sbg pemisah parameter URL, )
            return "https://wa.me/" + nomor[1:] + "?" + urlencode({"text": pesan})

    #kalo misal blm ada akun tp dh ada whatsapp (ini janggal sih emng)
    def tautan_whatsapp_lama(self, nim, sesi_token, report_id):
        """Kontak laporan lama saja; tidak mencatat klaim atau mengubah status."""
        with self.auth._kunci:
            akun = self._aktor(nim, sesi_token)
            item = self._cari_laporan(self._baca_laporan("Temuan"), report_id)
            if item.get("owner_account_id") or self.status_publik_klaim(nim, sesi_token, report_id) != "Penemu belum terhubung":
                raise TidakBerwenang("Kontak laporan lama tidak tersedia.")
            nomor = normalisasi_telepon(item.get("kontak", ""))
            if not nomor:
                raise KesalahanKTM("Nomor WhatsApp penemu tidak tersedia.")
            pesan = (f"Halo, saya {akun.get('nama','')} dari TemuIn. Saya ingin mengonfirmasi "
                     f"pengambilan barang {item.get('keyword','')} (ID {item['ID']}). "
                     "Jika sudah diserahkan, saya akan lampirkan bukti di sini. Terima kasih.")
            return "https://wa.me/" + nomor[1:] + "?" + urlencode({"text": pesan})

    def tautan_whatsapp_aduan(self, nim, sesi_token, report_id):
        """Penemu menghubungi pemilik barang hilang; tidak mengubah status."""
        with self.auth._kunci:
            akun = self._aktor(nim, sesi_token)
            item = self._cari_laporan(self._baca_laporan("Aduan"), report_id)
            if item.get("owner_account_id") == akun["account_id"] or item.get("nim") == akun["nim"]:
                raise TidakBerwenang("Ini laporan Anda.")
            if (item.get("status") or LAPORAN_AKTIF) != LAPORAN_AKTIF:
                raise StatusTidakSesuai("Aduan sudah selesai.")
            _, pemilik = self._akun_by_id(item.get("owner_account_id") or "__tidak_ada__")
            nomor = normalisasi_telepon(str((pemilik or item).get("kontak") or ""))
            if not nomor:
                raise KesalahanKTM("Nomor WhatsApp pemilik tidak tersedia.")
            pesan = (f"Halo, saya {akun.get('nama','')} dari TemuIn. Sepertinya saya menemukan "
                     f"{item.get('keyword','')} milikmu (ID {item['ID']}). Bisa sebutkan ciri khususnya?")
            return "https://wa.me/" + nomor[1:] + "?" + urlencode({"text": pesan})

    def path_bukti(self, nim, sesi_token, klaim_id):
        with self.auth._kunci:
            _, _, klaim, _, _, peran = self._siapkan_aksi(nim, sesi_token, klaim_id)
            if peran not in ("penemu", "klaiman"):
                raise TidakBerwenang("Bukti foto bersifat privat.")
            nama = klaim.get("foto_bukti", "")
            if not nama or os.path.basename(nama) != nama:
                return None
            path = os.path.join(self.folder_bukti, nama)
            return path if os.path.isfile(path) else None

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
        if klaim["claimant_account_id"] == akun["account_id"] and not akun.get("sengketa_nim"):
            peran = "klaiman"  # klaiman tidak pernah dianggap penemu/petugas klaimnya sendiri
        return akun, data, klaim, temuan, laporan, peran

    def _simpan_klaim_dan_laporan(self, akun, data, temuan, aksi, klaim) -> None:
        with self._transaksi(self.path_klaim, self.path_temuan):
            _tulis_json_atomic(self.path_klaim, data)
            self._tulis_laporan("Temuan", temuan)
            self._log(akun["account_id"], aksi, "klaim", klaim["id"],
                      f"{klaim['report_id']} {klaim['status']}")

    def putuskan_klaim(self, nim, sesi_token, klaim_id, setuju, alasan=""):
        with self.auth._kunci:
            akun, data, klaim, temuan, laporan, peran = self._siapkan_aksi(nim, sesi_token, klaim_id)
            if peran != "penemu":
                raise TidakBerwenang("Hanya penemu dapat menyetujui atau menolak.")
            if klaim["status"] not in (DIAJUKAN, DISETUJUI):
                raise StatusTidakSesuai("Permintaan sudah diputuskan.")
            if setuju:
                if not klaim.get("klaiman_ambil") or not klaim.get("foto_bukti") or not self.path_bukti(nim,sesi_token,klaim_id):
                    raise StatusTidakSesuai("Bukti foto pengambilan belum tersedia. Minta pengambil menarik dan mengajukan ulang.")
                if (laporan.get("status") or LAPORAN_AKTIF) != LAPORAN_AKTIF:
                    raise StatusTidakSesuai("Barang tidak lagi tersedia.")
                self._transisi(klaim, SELESAI, akun["account_id"], "Penemu menyetujui bukti pengambilan")
                klaim["diserahkan"] = {"oleh": akun["account_id"], "peran": "penemu", "waktu": sekarang_iso()}
                laporan["status"] = LAPORAN_SELESAI; laporan["transaksi_id"] = klaim_id
                for lain in data["klaim"].values():
                    if lain["id"] != klaim_id and lain["report_id"] == klaim["report_id"] and lain["status"] == DIAJUKAN:
                        self._transisi(lain, DITOLAK, akun["account_id"], "Barang sudah diambil pemilik lain")
                aksi = "TRANSAKSI_SELESAI"
            else:
                alasan = self._wajib_teks(alasan, MIN_ALASAN, "Alasan penolakan")
                self._transisi(klaim, DITOLAK, akun["account_id"], alasan)
                klaim["keputusan"] = {"oleh": akun["account_id"], "alasan": alasan, "waktu": sekarang_iso()}
                if laporan.get("transaksi_id") == klaim_id and laporan.get("status") == LAPORAN_MENUNGGU:
                    laporan["status"] = LAPORAN_AKTIF; laporan["transaksi_id"] = ""
                aksi = "BUKTI_DITOLAK"
            self._simpan_klaim_dan_laporan(akun,data,temuan,aksi,klaim)

    def ajukan_pembatalan(self, nim, sesi_token, klaim_id, alasan: str) -> None:
        """Ajukan pembatalan oleh salah satu pihak."""
        alasan = self._wajib_teks(alasan, MIN_ALASAN, "Alasan pembatalan")
        with self.auth._kunci:
            akun, data, klaim, temuan, laporan, peran = self._siapkan_aksi(nim, sesi_token, klaim_id)
            if peran is None:
                raise TidakBerwenang("Anda tidak terlibat dalam transaksi ini.")
            if klaim["status"] != SELESAI:
                raise StatusTidakSesuai("Hanya transaksi selesai yang dapat diajukan pembatalan.")
            self._pastikan_laporan_tertahan(klaim, laporan)
            lokasi = self._lokasi_kembali(klaim, laporan)
            klaim.setdefault("lokasi_penitipan_awal", lokasi)
            # Bukti lama tetap tersimpan dalam riwayat; tidak bisa dipakai ulang.
            klaim.pop("foto_bukti_kembali", None)
            self._transisi(klaim, PEMBATALAN_DIAJUKAN, akun["account_id"], alasan)
            klaim["pembatalan"] = {"oleh": akun["account_id"], "alasan": alasan, "waktu": sekarang_iso()}
            self._simpan_klaim_dan_laporan(akun, data, temuan, "PEMBATALAN_DIAJUKAN", klaim)

    @staticmethod
    def _pastikan_laporan_tertahan(klaim, laporan):
        if laporan.get("status") != LAPORAN_SELESAI or laporan.get("transaksi_id") != klaim["id"]:
            raise StatusTidakSesuai("Laporan tidak terkait dengan transaksi selesai ini.")

    @staticmethod
    def _lokasi_kembali(klaim, laporan):
        lokasi = klaim.get("lokasi_penitipan_awal") or laporan.get("loc_pick", "")
        if not str(lokasi).strip() or str(lokasi).strip() == "-":
            raise StatusTidakSesuai("Lokasi penitipan awal tidak tersedia. Periksa laporan asli.")
        if lokasi != laporan.get("loc_pick"):
            raise StatusTidakSesuai("Lokasi penitipan telah berubah. Periksa laporan asli.")
        return lokasi

    def konfirmasi_pembatalan(self, nim, sesi_token, klaim_id) -> None:
        """Persetujuan pembatalan saja, belum membuka kembali laporan."""
        with self.auth._kunci:
            akun, data, klaim, temuan, laporan, peran = self._siapkan_aksi(nim, sesi_token, klaim_id)
            if peran not in ("penemu", "klaiman") or klaim.get("pembatalan", {}).get("oleh") == akun["account_id"]:
                raise TidakBerwenang("Pembatalan hanya dapat dikonfirmasi oleh pihak lainnya.")
            if klaim["status"] != PEMBATALAN_DIAJUKAN:
                raise StatusTidakSesuai("Tidak ada pengajuan pembatalan.")
            self._pastikan_laporan_tertahan(klaim, laporan)
            lokasi = self._lokasi_kembali(klaim, laporan)
            klaim["lokasi_penitipan_awal"] = lokasi
            klaim["pembatalan"]["lokasi_kembali"] = lokasi
            klaim.pop("foto_bukti_kembali", None)
            self._transisi(klaim, MENUNGGU_PENGEMBALIAN, akun["account_id"], "Pembatalan diterima; pengambil wajib mengembalikan barang ke " + lokasi)
            self._simpan_klaim_dan_laporan(akun, data, temuan, "PEMBATALAN_DITERIMA", klaim)

    def ajukan_bukti_pengembalian(self, nim, sesi_token, klaim_id, path_foto):
        """Hanya pengambil mengunggah foto setelah barang dikembalikan."""
        with self.auth._kunci:
            akun, data, klaim, temuan, laporan, peran = self._siapkan_aksi(nim, sesi_token, klaim_id)
            if peran != "klaiman":
                raise TidakBerwenang("Hanya pengambil dapat mengirim bukti pengembalian.")
            if klaim["status"] != MENUNGGU_PENGEMBALIAN:
                raise StatusTidakSesuai("Transaksi belum menunggu bukti pengembalian.")
            self._pastikan_laporan_tertahan(klaim, laporan)
            lokasi = self._lokasi_kembali(klaim, laporan)
            foto = proses_gambar_ktm(path_foto, self.folder_bukti_kembali)
            klaim["foto_bukti_kembali"] = foto
            klaim.setdefault("bukti_pengembalian_riwayat", []).append({"foto": foto, "lokasi": lokasi, "oleh": akun["account_id"], "waktu": sekarang_iso()})
            self._transisi(klaim, BUKTI_PENGEMBALIAN_DIAJUKAN, akun["account_id"], "Bukti pengembalian diajukan di " + lokasi)
            try:
                self._simpan_klaim_dan_laporan(akun, data, temuan, "BUKTI_PENGEMBALIAN_DIAJUKAN", klaim)
            except Exception:
                try: os.remove(os.path.join(self.folder_bukti_kembali, foto))
                except OSError: pass
                raise

    def path_bukti_pengembalian(self, nim, sesi_token, klaim_id):
        with self.auth._kunci:
            _, _, klaim, _, _, peran = self._siapkan_aksi(nim, sesi_token, klaim_id)
            if peran not in ("penemu", "klaiman"):
                raise TidakBerwenang("Bukti pengembalian bersifat privat.")
            nama = klaim.get("foto_bukti_kembali", "")
            if not nama or os.path.basename(nama) != nama:
                return None
            path = os.path.join(self.folder_bukti_kembali, nama)
            return path if os.path.isfile(path) else None

    def putuskan_pengembalian(self, nim, sesi_token, klaim_id, setuju, alasan=""):
        with self.auth._kunci:
            akun, data, klaim, temuan, laporan, peran = self._siapkan_aksi(nim, sesi_token, klaim_id)
            if peran != "penemu":
                raise TidakBerwenang("Hanya penemu dapat memutuskan bukti pengembalian.")
            if klaim["status"] != BUKTI_PENGEMBALIAN_DIAJUKAN:
                raise StatusTidakSesuai("Tidak ada bukti pengembalian yang menunggu konfirmasi.")
            self._pastikan_laporan_tertahan(klaim, laporan)
            lokasi = self._lokasi_kembali(klaim, laporan)
            if setuju:
                if not self.path_bukti_pengembalian(nim, sesi_token, klaim_id):
                    raise StatusTidakSesuai("Foto bukti pengembalian tidak tersedia.")
                self._transisi(klaim, DIBATALKAN, akun["account_id"], "Penemu menyetujui bukti pengembalian di " + lokasi)
                laporan["status"] = LAPORAN_AKTIF
                laporan["transaksi_id"] = ""
                aksi = "TRANSAKSI_DIBUKA_KEMBALI"
            else:
                alasan = self._wajib_teks(alasan, MIN_ALASAN, "Alasan penolakan bukti")
                self._transisi(klaim, MENUNGGU_PENGEMBALIAN, akun["account_id"], alasan)
                klaim["alasan_bukti_kembali_ditolak"] = alasan
                aksi = "BUKTI_PENGEMBALIAN_DITOLAK"
            self._simpan_klaim_dan_laporan(akun, data, temuan, aksi, klaim)

    def tolak_pembatalan(self, nim, sesi_token, klaim_id, alasan: str) -> None:
        alasan = self._wajib_teks(alasan, MIN_ALASAN, "Alasan")
        with self.auth._kunci:
            akun, data, klaim, temuan, _, peran = self._siapkan_aksi(nim, sesi_token, klaim_id)
            if peran not in ("penemu", "klaiman") or klaim.get("pembatalan", {}).get("oleh") == akun["account_id"]:
                raise TidakBerwenang("Pembatalan hanya dapat ditolak oleh pihak lainnya.")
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
            "foto_bukti": bool(klaim.get("foto_bukti")),
            "foto_bukti_kembali": bool(klaim.get("foto_bukti_kembali")),
            "lokasi_kembali": klaim.get("lokasi_penitipan_awal") or (laporan or {}).get("loc_pick", ""),
            "alasan_bukti_kembali_ditolak": klaim.get("alasan_bukti_kembali_ditolak", ""),
            "pengaju_pembatalan": (klaim.get("pembatalan") or {}).get("oleh", ""),
        }
        if peran in ("penemu", "klaiman"):
            hasil["bukti"] = klaim.get("bukti", "")
        if peran == "penemu":
            nim_k, akun_k = self._akun_by_id(klaim["claimant_account_id"])
            hasil["klaiman"] = (f"{akun_k.get('nama', '-')} | NIM {nim_k} | {akun_k.get('kontak', '-')}"
                                if akun_k else "Akun klaiman sudah tidak aktif")
        if peran == "klaiman":
            hasil["ambil_di"] = (laporan or {}).get("loc_pick", "-")
            nim_p, akun_p = self._akun_by_id((laporan or {}).get("owner_account_id", ""))
            hasil["penemu"] = f"{akun_p.get('nama','-')} | NIM {nim_p}" if akun_p else "Penemu tidak tersedia"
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
            ringkas["boleh_putus_pembatalan"] = ringkas["pengaju_pembatalan"] != saya
            st = klaim["status"]
            # Setiap transaksi berada tepat di satu tab per akun.
            if st in (DIAJUKAN, DISETUJUI):
                kunci = "klaim_saya" if peran == "klaiman" else "perlu_persetujuan"
            elif st in STATUS_PEMBATALAN:
                kunci = "pengambilan"
            elif st in (SELESAI, DIBATALKAN, DITOLAK):
                kunci = "riwayat"
            else:
                continue
            hasil[kunci].append(ringkas)
        return hasil

    def status_publik_klaim(self, nim: str, sesi_token: str, report_id: str) -> str:
        """Apakah akun login boleh mengklaim laporan ini: '' bila boleh, atau alasannya."""
        try:
            akun = self._aktor(nim, sesi_token)
        except Exception:
            return "Sesi berakhir."
        if not boleh_klaim_barang(akun):
            return "Akun tidak dapat melakukan transaksi."
        try:
            item = self._cari_laporan(self._baca_laporan("Temuan"), report_id)
        except (KesalahanKTM, KesalahanData):
            return "Laporan tidak ditemukan."
        if item.get("owner_account_id") == akun["account_id"] or (
                not item.get("owner_account_id") and item.get("nim") == akun["nim"]):
            return "Ini laporan Anda."
        if (item.get("status") or LAPORAN_AKTIF) != LAPORAN_AKTIF:
            return "Barang sedang diproses."
        _, finder = self._akun_by_id(item.get("owner_account_id") or "__tidak_ada__")
        if not finder:
            return "Penemu belum terhubung"
        for k in self._baca_klaim()["klaim"].values():
            if k["report_id"] == item["ID"] and k["claimant_account_id"] == akun["account_id"] and k["status"] in (DIAJUKAN,) + STATUS_BERHASIL:
                return "Permintaan sudah diajukan."
        return ""

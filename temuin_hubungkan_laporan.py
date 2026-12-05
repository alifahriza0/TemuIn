"""Satu kali per laporan lama; bukan fitur pengguna. Jalankan lokal setelah pemilik diverifikasi langsung."""
import argparse
import os
import unicodedata
from collections import Counter
from temuin_validation import normalisasi_telepon, validasi_nim
from temuin_storage import baca_csv, buat_backup
from temuin_auth import LayananAuth
from temuin_ktm import LayananKTM
from temuin_klaim import LayananKlaim


def nama_normal(nama):
    return " ".join(unicodedata.normalize("NFC", str(nama or "")).casefold().split())


def rencana_batch(srv):
    """Cocokkan tiga atribut lokal; tidak membuktikan identitas pemilik."""
    akun = srv.auth._muat()
    jumlah_id = Counter(a.get("account_id") for a in akun.values() if isinstance(a, dict))
    rencana = []
    for tipe, path in (("Temuan", srv.path_temuan), ("Aduan", srv.path_aduan)):
        if not os.path.isfile(path):
            continue
        _, rows = baca_csv(path)
        jumlah_laporan = Counter(str(r.get("ID") or "").upper() for r in rows)
        for row in rows:
            ident = str(row.get("ID") or "")
            if not ident or jumlah_laporan[ident.upper()] != 1 or row.get("owner_account_id") or row.get("transaksi_id"):
                continue
            nim = str(row.get("nim") or "").strip()
            a = akun.get(nim)
            if validasi_nim(nim) or not isinstance(a, dict) or a.get("role") == "admin" or a.get("sengketa_nim"):
                continue
            aid = a.get("account_id")
            nama = nama_normal(row.get("nama_lengkap"))
            nomor = normalisasi_telepon(row.get("kontak", ""))
            if (aid and jumlah_id[aid] == 1 and nama and nomor and nama == nama_normal(a.get("nama"))
                    and nomor == normalisasi_telepon(a.get("kontak", ""))):
                rencana.append((tipe, ident, nim, aid))
    return rencana


def terapkan_batch(srv, rencana):
    """Terapkan hanya daftar yang ditinjau; periksa ulang dan cadangkan CSV."""
    if not rencana:
        return 0
    with srv.auth._kunci:
        if rencana != rencana_batch(srv):
            raise ValueError("Data berubah; jalankan dry run kembali.")
        perubahan = {}
        for tipe, path in (("Temuan", srv.path_temuan), ("Aduan", srv.path_aduan)):
            pasangan = {ident: aid for t, ident, _, aid in rencana if t == tipe}
            if not pasangan:
                continue
            _, rows = baca_csv(path)
            for row in rows:
                if row.get("ID") in pasangan:
                    row["owner_account_id"] = pasangan[row["ID"]]
            perubahan[tipe] = (path, rows)
        for path, _ in perubahan.values():
            buat_backup(path, os.path.join(os.path.dirname(path), "backups"))
        with srv._transaksi(*(path for path, _ in perubahan.values())):
            for tipe, (_, rows) in perubahan.items():
                srv._tulis_laporan(tipe, rows)
            for tipe, ident, _, aid in rencana:
                srv._log("LOCAL_MAINTENANCE", "LAPORAN_LAMA_DIHUBUNGKAN", tipe, ident, aid)
    return len(rencana)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tipe',nargs='?',choices=['Temuan','Aduan'])
    parser.add_argument('--batch',action='store_true',help='Cocokkan nama, NIM dan nomor WhatsApp sekaligus.')
    parser.add_argument('id_laporan',nargs='?')
    parser.add_argument('nim',nargs='?')
    parser.add_argument('--apply',action='store_true',help='Simpan setelah pemilik diperiksa secara langsung.')
    args=parser.parse_args()
    folder=os.path.dirname(os.path.abspath(__file__))
    auth=LayananAuth(os.path.join(folder,'akun.json'))
    srv=LayananKlaim(auth,LayananKTM(auth))
    if args.batch:
        if args.tipe or args.id_laporan or args.nim:
            parser.error("--batch tidak menggunakan argumen laporan individual.")
        rencana = rencana_batch(srv)
        for tipe, ident, nim, _ in rencana:
            print(f"{tipe} {ident} -> NIM {nim}")
        print(f"{len(rencana)} laporan cocok. Laporan tanpa akun atau dengan data berbeda dilewati.")
        if not args.apply or not rencana:
            print("Dry run / tidak ada perubahan.")
            return
        print("Cocoknya tiga data bukan bukti identitas. Periksa daftar sebelum melanjutkan.")
        if input("Ketik HUBUNGKAN untuk menyimpan: ").strip() != "HUBUNGKAN":
            print("Dibatalkan."); return
        print(f"{terapkan_batch(srv, rencana)} laporan dihubungkan. Data lama dicadangkan.")
        return
    if not all((args.tipe, args.id_laporan, args.nim)):
        parser.error("Gunakan --batch atau isi tipe, ID laporan, dan NIM.")
    akun=auth._muat().get(args.nim,{})
    if not akun.get('account_id') or akun.get('role')=='admin':
        parser.error('Akun tujuan belum ada atau belum pernah login.')
    daftar=srv._baca_laporan(args.tipe); row=srv._cari_laporan(daftar,args.id_laporan)
    if row.get('owner_account_id'):
        parser.error('Laporan sudah memiliki pemilik. Tidak diubah.')
    if row.get('nim','').strip()!=args.nim:
        parser.error('NIM pada laporan tidak cocok. Tidak diubah.')
    print(f"Laporan {row['ID']} akan dihubungkan ke NIM {args.nim}. Periksa identitas pemilik secara langsung.")
    if not args.apply:
        print('Dry run: tidak ada perubahan. Tambahkan --apply hanya setelah pemeriksaan.')
        return
    if input('Ketik HUBUNGKAN untuk melanjutkan: ').strip()!='HUBUNGKAN':
        print('Dibatalkan.'); return
    row['owner_account_id']=akun['account_id']
    path=srv.path_temuan if args.tipe=='Temuan' else srv.path_aduan
    with srv._transaksi(path):
        srv._tulis_laporan(args.tipe,daftar)
        srv._log('LOCAL_MAINTENANCE','LAPORAN_LAMA_DIHUBUNGKAN',args.tipe,row['ID'],akun['account_id'])
    print('Laporan berhasil dihubungkan. Baris dan foto tidak dihapus.')

if __name__=='__main__': main()

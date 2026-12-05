import os
import tempfile
import unittest
from pathlib import Path
from urllib.parse import unquote_plus
from PIL import Image
from temuin_auth import LayananAuth, KesalahanAuth, _tulis_json_atomic
from temuin_ktm import LayananKTM
from temuin_klaim import (LayananKlaim, LAPORAN_AKTIF, LAPORAN_SELESAI, MENUNGGU_PENGEMBALIAN,
    BUKTI_PENGEMBALIAN_DIAJUKAN, DIBATALKAN, SELESAI)

class PengembalianV5(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        root=Path(tmp.name); self.foto=str(root/'foto.png')
        Image.new('RGB',(220,220),'green').save(self.foto)
        self.auth=LayananAuth(str(root/'akun.json'))
        self.srv=LayananKlaim(self.auth,LayananKTM(self.auth))
        def akun(i):
            nim=f'1000000{i}'
            self.auth.daftar_akun('Mahasiswa Uji',nim,f'8123456789{i}','abc12345','abc12345',self.foto)
            return nim,self.auth.masuk(nim,'abc12345').sesi_token
        self.a,self.b,self.c=[akun(i) for i in (1,2,3)]
        self.lokasi='Sekretariat Ditsama (GKU 1)'
        self.rid=self.srv.buat_laporan(*self.a,'Temuan',{'keyword':'Dompet','loc_found':'GKU 2','loc_pick':self.lokasi})['ID']
        self.k=self.srv.ajukan_klaim(*self.b,self.rid,'Sudah diambil',self.foto)
        self.srv.putuskan_klaim(*self.a,self.k,True)
    def state(self):
        return self.srv._baca_klaim()['klaim'][self.k]['status']
    def report(self):
        return self.srv._baca_laporan('Temuan')[0]
    def held(self):
        self.assertEqual(self.report()['status'],LAPORAN_SELESAI)
        self.assertEqual(self.report()['transaksi_id'],self.k)
        self.assertEqual(self.report()['loc_pick'],self.lokasi)
        self.assertEqual(self.report()['loc_found'],'GKU 2')
        self.assertTrue(self.srv.status_publik_klaim(*self.c,self.rid))
    def accept(self, reverse=False):
        first,second=(self.b,self.a) if reverse else (self.a,self.b)
        self.srv.ajukan_pembatalan(*first,self.k,'Barang ternyata salah')
        self.srv.konfirmasi_pembatalan(*second,self.k)
        self.assertEqual(self.state(),MENUNGGU_PENGEMBALIAN); self.held()
    def upload(self):
        self.srv.ajukan_bukti_pengembalian(*self.b,self.k,self.foto)
        self.assertEqual(self.state(),BUKTI_PENGEMBALIAN_DIAJUKAN); self.held()
    def test_finder_request_full_flow(self):
        self.accept(); self.upload()
        for actor in (self.a,self.b):
            k=self.srv.ringkasan_saya(*actor)['pengambilan'][0]
            self.assertEqual(k['lokasi_kembali'],self.lokasi)
            self.assertTrue(k['foto_bukti_kembali'])
        self.assertIn(self.lokasi,unquote_plus(self.srv.tautan_whatsapp(*self.b,self.k)))
        self.srv.putuskan_pengembalian(*self.a,self.k,True)
        self.assertEqual(self.state(),DIBATALKAN)
        self.assertEqual(self.report()['status'],LAPORAN_AKTIF)
        self.assertEqual(self.report()['loc_pick'],self.lokasi)
        self.assertEqual(self.report()['loc_found'],'GKU 2')
        self.assertEqual(self.report()['transaksi_id'],'')
        self.assertEqual(self.srv.status_publik_klaim(*self.c,self.rid),'')
        self.assertTrue(self.srv.path_bukti(*self.a,self.k))
        self.assertTrue(self.srv.path_bukti_pengembalian(*self.a,self.k))
    def test_claimant_request_and_authorization(self):
        self.accept(reverse=True)
        for actor in (self.a,self.c):
            with self.assertRaises(KesalahanAuth): self.srv.ajukan_bukti_pengembalian(*actor,self.k,self.foto)
        with self.assertRaises(KesalahanAuth): self.srv.putuskan_pengembalian(*self.a,self.k,True)
        self.upload()
        for actor in (self.b,self.c):
            with self.assertRaises(KesalahanAuth): self.srv.putuskan_pengembalian(*actor,self.k,True)
        with self.assertRaises(KesalahanAuth): self.srv.path_bukti_pengembalian(*self.c,self.k)
        self.held(); self.srv.putuskan_pengembalian(*self.a,self.k,True)
    def test_invalid_or_missing_photo(self):
        self.accept()
        with self.assertRaises(KesalahanAuth): self.srv.ajukan_bukti_pengembalian(*self.b,self.k,'')
        self.held(); self.upload()
        os.remove(self.srv.path_bukti_pengembalian(*self.a,self.k))
        with self.assertRaises(KesalahanAuth): self.srv.putuskan_pengembalian(*self.a,self.k,True)
        self.held()
    def test_reject_photo_retry_keeps_history(self):
        self.accept(); self.upload(); first=self.srv.path_bukti_pengembalian(*self.a,self.k)
        self.srv.putuskan_pengembalian(*self.a,self.k,False,'Lokasi tidak jelas')
        self.assertEqual(self.state(),MENUNGGU_PENGEMBALIAN); self.held()
        with self.assertRaises(KesalahanAuth): self.srv.putuskan_pengembalian(*self.a,self.k,True)
        self.upload(); second=self.srv.path_bukti_pengembalian(*self.a,self.k)
        self.assertNotEqual(first,second); self.assertTrue(os.path.isfile(first))
        self.srv.putuskan_pengembalian(*self.a,self.k,True)
        self.assertEqual(len(self.srv._baca_klaim()['klaim'][self.k]['bukti_pengembalian_riwayat']),2)
    def test_location_unchangeable_and_legacy(self):
        data=self.srv._baca_klaim(); data['klaim'][self.k].pop('lokasi_penitipan_awal')
        _tulis_json_atomic(self.srv.path_klaim,data)
        self.accept(); rows=self.srv._baca_laporan('Temuan'); rows[0]['loc_pick']='Lokasi lain'
        self.srv._tulis_laporan('Temuan',rows)
        with self.assertRaises(KesalahanAuth): self.srv.ajukan_bukti_pengembalian(*self.b,self.k,self.foto)
        self.assertEqual(self.report()['status'],LAPORAN_SELESAI)
    def test_reject_cancellation(self):
        self.srv.ajukan_pembatalan(*self.a,self.k,'Salah barang')
        self.srv.tolak_pembatalan(*self.b,self.k,'Tidak setuju')
        self.assertEqual(self.state(),SELESAI); self.held()
    def test_pending_v4_request_compatible(self):
        self.srv.ajukan_pembatalan(*self.a,self.k,'Salah barang')
        data=self.srv._baca_klaim(); data['klaim'][self.k].pop('lokasi_penitipan_awal')
        _tulis_json_atomic(self.srv.path_klaim,data)
        self.srv.konfirmasi_pembatalan(*self.b,self.k); self.held(); self.upload()
        self.srv.putuskan_pengembalian(*self.a,self.k,True)
        self.assertEqual(self.report()['status'],LAPORAN_AKTIF)

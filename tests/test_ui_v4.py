import tempfile
import unittest
from pathlib import Path
from PIL import Image
from temuin_auth import LayananAuth, KesalahanAuth
from temuin_ktm import LayananKTM
from temuin_klaim import LayananKlaim, LAPORAN_AKTIF, LAPORAN_SELESAI
from temuin_validation import MIN_PASSWORD, validasi_password
from temuin_ui_state import batas_daftar

class UpdateV4(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        base = Path(tmp.name); self.foto = str(base/'foto.png')
        Image.new('RGB',(220,220),'blue').save(self.foto)
        self.auth=LayananAuth(str(base/'akun.json'))
        self.srv=LayananKlaim(self.auth,LayananKTM(self.auth))
    def reg(self,n):
        nim=f'1000000{n}'
        self.auth.daftar_akun('Mahasiswa Uji',nim,f'8123456789{n}','abc12345','abc12345',self.foto)
        return nim,self.auth.masuk(nim,'abc12345').sesi_token
    def scenario(self):
        a,b=self.reg(1),self.reg(2)
        rid=self.srv.buat_laporan(*a,'Temuan',{'keyword':'Kalkulator','loc_pick':'Sekretariat Ditsama'})['ID']
        k=self.srv.ajukan_klaim(*b,rid,'Bukti',self.foto)
        return a,b,rid,k
    def assert_tab(self,actor,ident,tab):
        r=self.srv.ringkasan_saya(*actor)
        for key in ('klaim_saya','perlu_persetujuan','pengambilan','riwayat'):
            self.assertEqual([k['id'] for k in r[key]].count(ident),int(key==tab))
    def test_short_password_registration_and_reset(self):
        self.assertEqual(MIN_PASSWORD,8)
        self.assertIsNotNone(validasi_password('1234567','1234567'))
        a=self.reg(1)
        self.auth.reset_password(a[0],'Mahasiswa Uji','81234567891','def12345','def12345')
        self.auth.masuk(a[0],'def12345')
    def test_tabs_and_cancel_accept(self):
        a,b,rid,k=self.scenario()
        self.assert_tab(a,k,'perlu_persetujuan'); self.assert_tab(b,k,'klaim_saya')
        self.srv.putuskan_klaim(*a,k,True)
        for actor in (a,b): self.assert_tab(actor,k,'riwayat')
        self.srv.ajukan_pembatalan(*a,k,'Bukan pemilik barang')
        for actor in (a,b): self.assert_tab(actor,k,'pengambilan')
        self.assertFalse(self.srv.ringkasan_saya(*a)['pengambilan'][0]['boleh_putus_pembatalan'])
        self.assertTrue(self.srv.ringkasan_saya(*b)['pengambilan'][0]['boleh_putus_pembatalan'])
        self.srv.konfirmasi_pembatalan(*b,k)
        for actor in (a,b): self.assert_tab(actor,k,'pengambilan')
        self.srv.ajukan_bukti_pengembalian(*b,k,self.foto)
        for actor in (a,b): self.assert_tab(actor,k,'pengambilan')
        self.srv.putuskan_pengembalian(*a,k,True)
        for actor in (a,b): self.assert_tab(actor,k,'riwayat')
        self.assertEqual(self.srv._baca_laporan('Temuan')[0]['status'],LAPORAN_AKTIF)
    def test_tabs_reject_and_withdraw(self):
        a,b,rid,k=self.scenario(); self.srv.putuskan_klaim(*a,k,False,'Bukti tidak cocok')
        for actor in (a,b): self.assert_tab(actor,k,'riwayat')
        k=self.srv.ajukan_klaim(*b,rid,'Bukti',self.foto); self.srv.tarik_klaim(*b,k)
        for actor in (a,b): self.assert_tab(actor,k,'riwayat')
    def test_reject_cancellation(self):
        a,b,rid,k=self.scenario(); self.srv.putuskan_klaim(*a,k,True)
        self.srv.ajukan_pembatalan(*b,k,'Barang salah'); self.srv.tolak_pembatalan(*a,k,'Barang belum kembali')
        for actor in (a,b): self.assert_tab(actor,k,'riwayat')
        self.assertEqual(self.srv._baca_laporan('Temuan')[0]['status'],LAPORAN_SELESAI)
    def test_pagination(self):
        self.assertEqual(batas_daftar(4,2,0),(0,2,2))
        self.assertEqual(batas_daftar(4,2,2),(2,4,2))
        self.assertEqual(batas_daftar(4,2,9),(2,4,2))
        self.assertEqual(batas_daftar(4,5,2),(0,4,0))
        self.assertEqual(batas_daftar(0,2,5),(0,0,0))
if __name__=='__main__': unittest.main()

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from temuin_auth import LayananAuth, KesalahanAuth, hash_password, _tulis_json_atomic
from temuin_ktm import LayananKTM
from temuin_klaim import LayananKlaim, LAPORAN_AKTIF, LAPORAN_SELESAI, DIAJUKAN, DITOLAK, DIBATALKAN, SELESAI
from temuin_storage import baca_csv

PW = 'PasswordUjiAman2026!'
class TemuinFinal(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name); self.foto = self.base/'foto.png'
        Image.new('RGB',(240,240),'blue').save(self.foto)
        self.auth = LayananAuth(str(self.base/'akun.json'))
        self.srv = LayananKlaim(self.auth,LayananKTM(self.auth))
    def reg(self,n):
        nim=f'1000000{n}'
        self.auth.daftar_akun('Mahasiswa Uji',nim,f'8123456789{n}',PW,PW,str(self.foto))
        akun=self.auth.masuk(nim,PW)
        return nim,akun.sesi_token
    def scenario(self):
        a,b,c=[self.reg(n) for n in (1,2,3)]
        item=self.srv.buat_laporan(*a,'Temuan',{'keyword':'Kalkulator','loc_pick':'GKU 1','kategori':'ATK'})
        return a,b,c,item['ID']
    def status(self,id):
        return next(x['status'] for x in baca_csv(self.srv.path_temuan)[1] if x['ID']==id)
    def claim(self,b,id):
        return self.srv.ajukan_klaim(*b,id,'Sudah saya ambil',str(self.foto))
    def test_registration_no_email(self):
        a=self.reg(1); akun=self.auth._muat()[a[0]]
        self.assertNotIn('email',akun); self.assertNotIn('email_verified',akun)
        self.assertNotEqual(akun['hash'],PW); self.assertEqual(akun['role'],'user')
        self.assertTrue((self.base/'private'/'ktm'/akun['ktm_file']).is_file())
    def test_registration_bad_photo(self):
        with self.assertRaises(KesalahanAuth): self.auth.daftar_akun('Uji','10000001','81234567890',PW,PW,'')
        self.assertEqual(self.auth._muat(),{})
    def test_existing_login(self):
        salt='11'*16; data={'10000001':{'nama':'Akun Lama','salt':salt,'hash':hash_password(PW,salt),'kontak':'81234567890'}}
        _tulis_json_atomic(self.auth.path_akun,data)
        a=self.auth.masuk('10000001',PW); self.assertTrue(a.account_id)
        self.assertEqual(self.auth._muat()['10000001']['hash'],data['10000001']['hash'])
    def test_wrong_password_logout(self):
        a=self.reg(1)
        with self.assertRaises(KesalahanAuth): self.auth.masuk(a[0],'salah')
        self.auth.keluar(a[1])
        with self.assertRaises(KesalahanAuth): self.srv.ringkasan_saya(*a)
    def test_two_party_flow_and_photo(self):
        a,b,c,id=self.scenario(); k=self.claim(b,id)
        self.assertEqual(self.status(id),LAPORAN_AKTIF)
        self.assertTrue(self.srv.path_bukti(*a,k)); self.assertTrue(self.srv.path_bukti(*b,k))
        self.assertIn('https://wa.me/6281234567891?',self.srv.tautan_whatsapp(*b,k))
        for actor in (b,c):
            with self.assertRaises(KesalahanAuth): self.srv.putuskan_klaim(*actor,k,True)
        with self.assertRaises(KesalahanAuth): self.srv.path_bukti(*c,k)
        self.assertEqual(self.srv.status_publik_klaim(*c,id),'')
        self.srv.putuskan_klaim(*a,k,True)
        self.assertEqual(self.status(id),LAPORAN_SELESAI)
        for actor in (a,b): self.assertEqual(self.srv.ringkasan_saya(*actor)['riwayat'][0]['status'],SELESAI)
        self.assertFalse(self.srv.ringkasan_saya(*c)['riwayat'])
    def test_multiple_claims_and_rejection(self):
        a,b,c,id=self.scenario(); k=self.claim(b,id); k2=self.claim(c,id)
        self.srv.putuskan_klaim(*a,k2,True)
        self.assertEqual(self.srv._baca_klaim()['klaim'][k]['status'],DITOLAK)
        with self.assertRaises(KesalahanAuth): self.srv.putuskan_klaim(*a,k,True)
    def test_cancel_both_directions(self):
        for n in (1,2):
            with self.subTest(n=n):
                if n==1: a,b,c,id=self.scenario()
                else: id=self.srv.buat_laporan(*a,'Temuan',{'keyword':'Barang kedua','loc_pick':'Sekretariat Ditsama'})['ID']
                k=self.claim(b,id); self.srv.putuskan_klaim(*a,k,True)
                x,y=(a,b) if n==1 else (b,a)
                self.srv.ajukan_pembatalan(*x,k,'Barang salah')
                with self.assertRaises(KesalahanAuth): self.srv.konfirmasi_pembatalan(*x,k)
                with self.assertRaises(KesalahanAuth): self.srv.konfirmasi_pembatalan(*c,k)
                self.assertEqual(self.status(id),LAPORAN_SELESAI)
                self.srv.konfirmasi_pembatalan(*y,k); self.assertEqual(self.status(id),LAPORAN_SELESAI)
                self.srv.ajukan_bukti_pengembalian(*b,k,str(self.foto))
                self.srv.putuskan_pengembalian(*a,k,True); self.assertEqual(self.status(id),LAPORAN_AKTIF)
                self.assertEqual(self.srv._baca_klaim()['klaim'][k]['status'],DIBATALKAN)
    def test_withdraw_and_reject(self):
        a,b,c,id=self.scenario(); k=self.claim(b,id)
        with self.assertRaises(KesalahanAuth): self.srv.tarik_klaim(*c,k)
        self.srv.tarik_klaim(*b,k); self.assertEqual(self.status(id),LAPORAN_AKTIF)
        k=self.claim(b,id); self.srv.putuskan_klaim(*a,k,False,'Bukti salah')
        self.assertEqual(self.status(id),LAPORAN_AKTIF)
    def test_legacy_unowned_not_claimable(self):
        a,b,c,id=self.scenario(); rows=self.srv._baca_laporan('Temuan'); rows[0]['owner_account_id']=''; self.srv._tulis_laporan('Temuan',rows)
        with self.assertRaises(KesalahanAuth): self.claim(b,id)
        self.assertEqual(self.status(id),LAPORAN_AKTIF)
    def test_self_claim_and_no_photo(self):
        a,b,c,id=self.scenario()
        with self.assertRaises(KesalahanAuth): self.claim(a,id)
        with self.assertRaises(KesalahanAuth): self.srv.ajukan_klaim(*b,id,'','')
        self.assertEqual(self.status(id),LAPORAN_AKTIF)
    def test_report_uses_account_contact(self):
        a=self.reg(1); r=self.srv.buat_laporan(*a,'Temuan',{'keyword':'Dompet','kontak':'123'})
        self.assertEqual(r['kontak'],'+6281234567891')
    def test_reject_cancellation(self):
        a,b,c,id=self.scenario(); k=self.claim(b,id); self.srv.putuskan_klaim(*a,k,True)
        self.srv.ajukan_pembatalan(*a,k,'Barang salah')
        with self.assertRaises(KesalahanAuth): self.srv.tolak_pembatalan(*a,k,'Tidak benar')
        self.srv.tolak_pembatalan(*b,k,'Barang belum dikembalikan'); self.assertEqual(self.status(id),LAPORAN_SELESAI)
if __name__=='__main__': unittest.main()

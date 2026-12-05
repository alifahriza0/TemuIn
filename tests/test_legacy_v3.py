import tempfile
import unittest
from pathlib import Path
from PIL import Image
from temuin_auth import LayananAuth, KesalahanAuth
from temuin_ktm import LayananKTM
from temuin_klaim import LayananKlaim, LAPORAN_AKTIF, LAPORAN_SELESAI
from temuin_hubungkan_laporan import rencana_batch, terapkan_batch
from temuin_storage import baca_csv

class LegacyV3(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name); self.foto = str(base/'foto.png'); Image.new('RGB',(220,220)).save(self.foto)
        self.auth = LayananAuth(str(base/'akun.json')); self.srv = LayananKlaim(self.auth,LayananKTM(self.auth))
        self.a = self.reg('10000001','81234567891'); self.b = self.reg('10000002','81234567892')
        self.id = self.srv.buat_laporan(*self.a,'Temuan',{'keyword':'Dompet'})['ID']
        rows = self.srv._baca_laporan('Temuan'); rows[0]['owner_account_id']=''; self.srv._tulis_laporan('Temuan',rows)
    def reg(self,nim,nomor):
        pw='PasswordUjiAman2026!'; self.auth.daftar_akun('Mahasiswa Uji',nim,nomor,pw,pw,self.foto)
        return nim,self.auth.masuk(nim,pw).sesi_token
    def test_batch_claim_full_flow(self):
        sebelum=Path(self.srv.path_temuan).read_bytes(); plan=rencana_batch(self.srv)
        self.assertEqual(len(plan),1); self.assertEqual(Path(self.srv.path_temuan).read_bytes(),sebelum)
        self.assertEqual(terapkan_batch(self.srv,plan),1); self.assertEqual(rencana_batch(self.srv),[])
        self.assertEqual(self.srv.status_publik_klaim(*self.b,self.id),'')
        k=self.srv.ajukan_klaim(*self.b,self.id,'Bukti',self.foto)
        self.assertEqual(len(self.srv.ringkasan_saya(*self.b)['klaim_saya']),1)
        self.srv.putuskan_klaim(*self.a,k,True)
        self.assertEqual(self.srv._baca_laporan('Temuan')[0]['status'],LAPORAN_SELESAI)
    def test_mismatch_never_links(self):
        rows=self.srv._baca_laporan('Temuan'); rows[0]['kontak']='81200000000'; self.srv._tulis_laporan('Temuan',rows)
        self.assertEqual(rencana_batch(self.srv),[])
    def test_legacy_contact_no_status_change(self):
        before=Path(self.srv.path_temuan).read_bytes()
        self.assertIn('https://wa.me/6281234567891?',self.srv.tautan_whatsapp_lama(*self.b,self.id))
        self.assertEqual(Path(self.srv.path_temuan).read_bytes(),before)
        self.assertEqual(self.srv._baca_klaim()['klaim'],{})
        with self.assertRaises(KesalahanAuth): self.srv.tautan_whatsapp_lama(*self.a,self.id)
        with self.assertRaises(KesalahanAuth): self.srv.ajukan_klaim(*self.b,self.id,'Bukti',self.foto)
    def test_preserve_linked_report(self):
        terapkan_batch(self.srv,rencana_batch(self.srv))
        with self.assertRaises(KesalahanAuth): self.srv.tautan_whatsapp_lama(*self.b,self.id)
        self.assertEqual(rencana_batch(self.srv),[])
if __name__=='__main__': unittest.main()

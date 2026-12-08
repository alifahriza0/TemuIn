import tempfile
import unittest
from pathlib import Path
from temuin_auth import (LayananAuth, KredensialSalah, AkunTerkunci, ValidasiGagal,
                         SesiTidakValid, hash_password, _tulis_json_atomic)
OLD='PasswordLamaUji2026!'; NEW='PasswordBaruUji2026!'; NIM='10000001'; NAME='Mahasiswa Uji'; PHONE='081234567890'
class ResetPasswordTest(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.path=str(Path(temp.name)/'akun.json'); self.now=1000
        self.auth=LayananAuth(self.path,detik_sekarang=lambda:self.now)
        self.account={'nama':NAME,'kontak':'+6281234567890','salt':'11'*16,'hash':hash_password(OLD,'11'*16),'role':'user','account_id':'12345678-1234-4123-8123-123456789abc','ktm_file':'keep.png'}
        _tulis_json_atomic(self.path,{NIM:self.account})
    def reset(self,nim=NIM,name=NAME,phone=PHONE,password=NEW,confirm=NEW):
        self.auth.reset_password(nim,name,phone,password,confirm)
    def test_success_preserves_identity_and_revokes_session(self):
        session=self.auth.masuk(NIM,OLD)
        self.reset(name='  mahasiswa   UJI ',phone='81234567890')
        data=self.auth._muat()[NIM]
        self.assertNotEqual(data['salt'],self.account['salt']); self.assertNotEqual(data['hash'],self.account['hash'])
        for k in self.account.keys()-{'salt','hash'}: self.assertEqual(data[k],self.account[k])
        with self.assertRaises(SesiTidakValid): self.auth._periksa_sesi(NIM,session.sesi_token,self.now)
        with self.assertRaises(KredensialSalah): self.auth.masuk(NIM,OLD)
        self.assertEqual(self.auth.masuk(NIM,NEW).account_id,self.account['account_id'])
    def test_wrong_identity_no_change(self):
        for args in ({'nim':'10000002'},{'name':'Orang Lain'},{'phone':'081234567891'}):
            with self.assertRaises(KredensialSalah): self.reset(**args)
        self.assertEqual(self.auth._muat()[NIM],self.account)
    def test_invalid_password_and_confirmation(self):
        for args in ({'password':'pendek','confirm':'pendek'},{'confirm':'BerbedaPassword2026!'}):
            with self.assertRaises(ValidasiGagal): self.reset(**args)
        self.assertEqual(self.auth._muat()[NIM],self.account)
    def test_persistent_lockout_separate_from_login(self):
        for _ in range(4):
            with self.assertRaises(KredensialSalah): self.reset(name='Salah')
        with self.assertRaises(AkunTerkunci): self.reset(name='Salah')
        self.auth=LayananAuth(self.path,detik_sekarang=lambda:self.now)
        self.auth.masuk(NIM,OLD)
        with self.assertRaises(AkunTerkunci): self.reset()
        self.now+=301; self.reset(); self.auth.masuk(NIM,NEW)
    def test_admin_not_resettable(self):
        data=self.auth._muat(); data[NIM]['role']='admin'; _tulis_json_atomic(self.path,data)
        with self.assertRaises(KredensialSalah): self.reset()
        self.assertEqual(self.auth._muat()[NIM]['hash'],self.account['hash'])
    def test_legacy_phone_and_account_without_phone(self):
        data=self.auth._muat(); data[NIM]['kontak']='0812-3456-7890'; _tulis_json_atomic(self.path,data)
        self.reset(phone='+6281234567890'); self.auth.masuk(NIM,NEW)
        data=self.auth._muat(); data[NIM].pop('kontak'); _tulis_json_atomic(self.path,data)
        with self.assertRaises(KredensialSalah): self.reset()
if __name__=='__main__': unittest.main()

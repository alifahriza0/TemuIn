# TemuIn — Lost & Found ITB Jatinangor

## Menjalankan

Dari folder TemuIn, gunakan `python -B temuin_login.py`. Jika dependensi belum terpasang, jalankan `python -m pip install -r requirements.txt`.

Tidak ada konfigurasi SMTP, email, OTP, mode demo, akun admin atau petugas khusus.

**Lupa password (prototipe lokal):** klik Lupa password? pada login. Isi NIM, nama lengkap, nomor WhatsApp terdaftar (input angka setelah +62, contoh 81729378277), password baru (minimal 8 karakter) dan konfirmasi. Kapital dan spasi berlebih pada nama diabaikan; nomor Indonesia dinormalisasi. Lima percobaan data salah mengunci reset selama lima menit, termasuk setelah restart. Password baru di-hash dengan salt baru; sesi dalam proses yang sama dicabut. Akun, KTM, laporan dan riwayat tetap. Akun lama tanpa nomor/nama valid tidak dapat memakai fitur ini.

**Login:** NIM yang belum ada di `akun.json` menampilkan "Akun belum terdaftar. Silakan register terlebih dahulu." dan tidak dihitung sebagai percobaan gagal. NIM terdaftar dengan password salah tetap "NIM atau password salah." dan terkunci 5 menit setelah 5 kali gagal.

**Batas keamanan:** kode yang hilang tidak bisa dibuat ulang. Nomor telepon tidak diverifikasi kepemilikannya.

## Alur

- Daftar dengan nama, NIM 8 digit, nomor WhatsApp (+62), password (minimal 8 karakter), konfirmasi password, dan foto KTM JPG/PNG maksimal 5 MB. Foto disimpan secara privat tanpa metadata, tetapi **tidak diverifikasi keasliannya**. Akun mahasiswa lama tetap bisa login dengan password yang sudah ada, tanpa mengunggah KTM kembali.
- Laporkan barang hilang atau ditemukan; peta dan lokasi penitipan tetap tersedia. Nomor kontak laporan baru berasal dari akun, bukan isian bebas.
- Setelah mengambil barang di tempat penitipan, pengambil membuka laporan temuan, menekan Konfirmasi Pengambilan, memilih foto bukti (JPG/PNG maksimal 5 MB, minimal 200 piksel per sisi) dan mengirim permintaan. Laporan masih aktif.
- Di Status Laporan > Pengambilanku, pengambil menekan Hubungi Penemu (WA). Browser membuka tautan WhatsApp dengan pesan siap kirim; lampirkan foto sendiri. WhatsApp tidak otomatis mengirim pesan atau gambar.
- Penemu login, membuka Status Laporan > Persetujuan, memilih transaksi, foto bukti langsung tampil; klik foto untuk memperbesar. Setujui hanya jika bukti cukup. Penolakan memerlukan alasan. Setelah disetujui, laporan keluar dari daftar aktif, tetapi baris CSV dan riwayat tetap ada. Permintaan lain atas barang yang sama ditolak secara otomatis.
- Kedua pihak dapat mengajukan pembatalan dari Riwayat; pihak lainnya menerima atau menolak dengan alasan. Menerima pembatalan **tidak** membuka laporan. Pengambil harus mengembalikan barang ke `loc_pick` laporan semula, kemudian mengunggah foto baru (JPG/PNG maksimal 5 MB, minimal 200 piksel per sisi) dari tab Pembatalan. Foto langsung tampil sebagai preview. Pengambil dapat menghubungi penemu via WhatsApp, penemu menyetujui atau menolak bukti dengan alasan. Jika bukti ditolak, pengambil harus mengirim ulang. Laporan baru aktif kembali setelah penemu menyetujui bukti pengembalian; lokasi penemuan dan penitipan tidak berubah. Pengambil juga dapat menarik permintaan sebelum pengambilan disetujui.

## Data dan batasan

Aplikasi membaca `akun.json`, `pelaporan.csv`, `pengaduan.csv`, `gambar_pelaporan/`, dan `gambar_pengaduan/` di folder program. Pembaruan tidak membawa atau mengganti data tersebut. Tidak ada fallback data contoh. Foto KTM, bukti pengambilan, dan bukti pengembalian ada di `private/`, sedangkan transaksi berada di `private/klaim.json`. Jangan unggah folder tersebut atau data pribadi ke Git.

Laporan lama tanpa `owner_account_id` tetap tampil tetapi tidak bisa dikonfirmasi oleh penemu sampai pemilik dihubungkan dengan akun yang benar. Jika nomor kontak laporan valid, tombol Hubungi Penemu (WA) membuka WhatsApp tanpa membuat klaim atau mengubah status. Nomor lama mungkin tidak lagi aktif; periksa penerima sebelum mengirim bukti. Strip Di luar peta dan chip lokasi lama pada filter peta dihapus; seluruh laporan tetap dapat dicari melalui Semua. Jangan otomatis menghubungkan berdasarkan NIM karena NIM belum diverifikasi. Untuk pemeliharaan lokal saja, tutup aplikasi, pastikan pemilik telah diperiksa langsung dan telah login, lalu jalankan `python temuin_hubungkan_laporan.py Temuan ID_LAPORAN NIM_PENEMU` untuk dry run. Tambahkan `--apply` dan konfirmasi HUBUNGKAN jika benar. Untuk banyak laporan, jalankan `python temuin_hubungkan_laporan.py --batch` untuk melihat kandidat dengan NIM, nama, dan nomor telepon yang cocok. Setelah memeriksa pemilik yang sebenarnya, jalankan `python temuin_hubungkan_laporan.py --batch --apply` dan ketik HUBUNGKAN. Tidak ada pengaitan otomatis saat login atau pemasangan. Akun yang belum punya account_id harus login dahulu. Ini bukan panel admin dan tidak diperlukan pada laporan baru. Klaim lama tanpa foto harus ditarik atau ditolak, lalu diajukan ulang dengan foto. Akun admin lama tidak dapat login; akun mahasiswa biasa dan petugas lama dengan NIM valid tidak mendapat hak istimewa. Tidak ada penghapusan otomatis data historis.

Ini prototipe lokal: pengguna A dan B harus memakai kumpulan data yang sama (misalnya bergantian di satu komputer). WhatsApp hanya untuk komunikasi, tidak menyinkronkan CSV/JSON antarlaptop. Perlindungan aplikasi bukan proteksi terhadap orang yang dapat mengedit file penyimpanan lokal. Keaslian bukti dan serah terima fisik tetap diperiksa manusia.

## Pengujian

`python -m unittest discover -s tests -q`

Pengujian dijalankan pada data sintetis. Tampilan Pygame belum diuji secara langsung di lingkungan pembaruan. Tes lama terkait OTP/admin/claim berlapis dicadangkan karena spesifikasinya berubah.

## Update v4
- Password baru minimal 8 karakter; hash dan password lama tetap kompatibel. Ini kompromi prototipe lokal, bukan standar keamanan produksi.
- Pengambilanku dan Persetujuan hanya berisi transaksi aktif menurut peran; Pembatalan hanya permintaan yang belum diputuskan; Riwayat hanya transaksi terminal. Laporanku tetap daftar laporan.
- Navigasi daftar mengikuti jumlah baris yang muat (tombol < dan > serta roda mouse). Foto bukti privat tampil otomatis saat memilih transaksi.

Hasil pengujian v4: 77 tes lulus, termasuk 5 tes tambahan untuk password 8 karakter, pemisahan tab, keputusan pembatalan, dan kapasitas daftar. Pemeriksaan visual Pygame belum dilakukan.

## Update v5
- Dua status baru dalam tab Pembatalan: menunggu pengembalian dan bukti pengembalian diajukan. Semua tahap tetap menahan laporan dari daftar aktif.
- Lokasi penitipan asli disimpan saat pengambilan diajukan; untuk transaksi v4 yang belum punya salinan lokasi, digunakan `loc_pick` yang masih tersimpan. Jika lokasi kosong atau berubah dari salinan, proses dihentikan agar tidak membuka laporan salah.
- Bukti pengembalian disimpan terpisah di `private/bukti_pengembalian/`, hanya peserta transaksi dapat melihatnya melalui aplikasi. Bukti yang ditolak tetap tersimpan dalam riwayat internal. Foto pengambilan awal tidak dihapus.
- Transaksi v4 yang sedang menunggu pembatalan mengikuti alur baru. Transaksi historis yang sudah dibatalkan tidak diubah secara retroaktif.
- Foto dan persetujuan manusia bukan jaminan fisik; aplikasi tidak memverifikasi GPS atau keaslian bukti.

Hasil pengujian v5: 84 tes lulus, termasuk 7 tes baru tentang pengembalian. Sintaks Pygame diperiksa; pengujian visual belum dilakukan.

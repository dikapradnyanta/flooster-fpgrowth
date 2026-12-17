# Catatan preprocessing data berita banjir

Dokumen ini mencatat dari mana data berita berasal, apa yang sudah dijalankan,
dan apa hasilnya. Semua angka hasil eksekusi di repo ini, bukan rencana.

## 1. Sumber dan audit data mentah

File awal: `data/berita/berita_banjir_mentah.csv`, salinan persis dari
`C:\Users\Koman\Downloads\Berita Banjir Denpasar Badung Gianyar 2021-2026 - Berita Banjir.csv`
(hash SHA-256 sama: `B8774C1F...E671C050150C`).

Isi file awal hanya **2 kolom** (`Kabupaten/Kota`, `Link`) — 84 baris, 78 URL unik,
6 URL muncul di dua kabupaten sekaligus. Tanggal, desa, tinggi air, dan korban
tidak ada sama sekali (100% kosong).

| Item | Angka |
| --- | --- |
| Total baris | 84 |
| URL unik | 78 |
| Duplikat URL | 6 |
| Kolom | 2 (`Kabupaten/Kota`, `Link`) |
| Denpasar / Badung / Gianyar | 34 / 30 / 20 |
| URL terpotong (`...html`) | 2 |
| detik.com (www + news) | 33 dari 84 (39%) |

Tahun tidak bisa diturunkan dari semua URL: hanya 12 baris yang punya pola tahun
di URL (2021: 1, 2022: 2, 2024: 1, 2025: 6, 2026: 2), selebihnya perlu diambil
dari isi artikel.

Lalu ditambahkan 104 URL dari hasil bulking di
https://chat.qwen.com/c/a72b4f2a-51ca-4103-83c2-9bf400d867f7 (sumber: antaranews,
nusabali, BNPB, bpbd.baliprov.go.id, tribunnews, jawapos, detik, bbc, dan lain-lain).

### Hasil akhir korpus

| Item | Angka |
| --- | --- |
| Baris akhir `berita_banjir_mentah.csv` | 181 |
| URL unik | 181 |
| Denpasar / Badung / Gianyar | 82 / 61 / 38 |
| Artikel berhasil di-fetch | 175 |
| Artikel gagal | 6 |
| Artikel dengan tanggal | 158 |
| Artikel dengan desa terdeteksi | 133 |
| Desa dengan label kabupaten tidak cocok | 17 |
| Kejadian unik (desa, tanggal) | 228 |

Enam URL gagal: 2 `bisnis.com` (HTTP 403), 2 `tribunnews.com` (404),
1 `denpasar.kompas.com` (404), 1 `english.jpnn.com` (error SSL). URL gagal
**tidak dihapus** — tetap tercatat di `data/berita/berita_ekstraksi.csv` dengan
`status = GAGAL_FETCH` dan alasannya.

## 2. Cara menjalankan

```bash
python preprocessing/crawl_berita.py crawl     # tahap 1: fetch HTML ke data/berita/raw_html/
python preprocessing/crawl_berita.py ekstrak   # tahap 2: ekstraksi field dari HTML cache
python preprocessing/validasi_berita.py         # laporan konsistensi vs label_banjir.csv
python preprocessing/kandidat_label.py          # daftar desa berlabel 0 yang terdeteksi
python preprocessing/run_notebook.py            # jalankan notebook tanpa Colab
```

Tahap 1 dan 2 sengaja dipisah: cache berisi **HTML mentah**, bukan hasil
ekstraksi. Kalau aturan ekstraksi diubah, tahap 2 bisa dijalankan ulang tanpa
fetch ulang. `data/berita/raw_html/` menyimpan satu file per URL (nama = SHA-1 URL).

## 3. Langkah preprocessing

### 3.1 Dedup URL

Baris mentah 184 → 181 baris unik. Kunci: `Link` persis. Enam URL yang
tercantum di dua kabupaten (mis. `d-7279146` ada di Denpasar dan Badung)
dipertahankan satu kali.

### 3.2 Tanggal kejadian

Urutan sumber tanggal:

1. **Isi artikel** — tanggal yang disebut dalam kalimat kejadian, diambil yang
   paling sering muncul. Contoh: "Hujan deras sejak Minggu (5/12) hingga Senin
   (6/12)".
2. **Fallback tanggal publikasi** — dari meta `article:published_time`, JSON-LD,
   atau pola URL (`/2024-04-04/`, `/YYMMDD…/` untuk jawapos). ditandai
   `sumber_tanggal = publikasi`.
3. Kosong — artikel tidak menyebut tanggal sama sekali.

Pola yang dikenali: `10 Oktober 2021`, `2021-10-10`, `10/10/2022` (hari/bulan/tahun),
dan `5/12` (hari/bulan tanpa tahun; tahun diambil dari tahun yang disebut di
artikel atau tahun publikasi).

Tanggal di luar rentang penelitian 2021–2026 dibuang dan ditandai
`di luar rentang tahun`.

Hasil: 157 artikel dari `isi`, 1 dari `publikasi`, 17 tanpa tanggal.

### 3.3 Pencocokan nama desa

Ini bagian paling rawan false positive, dan underwent beberapa putaran
perbaikan. Aturan final:

1. **Harus kapital.** Nama desa dicocokkan pada teks asli (kapitalisasi
   dipertahankan) dan harus diawali huruf besar. Ini membuang kata umum
   Indonesia yang kebetulan sama dengan nama desa: **"Lebih"**, **"Sedang"**,
   **"Mas"**, **"Selat"**, **"Taro"**, **"Petak"**, **"Baha"** (stoplist).
   Tanpa aturan ini, "sedang hujan deras" membuat desa "Sedang" terdeteksi.
2. **Harus berdiri sendiri.** "Kabupaten Gianyar" tidak boleh dihitung sebagai
   desa Gianyar. "Kecamatan Kuta" tetap boleh, karena Kuta memang kecamatan
   sekaligus desa di Badung.
3. **Harus dekat kata banjir.** Nama desa harus berada dalam 300 karakter dari
   kata `banjir`, `terendam`, `genangan`, `rob`, `lumpur`, dan sejenisnya.
   Ini membuang desa yang kebetulan disebut di kalimat lain.
4. **Silang wilayah.** Kalau nama desa sekaligus nama kecamatan atau kabupaten
   (`Kuta`, `Mengwi`, `Abiansemal`, `Petang`, `Tegallalang`, `Blahbatuh`,
   `Gianyar`, `Sukawati`, `Tampaksiring`), nama itu hanya sah bila
   artikel menyebut **hanya satu** kabupaten, yaitu kabupaten desanya, dan
   penyebutannya eksplisit sebagai desa/kelurahan ("Desa Mengwi") atau alamat
   ("Tegallalang, Gianyar"). Tanpa ini "Kuta" di artikel kawasan wisata
   Denpasar ikut terhitung padahal yang dimaksud Kuta Utara/Selatan.
5. **Typo dikoreksi via alias.** "Saling" → "Sading", "Sempit" → "Sempidi",
   "Belok Sidan" → "Belok/Sidan".

Jumlah nama desa per artikel: 1–11, median 2.

### 3.4 Tinggi air

Dinormalisasi ke sentimeter:

- angka eksplisit: `60 cm` → 60; `60–100 cm` → 80 (rata-rata).
- kualitatif, memakai asumsi antropometrik: lutut 50, paha 60, pinggang 90,
  dada 120.

Asumsi kualitatif ini **dokumentasi eksplisit di laporan** — bukan angka
terukur. 67 artikel punya tinggi air ter-ekstrak (16 artikel berisi angka
evakuasi, 14 berisi korban jiwa).

### 3.5 Evakuasi, korban, penyebab

Dicari dari pola angka di dekat kata kunci (`dievakuasi`, `meninggal`,
`tewas`). Penyebab diambil dari daftar keyword (`hujan deras`, `sungai meluap`,
`sampah`, `drainase`, dan lain-lain). Nilai diambil apa adanya dari artikel —
tanpa verifikasi silang antar artikel.

### 3.6 Dedup kejadian

**Aturan utama: satu lokasi + satu waktu = satu kejadian.** Kunci unik adalah
pasangan (`kode_desa`, `tanggal_kejadian`), bukan URL. Satu kejadian yang
diliput beberapa artikel atau beberapa kali diliput lintas kabupaten tetap
dihitung **satu**. Sumber/URL tetap disimpan di
`data/berita/berita_ekstraksi.csv` sebagai bukti, tetapi tidak menambah jumlah
kejadian.

Hasil: 228 kejadian unik dari 75 desa, rentang 2021-03-04 s/d 2026-12-18.
Sebaran per tahun: 2021 = 25, 2022 = 14, 2023 = 4, 2024 = 14, 2025 = 80,
2026 = 91. Pada 10 September 2025 tercatat 30 kejadian di 30 desa.

## 4. Konsistensi dengan label yang sudah ada

`label_banjir.csv` (48 desa berlabel 1) berasal dari label manual, bukan
dari crawl ini. Perbandingan dengan hasil crawl:

| | Jumlah |
| --- | --- |
| Desa berlabel 1 yang terkonfirmasi crawl | 40 |
| Desa berlabel 1 yang **tidak** terkonfirmasi | 8 |
| Desa berlabel 0 yang terdeteksi crawl | 35 |

Delapan desa berlabel 1 yang tidak terkonfirmasi:
`Singekerta`, `Mas`, `Beresela`, `Pedungan`, `Padangsambian Klod`,
`Pemecutan Klod`, `Dauh Puri Kauh`, `Dauh Puri Klod`.

Empat di antaranya (`Padangsambian Klod`, `Pemecutan Klod`, `Dauh Puri Kauh`,
`Dauh Puri Klod`) **tidak muncul sama sekali** di 181 artikel — teksnya nol
kemunculan. Artinya label manual itu bersumber dari sumber yang tidak ada di
kumpulan URL ini. Ini keterbatasan yang harus ditulis, bukan dipaksa cocok.

Sebaliknya, 35 desa berlabel 0 terdeteksi flood di artikel — daftar lengkap
di `data/berita/kandidat_label_baru.csv` (beserta jumlah artikel, jumlah kejadian,
rentang tanggal, dan URL sumber). Contoh: `Kerobokan` (21 artikel, 12 kejadian),
`Sanur` (17), `Taman` (14), `Kerta` (7). Sebagian besar berasal dari
104 URL tambahan hasil bulking, yang belum dipakai saat label awal dibuat.

**Label tidak diubah.** `data/fp_growth/label_banjir.csv` tetap 48 desa berlabel 1;
35 kandidat disimpan terpisah untuk keputusan manual.

## 5. Keterbatasan

1. **Label manual vs crawl.** 8 dari 48 label tidak bisa dikonfirmasi; 35
   kandidat label baru belum diverifikasi manual.
2. **Fuzzy matching belum dipakai.** Pencocokan nama desa masih persis
   (dengan alias). Varian ejaan lain ("Seminyak" vs "Seminiyak") akan terlewat.
   `rapidfuzz` tidak terpasang di mesin ini.
3. **Tanggal kejadian belum tentu tanggal kejadian.** 157 artikel memakai
   tanggal yang disebut di isi artikel, 1 artikel memakai tanggal publikasi
   sebagai pengganti, 17 artikel tanpa tanggal. Untuk analisis
   "tanpa banjir 10 September 2025" ini berarti sebagian kejadian mungkin
   salah tanggal.
4. **Tinggi air kualitatif memakai asumsi**, bukan pengukuran.
5. **Angka (evakuasi/korban) diambil dari satu artikel pertama yang menyebutnya**,
   belum diverifikasi silang.
6. **Bias sumber.** detik.com masih dominan; kawasan wisata (Kuta, Sanur,
   Seminyak) overrepresented. Ditulis sebagai keterbatasan penelitian.

## 6. Dataset FP-Growth yang disalin ke repo

Semua file dataset ini diletakkan di `data/fp_growth/`.

Sumber: `dataset_fp_growth-20261217T140829Z-1-001.zip` dan folder Google Drive
`Data mining` (CSV di keduanya identik byte-for-byte).

| File di repo | Isi |
| --- | --- |
| `data/fp_growth/dataset_desa.csv` | 158 desa, fitur numerik + `pernah_banjir` (48 = 1) |
| `data/fp_growth/transaksi.csv` | 158 baris, 7 item biner + label, sudah ditambah `kode_desa` di kolom pertama |
| `data/fp_growth/label_banjir.csv` | dibuat dari `kode_desa` + `pernah_banjir` di `dataset_desa.csv` |
| `data/fp_growth/transaksi_persentil.csv` | 158 baris, ambang persentil: elevasi P33/P67, kemiringan/jarak P25, rasio bangunan/hujan P75 |
| `data/fp_growth/desa.csv` | 158 koordinat (`kode_desa`, `latitude`, `longitude`), dari `geo_desa.json` di zip |
| `data/fp_growth/batas_desa.geojson` | 158 polygon desa dengan properti `kode_desa`, dari `geo_desa.json` di zip |
| `data/fp_growth/kejadian_banjir.csv` | 228 kejadian unik, dihasilkan `crawl_berita.py ekstrak` |

Rincian label: Denpasar 19, Badung 16, Gianyar 13 dari total 158 desa
(Denpasar 42, Badung 55, Gianyar 61).

Nilai ambang persentil hasil perhitungan: elevasi P33 = 45.5 m, P67 = 150.0 m;
kemiringan P25 = 4.06%; jarak sungai P25 = 219.3 m; rasio bangunan P75 = 0.538;
hujan P75 = 2025.25 mm. Jumlah item bernilai 1: elevasi rendah/sedang/tinggi
53/52/53, landai 40, dekat sungai 40, padat tinggi 40, hujan tinggi 40.

Selisih lain: `hasil_pembahasan.md` di Drive menyebut kolom `jarak_sungai_batas_m`
/ `dekat_sungai_batas`, tetapi tidak ada di CSV zip/Drive yang disalin — dokumen
itu masih rencana, bukan isi file.

## 7. Hasil analisis notebook

Notebook dijalankan lokal dengan `python preprocessing/run_notebook.py` (tanpa Colab),
dan diverifikasi ulang di Google Colab dengan hasil yang sama persis. Hasil:

- FP-Growth dan Apriori menghasilkan **itemset identik** (26 itemset pada
  ambang terpilih) — implementasi FP-Growth cocok dengan referensi.
- Kombinasi terpilih: **ambang persentil, support 10%, confidence 50%**, dengan
  5 aturan (semua/signifikan menurut uji Fisher + koreksi Benjamini-Hochberg).
- Aturan utama: `elevasi_rendah + padat_tinggi` (confidence 0.60, lift 1.97),
  `padat_tinggi` (0.57, lift 1.89), `elevasi_rendah + landai` (0.56, lift 1.86).
- **27 desa prioritas verifikasi** (Denpasar 18, Badung 6, Gianyar 3) — desa
  berlabel 0 yang karakteristiknya cocok dengan aturan mapan.
- Tanpa catatan banjir 10 September 2025, 2 dari 5 aturan tetap muncul.

Perbaikan yang dilakukan saat pengujian: stabilitas awalnya dihitung terhadap
seluruh 18 kombinasi, sehingga nilai maksimum hanya 6/18 = 0.33 dan syarat
`stabil >= 0.5` mustahil terpenuhi — daftar prioritas selalu kosong. Sekarang
stabilitas dihitung **di dalam tiap varian ambang**, terhadap kombinasi varian
itu yang memang menghasilkan aturan. Semua angka di atas berasal dari versi
yang sudah diperbaiki.

## 8. File yang dihasilkan

| File | Isi |
| --- | --- |
| `data/berita/berita_banjir_mentah.csv` | 181 baris, 2 kolom (URL + kabupaten) |
| `data/berita/raw_html/` | 181 file HTML cache, satu per URL (tidak di-commit) |
| `data/berita/berita_ekstraksi.csv` | 181 baris, 17 kolom hasil ekstraksi per artikel |
| `data/berita/kandidat_label_baru.csv` | 35 desa berlabel 0 yang terdeteksi, dengan bukti |
| `data/fp_growth/kejadian_banjir.csv` | 228 baris, `kode_desa` + `tanggal_kejadian` |
| `hasil/` | keluaran notebook: `aturan.csv`, `prioritas.csv`, `desa_tanpa_label.csv`, `perbandingan_kombinasi.csv`, `kesimpulan.txt` |

Kolom `data/berita/berita_ekstraksi.csv`: `url`, `kabupaten_csv`, `status`, `tanggal`,
`sumber_tanggal`, `tanggal_publikasi`, `judul`, `desa`, `kode_desa`,
`kabupaten_artikel`, `label_wilayah_salah`, `tinggi_teks`, `tinggi_cm`,
`evakuasi_jiwa`, `korban_jiwa`, `penyebab`, `keterangan`.

"""Crawl + ekstraksi data berita banjir Bali Selatan.

Dua tahap dipisah supaya ekstraksi bisa diulang tanpa fetch ulang:
  1. crawl  -> data/berita/raw_html/<hash>.html  (respon HTML mentah per URL)
  2. ekstrak-> data/berita/berita_ekstraksi.csv + data/fp_growth/kejadian_banjir.csv

Jalankan:
  python preprocessing/crawl_berita.py crawl     # tahap 1 (butuh internet)
  python preprocessing/crawl_berita.py ekstrak   # tahap 2 (offline, dari cache HTML)
"""
import hashlib
import json
import re
import sys
import time
from pathlib import Path

import pandas as pd
import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
BERITA = DATA / "berita"
FPG = DATA / "fp_growth"
RAW = BERITA / "raw_html"
BULAN = {n: i for i, n in enumerate(
    ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli",
     "Agustus", "September", "Oktober", "November", "Desember"], 1)}
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"}
# typo yang muncul di teks berita -> nama desa resmi
ALIAS = {"saling": "Sading", "sempit": "Sempidi", "belok sidan": "Belok/Sidan"}
# nama desa yang beririsan dengan kata umum Indonesia; hanya sah bila kapital
STOPLIST = {"lebih", "sedang", "mas", "selat", "taro", "petak", "baha"}
# asumsi tinggi air kualitatif (cm), dipakai hanya kalau artikel tidak menyebut angka
TINGGI_KUALITATIF = {"selutut": 50, "selutut orang dewasa": 50, "lutut": 50,
                     "sepaha": 60, "paha": 60, "sepinggang": 90, "pinggang": 90,
                     "sedada": 120, "dada": 120, "orang dewasa": 120}
PENYEBAB = ["hujan deras", "curah hujan tinggi", "hujan tinggi", "sungai meluap",
            "sungai penuh", "sampah", "drainase", "pasang surut", "limpasan",
            "tata kota", "hujan lebat", "hujan lokal"]
# kata yang menunjukkan desa benar-benar terdampak, bukan sekadar disebut
BANJIR_KATA = ["banjir", "terendam", "genangan", "banjir bandang", "air naik",
               "rob", "lumpur", "kebanjiran", "genangan air", "banjir lokal"]
# rentang tahun penelitian (Qwen: filter di luar 2021-2026)
TAHUN_MIN, TAHUN_MAX = 2021, 2026


# ---------- tahap 1: crawl ----------
def jalur_cache(url):
    return RAW / (hashlib.sha1(url.encode()).hexdigest() + ".html")


def crawl():
    RAW.mkdir(parents=True, exist_ok=True)
    berita = pd.read_csv(BERITA / "berita_banjir_mentah.csv", dtype=str)
    url_unik = berita.drop_duplicates("Link")
    sesi = requests.Session()
    sesi.headers.update(UA)
    gagal = 0
    for i, url in enumerate(url_unik.Link, 1):
        p = jalur_cache(url)
        if p.exists() and p.stat().st_size > 0:
            print(f"{i}/{len(url_unik)} CACHE  {url[:95]}", flush=True)
            continue
        try:
            r = sesi.get(url, timeout=30)
            if r.status_code == 200:
                p.write_text(r.text, encoding="utf-8")
                print(f"{i}/{len(url_unik)} OK     {url[:95]}", flush=True)
            else:
                gagal += 1
                p.write_text(json.dumps({"status": r.status_code}), encoding="utf-8")
                print(f"{i}/{len(url_unik)} HTTP{r.status_code} {url[:80]}", flush=True)
        except Exception as e:
            gagal += 1
            p.write_text(json.dumps({"error": f"{type(e).__name__}: {e}"}), encoding="utf-8")
            print(f"{i}/{len(url_unik)} GAGAL  {url[:80]}", flush=True)
        time.sleep(0.25)
    print(f"\nSelesai. {gagal} URL gagal diambil.")


# ---------- tahap 2: ekstraksi ----------
def tanggal_dari_teks(teks):
    if not teks:
        return ""
    for pola in [r"(20\d{2})-(\d{1,2})-(\d{1,2})",
                 r"(\d{1,2})\s+(" + "|".join(BULAN) + r")\s+(20\d{2})"]:
        m = re.search(pola, teks, re.I)
        if m:
            if m.group(1).startswith("20"):
                y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
            else:
                d, mo, y = int(m.group(1)), BULAN[m.group(2).title()], int(m.group(3))
            try:
                return pd.Timestamp(y, mo, d).strftime("%Y-%m-%d")
            except ValueError:
                pass
    return ""


def tanggal_dari_url(url):
    m = re.search(r"/(20\d{2})-(\d{2})-(\d{2})/", url)
    if m:
        try:
            return pd.Timestamp(int(m.group(1)), int(m.group(2)),
                                int(m.group(3))).strftime("%Y-%m-%d")
        except ValueError:
            return ""
    if "jawapos" in url:  # pola /YYMMDDNNN/
        m = re.search(r"/(\d{2})(\d{2})(\d{2})\d{3,4}/", url)
        if m:
            try:
                return pd.Timestamp(2000 + int(m.group(1)), int(m.group(2)),
                                    int(m.group(3))).strftime("%Y-%m-%d")
            except ValueError:
                return ""
    return ""


def semua_tanggal(teks, tahun_default=None):
    """Semua tanggal yang disebut di dalam teks, urut kemunculan.

    Dua format tambahan yang dipakai redaksi:
    - hari/bulan tanpa tahun, mis. "Senin (5/12)" -> tahun diisi dari tahun yang
      disebut di artikel atau dari tahun publikasi;
    - "10/10/2022" (hari/bulan/tahun).
    """
    hasil = []
    pola_bulan = r"(?<![A-Za-z0-9])(\d{1,2})\s+(" + "|".join(BULAN) + r")\s+(20\d{2})(?![A-Za-z0-9])"
    pola_iso = r"(?<![A-Za-z0-9])(20\d{2})-(\d{2})-(\d{2})(?![A-Za-z0-9])"
    pola_slash = r"(?<![A-Za-z0-9])(\d{1,2})/(\d{1,2})/(20\d{2})(?![A-Za-z0-9])"
    for m in re.finditer(pola_bulan, teks, re.I):
        try:
            hasil.append((m.start(), pd.Timestamp(int(m.group(3)), BULAN[m.group(2).title()],
                                                 int(m.group(1))).strftime("%Y-%m-%d")))
        except ValueError:
            pass
    for m in re.finditer(pola_iso, teks):
        try:
            hasil.append((m.start(), pd.Timestamp(int(m.group(1)), int(m.group(2)),
                                                 int(m.group(3))).strftime("%Y-%m-%d")))
        except ValueError:
            pass
    # hari/bulan/tahun
    for m in re.finditer(pola_slash, teks):
        try:
            hasil.append((m.start(), pd.Timestamp(int(m.group(3)), int(m.group(2)),
                                                 int(m.group(1))).strftime("%Y-%m-%d")))
        except ValueError:
            pass
    # hari/bulan tanpa tahun
    tahun_teks = re.search(r"(20\d{2})", teks)
    tahun = tahun_default or (int(tahun_teks.group(1)) if tahun_teks else None)
    if tahun:
        for m in re.finditer(r"(?<![A-Za-z0-9])(\d{1,2})/(\d{1,2})(?![/\dA-Za-z])", teks):
            try:
                hasil.append((m.start(), pd.Timestamp(tahun, int(m.group(2)),
                                                     int(m.group(1))).strftime("%Y-%m-%d")))
            except ValueError:
                pass
    return sorted(hasil)


def tanggal_kejadian(isi, tgl_publikasi):
    """Tanggal kejadian, bukan tanggal publikasi.

    Dipakai tanggal yang disebut di dalam body artikel dan paling sering
    muncul (biasanya "hujan deras pada 10 September 2025"); kalau tidak ada,
    dipakai tanggal publikasi sebagai fallback dan ditandai.
    """
    tahun_default = int(tgl_publikasi[:4]) if tgl_publikasi else None
    hitung = {}
    for _, t in semua_tanggal(isi, tahun_default):
        hitung[t] = hitung.get(t, 0) + 1
    if hitung:
        return max(hitung.items(), key=lambda kv: kv[1])[0], "isi"
    return (tgl_publikasi, "publikasi") if tgl_publikasi else ("", "")


def cari_tanggal_publikasi(soup, url):
    for m in soup.select("meta[property='article:published_time'], meta[name='publish_date'], "
                         "meta[name='date'], meta[property='og:updated_time'], "
                         "meta[name='parsely-pub-date'], meta[itemprop='datePublished']"):
        t = tanggal_dari_teks(m.get("content", ""))
        if t:
            return t
    for s in soup.select("script[type='application/ld+json']"):
        try:
            data = json.loads(s.string or "")
        except (ValueError, TypeError):
            continue
        t = tanggal_dari_teks(json.dumps(data, ensure_ascii=False))
        if t:
            return t
    return tanggal_dari_url(url)


SKIP_CLASS = ("nav", "menu", "footer", "sidebar", "side-bar", "related", "share",
              "comment", "trending", "popular", "tag", "widget", "banner", "ads",
              "breadcrumb", "subscribe", "newsletter")


def teks_artikel(soup):
    for tag in soup(["script", "style", "noscript", "nav", "footer", "header", "form"]):
        tag.decompose()
    calon = [soup.select_one(s) for s in
             ["article", "div[class*='detail__body']", "div[class*='entry-content']",
              "div[class*='body-text']", "div[class*='news-content']", "main"]]
    calon = [c for c in calon if c]
    if not calon:
        # fallback: container teks terpanjang yang bukan blok navigasi/related
        best = None
        for d in soup.find_all(["div", "section", "article"]):
            cls = " ".join(d.get("class") or []).lower()
            if any(k in cls for k in SKIP_CLASS):
                continue
            n = len(d.get_text(" ", strip=True))
            if n > 800 and (best is None or n > best[0]):
                best = (n, d)
        calon = [best[1]] if best else [soup.body or soup]
    return max((c.get_text(" ", strip=True) for c in calon), key=len, default="")


def dekat_banjir(teks, pos, jarak=300):
    """True kalau penyebutan desa berada dekat kata banjir.

    Tanpa aturan ini, desa yang kebetulan disebut di kalimat lain (mis. daftar
    tempat anticancer atau berita elongate) ikut terhitung terdampak.
    """
    awal = max(0, pos - jarak)
    potongan = teks[awal:pos + jarak].lower()
    return any(k in potongan for k in BANJIR_KATA)


def berdiri_sendiri(pos, teks):
    """True kalau penyebutan bukan bagian dari "Kabupaten X".

    Hanya "Kabupaten" yang memblokir: satu-satunya nama desa yang sama dengan
    nama kabupaten adalah "Gianyar", jadi "Kabupaten Gianyar" tidak boleh
    dihitung sebagai desa. "Kecamatan Kuta" tetap diizinkan karena Kuta memang
    kecamatan sekaligus desa di Badung.
    """
    sebelum = teks[max(0, pos - 25):pos].lower()
    return not re.search(r"(kabupaten|kab\.)\s*$", sebelum)


def sebutan_desa(teks, nama, kab):
    """True kalau nama desa disebut sebagai desa/kelurahan, bukan sebagai wilayah.

    Untuk nama yang sama dengan nama kabupatennya (mis. "Gianyar") penyebutan
    harus eksplisit: "Desa Gianyar", "kelurahan Gianyar", atau alamat
    "Gianyar, Gianyar".
    """
    pola = [r"(desa|kelurahan|kel\.)\s+" + re.escape(nama),
            re.escape(nama) + r"\s*,\s*" + re.escape(kab)]
    return any(re.search(p, teks, re.I) for p in pola)


def ada_marker_desa(teks, nama):
    """True kalau nama desa disebut eksplisit dengan "Desa X"/"Kelurahan X"."""
    return bool(re.search(r"(desa|kelurahan|kel\.)\s+" + re.escape(nama) + r"(?![A-Za-z])",
                          teks, re.I))


def disebut_sebagai_kecamatan(teks, nama):
    """True kalau semua penyebutan nama itu berlabel "Kecamatan X"/"Kabupaten X".

    "Kecamatan Mengwi" bukan bukti desa Mengwi循序; ada juga "Desa Mengwi".
    """
    Found = list(re.finditer(r"(?<![A-Za-z])" + re.escape(nama) + r"(?![A-Za-z])", teks))
    if not Found:
        return False
    for m in Found:
        sebelum = teks[max(0, m.start() - 25):m.start()].lower()
        if re.search(r"(kecamatan|kec\.|kabupaten|kab\.)\s*$", sebelum):
            continue
        return False
    return True


def cari_desa(teks, daftar_desa, kab_disebut, ambigu, sama_kabupaten):
    """Cocokkan nama desa pada teks asli, kapitalisasi dipertahankan.

    Aturan:
    1. nama desa harus muncul sebagai kata utuh diawali huruf besar, supaya kata
       umum ("lebih", "sedang", "mas") yang sama dengan nama desa tidak terhitung;
    2. penyebutan yang didahului "Kabupaten" diabaikan, jadi "Kabupaten Gianyar"
       tidak dihitung sebagai desa Gianyar;
    3. silang wilayah: nama desa yang sekaligus nama kecamatan/kabupaten
       (mis. "Kuta") hanya diterima kalau artikel hanya menyebut satu
       kabupaten, yaitu kabupaten desanya. Tanpa ini "Kuta" di artikel kawasan
       wisata Denpasar ikut terhitung padahal yang dimaksud Kuta Utara/Selatan;
    4. nama desa yang sama dengan nama kabupatennya ("Gianyar") harus disebut
       eksplisit sebagai desa/kelurahan.
    """
    teks = teks
    for a, b in ALIAS.items():
        teks = re.sub(r"(?<!\w)" + re.escape(a) + r"(?!\w)", b, teks, flags=re.I)
    ketemu = []
    for baris in daftar_desa.itertuples():
        nama = str(baris.desa)
        if nama.lower() in STOPLIST:
            continue
        varian = {nama, nama.replace("/", " "), nama.replace("/", ""), nama.replace(" ", "")}
        for v in varian:
            if len(v) < 4:
                continue
            Found = list(re.finditer(r"(?<![A-Za-z])" + re.escape(v) + r"(?![A-Za-z])", teks))
            if not Found:
                continue
            if not any(berdiri_sendiri(m.start(), teks) and dekat_banjir(teks, m.start())
                       for m in Found):
                continue
            kab = str(baris.kabupaten)
            if nama in ambigu and kab_disebut != {kab}:
                continue
            if nama in sama_kabupaten and not sebutan_desa(teks, nama, kab):
                continue
            if nama in ambigu and disebut_sebagai_kecamatan(teks, nama):
                continue
            # nama yang juga nama kecamatan hanya sah bila disebut eksplisit
            # sebagai desa/kelurahan atau dalam bentuk alamat "X, Kabupaten"
            if nama in ambigu and not (ada_marker_desa(teks, nama) or
                                      sebutan_desa(teks, nama, kab)):
                continue
            ketemu.append(baris)
            break
    out = {}
    for b in ketemu:
        out.setdefault(str(b.kode_desa), b)
    return list(out.values())


def cari_tinggi(isi):
    for k, v in sorted(TINGGI_KUALITATIF.items(), key=lambda kv: -len(kv[0])):
        if re.search(r"(?<!\w)" + re.escape(k) + r"(?!\w)", isi, re.I):
            return k, v
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:-|–|sd\.?|s\.d\.?)\s*(\d+(?:[.,]\d+)?)\s*cm", isi, re.I)
    if m:
        a, b = float(m.group(1).replace(",", ".")), float(m.group(2).replace(",", "."))
        return m.group(0), round((a + b) / 2)
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*cm", isi, re.I)
    if m:
        return m.group(0), round(float(m.group(1).replace(",", ".")))
    return "", ""


def cari_angka(isi, pola):
    m = re.search(pola, isi, re.I)
    return int(m.group(1)) if m else ""


def ekstrak():
    berita = pd.read_csv(BERITA / "berita_banjir_mentah.csv", dtype=str)
    desa = pd.read_csv(FPG / "dataset_desa.csv", dtype={"kode_desa": str})
    url_unik = berita.drop_duplicates("Link")
    # nama desa yang sekaligus nama kecamatan atau kabupaten -> perlu silang wilayah
    ambigu = set(desa.desa) & (set(desa.kecamatan) | set(desa.kabupaten))
    # nama desa yang identik dengan nama kabupatennya -> harus disebut eksplisit
    sama_kabupaten = set(desa.desa) & set(desa.kabupaten)

    hasil = []
    for i, (_, baris) in enumerate(url_unik.iterrows(), 1):
        url = baris["Link"]
        kab_csv = baris["Kabupaten/Kota"]
        rec = {"url": url, "kabupaten_csv": kab_csv, "status": "GAGAL_FETCH",
               "tanggal": "", "judul": "", "desa": "", "kode_desa": "",
               "kabupaten_artikel": "", "label_wilayah_salah": "",
               "tinggi_teks": "", "tinggi_cm": "", "evakuasi_jiwa": "",
               "korban_jiwa": "", "penyebab": "", "keterangan": "",
               "sumber_tanggal": "", "tanggal_publikasi": ""}
        p = jalur_cache(url)
        if not p.exists():
            rec["keterangan"] = "tidak ada di cache (jalankan: crawl)"
        else:
            raw = p.read_text(encoding="utf-8", errors="replace")
            if raw.startswith("{"):  # marker gagal
                rec["keterangan"] = raw[:200]
            else:
                soup = BeautifulSoup(raw, "html.parser")
                judul = soup.title.get_text(" ", strip=True) if soup.title else ""
                isi = teks_artikel(soup)
                gab = f"{judul} {isi}"
                kab_disebut = {k for k in ("Badung", "Denpasar", "Gianyar")
                               if re.search(r"(?<![A-Za-z])" + k + r"(?![A-Za-z])", gab)}
                ketemu = cari_desa(gab, desa, kab_disebut, ambigu, sama_kabupaten)
                tgl_pub = cari_tanggal_publikasi(soup, url)
                tgl, sumber_tgl = tanggal_kejadian(isi, tgl_pub)
                if tgl and not (TAHUN_MIN <= int(tgl[:4]) <= TAHUN_MAX):
                    tgl, sumber_tgl = "", "di luar rentang tahun"
                tinggi_teks, tinggi_cm = cari_tinggi(isi)
                rec.update({
                    "status": "OK",
                    "tanggal": tgl,
                    "sumber_tanggal": sumber_tgl,
                    "tanggal_publikasi": tgl_pub,
                    "judul": judul[:300],
                    "desa": "|".join(str(d.desa) for d in ketemu),
                    "kode_desa": "|".join(str(d.kode_desa) for d in ketemu),
                    "kabupaten_artikel": "|".join(sorted({str(d.kabupaten) for d in ketemu})),
                    "label_wilayah_salah": "1" if ketemu and kab_csv not in
                        {str(d.kabupaten) for d in ketemu} else "0",
                    "tinggi_teks": tinggi_teks, "tinggi_cm": tinggi_cm,
                    "evakuasi_jiwa": cari_angka(
                        isi, r"(\d+)\s*(?:orang|jiwa|warga)?\s*(?:warga\s*)?(?:dievakuasi|evakuasi|mengungsi)"),
                    "korban_jiwa": cari_angka(
                        isi, r"(\d+)\s*(?:orang\s*)?(?:meninggal|tewas|wafat)"),
                    "penyebab": "|".join(p2 for p2 in PENYEBAB if p2 in isi.lower()),
                })
        hasil.append(rec)
        print(f"{i}/{len(url_unik)} {rec['status']:11s} {url[:85]}", flush=True)

    ekstraksi = pd.DataFrame(hasil)
    ekstraksi.to_csv(BERITA / "berita_ekstraksi.csv", index=False)

    # dedup kejadian: satu lokasi + satu waktu = satu kejadian
    kejadian = []
    for r in ekstraksi.itertuples():
        if not r.tanggal or not r.kode_desa:
            continue
        for kode in str(r.kode_desa).split("|"):
            kejadian.append({"kode_desa": kode, "tanggal_kejadian": r.tanggal})
    events = (pd.DataFrame(kejadian, columns=["kode_desa", "tanggal_kejadian"])
              .drop_duplicates().sort_values(["tanggal_kejadian", "kode_desa"]))
    events.to_csv(FPG / "kejadian_banjir.csv", index=False)

    print("\nRINGKASAN")
    print("URL unik:", len(url_unik))
    print("Status:", ekstraksi.status.value_counts().to_dict())
    print("Ada tanggal:", (ekstraksi.tanggal != "").sum())
    print("Ada desa:", (ekstraksi.kode_desa != "").sum())
    print("Label wilayah salah:", (ekstraksi.label_wilayah_salah == "1").sum())
    print("Kejadian unik (kode_desa, tanggal):", len(events))


if __name__ == "__main__":
    {"crawl": crawl, "ekstrak": ekstrak}[sys.argv[1] if len(sys.argv) > 1 else "ekstrak"]()

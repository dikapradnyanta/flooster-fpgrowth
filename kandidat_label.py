"""Buat kandidat label baru dari hasil crawl + laporan desa berlabel 1 yang tak terdeteksi.

Jalankan: python kandidat_label.py
"""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"

ekstraksi = pd.read_csv(DATA / "berita_ekstraksi.csv", dtype=str).fillna("")
events = pd.read_csv(ROOT / "kejadian_banjir.csv", dtype=str)
label = pd.read_csv(ROOT / "label_banjir.csv", dtype={"kode_desa": str})
desa = pd.read_csv(ROOT / "dataset_desa.csv", dtype={"kode_desa": str}).set_index("kode_desa")

l1 = set(label.loc[label.pernah_banjir == 1, "kode_desa"])
l0 = set(label.loc[label.pernah_banjir == 0, "kode_desa"])
terdeteksi = set(events.kode_desa)

baris = []
for kode in sorted(terdeteksi & l0):
    art = ekstraksi[(ekstraksi.kode_desa.str.contains(kode, regex=False)) & (ekstraksi.status == "OK")]
    baris.append({
        "kode_desa": kode,
        "desa": desa.loc[kode, "desa"],
        "kabupaten": desa.loc[kode, "kabupaten"],
        "kecamatan": desa.loc[kode, "kecamatan"],
        "jumlah_artikel": len(art),
        "jumlah_kejadian": int((events.kode_desa == kode).sum()),
        "tanggal_terendah": events.loc[events.kode_desa == kode, "tanggal_kejadian"].min(),
        "tanggal_tertinggi": events.loc[events.kode_desa == kode, "tanggal_kejadian"].max(),
        "sumber": " | ".join(art.url.head(3)),
    })
kandidat = pd.DataFrame(baris)
kandidat.to_csv(DATA / "kandidat_label_baru.csv", index=False)

hilang = sorted(l1 - terdeteksi)
print("Kandidat label baru:", len(kandidat))
print(kandidat[["desa", "kabupaten", "kecamatan", "jumlah_artikel", "jumlah_kejadian"]].to_string(index=False))
print("\nDesa berlabel 1 tapi tidak terdeteksi oleh crawl:", len(hilang))
for k in hilang:
    print("  ", k, desa.loc[k, "desa"], "|", desa.loc[k, "kabupaten"], "|", desa.loc[k, "kecamatan"])

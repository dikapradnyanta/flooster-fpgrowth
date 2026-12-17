"""Validasi hasil crawl: dedup (lokasi+waktu), konsistensi label, ringkasan.

Jalankan: python preprocessing/validasi_berita.py
"""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
ekstraksi = pd.read_csv(ROOT / "data/berita/berita_ekstraksi.csv", dtype=str).fillna("")
label = pd.read_csv(ROOT / "data/fp_growth/label_banjir.csv", dtype={"kode_desa": str})
events = pd.read_csv(ROOT / "data/fp_growth/kejadian_banjir.csv", dtype=str)


def main():
    ok = ekstraksi[ekstraksi.status == "OK"]
    print("URL diproses:", len(ekstraksi), "| OK:", len(ok),
          "| gagal:", (ekstraksi.status != "OK").sum())
    if (ekstraksi.status != "OK").any():
        print(ekstraksi[ekstraksi.status != "OK"][["url", "keterangan"]].to_string(index=False))

    print("\nField terisi (dari %d URL unik):" % len(ekstraksi))
    for c in ["tanggal", "kode_desa", "tinggi_cm", "evakuasi_jiwa", "korban_jiwa"]:
        print(f"  {c}: {(ok[c] != '').sum()}")

    print("\nLabel wilayah salah:", (ekstraksi.label_wilayah_salah == "1").sum())
    if (ekstraksi.label_wilayah_salah == "1").any():
        print(ekstraksi[ekstraksi.label_wilayah_salah == "1"][
            ["url", "kabupaten_csv", "desa", "kabupaten_artikel"]].to_string(index=False))

    # dedup: satu lokasi + satu waktu = satu kejadian
    print("\nBaris (desa,tanggal) sebelum dedup:", len(events))
    print("Kejadian unik:", events.drop_duplicates().shape[0])

    # konsistensi dengan label_resmi
    desa_kejadian = set(events.kode_desa)
    label_1 = set(label[label.pernah_banjir == 1].kode_desa)
    label_0 = set(label[label.pernah_banjir == 0].kode_desa)
    print("\nDesa berlabel 1:", len(label_1))
    print("  ...terdeteksi di artikel:", len(desa_kejadian & label_1))
    print("  ...tidak terdeteksi:", len(label_1 - desa_kejadian))
    print("Desa berlabel 0 tapi muncul di artikel:", len(desa_kejadian & label_0))


if __name__ == "__main__":
    main()

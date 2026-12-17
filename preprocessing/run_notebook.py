"""Jalankan sel notebook FP-Growth secara lokal (tanpa Colab).

Sel upload/download dilewati, sel peta (folium) dilewati kalau folium tidak ada.
Input dibaca dari data/fp_growth/, output ditulis ke hasil/.

Jalankan: python preprocessing/run_notebook.py
"""
import json
import shutil
import sys
import types
from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # jangan buka window plot saat dijalankan lokal

ROOT = Path(__file__).resolve().parent.parent
KERJA = ROOT / "data" / "fp_growth"   # notebook membaca file dari cwd
HASIL = ROOT / "hasil"                # output notebook dikumpulkan di sini
KELUARAN = ("aturan.csv", "perbandingan_kombinasi.csv", "prioritas.csv",
            "desa_tanpa_label.csv", "kesimpulan.txt", "peta_flooster.html")

nb = json.loads((ROOT / "flooster_fpgrowth.ipynb").read_text(encoding="utf-8"))

# stub google.colab supaya sel upload/download bisa jalan lokal
if "google" not in sys.modules:
    google = types.ModuleType("google")
    colab = types.ModuleType("google.colab")
    files_mod = types.ModuleType("google.colab.files")
    files_mod.upload = lambda *a, **k: print("(upload dilewati)")
    files_mod.download = lambda *a, **k: print("(download dilewati)")
    colab.files = files_mod
    google.colab = colab
    sys.modules["google"] = google
    sys.modules["google.colab"] = colab
    sys.modules["google.colab.files"] = files_mod

SKIP = ("!pip", "import folium")
ns = {"__name__": "__main__"}
import os
os.chdir(KERJA)
for i, cell in enumerate(nb["cells"], 1):
    if cell["cell_type"] != "code":
        continue
    src = "".join(cell["source"])
    if any(s in src for s in SKIP):
        print(f"--- sel {i}: dilewati (butuh Colab/folium)")
        continue
    print(f"--- sel {i}")
    exec(compile(src, f"<sel {i}>", "exec"), ns)

HASIL.mkdir(exist_ok=True)
for nama in KELUARAN:
    p = KERJA / nama
    if p.exists():
        shutil.move(str(p), HASIL / nama)
        print("hasil:", nama)
print("\nSelesai tanpa error.")

"""Bangun dashboard HTML statis (GitHub Pages) dari hasil analisis FP-Growth.

Sumber data:
  data/fp_growth/batas_desa.geojson  -> polygon batas desa (properti kode_desa)
  data/fp_growth/dataset_desa.csv     -> nama desa / kabupaten
  hasil/prioritas.csv                 -> 27 desa prioritas
  hasil/aturan.csv                    -> aturan terpilih
  hasil/perbandingan_kombinasi.csv    -> ringkasan 18 kombinasi ambang
  hasil/kesimpulan.txt                -> teks kesimpulan otomatis

Jalankan: python preprocessing/build_dashboard.py
Output:   visualization/index.html  (single file, data inline)
"""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent


def simplify_ring(ring, tol):
    """Douglas-Peucker untuk polyline terbuka (titik awal != titik akhir)."""
    if len(ring) <= 3:
        return ring
    keep = [False] * len(ring)
    keep[0] = keep[-1] = True
    stack = [(0, len(ring) - 1)]
    while stack:
        i, j = stack.pop()
        if j <= i + 1:
            continue
        ax, ay = ring[i]
        bx, by = ring[j]
        dx, dy = bx - ax, by - ay
        norm = (dx * dx + dy * dy) ** 0.5 or 1e-12
        worst, wi = -1.0, -1
        for k in range(i + 1, j):
            cx, cy = ring[k]
            d = abs(dy * cx - dx * cy + bx * ay - by * ax) / norm
            if d > worst:
                worst, wi = d, k
        if worst > tol:
            keep[wi] = True
            stack.append((i, wi))
            stack.append((wi, j))
    return [p for p, k in zip(ring, keep) if k]


def simplify_geojson(geo, tol=0.00035):
    """Sederhanakan batas desa supaya peta cepat digambar (~70k titik -> ~15k).

    Struktur GeoJSON dijaga: Polygon = [ring, ...], MultiPolygon = [[ring, ...], ...]
    """
    out = 0
    for f in geo["features"]:
        g = f["geometry"]
        if g["type"] == "Polygon":
            rings = [_simp_ring(r, tol) for r in g["coordinates"]]
            g["coordinates"] = rings
        elif g["type"] == "MultiPolygon":
            g["coordinates"] = [[_simp_ring(r, tol) for r in poly] for poly in g["coordinates"]]
        else:
            continue
        c = g["coordinates"]
        if g["type"] == "Polygon":
            out += sum(len(r) for r in c)
        else:
            out += sum(len(r) for poly in c for r in poly)
    return geo, out


def _simp_ring(ring, tol):
    """Sederhanakan satu ring tertutup (list of [x, y]); titik akhir = titik awal.

    Douglas-Peucker pada ring tertutup: belah ring di titik terjauh dari titik
    awal, lalu DP tiap bagian sebagai polyline terbuka.
    """
    pts = [(c[0], c[1]) for c in ring]
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts = pts[:-1]
    if len(pts) < 4:
        p = (ring + ring)[:4]
        return [[p[0][0], p[0][1]], [p[1][0], p[1][1]], [p[2][0], p[2][1]], [p[0][0], p[0][1]]]

    # titik terjauh dari pts[0] -> belah ring jadi dua polyline terbuka
    ax, ay = pts[0]
    far, fi = 0.0, 0
    for i, (px, py) in enumerate(pts):
        d = (px - ax) ** 2 + (py - ay) ** 2
        if d > far:
            far, fi = d, i
    if fi == 0:
        fi = len(pts) // 2

    a = simplify_ring(pts[:fi + 1], tol)                  # pts[0] .. pts[fi]
    b = simplify_ring(pts[fi:] + [pts[0]], tol)           # pts[fi] .. pts[0]
    hasil = a + b[1:-1]                                   # buang duplikat sambungan
    if len(hasil) < 4:
        hasil = pts[:3] + [pts[0]]
    else:
        hasil = hasil + [hasil[0]]
    return [list(p) for p in hasil]

FPG = ROOT / "data" / "fp_growth"
HASIL = ROOT / "hasil"
OUT = ROOT / "visualization"
OUT.mkdir(exist_ok=True)

geo = json.loads((FPG / "batas_desa.geojson").read_text(encoding="utf-8"))
desa = pd.read_csv(FPG / "dataset_desa.csv", dtype={"kode_desa": str})
koor = pd.read_csv(FPG / "desa.csv", dtype={"kode_desa": str})
prio = pd.read_csv(HASIL / "prioritas.csv", dtype={"kode_desa": str})
aturan = pd.read_csv(HASIL / "aturan.csv")
komb = pd.read_csv(HASIL / "perbandingan_kombinasi.csv")

nama = dict(zip(desa.kode_desa, desa.desa))
kab = dict(zip(desa.kode_desa, desa.kabupaten))
kec = dict(zip(desa.kode_desa, desa.kecamatan))
jml = dict(zip(prio.kode_desa, prio.jumlah_aturan))
lift = dict(zip(prio.kode_desa, prio.lift_tertinggi))
lat = dict(zip(koor.kode_desa, koor.latitude))
lon = dict(zip(koor.kode_desa, koor.longitude))

# --- geojson: sisipkan atribut desa, jumlah aturan, lift ---
geo, n_titik = simplify_geojson(geo, tol=0.00035)
for f in geo["features"]:
    k = str(f["properties"].get("kode_desa"))
    f["properties"].update({
        # ECharts memetakan region lewat properties.name -> pakai kode_desa (unik)
        "name": k,
        "desa": nama.get(k, ""),
        "kabupaten": kab.get(k, ""),
        "kecamatan": kec.get(k, ""),
        "n": int(jml.get(k, 0)),
        "lift": float(lift.get(k, 0)),
        "prioritas": k in jml,
    })

# --- daftar prioritas, urutan sama dengan priority list ---
top = komb.sort_values(["layak", "rata_stabil", "jumlah_aturan"], ascending=False).iloc[0]
total_aturan = int(top.jumlah_aturan)
P = [{
    "kode": r.kode_desa, "desa": r.desa, "kab": r.kabupaten, "kec": r.kecamatan,
    "n": int(r.jumlah_aturan), "lift": float(r.lift_tertinggi), "item": r.item_cocok,
    "lat": float(lat.get(r.kode_desa, 0)), "lng": float(lon.get(r.kode_desa, 0)),
    "share": round(int(r.jumlah_aturan) / total_aturan * 100),
    "up": int(r.jumlah_aturan) >= 3,
} for r in prio.itertuples()]

# --- aturan ---
R = [{
    "antecedents": r.antecedents, "support": float(r.support),
    "confidence": float(r.confidence), "lift": float(r.lift),
    "stabil": float(r.stabil), "jumlah_desa": int(r.jumlah_desa),
    "p_adj": float(r.p_adj), "signifikan": bool(r.signifikan),
} for r in aturan.itertuples()]

# --- meta ringkasan ---
dist = {}
for r in prio.itertuples():
    dist[r.kabupaten] = dist.get(r.kabupaten, 0) + 1
META = {
    "ambang": top.ambang,
    "support": float(top.min_support),
    "confidence": float(top.min_confidence),
    "jumlah_aturan": int(top.jumlah_aturan),
    "rata_stabil": float(top.rata_stabil),
    "median_lift": float(top.median_lift),
    "total_desa": len(desa),
    "total_prioritas": len(prio),
    "lift_max": max(r["lift"] for r in R),
    "median_lift_terpilih": float(aturan.lift.median()),
    "distribusi": dist,
    "jumlah_kabupaten": len(dist),
}

KESIMPULAN = (HASIL / "kesimpulan.txt").read_text(encoding="utf-8").strip()
TABEL_KOMB = komb.sort_values(
    ["layak", "rata_stabil", "jumlah_aturan"], ascending=False).to_dict("records")

HTML = (Path(__file__).resolve().parent / "dashboard_template.html").read_text(encoding="utf-8")
DATA = {"geo": geo, "prio": P, "aturan": R, "meta": META,
        "komb": TABEL_KOMB, "kesimpulan": KESIMPULAN}
HTML = HTML.replace("__DATA__", json.dumps(DATA, separators=(",", ":"), ensure_ascii=False))

(OUT / "index.html").write_text(HTML, encoding="utf-8")
print("visualization/index.html:", round((OUT / "index.html").stat().st_size / 1024), "KB")
print("desa:", META["total_desa"], "| prioritas:", META["total_prioritas"], "| aturan:", len(R))

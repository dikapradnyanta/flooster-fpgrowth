# Flooster: Flood Mitigation Priority in South Bali using FP-Growth

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/dikapradnyanta/flooster-fpgrowth/blob/main/flooster_fpgrowth.ipynb)

Association rule mining on village-level characteristics to identify villages that show the same
flood-prone profile as villages with recorded flood events, so that field verification can be
directed to the most likely candidates first.

Course assignment for Data Mining (Semester 5). Notebook section headings and printed output are in
Indonesian; this README uses English.

| Item | Detail |
| --- | --- |
| Topic | Applying the FP-Growth algorithm to determine village-level flood mitigation priorities in South Bali (Badung, Denpasar, and Gianyar) |
| Method | FP-Growth |
| Dataset | Village Physical Characteristics and Flood History Dataset (South Bali) |

## Overview

Flood records in Bali are incomplete and unevenly distributed across agencies. This project treats
the problem as a pattern discovery task rather than a prediction task. Each village is described by
a small set of binary characteristics, and FP-Growth is used to find combinations of characteristics
that co-occur with recorded floods. The rules are then matched against villages that have no flood
record to produce a ranked verification list.

Two properties are checked before any rule is used:

1. The rule set is stable. It is recomputed under 18 different threshold settings, and the
   eligible setting whose rules are the most stable across those settings is selected. Within
   that setting, only antecedents that survive in at least half of the 18 settings are used for
   prioritization.
2. The rule is statistically significant. A one-sided Fisher exact test is applied per rule, with
   Benjamini-Hochberg correction for multiple testing.

The result is a list of villages to verify in the field, not a claim that those villages will flood.

## Study area and input data

Coverage: Badung, Denpasar, and Gianyar regencies, Bali, Indonesia.

Input files are read at runtime from the working directory (the Colab session root, or
`data/fp_growth/` when the notebook is run locally).

| File | Required | Content |
| --- | --- | --- |
| `label_banjir.csv` | Yes | `kode_desa`, `pernah_banjir` (1 = recorded flood, 0 = none, empty = unknown) |
| `dataset_desa.csv` | Yes | `kode_desa`, `kabupaten`, `kecamatan`, `desa`, and numeric characteristics per village |
| `transaksi.csv` | Yes | `kode_desa`, the seven binary items, `pernah_banjir`, using fixed discretization thresholds |
| `transaksi_persentil.csv` | Recommended | Same structure as `transaksi.csv`, using percentile-based thresholds (needed for the full 18-setting comparison) |
| `kejadian_banjir.csv` | No | `kode_desa`, `tanggal_kejadian`, one row per flood event |
| `desa.csv` | No | `kode_desa`, `latitude`, `longitude`, used by the map section |
| `batas_desa.geojson` | No | Village boundary polygons with a `kode_desa` property, used by the map section |

All seven files live in `data/fp_growth/` in this repository.

`transaksi_persentil.csv` uses data-driven cutoffs: elevation is split at the 33rd and 67th
percentiles (`elevasi_rendah`, `elevasi_sedang`, `elevasi_tinggi`), `landai` and `dekat_sungai`
use the 25th percentile, and `padat_tinggi` and `hujan_tinggi` use the 75th percentile. Without
this file the notebook compares only the nine fixed-threshold settings and prints a warning when
no combination reaches the minimum rule count.

Binary items used in the transaction table:

| Item | Meaning |
| --- | --- |
| `elevasi_rendah` | Low elevation |
| `elevasi_sedang` | Medium elevation |
| `elevasi_tinggi` | High elevation |
| `landai` | Gentle slope |
| `dekat_sungai` | Close to a river |
| `padat_tinggi` | High population density |
| `hujan_tinggi` | High rainfall |

The target item is `pernah_banjir`.

## News data preprocessing

The flood labels come from news reports, so the news corpus was crawled and preprocessed as
part of this project. The full write-up is in [`docs/CATATAN.md`](docs/CATATAN.md);
this section is the summary.

| Item | Value |
| --- | --- |
| Source list | 84 rows from the original CSV + 104 links from a bulk search = 181 unique URLs |
| Articles fetched | 175 of 181 (6 failures are kept and labelled, never deleted) |
| Articles with a date | 158 |
| Articles with a detected village | 133 |
| Unique flood events | 228 across 75 villages, 2021-03-04 to 2026-12-18 |
Deduplication rule: **one location plus one time counts as one event**. The key is
(`kode_desa`, `tanggal_kejadian`), not the URL. The same flood covered by several articles, or
covered under two regencies, stays a single event; the URLs are kept as evidence in
`data/berita/berita_ekstraksi.csv` but do not increase the event count.

The event date is taken from the sentence describing the flood inside the article body, not from
the publication date. Publication date is only a fallback and is flagged as such in the
`sumber_tanggal` column. Dates outside 2021-2026 are discarded.

Village matching is deliberately conservative, because several Indonesian village names are also
ordinary words. A village name must be capitalised, must stand alone (not "Kabupaten Gianyar"),
must sit within 300 characters of a flood word, and, when the name is also a district or regency
name (`Kuta`, `Mengwi`, `Abiansemal`), the article must name that regency and mention the village
explicitly. Without these rules, words such as "sedang" or "lebih" match village names and the
event count is inflated by roughly a third.

The label file was **not** changed. Of the 48 villages labelled as flooded, 40 are confirmed by
the crawl; 8 are not, and 4 of those 8 do not appear in any of the 181 articles at all, so the
original manual labelling came from evidence outside this URL set. Conversely, 35 villages
currently labelled 0 appear in the articles; they are listed with their supporting URLs in
`data/berita/kandidat_label_baru.csv` for manual review.

Scripts:

```bash
python preprocessing/crawl_berita.py crawl     # fetch article HTML into data/berita/raw_html/
python preprocessing/crawl_berita.py ekstrak   # extract fields from the cached HTML
python preprocessing/validasi_berita.py         # consistency report against label_banjir.csv
python preprocessing/kandidat_label.py          # villages labelled 0 that the crawl detects
python preprocessing/run_notebook.py            # run the notebook locally, without Colab
```

The crawl and the extraction are separate steps on purpose: the cache holds raw HTML, so
extraction rules can be changed and re-run without fetching again. The raw HTML cache is
not committed (35 MB); `python preprocessing/crawl_berita.py crawl` rebuilds it.

## Method

### 1. Data validation

Each file is read with automatic separator detection and UTF-8 BOM handling. The notebook asserts
that `kode_desa` is never empty and never duplicated, that every village code exists in
`label_banjir.csv`, that the flood label is identical across all files, and that the transaction
table is a subset of the village dataset. When a file does not cover all villages, the notebook
prints a warning with the exact number of missing villages instead of failing silently.

Villages with an unknown flood label are removed from the analysis and written to a separate file,
so they are accounted for rather than dropped without notice.

An automatic check detects a demonstration dataset (village codes starting with `CONTOH`) and marks
results as test output, so synthetic results cannot be mistaken for findings.

### 2. FP-Growth and Apriori

FP-Growth is run first, then Apriori on the same transaction matrix with the same support threshold.
The two itemset collections are compared key by key, and the notebook asserts equality before any
rule is generated. This confirms that the FP-Growth implementation produces the reference result
while avoiding candidate generation. Execution times of both algorithms are printed for comparison.

### 3. Association rules

Rules are generated with `confidence` as the metric and then filtered:

- the consequent must be exactly `pernah_banjir`;
- lift must be greater than 1.

Rules whose antecedent contains a simpler antecedent with equal or higher confidence are discarded,
so the output is not padded with restatements of the same pattern.

### 4. Threshold robustness and rule selection

The analysis is repeated for 18 settings formed by combining:

- threshold variant: fixed or percentile;
- minimum support: 0.03, 0.05, 0.10;
- minimum confidence: 0.50, 0.60, 0.70.

A setting is eligible when it yields at least three rules after redundancy removal. Eligible
settings are ranked by the mean stability of their rules, where an antecedent's stability is the
proportion of the settings **within the same threshold variant** in which it appears after
redundancy removal, counted over the settings of that variant that produced at least one rule.
Stability is not measured across the two threshold variants, because a rule built from fixed
thresholds and a rule built from percentile thresholds are different rules. Ties are broken by
number of rules, then minimum support, then minimum confidence. The highest-ranked setting supplies
the rule set used in later sections. Highest lift is deliberately not used as the selection
criterion.

A score of 0.5 or higher marks an antecedent whose presence does not depend on a single threshold
choice; section 8 uses that cutoff together with statistical significance.

### 5. Statistical significance

For each rule, a 2x2 contingency table is built from the presence of the antecedent and the flood
label. A one-sided Fisher exact test is used, followed by Benjamini-Hochberg correction. Because
rules are selected from the same data, the corrected p-values are treated as an indication, not as
confirmatory evidence.

### 6. Event sensitivity check

When `kejadian_banjir.csv` is available, the analysis is repeated with the 10 September 2025 flood
event removed. Villages whose only recorded event is that date are relabeled as no recorded flood,
and the notebook reports how many selected rules still appear. This tests whether the rules depend
on a single large event.

### 7. Priority list

A rule is used for prioritization only if it is stable (score of at least 0.5) and significant
(corrected p below 0.05). Villages with no recorded flood that satisfy at least one such rule are
written to `prioritas.csv`, ranked by highest lift and then by number of matching rules, together
with regency, district, and village names.

## Outputs

The notebook writes its results to the working directory. When it is run locally through
`preprocessing/run_notebook.py`, the result files are collected in `hasil/`.

| File | Content |
| --- | --- |
| `hasil/aturan.csv` | Kept association rules with support, confidence, lift, number of villages, raw and corrected p-value, significance flag, and stability |
| `hasil/prioritas.csv` | Villages without a flood record that match stable and significant rules |
| `hasil/desa_tanpa_label.csv` | Villages with an unknown flood label, listed separately |
| `hasil/perbandingan_kombinasi.csv` | Summary of every threshold combination: number of rules, mean stability, median lift |
| `hasil/kesimpulan.txt` | Automatically generated conclusion text |
| `peta_flooster.html` | Interactive map of villages, generated when coordinates are provided |

Two plots are displayed: the ten rules with the highest lift, and a support versus confidence
scatter plot for the full rule set. Section 11 also builds an interactive Folium map when village
coordinates are available.

## Interactive dashboard

`visualization/index.html` is a single-file dashboard of the priority villages on a real village
choropleth (158 villages from `data/fp_growth/batas_desa.geojson`). The map fills the viewport:
priority villages are coloured by the number of matching rules, the remaining villages stay visible
in a dimmed blue. A floating left rail carries the title, the selected village, the full priority
ranking with regency filters, and the colour legend; the right rail shows the selected rule set,
the top rules, and the regency distribution. Everything is computed from `hasil/` and the GeoJSON;
no external data or build step is needed at runtime (ECharts 5.5.1 and fonts load from CDN).

Rebuild after the notebook results change:

```
python preprocessing/build_dashboard.py
```

The builder reads `preprocessing/dashboard_template.html`, simplifies the village boundaries
(Douglas-Peucker, ~71k to ~6.5k points), and writes `visualization/index.html` (~224 KB). To publish
on GitHub Pages, set Settings → Pages → Deploy from a branch → `main` / `/visualization`.

## Repository contents

| Path | Description |
| --- | --- |
| `flooster_fpgrowth.ipynb` | Main notebook, sections 1 to 11 |
| `README.md` | This file |
| `LICENSE` | MIT License |
| `docs/CATATAN.md` | Full write-up of the news crawl and preprocessing |
| `data/fp_growth/` | Input files for the notebook: labels, village data, transaction matrices, flood events, map data |
| `data/berita/berita_banjir_mentah.csv` | Raw URL list (181 rows) |
| `data/berita/berita_ekstraksi.csv` | Per-article extraction output (181 rows, 17 columns) |
| `data/berita/kandidat_label_baru.csv` | Villages labelled 0 that the crawl detects, with evidence |
| `data/berita/raw_html/` | Cached article HTML, rebuilt by `preprocessing/crawl_berita.py crawl`, not committed |
| `preprocessing/crawl_berita.py` | Two-stage crawler and extractor for the news articles |
| `preprocessing/validasi_berita.py` | Consistency report against `label_banjir.csv` |
| `preprocessing/kandidat_label.py` | Builds the candidate label list with supporting URLs |
| `preprocessing/run_notebook.py` | Runs the notebook locally, without Colab |
| `preprocessing/build_dashboard.py` | Builds `visualization/index.html` from the template and `hasil/` |
| `preprocessing/dashboard_template.html` | HTML/CSS/JS template for the interactive dashboard |
| `visualization/index.html` | Generated single-file dashboard, deployable to GitHub Pages |
| `hasil/` | Results written by the notebook, regenerated on every run |

## Requirements

- Python 3
- `pandas`
- `mlxtend`
- `scipy`
- `matplotlib`
- `folium` (for the map section)

The notebook installs `mlxtend` and `folium` in its setup cells. The remaining packages are
preinstalled in Google Colab.

## How to run

1. Open the notebook in Google Colab:

   ```
   https://colab.research.google.com/github/dikapradnyanta/flooster-fpgrowth/blob/main/flooster_fpgrowth.ipynb
   ```

2. Run the setup cells. When section 2 runs, upload the CSV files from `data/fp_growth/` into
   the session.
3. Run all cells in order. The notebook validates inputs before mining and stops with a clear
   message when a required file or column is missing.
4. Review `aturan.csv` and `prioritas.csv`, then download the outputs in the final section.
5. Section 11 builds the HTML map and needs `desa.csv` (or latitude and longitude columns in
   `dataset_desa.csv`). Skip that section when coordinates are not available.

To run it outside Colab, use `python preprocessing/run_notebook.py`. It executes every cell in
order against the files in `data/fp_growth/`, skips only the Colab upload, download, and Folium
map cells, and collects the result files in `hasil/`.

## Result on the shipped data

The notebook was run on the committed datasets. FP-Growth and Apriori returned identical
itemsets. The selected setting is percentile thresholds with 10% support and 50% confidence,
giving five significant rules; the strongest is `elevasi_rendah + padat_tinggi` (confidence 0.60,
lift 1.97). 27 villages without a flood record match at least one stable, significant rule and
land in `prioritas.csv`. Removing the 10 September 2025 events leaves 2 of the 5 rules intact.

## Notebook structure

| Section | Content |
| --- | --- |
| 1 | Settings and main parameters |
| 2 | File upload |
| 3 | Reading and validation of input files |
| 4 | Transaction preparation and item frequency check |
| 5 | FP-Growth versus Apriori |
| 6 | Rules with `pernah_banjir` as consequent |
| 7 | Threshold robustness test and rule selection |
| 7b | Fisher exact test with Benjamini-Hochberg correction |
| 7c | Analysis excluding the 10 September 2025 event |
| 8 | Priority village list |
| 9 | Plots |
| 9b | Automatically generated conclusion |
| 10 | Output download |
| 11 | Interactive HTML map (Folium), requires village coordinates |

## Interpretation and limitations

- The analysis reports association, not causation. A high lift indicates that a combination of
  characteristics appears more often among villages with flood records than would be expected by
  chance.
- A label of 0 means no flood report was found, which is not the same as no flood ever occurred.
  Reporting differences between regencies are a known source of label noise.
- The binary characteristics come from discretization thresholds. The fixed and percentile variants
  are compared for this reason, and stability is measured within each variant.
- Rules are evaluated on the same data used to select them. The corrected p-values and stability
  scores are meant to filter fragile patterns, not to provide out-of-sample validation.
- Elevation categories can be mutually exclusive, so some itemsets are naturally sparse. Item
  frequencies are printed in section 4, and the notebook warns when an item covers almost all or
  almost none of the villages.

## Authors

| Name | Student ID |
| --- | --- |
| I Komang Dika Pradnyananta | 2401020089 |
| Gede Krisna Citha Dharma Wacika | 2401020079 |
| Anak Agung Gde Agung Pandu Aria Putra | 2401020090 |

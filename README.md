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

Input files are read at runtime from the Colab session and are not committed to this repository.

| File | Required | Content |
| --- | --- | --- |
| `label_banjir.csv` | Yes | `kode_desa`, `pernah_banjir` (1 = recorded flood, 0 = none, empty = unknown) |
| `dataset_desa.csv` | Yes | `kode_desa`, `kabupaten`, `kecamatan`, `desa`, and numeric characteristics per village |
| `transaksi.csv` | Yes | `kode_desa`, the seven binary items, `pernah_banjir`, using fixed discretization thresholds |
| `transaksi_persentil.csv` | Recommended | Same structure as `transaksi.csv`, using percentile-based thresholds (needed for the full 18-setting comparison) |
| `kejadian_banjir.csv` | No | `kode_desa`, `tanggal_kejadian`, one row per flood event |
| `desa.csv` | No | `kode_desa`, `latitude`, `longitude`, used by the map section |
| `batas_desa.geojson` | No | Village boundary polygons with a `kode_desa` property, used by the map section |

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
proportion of all 18 settings in which it appears after redundancy removal. Ties are broken by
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

| File | Content |
| --- | --- |
| `aturan.csv` | Kept association rules with support, confidence, lift, number of villages, raw and corrected p-value, significance flag, and stability |
| `prioritas.csv` | Villages without a flood record that match stable and significant rules |
| `desa_tanpa_label.csv` | Villages with an unknown flood label, listed separately |
| `perbandingan_kombinasi.csv` | Summary of every threshold combination: number of rules, mean stability, median lift |
| `kesimpulan.txt` | Automatically generated conclusion text |
| `peta_flooster.html` | Interactive map of villages, generated when coordinates are provided |

Two plots are displayed: the ten rules with the highest lift, and a support versus confidence
scatter plot for the full rule set. Section 11 also builds an interactive Folium map when village
coordinates are available.

## Repository contents

| Path | Description |
| --- | --- |
| `flooster_fpgrowth.ipynb` | Main notebook, sections 1 to 11 |
| `README.md` | This file |
| `LICENSE` | MIT License |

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

2. Run the setup cells. When section 2 runs, upload the CSV files listed above into the session.
3. Run all cells in order. The notebook validates inputs before mining and stops with a clear
   message when a required file or column is missing.
4. Review `aturan.csv` and `prioritas.csv`, then download the outputs in the final section.
5. Section 11 builds the HTML map and needs `desa.csv` (or latitude and longitude columns in
   `dataset_desa.csv`). Skip that section when coordinates are not available.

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
  are compared for this reason, and stability is measured across both.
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

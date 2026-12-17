# Synthetic source-data example · SYNTHETIC02 / UP

**All values and timestamps are generated for interface testing. They are not field observations, a calibrated instrument simulation, or a validated geological model.** The original S5 files are unchanged.

## Upload

In DrillX, select **Upload file → Choose a file** and choose these three files together:

- `SYNTHETIC02_UP_measurements.csv`: 301 measurements, 15 m → 0 m, every 5 cm; GR, K, U, Th, uncertainties and diagnostic channels.
- `SYNTHETIC02_UP_raw_spectrum.csv`: 300 matching raw spectra, each with 512 integer channels. Sample 240 intentionally has no raw packet.
- `SYNTHETIC02_UP_stabilized_spectrum.csv`: 301 synthetic count-rate spectra with 256 bins, formed by adding adjacent pairs of raw channels and dividing by live time. This filename matches the app's spectrum import convention; these are not manufacturer-stabilized spectra. There is no energy calibration: use channel/bin indices.

Alternatively, upload measurements first, then use **Attach spectra** for the other two CSVs. The ZIP is a convenience download; extract it before uploading. The manifest is reference documentation, not an acquisition file to upload.

## Correction exercises

| Sample | Depth (m) | Deliberate issue | Exercise |
|---|---|---|---|
| 60 | 12.00 | K = −0.4% | Replace with its manifest reference value and record a reason. |
| 100 | 10.00 | Missing U | Verify smoothing leaves a gap; optionally enter the manifest reference value. |
| 120 | 9.00 | GR spike ×4 | Compare the raw and corrected curves after despiking or manual correction. |
| 180 | 6.00 | Chi² = 9 | Inspect the quality flag at the default threshold of 5. |
| 210 | 4.50 | Speed = 8 m/min | Inspect the quality flag at the default absolute-speed threshold of 5. |
| 240 | 3.00 | Missing raw packet and GR | Check that the sample remains in the log and exports; inspect the spectrum gap. |

There are five flagged measurements before corrections: 60, 100, 180, 210, 240. The isolated positive GR spike at sample 120 is a despiking exercise and is not a threshold-based QC flag. `SYNTHETIC02_UP_manifest.json` records each injection and its generated reference value. Reference values are demo ground truth, not recommended corrections for real data.

Try smoothing over 0.25 m and a +0.10 m depth shift. Spectrum values should remain unchanged. For XYZ export, optional fictitious collar coordinates are X = 1000, Y = 2000, elevation = 500 m in an arbitrary local coordinate system.

## Reproduce

Run `python3 scripts/generate_example.py` from the project root. Uses Python's standard library and seed 20261216. The generator rewrites only its named example files. ZIP entries have fixed timestamps for reproducibility.

## U–P₂O₅ calibration example · F1

`F1_UP_paired_gamma_P2O5_synthetic.csv` contains the 400 paired intervals extracted from the supplied `Forage_F1_Gamma_P2O5_20m.xlsx` (sheet **Données**). All values and lithologies are **simulated**. The F1 log ID, 0–20 m coverage, 5 cm sample intervals, midpoint gamma U readings and P₂O₅ percentages by mass are retained. This table is for **U–P₂O₅ relationship → Exemple simulé F1**, not the gamma acquisition uploader. The source workbook's F1/S10 naming discrepancy is not resolved by this conversion.

Choose the file-column source and synthetic origin, confirm that the U column represents the paired gamma reading, and fit with a held-out depth block. With default settings the model trains on 318 pairs, tests on 80 and omits 2 in the depth buffer. Metrics describe this synthetic example only. Its relationship is not a validated calibration for S5 or S10. No spectra or borehole geometry are provided by this table. The existing SYNTHETIC02 correction examples are unchanged.

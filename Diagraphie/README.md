# DrillX · Diagraphie (spectral gamma)

A local interface for **Upload → Correct → Visualize → Generate**, built around the supplied spectral gamma acquisition. Python's standard library serves a plain HTML/CSS/JavaScript interface. No package installation, API key, or external service is required.

## Workflow

```mermaid
flowchart TD
    A["01 Upload<br/>TFD or measurement CSV, optional spectrum CSVs"]
    B["02 Correct<br/>Log tracks, spectra, data table, correction builder"]
    C["03 Visualize<br/>K · U · Th + one prediction:<br/>Lithologie | P₂O₅ | Intervalles"]
    D["04 Generate<br/>All downloads: ZIP, CSVs, plots, report, XYZ"]
    A --> B --> C --> D
    B -->|Applied corrections recalculate predictions| C
```

Original files, readings and spectrum values remain unchanged. Corrections create a separate processed dataset with a saved history.

## Run

Requires Python 3.10 or newer and a modern browser. From the repository root:

```sh
python3 -m Diagraphie.server
```

Open **http://localhost:8000**. To choose another port, run `python3 -m Diagraphie.server --port 8001`. Paths below are relative to `Diagraphie/`.

## Use the workflow

1. **Upload**: choose **Open sample**, upload `source/S5_UP.tfd`, or upload a measurement CSV (optionally with its spectrum CSVs). The limit is 50 MB per file. Predictions run automatically with the saved model, and the app opens **Correct**.
2. **Correct**: inspect the log tracks, spectrum heat map, individual spectra and paginated data table. Click a depth or table row, or move the depth slider, to inspect a measurement. Choose a correction in the **Correction builder**, **Add to preview**, check the purple preview curves and changed values, then **Apply draft** to save a revision. **Reset to original readings** clears corrections while keeping the history.
3. **Visualize**: K, U and Th tracks from the applied data, plus one prediction column chosen with the **Lithologie | P₂O₅ | Intervalles** switch. The table under the plot follows the switch: lithology bands, P₂O₅ estimate status counts, or the potential phosphate intervals at the chosen threshold. **Recalculer les prédictions** changes inference options (flagged readings, extrapolation) without retraining. Pending corrections are applied before Visualize opens; predictions recalculate automatically when the applied data changed.
4. **Generate**: the only place with downloads: result ZIP, corrected measurements CSV, predictions CSV (lithology, P₂O₅ and interval flag per reading), prediction plot SVG (the view selected in Visualize), log & spectrum PNG, printable PDF report, original raw spectra, processing history JSON, and a vertical-hole XYZ file from collar X, Y and elevation. Prediction downloads are disabled while predictions are stale.

Applied changes are saved in `.drillx/datasets/` and restored on refresh and server restart. The app binds only to `127.0.0.1` and does not transmit data to an external service.

### Corrections

Available corrections:

- **Enter a value:** supply a replacement for GR, K, U or Th. For a single reading, choose the median of up to six nearest valid original neighbors or interpolate between the nearest valid readings above and below, then edit the suggested value if needed. Suggestions are estimates that require operator review; interpolation does not extrapolate beyond the available depths.
- **Offset / multiplier:** enter an additive adjustment or factor for one reading, an original-depth interval (inclusive), or the full log. Manual replacements support these same scopes. A reason is required for numeric changes. Missing values are skipped by offsets and multipliers; replacements can fill them.
- **Smoothing / spike removal:** choose a preset or custom smoothing width in metres, or enable/disable the seven-reading Hampel filter. These operate on all curves across the full log.
- **Depth shift / quality thresholds:** choose a preset or enter the total shift from original depths; customize the Chi² and speed limits. Thresholds flag readings without excluding them from the measurement plots or statistics.

Pending numeric actions run in list order on original input values or existing overrides, before filters. Each global setting replaces its previous value. Explicit replacements stay exact through smoothing and spike removal; offsets and multipliers remain eligible for filtering. Removing an override restores that curve's source value before any active filters. Previews make no saved-data or history changes. Applying recomputes the same plan on the server, records its actions and reasons, and rejects a draft if its processing revision is stale. Pending corrections are held in the browser until applied; refreshing discards the draft.

### Log statistics

The **Log tracks** view includes a **Min / max / average** toggle for GR (API), K (%), U (ppm) and Th (ppm). Dotted vertical guides mark each applied curve's full-log minimum/maximum, and a longer dashed guide marks its arithmetic average; values are printed below each track. These guides and labels are included in plot exports when enabled. Click the graph to inspect a depth.

Statistics refresh after applying corrections. The average is the arithmetic mean over available readings across the full log, without depth weighting; it is a constant reference line, not a depth-varying moving average. Missing and non-finite values are excluded, while numeric flagged readings and zero values are included. The data table's flagged-only filter does not change this full-log summary.

## Predictions

Lithology and P₂O₅ are **model estimates, not laboratory measurements**. The reference workbook trains a reusable model once; it is not exported with results.

The predictor is persisted in `.drillx/datasets/.models/active.json`, independently of acquisition records. It contains OLS coefficients, K/U/Th classifier scaling/centroids, numerical ranges, aggregate evaluation, provenance and a deterministic model version; no workbook rows, reference profiles or spreadsheet bytes. Existing saved acquisitions acquire a separate `predictions` result when their prediction view is opened. Their previous calibration/laboratory histories are preserved locally, without being copied into target exports.

Train or replace the active model from a reference workbook, from the repository root:

```sh
python3 -m Diagraphie.scripts.train_model /path/Forage_F1_Gamma_P2O5_20m.xlsx
python3 -m Diagraphie.server
```

Normal startup reuses the saved model. Only when none exists, it trains once from the bundled normalized F1 training example. A different uploaded target does not retrain or change the saved artifact. The same model version can therefore predict on S5, S10 and future acquisitions. A new model version or gamma correction makes old target results stale; the prediction page automatically recalculates against the current applied measurements. This records automated inference, **not** a geologist review or an applicability declaration.

The supplied F1 workbook has 400 simulated 5 cm intervals over 0–20 m. The deterministic default split uses 318 training / 80 reserved test / 2 buffer rows. P₂O₅ uses training-only ordinary least squares on gamma U. Lithology uses a nearest-centroid baseline on K/U/Th, standardized on training data only, with at least ten training rows and two classes with two examples each. Depth, P₂O₅ and test lithology labels are not classifier inputs. Overlapping sample support and matched-gamma replicates are purged from training. Test MAE/RMSE are P₂O₅ percentage points; R² may be negative or undefined. Synthetic scores, including perfect classification scores, do not validate a real site's lithology or grade. No LLM or external ML dependency is used.

API: `GET /api/trained-model`; `GET/POST /api/datasets/{id}/prediction` (POST requires the current prediction revision, processing revision and model ID); `GET /api/datasets/{id}/export/predictions?threshold=…`.

## Supported inputs

- **TFD:** the observed GO4/SGR40 layout in `S5_UP.tfd`. The reader follows linked record boundaries, reads timestamps without a fixed year, validates sizes and spectrum/count totals, and reads K/U/Th and GR calibration from the header. Unsupported configurations return an error instead of guessed values.
- **Measurement CSV:** `depth_m` plus at least one of `GR_API`, `K_pct`, `U_ppm`, `Th_ppm`. Optional columns include `sample`, `timestamp`, `K_pct_err`, `U_ppm_err`, `Th_ppm_err`, `chi2`, `speed_m_min`, `counts`, `live_s`, `dead_s`, `voltage_V`, and `current_mA`. The supplied `*_converted` and `*_candidate` column names are also supported. Missing curves are shown as gaps and flagged. `-999` and non-finite values are interpreted as missing. Duplicate sample IDs and invalid depths are rejected.
- **Spectrum CSV:** matching `sample`, `depth_m`, and consecutive `ch_0…` or `bin_0…` columns. Join uses sample ID **and** a depth tolerance of 0.0001 m; data from a different run is rejected. Measurement CSVs do not silently pick up bundled S5 spectra.

## Processing and exports

Every apply starts from the immutable source rows: numeric adjustments and value overrides → optional 7-reading Hampel filter (3 × 1.4826 × median absolute deviation) → optional centred moving average over the chosen physical depth interval → depth shift → QC flags. Explicit replacement cells retain their entered values through filtering. Missing acquisitions remain missing unless manually corrected. QC thresholds are user-selected review settings, not verified equipment limits. Negative readings and negative corrected depths are flagged. Original acquisition uncertainty is shown separately and is not re-estimated after processing.

Spectra are never smoothed, resampled, or altered. Spectrum CSV exports include both original and corrected depths. The ZIP contains corrected and original measurements, available raw/stabilized spectra, complete processing history, and the original input files. `XYZ` contains `X Y Z GR_API K_pct U_ppm Th_ppm`, with `Z = collar elevation − corrected depth` and missing values represented by `-999.25`. Confirm that convention with the receiving application. Coordinates use a consistent user-supplied reference system and the vertical-hole assumption.

## Additional example data

`source/examples/` contains a clearly labeled synthetic acquisition, **SYNTHETIC02 / UP**: 301 measurements over 15 m, matching raw and rebinned spectra, and deliberate mistakes for correction exercises. Upload the three CSVs together; the folder's README and manifest explain each issue and its generated reference value. A ZIP contains all the files. Regenerate them with `python3 scripts/generate_example.py`. These are interface test data, not real field measurements or calibrated spectra.

## Verified against the available data

The actual supplied CSVs refine some preliminary figures in `TASK2_implementation_spec.md`:

- **460 measurements**, from **22.9162521362 m to 0.0245468654 m** in acquisition order.
- **459 raw spectra**, each containing 512 uint16 channels. The first measurement has no raw spectrum, count/live-time reading or valid GR value.
- **460 stabilized spectra**, each containing 300 float32 bins; the TFD declares a 10 keV step starting at 0 keV.
- Every decoded scalar matches the supplied measurement CSV. Every available spectrum matches its reference CSV in its original binary numeric representation.

GR is derived as `counts / live_s × 0.599799`, using the file header calibration. The interface marks it as a candidate interpretation pending comparison with the acquisition software. Speed and power fields also remain candidate interpretations. Hole ID is inferred from the filename and must be confirmed by the operator.

## Validate

```sh
python3 -m unittest Diagraphie.tests.test_workflow Diagraphie.tests.test_correction_plan Diagraphie.tests.test_model_store \
  Diagraphie.tests.test_target_predictions Diagraphie.tests.test_phosphate Diagraphie.tests.test_lithology Diagraphie.tests.test_laboratory
node --check Diagraphie/static/app.js  # optional JavaScript syntax check
```

## Code layout

```text
server.py                 local HTTP API, persistence, export generation
drillx/parser.py          acquisition and CSV extraction
drillx/processing.py      corrections and QC
drillx/correction_plan.py validated correction drafts and previews
drillx/phosphate.py       regression, held-out evaluation and target estimation
drillx/lithology.py       nearest-centroid K/U/Th lithology classifier
drillx/laboratory.py      workbook/CSV reading used by model training
drillx/model_store.py     train once and persist compact reusable predictor
drillx/prediction.py      versioned prediction runs on new acquisitions
scripts/train_model.py    prepare or replace the trained predictor from the workbook
static/app.js             upload, correct and generate workflow
static/phosphate.js       Visualize: loads and recalculates predictions
static/target-tracks.js   Visualize: K/U/Th tracks, prediction switch and table
tests/                    data, workflow, prediction and export checks
source/                   supplied reference data (unchanged)
```

TFD support has been validated against one supplied acquisition and should be checked against additional logger exports before wider use.

# DrillX · first track

A local interface for **upload → extraction → visualization → correction → result generation**, built around the supplied spectral gamma acquisition. Python's standard library serves a plain HTML/CSS/JavaScript interface. No package installation, API key, or external service is required.

## First-step workflow

```mermaid
flowchart TD
    A["Upload a TFD or measurement CSV<br/>Optionally attach matching spectrum CSVs"]
    B["Extract and validate information<br/>Depth, measurements, spectra and metadata"]
    C["Visualize and review<br/>Log tracks, spectra, data table and quality flags"]
    D["Choose or enter corrections<br/>Preview, adjust the draft, then apply"]
    E["Generate and download results<br/>CSV, PNG, printable PDF, ZIP and processing history"]
    F["Export XYZ<br/>Provide collar X, Y and elevation"]

    A --> B --> C
    C -->|Optional corrections| D
    D -->|Updated data and saved revision| C
    C -->|Ready to export| E
    E -->|Spatial export| F
```

Original files, readings and spectrum values remain unchanged. Corrections create a separate processed dataset with a saved history, so you can compare the result with the original acquisition.

## Run

Requires Python 3.10 or newer and a modern browser.

```sh
cd /home/rraida/DrillX
python3 -m Diagraphie.server
```

Open **http://localhost:8000**. To choose another port, run `python3 -m Diagraphie.server --port 8001`. From inside `Diagraphie/`, `python3 server.py` also works. Paths below are relative to `Diagraphie/`.

## Use the workflow

The sidebar groups the platform's tasks into expandable sections. **Spectral gamma (Task 02)** contains the working **Upload**, **Review**, **Correct** and **Generate** sub-tabs, plus the interpretation section beginning with **Geological units** and **Laboratory inputs**. **Borehole optimization (Task 01)** and **Drilling data (Task 03)** show planned sub-tabs marked **Coming soon**; their controls are disabled and no functionality is implied. Expanding a task does not change the current acquisition or discard draft corrections.

On smaller screens, open platform navigation beside the page title. Breadcrumbs, a step indicator and acquisition summary cards provide context. **Workspace details** shows the current file, hole/run, format, revision, pending edits and source notes. Detailed methods and assumptions are documented below and included in exports.

1. Choose **Open sample dataset**, upload `source/S5_UP.tfd`, or upload the supplied measurement CSV. You can select the measurement CSV and both spectrum CSVs together. The upload limit is 50 MB per file.
2. Review the four measurement tracks, candidate phosphate column, original uncertainty bands, spectrum heat map, individual spectra, and paginated data table. Click a depth or table row, or move the depth slider, to inspect a measurement. Adjust the interpretation rule in Review, or filter the table to inspect quality flags.
3. Open **Correct**, choose a correction in the **Correction builder**, and enter its parameters or select a suggested value. Click **Add to preview**, review the graph and changed values, then **Apply draft** to save a revision. Edit or remove pending corrections before applying. Hole/run identifiers are under **Applied settings & acquisition**. **Reset to original readings** clears corrections while retaining the processing history.
4. Choose **Generate result**. Pending corrections are applied first. Download the result bundle, corrected CSV, original raw spectrum CSV, PNG log/heat map, processing JSON, or a printable PDF report through the browser print dialog. Supply collar X, Y and elevation to generate a vertical-hole XYZ file.

Applied changes are saved in `.drillx/datasets/` and restored on refresh and server restart. Pending form changes must be applied to persist. The original uploaded files are retained byte for byte. The app binds only to `127.0.0.1` and does not transmit data to an external service.

## Interpretation step 1: geological unit proposals

The interpretation section follows the four objectives in order: **1 Geological units**, **2 U–P₂O₅ relationship** (with Laboratory inputs), **3 Element ratios** and **4 U anomalies**. Steps 3 and 4 remain disabled/planned. Upload/Review/Correct/Generate are acquisition workflow actions, separate from these four interpretation objectives. Step 1 uses only the current applied K, U and Th curves and depth; no laboratory assay, borehole geometry, element ratio or phosphate assumption is used.

Open **Spectral gamma → Geological units**, then **Générer une proposition**. The screen contains only two panels: **Profils K · U · Th & unités proposées** and **Intervalles proposés**. The full-width graph shows three aligned K/U/Th depth tracks, dashed proposed boundaries and a fourth colored column of numbered units. Depth increases downwards. The interval table gives top/bottom depths, apparent measured-depth thickness, usable reading count and mean K/U/Th. The neutral labels **Unité 1**, **Unité 2**, etc. do not identify rock types. **Largeur de comparaison (m)** sets the total comparison width from 0.1 to 10 m (default 0.5 m); the adjacent hint explains the equal distance before and after each tested position. Generate/recalculate applies and saves the selected width while preserving the other detection settings. Pending width changes survive navigation between views and require recalculation before export. The graph identifies the width used for its saved results. The SVG and CSV download actions remain inside their respective panels.

The dependency-free prototype compares neighboring physical-depth windows (default total width 0.5 m), using a three-reading median filter for detection only and per-curve scaling by the 10th–90th percentile spread (falling back to the full spread when necessary). Values are first divided by their maximum to keep normalization finite. The filter is computed within each continuous block; it does not alter the displayed or saved gamma curves. At least three unique depths on each side and contrast in at least **two of K, U and Th** are required. The normalized contrast threshold defaults to 0.35; the API accepts values from 0.05 to 2. Strongest candidates are retained with the configured minimum automatic unit thickness (default 0.5 m), capped at 200 contacts. The contrast is a relative signal measure, not a probability or a confidence score.

Missing, non-finite or negative K/U/Th values interrupt analytical support. Zero values remain usable. All three curves must be available at a usable depth. Duplicate depths are represented by medians for detection. Gaps exceeding 1.5 times the median positive acquisition depth step split coverage. No boundaries or unit bands are generated across those gaps; isolated depths without interval extent are counted but not turned into units. QC-flagged readings are included by default with a visible notice; the saved exclusion setting can be configured through the API. Unit statistics use usable original readings from the applied dataset, not the median-filtered detector signal. Interior intervals include their top and exclude their bottom; the final interval of each continuous block includes the block's last reading. Coverage ends at observed depths without extrapolation.

The simplified interface keeps only the inline comparison-width control, without manual boundary adjustment or reviewer forms, and its boundary lines are read-only. Proposals still require geological assessment. Previously saved adjustments and reviews remain in the data and history; the API continues to support them. A recorded review is self-reported and does not independently certify geological correctness or rock names.

Every saved interpretation records the gamma processing revision. A new measurement correction makes the previous interpretation stale: its bands and interval rows are hidden, exports are disabled and the user must regenerate the proposal. Regeneration clears the previous review but preserves historical versions. Stale edits and simultaneous-session conflicts are rejected on the server. **Unités CSV** exports saved, current units with their review and source revisions. **Image SVG** exports the displayed plot with its status. ZIP bundles include the full geological interpretation history; a current unit CSV is included only when the proposal is not stale.

This is a reproducible first-pass radiometric segmentation, not a trained lithology classifier. Geological observations/core descriptions and appropriate calibration are needed to assess the proposed contacts. It follows the general idea of [sliding-window change detection](https://centre-borelli.github.io/ruptures-docs/user-guide/detection/window/), implemented here with explicit depth windows and joint-curve requirements, rather than calling the `ruptures` package. See the [EPA guidance on gamma logging and lithological interpretation](https://www.epa.gov/environmental-geophysics/natural-gamma-and-spectral-gamma-borehole-logging).

API: `GET/POST /api/datasets/{id}/units`; operations `detect`, `save`, `review`, with `expected_revision` and `expected_processing_revision`. `GET` is read-only. A review requires `reviewer`, with optional `note`. `GET /api/datasets/{id}/export/units` rejects stale/uncreated interpretations.

## Interpretation step 2: reusable predictions on new acquisitions

The reference workbook trains a reusable model **once**. It is not an acquisition to visualize or a file to export with results. Uploading S5/S10 or another TFD/measurement CSV opens **Lithologie & P₂O₅** with its gamma curves and automatic predictions from the saved model. There is no workbook import, per-hole refitting or reviewer form in this prediction screen. **Recalculer les prédictions** changes inference options without retraining. `?view=review` explicitly opens the general review workspace instead.

The predictor is persisted in `.drillx/datasets/.models/active.json`, independently of acquisition records. It contains OLS coefficients, K/U/Th classifier scaling/centroids, numerical ranges, aggregate evaluation, provenance and a deterministic model version; no workbook rows, reference profiles or spreadsheet bytes. Existing saved acquisitions acquire a separate `predictions` result when their prediction view is opened. Their previous calibration/laboratory histories are preserved locally, without being copied into target exports.

Train or replace the active model from a reference workbook, from the repository root:

```sh
python3 -m Diagraphie.scripts.train_model /path/Forage_F1_Gamma_P2O5_20m.xlsx
python3 -m Diagraphie.server
```

Normal startup reuses the saved model. Only when none exists, it trains once from the bundled normalized F1 training example. A different uploaded target does not retrain or change the saved artifact. The same model version can therefore predict on S5, S10 and future acquisitions. A new model version or gamma correction makes old target results stale; the prediction page automatically recalculates against the current applied measurements. This records automated inference, **not** a geologist review or an applicability declaration.

The supplied F1 workbook has 400 simulated 5 cm intervals over 0–20 m. The deterministic default split uses 318 training / 80 reserved test / 2 buffer rows. P₂O₅ uses training-only ordinary least squares on gamma U. Lithology uses a nearest-centroid baseline on K/U/Th, standardized on training data only, with at least ten training rows and two classes with two examples each. Depth, P₂O₅ and test lithology labels are not classifier inputs. Overlapping sample support and matched-gamma replicates are purged from training. Test MAE/RMSE are P₂O₅ percentage points; R² may be negative or undefined. Synthetic scores, including perfect classification scores, do not validate a real site's lithology or grade. No LLM or external ML dependency is used.

API: `GET /api/trained-model`; `GET/POST /api/datasets/{id}/prediction`. POST requires the current prediction revision, gamma processing revision and model ID. New uploads receive predictions automatically when a model is available. The former `/phosphate` fitting API remains a legacy training utility; it is not the normal prediction workflow. Training-row exports (`evaluation`, `sourceprofile`, paired-example download) are disabled. Model JSON and target result ZIPs contain compact predictor parameters and target predictions only; imported calibration files and reference rows are excluded.

## Laboratory results and corresponding gamma measurements

**Spectral gamma → Laboratory data** lets a geologist enter or import phosphate assays for the current gamma acquisition. It belongs to the diagraphy task and does not require coordinates, borehole trajectories, a collar table, or the separate borehole optimization task. The existing `hole_id` field acts as the log/acquisition identifier (for example S5 or S10); it is not a dependency on a borehole database.

1. Load a gamma acquisition, then open **Laboratory data** in the sidebar.
2. Enter a sample ID, the prefilled log ID, a point depth or interval in metres, a numeric **P₂O₅ percentage by mass (0–100)**, and its **Laboratory** or **Synthetic** origin. Zero is valid. Optionally record the laboratory, analytical method, report/certificate, ISO analysis date (`YYYY-MM-DD`), lithology and notes. Save, edit or remove a sample using the table controls.
3. Alternatively, select a UTF-8 CSV or `.xlsx` workbook, then **Preview import** and **Import samples**. The **Données** sheet and French headers of the supplied 400-interval workbook are recognized. Existing `Origine = Simulée` values remain synthetic even if the fallback origin is Laboratory. Existing log identifiers are always preserved: the F1 example does not automatically match S5/S10.
4. A file without a log ID can be explicitly assigned to the currently loaded acquisition by checking **This file belongs to the current log**. That choice only fills missing IDs. The CSV template includes the current log ID and a blank P₂O₅ cell, to be replaced with an actual result.
5. Review the paired U values and statuses. Mismatched log IDs, depth gaps, intervals outside the logged range, missing/invalid U and points beyond tolerance are marked for review. **Matched** means a numerical depth association, not geological validation or a calibrated phosphate prediction.

Matching settings explicitly select **original** or **applied** gamma depths (after a depth correction), a point tolerance from 0 to 1 m (default 0.025 m), and whether QC-flagged gamma readings are excluded (default on). A point uses the closest gamma reading without interpolation. For an interval, the paired U is the arithmetic mean of valid, nonnegative **applied** U readings at depths in `[from_m, to_m)`; the start is included and the end belongs to the next interval. This is an unweighted sample mean, not a physical support or tool-resolution model. A gap exceeding 1.5 times the median positive gamma sampling step, including uncovered interval edges, is marked for review. The depth support at log endpoints extends half the median step for range checks. Sampling every 5 cm does not establish 5 cm vertical resolution.

CSV columns: `log_id` (or legacy `hole_id`), `sample_id`, `kind` (`point` or `interval`), `from_m`, `to_m`, `P2O5_pct`, `origin` (`laboratory` or `synthetic`), plus optional `lab_name`, `method`, `reference`, `analysis_date`, `lithology`, `notes`. A point may use `depth_m` instead of `from_m`. Origins can be supplied in the file or explicitly selected as an import fallback. Common French headers and decimal commas in semicolon CSVs are supported. Values such as `<0.1` are rejected instead of silently treating censored assays as zero. Dates should be stored as ISO text in Excel. Workbook formulas are not evaluated; cached cell values, if available, are read. Files are limited to 10 MB, expanded Excel content to 30 MB and tables to 10,000 records. Duplicate sample IDs within one log reject the entire import; use **Edit** to update an existing sample.

Laboratory data have a separate revision and audit history. Previewing makes no saved changes. Confirmed imports retain the original file bytes and a SHA-256 fingerprint; edits and deletions are recorded. Gamma corrections leave the entered assays unchanged; depth matching is recomputed against the current applied gamma revision. Pending form input remains when switching workspace sections and is not saved by refreshing the page. The laboratory table can be searched, filtered and paginated. **Samples CSV** and **Matched data CSV** export assays and numerical associations; the result ZIP also includes laboratory records, pairings, audit history and original laboratory uploads.

This sample-entry view supplies inputs to the U–P₂O₅ model above. Entering samples alone does not train a model or turn synthetic calibration into validated estimates on S5/S10. Laboratory measurements on the corresponding physical samples and appropriate geological validation remain necessary for real prediction.

Laboratory API: `GET/POST /api/datasets/{id}/laboratory`, `POST /api/datasets/{id}/laboratory/import?filename=...` (preview by default; `commit=true&expected_revision=N` to save), and exports `assays`, `pairs`, `labtemplate`. The `origin` and `use_current_log=true` import options are explicit fallbacks. JSON changes use `operation: upsert|delete|settings` and the expected laboratory revision. Writes are serialized and stale revisions are rejected. Older saved acquisitions without laboratory records remain readable.

The **Log tracks** view includes a **Min / max / average** toggle for GR (API), K (%), U (ppm) and Th (ppm). Dotted vertical guides mark each applied curve's full-log minimum/maximum, and a longer dashed guide marks its arithmetic average; values are printed below each track. These guides and labels are included in plot exports when enabled. Click the graph to inspect a depth.

Statistics refresh after applying corrections. The average is the arithmetic mean over available readings across the full log, without depth weighting; it is a constant reference line, not a depth-varying moving average. Missing and non-finite values are excluded, while numeric flagged readings and zero values are included. The data table's flagged-only filter does not change this full-log summary.

## Review, Correct and the phosphate hypothesis

**Review** is the inspection workspace: depth tracks, spectra, QC flags, an extra **Phosphate?** track, and a list of candidate depth intervals. It contains interpretation controls; choose **Correct** in the sidebar to edit measurements. **Correct** provides a dynamic correction builder, a pending list, and an unsaved preview. Only controls relevant to the chosen method appear. Purple dashed curves show the preview alongside original and applied readings; an expandable table compares up to 100 changed values and the summary counts all changes. Review and exports use applied data. Switching workspaces preserves the draft. Choosing **Generate** applies queued corrections before opening the results.

Available corrections:

- **Enter a value:** supply a replacement for GR, K, U or Th. For a single reading, choose the median of up to six nearest valid original neighbors or interpolate between the nearest valid readings above and below, then edit the suggested value if needed. Suggestions are estimates that require operator review; interpolation does not extrapolate beyond the available depths.
- **Offset / multiplier:** enter an additive adjustment or factor for one reading, an original-depth interval (inclusive), or the full log. Manual replacements support these same scopes. A reason is required for numeric changes. Missing values are skipped by offsets and multipliers; replacements can fill them.
- **Smoothing / spike removal:** choose a preset or custom smoothing width in metres, or enable/disable the seven-reading Hampel filter. These operate on all curves across the full log.
- **Depth shift / quality thresholds:** choose a preset or enter the total shift from original depths; customize the Chi² and speed limits. Thresholds flag readings without excluding them from the measurement plots or statistics.

Pending numeric actions run in list order on original input values or existing overrides, before filters. Each global setting replaces its previous value. Explicit replacements stay exact through smoothing and spike removal; offsets and multipliers remain eligible for filtering. Removing an override restores that curve's source value before any active filters. Previews make no saved-data or history changes. Applying recomputes the same plan on the server, records its actions and reasons, and rejects a draft if its processing revision is stale. Pending corrections are held in the browser until applied; refreshing discards the draft.

The phosphate column is an **uncalibrated exploration hypothesis**, not a phosphate measurement or a probability. By default it marks contiguous intervals where **both GR and uranium** meet their within-log **80th percentile**, both exceed their respective medians, and the supported interval is at least **0.25 m** thick. The median condition prevents flat curves from being classified as peaks. Adjust the percentile and minimum thickness in Review. QC-flagged readings are excluded from this interpretation by default; this setting does not remove measurements from processing, visualization or exports.

Gold bands identify candidate intervals; pale gold shows short GR/U peaks; grey indicates unassessed readings. Blank areas are below the chosen rule and do not establish phosphate absence. Intervals split at missing/excluded readings and depth gaps larger than 1.5 times the median positive depth step. Their approximate boundaries use sample support capped at half that step, clipped to the measured depth range. Thickness is measured-depth support, not proven geological bed thickness.

Changing the screening rule saves its parameters separately from measurement corrections. Applying corrections recomputes the interpretation using the saved rule. Corrected measurement CSVs include `phosphate_screening`, `phosphate_interval` and `phosphate_reason`; interval CSVs list top/bottom depths, apparent thickness, peak signals, thresholds, exclusion settings and the applied revision. ZIPs contain those intervals, the assumptions and screening history. PNG/PDF plots include the hypothesis track and its unconfirmed status. No P2O5 percentage, grade, confidence score or lithology is inferred.

Gamma radiation can have several geological sources. An EPA-listed phosphate case study used core analyses and local correlations between P2O5 and uranium; those site-specific relationships are not calibrated for this dataset. Confirm candidates with core descriptions and phosphate assays before interpreting phosphate content. See [EPA: Natural Gamma and Spectral Gamma Borehole Logging](https://www.epa.gov/environmental-geophysics/natural-gamma-and-spectral-gamma-borehole-logging).

## Additional example data

`source/examples/` contains a clearly labeled synthetic acquisition, **SYNTHETIC02 / UP**: 301 measurements over 15 m, matching raw and rebinned spectra, and deliberate mistakes for correction exercises. Upload the three CSVs together; the folder's README and manifest explain each issue and its generated reference value. A ZIP contains all the files. Regenerate them with `python3 scripts/generate_example.py`. These are interface test data, not real field measurements or calibrated spectra.

## Supported inputs

- **TFD:** the observed GO4/SGR40 layout in `S5_UP.tfd`. The reader follows linked record boundaries, reads timestamps without a fixed year, validates sizes and spectrum/count totals, and reads K/U/Th and GR calibration from the header. Unsupported configurations return an error instead of guessed values.
- **Measurement CSV:** `depth_m` plus at least one of `GR_API`, `K_pct`, `U_ppm`, `Th_ppm`. Optional columns include `sample`, `timestamp`, `K_pct_err`, `U_ppm_err`, `Th_ppm_err`, `chi2`, `speed_m_min`, `counts`, `live_s`, `dead_s`, `voltage_V`, and `current_mA`. The supplied `*_converted` and `*_candidate` column names are also supported. Missing curves are shown as gaps and flagged. `-999` and non-finite values are interpreted as missing. Duplicate sample IDs and invalid depths are rejected.
- **Spectrum CSV:** matching `sample`, `depth_m`, and consecutive `ch_0…` or `bin_0…` columns. Join uses sample ID **and** a depth tolerance of 0.0001 m; data from a different run is rejected. Measurement CSVs do not silently pick up bundled S5 spectra.

## Processing and exports

Every apply starts from the immutable source rows: numeric adjustments and value overrides → optional 7-reading Hampel filter (3 × 1.4826 × median absolute deviation) → optional centred moving average over the chosen physical depth interval → depth shift → QC flags. Explicit replacement cells retain their entered values through filtering. Missing acquisitions remain missing unless manually corrected. QC thresholds are user-selected review settings, not verified equipment limits. Negative readings and negative corrected depths are flagged. Original acquisition uncertainty is shown separately and is not re-estimated after processing.

Spectra are never smoothed, resampled, or altered. Spectrum CSV exports include both original and corrected depths. The ZIP contains corrected and original measurements, available raw/stabilized spectra, complete processing history, and the original input files. `XYZ` contains `X Y Z GR_API K_pct U_ppm Th_ppm`, with `Z = collar elevation − corrected depth` and missing values represented by `-999.25`. Confirm that convention with the receiving application. Coordinates use a consistent user-supplied reference system and the vertical-hole assumption.

## Verified against the available data

The actual supplied CSVs refine some preliminary figures in `TASK2_implementation_spec.md`:

- **460 measurements**, from **22.9162521362 m to 0.0245468654 m** in acquisition order.
- **459 raw spectra**, each containing 512 uint16 channels. The first measurement has no raw spectrum, count/live-time reading or valid GR value.
- **460 stabilized spectra**, each containing 300 float32 bins; the TFD declares a 10 keV step starting at 0 keV.
- Every decoded scalar matches the supplied measurement CSV. Every available spectrum matches its reference CSV in its original binary numeric representation.

GR is derived as `counts / live_s × 0.599799`, using the file header calibration. The interface marks it as a candidate interpretation pending comparison with the acquisition software. Speed and power fields also remain candidate interpretations. Hole ID is inferred from the filename and must be confirmed by the operator.

## Validate

```sh
python3 -m unittest discover -s Diagraphie/tests -v
node --check static/app.js  # optional JavaScript syntax check if Node is available
```

The tests compare every measurement and spectrum with the supplied files, verify immutable source data and depth-based processing, reject invalid inputs, and exercise upload, draft validation, non-mutating previews, preview/apply equivalence, stale revisions, persistence, reset, CSV/XYZ/ZIP exports and original-file preservation through the HTTP API. The HTTP tests require localhost socket access.

## Code layout and current scope

```text
server.py               local HTTP API, persistence, export generation
drillx/parser.py         acquisition and CSV extraction
drillx/processing.py     corrections and QC
drillx/correction_plan.py validated correction drafts and previews
drillx/interpretation.py unconfirmed GR/U interval screening
drillx/laboratory.py     sample entry/import, provenance and gamma depth matching
drillx/units.py          joint K/U/Th boundary proposals, adjustment and review history
drillx/phosphate.py      regression, held-out evaluation and target estimation
drillx/model_store.py    train once and persist compact reusable predictor
drillx/prediction.py     versioned prediction runs on new acquisitions
drillx/layer_view.py     read-only unit summaries from current predictions
scripts/train_model.py  prepare or replace the trained predictor from the workbook
static/units.js         full-width geological-unit tracks and interval summary
static/phosphate.js     inference-only interface using the saved trained model
static/target-tracks.js six aligned gamma, geological units, P2O5 and candidate tracks
static/laboratory.js    laboratory input and review interface
static/                 responsive workflow interface and plots
tests/test_workflow.py   data and workflow checks
tests/test_laboratory.py laboratory matching, import, persistence and export checks
tests/test_units.py      contact detection, review, source revisions and export checks
tests/test_phosphate.py regression, origin separation, holdout tests and export checks
tests/test_lithology.py supervised classification and leakage checks
tests/test_model_store.py shared predictor, repeated uploads and training-data export exclusion
source/                 supplied reference data (unchanged)
```

This is the platform's first file-based track. Live acquisition/replay, multiple-run alignment, environmental corrections, spectrum stripping, LAS export, accounts, shared projects and production deployment are future work. TFD support has been validated against one supplied acquisition and should be checked against additional logger exports before wider use.

## Prediction display and exports

Open **http://localhost:8000/?view=phosphate**, or upload a new acquisition. The primary figure has six tracks on the target's applied depth axis: **K**, **U**, **Th**, **proposed geological units**, **estimated P₂O₅**, and **potentially phosphatic intervals**. F1 supplies fitted parameters; S5/S10 supply the input features. No depth join to F1 and no copying of reference lithologies or phosphate assays onto target depths occurs.

The graph shows full-width numbered **Geological units** blocks with their depth limits, alongside K/U/Th, estimated P₂O₅ and potentially phosphatic intervals. Lithology prediction bands and their display selector are removed from the graph and SVG exports. The table below retains the available per-class predictions and reading counts for each unit. Current saved boundaries (including adjusted/reviewed ones) are reused; otherwise the view computes a read-only preview using Geological units settings without overwriting its history. Presentation changes do not retrain the model, alter individual predictions or change the prediction CSV. Reopening the prediction screen refreshes changes from Geological units.

Missing, ambiguous or out-of-training-range K/U/Th leaves lithology **Indéterminée**. The optional extrapolation switch affects only P₂O₅, marked in orange; impossible estimates outside 0–100% remain blank. QC exclusions affect predictions without removing available gamma curves. No target accuracy score is invented without measured target reference results. Predictions from the simulated F1 model remain labeled **SIMULATION**.

The display threshold (initially 5% P₂O₅) selects potentially phosphatic supports, not an economic cutoff. Ordinary neighboring readings share midpoints; gaps larger than 1.5 times the median positive sampling increment leave uncovered half-step support, and excluded readings break intervals. Small sampling jitter does not create artificial gaps. Reported thickness is apparent measured-depth support, not proven bed thickness. Changing the threshold updates the plot, interval table and CSV; recalculating saves the options. Pending QC/extrapolation changes disable exports until applied.

**Prédictions sur le levé CSV** exports target K/U/Th, depth/support bounds, predicted lithology, P₂O₅, statuses, threshold, model/version and origin. **Six colonnes SVG** exports the visible target figure. ZIPs preserve the target's original acquisition, spectra and processing history, and include compact model information and current target predictions. They exclude the reference workbook, normalized training CSV, reference-row evaluation and training-source uploads. The model is retained across server restarts. Original gamma measurements, spectra, assays and step-1 boundary proposals are unchanged by prediction.

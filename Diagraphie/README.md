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

Open **Spectral gamma → Geological units**, then **Générer une proposition**. The screen shows three aligned K/U/Th depth tracks, dashed proposed boundaries and a fourth colored column of numbered units. Depth increases downwards. The interval table gives top/bottom depths, apparent measured-depth thickness, usable reading count and mean K/U/Th. The neutral labels **Unité 1**, **Unité 2**, etc. do not identify rock types.

The dependency-free prototype compares neighboring physical-depth windows (default total width 0.5 m), using a three-reading median filter for detection only and per-curve scaling by the 10th–90th percentile spread (falling back to the full spread when necessary). Values are first divided by their maximum to keep normalization finite. The filter is computed within each continuous block; it does not alter the displayed or saved gamma curves. At least three unique depths on each side and contrast in at least **two of K, U and Th** are required. The sensitivity selects a normalized contrast threshold: low 0.55, medium 0.35, high 0.20, or a custom 0.05–2. Strongest candidates are retained with the configured minimum automatic unit thickness (default 0.5 m), capped at 200 contacts. The contrast is a relative signal measure, not a probability or a confidence score.

Missing, non-finite or negative K/U/Th values interrupt analytical support. Zero values remain usable. All three curves must be available at a usable depth. Duplicate depths are represented by medians for detection. Gaps exceeding 1.5 times the median positive acquisition depth step split coverage. No boundaries or unit bands are generated across those gaps; isolated depths without interval extent are counted but not turned into units. QC-flagged readings are included by default with a visible notice and can be excluded explicitly. Unit statistics use usable original readings from the applied dataset, not the median-filtered detector signal. Interior intervals include their top and exclude their bottom; the final interval of each continuous block includes the block's last reading. Coverage ends at observed depths without extrapolation.

A geologist can edit a depth numerically, drag its handle, or add/remove boundaries. These actions form an unsaved draft and update the chart and interval table immediately. Manual boundaries can be thinner than the automatic minimum but must be distinct and inside a supported block. **Enregistrer les ajustements** saves an adjusted proposal. **Enregistrer comme revu** requires the reviewer's name and accepts notes/references. Its status records a self-reported human review of proposed radiometric boundaries; it does not independently certify geological correctness or rock names. Any subsequent adjustment clears the current review. Prior proposals, adjustments and reviews remain in the interpretation history.

Every saved interpretation records the gamma processing revision. A new measurement correction makes the previous interpretation stale: its bands are hidden, review/export is disabled and the user must regenerate the proposal. Regeneration clears the previous review but preserves historical versions. Stale edits and simultaneous-session conflicts are rejected on the server. **Unités CSV** exports saved, current units with their review and source revisions. **Image SVG** exports the displayed plot with its status (including an unsaved-draft label when relevant). ZIP bundles include the full geological interpretation history; a current unit CSV is included only when the proposal is not stale.

This is a reproducible first-pass radiometric segmentation, not a trained lithology classifier. Geological observations/core descriptions and appropriate calibration are needed to assess the proposed contacts. It follows the general idea of [sliding-window change detection](https://centre-borelli.github.io/ruptures-docs/user-guide/detection/window/), implemented here with explicit depth windows and joint-curve requirements, rather than calling the `ruptures` package. See the [EPA guidance on gamma logging and lithological interpretation](https://www.epa.gov/environmental-geophysics/natural-gamma-and-spectral-gamma-borehole-logging).

API: `GET/POST /api/datasets/{id}/units`; operations `detect`, `save`, `review`, with `expected_revision` and `expected_processing_revision`. `GET` is read-only. A review requires `reviewer`, with optional `note`. `GET /api/datasets/{id}/export/units` rejects stale/uncreated interpretations.

## Interpretation step 2: U–P₂O₅ relation

Open **Spectral gamma → U–P₂O₅ relationship**. **Laboratory inputs** is the supporting sample-entry view below it. This step fits an ordinary least-squares line `P₂O₅ (%) = a × U (ppm) + b`, evaluates it on reserved samples, records a geologist's pairing review, and optionally displays exploratory estimates along the current gamma log. It uses Python's standard library; no LLM, API key, or dependency installation is required.

Two sources are explicit:

- **File columns:** import CSV/Excel rows already pairing gamma U with sample P₂O₅. Required assay columns are those documented below, plus `gamma_U_ppm` (the supplied French `U (ppm)` header also works). Optional `gamma_depth_m` / `Centre (m)` must fall inside the sample interval. Before fitting, the user must confirm that U is a corresponding gamma reading, not a chemical uranium assay. Missing log IDs may be assigned to the active log only by explicit choice; existing IDs are preserved. The imported calibration can belong to F1 while the active acquisition is S5: it is a separate calibration source, not an automatic depth join between those logs.
- **Matched laboratory results:** use only the current Laboratory inputs rows whose depth association is `matched`. U comes from the active applied gamma readings, with the saved matching rules and quality exclusions. The lab revision and gamma processing revision are recorded. Editing laboratory data or correcting the gamma log makes this fitted model stale and requires refitting.

Choose one origin: **Laboratory** or **Synthetic**. They are never mixed. **Exemple simulé F1 · 400 intervalles** previews the paired values extracted from the supplied synthetic `Forage_F1_Gamma_P2O5_20m.xlsx`, with its F1 identifiers, 0–20 m coverage and 5 cm intervals retained. Confirming an import replaces the active calibration and clears the current fit, review and log estimates; prior models and original uploads remain in the history/bundle. Previewing writes nothing. The example only demonstrates the workflow and cannot validate S5/S10 predictions.

At least 20 usable pairs, with 10 training and 5 test pairs after exclusions, are required. On one log, reserve one of five consecutive depth blocks (default deepest 20% of distinct sample depths), with a configurable depth buffer (default 0.1 m). Same-depth replicates stay together; training samples overlapping the test interval or sharing the same matched gamma readings are removed from training. With multiple logs, reserve a complete selected log. This is one transparent holdout evaluation, not nested cross-validation or evidence that neighboring geological observations are independent. Changing or repeatedly selecting the test block can bias model selection; use a separate untouched dataset for final assessment.

Only training samples determine the line coefficients. Displayed test **MAE** and **RMSE** are in P₂O₅ percentage points, not relative-percent error. **R²** can be negative and is reported as undefined for constant test reference values. Training/test counts, removed-buffer count, individual predictions, residuals (`estimated − reference`) and split roles are preserved. The scatter plot distinguishes training, held-out test and buffer samples; its line spans the training U range. For the provided F1 example with default settings, the deterministic split is 318 training / 80 test / 2 buffer samples; these are simulated-data results, not field validation.

After inspecting the data and metrics, a reviewer must provide their name and confirm the sample/depth pairing and origin. Status **pairing_reviewed** records that human declaration; it never means a scientifically certified model. A new fit clears this review and all previous log estimates. Numerical fit quality and human pairing review are distinct. See the principles of [linear regression](https://scikit-learn.org/stable/modules/generated/sklearn.linear_model.LinearRegression.html) and [grouped evaluation](https://scikit-learn.org/stable/modules/cross_validation.html#cross-validation-iterators-for-grouped-data).

Applying a reviewed model requires a separate declaration that its calibration is applicable to the active log. Synthetic fits always remain labeled **SIMULATION**, including the exported rows and plots. This application is exploratory. By default, QC-flagged readings and values outside the training U range remain blank; extrapolations can be explicitly enabled and are marked separately. Negative, non-finite or >100% estimates remain blank with a reason rather than being silently clipped. U/P₂O₅ depth tracks show the result without modifying original gamma readings or laboratory values. After gamma corrections, existing log estimates are stale and must be recalculated; a file-column fit itself remains current because it is independent of the corrected log. Reapplying requires a fresh applicability declaration.

Export evaluation CSV, model/history JSON, log-estimate CSV and standalone SVG plots. Result ZIPs include current evaluation/estimates when available, calibration rows, historical models/reviews and exact original uploaded calibration files with SHA-256 fingerprints. Stale numerical exports are blocked. A poor score does not automatically prevent exploratory inspection, and a good synthetic score does not authorize real phosphate grading. Real deployment needs matched real assays, comparable gamma calibration and geological conditions, and independent validation.

API: `GET/POST /api/datasets/{id}/phosphate` (`fit`, `review`, `apply`); `POST /api/datasets/{id}/phosphate/import?filename=...` previews by default, with `commit=true`, expected model/processing revisions to save. JSON writes also include expected revisions; fitting matched lab data checks the laboratory revision. Exports: `model`, `evaluation`, `predictions`. `GET /api/phosphate-example` provides the clearly labeled paired F1 synthetic CSV. Calibration import is available only through the validated file-import route. Old acquisitions without a phosphate model remain readable.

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
drillx/phosphate.py      U–P₂O₅ regression, held-out evaluation and exploratory estimates
static/units.js         aligned geological-unit tracks and editable contacts
static/phosphate.js     calibration, regression plots, review and prediction interface
static/laboratory.js    laboratory input and review interface
static/                 responsive workflow interface and plots
tests/test_workflow.py   data and workflow checks
tests/test_laboratory.py laboratory matching, import, persistence and export checks
tests/test_units.py      contact detection, review, source revisions and export checks
tests/test_phosphate.py regression, origin separation, holdout tests and export checks
source/                 supplied reference data (unchanged)
```

This is the platform's first file-based track. Live acquisition/replay, multiple-run alignment, environmental corrections, spectrum stripping, LAS export, accounts, shared projects and production deployment are future work. TFD support has been validated against one supplied acquisition and should be checked against additional logger exports before wider use.

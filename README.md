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
python3 server.py
```

Open **http://localhost:8000**. To choose another port, run `python3 server.py --port 8001`.

## Use the workflow

The sidebar groups the platform's tasks into expandable sections. **Spectral gamma (Task 02)** contains the working **Upload**, **Review**, **Correct** and **Generate** sub-tabs. **Borehole optimization (Task 01)** and **Drilling data (Task 03)** show planned sub-tabs marked **Coming soon**; their controls are disabled and no functionality is implied. Expanding a task does not change the current acquisition or discard draft corrections.

On smaller screens, open platform navigation beside the page title. Breadcrumbs, a step indicator and acquisition summary cards provide context. **Workspace details** shows the current file, hole/run, format, revision, pending edits and source notes. Detailed methods and assumptions are documented below and included in exports.

1. Choose **Open sample dataset**, upload `source/S5_UP.tfd`, or upload the supplied measurement CSV. You can select the measurement CSV and both spectrum CSVs together. The upload limit is 50 MB per file.
2. Review the four measurement tracks, candidate phosphate column, original uncertainty bands, spectrum heat map, individual spectra, and paginated data table. Click a depth or table row, or move the depth slider, to inspect a measurement. Adjust the interpretation rule in Review, or filter the table to inspect quality flags.
3. Open **Correct**, choose a correction in the **Correction builder**, and enter its parameters or select a suggested value. Click **Add to preview**, review the graph and changed values, then **Apply draft** to save a revision. Edit or remove pending corrections before applying. Hole/run identifiers are under **Applied settings & acquisition**. **Reset to original readings** clears corrections while retaining the processing history.
4. Choose **Generate result**. Pending corrections are applied first. Download the result bundle, corrected CSV, original raw spectrum CSV, PNG log/heat map, processing JSON, or a printable PDF report through the browser print dialog. Supply collar X, Y and elevation to generate a vertical-hole XYZ file.

Applied changes are saved in `.drillx/datasets/` and restored on refresh and server restart. Pending form changes must be applied to persist. The original uploaded files are retained byte for byte. The app binds only to `127.0.0.1` and does not transmit data to an external service.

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
python3 -m unittest discover -s tests -v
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
static/                 responsive workflow interface and plots
tests/test_workflow.py   data and workflow checks
source/                 supplied reference data (unchanged)
```

This is the platform's first file-based track. Live acquisition/replay, multiple-run alignment, environmental corrections, spectrum stripping, LAS export, accounts, shared projects and production deployment are future work. TFD support has been validated against one supplied acquisition and should be checked against additional logger exports before wider use.

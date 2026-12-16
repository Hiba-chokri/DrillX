# DrillX · first track

A local interface for **upload → extraction → visualization → correction → result generation**, built around the supplied spectral gamma acquisition. Python's standard library serves a plain HTML/CSS/JavaScript interface. No package installation, API key, or external service is required.

## First-step workflow

```mermaid
flowchart TD
    A["Upload a TFD or measurement CSV<br/>Optionally attach matching spectrum CSVs"]
    B["Extract and validate information<br/>Depth, measurements, spectra and metadata"]
    C["Visualize and review<br/>Log tracks, spectra, data table and quality flags"]
    D["Enter and apply corrections<br/>Manual edits, smoothing, despiking and depth shift"]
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

1. Choose **Open sample dataset**, upload `source/S5_UP.tfd`, or upload the supplied measurement CSV. You can select the measurement CSV and both spectrum CSVs together. The upload limit is 50 MB per file.
2. Review the four depth tracks, original uncertainty bands, spectrum heat map, individual spectra, and paginated data table. Click a depth or table row, or move the depth slider, to inspect a measurement. Filter the table to inspect quality flags.
3. Confirm the hole/run identifiers. Change a reading with **Correct this measurement**, recording a reason. Optionally choose a depth shift, a smoothing window in metres, a Hampel spike filter, and quality thresholds. Click **Apply corrections**. The plots update and a revision is saved. **Reset to original readings** clears corrections while retaining the processing history.
4. Choose **Generate result**. Pending corrections are applied first. Download the result bundle, corrected CSV, original raw spectrum CSV, PNG log/heat map, processing JSON, or a printable PDF report through the browser print dialog. Supply collar X, Y and elevation to generate a vertical-hole XYZ file.

Applied changes are saved in `.drillx/datasets/` and restored on refresh and server restart. Pending form changes must be applied to persist. The original uploaded files are retained byte for byte. The app binds only to `127.0.0.1` and does not transmit data to an external service.

## Additional example data

`source/examples/` contains a clearly labeled synthetic acquisition, **SYNTHETIC02 / UP**: 301 measurements over 15 m, matching raw and rebinned spectra, and deliberate mistakes for correction exercises. Upload the three CSVs together; the folder's README and manifest explain each issue and its generated reference value. A ZIP contains all the files. Regenerate them with `python3 scripts/generate_example.py`. These are interface test data, not real field measurements or calibrated spectra.

## Supported inputs

- **TFD:** the observed GO4/SGR40 layout in `S5_UP.tfd`. The reader follows linked record boundaries, reads timestamps without a fixed year, validates sizes and spectrum/count totals, and reads K/U/Th and GR calibration from the header. Unsupported configurations return an error instead of guessed values.
- **Measurement CSV:** `depth_m` plus at least one of `GR_API`, `K_pct`, `U_ppm`, `Th_ppm`. Optional columns include `sample`, `timestamp`, `K_pct_err`, `U_ppm_err`, `Th_ppm_err`, `chi2`, `speed_m_min`, `counts`, `live_s`, `dead_s`, `voltage_V`, and `current_mA`. The supplied `*_converted` and `*_candidate` column names are also supported. Missing curves are shown as gaps and flagged. `-999` and non-finite values are interpreted as missing. Duplicate sample IDs and invalid depths are rejected.
- **Spectrum CSV:** matching `sample`, `depth_m`, and consecutive `ch_0…` or `bin_0…` columns. Join uses sample ID **and** a depth tolerance of 0.0001 m; data from a different run is rejected. Measurement CSVs do not silently pick up bundled S5 spectra.

## Processing and exports

Every apply starts from the immutable source rows: manual replacements → optional 7-reading Hampel filter (3 × 1.4826 × median absolute deviation) → optional centred moving average over the chosen physical depth interval → depth shift → QC flags. Missing acquisitions remain missing unless manually corrected. QC thresholds are user-selected review settings, not verified equipment limits. Negative readings and negative corrected depths are flagged. Original acquisition uncertainty is shown separately and is not re-estimated after processing.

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

The tests compare every measurement and spectrum with the supplied files, verify immutable source data and depth-based processing, reject invalid inputs, and exercise upload, correction, persistence, reset, CSV/XYZ/ZIP exports and original-file preservation through the HTTP API. The HTTP tests require localhost socket access.

## Code layout and current scope

```text
server.py               local HTTP API, persistence, export generation
drillx/parser.py         acquisition and CSV extraction
drillx/processing.py     corrections and QC
static/                 responsive workflow interface and plots
tests/test_workflow.py   data and workflow checks
source/                 supplied reference data (unchanged)
```

This is the platform's first file-based track. Live acquisition/replay, multiple-run alignment, environmental corrections, spectrum stripping, LAS export, accounts, shared projects and production deployment are future work. TFD support has been validated against one supplied acquisition and should be checked against additional logger exports before wider use.

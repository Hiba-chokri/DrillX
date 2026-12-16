# DrillX · first track

A local interface for **upload → extraction → visualization → correction → result generation**, built around the supplied spectral gamma acquisition. Python's standard library serves a plain HTML/CSS/JavaScript interface. No package installation, API key, or external service is required.

New to DrillX? Start with the [team guide](docs/README.md) or follow [one gamma reading from upload to export](docs/walkthrough.md).

## First-step workflow

```mermaid
flowchart TD
    A["Upload a TFD or measurement CSV<br/>Optionally attach matching spectrum CSVs"]
    B["Extract and validate information<br/>Depth, measurements, spectra and metadata"]
    C["Visualize and review<br/>Log tracks, spectra, data table and quality flags"]
    D["Enter and apply corrections<br/>Manual edits, approved spike replacements, smoothing and depth shift"]
    E["Generate and download results<br/>CSV, PNG, printable PDF, ZIP and processing history"]
    F["Export XYZ<br/>Provide collar X, Y and elevation"]

    A --> B --> C
    C -->|Optional corrections| D
    D -->|Updated data and saved revision| C
    C -->|Ready to export| E
    E -->|Spatial export| F
```

Original files, readings and spectrum values remain unchanged. Corrections create a separate processed dataset with a saved history, so you can compare the result with the original acquisition.

## Run with Docker (one command)

**Prerequisites:** macOS or Linux with Docker (Docker Desktop, or Docker Engine with the Compose plugin, so `docker compose version` works), `make`, and `python3` for the host-side health check. No other installation is needed.

```sh
cd DrillX
make up
```

`make up` builds the image, starts DrillX in the background, waits until `GET /api/health` returns `{"status": "ok"}` (up to 90 s), and prints **http://localhost:8000**. If startup fails it exits with an error and shows the recent logs.

| Command | What it does |
|---|---|
| `make help` | List the commands and the default URL |
| `make up` | Build, start, wait until healthy, print the URL |
| `make up PORT=8001` | Same, on another port (use the same `PORT=` with the other commands) |
| `make status` | Show the container state and health |
| `make logs` | Follow the recent app logs (Ctrl+C stops following, not the app) |
| `make restart` | Restart the app and wait until it is healthy again |
| `make down` | Stop and remove the container. **Your data is kept.** |
| `make test` | Run the full pytest suite in a disposable test container. Works before `make up`; returns pytest's exit code |
| `make check` | Validate the Compose file, run `make test`, then check the health of an **already running** app. It does not start the app: run `make up` first, otherwise the last step fails |

**Network:** inside the container the server listens on all interfaces (`--host 0.0.0.0`), but Compose publishes it only on your computer's loopback address (`127.0.0.1`). It is not reachable from other machines. The app has no login, so do not change this.

**Data:** datasets and testing-mode runs are stored in the Docker named volume `drillx_drillx-data` (mounted at `/app/.drillx`). They survive `make down`, `make restart` and rebuilds. This storage is separate from a native run's `.drillx/` folder: datasets created with `python3 server.py` do not appear in Docker and vice versa, and the Makefile never touches the native folder. The Makefile never deletes the volume. To remove Docker data deliberately, stop the app and run `docker volume rm drillx_drillx-data`.

**Images stay local.** They contain the supplied S5 field acquisition from `source/`. Do not push `drillx-app:local` or `drillx-test:local` to a registry.

**Troubleshooting**

- *"Docker is not running"*: start Docker Desktop (macOS) or the Docker service (Linux), then retry.
- *"port is already allocated"*: another program uses that port. Run `make up PORT=8001`.
- *Not healthy in time*: `make up` prints the last log lines. Use `make logs` for more, and `make status` for the health state.
- *Apple Silicon or Intel*: the official multi-architecture Python image is used, so no platform setting is needed.
- *Permission errors on files in the test container*: the image normalises file modes on copy. Rebuild with `make test` after pulling changes.

## Run natively (development)

Requires Python 3.10 or newer and a modern browser. No packages are needed to run the app.

```sh
cd DrillX
python3 server.py                  # http://localhost:8000, this computer only
python3 server.py --port 8001      # another port
```

`--host` defaults to `127.0.0.1` (this computer only). Only change it on a trusted network; the app has no login. Native data is stored in `.drillx/` inside the project folder.

## Use the workflow

1. Choose **Open sample dataset**, upload `source/S5_UP.tfd`, or upload the supplied measurement CSV. You can select the measurement CSV and both spectrum CSVs together. The upload limit is 50 MB per file.
2. Review the four depth tracks, original uncertainty bands, spectrum heat map, individual spectra, and paginated data table. Click a depth or table row, or move the depth slider, to inspect a measurement. Filter the table to inspect quality flags.
3. Confirm the hole/run identifiers. In **Correct**, take one warning or spike at a time: compare the original with the evidence, then keep the original, use the local median when it is allowed, or enter a value with a reason. **Would be saved** shows the exact number. Decisions wait under **Pending** and nothing is replaced without your choice. Optionally choose a depth shift, a smoothing window in metres and quality thresholds. For a CSV run, enter the logger's GR factor to enable the GR/count check. Click **Apply corrections**. The plots update and a revision is saved. **Reset to original readings** clears corrections while retaining the processing history.
4. Choose **Generate result**. Pending corrections are applied first. Download the result bundle, corrected CSV, original raw spectrum CSV, PNG log/heat map, processing JSON, or a printable PDF report through the browser print dialog. Supply collar X, Y and elevation to generate a vertical-hole XYZ file.

Applied changes are saved in `.drillx/datasets/` and restored on refresh and server restart. Pending form changes must be applied to persist. The original uploaded files are retained byte for byte. By default the app binds only to `127.0.0.1` (the Docker setup publishes on `127.0.0.1` only) and does not transmit data to an external service.

## Additional example data

`source/examples/` contains a clearly labeled synthetic acquisition, **SYNTHETIC02 / UP**: 301 measurements over 15 m, matching raw and rebinned spectra, and deliberate mistakes for correction exercises. Upload the three CSVs together; the folder's README and manifest explain each issue and its generated reference value. A ZIP contains all the files. Regenerate them with `python3 scripts/generate_example.py`. These are interface test data, not real field measurements or calibrated spectra.

## Supported inputs

- **TFD:** the observed GO4/SGR40 layout in `S5_UP.tfd`. The reader follows linked record boundaries, reads timestamps without a fixed year, validates sizes and spectrum/count totals, and reads K/U/Th and GR calibration from the header. Unsupported configurations return an error instead of guessed values.
- **Measurement CSV:** `depth_m` plus at least one of `GR_API`, `K_pct`, `U_ppm`, `Th_ppm`. Optional columns include `sample`, `timestamp`, `K_pct_err`, `U_ppm_err`, `Th_ppm_err`, `chi2`, `speed_m_min`, `counts`, `live_s`, `dead_s`, `voltage_V`, and `current_mA`. The supplied `*_converted` and `*_candidate` column names are also supported. The earlier S5 export headers (`GR_API_estimated`, `time`, `K_error_pct`, `U_error_ppm`, `Th_error_ppm`, `Chi2`, one-based `frame_id`) are also read; `GR_cps` is a count rate and is never treated as API. Blank, text, non-finite and `-999` (any spelling) values are reported separately with the original token. An optional `data_origin` column declares provenance (`synthetic`, `field`, …). Without it a CSV is labelled *origin not declared*; TFD files are field acquisitions. Duplicate sample IDs and invalid depths are rejected with the row and column.
- **Spectrum CSV:** matching `sample`, `depth_m`, and consecutive `ch_0…` or `bin_0…` columns. Join uses sample ID **and** the acquisition (original) depth within 0.0001 m, so files exported after a depth shift reimport correctly; data from a different run is rejected. Raw channels must be nonnegative whole counts. Attaching merges with spectra already stored: the whole file is validated first, a conflicting value is rejected with its row, and a failed attachment changes nothing. Measurement CSVs do not silently pick up bundled S5 spectra.

## Processing and exports

Validation runs on the original rows in acquisition order and keeps its warnings visible after corrections. Every apply starts from the immutable source rows: approved manual edits (final for their field) → approved spike replacements from the 7-reading Hampel preview (3 × 1.4826 × median absolute deviation; suggestions with zero local variation are review-only) → optional centred moving average over the chosen physical depth interval, which skips edited cells → depth shift. Missing acquisitions remain missing unless manually corrected. QC thresholds are user-selected review settings, not verified equipment limits. Negative readings and negative corrected depths are flagged. Original acquisition uncertainty is shown separately and is not re-estimated after processing.

Spectra are never smoothed, resampled, or altered. Spectrum CSV exports include both original and corrected depths. Measurement CSVs keep their original columns and append `original_depth_m`, original flags, per-curve status and `data_origin`. The ZIP contains corrected and original measurements, available raw/stabilized spectra, `changes.csv`, `validation_issues.csv`, complete processing history, and the original input files. `XYZ` contains `X Y Z GR_API K_pct U_ppm Th_ppm`, with `Z = collar elevation − corrected depth` and missing values represented by `-999.25`. Confirm that convention with the receiving application. Coordinates use a consistent user-supplied reference system and the vertical-hole assumption.

## Verified against the available data

The actual supplied CSVs refine some preliminary figures in `docs/spectral-gamma-specification.md`:

- **460 measurements**, from **22.9162521362 m to 0.0245468654 m** in acquisition order.
- **459 raw spectra**, each containing 512 uint16 channels. The first measurement has no raw spectrum, count/live-time reading or valid GR value.
- **460 stabilized spectra**, each containing 300 float32 bins; the TFD declares a 10 keV step starting at 0 keV.
- Every decoded scalar matches the supplied measurement CSV. Every available spectrum matches its reference CSV in its original binary numeric representation.

GR is derived as `counts / live_s × 0.599799`, using the file header calibration. The interface marks it as a candidate interpretation pending comparison with the acquisition software. Speed and power fields also remain candidate interpretations. Hole ID is inferred from the filename and must be confirmed by the operator.

## Validate

```sh
uv pip install --python .venv/bin/python -r requirements-dev.txt   # once (or: python -m pip install -r requirements-dev.txt); pytest only
.venv/bin/python -m pytest -q --tb=short
.venv/bin/python -m pytest "tests/integration/test_qc_cases.py::test_qc_case[13_depth_repeat]"   # one QC case
node --check static/js/app.js  # optional JavaScript syntax check if Node is available
```

The tests compare every measurement and spectrum with the supplied files, run the 27 QC folders and the six synthetic anomalies one by one, check spike preview and approval, spectrum attachment and +0.10 m reimport, data origin, replay and testing mode, and exercise the HTTP API with temporary storage. Fixtures live in `tests/fixtures/` with checksums. The HTTP tests require localhost socket access. A headless-browser walkthrough is not part of the pytest suite; it needs a local Chromium.

## Code layout and current scope

```text
server.py                  local HTTP API, persistence, testing-mode storage
drillx/readers/            TFD, measurement CSV and spectrum CSV readers
drillx/quality_control.py  validation of original rows
drillx/corrections.py      spike preview/approval, edits, smoothing, depth shift
drillx/exports.py          CSV, spectra, XYZ, changes, issues and ZIP exports
drillx/replay.py           recorded replay timeline
drillx/fault_injection.py  testing mode: seeded corruption and scoring
drillx/parser.py, processing.py   compatibility imports for older code
static/                    interface (index.html, js/, css/, images/)
tests/                     pytest suite (unit, integration, fixtures)
source/                    supplied reference data (unchanged)
docs/                      project and spectral gamma specifications
```

## Recorded replay and testing mode

**Recorded replay** plays a loaded file in acquisition order at its recorded time intervals (play, pause, restart, 1–20× speed). Unreadable or backwards timestamps are listed. It replays a file; it is not a live instrument connection.

**Testing mode** (sidebar) injects seeded errors into *copies* of the synthetic example or of the current uploaded CSV dataset, then validates the copy with the normal detector. Corruption follows the reader's column aliases, delimiter and ID mapping, so the S5 CSVs and the earlier frame_id export work. The report lists requested and injected events per type, caught/missed events, new warnings not linked to an injection, and precision/recall/F1. Existing warnings are excluded and the answer key is never given to the detector. Types that cannot be tested (for example a gamma spike without a known GR factor, or a spectrum change without an attached raw spectrum) are explained instead of scored; a trial with no injected events shows *not scored*. A duplicate-ID trial is reported as a file rejection, separately from row-level events. Runs are stored in `.drillx/test-runs/`, never with field datasets, and are labelled synthetic. TFD datasets must be exported to CSV first.

This is the platform's first file-based track. Live hardware acquisition, multiple-run alignment, environmental corrections, spectrum stripping, LAS export, accounts, shared projects and production deployment are future work. TFD support has been validated against one supplied acquisition and should be checked against additional logger exports before wider use.

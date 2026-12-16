# How the application works

The browser draws the plots and collects decisions. A local Python server reads the files, checks each run, applies corrections and writes exports. The application uses the Python standard library and plain HTML, CSS and JavaScript. Pytest is a development dependency.

## Follow one request

1. **Upload.** The browser sends one measurement file. `server.py` creates a dataset ID, stores the original and returns the first revision. Matching spectra can be attached to that ID.
2. **Inspect.** The same sample ID ties the selected depth to its table row and spectrum. Validation uses acquisition order. The local spike preview uses depth order.
3. **Review.** The preview returns suggestions. When the user applies changes, the server rebuilds the processed rows from the source with the submitted edits, approvals and settings. A new revision records the decision.
4. **Export.** The server writes the tables and history. The browser creates the PNG and opens the print dialog for a PDF. **Generate result** applies pending changes first, so review the settings before clicking it.

## Code map

| Location in the repository | Responsibility |
| --- | --- |
| `static/index.html`, `static/css/styles.css`, `static/js/app.js` | Screens, log tracks, spectrum heat map, selected sample, edit forms and downloads |
| `server.py` | Local HTTP routes, dataset IDs, persistence and testing-mode storage |
| `drillx/ingest.py` and `drillx/readers/` | File dispatch, TFD decoding, CSV aliases, sample IDs, calibration and spectrum attachment |
| `drillx/config.py` and `drillx/quality_control.py` | Review thresholds, input checks and issue explanations |
| `drillx/corrections.py` | Hampel preview, approvals, manual edits, smoothing, depth shift and change records |
| `drillx/replay.py` | Timeline reconstructed from the acquisition timestamps |
| `drillx/fault_injection.py` | Seeded error generation, separate answer key and scoring |
| `drillx/exports.py` | Measurement tables, spectra, issues, change records, history, XYZ and ZIP |
| `drillx/parser.py` and `drillx/processing.py` | Compatibility imports for older code |
| `tests/unit/`, `tests/integration/` and `tests/fixtures/` | Individual rules, end-to-end requests and reference data |

## Local API reference

Replace `{id}` with the dataset ID returned by the server. The dataset routes in the table start with `/api/datasets/{id}`.

| Method and path | Purpose |
| --- | --- |
| `GET /api/health` | Check whether the app responds. |
| `POST /api/sample` | Create a run using the packaged S5 field sample. |
| `POST /api/upload?filename=run.csv` | Send the measurement file bytes. An optional `gr_factor` query parameter supplies CSV calibration. |
| `GET /api/datasets/{id}` | Read the stored dataset. |
| `POST …/spectra?filename=raw.csv` | Attach matching spectrum CSV bytes. |
| `POST …/calibration` | Set a CSV factor in a JSON body using `gr_factor`. A TFD header supplies its own factor. |
| `POST …/preview` | Return suggestions for submitted options and edits without applying them. With `approvals`, also return the exact changes that applying would save and the approvals that no longer match. |
| `POST …/process` | Save a revision using `options`, `edits`, `approvals` and optional `metadata`. Send the complete desired edit list. |
| `GET …/replay` | Read the timeline, skipped frames and timing problems. |
| `GET …/export/{kind}` | Choose `csv`, `spectra`, `stabilized`, `issues`, `changes`, `json`, `zip` or `xyz`. |
| `GET /api/test-mode/types` and `POST /api/test-mode` | List available tests or run a trial with `source`, `types`, `rate` and `seed`. |

## Choose the right export

**For another geologist**, send a result ZIP when authorized. It includes original uploaded files under `source/`, original and processed tables, available spectra, original issues, current changes and a JSON history. This archive contains source data. Check sharing permissions before distributing it.

**For a presentation**, download the PNG or use **Printable report**. A plot cannot replace the underlying spectra. Uncertainty columns refer to the original acquisition.

**For a vertical hole**, enter collar X, Y and elevation in a consistent coordinate system in metres. The collar is the start of the hole. XYZ uses `Z = collar elevation − corrected depth`. For the fictional collar (1000, 2000, 500), the 9 m sample has Z = 491 m. The columns are X, Y, Z, GR, K, U and Th. Missing values use −999.25. Deviated holes require a trajectory calculation outside this exporter.

**For reimport**, keep `original_depth_m` in the corrected measurement CSV. It links a shifted reading back to the acquisition depth in the spectrum CSV. Confirm that both spectra still match after a shift.

## Run and troubleshoot

| If you want to… | Do this from the project folder |
| --- | --- |
| Run locally with Python | `python3 server.py`, then open [localhost:8000](http://localhost:8000). |
| Start Docker | Start Docker Desktop or the Docker service, then run `make up`. The host needs Compose, Make and Python 3. |
| Confirm readiness | `make status` and `make health`. Use `make logs` to investigate startup. |
| Use another port | `python3 server.py --port 8001` or `make up PORT=8001`. Keep that port on subsequent Make commands. |
| Run checks | `make config` validates Compose. `make test` runs pytest. `make check` also checks a running app, so start it first. |
| Stop or restart Docker | `make down` retains the volume. `make restart` restarts the service. |

A native run uses `.drillx/datasets/` and `.drillx/test-runs/`. A test run stores corrupted copies and `report.json` separately. Docker mounts its own named volume at `/app/.drillx`. If a run appears to be missing, check which start method you used. Keep the local server on loopback because it has no login. Docker images contain the supplied field acquisition and should stay local.

[Guide home](README.md) or [read about the other challenges](hackathon.md).

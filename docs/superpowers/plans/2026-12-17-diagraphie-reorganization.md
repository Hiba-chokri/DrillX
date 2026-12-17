# Diagraphie Reorganization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reduce the Spectral gamma part to Upload → Correct → Visualize → Generate, with a Lithology | P₂O₅ | Intervals switch in Visualize and all downloads in Generate.

**Architecture:** Delete the screening, geological-units and laboratory UI plus their HTTP routes; reuse the correction workspace as Correct and the prediction view (`phosphate.js` + `target-tracks.js`) as Visualize, replacing its units column with one switchable prediction column.

**Tech Stack:** Python 3 standard-library server (`Diagraphie/server.py`), plain HTML/CSS/ES modules in `Diagraphie/static/`, `unittest`.

**Spec:** `docs/superpowers/specs/2026-12-17-diagraphie-reorganization-design.md`

## Global Constraints

- Run tests from repo root: `python3 -m unittest Diagraphie.tests.<module>` (discover does not work: `tests` has no `__init__` import path for discover).
- No new dependencies. Keep existing French wording in the prediction view.
- `drillx/laboratory.py` and `drillx/phosphate.py` stay (training via `scripts/train_model.py` uses them).
- Predictions keep running automatically on upload (`server.create`).

## Review Focus

- Dataset saved before this change still has `interpretation` / `geological_units` keys → loading it, exporting ZIP and JSON must not crash (Task 1 test `test_legacy_dataset_bundle`).
- No trained model on the server → Visualize shows K/U/Th and a clear "modèle indisponible" message, switch disabled; Generate still offers non-prediction downloads (Task 1 test `test_bundle_without_model`).
- Corrections applied after prediction → Visualize recalculates (existing `stale` logic) before showing the switch; predictions CSV refused while stale (existing test in `test_model_store`, keep it).
- All readings unclassified for lithology → Lithology track all grey and table says "Aucune lithologie prédite" (Task 3 manual check).
- Threshold field emptied/invalid → Intervals view shows the existing validation message, other two views unaffected (Task 3 manual check).

---

### Task 1: Backend — remove screening, units, laboratory and calibration routes

**Files:**
- Delete: `Diagraphie/drillx/interpretation.py`, `Diagraphie/drillx/units.py`, `Diagraphie/drillx/layer_view.py`, `Diagraphie/tests/test_interpretation.py`, `Diagraphie/tests/test_units.py`, `Diagraphie/tests/test_layer_view.py`
- Modify: `Diagraphie/drillx/processing.py` (drop `refresh` import/call; `apply` returns `dataset`), `Diagraphie/drillx/prediction.py` (drop `layer_view`; `view()` no `layers` key), `Diagraphie/server.py`
- Modify tests: `Diagraphie/tests/test_workflow.py` (remove `/interpret` assertions), `Diagraphie/tests/test_laboratory.py` and `Diagraphie/tests/test_phosphate.py` (delete only test methods that call `/laboratory`, `/phosphate` HTTP routes; keep library tests), `Diagraphie/tests/test_model_store.py` (add tests below)

**Interfaces:**
- Produces: GET routes kept: `/api/health`, `/api/trained-model`, `/api/datasets/<id>`, `/api/datasets/<id>/prediction`, `/api/datasets/<id>/export/<kind>` with kind ∈ {`csv`,`predictions`,`model`,`xyz`,`spectra`,`stabilized`,`json`,`zip`}. POST kept: `/api/sample`, `/api/upload`, `/api/datasets/<id>/prediction`, `/api/datasets/<id>/{process,spectra,preview}` (drop `interpret` from that regex). Static map: `/`, `/app.js`, `/phosphate.js`, `/target-tracks.js`, `/styles.css`, `/favicon.svg`.
- `audit(dataset)` returns keys `metadata, options, edits, history` (+ `predictions` history if present), using `.get` so legacy datasets work.

- [ ] **Step 1: Write failing tests in `test_model_store.py`** (use the existing server fixture there)
  - `test_removed_routes`: GET `/api/datasets/<id>/units`, `/laboratory`, `/phosphate` and POST `/interpret` each return status 404 or 400; GET `/units.js`, `/laboratory.js`, `/calibration-tracks.js` return 404.
  - `test_bundle_contents`: ZIP of an uploaded sample contains `corrected_measurements.csv`, `phosphate_estimates.csv`, `prediction_model.json`, and none of `candidate_phosphate_intervals.csv`, `geological_units.csv`, `laboratory_assays.csv`, `INTERPRETATION.txt`.
  - `test_legacy_dataset_bundle`: add `interpretation` and `geological_units` dicts to a saved dataset JSON, then GET `/export/zip` and `/export/json` → 200.
  - `test_bundle_without_model`: with `server.active_model` patched to return `None`, upload + `/export/zip` → 200 and no `phosphate_estimates.csv`.
- [ ] **Step 2: Run** `python3 -m unittest Diagraphie.tests.test_model_store` → the new tests FAIL.
- [ ] **Step 3: Implement** the deletions/modifications listed above in `server.py`: remove `intervals_csv`, units/lab/phosphate/interpret branches, `units`/`laboratory` imports and lab file copying in `bundle`, `INTERPRETATION.txt`, and the removed static paths.
- [ ] **Step 4: Run** all remaining modules: `python3 -m unittest Diagraphie.tests.test_workflow Diagraphie.tests.test_correction_plan Diagraphie.tests.test_model_store Diagraphie.tests.test_target_predictions Diagraphie.tests.test_phosphate Diagraphie.tests.test_lithology Diagraphie.tests.test_laboratory` → OK.
- [ ] **Step 5: Commit** `Remove screening, units and laboratory routes from Diagraphie`.

### Task 2: Front end — four-step sidebar, Correct view, delete extra views

**Files:**
- Delete: `Diagraphie/static/units.js`, `Diagraphie/static/laboratory.js`, `Diagraphie/static/calibration-tracks.js`
- Modify: `Diagraphie/static/index.html`, `Diagraphie/static/app.js`, `Diagraphie/static/styles.css` (remove rules only used by deleted markup)
- Test: `Diagraphie/tests/test_workflow.py`

**Interfaces:**
- Produces: step ids `upload`, `correct`, `visualize`, `export` (`data-step` values). `switchStep('visualize')` calls `openPhosphate()`. After upload, app opens `correct`.
- Sidebar: only the Spectral gamma module; buttons `01 Upload`, `02 Correct`, `03 Visualize`, `04 Generate`. Stage indicator `Step N of 4`.
- `#phosphate-view` keeps its id (renamed in the title only) to limit churn.

- [ ] **Step 1: Write failing test** `test_index_has_four_steps` in `test_workflow.py`: GET `/` and assert the `data-step="` values found by regex are exactly `['upload','correct','visualize','export']`, and none of `units-view`, `lab-view`, `interpretation-form`, `Coming soon`, `Planned` appear.
- [ ] **Step 2: Run** `python3 -m unittest Diagraphie.tests.test_workflow` → FAIL.
- [ ] **Step 3: Edit `index.html`**: remove other modules, interpretation entries, `#units-view`, `#lab-view`, the screening card (`.interpretation-card`), the "Phosphate hypothesis" table column, the trained-model `<details>` and the prediction view's own export buttons and layer table; rename the `review` step to nothing (deleted) and `phosphate` step to `visualize`.
- [ ] **Step 4: Edit `app.js`**: drop units/lab imports and calls; remove `renderInterpretation`, `updateInterpretation`, screening band in `svgTracks`, screening column in `renderTable`, screening lines in `summaryPairs`, `pngExport`, `preparePrint`, `showWorkspaceInfo`; `initialStep` logic removed; `data-step-only="correct"` elements always shown in workspace (Correct is the only workspace mode). Titles: `{upload:'Upload',correct:'Correct',visualize:'Visualize',export:'Generate'}`.
- [ ] **Step 5: Run** test → PASS; start server, open http://localhost:8000, open sample: no console errors, four steps navigate.
- [ ] **Step 6: Commit** `Reduce Diagraphie UI to Upload, Correct, Visualize, Generate`.

### Task 3: Visualize — Lithology | P₂O₅ | Intervals switch

**Files:**
- Modify: `Diagraphie/static/target-tracks.js`, `Diagraphie/static/phosphate.js`, `Diagraphie/static/index.html`, `Diagraphie/static/styles.css`

**Interfaces:**
- Consumes: `/api/datasets/<id>/prediction` → `application.rows[]` with `depth_m, from_m, to_m, K_pct, U_ppm, Th_ppm, predicted_lithology, lithology_status, estimated_P2O5_pct, status`; `trained_model.lithology_model.classes`.
- Produces: `targetTracksSVG()` draws 4 columns: K, U, Th, then the selected prediction. Exported `setPredictionView(view: 'lithology'|'p2o5'|'intervals')`; module state `view` defaults to `'lithology'`.

- [ ] **Step 1: Markup**: inside `#phosphate-application-section`, add `<div class="segmented" role="tablist" id="prediction-switch">` with three buttons `data-prediction="lithology|p2o5|intervals"` (labels `Lithologie`, `P₂O₅`, `Intervalles`), `aria-selected`; replace the two tables with one `<table id="prediction-table">` (thead + tbody filled by JS).
- [ ] **Step 2: Track drawing** in `targetTracksSVG`: `tw=(R-L)/4`; column 4 by view — lithology: `bands(points, r=>r.lithology_status==='predicted'?r.predicted_lithology:null)` coloured with `palette[classes.indexOf(name)]`, grey `#e6e9e3` for null; p2o5: existing `curve('estimated_P2O5_pct',3,'#9672aa')` with threshold line and extrapolation dots; intervals: existing candidate band drawing. Header label and footer legend follow the view. Remove all `layers`/units code.
- [ ] **Step 3: Table** by view — lithology: columns Lithologie, Début (m), Fin (m), Épaisseur (m), Mesures, rows from non-null lithology bands, empty text `Aucune lithologie prédite.`; p2o5: two columns Statut / Mesures from `application.counts` with the existing `pReasons` labels plus `estimated`, `extrapolation`; intervals: existing interval columns. Threshold input shown only for p2o5 and intervals.
- [ ] **Step 4: Wire** switch clicks → `setPredictionView` → `render()`; disable switch while `application.preview` or no model.
- [ ] **Step 5: Manual check** with the sample S5: each of the three buttons changes the 4th column and the table; set threshold to empty → intervals view shows validation message; Correct → apply a correction → Visualize recalculates.
- [ ] **Step 6: Commit** `Add prediction switch to Visualize`.

### Task 4: Generate — single download hub, README

**Files:**
- Modify: `Diagraphie/static/index.html` (`#export-view`), `Diagraphie/static/app.js` (export handlers), `Diagraphie/static/phosphate.js` (export SVG helper), `Diagraphie/README.md`

**Interfaces:**
- Consumes: `targetTracksSVG()` and the current view from Task 3; export kinds from Task 1.
- Produces: export buttons `data-export` ∈ {`csv`,`predictions`,`svg`,`png`,`pdf`,`spectra`,`json`} plus ZIP and XYZ form. `predictions` hits `/export/predictions?threshold=<current>`; `svg` downloads `<hole>_predictions_<view>.svg`. Prediction buttons disabled with a short note while predictions are missing or stale.

- [ ] **Step 1: Edit markup/handlers** as above; remove the `intervals` export button.
- [ ] **Step 2: README**: replace the workflow diagram with Upload → Correct → Visualize (Lithologie / P₂O₅ / Intervalles) → Generate; remove units/laboratory/screening sections.
- [ ] **Step 3: Run** all test modules from Task 1 Step 4 plus `test_workflow` → OK. Manual: each Generate button downloads a non-empty file.
- [ ] **Step 4: Commit** `Make Generate the single download place`.

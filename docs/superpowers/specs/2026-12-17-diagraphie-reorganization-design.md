# Diagraphie reorganization — short design

## Intent
Make the Spectral gamma part a single straight path: **Upload → Correct → Visualize → Generate**.
Remove repeated features and extra tabs so a geologist never hunts for where something lives.

## Goals
- Sidebar shows only the Spectral gamma task with four steps: 01 Upload, 02 Correct, 03 Visualize, 04 Generate.
- **Correct**: the existing correction workspace (log tracks / spectrum / data table tabs, correction builder, apply/reset).
- **Visualize**: K, U, Th tracks from the uploaded (applied) data plus **one prediction track**, chosen with a
  three-way switch **Lithology | P₂O₅ | Intervals**. The table under the plot follows the switch.
  Prediction options (P₂O₅ threshold, exclude flagged, allow extrapolation, recalculate) stay. The model card becomes a short line.
- **Generate**: the only place with downloads: result ZIP, corrected CSV, predictions CSV, plot image (PNG), printable report,
  raw spectra, processing history, Visualize plot SVG, XYZ.

## Non-goals
- No change to the prediction model, training script, parser or correction maths.
- Geological units are removed for now ("for now": may return later).

## Removed
- Sidebar: Review, Geological units, Lithologie & P₂O₅ entry, Laboratory inputs, two "Planned" items, the three "Coming soon" tasks.
- Phosphate-hypothesis screening (GR+U peaks): card, table column, chart band, exports — duplicates the model Intervals.
- Scattered download buttons in prediction/units views (moved to Generate).
- Front-end files `units.js`, `laboratory.js`, `calibration-tracks.js`; back-end `units.py`, `layer_view.py`, `interpretation.py`,
  and the HTTP routes for units, laboratory, per-dataset phosphate calibration and screening; their tests.
- `laboratory.py` and `phosphate.py` stay as libraries (training reads the reference workbook through them).

## Approaches
1. **Reuse and trim the existing views** (chosen): Correct = current workspace in correct mode; Visualize = current prediction view
   with the units column replaced by the switchable prediction column. Smallest change, keeps tested behaviour.
2. Rebuild the page from scratch: cleaner but rewrites working correction code for no user-visible gain.
3. Keep tabs but hide them with CSS: fast but leaves the duplicate code and exports in place, which is what the user wants gone.

## Left to the builder
- Lithology track: contiguous bands of `predicted_lithology` coloured by class, grey for unclassified; its table lists bands
  (class, top, bottom, thickness, readings). P₂O₅ table: summary of estimated / extrapolated / not estimated counts with reasons.
  Intervals table: current potential-phosphate intervals table.
- Exact wording, keeping the French already used in the prediction view.

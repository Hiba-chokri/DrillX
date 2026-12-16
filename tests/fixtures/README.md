# Test fixtures

All files are copies. Tests never modify them, and `SHA256SUMS` guards against accidental edits.

- `qc_cases/` comes from `DrillX-QC-tests.zip` (review of revision 1246d8a). It has `00_control` plus 26 single-issue folders built from samples 0–12 of the synthetic example. The folder includes `test-results.csv` (old observed and desired behaviour), `six-existing-errors.csv` and `README.txt`. All values are synthetic.
- `legacy/S5_UP_measurements.csv` is the earlier standalone S5 export. It uses one-based `frame_id` values and `GR_API_estimated` and other legacy headers, and it is used to test column aliases.
- `legacy/S5-filter-review.csv` holds the 219 cells changed by the old automatic Hampel filter. Each one is a review candidate, not a confirmed error.

To verify the files: `cd tests/fixtures && shasum -a 256 -c SHA256SUMS`

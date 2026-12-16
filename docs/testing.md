# Test the detector with known mistakes

Imagine giving someone a spreadsheet with six cells secretly changed to text. You keep a list of the changed cells. After they check the sheet, compare their report with your list. **Testing mode** does this automatically on copies, using the same readers and quality checks as a regular upload.

## A trial you can repeat

1. Open **Testing mode** and choose **Synthetic example (SYNTHETIC02 / UP)**.
2. Choose **Clear all**, then select only **Replace a curve reading with text**.
3. Set **Corruption rate** to `0.02` and **Random seed** to `42`. The rate requests about 2% of the rows. The seed makes the selection repeatable for the same files and settings.
4. Choose **Run test**. The answer stands at the top: how many planted errors DrillX caught. Below it, each score shows the numbers it was made of. Open an event to see what was planted and what the detector said. Changing any setting clears the report, so a score always belongs to the settings you see.

With the included training CSVs, this trial requested six changes and injected all six. DrillX caught six, missed zero and raised zero unrelated new flags. The six warnings already present in the calibrated example were excluded. Precision, recall and F1 were each 100% **for this one test**. This tells us how the detector handles this controlled error, not how often a field instrument makes mistakes.

## What can we change on a copy?

| Error types | What the test checks |
| --- | --- |
| Missing cell, text value, negative concentration | Does the report locate the right row and curve? |
| GR multiplied by four, fractional detector counts, raw channel total changed | Does the check use counts, calibration or spectra where available? |
| Reversed time, repeated depth, frozen curve | Does the validator notice changes across several samples? |
| Missing curve column | Does the run show a missing-column notice? |
| Duplicate sample ID | Does the reader reject an ambiguous file? Test this separately. |

Those are the 11 options. To test a personal dataset, choose **Current uploaded CSV dataset**. The test starts with copies of the original uploaded CSVs. For TFD, first export and re-upload the measurement and spectrum CSVs. Supply the correct factor for a GR trial. A spectrum trial needs a raw spectrum.

Some requested changes cannot be made or assessed. For example, deleting an entire column can erase an earlier change in that column. Check how many events were actually injected. A trial with no scored events or a rejected file cannot support a detection score. The app says **Not scored**, which is different from 0%, and lists the reason.

## Understand the score

- **Recall** asks how many planted errors the detector found. Divide caught by caught plus missed.
- **Precision** asks how many counted alerts match planted errors. DrillX divides caught events by caught plus additional new flags. An additional flag may still be worth investigating.
- **F1** combines both scores. Calculate `2 × precision × recall ÷ (precision + recall)` when the denominator is positive.

For example, if the detector catches eight of ten planted errors and raises one extra flag, recall is 8/10 or 80%, precision is 8/9 or 88.9%, and F1 is about 84.2%. A second run with the same seed checks reproducibility. Change the seed and error mix to exercise other rows and edge cases.

## What the automated tests cover

The repository contains a clean control and 26 separate [quality scenarios](../tests/fixtures/qc_cases/), six fixed synthetic anomalies, and tests for the S5 data, spectrum alignment, manual edits, HTTP routes, replay, fault injection, packaging and startup. The test files include older exports so changes to column handling can be checked. Browser interactions also deserve a manual pass through the [demo](walkthrough.md).

From the project root, use `make test` with Docker. For native testing on macOS or Linux, use the following commands in a development environment. Skip environment creation if you already have one.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q --tb=short
```

Run a single named case with this command.

```sh
.venv/bin/python -m pytest -q 'tests/integration/test_qc_cases.py::test_qc_case[13_depth_repeat]'
```

The native suite passed **328 tests on 16 December 2026**. HTTP tests need permission to bind a local port. Test counts describe software checks. They do not measure geological accuracy.

[Guide home](README.md) or [see the software architecture](engineering.md).

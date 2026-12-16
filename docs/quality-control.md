# How DrillX decides what to flag

**Validation asks whether the data make sense. Correction asks what evidence supports changing a value.** The first step produces a report. The second requires a decision by the person reviewing the run. The app uses explicit rules and local statistics. You can explain every flag without training a machine learning model.

## What happens to bad data?

| Input problem | Example | What happens |
| --- | --- | --- |
| Cannot identify or locate a measurement | Reused sample ID, unreadable depth, no usable curve header | The upload fails. Correct the file structure or the ID mapping and try again. |
| Missing curve | No `Th_ppm` column | A single notice marks the whole curve as unavailable. |
| Missing or unreadable cell | Blank, `-999.00`, `abc`, `NaN` or `Inf` | The report distinguishes the causes. A missing curve reading stays a gap. |
| Questionable value | Negative K or negative reported uncertainty | Retain the original and ask for review. |
| Invalid detector input | Counts of 3.5 or −1, zero or negative live time, negative dead time | Flag the invalid input. A rate needs valid counts and positive live time. |
| Sequence problem | Depth repeats, changes direction or time runs backward | Keep the samples and inspect the acquisition sequence. |
| Incomplete detector packet | A row lacks counts or timing recorded on other rows | Flag a missing packet. Preserve the gap and the other readings. |
| Raw channel total differs | 478 counts in the spectrum and 479 in the packet | Flag the disagreement. Verify the source packets and their alignment. |
| Invalid spectrum attachment | Fractional raw channel, conflicting spectrum or wrong depth | Reject the attachment and keep the existing data. |

The configured CSV missing code is numeric `-999`, including equivalent spellings. The XYZ exporter uses `-999.25` for missing fields. Convert null markers explicitly when moving between formats. Zero can be a real measurement.

## Six exercises with known answers

The [synthetic manifest](../source/examples/SYNTHETIC02_UP_manifest.json) records what the generator changed. These exercises show why one automatic fix would be misleading.

| Sample and depth | Issue | Recommended exercise |
| --- | --- | --- |
| 60 at 12 m | K is −0.4% | Check the manifest, then practice a manual correction to 2.452776% with a reason. |
| 100 at 10 m | U is blank | Turn on 0.25 m smoothing. Verify that U stays blank here. |
| 120 at 9 m | GR was multiplied by four | Compare the count calculation and the local median in the [walkthrough](walkthrough.md). |
| 180 at 6 m | Chi-squared is 9 | Inspect the fit warning against the default limit of 5. |
| 210 at 4.5 m | Speed is 8 m/min | Compare its magnitude with the default limit of 5 m/min. |
| 240 at 3 m | Missing packet and GR | Keep the sample and verify that the raw spectrum remains missing after export. |

The manual editor handles GR, K, U and Th. For diagnostic or packet errors, check the acquisition source. The speed and fit limits are editable review settings. Seven identical nonzero readings while another curve varies also trigger review by default. A stable layer could produce a flat curve.

## Three calculations with different purposes

### Check the detector

`expected GR = counts ÷ live seconds × run factor`

Flag a mismatch if the absolute difference exceeds the larger of 0.05 API and 0.5% of the absolute expected GR. With no known CSV factor the check is skipped. With no valid counts or live time, that row cannot support the calculation. A raw spectrum also permits an independent check of the count total.

### Identify an isolated spike

The **Hampel method** looks at a reading and up to three neighbours on each side in depth order. It ignores gaps and needs at least three usable values. Sorting these values and taking the middle gives the median. The median distance from that middle value is the median absolute deviation, or MAD.

For sample 120 the seven GR values, sorted and rounded to two decimals, are **175.99, 178.30, 178.58, 178.63, 179.74, 196.21, 779.79**. The middle is 178.63 API. The MAD is about 1.11 API. The preview threshold is `max(3 × 1.4826 × MAD, 0.000000000001)`, about 4.93 API here. The observed deviation of about 601.16 API easily exceeds it.

The median is a local estimate. A peak can be genuine. **Correct** asks for a choice on each replacement. If a later edit moves the median you chose, that choice is withdrawn and you are told. A zero MAD or a proposal that would turn a positive value into zero allows review only. If an independent source supports a specific value, enter that value manually with a reason.

### Smooth a curve or shift its depth

A 0.25 m smoothing window averages available values within 0.125 m on each side. This can reduce small fluctuations and blur thin layers. Compare the result with the original before exporting. A +0.10 m shift moves a reading at 9.00 m to 9.10 m and preserves the acquisition depth for spectrum matching.

## Order of operations

Each revision starts with a fresh copy of the source. Manual edits come first and stay fixed at the edited cells. Approved spike replacements come next. Smoothing can change those replacements and leaves gaps empty. Finally, the depth shift moves the plotted positions. Validation still describes the original input.

A curve status of `approved` means a manual edit. `corrected` marks an approved spike or smoothing change. Other statuses include `invalid`, `missing`, `suspicious` and `ok`. Check the issue list too, since a timing warning can apply to a row without changing any curve.

[Guide home](README.md) or [test the detector](testing.md).

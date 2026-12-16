# Read the files and plots

A **borehole** is a hole drilled into the ground. A **run** is one trip by the probe. A **sample** is a measurement taken at a particular depth and time. A **log** plots those measurements against depth. A **spectrum** shows how the detector signal is distributed across many channels at one sample.

## Two datasets for two jobs

| Feature | S5 field acquisition | SYNTHETIC02 training run |
| --- | --- | --- |
| How to open | **Open sample dataset** or `source/S5_UP.tfd` | Upload the three CSVs in `source/examples/` |
| Purpose | Check compatibility with the supplied Mount Sopris QL40-SGR-2G recording | Practice spotting and fixing known errors |
| Samples in acquisition order | 460, about 22.916 m to 0.025 m | 301, from 15 m to 0 m in 0.05 m steps |
| Raw detector spectra | 459 spectra of 512 channels | 300 spectra of 512 channels |
| Second spectrum | 460 stabilized spectra of 300 bins | 301 simulated spectra of 256 bins |
| Gap to look for | The first sample lacks a raw packet and usable GR | Sample 240 lacks a raw packet and GR |

**UP** means the probe is moving toward the surface. Depth usually decreases as time passes. The plot places shallow depths at the top. The recorded order still matters for detecting changes of direction and timing problems.

The TFD reader handles the observed S5 binary layout. It follows record boundaries, reads the calibration from the header and preserves the two spectrum types. The project compares decoded values with supplied reference CSVs. Check new logger configurations independently. The GR, speed and power interpretations still need confirmation against the acquisition software.

## What a row tells you

| Field | Meaning | How to use it |
| --- | --- | --- |
| `sample`, `depth_m`, `timestamp` | Sample ID, depth in metres and acquisition time | Find the same measurement across files and replay the run. |
| `GR_API` | Total gamma reading on the API scale | Look for changes and check against detector counts if calibrated. |
| `K_pct` | Potassium in percent | A value of 1.2 means 1.2%. |
| `U_ppm`, `Th_ppm` | Uranium and thorium in parts per million | Compare each curve at the same depth. |
| `K_pct_err`, `U_ppm_err`, `Th_ppm_err` | Original measurement uncertainties | Inspect the uncertainty bands. Processing does not recalculate them. |
| `counts`, `live_s`, `dead_s` | Events counted, seconds able to count and seconds unavailable | Calculate the count rate using live time. |
| `chi2`, `speed_m_min` | Fit statistic and probe speed in metres per minute | Decide which depths need a closer look. |
| `voltage_V`, `current_mA` | Instrument diagnostics | Examine alongside suspect readings. |
| `data_origin` | Declared source, such as synthetic or field | An undeclared CSV remains of unknown origin. |

## Prepare your own CSV

Use one measurement file per run. Include `depth_m` and at least one of `GR_API`, `K_pct`, `U_ppm` or `Th_ppm`. Use unique integer sample IDs when linking spectra. The reader accepts up to 20,000 measurement rows and the app accepts up to 50 MB per file. Export the relevant sheet from Excel as CSV before uploading.

Here is a small, invented example. The middle row has no uranium measurement.

```csv
sample,depth_m,K_pct,U_ppm,Th_ppm,data_origin
0,10.05,1.1,20,6,synthetic
1,10.00,1.2,,7,synthetic
2,9.95,1.3,22,8,synthetic
```

The missing U value stays blank. The absent GR column is reported once for the run. The potassium and thorium curves remain usable. This file has no timestamps, so it cannot reproduce the timing of the run.

The reader also understands earlier headers such as `GR_API_estimated` and `time`. It maps a one-based `frame_id` sequence starting at 1 to sample IDs starting at 0. A `GR_cps` column gives counts per second. Converting it to API requires calibration.

## Read the screen

1. In **Log tracks**, pick a depth. Read each curve on its own scale. In the earlier normalized S5 illustration we divided K, U and Th by 5, 170 and 60 to compare shapes. Those were display scales only. Keep the original units when checking data.
2. In **Spectrum**, the heat map shows many depths together. A brighter region means more intensity on the displayed scale. Select a depth to see that one spectrum. A missing packet leaves a gap.
3. In **Data table**, turn on **Only flagged measurements** to narrow the list. Use **Review issues** to read the reason and recommended action. **Open in Correct** takes you to the decision for that reading.
4. Under **Recorded replay**, use **Play**, pause, change speed or restart. At 20×, 20 recorded seconds pass in roughly one second. Unreadable times are skipped, reversed times display without waiting, and delays over five times the median positive interval are reported.

## Attach spectra safely

Use **Attach spectra** for a matching spectrum CSV. It needs `sample`, `depth_m` and consecutive `ch_0`, `ch_1`, … or `bin_0`, `bin_1`, … columns. Raw channels must be nonnegative whole counts. The join checks both sample ID and acquisition depth within 0.0001 m. A partial attachment keeps other existing spectra. Conflicts are rejected.

The training file groups pairs of raw channels and divides by live time. Its bins have no energy calibration. The S5 stabilized file uses a different grid. Compare like with like and keep both files with the run.

[Guide home](README.md) or [how the checks work](quality-control.md).

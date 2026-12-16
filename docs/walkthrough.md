# Check a suspicious reading in five minutes

Follow the same sample from the uploaded CSV to the exported ZIP. Use the synthetic example so you can check your answer. The field file S5 has different readings and sample numbers.

## Start the app

From the DrillX project folder, run `python3 server.py` with Python 3.10 or newer. Leave the terminal open and visit [localhost:8000](http://localhost:8000). Press Ctrl+C to stop the native server. If you already use Docker Compose, `make up` starts the container and `make down` stops it. Choose one way to run the app.

## 1. Load the original data

Choose **Upload file** and select these three files together from `source/examples/`. Leave the CSV gamma factor empty for the first pass.

- `SYNTHETIC02_UP_measurements.csv` has 301 readings, from 15 m up to 0 m.
- `SYNTHETIC02_UP_raw_spectrum.csv` holds the detector counts by channel.
- `SYNTHETIC02_UP_stabilized_spectrum.csv` holds the simulated, regrouped count rates.

The [training manifest](../source/examples/SYNTHETIC02_UP_manifest.json) is the answer key. Keep it separate from the upload. **Open sample dataset** loads S5 instead.

## 2. Check the inputs

Open **Data table** and select sample **#120** at **9.00 m**. In **Spectrum**, look at the raw channels. Together they contain 479 counts. The detector was able to record for 1.473754 seconds. Both inputs are usable. The original GR column says 779.78745708 API.

## 3. Detect the mismatch

Choose **Correct**. Under **Processing**, expand **Quality thresholds**, set **GR factor** to `0.599799` and click **Apply corrections**. Leave smoothing off and depth shift at zero. This factor comes from the training manifest. For a field CSV, use the verified factor for that run.

| Calculation | Result |
| --- | --- |
| 479 counts divided by 1.473754 seconds | 325.02 counts per second |
| Count rate multiplied by 0.599799, using full precision | 194.94686427 API |
| Absolute difference from the uploaded value | 584.84 API |
| Allowed difference for this check | About 0.97 API |

## 4. Read the quality report

Look at the **Warnings** list. The five original warnings become six after the factor enables the GR comparison. Select **GR disagrees with counts** for sample 120. The warning tells you the two sources disagree. It cannot tell you which source to trust.

## 5. Compare the two possible corrections

Both estimates stand beside the original. The local median of seven readings is **178.63 API**. It estimates a typical reading in this small area. The independent calculation of **194.95 API** uses the detector packet at this exact depth. Do not choose **Use the local median** here.

## 6. Record the decision

In this exercise the manifest confirms that only the GR value was multiplied by four. The counts and live time were left intact. Choose **Enter a value**. Type `194.94686427`, or use **Fill in 194.94686427 from the counts**, and write a reason such as “Recalculated from 479 counts and verified against the training manifest.” **Would be saved** shows the exact number. Click **Add this value**. It now waits under **Pending**.

For a real acquisition with uncertain calibration, keep the reading flagged and consult the acquisition record. A large peak can carry geological information.

## 7. Verify the corrected copy

Click **Apply corrections**. The edit moves from **Pending** to **Applied**, as a single manual GR edit. Go back to **Review** and compare **Original** and **Processed** in **Log tracks**. The spike drops to 194.95 API. The original warning remains available for tracing the decision. **Reset to original readings** restores the original values and keeps the history.

## 8. Export and inspect the evidence

Choose **Generate result** and **Download result bundle**. Unzip it and match on `sample`, since spreadsheet row numbers include the header.

| File | What you should find |
| --- | --- |
| `original_measurements.csv` | Sample 120 still reads 779.78745708 API. |
| `corrected_measurements.csv` | The same sample reads 194.94686427 API. All 301 samples remain. |
| `changes.csv` | One changed field, `GR_API`, marked `manual`. |
| `validation_issues.csv` | Six original issues, including the GR discrepancy. |
| `processing_history.json` | Settings, revisions and the reason for the edit. |
| The two spectrum CSVs | The channel and bin values stay unchanged. Sample 240 still has a raw spectrum gap. |

## The whole process in one picture

![Eight steps from the original gamma spike to a reviewed export, using synthetic sample 120](images/gamma-workflow.png)

[Read the guide from the beginning](README.md) or [explore the input fields](data-guide.md).

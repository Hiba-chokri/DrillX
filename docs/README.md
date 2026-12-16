# DrillX explained

A probe travels through a drill hole and records gamma radiation at different depths. A geologist uses those readings to spot changes in the rock. **What should happen when one reading suddenly jumps?** It could be a real layer, a recording problem or a mistake in a spreadsheet. DrillX lets the geologist check the evidence, save a decision and keep the original acquisition.

## Start with one reading

In our training file, sample 120 at 9 metres says **779.79 API**. The detector counts from the same depth imply **194.95 API**. Nearby readings suggest a third number, **178.63 API**. The [guided demo](walkthrough.md) shows where each number comes from and why we choose 194.95 in this exercise.

## What we built

| Question | Where to look |
| --- | --- |
| How do I run the app and explain it to a friend? | [Start DrillX and review sample 120](walkthrough.md) |
| What do GR, K, U and Th mean? What is a spectrum? | [Files, units and plots](data-guide.md) |
| Which errors do we detect? What can we correct? | [Quality checks and algorithms](quality-control.md) |
| How do we know the checks work? | [Testing mode and automated tests](testing.md) |
| How does the software work? Where are results saved? | [Architecture, exports and operations](engineering.md) |
| What happened to the other two hackathon challenges? | [Argent and phosphate experiments](hackathon.md) |

## What works today

**Challenge 2 is the application in this repository.** It opens a recorded acquisition, shows the curves and spectra, replays the timestamps, checks data quality and exports a reviewed copy. The user decides which readings to change. Testing mode deliberately introduces known errors into separate copies so the team can measure detection.

We started with a file viewer and correction tools. We added checks that explain each warning, approval for spike replacements, protection for manual edits, recorded playback and repeatable tests. Exported files now let someone trace a change back to a sample, a field and the original reading.

**What still needs field testing?** A direct connection to the probe, calibration checks against the logger software and support for other acquisition layouts. Replay demonstrates the sequence of a saved run. A live demonstration would require the instrument feed.

The [project specification](project-specification.md) and [spectral gamma specification](spectral-gamma-specification.md) describe the original requirements and proposals. Use the guides above for current behavior. The two separate prototype studies use different datasets and are outside the running app.

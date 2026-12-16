# The three hackathon challenges

The organizers asked three different questions about drilling. The running application focuses on the second. The Argent and phosphate results below came from separate exploratory analyses. The corresponding model code and datasets are outside this application.

| Challenge | Main question | Evidence so far |
| --- | --- | --- |
| 1. Argent | Can we keep at most 15 of 20 holes and still model the layers accurately? | We compared silver grades for every 15-hole plan. Layer accuracy is still open. |
| 2. Spectral gamma | Can a geologist inspect, correct and export a recorded run without losing spectra? | The local app handles S5 and training files. A direct instrument feed still needs testing. |
| 3. Phosphate | Can rig measurements help predict the rock being drilled? | A separate model was tested on simulated intervals from four holes. It needs field validation. |

## Challenge 1. Which holes could we leave out?

We used `collars.csv` for the 20 starting positions, `surveys.csv` for the 40 direction stations and `composites_ag.csv` for 480 five-metre silver-grade intervals. Each vertical hole is 120 m deep. Joining by hole ID lets us compare grades at the same depth without multiplying the grade rows by the number of survey stations.

For each of the **15,504 possible sets of 15 holes**, hide the other five. Predict each hidden interval using the silver grade at the same depth in the closest retained hole. Reveal the hidden values to score the 120 predictions. Mean absolute error (MAE) is the average size of the mistakes in grams per tonne. Root mean squared error (RMSE) gives greater weight to large misses.

**One example.** Leave out AG06. Its closest retained hole, AG05, is 9.43 m away. For the first 5 m, AG05 predicts 2.125 g/t and AG06 measures 1.834 g/t. That interval contributes an absolute error of about 0.291 g/t.

Thirty-two plans tied at the best MAE of about **0.715 g/t**. One candidate omits AG06, AG07, AG12, AG14 and AG18. Its RMSE is about 1.103 g/t. This plan reduces proposed drilling from 2,400 to 1,800 metres, a 25% reduction. The score was used to select the plan, so it may be optimistic for new areas.

**What would prove the geological claim?** Agree on acceptable errors for layer tops, bases and thicknesses. Compare both drilling budgets on the same independent areas, keeping close pairs together. Record missed layers and restore holes where the reduced plan fails. The grade comparison alone cannot establish equivalent stratigraphic accuracy.

## Challenge 2. What is the geologist’s role?

The probe records gamma radiation inside the borehole. The person reviewing a suspicious value can inspect the spectrum, compare detector counts with the reported GR and check nearby depths. A large change could mark a real layer. The [worked example](walkthrough.md) shows how an operator can justify one edit and keep the evidence.

A recorded file lets us test decoding, visualization, correction and export. To demonstrate live connectivity, the next step is a real feed from the logger. Measure delivery delay and check missing or duplicate packets during disconnection and recovery. Other open work includes comparing the decoded channels with vendor output, matching up and down runs, and verifying any environmental corrections.

## Challenge 3. Can drilling signals identify the rock?

A drilling rig measures how the drill behaves as it cuts rock. We compared **635 simulated half-metre intervals** across four phosphate holes. A five-nearest-neighbours classifier looks for five intervals with similar measurements in the training holes and uses their rock labels to predict the unknown interval. Here, “nearest” refers to similar signals. In Challenge 1 it refers to distance on the map.

We trained on three holes, predicted the fourth and repeated until every hole had been held out once. The geological labels were used to score the predictions. Keep the reference label and any spreadsheet classification out of the input features.

| Inputs | Correct rock labels | Agreement |
| --- | --- | --- |
| Drilling measurements alone | 561 of 635 | 88.3% |
| Drilling measurements plus natural gamma | 607 of 635 | 95.6% |

Adding gamma yielded 46 more correct labels. But the second model recognized only **3 of 29 phosphatic marl intervals**. A geologist would need to inspect those missed intervals before trusting a section or a 3D model. The experiment used the simulated workbook’s own gamma values. Do not merge in S5 without confirming the site, hole identity and depth reference.

## A short explanation for the jury

“We explored where to drill, how to check what the probe recorded and how to interpret drilling signals. Our working demo follows a gamma reading from a file to a reviewed export. You can see why the software flagged it, which evidence the geologist used and whether the original spectrum survived the edit.”

[Guide home](README.md) or [run the demo](walkthrough.md).

DrillX Challenge 2 test cases for revision 1246d8a

Extract this ZIP. Open folder 00_control first. Upload its two CSVs together in DrillX. Then test one numbered folder at a time. Select every CSV in that folder together. Each case is independent. Leave filters off while checking warnings.

The 13-row examples are copies of samples 0 through 12 of the project's synthetic acquisition. Each numbered test after the control introduces one issue, usually at sample 6. All times, concentrations and detector measurements here are synthetic. The demo GR factor is 0.599799. Files are for testing only.

test-results.csv lists the change, what the Python import and default quality checks actually returned, and the proposed behavior. These are observations and recommendations. Some cases are deliberately accepted to demonstrate current limitations. A stable reading or repeated depth can be legitimate.

six-existing-errors.csv is the answer key for the project's separate 301-row example in source/examples/. Use that original example to reproduce the six existing issues. Its generated values must never be used to fill the real S5 log.

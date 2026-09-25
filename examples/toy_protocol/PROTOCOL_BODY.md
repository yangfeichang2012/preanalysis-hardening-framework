# Toy pre-analysis plan: paired comparison of two measuring instruments

This file is a fixture. It exists so that the six gate families in this
repository can be exercised on a package that has nothing to do with any real
study. Every number below is synthetic and describes nothing that was measured.

## 1. Question

Do two instruments, A and B, report the same value on the same specimen?

## 2. Design

Twenty-four specimens are each measured once by instrument A and once by
instrument B. The unit of analysis is the specimen, and each specimen
contributes exactly one paired difference.

## 3. Pre-specified estimand

The estimand is the mean of the within-specimen differences, B minus A.

## 4. Pre-specified decision rule

Practical equivalence is declared when the two-sided ninety-five per cent
confidence interval for the mean paired difference lies entirely inside a
margin of plus or minus 0.25 units. The margin was fixed before the synthetic
data were generated and is recorded once, in `contract.json`, under
`decision_rule.equivalence_margin`. This paragraph explains that value; it is
not the source of it.

## 5. What this plan does not establish

The plan fixes a decision rule. It does not establish that either instrument is
accurate, that the specimens are representative of anything, or that 0.25 units
is a sensible margin for any purpose outside this fixture.

<!-- FROZEN-PREFIX-END: this line and every line above it are sealed -->

## 6. Corrections recorded after the seal

Corrections are appended below this point. Sealed text is never edited; a
correction that contradicts sealed text says so in words.

### Correction 1

Section 2 above says each specimen is measured once by each instrument. The
generated fixture in `data/measurements.csv` follows that description. No
change to the sealed text is required; this note exists to show what an
appended correction looks like, and to give the append-only gate something to
tolerate.

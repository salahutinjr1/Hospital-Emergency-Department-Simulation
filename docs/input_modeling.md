# Input Modeling Specification

## 1. Arrival process

Use a piecewise-constant, time-dependent Poisson process with one rate for each weekday, hour, and modeled priority category. For each one-hour interval, sample the number of arrivals from a Poisson distribution with the supplied hourly rate. Given the count, distribute arrival times uniformly inside that hour. This avoids incorrectly carrying an exponential interarrival time across a boundary where the rate changes.

Repeat the seven-day profile. The implementation will start at Monday 00:00; this is a calendar-alignment assumption because the source table is organized by weekday.

The arrival stream carries a latent priority mark that becomes available to the simulated care process when triage finishes, preserving the priority-specific hourly rates extracted from Figure 6 without secondary resampling.

## 2. Registration duration

Use Uniform(3, 5) minutes. The reference authors observed registration on three days and fitted a uniform distribution. Mean = 4 minutes; standard deviation = 0.577 minutes.

## 3. Triage duration

Use a lognormal distribution with underlying normal parameters mu = 4.58096 and sigma = 0.554615, sampling in seconds and converting to minutes. This interpretation gives a mean of about 113.84 seconds (1.90 minutes), median 97.61 seconds, and 95th percentile 243.04 seconds. The paper's wording around these parameters is not perfectly explicit, so the interpretation must be stated in the report.

The paper reports maximum-likelihood fitting and a good probability-plot fit. Its raw patient-level triage times are not supplied, so we cannot independently reproduce a KS or Anderson-Darling test.

## 4. Treatment duration

For the initial baseline, a lognormal total treatment duration with arithmetic mean 60 minutes and coefficient of variation 0.60 gives mu-log = 3.94060221 and sigma-log = 0.55451303. Because the paper's general diagnosis-specific parameter set is unavailable, this is an explicit modeling assumption rather than an observed hospital distribution.

Split each sampled total duration T into:

- First intervention: triangular fraction Triangular(0.125, 0.15, 0.20) × T.
- Second intervention: 0.05 × T.
- Miscellaneous actions: the remainder.

This corrected triangular ordering is an assumption: the paper prints minimum 15%, mode 12.5%, maximum 20%, which is not a valid triangular distribution. Ensure the three durations sum exactly to T for every patient.

The published Green/Yellow/Orange takt times (13/12/69 minutes) represent average times between arrivals to treatment rooms rather than service durations.

## 5. Deterministic configuration

Shift times, staffing counts, treatment-place capacities, routing rules, and queue priorities are fixed model configuration, not random input distributions. Orange is highest priority, then Yellow, then Green; use FIFO within each priority.

## 6. Goodness-of-fit limitation

The assignment asks for goodness-of-fit tests. The selected paper does not provide the raw observations needed to independently test its arrival, registration, and triage distributions. It reports a histogram for registration and a probability plot for triage, and states that the fits were performed. The treatment duration assumption has no empirical fit evidence.

We can run seeded synthetic-sample tests to verify that our Python samplers generate the intended theoretical distributions. Those tests must be labeled as generator checks, not empirical goodness-of-fit. If an accessible raw ED dataset becomes available, empirical KS/Anderson-Darling or appropriate discrete count tests can be run against it.

## 7. Synthetic sampler consistency check

A reproducible KS check was run on 10,000 synthetic draws per distribution using seed 20261210. Results are in `analysis/sampler_ks_check.csv`. All p-values exceed 0.05, which is consistent with the generated samples following their specified theoretical distributions. This checks the random-number generation and parameterization only; it does not establish empirical fit to hospital observations.

# Synthetic Client and Market Data Design

**Phase:** 4 - reconciled approved synthetic-data specification
**Status:** Reconciled synthetic-data specification. Earlier proposal text is superseded where it conflicts with approved decisions in `docs/technical_decisions.md`.

This document uses `docs/requirements.md` as the fixed requirements baseline and `docs/architecture.md` as a proposal to implement consistently. It records approved synthetic-data decisions in `docs/technical_decisions.md`; genuinely unresolved implementation choices must not be silently promoted to project decisions. Numerical examples and implementation proposals remain separate from the approved baseline.

## 1. Design Goals

The synthetic-data system has four goals:

1. Generate exactly 50 distinct, reproducible client profiles.
2. Generate exactly 24 positive, finite month-end price observations for each asset, plus optional clearly separated warm-up observations.
3. Keep deterministic client generation independent from market random generation.
4. Preserve a record of every input and every validation result so a run can be reproduced and reviewed.

This design does not generate real financial data or portfolio results. It supplies inputs for later simulation agents.

# Part A - Synthetic Client Design

## A1. Approved Client Distribution

The fixed distribution is:

| Risk category | Number of clients |
|---|---:|
| Conservative | 12 |
| Moderate | 18 |
| Growth | 14 |
| Aggressive | 6 |
| **Total** | **50** |

Each client is assigned:

- a unique stable ID;
- the approved risk category and corresponding policy reference;
- one investment objective;
- an investment horizon from 2 through 20 years;
- initial capital of `$100,000`;
- references to all four initially available assets.

No personal data or real identities are used.

## A2. Approved Deterministic Assignment Method

Generate the 50 stable clients with IDs `C001` through `C050`.

1. Sort the 50 clients by ascending numeric ID position `n`, where `n = 1` for `C001` and `n = 50` for `C050`.
2. Assign risk categories using `r = ((n - 1) * 3) mod 50`: ranks `0–11` are Conservative, `12–29` Moderate, `30–43` Growth, and `44–49` Aggressive. This preserves 12/18/14/6 clients and does not use contiguous category blocks.
3. Assign objectives cyclically by `((n - 1) mod 4)` in the order Capital preservation, Income, Balanced growth, Long-term growth. This produces 13, 13, 12, and 12 clients.
4. Assign horizons by `2 + ((n - 1) mod 19)`, producing 2–20 years.
5. These assignments are deterministic and independent of risk category. They must not be described as statistically independent.

Every client receives initial capital `$100,000`, all four available assets, a valid risk-policy reference, and the profile remains identical across baseline and stress paths.

# Part B - Synthetic Market Data Design

## B1. Asset Scope

The market universe contains one synthetic index per approved asset class:

- Equity
- Bonds
- Gold
- Cash

Each index starts at 100. There are no individual securities, dividends, coupons, taxes, bid-ask spreads, or market impact.

## B2. Base Annual Parameters

The following annual return and volatility values are approved project design assumptions. They are not official Yubi-provided market parameters:

| Asset | Annual return input | Annual volatility input |
|---|---:|---:|
| Equity | 7% | 18% |
| Bonds | 3.5% | 6% |
| Gold | 4% | 15% |
| Cash | 2% | 0.5% |

These values are simulation assumptions, not official market estimates or investment advice.

## B3. Approved Monthly Log-Return Generation

The approved annual arithmetic expected-return inputs and annualized log-volatility interpretation use the variance-adjusted monthly log drift:

$$
\mu_{i,m}=\frac{\ln(1+\mu_{i,a})-0.5\sigma_{i,a}^{2}}{12}
$$

$$
\sigma_{i,m}=\frac{\sigma_{i,a}}{\sqrt{12}}
$$

Generate correlated normal shocks with fixed Cholesky factorization:

$$
x_t=Lz_t
$$

$$
r_t=\mu_m+\sigma_m\odot x_t
$$

Then update prices with `P_t = P_(t-1) * exp(r_t)` and simple return `A_t = exp(r_t) - 1`.

Forecast covariance is not estimated from simulated returns. It is annual covariance `Sigma[i,j] = correlation[i,j] * annual_volatility[i] * annual_volatility[j]`; variance is `weights.T @ Sigma @ weights`, and forecast volatility is its square root. Do not divide or multiply this annual covariance by 12.

## B4. Approved Correlation Matrix

Use the approved fixed correlation matrix:

|  | Equity | Bonds | Gold | Cash |
|---|---:|---:|---:|---:|
| Equity | 1.00 | 0.10 | 0.15 | 0.00 |
| Bonds | 0.10 | 1.00 | 0.05 | 0.00 |
| Gold | 0.15 | 0.05 | 1.00 | 0.00 |
| Cash | 0.00 | 0.00 | 0.00 | 1.00 |

These correlations are project simulation assumptions, not official Yubi requirements. Validate symmetry and positive definiteness before Cholesky decomposition; reject validation failures rather than modifying the matrix.

Forecast covariance is annual:

`Sigma[i,j] = correlation[i,j] * annual_volatility[i] * annual_volatility[j]`

Forecast variance is `weights.T @ Sigma @ weights`, and forecast volatility is its square root. Do not multiply or divide this annual covariance by 12.

## B5. Warm-Up and First-Month History

Generate 36 warm-up observations for months `-36` through `-1` using the normal baseline model and the independent warm-up stream. Every index starts at 100. Warm-up observations are market history only and are not portfolio snapshots.

At month 0:

- initialize portfolios and store the month-zero snapshot;
- use the latest 24 valid warm-up observations for initial portfolio risk evaluation;
- reconstruct hypothetical simple portfolio returns using each client's initial weights and those 24 valid warm-up market observations;
- clearly label month-zero realized-risk evidence as warm-up-based market-history analysis, not actual simulated portfolio history or a portfolio snapshot.

At every later month:

- calculate actual simple monthly portfolio returns;
- use the latest 24 valid observations for sample-standard-deviation annualized realized volatility;
- roll the window forward by adding the latest valid observation and removing the oldest.

If fewer than 24 valid observations are available, mark realized risk unavailable and block trades requiring risk approval. Warm-up observations must not be exposed as future simulation observations or counted as months 1–24.

## B6. Approved Stress Scenarios

Use four simulation paths: baseline, Equity market crash, Inflation shock, and Broad market downturn. Warm-up observations are shared and unchanged. Generate baseline market observations once, then reuse them unchanged in all four paths.

The approved shocks are:

| Scenario | Equity | Bonds | Gold | Cash |
|---|---:|---:|---:|---:|
| Equity market crash | -30% | -5% | +5% | 0% |
| Inflation shock | -10% | -12% | +15% | -1% |
| Broad market downturn | -20% | -10% | -5% | 0% |

Apply the relevant one-time shock in simulation Month 12 before Month 12 portfolio valuation. Use the shocked values for Month 12 and subsequent trading decisions.

The shock is multiplicative in gross-return space:

`adjusted_log_return = baseline_log_return + ln(1 + shock)`

`adjusted_simple_return = (1 + baseline_simple_return) * (1 + shock) - 1`

Do not describe this as simply adding the shock to the baseline simple return. Reject shock values less than or equal to `-1`. Stress CSV rows must preserve baseline log return, shock, adjusted log return, adjusted simple return, baseline price, adjusted price, month, and asset ID. No stress path changes the baseline dataset.

# Part C - Reproducibility and Data Integrity

## C1. Fixed-Seed Strategy

Client profiles require no random seed. The market generator uses master market seed `42` and independent deterministic random streams derived with SHA-256 from the master seed and a unique stream identifier.

- Generate one stream for 24-month baseline observations.
- Generate one stream for 36 warm-up observations.
- Do not create independent random market streams for stress scenarios.
- Stress paths reuse baseline observations and apply only the relevant Month 12 shock.
- Do not use Python's built-in `hash()` for seed derivation.

## C2. Independent Random Streams

Baseline and warm-up observations use independent reproducible streams. The warm-up stream is shared by every path. Baseline market observations are generated once and reused unchanged in the baseline and three stress paths.

Changing a stress scenario or shock must not change baseline or warm-up observations. Common observations isolate the effect of each shock and improve comparability.

## C3. Generated Data Saving and Provenance

Use CSV input datasets under `data/`:

- `data/clients.csv`
- `data/baseline_market.csv`
- `data/warmup_market.csv`
- `data/stress_equity_crash.csv`
- `data/stress_inflation.csv`
- `data/stress_broad_downturn.csv`

Use normalized market data with one row per month and asset. The manifest is `data/manifest.json` and records filenames, schema version, columns, row counts, generation parameters, master seed, stream identifiers, Python/dependency versions, and SHA-256 checksums. Validate checksums and schemas before simulation and reject invalid datasets without silently regenerating or overwriting them.

## C4. Validation Rules

Before use, every client profile must satisfy:

- exactly 50 profiles;
- exactly the fixed category counts;
- unique and non-empty client ID;
- one of the four approved objectives;
- horizon from 2 to 20 inclusive;
- initial capital exactly `$100,000`;
- valid risk-policy reference;
- all four assets initially available;
- no duplicate client IDs.

Before use, every market dataset must satisfy:

- exactly 24 simulation-month observations for each asset in a baseline run, unless warm-up records are stored separately;
- month numbers follow the expected simulation range;
- one observation per run, month, and asset;
- every price is finite and strictly greater than zero;
- every return is finite;
- warm-up observations are outside the month 1–24 range;
- correlation matrix is finite, symmetric, and positive definite if Cholesky factorization is used; if positive-semidefinite matrices are approved later, use the explicitly defined alternative eigenvalue factorization or PSD square-root factorization and reject matrices outside that approved policy;
- starting prices are exactly 100;
- no missing asset or duplicated month/asset record;
- no stress scenario silently overwrites baseline observations.

## C5. Invalid Value Handling

Invalid values must fail validation and be rejected without silently repairing them.

The data generator will:

- validate generated prices before adding them to a dataset;
- reject `NaN`, positive or negative infinity, zero, negative prices, and missing values;
- reject non-finite annual parameters or volatility values;
- reject negative or non-finite monthly volatilities;
- reject invalid correlation entries or a correlation matrix that cannot be factorized;
- stop and record a validation error for a failed run;
- never clamp an invalid value into a plausible result.

The risk calculation may represent insufficient observations explicitly as unavailable, but it must not fabricate a risk value.

## C6. Future-Information Prevention

All month-by-month consumers receive data through a month-bounded interface.

- Warm-up observations are available only to approved month-zero and rolling realized-risk calculations.
- Month 0 is initialization; it contains no actual simulated portfolio return.
- Month t is unavailable until the Orchestrator enters month t.
- An agent requesting month t+1 or later while processing month t receives an access error.
- Execution and compliance receive only month-t prices and prior history.
- Stress scenarios use the common baseline observations and expose only the approved Month 12 shock at Month 12; earlier months receive no stress shock.
- Reporting may access completed months only after snapshot creation.

The implementation may precompute data for validation, but a portfolio decision API must not expose future observations.

# Part D - Design Review

## D1. Approved Data Schemas

### Synthetic Client Record

A normalized CSV row has stable columns for run ID, client ID, risk category, objective, horizon years, initial capital, risk-profile ID, and available assets. Client IDs use `C001` through `C050`; there are exactly 50 rows.

### Normalized Market Record

The approved market schema uses one row per month and asset with stable columns:

- `month`
- `asset_id`
- `price`
- `simple_return`
- `log_return`

Warm-up month identifiers are `-36` through `-1`; simulation month identifiers are `1` through `24`. Warm-up CSV data contains 36 observations per asset. Each 24-month market CSV path contains 24 observations per asset.

Each stress CSV also preserves baseline and adjusted values sufficiently for reproduction, including month, asset ID, baseline log return, shock value, adjusted log return, adjusted simple return, baseline price, and adjusted price.

## D2. Final Generation Workflow

1. Load the requirements and approved policy table.
2. Generate exactly 50 clients using C001–C050, the approved cyclic objective/horizon formulas, and the modular risk-category formula.
3. Validate profiles, counts, IDs, horizon ranges, capital, policy references, and asset availability.
4. Generate warm-up months `-36` through `-1` with the independent warm-up stream.
5. Generate baseline months `1` through `24` with the independent baseline stream.
6. Initialize month 0 at the four starting prices of 100.
7. Reuse baseline observations for all stress paths and apply the relevant shock once in Month 12 before Month 12 valuation.
8. Write normalized CSV datasets and `data/manifest.json` with stable ordering and SHA-256 checksums.
9. Validate schemas, checksums, row counts, finiteness, uniqueness, and starting prices before use.
10. Expose warm-up only to approved month-zero/rolling risk calculations and month-bounded market views.

## D3. Final Important Formulas

The monthly log-drift and volatility formulas remain approved for market generation:

$$
\mu_{i,m}=\frac{\ln(1+\mu_{i,a})-0.5\sigma_{i,a}^{2}}{12}
$$

$$
\sigma_{i,m}=\frac{\sigma_{i,a}}{\sqrt{12}}
$$

$$
r_t=\mu_m+\sigma_m\odot Lz_t
$$

$$
P_t=P_{t-1}\exp(r_t)
$$

$$
A_t=\exp(r_t)-1
$$

For forecast covariance:

$$
\Sigma_{i,j}=\rho_{i,j}\sigma_{i,a}\sigma_{j,a}
$$

$$
\sigma^2_{forecast}=w^T\Sigma w
$$

$$
\sigma_{forecast}=\sqrt{\sigma^2_{forecast}}
$$

No 12-factor adjustment is applied to this annual covariance forecast. Realized volatility uses simple monthly portfolio returns, the sample standard deviation of the latest 24 valid observations, and multiplication by `sqrt(12)`.

For stress shocks:

$$
r_{adjusted}=r_{baseline}+\ln(1+shock)
$$

$$
A_{adjusted}=(1+A_{baseline})(1+shock)-1
$$

Shock values less than or equal to `-1` are invalid.

## D4. Final Numerical Parameters

| Parameter | Approved value |
|---|---|
| Client IDs | C001–C050 |
| Market seed | 42 |
| Objective assignment | Cyclic 4-value order by client position |
| Horizon assignment | `2 + ((n - 1) mod 19)` |
| Risk-category assignment | `r = ((n - 1) * 3) mod 50` with the approved rank ranges |
| Warm-up length | 36 months, -36 through -1 |
| Initial portfolio month | 0 |
| Simulation horizon | Months 1–24 |
| Minimum realized-risk observations | 24 valid simple monthly portfolio returns |
| Correlation matrix | Approved fixed matrix in B4 |
| Stress shocks | Approved equity, inflation, and broad-downturn tables |
| Stress timing | Month 12 before Month 12 valuation |
| Starting price | 100 for Equity, Bonds, Gold, and Cash |
| Storage | CSV inputs and `data/manifest.json` |

## D5. Remaining Implementation Decisions

The following genuinely remain implementation decisions and are not inferred from this reconciliation:

1. Optimizer method and risk-penalty coefficient.
2. Minimum trade size.
3. Fee unit, per order or per batch.
4. Atomic batch commit mechanism and transaction storage.
5. Numeric weight-sum tolerance and rounding policy.
6. Undefined Sharpe/zero-volatility reporting behavior.
7. Exact stream seed serialization and run/configuration ID format, provided they use the approved master seed, SHA-256 method, and no Python `hash()`.
8. Stream identifier strings and exact CSV decimal/CSV dialect details, subject to stable and approved-by-manifest serialization.

## D6. Suggested Unit and Edge-Case Tests

### Synthetic Clients

- Exactly 50 profiles are returned.
- Category counts are exactly 12/18/14/6.
- All IDs are unique and stable across repeated runs.
- Initial capital is `$100,000` for every client.
- Every horizon is an integer from 2 to 20.
- Every objective belongs to the approved four-value set.
- Risk-profile references match category policy.
- All four assets are available to every profile.
- Repeated generation with the same configuration returns byte-equivalent normalized records.
- Changing the market seed or market model configuration does not alter deterministic client profiles.

### Synthetic Market

- Starting price is 100 for all assets.
- The baseline has exactly 24 simulation observations for each asset.
- Warm-up observations are separate and do not enter month 1–24 snapshots.
- Every price is finite and positive.
- Every return is finite.
- Repeated generation with the same market seed and parameters returns the same values.
- A changed seed changes data under a versioned test rule.
- The correlation matrix is symmetric and suitable for factorization.
- Log return followed by exponentiation produces the expected price sequence.
- Arithmetic and log returns are not confused in calculations.
- Stress scenarios do not mutate baseline month records.

### Data Integrity and Leakage

- Missing, duplicated, out-of-range, `NaN`, infinity, zero, negative, or malformed records are rejected.
- Corrupt configuration records prevent generation or mark the run invalid.
- Month $t$ access denies month $t+1$ and later observations.
- Warm-up access is allowed at month zero only for historical risk evaluation using the latest 24 valid warm-up market observations. Warm-up data remains market history and must not be presented as an actual simulated portfolio snapshot or past portfolio history.
- Changing only the market seed leaves the deterministic client dataset unchanged.
- Raw data and configuration can be reloaded and regenerated to the same normalized values.

## D7. Final Review Gate

This data-design reconciliation preserves the approved synthetic-data decisions and supersedes earlier draft, proposal, placeholder, or unresolved language in Parts A–D. Implementation should proceed only with genuinely unresolved implementation choices decided separately; it must not change approved client formulas, covariance, cash rules, stress magnitudes, timing, seed, or storage decisions.

# Part E - Final Reconciliation and Approved Synthetic-Data Specification

**Status:** Approved project decisions in this section supersede earlier draft, proposal, placeholder, or unresolved language in Parts A–D.

## E1. Final Client Specification

- Generate exactly 50 clients with IDs `C001` through `C050` and initial capital exactly `$100,000`.
- Preserve the approved category counts: 12 Conservative, 18 Moderate, 14 Growth, and 6 Aggressive.
- Assign categories by `n = 1..50`, `r = ((n - 1) * 3) mod 50`, with ranks `0–11` Conservative, `12–29` Moderate, `30–43` Growth, and `44–49` Aggressive.
- Assign objectives cyclically in the order Capital preservation, Income, Balanced growth, Long-term growth.
- Assign horizons cyclically as `2 + ((n - 1) mod 19)`, yielding 2–20 years.
- Objective and horizon assignments are independent of risk category by deterministic rule and must not be described as statistically independent.
- Client profiles are identical across baseline and all stress paths.

## E2. Final Month and Market Specification

- Warm-up months are `-36` through `-1`; month 0 is portfolio initialization and initial snapshot; simulation months are 1 through 24.
- Warm-up observations are market history and are not portfolio snapshots.
- All four indices start at 100 in warm-up and every path.
- Use the approved master seed 42 and SHA-256-derived independent streams for baseline and warm-up data.
- All stress paths reuse the common baseline market observations. Apply only the relevant one-time Month 12 shock; do not create independent stress market streams.
- The baseline dataset remains unchanged in every stress path.

## E3. Final CSV and Manifest Specification

- Use normalized market CSVs with one row per month and asset.
- Required market fields are month, asset ID, price, simple return, and log return wherever applicable, in a stable schema.
- `clients.csv` has exactly 50 rows for `C001`–`C050`.
- `warmup_market.csv` has 36 observations per asset.
- Every 24-month market path has 24 observations per asset.
- Use `data/manifest.json` and record filenames, schema version, columns, row counts, generation parameters, master seed, stream identifiers, Python/dependency versions, and SHA-256 checksums.
- Validate manifests, checksums, schemas, uniqueness, finiteness, and row counts before simulation. Reject invalid or corrupted inputs without silent repair or startup regeneration.

## E4. Final Risk and Shock Specification

- Annual forecast covariance is `Sigma[i,j] = correlation[i,j] * annual_volatility[i] * annual_volatility[j]`.
- Forecast variance is `weights.T @ Sigma @ weights`; forecast volatility is its square root with no 12-factor adjustment.
- Realized risk uses simple monthly portfolio returns and sample standard deviation of the latest 24 valid observations multiplied by `sqrt(12)`.
- Month-zero realized risk is a warm-up-based hypothetical estimate reconstructed from initial weights and 24 valid warm-up observations; it is not actual simulated portfolio history.
- A later-month window rolls forward by the latest valid simulated portfolio return.
- Fewer than 24 valid observations makes risk unavailable and blocks trades requiring risk approval.
- For stress shocks, `adjusted_log_return = baseline_log_return + ln(1 + shock)` is multiplicative gross-return adjustment.
- The corresponding simple return is `(1 + baseline_simple_return) * (1 + shock) - 1`, not baseline simple return plus shock.
- Shock values less than or equal to `-1` are invalid. NaN, infinities, missing required values, non-positive prices, and invalid returns are rejected.

Earlier `SYN-C-*` IDs, contiguous category ranges, obsolete horizon formulas, `RUN-PROPOSED` placeholders, independent stress scenario streams, and proposal-only covariance/seed/storage wording are superseded by this section.

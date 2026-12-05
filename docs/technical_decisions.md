# Technical Decisions

## APPROVED - Phase 4: Random Seed Strategy

- Approved master market seed: `42`.
- Derive independent deterministic random streams for baseline observations and warm-up observations.
- Stress paths reuse the same underlying baseline market return observations; each stress path applies only its relevant Month 12 adjustment.
- Do not derive independent random market streams for stress scenarios. This amendment improves comparability by isolating each shock and leaves baseline observations unchanged.
- Do not use Python's built-in `hash()` for seed derivation.
- Client generation remains deterministic and does not require a random seed.

## APPROVED - Phase 4: Asset Return Correlation Strategy

- Use a fixed correlation matrix for Equity, Bonds, Gold, and Cash.
- Approved matrix:

|  | Equity | Bonds | Gold | Cash |
|---|---:|---:|---:|---:|
| Equity | 1.00 | 0.10 | 0.15 | 0.00 |
| Bonds | 0.10 | 1.00 | 0.05 | 0.00 |
| Gold | 0.15 | 0.05 | 1.00 | 0.00 |
| Cash | 0.00 | 0.00 | 0.00 | 1.00 |

- These correlations are project simulation assumptions, not official Yubi requirements.
- Validate that the matrix is symmetric and positive definite before using standard Cholesky decomposition.
- If validation fails, raise a clear error. Do not silently modify the approved matrix.
- Fixed correlations are chosen for transparency, reproducibility, and easier testing.

## APPROVED - Phase 4: Warm-up History Length and Risk Calculation

1. Generate 36 months of synthetic warm-up market data before the 24-month simulation.
2. Use the latest 24 valid monthly return observations to calculate annualized portfolio volatility.
3. Make warm-up history available at month zero for initial risk evaluation.
4. If fewer than 24 valid observations are available, mark risk as unavailable.
5. Block trades requiring risk approval when risk is unavailable. Never bypass the risk gate.

These are project design decisions, not official Yubi requirements.

## APPROVED - Phase 4: Portfolio Risk Calculation Method

1. Forecast covariance is annual covariance: `Sigma[i,j] = correlation[i,j] * annual_volatility[i] * annual_volatility[j]`.
2. Forecast portfolio variance is `weights.T @ Sigma @ weights`; forecast volatility is the square root of that variance. Do not multiply or divide this annual covariance by 12 for annualized forecast volatility.
3. Do not estimate or replace the forecast covariance matrix using simulated historical returns.
4. Keep forecast risk separate from realized risk.
5. Realized portfolio volatility uses simple monthly portfolio returns and the sample standard deviation of the latest 24 valid monthly observations multiplied by `sqrt(12)`.
6. At month 0, reconstruct hypothetical portfolio returns from initial weights and the latest 24 valid warm-up market observations, labeling the result warm-up-based rather than actual simulated history.
7. At later months, roll the 24-observation window forward with the latest valid simulated portfolio return and remove the oldest observation.
8. Use forecast risk for pre-trade checks and realized risk for monitoring/reporting. If fewer than 24 valid observations or required inputs are available, risk is unavailable and trades requiring risk approval are blocked.

These are project design decisions, not official Yubi requirements.

## APPROVED - Phase 4: Cash Return Convention

1. Cash has an annual arithmetic expected return of 2%.
2. Cash has an annual volatility assumption of 0.5%.
3. Generate monthly cash returns consistently with the already approved synthetic market return model and monthly log-return drift formula.
4. Cash returns must use the approved cash correlation values in the fixed correlation matrix.
5. Cash balance must never become negative.
6. Enforce the approved minimum cash reserve for each client risk category during allocation and trade execution.
7. Cash is represented only by `Portfolio.cash_balance`; do not create a duplicate cash holding or count cash twice in portfolio valuation.

These are project design assumptions, not official Yubi requirements.

## APPROVED - Phase 4: Stress Scenarios and Shock Magnitudes

Use three deterministic stress scenarios:

| Scenario | Equity | Bonds | Gold | Cash |
|---|---:|---:|---:|---:|
| Equity market crash | -30% | -5% | +5% | 0% |
| Inflation shock | -10% | -12% | +15% | -1% |
| Broad market downturn | -20% | -10% | -5% | 0% |

Implementation rules:

1. Treat each value as a multiplicative gross-return shock to the corresponding baseline monthly return.
2. Convert each shock to log-return space using `adjusted_log_return = baseline_log_return + ln(1 + shock)`.
3. The corresponding simple-return adjustment is `(1 + baseline_simple_return) * (1 + shock) - 1`; do not describe it as simply adding the shock to the baseline simple return.
4. Reject shock values less than or equal to `-1`.
5. All stress paths use the approved baseline and warm-up market observations; they do not have separate stress scenario random market streams.
6. Keep baseline market data unchanged; stress scenarios must not modify the baseline dataset.
7. These are project-designed stress assumptions, not official Yubi requirements or market predictions.
8. The exact stress month and valuation timing are resolved: apply once in Month 12 before Month 12 portfolio valuation.

## APPROVED - Phase 4: Stress Scenario Execution Method

1. Run four separate 24-month simulation paths:

   - Baseline path without stress shocks.
   - Equity market crash path.
   - Inflation shock path.
   - Broad market downturn path.

2. Each stress path uses its corresponding approved stress scenario and applies its shock once during that path.
3. Keep the baseline market dataset unchanged.
4. Use the approved independent deterministic random streams for baseline and warm-up observations.
- All three stress paths reuse those baseline market return observations; they do not use independent stress-scenario market random streams.
- The rationale is common observations isolate each shock and improve scenario comparability.
6. Do not mix stress shocks into the baseline path.
7. Apply each scenario once in Month 12 before Month 12 portfolio valuation.

These are project design decisions, not official Yubi requirements.

## APPROVED - Phase 4: Stress Month and Shock Timing

1. Apply each of the three approved stress scenarios in simulation Month 12.
2. Apply the shock to the corresponding asset's baseline monthly return before Month 12 portfolio valuation.
3. Use the shocked market prices/returns for Month 12 valuation and subsequent trading decisions.
4. Months 1–11 use normal baseline market conditions; Months 13–24 continue using the scenario's market path after the Month 12 shock.
5. Apply each scenario independently in its own simulation path. Do not modify the baseline path.
6. Keep the approved independent baseline and warm-up random streams and stress shock magnitudes unchanged. Stress paths reuse baseline observations.

These are project design decisions, not official Yubi requirements.

## APPROVED - Phase 4: Client Investment Objective Assignment

1. The four objectives are:

   - Capital preservation
   - Income
   - Balanced growth
   - Long-term growth

2. Assign objectives as evenly as possible across all 50 clients.
3. Use a deterministic, reproducible assignment based on stable client IDs. Do not use randomness.
4. Assign objectives independently of risk category and investment horizon.
5. Do not assume a one-to-one mapping between investment objectives and risk categories.
6. Keep the assignment rule consistent across the baseline and all stress simulation paths.

This is a project design decision, not an official Yubi requirement.

## APPROVED - Phase 4: Client Investment Horizon Assignment

1. Assign each of the 50 clients an investment horizon between 2 and 20 years, inclusive.
2. Distribute horizons as evenly as possible across the available integer values.
3. Use a deterministic, reproducible assignment based on stable client IDs. Do not use randomness.
4. Assign horizons independently of risk category and investment objective.
5. Keep each client's horizon identical across the baseline and all stress simulation paths.
6. Do not change the previously approved risk-category distribution or objective assignment.

This is a project design decision, not an official Yubi requirement.

## APPROVED - Phase 4: Client Suitability Evaluation

Evaluate every proposed allocation and trade using three factors:

1. **Risk category:** The portfolio must satisfy the client's approved asset allocation constraints and maximum forecast-risk limit.
2. **Investment objective:** The proposed allocation must satisfy the objective-specific suitability rules.
3. **Investment horizon:** The proposed allocation must satisfy the horizon-specific suitability rules.

Additional rules:

- Suitability evaluation must be deterministic and rule-based.
- The Compliance Agent must reject unsuitable trades before execution.
- Financial affordability alone does not establish suitability.
- Do not use an LLM or subjective AI judgment as the final compliance authority.
- Exact objective-to-allocation and horizon-to-allocation thresholds remain unresolved and will be decided separately. **SUPERSEDED:** the approved objective and horizon tables below resolve these thresholds.

This is a project design decision, not an official Yubi requirement.

## APPROVED - Phase 4: Investment Objective Allocation Constraints

The following hard suitability constraints apply:

| Investment objective | Maximum equity | Minimum bonds | Minimum cash |
|---|---|---|---|
| Capital preservation | 30% | 35% | 15% |
| Income | 50% | 25% | 10% |
| Balanced growth | 70% | 10% | 10% |
| Long-term growth | 90% | 5% | 5% |

Rules:

1. Remove all objective-specific minimum equity requirements.
2. Gold allocation must be nonnegative.
3. All four asset allocations must total 100%.
4. Existing risk-category limits and minimum cash reserves remain mandatory.
5. Objective-specific limits are hard constraints.
6. These thresholds are project design assumptions, not official Yubi requirements.
7. This correction resolves the known Conservative/Long-term-growth equity conflict, but all client constraint intersections must still be validated before simulation.

## APPROVED - Phase 4: Investment Horizon Suitability Constraints

Apply these hard maximum-equity constraints:

| Investment horizon | Maximum equity |
|---|---|
| 2–5 years | 20% |
| 6–10 years | 40% |
| 11–15 years | 60% |
| 16–20 years | 80% |

Rules:

1. Assign each client to the applicable band using their previously approved deterministic investment horizon.
2. These are hard suitability constraints, not target allocations.
3. Bonds, gold and cash must remain nonnegative.
4. Existing risk-category constraints, objective constraints, minimum cash reserves, and maximum forecast-risk limits remain mandatory.
5. Every proposed allocation must satisfy all applicable constraints simultaneously.
6. Validate the feasibility of every generated client profile before simulation. Do not silently relax or bypass constraints.
7. These are project design assumptions, not official Yubi requirements.

## APPROVED - Phase 4: Client IDs and Deterministic Profile Assignment

1. Generate exactly 50 unique client IDs using the format `C001` through `C050`.
2. Assign investment objectives deterministically in the fixed cyclic order `Capital preservation`, `Income`, `Balanced growth`, `Long-term growth`, based on ascending client sequence/ID. This produces 13 Capital preservation, 13 Income, 12 Balanced growth, and 12 Long-term growth clients.
3. Assign investment horizons deterministically in the fixed cyclic order `2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20`, then repeat, based on ascending client sequence/ID. This assigns horizons 2 through 20 with two or three clients at each integer horizon.
4. Preserve the approved risk-category counts: Conservative 12, Moderate 18, Growth 14, Aggressive 6.
5. Use deterministic assignment rules based on client sequence/ID, without random sampling.
6. Keep client profiles identical across baseline and all stress simulation paths.
7. Every client starts with the approved initial capital of $100,000.
8. The exact cyclic objective and horizon orderings are:
   - Objective for ID position `n`: object at index `((n - 1) mod 4)` in `[Capital preservation, Income, Balanced growth, Long-term growth]`.
   - Horizon for ID position `n`: `2 + (((n - 1) mod 19))`.
   Objective and horizon assignments are assigned independently of risk category by these deterministic rules. They must not be claimed statistically independent.

These are project design decisions, not official Yubi requirements.

## APPROVED - Phase 4: Deterministic Risk-Category Assignment for C001–C050

Assign each of the 50 clients one of the four approved risk categories using a fixed, interleaved modular permutation. This decision does not modify or use the approved objective or investment-horizon assignment rules.

1. Let `n` be the one-based numeric position in `C001` through `C050`, so `n = 1` for `C001` and `n = 50` for `C050`.
2. Calculate the zero-based rank `r = ((n - 1) * 3) mod 50`.
3. Assign the category by the fixed rank ranges:

| Rank range | Risk category |
|---|---|
| `0–11` | Conservative |
| `12–29` | Moderate |
| `30–43` | Growth |
| `44–49` | Aggressive |

This permutation is deterministic because `3` is coprime with `50`, so it visits every rank from `0` through `49` exactly once. The resulting counts are exactly 12 Conservative, 18 Moderate, 14 Growth, and 6 Aggressive clients.

Additional rules:

- The algorithm uses only `n`, fixed rank ranges, and arithmetic modulo; it uses no random sampling or seed.
- The algorithm does not require or introduce a dependency.
- The same client ID always receives the same risk category across the baseline and all stress simulation paths.
- The objective and investment-horizon formulas remain unchanged and independent of this category assignment.
- The category mapping must be validated for exact counts and uniqueness before simulation.

This is a project design decision, not an official Yubi requirement.

## APPROVED - Phase 4: Synthetic Dataset Storage Format

Use CSV as the storage format for generated client and market input datasets.

Proposed datasets:

- `clients.csv`
- `baseline_market.csv`
- `warmup_market.csv`
- `stress_equity_crash.csv`
- `stress_inflation.csv`
- `stress_broad_downturn.csv`

Rules:

1. Store generated input datasets under the appropriate existing `data/` directory.
2. Use consistent column names, data types, date/month identifiers, and asset identifiers.
3. Preserve deterministic generation and stable row ordering.
4. Keep baseline and stress datasets separate.
5. Validate schema, uniqueness, missing values, numeric finiteness, and expected row counts when loading datasets.
6. CSV is selected for transparency, portability, and simplicity; it does not prescribe the storage format for all future simulation outputs.
7. Do not introduce a database or additional dependency solely for storing these datasets.

This is a project design decision, not an official Yubi requirement.

## APPROVED - Phase 4: Dataset Integrity and Reproducibility

1. Use SHA-256 checksums to verify generated CSV datasets.
2. Preserve deterministic dataset generation using the approved master seed and independent random streams.
3. Preserve stable row ordering, column ordering, and consistent serialization.
4. Maintain a dataset manifest containing dataset filenames, schema/version information, generation parameters, seed/stream identifiers where applicable, row counts, and SHA-256 checksums.
5. Validate dataset checksums and schemas before simulation execution.
6. Reject corrupted, unexpectedly modified, or schema-invalid datasets with clear errors.
7. Never silently regenerate or overwrite an invalid dataset during simulation startup.
8. Record the Python and dependency versions used for reproducibility.

This is a project engineering decision, not an official Yubi requirement.

## APPROVED - Phase 4: Finalized Month, CSV, and Manifest Specifications

### Month numbering and prices

1. Warm-up observations use months `-36` through `-1`.
2. Initial portfolio valuation and snapshot use month `0`.
3. Simulation observations use months `1` through `24`.
4. Warm-up observations are market history, not portfolio snapshots.
5. Equity, Bonds, Gold, and Cash price indices all start at `100` and retain consistent starting prices across warm-up and all simulation paths.

### Normalized CSV schema

1. Use normalized market data with one row per month and asset.
2. Market fields include month, asset ID, price, simple return, and log return wherever applicable.
3. Use stable column order, types, asset identifiers, and month identifiers.
4. `clients.csv` has exactly 50 rows with IDs `C001` through `C050`.
5. `warmup_market.csv` has 36 observations per asset.
6. Each 24-month market path has 24 observations per asset.
7. Approved filenames are `clients.csv`, `baseline_market.csv`, `warmup_market.csv`, `stress_equity_crash.csv`, `stress_inflation.csv`, and `stress_broad_downturn.csv`.

### Dataset manifest

1. Store the manifest at `data/manifest.json`.
2. Record filenames, schema version, columns, row counts, generation parameters, master seed, stream identifiers, Python/dependency versions, and SHA-256 checksums.
3. Validate checksums and schemas before simulation.
4. Reject corrupted or invalid datasets and never silently regenerate or overwrite them.

### Invalid numeric data

1. Reject NaN, positive or negative infinity, missing required values, non-positive prices, and invalid return values.
2. Do not impute or replace invalid values.

## APPROVED - Phase 4: Final Documentation Reconciliation

The following reconciliation is binding across the synthetic-data design documents:

- `C001` through `C050` are the approved client IDs.
- Risk categories use the approved modular interleaving rule `r = ((n - 1) * 3) mod 50`, with ranks `0–11` Conservative, `12–29` Moderate, `30–43` Growth, and `44–49` Aggressive.
- Objectives use the approved cyclic order by ascending client ID; horizons use `2 + ((n - 1) mod 19)`.

## APPROVED - Phase 4: Final Implementation Policies

These decisions are project-specific implementation policies. They do not alter the official Yubi requirements or previously approved numerical assumptions.

### Rebalancing and allocation optimization

1. Rebalancing is triggered only by the approved 5-percentage-point allocation drift rule.
2. Forecast-risk limits are hard pre-trade approval constraints. They are not independent rebalancing triggers.
3. Use deterministic constrained optimization to minimize squared deviation from target portfolio weights.
4. The optimization objective is subject to all approved category, objective, horizon, cash-reserve, nonnegative-weight, weight-sum, and forecast-risk constraints.
5. Do not use a soft risk penalty. Forecast risk is a hard constraint.

### Execution and accounting

1. The minimum executable order notional is USD 1.00. Any smaller order is omitted rather than executed.
2. Apply a transaction fee of 10 basis points to each executed buy or sell order's gross notional.
3. Monetary values are rounded to USD cents at execution.
4. Rounding must never be used to bypass an allocation, cash, fee, or other compliance constraint.

### Batch atomicity and concurrency

1. Execution uses in-memory staging.
2. Construct the complete proposed batch on a staged portfolio state, validate the entire batch, and commit all staged changes together only after every check passes.
3. If any check fails, commit nothing to the real portfolio state.
4. Execute client portfolios sequentially. Do not introduce concurrent or parallel portfolio mutation.

### Numeric and metric policies

1. The weight-sum numerical tolerance is `1e-8`.
2. Undefined metrics, including Sharpe ratio when volatility is zero, are represented as `null`, not zero.

### Batch identity and duplicate handling

1. Batch IDs are deterministic and include the client ID, scenario ID, and simulation month.
2. A duplicate batch must be rejected or returned/treated as already processed.
3. A duplicate batch must never execute its orders twice.

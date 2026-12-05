# Development Log

## 2026-12-04 - Phase 3: System Architecture and Data Models

**Status:** Architecture proposal prepared; awaiting user review. No implementation work was performed.

### Work Performed

- Read `docs/requirements.md`, `docs/technical_decisions.md`, and this development log before designing.
- Added `docs/architecture.md` with a proposed high-level architecture, Mermaid information-flow diagram, responsibilities and contracts for all eight agents, deterministic versus analytical behavior, and conceptual definitions for Client, RiskProfile, Asset, MarketData, Portfolio, Holding, TradeOrder, ComplianceResult, and MonthlyPortfolioSnapshot.
- Documented model relationships and proposed controls for suitability, duplicate execution, negative holdings, invalid allocations, and state ordering/concurrency.
- Mapped the proposal to the existing `src/` project folders and listed unresolved design decisions with trade-offs.
- Preserved approved requirements and numerical values. New architecture choices are explicitly marked proposed and are not approved by this log.

### Decisions and Validation

- `docs/technical_decisions.md` remains unchanged because no proposed architecture choice was approved in this phase.
- No application code was written, no dependencies were installed, and no runtime tests were run.
- Editor diagnostics reported no errors in `docs/architecture.md`.

### Files Changed

- `docs/architecture.md` - new Phase 3 architecture and data-model proposal.
- `docs/development_log.md` - this Phase 3 activity record.

## 2026-12-04 - Phase 3 Architecture Review Corrections

**Status:** Review findings incorporated into the architecture proposal; newly described control choices remain proposals awaiting human approval.

- Added a month-zero portfolio initialization workflow before the 24 simulated months and explicitly accounted for a month-zero snapshot plus snapshots for months 1–24 for every client (1,250 client-month snapshots total).
- Clarified that the 5-percentage-point target drift is the confirmed rebalance trigger; risk-triggered rebalancing is an unapproved proposal and is not enabled.
- Proposed validation of the complete rebalance batch and atomic all-or-none commit. The atomic policy awaits approval; the transaction mechanism remains unresolved.
- Distinguished forecast annualized risk, used against category forecast-risk ceilings, from realized risk calculated from simulated portfolio returns.
- Expanded the compliance gate into explicit identity, asset, price, order-field, freshness, duplicate order/batch, shorting/leverage, projected cash and fee affordability, allocation, forecast-risk, and objective/horizon suitability checks. The objective/horizon mapping remains unresolved; fail-closed behavior is a proposal.
- Specified positive finite market-price checks and proposed pre-simulation synthetic warm-up observations for risk calculations. Warm-up length and minimum observation count remain unspecified; proposed handling marks insufficient risk data unavailable and rejects batches that require it.
- Clarified that fees use the approved 10 basis points of gross traded notional and are included in affordability checks; per-order versus per-batch fee application remains unresolved.
- Ran document diagnostics on `docs/architecture.md` and `docs/development_log.md`; no errors were reported. No application code, dependencies, or runtime tests were involved.
- `docs/technical_decisions.md` and `docs/requirements.md` were not modified.

## 2026-12-04 - Phase 4: Synthetic Client and Market Data Design

**Status:** Design proposal prepared; awaiting user review. No implementation work was performed.

### Work Performed

- Read `docs/requirements.md`, `docs/architecture.md`, `docs/technical_decisions.md`, and the existing development log before preparing this phase.
- Added `docs/data_design.md` with proposed designs for 50 synthetic client profiles and 24-month synthetic market data.
- Preserved the approved client distribution of 12 Conservative, 18 Moderate, 14 Growth, and 6 Aggressive profiles.
- Proposed a deterministic objective and horizon assignment method that does not assume a one-to-one mapping between objectives and risk categories.
- Proposed multivariate log-return market generation for Equity, Bonds, Gold, and Cash, with separate warm-up observations and named stress-scenario structures.
- Defined proposed validation, reproducibility, future-information, provenance, schema, workflow, and edge-test controls.

### Decisions and Validation

- `docs/requirements.md` was not modified.
- `docs/technical_decisions.md` remains unchanged because the proposed parameters and methods have not been approved.
- No application code was written and no dependencies were installed.
- Proposed values for seeds, correlation, warm-up observations, stress shocks, objective/horizon assignment, and storage remain unresolved and are explicitly labeled for review.
- No synthetic output or performance result is fabricated; this phase contains design proposals and illustrative schema values only.

### Files Changed

- `docs/data_design.md` - Phase 4 synthetic client and market data design proposal.
- `docs/development_log.md` - Phase 4 activity record.

## 2026-12-04 - Phase 4 Data Design Review Corrections

**Status:** Requested corrections incorporated; the design remains proposed and awaits human approval. No implementation work was performed.

### Corrections Applied

- Clarified that the annual 7%/18%, 3.5%/6%, 4%/15%, and 2%/0.5% return and volatility values are approved project design assumptions, not official Yubi parameters.
- Replaced the old plain log-drift convention with a clearly labeled variance-adjusted proposal:
  `monthly log drift = (ln(1 + annual arithmetic return) - 0.5 × annual volatility²) / 12`.
  The formula's annual-versus-log-growth assumptions are documented for approval.
- Replaced ordinal-modulo objective assignment with deterministic objective interleaving across category blocks. The resulting proposal distributes objectives as 13 Capital Preservation, 13 Income, 12 Balanced Growth, and 12 Long-Term Growth clients, with exact per-category counts recorded in `docs/data_design.md`.
- Clarified that historical warm-up data may support risk estimation, but future simulation months cannot be visible to earlier decisions. Month-zero use of warm-up evidence requires an explicitly approved rule, and insufficient history must remain unavailable rather than fabricated.
- Clarified Cash representation: `Portfolio.cash_balance` is the authoritative cash balance, the synthetic Cash index supplies a return series, the balance compounds with that return, and Cash is not stored or counted as a separate holding.
- Clarified that deterministic client formulas do not require random sampling or a `client_seed`. Any future random client generation would require separate approval.
- Removed stale wording that implied either client seeding or approval of the proposed formulas.

### Decisions and Validation

- `docs/requirements.md` and `docs/architecture.md` were not modified.
- `docs/technical_decisions.md` remains unchanged.
- No application code was written and no dependencies were installed.
- The requested corrections remain proposals until explicitly approved.

### Files Changed

- `docs/data_design.md` - corrected Phase 4 client, market, Cash, warm-up, and reproducibility design.
- `docs/development_log.md` - recorded these review corrections.

## 2026-12-04 - Phase 4 Final Data Design Clarifications

**Status:** Final focused clarification revision completed; the design remains proposed and awaits human review. No implementation work was performed.

### Corrections Applied

- Clarified **PROPOSED** month-zero risk use: the 36-month warm-up dataset may support historical covariance and volatility estimation, but month-zero allocation may use it only after the historical-risk rule is approved. No future simulation observation may be exposed. Insufficient history must mark risk unavailable and must not bypass the risk or compliance gate.
- Clarified **PROPOSED** volatility convention: annual volatility inputs are treated as annualized log-return standard deviation for monthly generation and portfolio forecast-risk calculations. Simple-return volatility and log-return volatility are not identical and must not be mixed silently.
- Clarified **PROPOSED** arithmetic stress conversion: `adjusted_log_return = base_log_return + ln(1 + shock)`, with every shock required to be greater than -1. Stress overlays or datasets must leave baseline observations unchanged.
- Clarified **PROPOSED** independent random streams for baseline, warm-up, and each stress scenario. Actual seed values remain unresolved, and changing a stress scenario must not change baseline market observations. **SUPERSEDED:** the later approved stress-stream amendment requires common baseline and warm-up observations and prohibits independent stress-scenario random market streams.
- Added client ID format to the unresolved approval decisions.

### Decisions and Validation

- `docs/requirements.md` and `docs/architecture.md` were not modified.
- `docs/technical_decisions.md` remains unchanged.
- No application code was written and no dependencies were installed.
- All added conventions remain proposals until explicitly approved.

### Files Changed

- `docs/data_design.md` - final focused month-zero risk, volatility, stress, random-stream, and ID-format clarifications.
- `docs/development_log.md` - recorded the final data-design review corrections.

## 2026-12-04 - Phase 4 Data Design Stream Clarification

**Status:** Two focused documentation corrections incorporated; no implementation work was performed.

### Corrections Applied

- Updated Section D2, step 5, to require an independent random stream for baseline observations, a separate independent random stream for warm-up observations, and one independent random stream per named stress scenario. **SUPERSEDED:** later approval changed this to no independent stress-scenario market streams; all stress paths reuse baseline observations.
- Updated the Section D4 explanation for the 24-month minimum risk observation count to describe it as a two-year historical sample that provides a consistent observation window for risk estimation.

### Decisions and Validation

- No other content in `docs/data_design.md` was changed.
- `docs/requirements.md`, `docs/architecture.md`, and `docs/technical_decisions.md` were not modified.
- No application code was written and no dependencies or runtime tests were involved.

## 2026-12-04 - Phase 4 Approved Random Seed Strategy

**Status:** APPROVED. The Phase 4 random seed strategy decision has been recorded; no implementation work was performed.

### Approved Decision

- Master market seed: `42`.
- Independent deterministic random streams are derived for baseline observations, warm-up observations, and each named stress scenario. **SUPERSEDED:** the later approved amendment retains independent streams only for baseline and warm-up observations and requires stress paths to reuse baseline observations.
- Stream seeds are derived using SHA-256 with the master seed and a unique stream identifier.
- Python's built-in `hash()` is not used for seed derivation.
- Client generation remains deterministic and does not require a random seed.

### Files Changed

- `docs/technical_decisions.md` - recorded the approved random seed strategy.
- `docs/development_log.md` - recorded the approval and its scope.

## 2026-12-04 - Phase 4 Approved Asset Return Correlation Strategy

**Status:** APPROVED. The fixed asset return correlation strategy has been recorded; no implementation work was performed.

### Approved Decision

- A fixed correlation matrix is used for Equity, Bonds, Gold, and Cash.
- Approved matrix:

|  | Equity | Bonds | Gold | Cash |
|---|---:|---:|---:|---:|
| Equity | 1.00 | 0.10 | 0.15 | 0.00 |
| Bonds | 0.10 | 1.00 | 0.05 | 0.00 |
| Gold | 0.15 | 0.05 | 1.00 | 0.00 |
| Cash | 0.00 | 0.00 | 0.00 | 1.00 |

- The matrix represents project simulation assumptions, not official Yubi requirements.
- The matrix must be validated as symmetric and positive definite before standard Cholesky decomposition.
- Validation failures raise a clear error, with no silent modification of the approved matrix.
- Fixed correlations provide transparency, reproducibility, and easier testing.

### Files Changed

- `docs/technical_decisions.md` - recorded the approved asset return correlation strategy.
- `docs/development_log.md` - recorded the approval and its scope.

## 2026-12-04 - Phase 4 Approved Warm-up History and Risk Calculation

**Status:** APPROVED. The warm-up history length and risk calculation decision has been recorded; no implementation work was performed.

### Approved Decision

1. Generate 36 months of synthetic warm-up market data before the 24-month simulation.
2. Use the latest 24 valid monthly return observations to calculate annualized portfolio volatility.
3. Make warm-up history available at month zero for initial risk evaluation.
4. If fewer than 24 valid observations are available, mark risk as unavailable.
5. Block trades requiring risk approval when risk is unavailable. Never bypass the risk gate.

These are project design decisions, not official Yubi requirements.

### Files Changed

- `docs/technical_decisions.md` - recorded the approved warm-up history length and risk calculation strategy.
- `docs/development_log.md` - recorded the approval and its scope.

## 2026-12-04 - Phase 4 Approved Portfolio Risk Calculation Method

**Status:** APPROVED. The portfolio risk calculation method has been recorded; no implementation work was performed.

### Approved Decision

1. Forecast portfolio risk will use a fixed covariance matrix derived from the approved annual asset volatility assumptions and fixed correlation matrix.
2. Forecast portfolio variance is calculated using asset weights and the covariance matrix; portfolio volatility is the square root of portfolio variance.
3. The forecast covariance matrix will not be estimated or replaced using simulated historical returns.
4. Forecast risk is kept separate from realized risk.
5. Realized portfolio volatility is calculated using the latest 24 valid monthly historical return observations, as approved in the warm-up history decision.
6. Forecast risk is used for pre-trade risk-limit checks; realized risk is used for historical monitoring and reporting.
7. If required inputs or sufficient historical observations are unavailable, risk is reported as unavailable rather than bypassing a risk check.

These are project design decisions, not official Yubi requirements.

### Files Changed

- `docs/technical_decisions.md` - recorded the approved portfolio risk calculation method.
- `docs/development_log.md` - recorded the approval and its scope.

## 2026-12-04 - Phase 4 Approved Cash Return Convention

**Status:** APPROVED. The cash return convention has been recorded; no implementation work was performed.

### Approved Decision

1. Cash has an annual arithmetic expected return of 2%.
2. Cash has an annual volatility assumption of 0.5%.
3. Monthly cash returns are generated consistently with the already approved synthetic market return model and monthly log-return drift formula.
4. Cash returns use the approved cash correlation values in the fixed correlation matrix.
5. Cash balance must never become negative.
6. The approved minimum cash reserve for each client risk category is enforced during allocation and trade execution.
7. Cash is represented only by `Portfolio.cash_balance`; no duplicate cash holding is created and cash is not counted twice in portfolio valuation.

These are project design assumptions, not official Yubi requirements.

### Files Changed

- `docs/technical_decisions.md` - recorded the approved cash return convention.
- `docs/development_log.md` - recorded the approval and its scope.

## 2026-12-04 - Phase 4 Approved Stress Scenarios and Shock Magnitudes

**Status:** APPROVED. The stress scenarios and shock magnitudes have been recorded; no implementation work was performed.

### Approved Decision

Three deterministic stress scenarios are approved:

| Scenario | Equity | Bonds | Gold | Cash |
|---|---:|---:|---:|---:|
| Equity market crash | -30% | -5% | +5% | 0% |
| Inflation shock | -10% | -12% | +15% | -1% |
| Broad market downturn | -20% | -10% | -5% | 0% |

Implementation rules:

1. Treat each value as a one-time monthly simple-return shock applied to the corresponding baseline asset return.
2. Convert each shock to log-return space using `adjusted_log_return = base_log_return + ln(1 + shock)`.

These are project design decisions, not official Yubi requirements.

### Files Changed

- `docs/technical_decisions.md` - recorded the approved stress scenarios and shock magnitudes.
- `docs/development_log.md` - recorded the approval and its scope.

## 2026-12-04 - Phase 4 Approved Stress Scenario Execution Method

**Status:** APPROVED. The stress scenario execution method has been recorded; no implementation work was performed.

### Approved Decision

1. Run four separate 24-month simulation paths:

   - Baseline path without stress shocks.
   - Equity market crash path.
   - Inflation shock path.
   - Broad market downturn path.

2. Each stress path uses its corresponding approved stress scenario and applies its shock once during that path.
3. Keep the baseline market dataset unchanged.
4. Use the previously approved independent deterministic random streams for baseline, warm-up, and each stress scenario. **SUPERSEDED:** use independent streams only for baseline and warm-up observations; stress paths reuse baseline observations.
5. Compare portfolio performance, forecast risk, realized risk, compliance outcomes, and trade behavior across the paths.
6. Do not mix stress shocks into the baseline path.
7. The exact stress month and whether the shock is applied before or after that month's portfolio valuation remain unresolved and are not approved here.

These are project design decisions, not official Yubi requirements.

### Files Changed

- `docs/technical_decisions.md` - recorded the approved stress scenario execution method.
- `docs/development_log.md` - recorded the approval and its scope.

## 2026-12-04 - Phase 4 Approved Stress Month and Shock Timing

**Status:** APPROVED. The stress month and shock timing have been recorded; no implementation work was performed.

### Approved Decision

1. Apply each of the three approved stress scenarios in simulation Month 12.
2. Apply the shock to the corresponding asset's baseline monthly return before Month 12 portfolio valuation.
3. Use the shocked market prices/returns for Month 12 valuation and subsequent trading decisions.
4. Months 1–11 use normal baseline market conditions; Months 13–24 continue using the scenario's market path after the Month 12 shock.
5. Apply each scenario independently in its own simulation path. Do not modify the baseline path.
6. Keep the approved independent deterministic random streams and stress shock magnitudes unchanged. **SUPERSEDED IN PART:** the later amendment keeps independent streams for baseline and warm-up observations, but stress magnitudes and Month 12 timing remain approved and unchanged; stress paths reuse baseline observations and do not generate independent stress-market streams.

These are project design decisions, not official Yubi requirements.

### Files Changed

- `docs/technical_decisions.md` - recorded the approved stress month and shock timing.
- `docs/development_log.md` - recorded the approval and its scope.

## 2026-12-04 - Phase 4 Approved Client Investment Objective Assignment

**Status:** APPROVED. The client investment objective assignment strategy has been recorded; no implementation work was performed.

### Approved Decision

1. The four objectives are:

   - Capital preservation
   - Income
   - Balanced growth
   - Long-term growth

2. Objectives are assigned as evenly as possible across all 50 clients.
3. The assignment is deterministic and reproducible based on stable client IDs, without randomness.
4. Objectives are assigned independently of risk category and investment horizon.
5. No one-to-one mapping is assumed between investment objectives and risk categories.
6. The assignment rule is consistent across the baseline and all stress simulation paths.

This is a project design decision, not an official Yubi requirement.

### Files Changed

- `docs/technical_decisions.md` - recorded the approved client investment objective assignment strategy.
- `docs/development_log.md` - recorded the approval and its scope.

## 2026-12-04 - Phase 4 Approved Client Investment Horizon Assignment

**Status:** APPROVED. The client investment horizon assignment strategy has been recorded; no implementation work was performed.

### Approved Decision

1. Each of the 50 clients is assigned an investment horizon between 2 and 20 years, inclusive.
2. Horizons are distributed as evenly as possible across the available integer values.
3. The assignment is deterministic and reproducible based on stable client IDs, without randomness.
4. Horizons are assigned independently of risk category and investment objective.
5. Each client's horizon remains identical across the baseline and all stress simulation paths.
6. The previously approved risk-category distribution and objective assignment are unchanged.

This is a project design decision, not an official Yubi requirement.

### Files Changed

- `docs/technical_decisions.md` - recorded the approved client investment horizon assignment strategy.
- `docs/development_log.md` - recorded the approval and its scope.

## 2026-12-05 - Phase 4 Approved Client Suitability Evaluation

**Status:** APPROVED. The client suitability evaluation decision has been recorded; no implementation work was performed.

### Approved Decision

Every proposed allocation and trade is evaluated using three factors:

1. **Risk category:** The portfolio must satisfy the client's approved asset allocation constraints and maximum forecast-risk limit.
2. **Investment objective:** The proposed allocation must satisfy objective-specific suitability rules.
3. **Investment horizon:** The proposed allocation must satisfy horizon-specific suitability rules.

Additional rules:

- Suitability evaluation is deterministic and rule-based.
- The Compliance Agent rejects unsuitable trades before execution.
- Financial affordability alone does not establish suitability.
- An LLM or subjective AI judgment is not used as the final compliance authority.
- Exact objective-to-allocation and horizon-to-allocation thresholds remain unresolved and will be decided separately.

This is a project design decision, not an official Yubi requirement.

### Files Changed

- `docs/technical_decisions.md` - recorded the approved client suitability evaluation decision.
- `docs/development_log.md` - recorded the approval and its scope.

## 2026-12-05 - Correction to Decision 12: Investment Objective Allocation Constraints

**Status:** APPROVED CORRECTION. Decision 12's objective allocation constraints have been corrected; no implementation work was performed.

### Corrected Decision 12

The following hard suitability constraints apply:

| Investment objective | Maximum equity | Minimum bonds | Minimum cash |
|---|---|---|---|
| Capital preservation | 30% | 35% | 15% |
| Income | 50% | 25% | 10% |
| Balanced growth | 70% | 10% | 10% |
| Long-term growth | 90% | 5% | 5% |

Rules:

1. All objective-specific minimum equity requirements are removed.
2. Gold allocation remains nonnegative.
3. All four asset allocations must sum to 100%.
4. Existing risk-category limits and minimum cash reserves remain mandatory.
5. Objective-specific limits remain hard constraints.
6. These thresholds are project design assumptions, not official Yubi requirements.
7. This correction resolves the known Conservative/Long-term-growth equity conflict, but all client constraint intersections must still be validated before simulation.

This is recorded as a correction to Decision 12, not as a new independent decision.

### Files Changed

- `docs/technical_decisions.md` - corrected Decision 12 by replacing objective minimum equity requirements with maximum equity limits and removing minimum equity requirements.
- `docs/development_log.md` - recorded the Decision 12 correction and retained the correction scope.

## 2026-12-05 - Phase 4 Approved Investment Horizon Suitability Constraints

**Status:** APPROVED. The investment horizon suitability constraints have been recorded; no implementation work was performed.

### Approved Decision

The following hard maximum-equity constraints apply:

| Investment horizon | Maximum equity |
|---|---|
| 2–5 years | 20% |
| 6–10 years | 40% |
| 11–15 years | 60% |
| 16–20 years | 80% |

Rules:

1. Each client is assigned to the applicable band using their previously approved deterministic investment horizon.
2. These are hard suitability constraints, not target allocations.
3. Bonds, gold and cash remain nonnegative.
4. Existing risk-category constraints, objective constraints, minimum cash reserves, and maximum forecast-risk limits remain mandatory.
5. Every proposed allocation must satisfy all applicable constraints simultaneously.
6. Feasibility of every generated client profile must be validated before simulation; constraints must not be silently relaxed or bypassed.
7. These are project design assumptions, not official Yubi requirements.

### Files Changed

- `docs/technical_decisions.md` - recorded the approved investment horizon suitability constraints.
- `docs/development_log.md` - recorded the approval and its scope.

## 2026-12-05 - Phase 4 Approved Client IDs and Deterministic Profile Assignment

**Status:** APPROVED. The client ID and deterministic profile assignment strategy has been recorded; no implementation work was performed.

### Approved Decision

1. Exactly 50 unique client IDs are generated using `C001` through `C050`.
2. Investment objectives use the fixed cyclic order `Capital preservation`, `Income`, `Balanced growth`, `Long-term growth`, based on ascending client sequence/ID. This produces 13 Capital preservation, 13 Income, 12 Balanced Growth, and 12 Long-Term Growth clients.
3. Investment horizons use the fixed cyclic order `2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20`, then repeat, based on ascending client sequence/ID. Each integer horizon has two or three clients.
4. The approved risk-category counts remain Conservative 12, Moderate 18, Growth 14, and Aggressive 6.
5. Assignment rules are deterministic and use client sequence/ID without random sampling.
6. Client profiles remain identical across baseline and all stress simulation paths.
7. Every client starts with $100,000 in initial capital.
8. Exact cyclic ordering is documented for reproducibility:
   - Objective at ID position `n`: object at index `((n - 1) mod 4)` in `[Capital preservation, Income, Balanced Growth, Long-Term Growth]`.
   - Horizon at ID position `n`: `2 + ((n - 1) mod 19)`.


## 2026-12-05 - Final Synthetic-Data Documentation Reconciliation

**Status:** Documentation reconciled to the approved Phase 4 design decisions. No implementation, code, dependency, or other file change was performed.

### Recorded reconciliation

- Month numbering is finalized as warm-up `-36` through `-1`, initial portfolio/snapshot month `0`, and simulation months `1` through `24`.
- All asset indices start at 100 consistently across warm-up and simulation paths.
- Market CSV inputs use normalized one-row-per-month-and-asset data, stable columns/types/identifiers, exactly 50 client rows, 36 warm-up observations per asset, and 24 observations per asset per 24-month path.
- `data/manifest.json` is the manifest location. It records filenames, schema version, columns, row counts, generation parameters, master seed, stream IDs, Python/dependency versions, and SHA-256 checksums.
- Forecast covariance is annual and calculated as `Sigma[i,j] = correlation[i,j] * annual_volatility[i] * annual_volatility[j]`. Forecast variance is `weights.T @ Sigma @ weights`; forecast volatility is square-root variance with no 12-factor adjustment.
- Realized volatility uses simple monthly portfolio returns and sample standard deviation of the latest 24 valid observations multiplied by `sqrt(12)`. Month-zero is warm-up-based hypothetical risk; fewer than 24 valid observations makes risk unavailable and blocks risk-required trades.
- The stress-stream amendment is explicit: baseline and warm-up observations are shared by all paths; all stress paths reuse baseline market observations and apply only their own Month 12 shock. Independent stress-scenario random market streams are not used. This isolates each shock and improves comparability, while baseline observations remain unchanged.
- Shock adjustment is multiplicative: `adjusted_log_return = baseline_log_return + ln(1 + shock)` and `adjusted_simple_return = (1 + baseline_simple_return) * (1 + shock) - 1`. Shock values less than or equal to `-1` are rejected.
- Invalid numeric values are rejected without imputation or silent repair.

### Scope

- `docs/data_design.md`, `docs/technical_decisions.md`, `docs/development_log.md`, `docs/requirements.md`, and `docs/architecture.md` were reconciled.
- Official Yubi requirements remain separated from project-specific approved assumptions.
- No implementation code or dependencies were changed.

## 2026-12-05 - Approved Final Implementation Policies

**Status:** APPROVED. The remaining implementation policies below are project-specific decisions; no implementation code or numerical assumptions from prior sections were changed.

### Approved decisions

1. Rebalancing is triggered only by the approved 5-percentage-point allocation drift rule. Forecast-risk limits remain hard trade-approval constraints and are not independent rebalancing triggers.
2. Allocation uses deterministic constrained optimization that minimizes squared deviation from approved target portfolio weights.
3. The optimization is subject to every approved category, objective, horizon, cash-reserve, nonnegative-weight, weight-sum, and forecast-risk constraint.
4. No soft risk penalty is used; forecast risk is a hard constraint.
5. The minimum executable order notional is USD 1.00; smaller orders are omitted.
6. Fees are 10 basis points of each executed buy or sell order's gross notional.
7. Execution uses in-memory staging: build and validate the complete batch against a staged portfolio state, then commit all staged changes together. Any failed check commits nothing.
8. The weight-sum numerical tolerance is `1e-8`. Monetary values are rounded to USD cents at execution without using rounding to bypass compliance constraints.
9. Undefined metrics, including Sharpe ratio when volatility is zero, are represented as `null`, not zero.
10. Batch IDs are deterministic and include client ID, scenario ID, and simulation month. Duplicate batches are rejected or treated as already processed and never execute twice.
11. Client portfolios execute sequentially. No concurrent or parallel portfolio mutation is introduced.

### Scope

- `docs/technical_decisions.md` records these decisions canonically.
- `docs/requirements.md` and `docs/architecture.md` are updated only for consistency with the approved implementation policies.
- Official Yubi requirements and previously approved numerical assumptions remain unchanged.
- No implementation code or dependencies were changed, and the optimizer itself has not been implemented or proven feasible.

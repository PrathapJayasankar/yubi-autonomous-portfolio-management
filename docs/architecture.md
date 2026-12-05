# System Architecture and Data Models

**Phase:** 3 - proposal for review
**Status:** Architecture proposal reconciled with approved Phase 4 synthetic-data decisions; implementation choices remain governed by the unresolved list.

This document uses `docs/requirements.md` as the source of truth. It separates approved baseline requirements from proposed design choices. It is an architecture description, not application code.

## 1. Approved Baseline

The system is a simulation-only multi-agent portfolio manager for 50 synthetic client accounts and 24 simulated months. The approved objective is zero compliance breaches and zero unsuitable trades. The system uses four initially available asset classes: Equity, Bonds, Gold, and Cash. It uses the approved category distribution, deterministic profile assignments, targets, cash minimums, equity caps, and annual risk ceilings documented in the requirements baseline.

Other approved project assumptions relevant to this design include `$100,000` initial capital per account, no external cash flows, fractional holdings, monthly review, a 5-percentage-point target drift trigger, and 10 basis points transaction cost on executed trades. The 5-percentage-point target drift is the confirmed rebalancing trigger. Forecast-risk limits are hard trade-approval constraints and are not independent rebalancing triggers. Synthetic client and market data use approved deterministic assignments and the master seed 42.

Project-specific approved implementation policies are: deterministic constrained optimization minimizing squared deviation from target weights with forecast risk as a hard constraint; USD 1.00 minimum executable order notional; 10 basis-point fees on each executed order; in-memory staged atomic batches; USD-cent execution rounding with `1e-8` weight-sum tolerance; `null` for undefined metrics; deterministic scenario/client/month batch IDs; and sequential client execution.

## 2. High-Level Architecture

The design has five layers:

1. **Inputs:** deterministic synthetic client profiles and monthly synthetic market data.
2. **Analysis:** the eight agents turn those inputs and the portfolio state into policy, allocations, risk results, and proposals.
3. **Control:** the compliance gate validates the complete proposed rebalance batch against client rules and the projected portfolio state.
4. **Simulation state:** the execution simulator uses approved in-memory staging to apply all trades in an approved batch together or apply none, and records auditable results.

The Orchestrator controls the order of work with an approved sequential coordinator. It establishes and snapshots all portfolios at month zero before advancing through months 1â€“24, calls agents through explicit input/output objects, and prevents unapproved execution paths. It processes client portfolios sequentially and does not introduce concurrent or parallel portfolio mutation. Keeping the dashboard outside the decision path makes it impossible for a display action to bypass compliance.

```mermaid
flowchart TD
		ClientSeed[Fixed-seed client profile generator] --> ClientStore[Client profiles]
		MarketSeed[Fixed-seed synthetic market generator] --> MarketData[Monthly market data]
		ClientStore --> ProfileAgent[Client Profiling Agent]
		MarketData --> MarketAgent[Market Analysis Agent]
		ProfileAgent --> Policy[Validated client policy]
		MarketAgent --> Analytics[Returns, covariance and market measures]

		Orchestrator[Orchestrator: monthly workflow] --> ProfileAgent
		Orchestrator --> MarketAgent
		Policy --> Allocator[Portfolio Allocation Agent]
		Analytics --> Allocator
		PortfolioState[Current portfolio state and version] --> Monitor[Portfolio Monitoring Agent]
		Policy --> Monitor
		Monitor --> Trigger[Confirmed trigger: drift at least 5 percentage points]
		Trigger --> Allocator
		Allocator --> Candidate[Target weights and proposed rebalance batch]
		Candidate --> RiskAgent[Risk Management Agent]
		Analytics --> RiskAgent
		Policy --> RiskAgent
		PortfolioState --> RiskAgent
		RiskAgent --> RiskEvidence[Risk assessment]
		Candidate --> Compliance[Compliance Agent: batch hard gate]
		RiskEvidence --> Compliance
		Policy --> Compliance
		PortfolioState --> Compliance
		Compliance -->|Approved batch only| Execution[Trade Execution Agent: atomic commit]
		Compliance -->|Rejected with reasons| Rejections[Rejected batch/order records]
		Execution -->|All trades committed or none| Ledger[Executed transaction ledger]
		Execution --> PortfolioState
		PortfolioState --> Snapshot[Month 0 plus months 1â€“24 snapshots]
		Ledger --> Snapshot
		Snapshot --> Monitor
		Snapshot --> Reporting[Reporting and metrics]
		Rejections --> Reporting
		Ledger --> Reporting
		Reporting --> Dashboard[Read-only dashboard]
```

## 3. Agent Responsibilities and Contracts

Every agent receives explicit data and returns a result object. Agents do not call the broker, network services, or hidden mutable global state. The only component allowed to mutate simulated holdings is the Trade Execution Agent, and it accepts only a passing batch ComplianceResult bound to the exact batch and portfolio version. Execution uses in-memory staged atomic batches: construct and validate the complete batch, then commit all changes together or commit none.

| Agent | Inputs | Output | Responsibility and boundary |
|---|---|---|---|
| **Client Profiling Agent** | Synthetic client record and approved risk-category policy | Validated client policy | Resolves category targets, cash minimum, equity cap, forecast-risk ceiling, approved objective constraints, and approved horizon constraints. It uses C001â€“C050 and deterministic approved profile assignments. It does not choose trades. |
| **Market Analysis Agent** | Synthetic prices and returns through the current month, plus approved warm-up history | Market analytics with observation count and sufficiency status | Calculates simple-monthly-return realized observations and fixed annual forecast covariance/risk inputs. Warm-up is 36 observations; the latest 24 valid observations govern realized risk. |
| **Portfolio Allocation Agent** | Client policy, market analytics, current portfolio, and targets | Proposed target weights and order proposals | Uses deterministic constrained optimization minimizing squared deviation from target weights, with every approved category, objective, horizon, cash-reserve, and forecast-risk constraint enforced as hard constraints. It uses no soft risk penalty and cannot change or approve a portfolio. |
| **Risk Management Agent** | Current portfolio, market analytics, client limits, historical snapshots, and proposed batch | Forecast risk, realized risk, projected risk, and risk evidence | Reports forecast volatility from expected returns/covariance separately from realized volatility/drawdown measured from actual simulated portfolio returns. Calculates projected post-batch risk and stress loss when scenario inputs exist. It supplies evidence to Compliance; it cannot waive a client limit. |
| **Compliance Agent** | Client policy, proposed batch and its orders, projected state, risk evidence, market prices, portfolio version, and execution ledgers | One batch ComplianceResult with per-rule outcomes | Applies approved category, objective, horizon, forecast-risk, affordability, freshness, uniqueness, and shorting checks. Each applicable approved rule must pass before execution.
| **Trade Execution Agent** | Proposed batch plus its passing batch ComplianceResult and matching portfolio version | All-or-none execution result, records, and updated state | Revalidates approval/batch identity and current version, stages and simulates every fill and fee, and commits all changes together or none. Fees are 10 basis points of each executed order's gross notional. It has no real broker adapter. |
| **Portfolio Monitoring Agent** | Monthly snapshot, target policy, and risk metrics | Monitor result and confirmed drift trigger | Measures current weights and flags the confirmed rebalance trigger only when target drift is at least 5 percentage points. Forecast risk is not a rebalancing trigger. It proposes no direct state mutation. |
| **Orchestrator** | Run configuration, profiles, market data, and agent interfaces | Run state, month results, and final report inputs | Enforces the simulation sequence for all clients and 24 months, carries explicit state versions, and routes rejected and approved paths separately. It cannot bypass Compliance. |

### Information Flow

1. **Month zero, profile and market setup:** Generate C001â€“C050 and the approved deterministic profiles. Generate warm-up months -36 through -1 and the 24-month baseline path; warm-up does not become portfolio history or a snapshot.
2. **Month zero, initial portfolios:** Establish each portfolio from its approved category target and $100,000 initial capital using month-zero prices, all starting at 100. Validate cash, nonnegative weights, category constraints, objective constraints, horizon constraints, and value conservation.
3. **Month-zero snapshot:** Calculate and store 50 month-zero snapshots. Reconstruct hypothetical simple portfolio returns from initial weights and the latest 24 warm-up observations for a clearly labeled warm-up-based realized-risk estimate. Actual realized simulated history is unavailable until subsequent portfolio returns exist.
4. **Each month 1â€“24:** Apply that month's synthetic returns, calculate market marks and portfolio value, update realized performance/risk, and have Monitoring check allocation drift. The confirmed rebalance trigger is drift of at least 5 percentage points. A risk-triggered rebalance is a separate unapproved proposal and is not enabled.
5. If the confirmed trigger fires, Allocation creates the complete proposed rebalance batch. Risk Management evaluates its projected portfolio. Compliance validates all orders together against the full projected state, and returns one batch decision with per-rule results.
6. A rejected batch is recorded with reasons and no order in it executes. An approved batch is sent to simulated execution, which commits every order together or none. A stale/duplicate batch or any failed boundary check has no portfolio mutation.
7. Record a snapshot for every client after each month's market application and any committed batch. After month 24, reports consume month-zero and all 24 monthly snapshots, plus the execution and rejection ledgers.

## 4. Deterministic and Analytical Behavior

**Must be deterministic for the same inputs and run configuration:**

- Client IDs, profile fields, and objective assignment once its rule is approved.
- Synthetic data generation with a fixed seed and fixed model parameters.
- Portfolio valuation, allocation weights, return and risk formulas, and limit comparisons.
- Compliance decisions, rejection reasons, order identifiers, and duplicate checks.
- Simulated fills, fee arithmetic, transaction records, monthly workflow ordering, and reports.
- Any optimizer result, if an optimizer is eventually selected, for the same inputs and configuration.

**Analytical components:** Market analysis interprets generated returns/covariance; allocation balances return and risk within constraints; Risk Management estimates projected portfolio risk; Monitoring evaluates drift and risk signals. These are analytical calculations, not nondeterministic AI authority. Their implementation should produce repeatable outputs for identical inputs. The objective, method, and parameters are not approved merely by being described here.

## 5. Conceptual Data Models

These are proposed model responsibilities and fields, not Python class declarations. Fields marked as derived should be calculated rather than stored as an independent source of truth where practical.

### Client

- **Identity:** stable synthetic `client_id`.
- **Profile:** investment objective, risk-profile reference, and investment horizon in years.
- **Capital:** initial capital, approved as `$100,000` per account, and the no-external-cash-flow simulation condition.
- **Restrictions:** any client-specific constraints that are approved in addition to category rules. Unknown concentration values must remain unset rather than guessed.
- **Audit metadata:** profile-generation/run identifier and deterministic objective-assignment evidence.

All four asset classes are initially available to every client. The 50 clients use C001â€“C050, the approved 12/18/14/6 category distribution, the approved cyclic objective and horizon assignments, and the approved modular risk-category formula.

### RiskProfile

- **Identity:** stable category identifier and category name: Conservative, Moderate, Growth, or Aggressive.
- **Allocation policy:** target weights for Equity, Bonds, Gold, and Cash.
- **Limits:** category minimum cash reserve, maximum Equity weight, and maximum forecast annual portfolio volatility. This ceiling applies to forecast risk. Realized portfolio risk is separately reported and is not a rebalance trigger or compliance limit in the approved baseline.
- **Other maxima:** Bonds, Gold, and Cash maxima are not specified and must not be inferred.

This is shared policy data referenced by Clients; changing a policy definition must not silently rewrite past snapshots.

### Asset

- **Identity:** asset identifier and class: Equity, Bonds, Gold, or Cash.
- **Metadata:** display name and whether the class is represented by the Cash balance or a quantity-valued holding.
- **Availability:** all four classes are available to every client in this baseline.

The four classes are the project's synthetic index universe. No individual securities are modeled.

### MarketData

- **Run/month identity:** run identifier and simulation month.
- **Observations:** price/index level and return for each asset class, including the Cash return series.
- **Model provenance:** seed identifier and market-model configuration used for reproducibility.
- **Optional analysis output:** covariance/forecast inputs and scenario identifier, with source period recorded.
- **Validation state:** whether all required prices are present, finite, and strictly positive; risk-history observation count and sufficiency status.

Market observations are generated locally with starting prices of 100. Warm-up has months -36 through -1 and is shared by all paths. It is not portfolio history or a snapshot. Baseline has months 1â€“24 and is reused unchanged in all stress paths.

Forecast covariance is fixed and annual: `Sigma[i,j] = correlation[i,j] * annual_volatility[i] * annual_volatility[j]`. Forecast variance is `weights.T @ Sigma @ weights`; forecast volatility is its square root without 12-factor adjustment.

Realized portfolio volatility uses simple monthly portfolio returns and the sample standard deviation of the latest 24 valid observations multiplied by `sqrt(12)`. Month zero is a warm-up-based estimate using initial weights. Fewer than 24 valid observations makes the risk unavailable and blocks trades requiring risk approval.

### Portfolio

- **Identity:** `portfolio_id` and owning `client_id`.
- **State:** non-cash holdings, cash balance, simulation month, and monotonically changing state version.
- **Initial state:** month-zero allocation, based on the category target and initial capital, before any simulated monthly return or rebalance execution.
- **Policy link:** client and risk-profile references.
- **Derived values:** total value and allocation weights, derived from holdings and the cash balance at the relevant market marks.

**Proposed cash representation:** store Cash as one `cash_balance` value on Portfolio; do not also store a Cash Holding. Cash remains an Asset class and has a return series in MarketData, but the balance is counted once in valuation. This directly reflects the approved formula: Equity value + Bonds value + Gold value + Cash balance.

### Holding

- **Identity:** portfolio reference and non-cash asset reference.
- **Position:** nonnegative fractional quantity.
- **Valuation:** asset price reference for the valuation month; market value is quantity times price.

Cash is excluded from Holding under the proposed representation above. A holding for Equity, Bonds, or Gold may be zero or absent; it may never be negative.

### TradeOrder

- **Identity:** unique order ID and idempotency key.
- **Batch identity:** rebalance-batch ID and batch idempotency key shared by its member orders.
- **Ownership/context:** client, portfolio, simulation month, portfolio state version, and rebalance-batch reference under the proposed atomic-batch design.
- **Trade instruction:** asset, buy/sell side, fractional quantity, proposed price, and notional.
- **Lifecycle:** proposed, approved, rejected, executed, or failed, with timestamps and links to compliance and execution records.
- **Cost:** transaction cost uses 10 basis points of each executed buy or sell order's gross notional. The batch includes the resulting fee total in its projected-cash calculation.

- **Batch ID:** deterministic and includes client ID, scenario ID, and simulation month. Duplicate batches are rejected or treated as already processed and never execute twice.

Order and batch IDs must identify the exact client, scenario, month, member orders, and portfolio state. Duplicate detection must check repeated order IDs inside a batch, order IDs already consumed, repeated batch IDs in a submission, and batch IDs already committed. Retrying an already committed batch must return or reject the prior result without another mutation. The lifecycle must not permit rejected or stale orders to become executable by status editing alone.

### ComplianceResult

- Order/order-batch ID and client/portfolio references.
- Evaluated portfolio state version and policy version/reference.
- Decision: approved or rejected.
- Rule-by-rule check outcomes and human-readable rejection reasons.
- Risk evidence reference, evaluation time/month, and a unique approval token/reference.

An approval is valid only for the exact batch and complete projected state, including all member orders, market-price inputs, fee treatment, and portfolio version that were checked. A changed or incomplete batch requires a new ComplianceResult.

### MonthlyPortfolioSnapshot

- Run, month, client, portfolio, and portfolio-version identifiers.
- Month-end asset values, cash balance, total portfolio value, and allocation weights.
- Monthly and cumulative return, realized annualized volatility, realized maximum drawdown, and realized Sharpe ratio when defined; store forecast annualized volatility separately with its input window and source. Undefined metrics, including zero-volatility Sharpe ratio, are stored and reported as `null`, not zero.
- Executed and rejected order/batch references and rejection reasons for the month.
- Input/configuration provenance needed to reproduce the result.

Snapshots are immutable historical observations in this proposal; later portfolio changes create a new state and snapshot rather than altering the previous month.

## 6. Model Relationships

- One Client owns one Portfolio and references one RiskProfile at a time.
- A RiskProfile can be shared by many Clients; it supplies common category targets and limits.
- Asset is the reference catalog for every Holding and MarketData observation. All four initial classes are available to each client.
- MarketData is keyed by run, month, and asset. It supplies prices/returns for portfolio valuation and risk/allocation analysis.
- A Portfolio has zero or more non-cash Holdings plus exactly one cash-balance field. It refers to the current Client policy and changes through approved executions.
- TradeOrder references a Client, Portfolio, Asset, and rebalance batch. A batch ComplianceResult references the complete set of orders and the portfolio version evaluated.
- Only a passing batch ComplianceResult can authorize its exact TradeOrders. The execution record consumes the batch authorization once and records the resulting state version.
- MonthlyPortfolioSnapshot captures one client's committed Portfolio at one simulation month and links to that month's orders.
- Each run includes one month-zero snapshot per client and one snapshot per client for every simulated month 1â€“24.
- Reports aggregate snapshots and transaction/rejection records. They do not reconstruct or mutate authoritative portfolio state from charts.

## 7. Safety Invariants and Enforcement Design

The following are approved enforcement mechanisms for the approved zero-breach objective and baseline invariants. If required risk evidence is unavailable, the relevant trade or batch is rejected.

### Explicit Pre-Trade Compliance Checks

For every proposed rebalance batch, Compliance evaluates the complete order set and projected portfolio. Each check returns pass/fail plus a stable rule identifier and rejection reason:

1. **Client and portfolio identity:** the client and portfolio exist, the portfolio belongs to that client, and all orders in the batch reference the same intended account.
2. **Asset eligibility:** every asset identifier is valid and is one of Equity, Bonds, Gold, or Cash; all four are available to every client under the baseline.
3. **Market price validity:** each price used by a batch is present, finite, strictly greater than zero, and belongs to the current simulation period.
4. **Order-field validity:** every side is recognized; quantity is finite and greater than zero; proposed notional and fee calculations are finite and nonnegative. Reject NaN, infinity, zero/negative quantity, and malformed values.
5. **Current-state freshness:** the batch's expected portfolio version equals the current state version. Reject stale proposals.
6. **Order and batch uniqueness:** no duplicate order ID appears inside the batch; no member order ID has already been consumed; the batch ID is unique in the submission and execution ledger; a previously committed batch cannot be applied again. A retry may return its recorded result or reject without mutation.
7. **No shorting or leverage:** for each sell, projected units of the relevant holding are nonnegative; borrowing and negative cash are not permitted.
8. **Projected cash and fee affordability:** calculate the entire batch's cash impact including all buy notional, sell proceeds, and fees. The fee is 10 basis points of each executed buy or sell order's gross notional. Projected cash must remain nonnegative and meet the client's category minimum cash reserve as a proportion of projected portfolio value.
9. **Allocation validity:** using current finite positive market prices, calculate the complete projected values and weights. Reject negative/non-finite values or weights, weights outside known constraints (including category maximum Equity and minimum Cash), or weights that fail to sum to 100% within the approved `1e-8` weight-sum numerical tolerance. Rounding must not bypass constraints.
10. **Forecast-risk limit:** require available, valid forecast annualized portfolio volatility and reject when it exceeds the client's category ceiling (9%, 12%, 16%, or 21%). Do not substitute realized risk for this forecast check. If required observations are insufficient, apply the proposed fail-closed behavior and reject with a specific unavailable-risk reason.
11. **Objective/horizon suitability:** apply the approved objective maximum-equity/minimum-bonds/minimum-cash constraints and the approved horizon maximum-equity bands in addition to category limits and forecast-risk ceilings. Reject a proposed allocation or trade that fails any applicable constraint.

Approve a batch only if every required, currently defined rule passes. Unresolved policy rules must be resolved before claiming full compliance. The execution interface receives the original complete batch plus a passing ComplianceResult bound to batch ID, member order IDs, projected state, market inputs, and portfolio version. It rechecks identity, version, approval consumption, and boundary arithmetic. Rejections are recorded and never sent to execution. Test the invariant against execution records independently of dashboard/report code.

### Duplicate Executions

- Assign every order and every batch an idempotency key and keep unique execution-ledger entries for both.
- Detect repeated order IDs within one batch, order IDs already executed, repeated batch IDs in a submission, and batch IDs already committed.
- On a repeated order or batch request, return its existing result or reject it; never apply quantities twice.
- Bind approvals to the complete batch and portfolio version so a reused approval cannot authorize a changed proposal.
- Exact idempotency-key format and ledger persistence mechanism remain open design decisions.

### Negative Holdings and Invalid Allocations

- Validate finite, positive market prices and finite, positive order quantities before compliance evaluation.
- For a sell, require the complete projected holding not to be negative. For all buys and sells in a batch, calculate the projected cash balance including purchase notional, sale proceeds, and per-order fees before approval.
- Reject a projected state with a negative position, negative cash, a non-finite value, an asset outside the four-class universe, class weights over known limits, or cash below the category reserve.
- Compute weights from values divided by total portfolio value; require nonnegative weights and a total of 100% for positive portfolio value within the approved `1e-8` weight-sum tolerance.
- **Approved in-memory staged atomic execution:** construct and validate the complete proposed batch on a staged portfolio state. Only after every fill/accounting and compliance check passes may Execution commit all changes together. If any check fails, commit nothing and preserve the original portfolio state.
- Round monetary values to USD cents at execution; never use rounding to bypass compliance constraints.

### State Ordering and Concurrency

- Client portfolios execute sequentially. One Orchestrator processes one month and one rebalance batch at a time. Each approved batch is committed atomically as a whole; no member order is applied separately.
- No concurrent or parallel portfolio mutation is introduced.

## 8. Proposed Module Structure

Use the existing required project folders. File names below are proposed organization, not approved commitments:

```text
src/
	data/
		clients.py              # deterministic synthetic profiles and validation
		market.py               # synthetic market series and provenance
	agents/
		profiling.py
		market_analysis.py
		allocation.py
		risk_management.py
		compliance.py
		execution.py
		monitoring.py
		orchestrator.py
	portfolio/
		models.py               # Client, RiskProfile, Asset, Portfolio, Holding
		valuation.py
		allocation.py
		rebalancing.py
	risk/
		metrics.py
		projection.py
	compliance/
		gate.py
		rules.py
	execution/
		simulator.py
		ledger.py
	simulation/
		runner.py
	reporting/
		metrics.py
		reports.py
		dashboard.py            # read-only presentation adapter, if Streamlit is selected
```

The existing `tests/unit/`, `tests/integration/`, `tests/edge_cases/`, and `tests/invariants/` folders align with the design. Keep formulas and compliance rules in non-UI modules; reporting and dashboard code should consume output data only.

## 9. Unresolved Implementation Decisions and Trade-Offs

The following implementation choices remain open and must not be presented as synthetic-data design decisions:

| Remaining implementation choice | Status / unresolved detail |
|---|---|
| Constrained optimizer dependency and numerical solver | Policy is approved; the exact Python implementation or dependency is not yet approved or implemented. |
| Idempotency key serialization and ledger persistence | Batch-ID policy is approved; exact storage format and key serialization remain implementation details. |
| Concurrency | Not approved and not introduced; sequential processing is the approved implementation model. |
| Non-equity concentration maxima | Not specified unless approved later; do not infer values. |

Approved implementation policies are no longer unresolved: allocation minimizes squared deviation from targets; forecast risk is hard; minimum executable order is USD 1.00; fees are 10 basis points per executed order; execution uses in-memory staged atomic batches; weight-sum tolerance is `1e-8`; monetary execution rounding is to USD cents; undefined metrics are `null`; batch IDs include client/scenario/month; and client portfolios execute sequentially.

## Final Synthetic-Data and Risk Reconciliation

This reconciliation aligns the architecture with the approved synthetic-data decisions:

- Client IDs are `C001`â€“`C050`; the approved modular risk-category assignment is `r = ((n - 1) * 3) mod 50` with ranks 0â€“11 Conservative, 12â€“29 Moderate, 30â€“43 Growth, and 44â€“49 Aggressive.
- Objective and horizon assignments use their approved deterministic cyclic rules and do not infer one objective or horizon from risk category.
- Month numbering is warm-up `-36` through `-1`, initial portfolio/snapshot month 0, and simulation months 1â€“24.
- All indices start at 100; warm-up observations are market history rather than portfolio snapshots.
- The master market seed is 42. Baseline and warm-up use independent deterministic SHA-256-derived streams. Stress paths reuse baseline observations and apply only the relevant Month 12 shock.
- Market inputs use normalized CSV data; `data/manifest.json` contains schema, row counts, generation parameters, seed/stream identifiers, environment versions, and SHA-256 checksums.
- Forecast covariance is annual: `Sigma[i,j] = correlation[i,j] * annual_volatility[i] * annual_volatility[j]`; portfolio variance is `weights.T @ Sigma @ weights` with no 12-factor adjustment.
- Realized portfolio volatility uses simple monthly portfolio returns and a sample standard-deviation window of 24 valid observations multiplied by `sqrt(12)`. Month zero uses reconstructed warm-up-based returns, clearly labeled as an estimate.
- Stress shock adjustment is multiplicative gross-return adjustment: `adjusted_log_return = baseline_log_return + ln(1 + shock)`, corresponding to `(1 + baseline_simple_return) * (1 + shock) - 1`. Shock values less than or equal to `-1` and invalid numeric values are rejected.

This reconciliation supersedes draft statements that mark approved client mappings, seed, correlation, warm-up, objective/horizon, CSV, stress, realized/forecast risk, and finalized implementation-policy details as unresolved. Remaining implementation details are the exact optimizer dependency/solver, idempotency serialization/persistence, and any future non-equity maxima not already approved. The optimizer itself is not implemented or proven feasible by this documentation.

## 10. Review Gate

This is a reconciled architecture proposal. No application code or dependency implementation has been approved or performed merely by writing this document. The approved requirement baseline remains `docs/requirements.md`, and the approved project implementation policies are recorded canonically in `docs/technical_decisions.md`. Remaining implementation details are not treated as approved numerical assumptions. The optimizer itself is not implemented or proven feasible by this documentation.

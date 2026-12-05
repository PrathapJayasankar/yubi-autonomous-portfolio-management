# Yubi Engineering Campus Challenge

## Problem 5: Autonomous Portfolio Management System

**Requirements Baseline v1.0**

This document records the approved Phase 2 requirements and design assumptions. It distinguishes the challenge requirements supplied for this project from proposed implementation choices. Numerical values not established in the baseline are explicitly marked **Not specified** and must not be silently inferred.

## 1. Official Challenge Objective

**Official Yubi requirement:** Engineer a multi-agent system to perform continuous asset management for 50 distinct client accounts over a simulated two-year horizon, with zero compliance breaches or unsuitable trades.

**Official Yubi objective:** The system must achieve zero compliance breaches and zero unsuitable trades across the stated simulated horizon.

**Project safety boundary:** This is a simulation-only system. It must not connect to real brokers or execute real financial transactions.

## 2. Functional Requirements

**Project functional requirements:**

- Create and manage 50 distinct client accounts with client-specific investment objectives, risk tolerance, horizons, and restrictions.
- Generate synthetic financial market data and manage portfolios over 24 simulated months.
- Calculate asset allocations, monitor portfolio performance, evaluate investment risks, and rebalance portfolios.
- Enforce suitability requirements and validate every proposed trade before execution.
- Simulate trade execution and maintain transaction records.
- Generate performance and compliance reports.
- Test enforcement using deliberately invalid and adversarial trade proposals; do not infer robust enforcement merely from a small sample with no observed violations. This is the project's verification requirement for the official zero-breach objective.

**Project design assumptions:**

- Use stable synthetic client IDs and do not use real personal data.
- Model fractional asset units and one index per asset class.
- Assume no deposits or withdrawals during the 24-month simulation.
- Perform month-by-month management, with the workflow specified in section 7.

## 3. Non-Functional Requirements

**Project technology, quality, and delivery constraints (not official Yubi requirements unless separately confirmed by the assignment document):**

- Use Python 3.13.5, VS Code, Git, and locally generated synthetic financial data.
- Use free, open-source dependencies only. Do not use paid APIs, paid datasets, or paid cloud services.
- Make random data generation reproducible using fixed random seeds.
- Keep business logic separate from the user interface and implement a modular system with clear agent responsibilities.
- Provide type hints, meaningful docstrings, input validation, error handling, deterministic calculations, and logging of important system events.
- Do not silently ignore errors, bypass compliance restrictions, or fabricate data, benchmarks, or results.
- Do not install candidate dependencies without approval. NumPy, Pandas, Matplotlib, Streamlit, and Pytest are preferences, not blanket authorization to install them.

**Approved project design assumptions:**

- Fixed-seed generation is used for synthetic market data; the approved master market seed is 42. Baseline and warm-up use independent SHA-256-derived streams. Client generation is formula-driven and does not require a random seed.
- Generated returns are explicitly simulation assumptions, not forecasts or investment advice.
- The system uses no real broker integration or external execution service.
- Client IDs are C001–C050. Risk categories use the approved modular formula with counts 12/18/14/6. Objectives use the approved four-value cyclic order and horizons use the approved 2–20 cyclic formula.
- The fixed correlation matrix is the approved matrix in technical decisions. The warm-up length is 36 months and the latest 24 valid observations are used for the approved risk windows.
- The three stress scenario magnitudes are approved in technical decisions, use common baseline observations, and apply once in Month 12 before Month 12 valuation.
- Synthetic market and client inputs use CSV storage and `data/manifest.json` provenance/checksum validation.

## 4. Client Distribution and Risk Profiles

**Official Yubi requirement:** The system manages 50 distinct client accounts over the simulated two-year horizon, as stated in section 1.

**Approved project design assumptions:**

- Generate exactly 50 clients with IDs C001–C050 and initial capital $100,000.
- Preserve 12 Conservative, 18 Moderate, 14 Growth, and 6 Aggressive clients using `r = ((n - 1) * 3) mod 50` and ranks 0–11, 12–29, 30–43, 44–49 respectively.
- Assign objectives cyclically by client position in Capital preservation, Income, Balanced growth, and Long-term growth. Assign horizons cyclically by `2 + ((n - 1) mod 19)`.
- Keep client profiles identical across baseline and stress paths and do not infer objective or horizon from risk category.
- Profiles include stable synthetic ID, objective, risk category, horizon, initial capital, available assets, minimum cash reserve, concentration limits, and portfolio risk limits.

## 5. Asset Classes, Allocation Targets, and Constraints

### Asset classes and market parameters

**Project asset-class scope:** The initial asset classes are Equity, Bonds, Gold, and Cash; all four are available to every client. This is a project design decision, not an official Yubi requirement established by the objective statement in section 1.

**Approved project design assumptions:**

- Represent each class as one synthetic investable index starting at 100.
- Proposed illustrative annual return and volatility inputs remain the approved project assumptions listed below.
- Use the approved fixed correlation matrix in technical decisions.
- Use master seed 42 and independent SHA-256-derived streams for baseline and warm-up observations. Do not use Python built-in hash().
- Use multivariate log-return generation for 24 baseline monthly observations and 36 warm-up observations.
- Retain one shock-free baseline dataset and add the approved Month 12 multiplicative shocks only to the corresponding stress paths.

These are synthetic model inputs, not official Yubi parameters or market forecasts.

### Proposed category targets and limits

Targets below use asset order Equity / Bonds / Gold / Cash. Each category's target weights sum to 100%.

| Risk category | Clients | Target allocation | Minimum allocation per class | Maximum allocation per class | Maximum forecast annual portfolio volatility |
|---|---:|---|---|---|---:|
| Conservative | 12 | 15% / 60% / 10% / 15% | 0% / 0% / 0% / 15% | 20% / Not specified / Not specified / Not specified | 9% |
| Moderate | 18 | 40% / 35% / 10% / 15% | 0% / 0% / 0% / 15% | 45% / Not specified / Not specified / Not specified | 12% |
| Growth | 14 | 60% / 20% / 10% / 10% | 0% / 0% / 0% / 10% | 70% / Not specified / Not specified / Not specified | 16% |
| Aggressive | 6 | 75% / 10% / 10% / 5% | 0% / 0% / 0% / 5% | 90% / Not specified / Not specified / Not specified | 21% |

**Interpretation and limits:**

- All category targets, equity caps, and risk limits above are approved project design assumptions; they are not numerical values provided by the official challenge statement.
- Equity, Bonds, and Gold have 0% minimum allocation under the approved nonnegative-weight constraint. Minimum cash reserves are 15% for Conservative, 15% for Moderate, 10% for Growth, and 5% for Aggressive; each equals that category's target cash allocation.
- No numeric maximum for Bonds, Gold, or Cash was specified. Do not infer one from the target allocation.
- All four asset classes are initially available to every client; client-specific allowed-asset lists are not part of this baseline.
- Other concentration limits beyond the category equity caps are **Not specified**.

### Allocation method

**Approved project design assumption:** Start from the category target. Use deterministic constrained optimization that minimizes squared deviation from target portfolio weights, subject to every approved category, objective, horizon, cash-reserve, nonnegative-weight, weight-sum, and forecast-risk constraint. Forecast risk is a hard constraint; do not use a soft risk penalty. The exact optimizer implementation and dependency remain implementation details, but the objective and policy are approved.

## 6. Financial Formulas and Definitions

**Approved project design assumptions:**

- **Asset value:** units held in an asset class multiplied by that class's current synthetic price.
- **Portfolio value = Equity value + Bonds value + Gold value + Cash balance.** Cash is already one of the four asset classes, so it is counted exactly once and must not be added again separately. Transaction costs reduce portfolio value.
- **Allocation weight:** asset-class value divided by total portfolio value. Cash is included as an asset class.
- **Monthly return:** for a month with no external cash flow, current month-end portfolio value divided by prior month-end value, minus 1.
- **Cumulative return:** current portfolio value divided by initial portfolio value, minus 1.
- **Annualized volatility:** standard deviation of monthly portfolio returns multiplied by `sqrt(12)`.
- **Maximum drawdown:** largest peak-to-subsequent-trough percentage decline in the portfolio value series.
- **Sharpe ratio:** annualized mean monthly excess return over the simulated Cash return divided by annualized portfolio volatility. Cash is the assumed risk-free proxy; this is a simulation convention, not a claim that cash is risk-free in reality. When volatility is zero or the metric is otherwise undefined, represent it as `null`, not zero.
- **Transaction cost:** 10 basis points of each executed buy or sell order's gross notional.

Returns, annualization, and risk metrics must be calculated consistently and documented in outputs. Undefined metrics, including Sharpe ratio when volatility is zero or an account has zero value, are represented as `null`, not zero.

## 7. Synthetic Market Data and 24-Month Workflow

### Data generation

**Project data-generation requirements:** Market inputs are locally generated synthetic financial data, reproducible with fixed random seeds. These requirements come from the project brief and are not represented here as official Yubi requirements.

**Approved project design assumptions:** Generate 24 monthly changes in the four synthetic indices with the multivariate log-return model, starting prices and inputs in section 5. Avoid paid data and external data services. Record the seed and model parameters with the run so it can be reproduced.

### Monthly workflow

**Approved project design assumption:** Initialize client profiles, cash, holdings, and synthetic prices. For each of 24 months:

1. Generate or apply that month's market returns and update synthetic prices.
2. Value accounts and calculate monthly returns, allocations, and risk measures.
3. Check suitability, client restrictions, risk limits, and rebalance triggers.
4. Create trade proposals where needed.
5. Apply the mandatory pre-trade compliance gate.
6. Send only approved proposals to simulated execution; record rejected proposals and reasons.
7. Record account-level and system-level results for the month.

Generate final performance and compliance reports after month 24.

## 8. Rebalancing and Suitability

**Project portfolio-management requirements:** Monitor portfolios, rebalance as appropriate, and ensure each trade is suitable for the individual client. These operational details are project requirements; the official objective is the zero-breach and zero-unsuitable-trade outcome in section 1.

**Approved project design assumptions:**

- Review each account monthly.
- Propose rebalancing only if an allocation is at least 5 percentage points away from its target. **Project-specific implementation decision:** forecast-risk limits are hard trade-approval constraints, not independent rebalancing triggers.
- The smallest executable order notional is USD 1.00; smaller orders are omitted.
- Confirm the asset is one of the four initially available classes, and check maximum class weights, the category minimum cash reserve, concentration limits, objective-compatible policy, and client-specific forecast-risk limits.
- A proposed improvement in expected return does not override a client restriction.

## 9. Compliance Requirements and Invariants

### Mandatory pre-trade gate

**Official Yubi objective:** Zero compliance breaches and zero unsuitable trades, as stated in section 1.

**Project control requirements:** Every proposed trade is validated before execution using a hard pre-execution gate. Rejected trades are recorded with reasons. These controls are the project's means of enforcing and verifying the official objective.

**Approved project design assumptions:** The pre-trade validation checks:

- Client identity is valid.
- Quantity and price inputs are finite and valid; quantities are positive.
- The proposal does not introduce short positions or leverage.
- The asset identifier is valid and refers to one of the four initially available classes; post-trade weights satisfy applicable limits and the category cash reserve.
- Projected post-trade risk and stress loss satisfy the applicable client risk policy.
- Available cash covers purchase notional and fees.
- The proposal references a valid portfolio state/version and has not already been executed.
- Validation returns an explicit approval or rejection with reasons; only approved proposals are accepted by the execution interface.

### System invariants

- **No unsuitable or non-compliant trade may be executed.** This must be tested independently of dashboard or report code.
- Execution accepts only an explicitly approved trade proposal.
- Rejected proposals are not executed and remain auditable with rejection reasons.
- A trade proposal cannot be executed more than once.
- Portfolio weights are nonnegative and sum to 100% when portfolio value is positive, subject to documented cash and rounding treatment.
- Reproducible inputs and the same configuration produce reproducible simulation outputs.

No observed breach in one sample run is, by itself, evidence that the invariant is enforced. Adversarial tests must attempt to violate it.

## 10. Simulated Execution and Transaction Records

**Project execution requirement and safety boundary:** Simulate trade execution and maintain transaction records; no real financial transactions are permitted.

**Approved project design assumptions:** Execute approved proposals at the current synthetic index price using fractional units. Apply the 10-basis-point cost in section 6. Do not model taxes, bid-ask spread, market impact, or slippage. Record client, asset, quantity, price, fee, simulation month/timestamp, status, and rejection reasons as applicable. Execution must not be callable through a path that skips compliance approval.

## 11. Agents and Interfaces

**Official Yubi requirement:** Use a multi-agent system to manage the 50 distinct accounts across the simulated two-year horizon, as stated in section 1.

**Approved project design:** Use the following proposed agents, each with explicit inputs and outputs:

- **Client Profiling Agent:** reads client goals, horizon, risk tolerance, and restrictions; produces a validated client policy/profile.
- **Market Analysis Agent:** reads synthetic prices and returns; produces market return, covariance, and condition inputs.
- **Portfolio Allocation Agent:** reads client policy and market inputs; produces target or proposed allocation weights.
- **Risk Management Agent:** reads portfolio state, market inputs, and proposed trades; produces risk metrics and risk-limit checks.
- **Compliance Agent:** reads the client policy, current portfolio, and trade proposal; produces an explicit approval/rejection and reasons.
- **Trade Execution Agent:** accepts only approved proposals and updated portfolio state; produces execution results and records.
- **Portfolio Monitoring Agent:** reads account performance and allocations; produces monitoring results and rebalance proposals.
- **Orchestrator:** coordinates monthly processing and agent interfaces; it must not bypass the compliance gate.

Each agent must have a meaningful, non-duplicated responsibility. Implementation-level interface schemas are deferred to architecture design.

## 12. Testing Requirements

**Project verification requirements:** Test the hard compliance invariant, including deliberately invalid and adversarial proposals. The invariant tests verify the official zero-breach and zero-unsuitable-trade objective. Required project test areas include:

- Unit tests for important modules and agent behavior.
- Integration tests for agent coordination.
- Coverage of all 50 accounts and a complete 24-month run.
- Invalid inputs and boundary conditions.
- Risk-limit violations and unsuitable trade rejection.
- Compliance enforcement and duplicate trade prevention.
- Adversarial market scenarios and reproducibility.
- System invariant checks, especially that no non-compliant or unsuitable trade executes.

The central compliance invariant must be asserted directly against execution records or execution behavior, independently of dashboard presentation and reporting summaries.

## 13. Reporting, Dashboard, and Evaluation Metrics

**Project reporting requirement:** Generate performance and compliance reports.

**Approved project design assumptions:** Report per-client and aggregate total/cumulative return, monthly return series, annualized volatility, maximum drawdown, Sharpe ratio, ending portfolio value, allocations, executed and rejected trade counts, rejection reasons, and compliance invariant violations. A static policy allocation on the same synthetic prices may be used as an optional baseline; the comparison method is **Not specified**.

**Dashboard requirement from the project brief, not an official Yubi requirement:** A Streamlit dashboard must show system overview, all 50 account summaries, account details, allocations and performance charts, risk metrics, simulation progress, executed and rejected trades with reasons, compliance monitoring, and system performance metrics. Display only actual simulation outputs; do not fabricate sample results.

## 14. Performance and Submission Requirements

### Official Yubi Assignment Requirements

The official required top-level repository structure and deliverables are:

- `README.md`
- `SUBMISSION.md`
- `Dockerfile` or a pinned lockfile. The assignment gives `Cargo.lock` and `pyproject.toml` as examples.
- `src/`
- `tests/`

Additional official submission and evaluation requirements:

- Provide one-command end-to-end execution using a command documented in `README.md`; complete the sample evaluation within three minutes.
- Strictly pin dependencies and provide reproducible builds.
- Support dynamic and adversarial generalization; do not use hardcoded or overfitted solutions.
- Hard cutoff: Sunday, 5:00 PM IST.
- Submit the repository link to the assigned campus coordinator on or before the cutoff.
- Provide these required submission header fields:
	- Problem Number and Title
	- Candidate Name
	- Institution and Roll Identifier
	- GitHub Repository Link (or repository access permissions, where applicable)
	- Target Commit Hash (frozen commit SHA)
- Freeze the submitted Git commit at the deadline. Do not make post-deadline commits to the submitted branch.
- Keep `SUBMISSION.md` to a maximum of 800 words and include all eight required sections:
	1. Problem Definition
	2. Solution Approach with usecase
	3. User Interface Design wherever applicable
	4. System Architecture & Technical Approach
	5. Invariants, Concurrency & Edge Conditions
	6. Empirical Benchmarks & Performance Metrics
	7. Trade-Off Analysis & Scalability Limits
	8. AI Assistance Audit Log (Mandatory)

### Our Project Structure and Implementation Choices

- The following are internal project structure choices beyond the official top-level structure and deliverables above:
	- `.github/copilot-instructions.md`
	- `data/raw/` and `data/processed/`
	- Internal documentation: `docs/requirements.md`, `docs/architecture.md`, `docs/technical_decisions.md`, `docs/development_log.md`, and `docs/interview_preparation.md`
	- Eight `src/` subdirectories: `data/`, `agents/`, `portfolio/`, `risk/`, `compliance/`, `execution/`, `simulation/`, and `reporting/`
	- Four `tests/` subdirectories: `unit/`, `integration/`, `edge_cases/`, and `invariants/`
	- `logs/` and `.gitignore`
- Python 3.13.5, VS Code, Git, the dashboard framework, and other implementation-specific technology choices are project choices.
- Beyond documenting the required execution command, our `README.md` will document installation, configuration, architecture, and example outputs.
- Do not fabricate benchmark results; report measured results only after running the benchmark. Performance figures and example outputs must come from actual runs and identify the configuration used.


## 15. Edge Cases and Adversarial Scenarios

Test at minimum:

- NaN, infinite, negative, zero, or otherwise invalid quantities, prices, weights, and portfolio values.
- Missing returns, extreme returns, a zero-volatility series, and an all-cash portfolio.
- Limits exactly at a boundary and just beyond it.
- Orders whose notional plus fees exceed available cash.
- Duplicate trade identifiers and stale portfolio-state proposals.
- Invalid asset identifiers, trades exceeding client limits, and proposals that breach projected risk limits.
- Repeated rebalance triggers and market stress including broad equity declines and correlated selloffs.
- Identical-seed reproducibility and runs covering all 50 clients for all 24 months.

Stress magnitudes, the master seed, correlation matrix, objective/horizon assignments, warm-up and stress timing, CSV storage, manifest/checksum policy, the 5-percentage-point drift trigger, deterministic constrained target-deviation optimization, USD 1.00 minimum executable order, per-order 10-basis-point fees, staged atomic execution, `1e-8` weight-sum tolerance, cent rounding, null undefined metrics, deterministic batch IDs, and sequential client execution are project decisions in `docs/technical_decisions.md`. They must not be represented as unspecified in this baseline. Non-equity maxima not otherwise approved remain genuinely unresolved policy details. Minimum cash reserves remain approved.

## 16. Approved Synthetic-Data Reconciliation

The following are project-specific approved design decisions and do not alter official Yubi requirements:

- The market master seed is 42; client profiles require no random seed. Baseline and warm-up use independent SHA-256-derived deterministic streams. Stress paths reuse baseline observations and do not generate independent stress-market streams.
- Client IDs are `C001`–`C050`; categories use `r = ((n - 1) * 3) mod 50` with exact counts 12/18/14/6. Objectives use the approved cyclic order and horizons use `2 + ((n - 1) mod 19)`.

# Stage 4 Explanation

## What Was Built
- **YTM Solver (`src/bond_engine/solver.py`)**: Safeguarded Newton-Raphson solver using the analytical derivative $dP/dy$ with automatic bracket expansion (`[y_low, y_high]`) and bisection fallback whenever a Newton step leaves the bracket. Handles par, discount, premium, negative-yield, zero-coupon, and mid-period bonds.
- **Risk Metrics (`src/bond_engine/pricing.py`, `src/bond_engine/models.py`)**:
  - **Macaulay duration**: $\frac{\sum t_i \cdot PV_i}{P_{\text{dirty}}}$
  - **Modified duration**: $\frac{D_{\text{Mac}}}{1 + y/m}$ for `PERIODIC` compounding ($D_{\text{Mac}}$ for `CONTINUOUS`).
  - **Convexity**: $\frac{\sum t_i (t_i + 1/m) PV_i}{P_{\text{dirty}}(1 + y/m)^2}$ for `PERIODIC` ($\frac{\sum t_i^2 PV_i}{P_{\text{dirty}}}$ for `CONTINUOUS`).
  - **DV01**: Positive central difference $(P(y - 1\text{bp}) - P(y + 1\text{bp})) / 2$ per Section 11.
- **CLI & Input (`src/bond_engine/models.py`, `src/bond_engine/cli.py`)**: `price` now accepts `clean_price` (solving and outputting `yield`) as well as `yield`.

## Test Results
- **In Docker (`make docker-test`)**: **80 passed** (see real output below).
- **Section 5 known answers**: `8%, 3 years, yield 9%` -> Macaulay duration `2.780316` (`~2.780`), modified duration `2.550748` (`~2.551`).
- **YTM known answers**: `974.687053 -> 0.090000`, `1000.000000 -> 0.080000`, `1026.243172 -> 0.070000`, `826.446281` (zero-coupon) `-> 0.100000`, plus negative-yield solve.
- **Property test (Hypothesis)**: `Price -> yield -> price` round-trip recovers `y` within `1e-11` and `clean_price` within `1e-10` across `PERIODIC` and `CONTINUOUS` compounding.
- **QuantLib cross-check**: Macaulay duration (`< 1e-8`), modified duration (`< 1e-8`), convexity (`< 1e-6`), and `bondYield` (`< 1e-8`) all match QuantLib.

## What Is Still Unverified
- Stages 5–7: zero curves, interpolation, bootstrapping, amortising bonds, 1000-bond QuantLib cross-check, `batch`, `elasticity`, and benchmarks.

## Plain-Language Explanation & Worked Example
- **Duration** measures how sensitive a bond's price is to interest-rate changes (roughly the weighted-average time until you receive your cash flows). **Convexity** captures the curvature of the price-yield curve (why prices rise faster when yields fall than they drop when yields rise). **DV01** is the exact dollar price change for a 1-basis-point (`0.01%`) drop in yield.
- **YTM Solver**: When you give a market `clean_price` instead of a yield, the engine finds the exact yield `y` whose discounted cash flows match `clean_price + accrued_interest`, using Newton-Raphson for fast convergence and bisection as a safety net so it never diverges.

### Worked Example (`data/sample_bond.json`: Face 1000, 8%, 3 years, yield 9%)
- Present values: $PV_1 = 73.394495$, $PV_2 = 67.334399$, $PV_3 = 833.958158$, total $P = 974.687053$.
- **Macaulay duration**: $(1 \cdot 73.394495 + 2 \cdot 67.334399 + 3 \cdot 833.958158) / 974.687053 = \mathbf{2.780316}$ years.
- **Modified duration**: $2.780316 / 1.09 = \mathbf{2.550748}$.
- **DV01**: $(P(0.0899) - P(0.0901)) / 2 = \mathbf{0.248618}$ (for a 1bp yield move on 1000 face).

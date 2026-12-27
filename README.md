# Zippto Night Owl 🌙
### Late-Night Grocery Delivery — Data Analytics, Experimentation & Unit Economics

**India AI Open | Round 2 Submission**

## 1. Project Overview

Zippto Night Owl is a data analytics and experimentation project focused on evaluating the performance of a 10-minute grocery delivery service operating during late-night hours (12:00 AM–4:00 AM IST) across four Indian cities.

The project investigates whether late-night grocery delivery is operationally reliable, financially sustainable, and capable of generating repeat customer demand.

The analysis combines data cleaning, business intelligence, A/B testing, contribution margin analysis, and an interactive dashboard to support data-driven business decisions.

## 2. Business Problem

Zippto launched late-night grocery delivery across four cities. However, higher order volumes do not necessarily translate into higher profitability.

The key business questions are:

- How much demand does the late-night service generate?
- How does night performance compare with daytime operations?
- Are customers returning to place repeat night orders?
- Does free delivery increase night-order frequency?
- Is the late-night business financially sustainable?
- Should Zippto expand, optimize, or reconsider the current model?

## 3. Project Objectives

1. Clean and validate the raw operational datasets.
2. Calculate the 12 requested business performance metrics.
3. Compare night and day delivery performance.
4. Evaluate the free-delivery experiment.
5. Calculate contribution margin and unit economics.
6. Identify city-level profitability differences.
7. Develop an interactive dashboard.
8. Provide evidence-based recommendations for business leadership.

## 4. Business Definitions

| Metric | Definition |
|---|---|
| Night | 00:00–04:00 IST |
| Day | All other hours |
| Launch date | 28 September 2026 |
| Business scope | Delivered orders |
| Night share | Night orders / total delivered orders |
| On-time delivery | Delivered minutes ≤ promised minutes |
| Night repeat rate | Customers with 2+ night orders / customers with at least 1 night order |

All business performance metrics use cleaned delivered orders. Refund transactions are linked separately to their parent orders.

## 5. Data Cleaning & Quality Assurance

The raw datasets contained duplicate order records, mixed timestamp conventions, inconsistent city names, test records, and separate refund transactions.

The cleaning process included:

- Duplicate order identification and removal.
- Test-order exclusion.
- City-name normalization.
- UTC-to-IST timestamp standardization based on source system.
- Validation of customer, rider, and store relationships.
- Refund transaction reconciliation against parent orders.
- Separation of delivered orders and refund transactions.

### Data quality findings

| Check | Result |
|---|---:|
| Duplicate order IDs removed | 3,702 |
| Test records excluded | 917 |
| Raw UTC timestamp rows | 102,224 |
| Refund transactions | 10,005 |
| Post-launch refund transactions | 5,677 |
| Post-launch delivered orders | 173,726 |

## 6. Key Business Findings

### Overall performance

| Metric | Result |
|---|---:|
| Total delivered orders (all periods) | 316,981 |
| Post-launch delivered orders | 173,726 |
| Night orders since launch | 29,343 |
| Day orders since launch | 144,383 |
| Night order share | 16.89% |

### Night vs Day comparison

| Metric | Day | Night |
|---|---:|---:|
| Delivered orders | 144,383 | 29,343 |
| Average order value | ₹575.30 | ₹475.08 |
| On-time delivery | 66.58% | 80.31% |
| Refund rate | 1.81% | 2.72% |
| Contribution margin/order | ₹94.88 | -₹24.36 |

**Key observations:**

- Night operations contribute 16.89% of post-launch delivered orders.
- Night AOV is approximately ₹100 lower than daytime AOV.
- Night deliveries show a higher on-time percentage.
- Night refund rate is higher than daytime refund rate.
- Night operations currently generate negative contribution margin per order.

### City-level night profitability

| City | Night orders | Contribution margin/order |
|---|---:|---:|
| Bengaluru | 10,070 | -₹4.69 |
| Mumbai | 8,973 | -₹12.34 |
| Gurugram | 5,239 | -₹53.49 |
| Hyderabad | 5,061 | -₹54.67 |

Hyderabad has the most negative night contribution margin per order, followed closely by Gurugram.

### Customer retention

- Customers with at least one night order: 8,968
- Customers with two or more night orders: 7,687
- Night repeat rate: **85.72%**

This indicates strong repeat usage among customers who have already tried the night service.

## 7. A/B Experiment Analysis

The experiment evaluates whether free delivery increases late-night order frequency.

**Experiment groups:**
- Control: Standard night delivery fee.
- Treatment: Free night delivery.

### Experiment results

| Metric | Control | Free delivery |
|---|---:|---:|
| Assigned users | 20,902 | 21,098 |
| Night orders | 13,589 | 15,754 |
| Night orders per assigned user | 0.6501 | 0.7467 |
| Average night delivery fee | ₹25 | ₹0 |
| Contribution margin per assigned user | -₹7.26 | -₹26.69 |

**Observed order-frequency lift: +14.85%**

The free-delivery group generated more night orders per assigned user. However, its contribution margin per assigned user was approximately ₹19.43 lower than the control group.

### Experiment interpretation

Free delivery appears to increase night-order frequency, but the additional order volume does not compensate for the loss of delivery-fee revenue and associated operating costs.

The assignment mechanism is not documented in the available project materials. Therefore, the observed difference should not be presented as definitive causal proof without validating random assignment.

## 8. Unit Economics

Contribution margin is calculated using the supplied cost assumptions:

**Revenue:**

`22% × (GMV − Discounts) + Delivery Fee`

**Contribution Margin:**

`Net Revenue after Refunds − Rider Cost − Packaging Cost − Night Store Cost`

Cost assumptions:

| Cost component | Value |
|---|---:|
| Gross margin assumption | 22% |
| Packaging cost | ₹7/order |
| Night store cost | ₹2,300/store/night |
| Night rider cost | ₹58/order |

### Financial results

| Metric | Day | Night |
|---|---:|---:|
| Delivered orders | 144,383 | 29,343 |
| Rider cost | ₹50,26,270 | ₹17,01,894 |
| Packaging cost | ₹10,10,681 | ₹2,05,401 |
| Night store cost | ₹0 | ₹20,60,800 |
| Contribution margin | ₹1,36,99,481.55 | -₹7,14,893.05 |
| Contribution margin/order | ₹94.88 | -₹24.36 |

Night store costs are allocated across 16 night-enabled stores and 56 observed calendar nights, including zero-order store-night slots where applicable.

**Business implication:** The current night operating model requires optimization before expansion. Order growth alone is not sufficient evidence of profitability.

## 9. Business Recommendations

Based on the analysis:

1. **Avoid blanket free delivery:** The experiment shows higher order frequency but weaker contribution margin per assigned user.
2. **Optimize Hyderabad and Gurugram:** Investigate rider utilization, delivery distances, basket size, and refund drivers.
3. **Increase night basket value:** Test minimum basket thresholds and targeted promotions.
4. **Improve refund performance:** Investigate why night refund rates are higher than daytime rates.
5. **Protect operational reliability:** Night on-time performance is relatively strong and should be maintained.
6. **Run targeted experiments:** Evaluate offers by city, customer segment, and basket value.
7. **Measure incremental economics:** Separate fixed store-night costs from avoidable costs when assessing expansion decisions.

## 10. Project Structure

```text
zippto-night-owl/
│
├── data/
│   ├── raw/
│   └── processed/
│
├── docs/
│   ├── data_lineage.md
│   └── metrics_spec.md
│
├── reports/
│   ├── answers.md
│   ├── cfo_memo.md
│   └── unit_economics/
│       ├── day_night_profitability.csv
│       ├── store_night_cost_audit.csv
│       └── unit_economics_audit.json
│
├── scripts/
│   ├── clean_orders.py
│   ├── analyze_night_owl.py
│   └── unit_economics.py
│
├── dashboard_app.py
├── requirements.txt
└── README.md
```

## 11. Technology Stack

- Python
- Pandas
- NumPy
- Streamlit
- Data visualization libraries
- Git and GitHub

## 12. Running the Project

Clone the repository:

```bash
git clone https://github.com/voanirudh-max/zippto-night-owl.git
cd zippto-night-owl
```

Create and activate a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Run the dashboard:

```bash
streamlit run dashboard_app.py
```

The dashboard provides city, Day/Night, individual IST hour, business-date range, and experiment-group filters. These filters flow through the delivered-order KPIs, city/hour/week views, experiment outcomes, and order-level drill-down. Experiment rates retain all assigned users in the selected cohort as their denominator, including users with no Night orders.

The dashboard reads `data/processed/delivered_orders.csv`, `data/processed/unit_economics_orders.csv`, and `data/processed/refund_transactions.csv`, plus `data/raw/experiment_assignment.csv` and `data/raw/customers.csv`.

The raw competition datasets are not included in the public repository. Place the supplied datasets in the expected `data/raw/` directory before rerunning the data-processing scripts.

## 13. Final Conclusion

The analysis shows that Zippto Night Owl has meaningful customer demand and strong repeat usage, alongside comparatively strong night on-time delivery performance.

However, the current night operation generates negative contribution margin per order. The free-delivery experiment increases observed order frequency but further weakens contribution economics per assigned user.

**The recommended strategy is to optimize the existing night operation rather than immediately scale it.**

Zippto should focus on improving basket economics, controlling operating costs, reducing refunds, and conducting targeted experiments before expanding the service.

---

**Project:** Zippto Night Owl  
**Competition:** India AI Open — Round 2  
**Repository:** https://github.com/voanirudh-max/zippto-night-owl

*This project is an analytical evaluation based on the supplied competition dataset and cost assumptions. Findings should be interpreted within the limitations of the available data and experiment documentation.*
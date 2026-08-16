# ValuSync: Decision Trace Audit Report

**Generated:** 2026-08-16T06:08:16.571340+00:00

## 1. Final Reconciled Property States

| Property ID | Reconciled Valuation | Source | Model Used | Confidence | Version |
|---|---|---|---|---|---|
| `PROP-EDGE-01` | **$1,231,036.76** | Realtor | `RandomForestRegressor` | 0.9494 | v1 |
| `PROP-EDGE-02` | **$1,708,821.77** | MLS | `RandomForestRegressor` | 0.9494 | v1 |
| `PROP-EDGE-03` | **$1,368,034.74** | MLS | `RandomForestRegressor` | 0.9494 | v2 |
| `PROP-EDGE-04` | **$1,039,245.24** | CountyAppraiser | `RandomForestRegressor` | 0.9494 | v2 |
| `PROP-EDGE-05` | **$2,244,663.55** | MLS | `RandomForestRegressor` | 0.9494 | v2 |

## 2. Complete Decision Trace Ledger

| # | Timestamp | Property ID | Valuation | Winning Model | Confidence | Reconciliation Reason |
|---|---|---|---|---|---|---|
| 1 | 2026-08-16 06:08:16 | `PROP-EDGE-01` | $1,231,036.76 | `RandomForestRegressor` | 0.9494 | new event (initial property valuation state created) |
| 2 | 2026-08-16 06:08:16 | `PROP-EDGE-02` | $1,708,821.77 | `RandomForestRegressor` | 0.9494 | new event (initial property valuation state created) |
| 3 | 2026-08-16 06:08:16 | `PROP-EDGE-02` | $1,708,821.77 | `RandomForestRegressor` | 0.9494 | retained prior state (prior state has fresher timestamp) |
| 4 | 2026-08-16 06:08:16 | `PROP-EDGE-03` | $1,368,034.74 | `RandomForestRegressor` | 0.9494 | new event (initial property valuation state created) |
| 5 | 2026-08-16 06:08:16 | `PROP-EDGE-03` | $1,368,034.74 | `RandomForestRegressor` | 0.9494 | conflict resolution: preferred source with higher historical accuracy (MLS: 0.95 vs Zillow: 0.8) |
| 6 | 2026-08-16 06:08:16 | `PROP-EDGE-04` | $975,032.83 | `RandomForestRegressor` | 0.9494 | new event (initial property valuation state created) |
| 7 | 2026-08-16 06:08:16 | `PROP-EDGE-04` | $1,039,245.24 | `RandomForestRegressor` | 0.9494 | fresher timestamp (latest event data) |
| 8 | 2026-08-16 06:08:16 | `PROP-EDGE-05` | $2,231,600.44 | `RandomForestRegressor` | 0.9494 | new event (initial property valuation state created) |
| 9 | 2026-08-16 06:08:16 | `PROP-EDGE-05` | $2,244,663.55 | `RandomForestRegressor` | 0.9494 | fresher timestamp (latest event data) |

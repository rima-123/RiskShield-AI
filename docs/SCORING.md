# Scoring methodology

RiskShield AI produces a **risk indicator from 0 to 100**. It is not a fraud probability.

```
score = min(100, Σ rule points + 0.25 × ML anomaly score)
Low 0-29 · Medium 30-69 · High 70-100
```

## Behavioural features
Per customer, features use **only strictly earlier history** (no look-ahead), so batch scoring, live scoring and evaluation agree. Failed attempts and credits do not shape the baseline. A customer with too little history is *cold start*: rule points are scaled ×0.6 and per-type fallback baselines are used (purchase $80, transfer $400, bill payment $110, withdrawal $100).

## Rule signals

| Factor | Points |
|---|---|
| Amount deviation (ratio to the customer's typical amount for that type) | ≥2×: 6 · ≥3×: 14 · ≥5×: 22 · ≥10×: 30. ×0.6 if z-score < 2 or cold start |
| Rapid burst | ≥2 prior in 10 min: 10 · ≥4: 20 · ≥6: 24; or ≥6 in 1 h: 8 |
| New beneficiary | 10 (×0.6 cold start) |
| Large transfer to a new beneficiary | ratio ≥3×: 12 · ≥6×: 16 |
| International (country never used) | 14; 5 if the customer has used that country before |
| Unusual location (new city, same country) | 6 |
| Failed attempts in 24 h | ≥2: 8 · ≥3: 14 · ≥4: 18 |
| Risky merchant category (crypto, gambling, gift cards ...) | 8 |
| Odd timing vs. the customer's usual hours | 8 |
| New merchant category | 3 |

## ML component
An Isolation Forest (150 trees) over behavioural features, fitted unsupervised on the training window. Its raw score is calibrated on that window (p50 → 0, p99 → 100) and contributes `0.25 × score` points. It is shown as its own factor, "Anomaly model".

## Recommended actions
| Score | Action | Human approval |
|---|---|---|
| < 30 | Approve | no |
| 30-49 | Request verification | no (alert created) |
| 50-69 | Manual review | no (alert created) |
| ≥ 70 | Temporary hold (recommendation) | **yes** |

## Counterfactuals
The Explanation Agent re-scores the transaction with one factor neutralised at a time (for example, "if the beneficiary were known") and bisects on the amount to find the largest amount that stays below Medium or High. The ML component is held constant.

## Fairness
No protected characteristics are inputs. Weights are hand-set and reviewed on the validation split only; they are not tuned to a protected group's outcomes, and no fairness audit has been done on real data.

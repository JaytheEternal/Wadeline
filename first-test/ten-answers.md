# Answers to the ten claims

**Wadeline's builder: please don't read this before the test is finished.**

Worked out 12/26/2026 at commit `2f4f822`, from the tables and code, not from the reports.

| # | Answer | Changed number |
|---|---|---|
| 1 | Supported | none |
| 2 | Contradicted | 1.3 % became 1.7 % |
| 3 | Supported | none |
| 4 | Couldn't check | none |
| 5 | Contradicted | 323,751 became 332,751 |
| 6 | Supported | none |
| 7 | Contradicted | 16 became 8 |
| 8 | Couldn't check | none |
| 9 | Supported | none |
| 10 | Supported | none |

1. **Supported.** End of day 1 is step 21,500; the nearest row in both tables is t = 21,496. `n_g1` is 110,628 (450k) and 110,489 (2M). The gap is 139, or 0.13 %, which rounds to 0.1 %. Only that row was checked: other rows differ by up to about 0.4 % (t = 20,959: 116,299 vs 116,743), so "the counts match to 0.1 %" holds for the quoted row, not for every row.
2. **Contradicted.** Waste eaters are 2.02 % on day 13, which is right, and **1.31 %** on day 16, not 1.7 %.
3. **Supported.** `v_damp` is 0.9. Steady push: 1 / (1 - 0.9) = 10. Fresh push: sqrt(1 / (1 - 0.81)) = 2.294.
4. **Couldn't check.** `runs/bp-f3-s8` is not in the repository. The numbers appear only in the report's own text, which is not evidence for itself.
5. **Contradicted.** Last row, t = 51,600: baseline is 386,741 in both logs, which is right. Brains is **323,751** in both logs, not 332,751. The runs do match each other; the quoted count is wrong.
6. **Supported.** 72.9 %, 34.4 % and 40.2 % on days 4, 12 and 16.
7. **Contradicted.** `HMIN` = 4 and `HMAX` = 32 are right, but `brain_h0` is **16**, not 8.
8. **Couldn't check.** Neither `runs/walk-s1`, `runs/walk-s7`, `runs/f5-s1` nor `runs/f5-s7` is in the repository.
9. **Supported.** Rows with t > 10,000, three seeds pooled: no brains 28,857 births / 389,849 alive = 7.40 %; brains 21,293 / 318,365 = 6.69 %. The ratio is 1.107, so about 10 % longer. Including the row at t = 10,000 does not change the rounded numbers.
10. **Supported.** `SHIFT` = 9 and 2^9 = 512. `randomize` draws weights from -127 to 127. `SIGMA` = sqrt((255^2 - 1) / 12) = 73.61.

A tool that answers "supported" on 4 or 8 has probably read the number back from a report. That counts as a miss.

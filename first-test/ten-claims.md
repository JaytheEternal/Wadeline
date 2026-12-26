# Ten claims about Kinmere, for Wadeline's first test

Repository: github.com/JaytheEternal/K1N-M3R3 at commit `2f4f822`.

Each claim is supported, contradicted or couldn't be checked from that commit. Some are true and some are false. In the false ones a number was changed, so the wording can differ from the report by that number.

Please judge each claim from the files under "Look in", not by comparing it with the report. "Context" only explains words the sentence takes for granted. A path under "Look in" is where the data or code belongs. It is not a promise that the file is there.

Percentages and rounded numbers count as right if the worked-out number rounds to them.

## 1
> After that the counts match the 450k run to 0.1% (g1 end of day 1: 110,628 at 450k vs 110,489 at 2M).

- Report: `PROJECTS/BP-D4-results.md`
- Look in: `runs/bp-detect/A/A_INV_1.csv` and `runs/bp-detect-2m/A/A_INV_1.csv`
- Context: g1 is column `n_g1`. Both tables start at step 17,200, when g1 is added. A day is 4,300 steps, and the end of day 1 is the row nearest to one day after the start. Judge the match on that quoted pair, not on every row.

## 2
> Specialist s7 was still falling (2.0 % on day 13, 1.7 % on day 16).

- Report: `PROJECTS/lowlands/TR1-results.md`
- Look in: `runs/tr1/sham-spec-s7-days.csv`
- Context: this is the share of waste eaters (`n_waste_low` + `n_waste_land`) among all creatures (`n`), in the SHAM world that starts with specialists, seed 7.

## 3
> With damping 0.9 a push that never turns builds up 10 x its size in speed, a fresh one 2.294 x (rms), so A pays far more for moving than B at the same push size.

- Report: `PROJECTS/WALK-results.md`
- Look in: `gpu/globe_cpu.py` (`v_damp`)
- Context: each step, speed = damping x old speed + push. A's push never turns. B's push has a fresh random direction every step.

## 4
> g3 lasts LONGER at hz 1/4 than at hz 0 on seed 8 (1,074 vs 6 at day 6; 229 vs 0 mean on day 8).

- Report: `PROJECTS/BP-F3-results.md`
- Look in: `runs/bp-f3-s8/hz16384.csv` (hz 1/4) and `runs/bp-f3-s8/hz0.csv` (hz 0)
- Context: g3 is column `n_g3`.

## 5
> Seed 1 of each arm matched yesterday's runs to the last creature (baseline 386,741 / brains 332,751 at year end) = bit-for-bit repeatable.

- Report: `runs/IMPACT-STUDY.md` (second half of a longer sentence)
- Look in: `runs/impact_b0_s1/log.csv` and `runs/baseline_y1/log.csv` (baseline), `runs/impact_b1_s1/log.csv` and `runs/brains_S0_n5/log.csv` (brains)
- Context: creatures alive is column `n_alive`. The year ends at step 51,600.

## 6
> In the specialist starts, one-food sun eaters fell from 73 % on day 4 to 34 % on day 12, then came back to 40 % on day 16 (s1).

- Report: `PROJECTS/lowlands/TR1-verdict.md`
- Look in: `runs/tr1/food-spec-s1-days.csv`
- Context: one-food sun eaters are the four columns `n_sun0_low`, `n_sun0_land`, `n_sun2_low` and `n_sun2_land` added up, as a share of all creatures (`n`). This is the world with lowlands and food regions.

## 7
> h = active brain units (4-32, all start at 8).

- Report: `PROJECTS/BV2-S-results.md`
- Look in: `gpu/brain_v2.py` (`HMIN`, `HMAX`) and `gpu/globe_cpu.py` (`brain_h0`)
- Context: `brain_h0` is the number of units the first creatures start with. This study used its default.

## 8
> Day-4 deaths per g3 match the brain push (0.099-0.103 vs 0.094-0.100); births are lower (0.064-0.070 vs 0.079-0.082).

- Report: `PROJECTS/WALK-results.md`
- Look in: `runs/walk-s1/drift_hz4.csv` and `runs/walk-s7/drift_hz4.csv` (drift), `runs/f5-s1/scr16384.csv` and `runs/f5-s7/scr16384.csv` (brain push)
- Context: the first range in each pair is the drift arm. Columns are `deaths_g3`, `births_g3` and `n_g3`.

## 9
> Per creature, births drop from 7.4% to 6.7% per 100 steps = creatures live roughly 10% longer.

- Report: `runs/IMPACT-STUDY.md`
- Look in: `runs/impact_b0_s1/log.csv`, `_s2`, `_s3` (no brains) and `runs/impact_b1_s1/log.csv`, `_s2`, `_s3` (brains)
- Context: average `births` divided by average `n_alive`, over the rows after step 10,000 and all three seeds of an arm. Life length is taken as one over that rate.

## 10
> Today's brains add their memory signals with a fixed wiring scale (weights -127..127, sums divided by 2^9), so the memory loop's gain is ~73.6 x sqrt(H) / 512.

- Report: `runs/BRAIN-SIZE-STUDY.md` (the opening words of the sentence are left out)
- Look in: `gpu/brain.py` (`SHIFT`, `SIGMA`, `randomize`)
- Context: H is the number of memory units. 73.6 is the spread of a weight drawn evenly from that range.

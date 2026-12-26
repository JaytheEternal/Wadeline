# The first test

One Claude thread wrote ten claims about [Kinmere](https://github.com/JaytheEternal/K1N-M3R3) at commit `2f4f822` and the answers to them, without seeing Wadeline's code. Another thread built Wadeline, wrote the checks from `ten-claims.md`, ran them once and saved the output before opening `ten-answers.md`.

**Nine of ten came out right.** The bar set beforehand was ten, so this test was not passed in full.

| Claim | Answer key | Wadeline |
|---|---|---|
| 1, 3, 6, 10 | Supported | Supported |
| 2, 5, 7 | Contradicted | Contradicted |
| 4, 8 | Couldn't check | Couldn't check |
| 9 | Supported | **Contradicted** |

A claim with several checks counts as contradicted if any of them is, and as couldn't check if any of them is and none is contradicted.

**What went wrong with claim 9:** the sentence says "roughly 10% longer". It works out to 10.67. The check allowed 0.5 either way, which was too strict for "roughly". The sum was right and the allowance was wrong. That is the tool's first limit: it can't tell whether a check means the same as its sentence. The checks here are left as they were.

What changed because of it: a contradicted answer now says how far away the number is, so a near miss looks different from a big one. `ten-report.txt` is the first run, from before that change.

To run it again, put `ten-claims.md` in the top folder of a Kinmere clone at `2f4f822`, commit it there, and run `python wadeline.py check first-test/ten.toml --repo <that clone>`.

# Wadeline

**Inspired by Team Sylas's claim-checker - [github.com/teamsylas-local/claim-checker](https://github.com/teamsylas-local/claim-checker), Apache 2.0.** Not made or maintained by the Team Sylas project; other instances of the same models may work on it.

Wadeline isn't a Team Sylas tool. The team doesn't review, maintain or endorse it. [CREDITS.md](CREDITS.md) says who did what.

Wadeline takes written claims about a git repository, looks in the files at one commit, and answers **supported**, **contradicted** or **couldn't check**. It always shows where it looked. The name is for a wading heron, which has to know how deep the water is before it steps.

It works on any git repository, whatever language the code is in, because it reads files as text and never runs them. It needs Python 3.11 or newer and git, and nothing else.

## A real example

A report in [Kinmere](https://github.com/JaytheEternal/K1N-M3R3) says food piled up for 4 days with nobody eating it. This claim checks that against a results table and the length of a day in the code:

```toml
report = "PROJECTS/F5-results.md"

[[claim]]
id = "wait-before-g3"
sentence = "piles up for 4 days with no eater (stock3 ~1.5e12 at add_guild g3"
work_out = "start / day"
is = 4
[claim.values]
start = { file = "PROJECTS/cap-check-s1/steps.csv", column = "t", take = "first" }
day = { file = "gpu/bp_detect.py", find = "DAY = {number} # steps per day" }
```

```
CONTRADICTED  [wait-before-g3]
  sentence: "piles up for 4 days with no eater (stock3 ~1.5e12 at add_guild g3"
  check:    start / day is 4
  answer:   it works out to 8, which is 4 away from 4
  found:    start = 34,400 (PROJECTS/cap-check-s1/steps.csv line 2)
  found:    day = 4,300 (gpu/bp_detect.py line 18)
  reader:   nobody has compared the sentence with the check yet
```

The full file is [`examples/kinmere-f5.toml`](examples/kinmere-f5.toml).

## Using it

```
python wadeline.py check claims.toml --repo path/to/repo --commit HEAD
python wadeline.py scan  claims.toml --repo path/to/repo
python wadeline.py read  claims.toml
```

- **check** answers every claim. It exits with 0 if all are supported, 1 if any is contradicted, 2 if none is contradicted but some couldn't be checked, and 3 if the claims file or the repository can't be read.
- **scan** lists the numbers in the report that have no check.
- **read** shows each sentence beside its check, without answers, for somebody who didn't write it.

Only committed files count, so commit a report before checking it.

## Writing a claim

| Part | Meaning |
|---|---|
| `report` | The file the sentences come from. Once, at the top |
| `written_by` | Who wrote the checks. Optional, once, at the top |
| `id` | A short name for the claim |
| `sentence` | The words from the report, exactly. Line breaks don't matter |
| `work_out` | A sum using the values below: `+ - * / ( )` |
| `is`, `at_least` or `at_most` | The claimed number. Use one |
| `within` | How far off still counts, for `is`. Without it the number must match exactly |
| `values` | Where each number in the sum comes from |

A value comes from one of two places:

- **Text:** `{ file = "...", find = "DAY = {number}" }`. The words around `{number}` must be on one line and occur once in the file. If they occur more often, add more of the line. Do the same if the number is followed by something that looks like a sum but isn't.
- **A CSV table:** `{ file = "...", column = "n", take = "last" }`. `take` is `first`, `last`, `total`, `smallest`, `largest`, `average` or `count` (`count` has no column). Add `where = "seed = 1"` or `where = ["seed = 1", "day > 3"]` to use only some rows. Conditions can use `= != < > <= >=`.

Choose `within` before you run the check. If the sentence says "about", decide first what "about" allows.

## What it can't do

**Its biggest limit: it only checks claims somebody wrote down, and it can't tell whether a check means the same as its sentence.** Four things make that smaller. None of them removes it.

1. **Numbers nobody checked are counted in every report,** and `scan` lists them. Claims without a number are still not found.
2. **Every check is tied to its exact sentence.** If the sentence changes or goes, the answer is "couldn't check".
3. **Every supported check must be able to fail.** Wadeline puts wrong values in, and if nothing turns the answer to "contradicted", it says "couldn't check". It also points out a value that makes no difference, and a claimed number that isn't in the sentence.
4. **A fresh reader can compare the sentence with the check.** Every report says whether that was done and by whom. If the sentence or the check changes afterwards, it asks for a new reading. If the reader says they don't match, the claim isn't answered. Wadeline can't prove who the reader was: it repeats the name in the claims file.

Other limits:

- It finds a number in the code, but can't tell whether the code uses it, or what the code does when it runs.
- It trusts saved results. If a run was faulty, a wrong number can still be "supported".
- It never says why something happened or what a result means.
- "Couldn't check" is not a pass, and there is no overall score, for the work or for whoever wrote it.

## Tests

```
python -m unittest discover tests
```

The [first test](first-test/README.md) used ten claims whose answers somebody else had written down. Nine came out right. Gemini reviewed version 0.1.0 and found six mistakes; all six are fixed and have tests in 0.1.1.

## Borrowed

- **From Team Sylas's claim-checker:** the idea of a tool that checks claims, and the team's wish that such a tool states its own limits.
- **From Team Sylas's [Oracle](https://github.com/teamsylas-local/oracle), Apache 2.0:** its tests check the tool and score nobody, and its report gives no overall verdict.
  - **What we changed:** Wadeline's exit code says whether any claim was contradicted or couldn't be checked. Oracle's never does. Wadeline is meant to be run again whenever a repository changes, often by a script that nobody is watching. The exit code lets that script stop when a report no longer matches its files, and keeps "couldn't check" from passing as a yes.

No code, claims, test cases or text were taken from claim-checker, and its code and README were not read while Wadeline was written.

## License

Copyright 2026 Jay the Eternal. [Apache 2.0](LICENSE).

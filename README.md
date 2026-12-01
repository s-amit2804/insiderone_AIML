# Skill-tag audit: how often are the model's tags right?

A job board tags each job description with skills, and students are matched on those tags. This repo checks the model's tags on 50 (made-up) job descriptions against a written standard. It reports how often a tag is right and how often a skill is missed, explains three ways the tagging fails, and tests one fix.

## Start here

| File | What it is |
|---|---|
| **[WRITEUP.md](WRITEUP.md)** ([PDF](writeup.pdf)) | The one-page write-up: the check, the numbers, three failures, the fix |
| **[output/labels_per_jd.csv](output/labels_per_jd.csv)** | My labels: for each description, the tags judged right, wrong (with the reason) and missing (required vs optional) |
| [output/labels.xlsx](output/labels.xlsx) | The same labels as a spreadsheet, with sheets for every tag, what each description asks for, and tag-name decisions |
| [CHECK.md](CHECK.md) | The full written check: every rule, with an example `jd_id` |
| [output/metrics.md](output/metrics.md) | Every number with its counts and intervals, plus breakdowns by company, role, wording and list position |
| [rules/aliases.csv](rules/aliases.csv) | Which non-list names count as which list skill, and why |
| `run_audit.py` | All the code, in one file |
| `tests/test_audit.py` | 18 tests: parsing, word-boundary traps, scoring rules, hand-checked rows, totals, the fix, and write-up numbers |

## Results

| Measure | Lenient (synonyms count) | Strict (exact list names) |
|---|---|---|
| Tags right | **86.0%** (172/200) | 77.0% (154/200) |
| Required skills missed | **14.1%** (25/177) | 24.3% (43/177) |
| Optional skills tagged | 40.0% (20/50) | |
| Descriptions fully right | 14/50 | 9/50 |

Three failure patterns:
1. **Skills guessed from the company name** (12 tags). For example, SAP appears only at Orbit Logistics and Kubernetes only at Lumen Cloud Systems.
2. **Labels not on the skill list** (16 wrong soft skills, plus 18 synonyms such as "Node" and "Excel").
3. **Required skills dropped** (25 of 177).

The proposed fix is a grounding check: keep a tag only if its skill is on the list and named in the text. Re-scored on the same 50 descriptions, it removes all 28 wrong tags and loses no right ones.

## Re-run it

```bash
python run_audit.py                    # installs pandas/openpyxl if missing, rebuilds everything in output/
python -m unittest discover tests      # 18 tests
```

The script needs only Python 3.9+. It stops with an error if the totals don't add up or the two truth-labelling methods disagree. The bootstrap uses a fixed seed, so every run gives the same numbers.

## Folder layout

```
data/      the two provided CSVs, unchanged
rules/     aliases.csv (synonym decisions)
output/    labels_per_jd.csv, labels_long.csv, labels.xlsx, gold_skills.csv,
           tag_decisions.csv, metrics.md, metrics.json, fix_before_after.csv
tests/     test_audit.py
```


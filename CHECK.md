# The check: written rules

These rules were fixed before scoring. The code in `run_audit.py` applies them exactly; synonym decisions live in `rules/aliases.csv`.

## Unit of measurement

One (job description, skill) pair. Every model tag gets one verdict, and every skill the description asks for is either matched by a tag or counted as missed.

## What counts as the truth

1. **Only the 54 skills on the skill list.** A skill named in the text but not on the list (e.g. "communication") is not part of the truth.
2. **Only what the description text explicitly asks for.** The job title and company name don't count:
   - "Machine Learning Intern" doesn't make Machine Learning required. In JD038 the text lists it only as a bonus, so it's optional.
   - "Nimbus AI Labs" doesn't make Machine Learning a skill at all.
3. **Required vs optional:**

| Level | Wording in the descriptions | Example |
|---|---|---|
| Required | "We need someone who knows …", "You will use … every day", "You must be comfortable with …", "Required: …" | JD001: Python, Statistics, Microsoft Excel |
| Optional | "… is a plus, not a must", "Nice to have: …", "Bonus if you have used …" | JD001: Data Cleaning |

   If a skill appeared in both sentences, required would win. This doesn't happen in the data, but it is tested.
4. **How the truth was built:** the truth was built from the descriptions alone, without looking at the model's tags, using two independent methods:
   - (a) a parser for the template sentences above;
   - (b) a dictionary scan for every list skill anywhere in the text.

   The scan matches the longest names first and whole words only, so "JavaScript" isn't read as Java, "PostgreSQL" as SQL, "User Research" as Research, or "Rs" as R. It also ignores the title and company name. The two methods agree on all 50 descriptions.

## Verdicts

| Verdict | Rule | Example |
|---|---|---|
| **Right** | The tag maps to a list skill (exactly, or through an approved synonym), and the text asks for that skill as required or optional | JD001 "Python" |
| **Right, non-list name** | Same as right, but the label is a synonym rather than the list name. Counts as right in the lenient score and wrong in the strict score | JD003 "Node" = Node.js |
| **Wrong: not on the list** | The tag is neither a list skill nor an approved synonym | JD003 "Leadership"; JD023 "Communication" |
| **Wrong: not asked for** | The tag is a list skill (or synonym), but the text never asks for it | JD004 "SAP" |
| **Duplicate** | A second tag for a skill already tagged. Counted once and logged (none occur in this data) | – |
| **Missed (required)** | A required skill with no matching tag. This is the headline miss rate | JD010 Interviewing |
| **Missed (optional)** | An optional skill with no matching tag. Reported separately, because an untagged nice-to-have hides little | JD002 HTML |

## Synonyms (`rules/aliases.csv`)

A non-list label counts as a list skill only if, in context, it can mean only that skill:

| Model tag | List skill | Reason |
|---|---|---|
| Node, Postgres, Excel | Node.js, PostgreSQL, Microsoft Excel | Short forms |
| JS, ML | JavaScript, Machine Learning | Abbreviations |
| Financial Modeling | Financial Modelling | US spelling |
| API | REST APIs | Broader term, accepted because the description says REST APIs (flagged as ambiguous) |
| Social Media | Social Media Marketing | Shortened name (flagged as ambiguous) |

Synonyms are right in the lenient score and wrong in the strict score. The strict score matters because students are matched on list names, so a tag like "Excel" would not match a student who listed "Microsoft Excel".

## Other decisions

- **Matching:** names are compared ignoring case and surrounding spaces ("sql" counts as SQL).
- **Soft skills:** these are wrong because they aren't on the list. If the team wants to match on soft skills, the fix is to add them to the list, not to accept them silently.
- **Sample:** all 50 descriptions (a census). Checking 50 rows is cheap, and sampling would only add uncertainty.
- **Uncertainty:** 95% intervals come from resampling whole descriptions (2,000 draws, fixed seed). Tags within one description aren't independent; one company's descriptions, for example, share the same error.
- **Causes of misses:** tested with Fisher's exact test. With 177 required skills, these tests point to possible causes but can't prove them.

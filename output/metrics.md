# Metrics: skill-tag audit

All 50 job descriptions checked (no sampling). Every rate shows its counts. 95% intervals come from resampling whole descriptions (2000 draws, seed 7).

## Headline

| Measure | Lenient (synonyms count) | Strict (exact list names only) |
|---|---|---|
| Tags that are right | **86.0%** (172/200), CI 82.4–89.6 | 77.0% (154/200), CI 71.8–82.1 |
| Required skills tagged | **85.9%** (152/177), CI 80.1–91.0 | 75.7% (134/177) |
| Required skills missed | **14.1%** (25/177) | 24.3% (43/177) |
| Optional skills tagged | 40.0% (20/50) | |
| Descriptions fully right (no wrong tag, no missed required skill) | 14/50 | 9/50 |

Wrong tags: 28 = 16 not on the skill list + 12 on the list but not asked for. Duplicates: 0. Right skill under a non-list name: 18.

## Failure patterns

**P1. Skill guessed from the company name** – 12 tags, 12 of the 16 descriptions from these companies; none of these skills appear in the text.

| company | skill | tags |
|---|---|---|
| Kosha Fintech | Blockchain | 3 |
| Lumen Cloud Systems | Kubernetes | 3 |
| Nimbus AI Labs | Machine Learning | 2 |
| Orbit Logistics | SAP | 4 |

**P2. Labels not on the skill list** – 16 wrong (soft skills) + 18 right skill with a non-list name.

| model_tag | tags |
|---|---|
| Leadership | 7 |
| Teamwork | 3 |
| Problem Solving | 3 |
| Communication | 2 |
| Time Management | 1 |

| model_tag | skill | tags |
|---|---|---|
| API | REST APIs | 1 |
| Excel | Microsoft Excel | 5 |
| Financial Modeling | Financial Modelling | 4 |
| JS | JavaScript | 1 |
| ML | Machine Learning | 1 |
| Node | Node.js | 4 |
| Postgres | PostgreSQL | 1 |
| Social Media | Social Media Marketing | 1 |

**P3. Required skill left out** – 25 of 177 required skills, in 20 descriptions. Examples: JD002 (React), JD003 (Git), JD008 (Machine Learning), JD009 (Microsoft Excel), JD010 (Interviewing), JD010 (HR Operations)

Where misses happen (tests of possible causes, not proof):

| phrasing | required | missed | miss_rate |
|---|---|---|---|
| Required: | 33 | 3 | 9.1 |
| We need someone who knows | 47 | 4 | 8.5 |
| You must be comfortable with | 28 | 5 | 17.9 |
| You will use ... every day | 69 | 13 | 18.8 |

'You will use ... every day' vs other phrasings: 13/69 vs 12/108, Fisher p = 0.185

Skill also in the job title (e.g. Machine Learning in 'Machine Learning Intern'): 3/8 missed vs 22/169, Fisher p = 0.086

| title | required | missed | miss_rate |
|---|---|---|---|
| Customer Support Intern | 15 | 5 | 33.3 |
| Backend Developer Intern | 19 | 4 | 21.1 |
| UI/UX Design Intern | 17 | 3 | 17.6 |
| Content Writer Intern | 15 | 2 | 13.3 |
| HR Intern | 15 | 2 | 13.3 |
| Finance Intern | 18 | 2 | 11.1 |
| Marketing Intern | 18 | 2 | 11.1 |
| Frontend Developer Intern | 19 | 2 | 10.5 |
| Machine Learning Intern | 22 | 2 | 9.1 |
| Data Analyst Intern | 19 | 1 | 5.3 |

| position | required | missed | miss_rate |
|---|---|---|---|
| 1 | 50 | 7 | 14.0 |
| 2 | 50 | 8 | 16.0 |
| 3 | 50 | 6 | 12.0 |
| 4 | 21 | 3 | 14.3 |
| 5 | 6 | 1 | 16.7 |

## By company

| company | jds | tags | wrong | missed_required |
|---|---|---|---|---|
| Brightlane Retail | 3 | 13 | 2 | 0 |
| Kite Learning | 6 | 23 | 2 | 4 |
| Kosha Fintech | 5 | 22 | 4 | 0 |
| Lumen Cloud Systems | 4 | 17 | 4 | 1 |
| Nimbus AI Labs | 2 | 9 | 2 | 1 |
| Orbit Logistics | 5 | 24 | 5 | 2 |
| Pebble Health | 9 | 30 | 2 | 7 |
| Saffron Foods | 5 | 19 | 1 | 3 |
| Tarang Media | 6 | 20 | 4 | 6 |
| Vayu Mobility | 5 | 23 | 2 | 1 |

## Proposed fix, simulated on the same 50 descriptions

Grounding check: keep a tag only if it maps to the skill list and that skill is named in the description (outside the job title and company name); rename synonyms to the list name.

| Measure | Before | After |
|---|---|---|
| Tags | 200 | 172 |
| Wrong tags | 28 | 0 |
| Right, lenient | 86.0% (172/200) | 100.0% (172/172) |
| Right, strict | 77.0% (154/200) | 100.0% (172/172) |
| Required skills tagged | 85.9% (152/177) | 85.9% (152/177) |

Tags dropped by the check: 28. It does not touch missed skills.

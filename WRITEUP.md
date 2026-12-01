# How often are the skill tags right?

**The check.** The truth is the set of skills from the 54-skill list that the description text explicitly asks for. The job title and company name don't count. Skills in the required sentence are *required*; skills after "is a plus", "Nice to have" or "Bonus if" are *optional*. A tag is **right** if it maps to a list skill the text asks for, required or optional. It is **wrong** if it isn't on the list (e.g. Leadership; "Communication" too, even though every description mentions communication) or if it is on the list but not asked for. A required or optional skill with no matching tag is **missed**. Synonyms (Node, Excel, "Financial Modeling") count as the right skill but are flagged, because exact matching on list names would fail on them, so I report a lenient and a strict score. All 50 descriptions were checked. The truth labels were built from the text alone, by a template parser and a separate dictionary scan that agree on all 50.

**The numbers** (95% intervals from resampling whole descriptions)

| | Lenient | Strict (list names only) |
|---|---|---|
| Tags right | **86.0% (172/200)**, 82.4–89.6 | 77.0% (154/200) |
| Required skills missed | **14.1% (25/177)** | 24.3% (43/177) |
| Optional skills tagged | 40.0% (20/50) | |
| Descriptions fully right | 14/50 | 9/50 |

The 28 wrong tags are 16 not on the list plus 12 on the list but not in the text. Another 18 tags are the right skill under a non-list name.

**Three ways it fails**
1. **It guesses skills from the company name** (12 wrong tags). SAP appears only at Orbit Logistics (JD004, JD040, JD047), Kubernetes only at Lumen Cloud Systems (JD007, JD012, JD025), and Blockchain and Machine Learning only at Kosha Fintech and Nimbus AI Labs (JD018, JD041). 12 of the 16 descriptions from these four companies got such a tag, and none of these skills appear in the text. These are the most harmful errors: they look like valid skills, so a list filter wouldn't catch them, and they send students to roles they can't do.
2. **It uses labels that aren't on the list** (16 wrong and 18 renamed). The wrong ones are soft skills: Leadership ×7 (JD003, JD011, JD040), Teamwork, Problem Solving (JD013, JD027, JD046), and Communication (JD023, JD031). The renamed ones are synonyms: Node (JD003), Excel (JD020), "Financial Modeling" (JD007).
3. **It drops required skills** (25 of 177, in 20 descriptions). JD010 misses Interviewing and HR Operations, JD043 misses REST APIs and PostgreSQL, and JD049 misses Microsoft Excel and Customer Support. Misses look higher in Customer Support roles (5/15), when the text says "You will use … every day" (13/69 vs 12/108, p = 0.19), and when the skill repeats the job title (3/8, p = 0.09). None of these is conclusive at this sample size.

**The fix I'd make first: a grounding check after the model.** Keep a tag only if it maps to the skill list (directly or through the synonym table) and that skill is named in the description outside the title and company name; rename synonyms to the list name. *Why first:* it removes the errors that do the most harm, it is cheap and deterministic, and it needs no retraining. Re-scored on these 50 descriptions, it drops all 28 wrong tags and loses no right ones: tags right goes from 86.0% to 100% (172/172), and strict from 77.0% to 100%. Recall stays at 85.9%, so the misses need a second step. *How to check it worked:* label 50–100 new descriptions blind, written in a freer style than this template, and pass the fix only if precision is at least 97% and recall drops by no more than 1 point. In production, track the share of tags the check drops each week; a sudden jump means the model or the descriptions changed.

**Limits:** the data is made up and templated, so text matching is easier than it would be on real descriptions. The intervals are wide at n = 50, and tags carry no required/optional flag.

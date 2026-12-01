"""Tests for run_audit.py. Run from the repo root:  python -m unittest discover tests"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run_audit as ra  # noqa: E402

SKILLS = ra.load_skills()
JDS = ra.load_jds()
ALIASES = ra.load_aliases()
GOLD, DISAGREE = ra.build_gold(JDS, SKILLS)
LABELS = ra.score_all(JDS, GOLD, SKILLS, ALIASES)


def gold_of(jd_id):
    g = GOLD[GOLD.jd_id == jd_id]
    return dict(zip(g.skill, g.level))


def verdicts(jd_id):
    L = LABELS[LABELS.jd_id == jd_id]
    return {(r.model_tag if isinstance(r.model_tag, str) else r.skill): r.verdict for r in L.itertuples()}


class TestTruthLabels(unittest.TestCase):
    def test_each_required_phrasing(self):
        self.assertEqual(gold_of("JD001")["Python"], "required")           # We need someone who knows
        self.assertEqual(gold_of("JD002")["React"], "required")            # You will use ... every day
        self.assertEqual(gold_of("JD003")["Git"], "required")              # You must be comfortable with
        self.assertEqual(gold_of("JD017")["Tally"], "required")            # Required:

    def test_each_optional_phrasing(self):
        self.assertEqual(gold_of("JD001")["Data Cleaning"], "optional")    # ... is a plus, not a must
        self.assertEqual(gold_of("JD006")["Prototyping"], "optional")      # Nice to have:
        self.assertEqual(gold_of("JD003")["Python"], "optional")           # Bonus if you have used

    def test_node_js_full_stop_does_not_break_parsing(self):
        self.assertIn("Node.js", gold_of("JD003"))
        self.assertEqual(gold_of("JD043"), {"REST APIs": "required", "PostgreSQL": "required",
                                             "Node.js": "required", "Git": "optional"})

    def test_substring_traps(self):
        found = ra.scan_skills("We use JavaScript, PostgreSQL and User Research. Rs 20,000.", SKILLS)
        self.assertEqual(found, {"JavaScript", "PostgreSQL", "User Research"})

    def test_title_is_ignored(self):
        # 'Machine Learning Intern' in the title; the text lists Machine Learning only as a bonus
        self.assertEqual(gold_of("JD038")["Machine Learning"], "optional")
        self.assertEqual(gold_of("JD029")["Customer Support"], "optional")

    def test_two_methods_agree_and_shape(self):
        self.assertEqual(DISAGREE, [])
        self.assertEqual(GOLD.jd_id.nunique(), 50)
        per = GOLD.groupby("jd_id")["level"].value_counts().unstack(fill_value=0)
        self.assertTrue(per["optional"].eq(1).all())
        self.assertTrue(per["required"].between(3, 5).all())

    def test_communication_is_not_truth(self):
        self.assertNotIn("Communication", set(GOLD.skill))


class TestNormalise(unittest.TestCase):
    def test_exact_case_and_spaces(self):
        self.assertEqual(ra.normalise_tag("  sql ", SKILLS, ALIASES), ("SQL", "exact"))

    def test_synonyms(self):
        self.assertEqual(ra.normalise_tag("Node", SKILLS, ALIASES), ("Node.js", "synonym"))
        self.assertEqual(ra.normalise_tag("Excel", SKILLS, ALIASES), ("Microsoft Excel", "synonym"))
        self.assertEqual(ra.normalise_tag("Financial Modeling", SKILLS, ALIASES), ("Financial Modelling", "synonym"))

    def test_off_list(self):
        self.assertEqual(ra.normalise_tag("Leadership", SKILLS, ALIASES), (None, "off_list"))

    def test_every_model_tag_has_a_decision(self):
        tags = {t for s in JDS.model_tags for t in ra.split_tags(s)}
        kinds = {ra.normalise_tag(t, SKILLS, ALIASES)[1] for t in tags}
        self.assertTrue(kinds <= {"exact", "synonym", "off_list"})


class TestScoring(unittest.TestCase):
    def test_synthetic_case(self):
        gold = {"Python": "required", "Node.js": "required", "SQL": "required", "Git": "optional"}
        tags = ["Python", "Node", "Leadership", "SAP", "Node.js"]
        rows = {(r["model_tag"] or r["skill"], r["verdict"]) for r in ra.score_jd("X", tags, gold, SKILLS, ALIASES)}
        self.assertEqual(rows, {("Python", "right"), ("Node", "right"), ("Leadership", "wrong"),
                                ("SAP", "wrong"), ("Node.js", "duplicate"), ("SQL", "missed"), ("Git", "missed")})

    def test_empty_tags(self):
        rows = ra.score_jd("X", [], {"SQL": "required"}, SKILLS, ALIASES)
        self.assertEqual([r["verdict"] for r in rows], ["missed"])
        c = ra.counts(ra.pd.DataFrame(rows))
        self.assertEqual(c["tags"], 0)

    def test_required_wins_if_in_both_sentences(self):
        text = "Required: SQL and Python. Bonus if you have used SQL."
        self.assertEqual(ra.parse_requirements(text, SKILLS)["SQL"][0], "required")

    def test_hand_checked_rows(self):
        self.assertEqual(verdicts("JD010"), {"Recruiting": "right", "Interviewing": "missed",
                                             "HR Operations": "missed", "Microsoft Excel": "missed"})
        self.assertEqual(verdicts("JD004")["SAP"], "wrong")
        v = verdicts("JD023")
        self.assertEqual((v["Communication"], v["Node"], v["API"]), ("wrong", "right", "right"))
        self.assertTrue(all(x == "right" for x in verdicts("JD034").values()))
        self.assertEqual(verdicts("JD043")["REST APIs"], "missed")

    def test_totals_reconcile(self):
        c = ra.counts(LABELS)
        self.assertEqual(c["tags"], 200)
        self.assertEqual(c["right_lenient"] + c["wrong"] + c["duplicates"], c["tags"])
        self.assertEqual(c["required_tagged"] + c["required_missed"], c["required_total"])


class TestFix(unittest.TestCase):
    def test_grounding_check_keeps_every_right_tag(self):
        kept, dropped = ra.grounded_tags(JDS, SKILLS, ALIASES)
        fixed = ra.counts(ra.score_all(JDS.assign(model_tags=kept), GOLD, SKILLS, ALIASES))
        before = ra.counts(LABELS)
        self.assertEqual(fixed["wrong"], 0)
        self.assertEqual(fixed["right_lenient"], before["right_lenient"])
        self.assertEqual(len(dropped), before["wrong"])


class TestOutputs(unittest.TestCase):
    def test_writeup_numbers_match_metrics(self):
        import json
        root = Path(__file__).resolve().parents[1]
        m = json.loads((root / "output" / "metrics.json").read_text())
        text = (root / "WRITEUP.md").read_text()
        c = m["counts"]
        for s in [f"{c['right_lenient']}/{c['tags']}", f"{c['right_strict']}/{c['tags']}",
                  f"{c['required_missed']}/{c['required_total']}", f"{c['optional_tagged']}/{c['optional_total']}",
                  f"{m['headline_pct']['precision_lenient']}%", f"{m['headline_pct']['required_miss_rate']}%"]:
            self.assertIn(s, text, f"write-up is missing {s}")


if __name__ == "__main__":
    unittest.main()

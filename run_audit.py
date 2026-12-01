"""
Skill-tag audit: how often are the model's skill tags right, and how often is a skill missed?

Run:   python run_audit.py
Tests: python -m unittest discover tests

Steps:
  1. Install missing packages (pandas, openpyxl).
  2. Build the truth labels from the description text only (two independent methods that must agree).
  3. Normalise the model's tags (exact list name / approved synonym / not on the list).
  4. Score every (jd_id, skill) pair as right, wrong or missed, with a reason.
  5. Compute metrics with counts and 95% intervals, plus breakdowns.
  6. Apply the proposed fix (a grounding check) to the same tags and re-score.
All rules are in CHECK.md; synonym decisions are in rules/aliases.csv.
No randomness except the bootstrap, which uses a fixed seed, so every run gives the same numbers.
"""

# ------------------------------------------------------------------ setup
import importlib.util
import subprocess
import sys

REQUIRED = {"pandas": "pandas>=2.0", "openpyxl": "openpyxl>=3.0"}


def ensure_packages():
    missing = [spec for mod, spec in REQUIRED.items() if importlib.util.find_spec(mod) is None]
    if not missing:
        return
    print("Installing missing packages:", ", ".join(missing))
    cmd = [sys.executable, "-m", "pip", "install", "--quiet", *missing]
    if subprocess.call(cmd) != 0 and subprocess.call(cmd + ["--break-system-packages"]) != 0:
        sys.exit("Could not install packages. Run: pip install " + " ".join(missing))


ensure_packages()

import json  # noqa: E402
import math  # noqa: E402
import random  # noqa: E402
import re  # noqa: E402
from pathlib import Path  # noqa: E402

import pandas as pd  # noqa: E402

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
RULES = HERE / "rules"
OUT = HERE / "output"
SEED = 7
N_BOOT = 2000

# The four ways a description introduces required skills, and the three for optional ones.
REQUIRED_PATTERNS = [
    re.compile(r"^We need someone who knows (?P<list>.+)\.$"),
    re.compile(r"^You will use (?P<list>.+) every day\.$"),
    re.compile(r"^You must be comfortable with (?P<list>.+)\.$"),
    re.compile(r"^Required: (?P<list>.+)\.$"),
]
OPTIONAL_PATTERNS = [
    re.compile(r"^Nice to have: (?P<list>.+)\.$"),
    re.compile(r"^Bonus if you have used (?P<list>.+)\.$"),
    re.compile(r"^(?P<list>.+) is a plus, not a must\.$"),
]
PHRASING = {0: "We need someone who knows", 1: "You will use ... every day",
            2: "You must be comfortable with", 3: "Required:"}


# ------------------------------------------------------------------ load
def load_skills(path=DATA / "skill-list.csv"):
    skills = pd.read_csv(path)["skill"].dropna().str.strip()
    skills = [s for s in skills if s]
    assert len(skills) == len(set(skills)), "duplicate skill in skill list"
    return skills


def load_jds(path=DATA / "job-descriptions-tagged.csv"):
    jds = pd.read_csv(path, dtype=str, keep_default_na=False)
    for c in jds.columns:
        jds[c] = jds[c].str.strip()
    return jds


def load_aliases(path=RULES / "aliases.csv"):
    a = pd.read_csv(path, dtype=str, keep_default_na=False)
    return {row.model_tag.strip().lower(): row for row in a.itertuples(index=False)}


# ------------------------------------------------------------------ truth labels
def split_sentences(text):
    """Split on a full stop followed by whitespace and a capital letter.
    'Node.js and Git' is safe because there is no space after the dot in Node.js."""
    return [s.strip() for s in re.split(r"(?<=\.)\s+(?=[A-Z])", text.strip()) if s.strip()]


def split_list(s):
    return [x.strip() for x in re.split(r",\s*|\s+and\s+", s) if x.strip()]


def parse_requirements(description, skills):
    """Method A: read the template sentences.
    Returns {skill: (level, sentence, phrasing, position_in_list, list_length)}."""
    found = {}
    skill_set = set(skills)
    for sent in split_sentences(description):
        for level, patterns in (("required", REQUIRED_PATTERNS), ("optional", OPTIONAL_PATTERNS)):
            for i, pat in enumerate(patterns):
                m = pat.match(sent)
                if not m:
                    continue
                items = split_list(m.group("list"))
                for pos, item in enumerate(items, 1):
                    if item not in skill_set:
                        raise ValueError(f"'{item}' in '{sent}' is not on the skill list")
                    if item in found and found[item][0] == "required":
                        continue  # required wins if a skill is in both sentences
                    found[item] = (level, sent, PHRASING[i] if level == "required" else None, pos, len(items))
    return found


def scan_skills(text, skills, ignore=()):
    """Method B: find every listed skill named anywhere in the text.
    Longest names first, whole words only, case-sensitive, so 'JavaScript' does not count as Java,
    'PostgreSQL' not as SQL, 'User Research' not as Research and 'Rs' not as R.
    Strings in `ignore` (job title, company) are blanked first."""
    for s in ignore:
        if s:
            text = text.replace(s, " " * len(s))
    found = set()
    for skill in sorted(skills, key=len, reverse=True):
        pat = re.compile(r"(?<![A-Za-z0-9.+#])" + re.escape(skill) + r"(?![A-Za-z0-9+#])")
        for m in pat.finditer(text):
            found.add(skill)
            text = text[:m.start()] + " " * (m.end() - m.start()) + text[m.end():]
    return found


def build_gold(jds, skills):
    rows, disagreements = [], []
    for jd in jds.itertuples(index=False):
        parsed = parse_requirements(jd.description, skills)
        scanned = scan_skills(jd.description, skills, ignore=(jd.title, jd.company))
        if set(parsed) != scanned:
            disagreements.append((jd.jd_id, sorted(set(parsed) ^ scanned)))
        for skill, (level, sent, phrasing, pos, n_items) in parsed.items():
            rows.append({"jd_id": jd.jd_id, "skill": skill, "level": level, "evidence": sent,
                         "phrasing": phrasing or "", "position": pos if level == "required" else None,
                         "list_length": n_items if level == "required" else None})
    return pd.DataFrame(rows), disagreements


# ------------------------------------------------------------------ normalise tags
def normalise_tag(tag, skills, aliases):
    """Return (canonical_skill or None, kind) where kind is exact / synonym / off_list."""
    t = tag.strip()
    lower = {s.lower(): s for s in skills}
    if t.lower() in lower:
        return lower[t.lower()], "exact"
    if t.lower() in aliases:
        return aliases[t.lower()].maps_to, "synonym"
    return None, "off_list"


def split_tags(tag_string):
    return [t.strip() for t in tag_string.split(";") if t.strip()]


# ------------------------------------------------------------------ scoring
def score_jd(jd_id, tags, gold_jd, skills, aliases):
    """gold_jd: {skill: level}. Returns long-format rows, one per tag and one per missed skill."""
    rows, seen = [], set()
    for tag in tags:
        canon, kind = normalise_tag(tag, skills, aliases)
        base = {"jd_id": jd_id, "model_tag": tag, "skill": canon}
        if canon is None:
            rows.append({**base, "verdict": "wrong", "reason": "not on the skill list", "level": None,
                         "label": "off_list"})
        elif canon in seen:
            rows.append({**base, "verdict": "duplicate", "reason": "skill already tagged", "level": None,
                         "label": kind})
        elif canon in gold_jd:
            rows.append({**base, "verdict": "right", "level": gold_jd[canon], "label": kind,
                         "reason": "asked for in text" + (" (non-list name)" if kind == "synonym" else "")})
        else:
            rows.append({**base, "verdict": "wrong", "reason": "on the list but not asked for in text",
                         "level": None, "label": kind})
        if canon is not None:
            seen.add(canon)
    for skill, level in gold_jd.items():
        if skill not in seen:
            rows.append({"jd_id": jd_id, "model_tag": None, "skill": skill, "verdict": "missed",
                         "reason": f"{level} skill not tagged", "level": level, "label": None})
    return rows


def score_all(jds, gold, skills, aliases, tag_col="model_tags"):
    gmap = {k: dict(zip(g.skill, g.level)) for k, g in gold.groupby("jd_id")}
    rows = []
    for jd in jds.itertuples(index=False):
        rows += score_jd(jd.jd_id, split_tags(getattr(jd, tag_col)), gmap.get(jd.jd_id, {}), skills, aliases)
    return pd.DataFrame(rows)


def counts(labels, jd_ids=None):
    """All the counts behind the headline numbers."""
    L = labels if jd_ids is None else labels[labels.jd_id.isin(jd_ids)]
    tags = L[L.model_tag.notna()]
    right = tags[tags.verdict == "right"]
    c = {
        "tags": len(tags),
        "right_lenient": len(right),
        "right_strict": int((right.label == "exact").sum()),
        "wrong": int((tags.verdict == "wrong").sum()),
        "wrong_off_list": int(((tags.verdict == "wrong") & (tags.label == "off_list")).sum()),
        "wrong_not_in_text": int(((tags.verdict == "wrong") & (tags.label != "off_list")).sum()),
        "duplicates": int((tags.verdict == "duplicate").sum()),
        "synonym_labels": int((right.label == "synonym").sum()),
        "required_total": int(((L.level == "required") & L.verdict.isin(["right", "missed"])).sum()),
        "required_tagged": int(((right.level == "required")).sum()),
        "required_tagged_strict": int(((right.level == "required") & (right.label == "exact")).sum()),
        "required_missed": int(((L.verdict == "missed") & (L.level == "required")).sum()),
        "optional_total": int(((L.level == "optional") & L.verdict.isin(["right", "missed"])).sum()),
        "optional_tagged": int((right.level == "optional").sum()),
        "optional_missed": int(((L.verdict == "missed") & (L.level == "optional")).sum()),
    }
    return c


def pct(a, b):
    return 100 * a / b if b else float("nan")


def headline(c):
    return {
        "precision_lenient": pct(c["right_lenient"], c["tags"]),
        "precision_strict": pct(c["right_strict"], c["tags"]),
        "required_recall": pct(c["required_tagged"], c["required_total"]),
        "required_recall_strict": pct(c["required_tagged_strict"], c["required_total"]),
        "required_miss_rate": pct(c["required_missed"], c["required_total"]),
        "optional_recall": pct(c["optional_tagged"], c["optional_total"]),
    }


def bootstrap(labels, jd_ids, n=N_BOOT, seed=SEED):
    """95% intervals by resampling whole job descriptions (tags in one JD are not independent)."""
    rng = random.Random(seed)
    per_jd = {j: counts(labels, [j]) for j in jd_ids}
    keys = list(headline(counts(labels)).keys())
    draws = {k: [] for k in keys}
    for _ in range(n):
        sample = [per_jd[rng.choice(jd_ids)] for _ in jd_ids]
        tot = {k: sum(s[k] for s in sample) for k in sample[0]}
        for k, v in headline(tot).items():
            draws[k].append(v)
    ci = {}
    for k, v in draws.items():
        v = sorted(x for x in v if not math.isnan(x))
        ci[k] = (v[int(0.025 * len(v))], v[int(0.975 * len(v)) - 1])
    return ci


def fisher_two_sided(a, b, c, d):
    """Fisher's exact test for [[a, b], [c, d]] (no scipy needed)."""
    r1, c1, n = a + b, a + c, a + b + c + d

    def p(x):
        return math.comb(r1, x) * math.comb(n - r1, c1 - x) / math.comb(n, c1)
    p_obs = p(a)
    lo, hi = max(0, c1 - (n - r1)), min(r1, c1)
    return min(1.0, sum(p(x) for x in range(lo, hi + 1) if p(x) <= p_obs * (1 + 1e-9)))


# ------------------------------------------------------------------ per-JD sheet
def per_jd_table(jds, gold, labels):
    out = []
    for jd in jds.itertuples(index=False):
        L = labels[labels.jd_id == jd.jd_id]
        g = gold[gold.jd_id == jd.jd_id]
        right = L[L.verdict == "right"]
        wrong = L[L.verdict == "wrong"]
        fmt_right = [f"{r.model_tag}" + (f" (= {r.skill})" if r.label == "synonym" else "") for r in right.itertuples()]
        fmt_wrong = [f"{r.model_tag} ({'not on list' if r.label == 'off_list' else 'not in text'})" for r in wrong.itertuples()]
        miss_req = L[(L.verdict == "missed") & (L.level == "required")].skill.tolist()
        miss_opt = L[(L.verdict == "missed") & (L.level == "optional")].skill.tolist()
        out.append({
            "jd_id": jd.jd_id, "title": jd.title, "company": jd.company, "model_tags": jd.model_tags,
            "asked_required": "; ".join(g[g.level == "required"].skill),
            "asked_optional": "; ".join(g[g.level == "optional"].skill),
            "right_tags": "; ".join(fmt_right), "wrong_tags": "; ".join(fmt_wrong),
            "missing_required": "; ".join(miss_req), "missing_optional": "; ".join(miss_opt),
            "duplicates": "; ".join(L[L.verdict == "duplicate"].model_tag),
            "n_tags": int(L.model_tag.notna().sum()), "n_right": len(right), "n_wrong": len(wrong),
            "n_missing_required": len(miss_req),
            "fully_right": len(wrong) == 0 and len(miss_req) == 0,
            "fully_right_strict": len(wrong) == 0 and len(miss_req) == 0 and (right.label == "exact").all(),
        })
    return pd.DataFrame(out)


# ------------------------------------------------------------------ fix
def grounded_tags(jds, skills, aliases):
    """The proposed fix: keep a tag only if it maps to the skill list and that skill is named in the
    description (outside the job title and company name); rename synonyms to the list name."""
    kept, dropped = [], []
    for jd in jds.itertuples(index=False):
        in_text = scan_skills(jd.description, skills, ignore=(jd.title, jd.company))
        keep = []
        for t in split_tags(jd.model_tags):
            canon, _ = normalise_tag(t, skills, aliases)
            if canon is not None and canon in in_text:
                if canon not in keep:
                    keep.append(canon)
            else:
                dropped.append((jd.jd_id, t))
        kept.append("; ".join(keep))
    return kept, dropped


# ------------------------------------------------------------------ report
def md_table(df, index=True):
    """Markdown table without the tabulate dependency."""
    d = df.reset_index() if index else df
    head = "| " + " | ".join(str(c) for c in d.columns) + " |"
    sep = "|" + "---|" * len(d.columns)
    body = ["| " + " | ".join("" if pd.isna(v) else str(v) for v in row) + " |" for row in d.itertuples(index=False)]
    return "\n".join([head, sep, *body])


def fmt(x):
    return f"{x:.1f}%"


def build_report(jds, gold, labels, per_jd, fixed_labels, dropped):
    ids = jds.jd_id.tolist()
    c = counts(labels)
    h = headline(c)
    ci = bootstrap(labels, ids)
    cf = counts(fixed_labels)
    hf = headline(cf)
    j = jds.set_index("jd_id")
    L = labels.merge(j[["title", "company"]], left_on="jd_id", right_index=True)
    tags = L[L.model_tag.notna()]
    wrong = tags[tags.verdict == "wrong"]
    missed_req = L[(L.verdict == "missed") & (L.level == "required")]

    # failure patterns
    p1 = wrong[wrong.label != "off_list"]
    p2_off = wrong[wrong.label == "off_list"]
    p2_syn = tags[(tags.verdict == "right") & (tags.label == "synonym")]
    p1_by_company = p1.groupby(["company", "skill"]).size().rename("tags").reset_index()
    themed = p1.company.unique()
    jds_themed = jds[jds.company.isin(themed)]
    jds_hit = p1.jd_id.nunique()

    # where misses happen
    g_req = gold[gold.level == "required"].merge(
        L[(L.verdict == "missed")][["jd_id", "skill"]].assign(missed=1), on=["jd_id", "skill"], how="left")
    g_req["missed"] = g_req.missed.fillna(0).astype(int)
    g_req = g_req.merge(j[["title"]], left_on="jd_id", right_index=True)
    g_req["title_echo"] = g_req.apply(lambda r: r.skill in r.title, axis=1)
    by_phrase = g_req.groupby("phrasing").missed.agg(required="size", missed="sum")
    by_phrase["miss_rate"] = (100 * by_phrase.missed / by_phrase.required).round(1)
    every_day = g_req[g_req.phrasing == PHRASING[1]]
    other = g_req[g_req.phrasing != PHRASING[1]]
    p_phrase = fisher_two_sided(int(every_day.missed.sum()), int(len(every_day) - every_day.missed.sum()),
                                int(other.missed.sum()), int(len(other) - other.missed.sum()))
    by_role = g_req.groupby("title").missed.agg(required="size", missed="sum")
    by_role["miss_rate"] = (100 * by_role.missed / by_role.required).round(1)
    by_pos = g_req.assign(position=g_req.position.astype(int)).groupby("position").missed.agg(required="size", missed="sum")
    by_pos["miss_rate"] = (100 * by_pos.missed / by_pos.required).round(1)
    echo = g_req.groupby("title_echo").missed.agg(required="size", missed="sum")
    e_t = echo.loc[True]
    e_f = echo.loc[False]
    p_echo = fisher_two_sided(int(e_t.missed), int(e_t.required - e_t.missed), int(e_f.missed), int(e_f.required - e_f.missed))
    by_company = per_jd.groupby("company").agg(jds=("jd_id", "size"), tags=("n_tags", "sum"),
                                               wrong=("n_wrong", "sum"), missed_required=("n_missing_required", "sum"))

    perfect = int(per_jd.fully_right.sum())
    perfect_strict = int(per_jd.fully_right_strict.sum())

    metrics = {"counts": c, "headline_pct": {k: round(v, 1) for k, v in h.items()},
               "ci95_pct": {k: [round(a, 1), round(b, 1)] for k, (a, b) in ci.items()},
               "jds": len(ids), "jds_fully_right": perfect, "jds_fully_right_strict": perfect_strict,
               "patterns": {"P1_not_in_text": len(p1), "P2_off_list": len(p2_off), "P2_synonym_labels": len(p2_syn),
                            "P3_missed_required": len(missed_req)},
               "p1_companies": sorted(themed.tolist()), "p1_jds_hit": jds_hit,
               "p1_jds_from_those_companies": len(jds_themed),
               "fix": {"counts": cf, "headline_pct": {k: round(v, 1) for k, v in hf.items()},
                       "tags_dropped": len(dropped)},
               "misses": {"every_day_phrasing": [int(every_day.missed.sum()), len(every_day)],
                          "other_phrasing": [int(other.missed.sum()), len(other)],
                          "fisher_p_phrasing": round(p_phrase, 3),
                          "title_echo": [int(e_t.missed), int(e_t.required)],
                          "not_title_echo": [int(e_f.missed), int(e_f.required)],
                          "fisher_p_title_echo": round(p_echo, 3)}}

    def ex(df, n=3):
        return ", ".join(f"{r.jd_id} ({r.skill if pd.isna(r.model_tag) else r.model_tag})" for r in df.head(n).itertuples())

    md = []
    w = md.append
    w("# Metrics: skill-tag audit\n")
    w(f"All {len(ids)} job descriptions checked (no sampling). Every rate shows its counts. "
      f"95% intervals come from resampling whole descriptions ({N_BOOT} draws, seed {SEED}).\n")
    w("## Headline\n")
    w("| Measure | Lenient (synonyms count) | Strict (exact list names only) |\n|---|---|---|")
    w(f"| Tags that are right | **{fmt(h['precision_lenient'])}** ({c['right_lenient']}/{c['tags']}), CI {ci['precision_lenient'][0]:.1f}–{ci['precision_lenient'][1]:.1f} "
      f"| {fmt(h['precision_strict'])} ({c['right_strict']}/{c['tags']}), CI {ci['precision_strict'][0]:.1f}–{ci['precision_strict'][1]:.1f} |")
    w(f"| Required skills tagged | **{fmt(h['required_recall'])}** ({c['required_tagged']}/{c['required_total']}), CI {ci['required_recall'][0]:.1f}–{ci['required_recall'][1]:.1f} "
      f"| {fmt(h['required_recall_strict'])} ({c['required_tagged_strict']}/{c['required_total']}) |")
    w(f"| Required skills missed | **{fmt(h['required_miss_rate'])}** ({c['required_missed']}/{c['required_total']}) | {fmt(100 - h['required_recall_strict'])} ({c['required_total'] - c['required_tagged_strict']}/{c['required_total']}) |")
    w(f"| Optional skills tagged | {fmt(h['optional_recall'])} ({c['optional_tagged']}/{c['optional_total']}) | |")
    w(f"| Descriptions fully right (no wrong tag, no missed required skill) | {perfect}/{len(ids)} | {perfect_strict}/{len(ids)} |\n")
    w(f"Wrong tags: {c['wrong']} = {c['wrong_off_list']} not on the skill list + {c['wrong_not_in_text']} on the list but not asked for. "
      f"Duplicates: {c['duplicates']}. Right skill under a non-list name: {c['synonym_labels']}.\n")
    w("## Failure patterns\n")
    w(f"**P1. Skill guessed from the company name** – {len(p1)} tags, {jds_hit} of the {len(jds_themed)} descriptions from these companies; none of these skills appear in the text.\n")
    w(md_table(p1_by_company, index=False) + "\n")
    w(f"**P2. Labels not on the skill list** – {len(p2_off)} wrong (soft skills) + {len(p2_syn)} right skill with a non-list name.\n")
    w(md_table(p2_off.groupby("model_tag").size().rename("tags").sort_values(ascending=False).to_frame()) + "\n")
    w(md_table(p2_syn.groupby(["model_tag", "skill"]).size().rename("tags").to_frame()) + "\n")
    w(f"**P3. Required skill left out** – {len(missed_req)} of {c['required_total']} required skills, in {missed_req.jd_id.nunique()} descriptions. Examples: {ex(missed_req.sort_values('jd_id'), 6)}\n")
    w("Where misses happen (tests of possible causes, not proof):\n")
    w(md_table(by_phrase) + "\n")
    w(f"'You will use ... every day' vs other phrasings: {int(every_day.missed.sum())}/{len(every_day)} vs {int(other.missed.sum())}/{len(other)}, Fisher p = {p_phrase:.3f}\n")
    w(f"Skill also in the job title (e.g. Machine Learning in 'Machine Learning Intern'): {int(e_t.missed)}/{int(e_t.required)} missed vs {int(e_f.missed)}/{int(e_f.required)}, Fisher p = {p_echo:.3f}\n")
    w(md_table(by_role.sort_values("miss_rate", ascending=False)) + "\n")
    w(md_table(by_pos) + "\n")
    w("## By company\n")
    w(md_table(by_company) + "\n")
    w("## Proposed fix, simulated on the same 50 descriptions\n")
    w("Grounding check: keep a tag only if it maps to the skill list and that skill is named in the description "
      "(outside the job title and company name); rename synonyms to the list name.\n")
    w("| Measure | Before | After |\n|---|---|---|")
    w(f"| Tags | {c['tags']} | {cf['tags']} |")
    w(f"| Wrong tags | {c['wrong']} | {cf['wrong']} |")
    w(f"| Right, lenient | {fmt(h['precision_lenient'])} ({c['right_lenient']}/{c['tags']}) | {fmt(hf['precision_lenient'])} ({cf['right_lenient']}/{cf['tags']}) |")
    w(f"| Right, strict | {fmt(h['precision_strict'])} ({c['right_strict']}/{c['tags']}) | {fmt(hf['precision_strict'])} ({cf['right_strict']}/{cf['tags']}) |")
    w(f"| Required skills tagged | {fmt(h['required_recall'])} ({c['required_tagged']}/{c['required_total']}) | {fmt(hf['required_recall'])} ({cf['required_tagged']}/{cf['required_total']}) |\n")
    w(f"Tags dropped by the check: {len(dropped)}. It does not touch missed skills.\n")
    fix_table = pd.DataFrame([{"measure": k, "before": c[k], "after": cf[k]} for k in c])
    return metrics, "\n".join(md), fix_table


# ------------------------------------------------------------------ main
def main():
    skills = load_skills()
    jds = load_jds()
    aliases = load_aliases()
    print(f"Loaded {len(skills)} skills, {len(jds)} job descriptions, "
          f"{sum(len(split_tags(t)) for t in jds.model_tags)} model tags.")

    gold, disagreements = build_gold(jds, skills)
    if disagreements:
        print("Truth-label methods disagree (review by hand):", disagreements)
    else:
        print("Truth labels: template parser and dictionary scan agree on all", len(jds), "descriptions.")

    tag_decisions = []
    for t in sorted({t for s in jds.model_tags for t in split_tags(s)}):
        canon, kind = normalise_tag(t, skills, aliases)
        n = sum(t in split_tags(s) for s in jds.model_tags)
        tag_decisions.append({"model_tag": t, "kind": kind, "maps_to": canon, "times_used": n})
    tag_decisions = pd.DataFrame(tag_decisions)

    labels = score_all(jds, gold, skills, aliases)
    per_jd = per_jd_table(jds, gold, labels)

    kept, dropped = grounded_tags(jds, skills, aliases)
    fixed_labels = score_all(jds.assign(model_tags=kept), gold, skills, aliases)

    metrics, md, fix_table = build_report(jds, gold, labels, per_jd, fixed_labels, dropped)

    # self-checks: stop if anything does not add up
    c = metrics["counts"]
    assert not disagreements
    assert gold.groupby("jd_id")["level"].apply(lambda s: (s == "optional").sum()).eq(1).all()
    assert c["right_lenient"] + c["wrong"] + c["duplicates"] == c["tags"]
    assert c["required_tagged"] + c["required_missed"] == c["required_total"]
    assert c["optional_tagged"] + c["optional_missed"] == c["optional_total"]
    assert c["required_total"] + c["optional_total"] == len(gold)

    OUT.mkdir(exist_ok=True)
    gold.to_csv(OUT / "gold_skills.csv", index=False)
    tag_decisions.to_csv(OUT / "tag_decisions.csv", index=False)
    long = labels.merge(jds[["jd_id", "title", "company"]], on="jd_id")[
        ["jd_id", "title", "company", "model_tag", "skill", "verdict", "reason", "level", "label"]]
    long.to_csv(OUT / "labels_long.csv", index=False)
    per_jd.to_csv(OUT / "labels_per_jd.csv", index=False)
    fix_table.to_csv(OUT / "fix_before_after.csv", index=False)
    with pd.ExcelWriter(OUT / "labels.xlsx", engine="openpyxl") as xw:
        per_jd.to_excel(xw, sheet_name="per_description", index=False)
        long.to_excel(xw, sheet_name="every_tag_and_miss", index=False)
        gold.to_excel(xw, sheet_name="what_each_jd_asks_for", index=False)
        tag_decisions.to_excel(xw, sheet_name="tag_name_decisions", index=False)
        for ws in xw.book.worksheets:
            ws.freeze_panes = "B2"
            for col in ws.columns:
                width = max(len(str(c.value or "")) for c in col[:60])
                ws.column_dimensions[col[0].column_letter].width = min(max(10, width + 2), 60)
    (OUT / "metrics.md").write_text(md, encoding="utf-8")
    (OUT / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    h, ci = metrics["headline_pct"], metrics["ci95_pct"]
    print(f"\nTags right (lenient): {h['precision_lenient']}% ({c['right_lenient']}/{c['tags']}), CI {ci['precision_lenient']}")
    print(f"Tags right (strict):  {h['precision_strict']}% ({c['right_strict']}/{c['tags']})")
    print(f"Required missed:      {h['required_miss_rate']}% ({c['required_missed']}/{c['required_total']})")
    print(f"Optional tagged:      {h['optional_recall']}% ({c['optional_tagged']}/{c['optional_total']})")
    print(f"Fully right JDs:      {metrics['jds_fully_right']}/{metrics['jds']} (strict {metrics['jds_fully_right_strict']})")
    print(f"After fix: tags right {metrics['fix']['headline_pct']['precision_lenient']}%, "
          f"required tagged {metrics['fix']['headline_pct']['required_recall']}%")
    print(f"\nWrote outputs to {OUT}")


if __name__ == "__main__":
    main()

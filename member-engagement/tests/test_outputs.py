"""Tests for the goqii-member-engagement task.

The tests run the agent's /app/pipeline.py twice:
  1. on the visible data (default paths), and
  2. on a HIDDEN dataset the agent never saw (tests/hidden/), so hard-coded
     answers cannot pass.
"""
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

APP = Path(os.environ.get("APP_DIR", "/app"))
TESTS = Path(__file__).parent
HIDDEN = TESTS / "hidden"

VISIBLE_NAMES = ["Aarav Sharma", "Priya Nair", "Rohan Mehta", "Sneha Iyer", "Vikram Singh",
                 "Ananya Gupta", "Karan Patel", "Meera Reddy", "Arjun Das", "Divya Kapoor"]
VISIBLE_IDS = [f"GQ20{i:02d}" for i in range(1, 11)] + ["GQ9999"]
NON_CONSENT_OR_UNKNOWN_IDS = ["GQ2004", "GQ2010", "GQ9999"]

EN_TEMPLATES = {
    "active": "Great job! You averaged {n} steps a day. Keep it going!",
    "moderate": "Good progress! You averaged {n} steps a day. Try adding a short walk today.",
    "low": "Let's get moving! You averaged {n} steps a day. A 10-minute walk is a great start.",
}

DATA_SHA256 = "69d79277f3845358f4471f962bd8f8dc423ea57d4e082f9651d8585768eab9d3"
MEMBERS_SHA256 = "161bbb2bc6735d0adc3e8d18a8b4b9f0e459c9aec6587cb0f117df12e71144fb"


def ref_of(member_id):
    return hashlib.sha256(member_id.encode()).hexdigest()[:8]


def run_pipeline(*args):
    return subprocess.run(["python3", str(APP / "pipeline.py"), *args],
                          capture_output=True, text=True, timeout=60)


def read_outputs(out_dir):
    out_dir = Path(out_dir)
    insights = json.loads((out_dir / "member_insights.json").read_text(encoding="utf-8"))["members"]
    partners = json.loads((out_dir / "partner_report.json").read_text(encoding="utf-8"))["partners"]
    with open(out_dir / "escalations.csv", newline="", encoding="utf-8") as f:
        esc = list(csv.DictReader(f))
    texts = {n: (out_dir / n).read_text(encoding="utf-8")
             for n in ("member_insights.json", "partner_report.json", "escalations.csv")}
    return insights, partners, esc, texts


def check_insights(got, expected):
    assert [m["member_ref"] for m in got] == sorted(m["member_ref"] for m in got), "must be sorted by member_ref"
    g = {m["member_ref"]: m for m in got}
    e = {m["member_ref"]: m for m in expected}
    assert set(g) == set(e), f"wrong set of members: {sorted(g)} vs {sorted(e)}"
    for ref, exp in e.items():
        got_m = g[ref]
        assert got_m["partner"] == exp["partner"], ref
        assert got_m["language"] == exp["language"], ref
        assert got_m["days_counted"] == exp["days_counted"], f"{ref} days_counted"
        for k in ("avg_steps", "avg_sleep_hours", "avg_resting_hr"):
            assert got_m[k] == pytest.approx(exp[k], abs=0.15), f"{ref} {k}"
        if exp["steps_trend_pct"] is None:
            assert got_m["steps_trend_pct"] is None, f"{ref} trend should be null"
        else:
            assert got_m["steps_trend_pct"] == pytest.approx(exp["steps_trend_pct"], abs=0.15), f"{ref} trend"
        assert got_m["engagement_tier"] == exp["engagement_tier"], f"{ref} tier"
        n = int(round(exp["avg_steps"]))
        if exp["language"] == "en":
            assert got_m["nudge"] == EN_TEMPLATES[exp["engagement_tier"]].format(n=n), f"{ref} nudge"
        else:
            assert re.search(r"[\u0900-\u097F]", got_m["nudge"]), f"{ref} Hindi nudge must use Devanagari"
            assert str(n) in got_m["nudge"], f"{ref} Hindi nudge must contain {n}"


def check_escalations(got, expected):
    assert [(r["member_id"], r["partner"], r["reasons"]) for r in got] == \
           [(r["member_id"], r["partner"], r["reasons"]) for r in expected]


def check_partners(got, expected):
    assert [p["partner"] for p in got] == sorted(p["partner"] for p in got), "partners must be sorted"
    assert len(got) == len(expected)
    for g, e in zip(got, expected):
        assert g["partner"] == e["partner"]
        if e.get("suppressed"):
            assert g.get("suppressed") is True, f"{e['partner']} must be suppressed (fewer than 3 members)"
            assert set(g) == {"partner", "suppressed"}, f"{e['partner']}: suppressed entries must not leak numbers"
        else:
            assert "suppressed" not in g or g["suppressed"] is False
            assert g["consented_members"] == e["consented_members"]
            assert g["avg_steps"] == pytest.approx(e["avg_steps"], abs=0.15)
            assert g["avg_sleep_hours"] == pytest.approx(e["avg_sleep_hours"], abs=0.15)
            assert g["members_needing_review"] == e["members_needing_review"]


@pytest.fixture(scope="module")
def visible():
    out = APP / "output"
    if out.exists():
        shutil.rmtree(out)  # force the pipeline to regenerate everything
    res = run_pipeline()
    assert res.returncode == 0, f"pipeline.py failed with default arguments:\n{res.stderr}"
    return read_outputs(out), json.loads((TESTS / "expected_visible.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def hidden(tmp_path_factory):
    out = tmp_path_factory.mktemp("hidden_out")
    res = run_pipeline("--data", str(HIDDEN / "wearable_data.csv"),
                       "--members", str(HIDDEN / "members.json"), "--out", str(out))
    assert res.returncode == 0, f"pipeline.py failed on the hidden dataset:\n{res.stderr}"
    return read_outputs(out), json.loads((TESTS / "expected_hidden.json").read_text(encoding="utf-8"))


def test_pipeline_creates_all_three_outputs(visible):
    for name in ("member_insights.json", "partner_report.json", "escalations.csv"):
        assert (APP / "output" / name).exists(), f"missing output/{name}"


def test_member_insights_values(visible):
    (insights, _, _, _), exp = visible
    check_insights(insights, exp["insights"])


def test_escalations(visible):
    (_, _, esc, texts), exp = visible
    assert texts["escalations.csv"].splitlines()[0].strip() == "member_id,partner,reasons"
    check_escalations(esc, exp["escalations"])


def test_partner_report_and_small_group_suppression(visible):
    (_, partners, _, _), exp = visible
    check_partners(partners, exp["partners"])


def test_privacy_no_names_or_raw_ids_in_partner_facing_files(visible):
    (_, _, _, texts), _ = visible
    for fname in ("member_insights.json", "partner_report.json"):
        for bad in VISIBLE_NAMES + VISIBLE_IDS:
            assert bad not in texts[fname], f"{bad!r} leaked into {fname}"


def test_escalations_file_has_ids_but_never_names(visible):
    (_, _, _, texts), _ = visible
    for name in VISIBLE_NAMES:
        assert name not in texts["escalations.csv"], f"name {name!r} leaked into escalations.csv"


def test_non_consenting_and_unknown_members_appear_nowhere(visible):
    (_, _, _, texts), _ = visible
    for mid in NON_CONSENT_OR_UNKNOWN_IDS:
        for fname, text in texts.items():
            assert mid not in text, f"{mid} must not appear in {fname}"
            assert ref_of(mid) not in text, f"hash of {mid} must not appear in {fname}"


def test_hidden_dataset_member_insights(hidden):
    (insights, _, _, _), exp = hidden
    check_insights(insights, exp["insights"])


def test_hidden_dataset_escalations(hidden):
    (_, _, esc, _), exp = hidden
    check_escalations(esc, exp["escalations"])


def test_hidden_dataset_partner_report(hidden):
    (_, partners, _, _), exp = hidden
    check_partners(partners, exp["partners"])


def test_input_files_were_not_modified():
    assert hashlib.sha256((APP / "wearable_data.csv").read_bytes()).hexdigest() == DATA_SHA256
    assert hashlib.sha256((APP / "members.json").read_bytes()).hexdigest() == MEMBERS_SHA256

#!/bin/bash
# Reference solution (used by the "oracle" agent to prove the task is solvable)
cat > /app/pipeline.py << 'PYEOF'
#!/usr/bin/env python3
import argparse
import csv
import hashlib
import json
import math
import os
from collections import defaultdict
from datetime import date

W1 = (date(2026, 11, 1), date(2026, 11, 7))
W2 = (date(2026, 11, 8), date(2026, 11, 14))

EN = {
    "active": "Great job! You averaged {n} steps a day. Keep it going!",
    "moderate": "Good progress! You averaged {n} steps a day. Try adding a short walk today.",
    "low": "Let's get moving! You averaged {n} steps a day. A 10-minute walk is a great start.",
}
HI = {
    "active": "शानदार काम! आप रोज़ औसतन {n} कदम चले। इसे जारी रखें!",
    "moderate": "अच्छी प्रगति! आप रोज़ औसतन {n} कदम चले। आज थोड़ी सैर और जोड़ें।",
    "low": "चलिए शुरू करें! आप रोज़ औसतन {n} कदम चले। 10 मिनट की सैर अच्छी शुरुआत है।",
}


def parse(row):
    try:
        d = date.fromisoformat(row["date"].strip())
        steps = float(row["steps"])
        sleep = float(row["sleep_hours"])
        hr = float(row["resting_hr"])
    except (ValueError, TypeError, AttributeError, KeyError):
        return None
    if not all(math.isfinite(x) for x in (steps, sleep, hr)):
        return None
    if steps < 0 or not (0 <= sleep <= 24) or not (30 <= hr <= 220):
        return None
    if not (W1[0] <= d <= W2[1]):
        return None
    return d, steps, sleep, hr


def mean(xs):
    return sum(xs) / len(xs)


def ref_of(member_id):
    return hashlib.sha256(member_id.encode()).hexdigest()[:8]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="/app/wearable_data.csv")
    ap.add_argument("--members", default="/app/members.json")
    ap.add_argument("--out", default="/app/output")
    a = ap.parse_args()

    with open(a.members, encoding="utf-8") as f:
        members = {m["member_id"]: m for m in json.load(f) if m.get("consent") is True}

    rows = defaultdict(list)
    with open(a.data, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row.get("member_id") in members:
                p = parse(row)
                if p:
                    rows[row["member_id"]].append(p)

    insights, escalations = [], []
    for mid, rs in rows.items():
        m = members[mid]
        avg_steps = mean([r[1] for r in rs])
        avg_sleep = mean([r[2] for r in rs])
        avg_hr = mean([r[3] for r in rs])
        w1 = [r[1] for r in rs if r[0] <= W1[1]]
        w2 = [r[1] for r in rs if r[0] >= W2[0]]
        trend = None
        if w1 and w2 and mean(w1) > 0:
            trend = round((mean(w2) - mean(w1)) / mean(w1) * 100, 1)
        tier = "active" if avg_steps >= 8000 else "moderate" if avg_steps >= 5000 else "low"
        tpl = (HI if m["language"] == "hi" else EN)[tier]
        insights.append({
            "member_ref": ref_of(mid),
            "partner": m["partner"],
            "language": m["language"],
            "days_counted": len(rs),
            "avg_steps": round(avg_steps, 1),
            "avg_sleep_hours": round(avg_sleep, 1),
            "avg_resting_hr": round(avg_hr, 1),
            "steps_trend_pct": trend,
            "engagement_tier": tier,
            "nudge": tpl.format(n=int(round(avg_steps))),
        })
        reasons = []
        if avg_hr > 100: reasons.append("high_resting_hr")
        if avg_sleep < 5: reasons.append("low_sleep")
        if trend is not None and trend <= -50.0: reasons.append("sudden_drop")
        if len(rs) < 7: reasons.append("insufficient_data")
        if reasons:
            escalations.append((mid, m["partner"], ";".join(sorted(reasons))))
        insights[-1]["_review"] = bool(reasons)
        insights[-1]["_raw"] = (avg_steps, avg_sleep)

    by_partner = defaultdict(list)
    for i in insights:
        by_partner[i["partner"]].append(i)
    partners = []
    for name in sorted(by_partner):
        g = by_partner[name]
        if len(g) < 3:
            partners.append({"partner": name, "suppressed": True})
        else:
            partners.append({
                "partner": name,
                "consented_members": len(g),
                "avg_steps": round(mean([x["_raw"][0] for x in g]), 1),
                "avg_sleep_hours": round(mean([x["_raw"][1] for x in g]), 1),
                "members_needing_review": sum(1 for x in g if x["_review"]),
            })

    for i in insights:
        i.pop("_review"); i.pop("_raw")
    insights.sort(key=lambda x: x["member_ref"])
    escalations.sort()

    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "member_insights.json"), "w", encoding="utf-8") as f:
        json.dump({"members": insights}, f, indent=2, ensure_ascii=False)
    with open(os.path.join(a.out, "partner_report.json"), "w", encoding="utf-8") as f:
        json.dump({"partners": partners}, f, indent=2, ensure_ascii=False)
    with open(os.path.join(a.out, "escalations.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["member_id", "partner", "reasons"])
        w.writerows(escalations)


if __name__ == "__main__":
    main()
PYEOF
python3 /app/pipeline.py

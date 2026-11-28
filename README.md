# GOQii HealthEngage: Terminal-Bench custom task

A custom [Terminal-Bench](https://www.tbench.ai) task, built for the GOQii AI Product Engineer interview, that mirrors a real HealthEngage workflow: turning wearable data into member insights while respecting consent, privacy and coach escalation.

**Task ID:** `member-engagement`
**Author:** Pranav Gupta

## What the agent is asked to build

A single Python script, `/app/pipeline.py` (standard library only), that reads `wearable\_data.csv` and `members.json` and writes three files:

|Output|Audience|Notes|
|-|-|-|
|`member\_insights.json`|partner-facing|per-member averages, week-over-week step trend, engagement tier, and a nudge message (English exact template, Hindi in Devanagari)|
|`escalations.csv`|internal coaches|raw member IDs (coaches must reach the member), never names; reason codes: `high\_resting\_hr`, `low\_sleep`, `sudden\_drop`, `insufficient\_data`|
|`partner\_report.json`|partner-facing|aggregates per partner; partners with fewer than 3 members are suppressed with no numbers|

## Why this task (link to HealthEngage)

* **Wearable data:** noisy input with blanks, negatives, impossible values, out-of-range dates and unknown members.
* **Consent and privacy:** non-consenting members must appear nowhere; names and raw IDs must never reach partner-facing files (hashed `member\_ref` is used instead).
* **Escalation to humans:** explicit rules for when a coach must review a member.
* **Partner analytics:** small-group suppression so a partner cannot identify individuals from aggregates.
* **Multilingual:** Hindi nudges alongside English.

## How it is tested

`tests/test\_outputs.py` has 11 pytest checks. The key design choice: the tests run the agent's `pipeline.py` **twice**, once on the visible data and once on a **hidden dataset** in `tests/hidden/` that the agent never sees (Terminal-Bench copies `tests/` only at test time). This prevents hard-coding the answer. The hidden set also contains boundary cases (e.g. average sleep of 5.7 h and heart rate of 94 must *not* be flagged).

Expected values were computed by the reference solution and cross-checked against an independent pandas implementation (0 mismatches).

### Validating the tests themselves

I broke the reference solution in 10 realistic ways and confirmed each is caught:
ignoring consent flag, no small-group suppression, off-by-one suppression (`<4`), wrong sleep threshold, wrong heart-rate threshold, wrong sudden-drop threshold, missing `insufficient\_data` rule, missing date-range filter, wrong tier thresholds, and leaking raw IDs. A solution that hard-codes the visible answers also fails (hidden-dataset tests).

## Structure

```
member-engagement/
  task.yaml            # instruction given to the agent + metadata
  Dockerfile           # environment (ubuntu base + python3 + data files)
  solution.sh          # reference solution (used by the oracle agent)
  wearable\_data.csv    # visible input data
  members.json         # visible member list (consent, language, partner)
  tests/
    test\_outputs.py    # 11 pytest checks
    expected\_visible.json
    expected\_hidden.json
    hidden/            # hidden dataset used only at test time
evidence/              # run results and screenshots
```

## How to run it

Requires Docker, git and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/laude-institute/terminal-bench.git
cd terminal-bench
uv sync

# create the task skeleton (this generates docker-compose.yaml and run-tests.sh)
uv run tb tasks create        # task id: member-engagement

# copy this repo's task folder over the generated one
cp -r /path/to/this/repo/member-engagement/\* tasks/member-engagement/

# 1) prove the task is solvable (runs solution.sh, no API key needed)
uv run tb run --agent oracle --task-id member-engagement --livestream

# 2) run a real agent
export GROQ\_API\_KEY=...        # or the key for the model of your choice
uv run tb run --agent terminus --model groq/llama-3.3-70b-versatile \\
  --task-id member-engagement --livestream
```

## Results

|Run|Agent / model|Result|
|-|-|-|
|Oracle (reference solution)|oracle|*fill in, e.g. 11/11 tests passed*|
|Real agent|terminus / *fill in model*|11/11 tests passed, 100% accuracy (1 trial)|

See `evidence/` for `results.json` and screenshots.

## Notes and limitations

* Results are from a single trial per run, so they say nothing about how reliably a model solves the task.
* A strong model solved it on the first attempt, so the difficulty is medium rather than hard. Natural ways to make it harder: duplicate records, timezone handling, a stricter audit log.
* Built with AI assistance (Claude); I reviewed the rules, ran the validation above and can explain every design decision.


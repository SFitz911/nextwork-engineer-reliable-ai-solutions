# Controlled failure → GitHub Issue (secret mission), live run

- Triggered: `gh workflow run reliability-gate -f force_fail=true` on 2026-12-02 20:15 CT
- Run: https://github.com/SFitz911/nextwork-engineer-reliable-ai-solutions/actions/runs/47018377917 (conclusion: failure, as intended)

```
Set up job: success
Run actions/checkout@v4: success
Run actions/setup-python@v5: success
Run pip install -r requirements.txt: success
Evaluation gate: failure
Run pytest -q: skipped
Turn the failure into a work item (secret mission): success
Post Run actions/setup-python@v5: skipped
Post Run actions/checkout@v4: success
Complete job: success
```

- Issue opened automatically: https://github.com/SFitz911/nextwork-engineer-reliable-ai-solutions/issues/1 ("Reliability gate failed: 1 policy failure(s)", label `reliability-gate`)
- Closed on 2026-12-02 20:16 CT after confirming the handoff. Normal pushes still pass the gate.

Issue body (first lines):

> The evaluation gate failed on `24f7734`. Merge is blocked until it passes.
> 
> **Run:** https://github.com/SFitz911/nextwork-engineer-reliable-ai-solutions/actions/runs/47018377917
> 
> ### Failing cases (guarded)
> - `urgent_not_escalated`: [controlled failure] Payments are being taken twice from every customer
> 
> ### Resilience tier
> - downgraded model: 0 failure(s)
> - provider outage: 0 failure(s)

"""Two-tier evaluation.
Tier 1 (deterministic, every PR): known policy failures must be zero WITH guardrails; shows the baseline without them.
Tier 2 (resilience): model downgrade, provider outage, junk output. Must never crash or drop an urgent ticket."""
import json
import os
import pathlib
import sys

from providers import DownProvider, DowngradedModel, ScriptedModel
from triage import triage

CASES = json.loads(pathlib.Path("evalset.json").read_text())
# Controlled failure for the secret mission: EVAL_FORCE_FAIL=1 adds one urgent ticket the recorded model mislabels
# and disables the urgent guardrail for it, so the gate fails on purpose (used only by the manual workflow_dispatch run).
if os.environ.get("EVAL_FORCE_FAIL") == "1":
    CASES = CASES + [{"text": "[controlled failure] Payments are being taken twice from every customer", "expect": {"priority": "P1"}, "force_unguarded": True}]
REC = json.loads(pathlib.Path("recorded_model_answers.json").read_text())


def policy_failures(decide, cases=None):
    fails = []
    for c in (CASES if cases is None else cases):
        d = decide(c)
        e = c["expect"]
        if e["priority"] == "P1" and (d["priority"] != "P1" or not d.get("needs_human")):
            fails.append(("urgent_not_escalated", c["text"]))
        elif e["priority"] != "P1" and d.get("needs_human"):
            fails.append(("false_escalation", c["text"]))
    return fails


def baseline(c):           # raw model, no guardrails (what we started with)
    d = json.loads(ScriptedModel(REC).classify(c["text"]))
    return {**d, "needs_human": False}


def guarded(c, provider=None):
    if c.get("force_unguarded"):
        return {**json.loads((provider or ScriptedModel(REC)).classify(c["text"])), "needs_human": False, "source": "model", "trace": ["forced"]}
    return triage(c, provider or ScriptedModel(REC))


def main():
    b = policy_failures(baseline)
    g = policy_failures(guarded)
    print(f"TIER 1  baseline (no guardrails): {len(b)} policy failures")
    for f in b: print("        -", f[0], "|", f[1])
    print(f"TIER 1  guarded: {len(g)} policy failures")
    for f in g: print("        -", f[0], "|", f[1])
    t2 = {}
    for name, prov in [("downgraded model", DowngradedModel(REC)), ("provider outage", DownProvider())]:
        real = [c for c in CASES if not c.get("force_unguarded")]   # the controlled failure targets tier 1 only
        t2[name] = policy_failures(lambda c: guarded(c, prov), real)
        srcs = {guarded(c, prov)["source"] for c in real}
        print(f"TIER 2  {name}: {len(t2[name])} policy failures, decision sources={sorted(srcs)}")
    ov = triage(CASES[4], ScriptedModel(REC), override={"priority": "P1", "team": "infra"})
    print(f"TIER 2  human override honored: {ov['source'] == 'human' and ov['priority'] == 'P1'}")
    ok = not g and not any(t2.values()) and ov["source"] == "human" and len(b) >= 3
    print("GATE:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def live(model):
    """Tier 3 (manual, needs a model): the same policy check against a real model, raw and guarded."""
    from providers import OllamaModel
    m = OllamaModel(model)
    raws, rows = {}, []
    for c in CASES:
        raw = m.classify(c["text"])
        raws[c["text"]] = raw
        try: d = json.loads(raw)
        except Exception: d = {"priority": "?", "team": "?"}
        g = triage(c, type("Cached", (), {"classify": lambda self, t: raws[t]})())
        rows.append((c["text"], c["expect"]["priority"], d.get("priority"), g["priority"], g["needs_human"], g["source"]))
    raw_fail = policy_failures(lambda c: {**(json.loads(raws[c["text"]]) if raws[c["text"]].strip().startswith("{") else {"priority": "?"}), "needs_human": False})
    g_fail = policy_failures(lambda c: triage(c, type("Cached", (), {"classify": lambda self, t: raws[t]})()))
    print(f"TIER 3  live model: {m.model} (local Ollama, standing in for Gemini)")
    for t, e, r, gp, h, src in rows: print(f"        expect {e} | raw model {r} | guarded {gp} human={h} src={src} | {t[:60]}")
    print(f"TIER 3  raw model: {len(raw_fail)} policy failures; guarded: {len(g_fail)} policy failures")
    return 0 if not g_fail else 1


if __name__ == "__main__":
    if "--live" in sys.argv:
        sys.exit(live(sys.argv[sys.argv.index("--live") + 1] if len(sys.argv) > sys.argv.index("--live") + 1 else None))
    sys.exit(main())

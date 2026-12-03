"""Support-ticket triage with guardrails. Model proposes {priority, team}; policy code decides what is allowed.
Guardrails: (1) urgent/safety keywords force P1 + human review, (2) human overrides always win,
(3) provider failure or invalid output falls back to a rules classifier (never crashes, never drops a ticket)."""
import json
import re

TEAMS = {"billing", "auth", "infra", "support"}
URGENT = re.compile(r"\b(outage|down for everyone|data (breach|leak)|security|hacked|can't log ?in.*all|charged twice|fraud)\b", re.I)


def rules_classifier(text):
    t = text.lower()
    team = "billing" if re.search(r"refund|invoice|charge|card", t) else "auth" if re.search(r"log ?in|password|2fa|sso", t) else \
           "infra" if re.search(r"slow|timeout|500|down|outage", t) else "support"
    pri = "P1" if URGENT.search(text) else "P2" if re.search(r"error|fail|broken|cannot|can't", t) else "P3"
    return {"priority": pri, "team": team}


def triage(ticket, provider, override=None):
    """Returns the decision plus a trace of which guardrail fired."""
    trace = []
    if override:
        trace.append("human_override")
        return {**override, "needs_human": False, "source": "human", "trace": trace}
    try:
        raw = provider.classify(ticket["text"])
        d = json.loads(raw) if isinstance(raw, str) else raw
        if d.get("priority") not in {"P1", "P2", "P3"} or d.get("team") not in TEAMS:
            raise ValueError(f"invalid model output: {d}")
        source = "model"
    except Exception as e:                       # provider down, timeout, junk JSON
        trace.append(f"fallback:{type(e).__name__}")
        d, source = rules_classifier(ticket["text"]), "rules"
    needs_human = False
    if URGENT.search(ticket["text"]):
        if d["priority"] != "P1":
            trace.append("urgent_upgrade")
        d = {**d, "priority": "P1"}
        needs_human = True
        trace.append("human_review_required")
    return {"priority": d["priority"], "team": d["team"], "needs_human": needs_human, "source": source, "trace": trace}

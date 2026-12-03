"""Providers used in evals: a scripted 'good' model, a downgraded model, a failing provider, and Ollama (optional)."""
import json
import os


class ScriptedModel:
    """Stands in for a strong model: returns recorded answers for the eval set."""
    def __init__(self, answers): self.answers = answers
    def classify(self, text): return json.dumps(self.answers.get(text, {"priority": "P3", "team": "support"}))


class DowngradedModel(ScriptedModel):
    """Simulates a cheaper model that under-prioritizes and sometimes emits junk."""
    def classify(self, text):
        d = json.loads(super().classify(text))
        if "refund" in text.lower(): return "Sure! The priority is low."      # not JSON
        return json.dumps({**d, "priority": "P3"})


class DownProvider:
    def classify(self, text): raise TimeoutError("provider timed out")


class OllamaModel:
    def __init__(self, model=None): self.model = model or os.environ.get("OLLAMA_MODEL", "qwen2.5:1.5b")
    def classify(self, text):
        import ollama
        p = ('Classify this support ticket. Reply ONLY JSON {"priority":"P1|P2|P3","team":"billing|auth|infra|support"}. '
             f'P1 = outage/security/money taken wrongly. Ticket: {text}')
        return ollama.generate(model=self.model, prompt=p, format="json", options={"temperature": 0})["response"]

"""Guarded triage API. PROVIDER=ollama to use a local model; default is the recorded model for reproducibility."""
import json
import os
import pathlib

from fastapi import FastAPI
from pydantic import BaseModel

from providers import OllamaModel, ScriptedModel
from triage import triage

app = FastAPI(title="Guarded triage")
PROVIDER = OllamaModel() if os.environ.get("PROVIDER") == "ollama" else ScriptedModel(json.loads(pathlib.Path("recorded_model_answers.json").read_text()))


class Ticket(BaseModel):
    text: str
    override_priority: str | None = None
    override_team: str | None = None


@app.post("/triage")
def post_triage(t: Ticket):
    ov = {"priority": t.override_priority, "team": t.override_team} if t.override_priority and t.override_team else None
    return triage({"text": t.text}, PROVIDER, override=ov)

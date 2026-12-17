"""Usage metering — no Claude Agent SDK.

Counts BYO AI calls (kind/model) in SQLite.
"""
import time

from . import db, settings

MODELS = [
    {"id": "byo-ai", "label": "Your AI endpoint", "note": "AI_BASE_URL + AI_MODEL (OpenAI-compatible)"},
    {"id": "disabled", "label": "Motion disabled", "note": "Claude Motion removed in this fork"},
]
EFFORTS = ["", "low", "medium", "high"]

TASKS = {"script": ("model", "effort"), "motion": ("motion_model", "motion_effort"),
         "designer": ("designer_model", "designer_effort")}


def choose(task: str, model: str | None = None, effort: str | None = None) -> tuple[str, str | None]:
    cfg = settings.get("claude")
    mk, ek = TASKS[task]
    if task in ("motion", "designer"):
        return "disabled", None
    model = model or cfg.get(mk) or "byo-ai"
    effort = effort if effort in EFFORTS and effort else (cfg.get(ek) or None)
    return model, effort


class Meter:
    def __init__(self, kind: str, project_id: str | None, model: str, effort: str | None):
        self.kind, self.project_id, self.model, self.effort = kind, project_id, model, effort
        self.started = time.time()
        self.last = None
        self.turns = 1
        self.saved = False

    def see(self, msg):
        self.last = msg

    def save(self, ok: bool = True):
        if self.saved:
            return
        self.saved = True
        pid = self.project_id if self.project_id and db.get_project(self.project_id) else None
        db.add_usage({
            "at": time.time(), "project_id": pid, "kind": self.kind, "model": self.model,
            "effort": self.effort or "", "source": settings.get("claude").get("source") or "openai_compat",
            "models": {},
            "input_tokens": 0, "output_tokens": 0,
            "cache_read_tokens": 0, "cache_write_tokens": 0,
            "cost_usd": 0.0,
            "turns": self.turns, "duration_s": round(time.time() - self.started, 1), "ok": 1 if ok else 0,
        })


def record_rate_limit(ev):
    return


MODES = {"plan": ("openai_compat", "app", "system"), "api": ("api_key", "openai_compat")}


def mode() -> str:
    return "plan"


def summary(days: int = 30) -> dict:
    now = time.time()
    since = now - days * 86400
    today = time.mktime(time.localtime(now)[:3] + (0, 0, 0, 0, 0, -1))
    m = mode()
    src = MODES[m]
    return {
        "days": days,
        "mode": m,
        "today": db.usage_totals(today, sources=src),
        "period": db.usage_totals(since, sources=src),
        "by_day": db.usage_grouped(since, "day", src),
        "by_model": db.usage_grouped(since, "model", src),
        "by_kind": db.usage_grouped(since, "kind", src),
        "recent": db.usage_recent(40, sources=src),
        "source": settings.get("claude").get("source") or "openai_compat",
        "models": MODELS,
    }


def project(pid: str) -> dict:
    m = mode()
    return {"mode": m, "total": db.usage_totals(0, pid, MODES[m]), "runs": db.usage_recent(50, pid, MODES[m])}

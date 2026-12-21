"""state.py — 사용자 프로필, 접수 원장, 이벤트 상태 저장소.

모든 판단의 근거가 되는 원본 상태를 한 곳에서 읽고 쓴다.
원문은 '데이터'이며 지시가 아니다. 이 모듈은 원문을 그대로 보관만 한다.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from datetime import date, datetime
from pathlib import Path
from typing import Any

from . import DATA, INBOX, STATE


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def _atomic_write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def load_profile() -> dict:
    return _load_json(DATA / "profile.json", {})


def load_registry() -> dict:
    return _load_json(DATA / "registry.json", {"entries": {}})


def load_state() -> dict:
    return _load_json(STATE, {"seen_events": [], "notified": {}, "pending_actions": [], "quiet_queue": [], "runs": []})


def save_state(state: dict) -> None:
    _atomic_write(STATE, state)


def event_files() -> list[Path]:
    return sorted(p for p in INBOX.glob("*.json"))


def load_event(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def event_digest(event: dict) -> str:
    """이벤트의 정체성 — 같은 사건을 두 번 판단하지 않기 위한 해시."""
    basis = json.dumps(
        {
            "kind": event.get("kind"),
            "entry_id": event.get("entry_id"),
            "field": event.get("field"),
            "value": event.get("value"),
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()[:16]


def today() -> date:
    """기준 날짜. 재현 실행에서는 MAGAMJIGI_TODAY(YYYY-MM-DD)로 고정한다."""
    override = os.environ.get("MAGAMJIGI_TODAY", "").strip()
    if override:
        try:
            return datetime.strptime(override[:10], "%Y-%m-%d").date()
        except ValueError:
            pass
    return date.today()


def days_until(deadline: str | None) -> int | None:
    if not deadline:
        return None
    try:
        target = datetime.strptime(deadline[:10], "%Y-%m-%d").date()
    except ValueError:
        return None
    return (target - today()).days


def read_announcement(event: dict) -> tuple[str, str]:
    """이벤트가 가리키는 공고 원문을 읽는다. (경로, 본문) — 없으면 ('', '')."""
    name = event.get("announcement")
    if not name:
        return "", ""
    path = DATA / "announcements" / name
    if not path.exists():
        return str(path), ""
    return str(path), path.read_text(encoding="utf-8")


def append_run(record: dict) -> None:
    state = load_state()
    state.setdefault("runs", []).append(record)
    save_state(state)

"""gate.py — LLM 앞에 두는 서버 규칙.

타이리 사례의 '사전 차단'과 같은 역할이다. 같은 사건을 두 번 판단하지 않고,
자격이 없거나 이미 끝난 일에는 LLM을 부르지 않는다. 조용히 기록만 남긴다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import state


@dataclass
class GateResult:
    action: str  # "judge" | "silence"
    reason: str
    detail: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {"action": self.action, "reason": self.reason, "detail": self.detail}


def _contains_any(text: str, needles: list[str]) -> str | None:
    for needle in needles:
        if needle and needle in text:
            return needle
    return None


def _hour_of(event: dict) -> int | None:
    raw = event.get("at")
    if not raw:
        return None
    try:
        return int(str(raw)[11:13])
    except ValueError:
        return None


def age_from_birth(birth: str, on_date) -> int | None:
    try:
        y, m, d = (int(x) for x in birth.split("-"))
    except (ValueError, AttributeError):
        return None
    years = on_date.year - y
    if (on_date.month, on_date.day) < (m, d):
        years -= 1
    return years


def evaluate(event: dict, profile: dict, registry: dict, st: dict) -> GateResult:
    digest = state.event_digest(event)
    if digest in st.get("seen_events", []):
        return GateResult("silence", "duplicate_event", {"digest": digest})

    entry_id = event.get("entry_id", "")
    entry = registry.get("entries", {}).get(entry_id, {})

    # 접수 원장과 대조 — 이미 낸 건, 이미 끝난 건은 조용히
    if event.get("kind") != "status_reversal":
        if entry.get("status") in {"submitted", "won", "not_selected", "declined"}:
            return GateResult("silence", "already_handled", {"status": entry.get("status")})
        if entry.get("status") == "hold" and event.get("kind") == "new_listing":
            return GateResult("silence", "held_by_user", {"note": entry.get("note", "")})

    d = state.days_until(event.get("deadline") or entry.get("deadline"))
    if d is not None and d < 0:
        return GateResult("silence", "expired", {"days_left": d})

    _, body = state.read_announcement(event)
    haystack = f"{event.get('title', '')}\n{event.get('memo', '')}\n{body}"

    # 사용자가 정한 제외 규칙 (예: 카드 등록 필요, 본인인증 필요)
    hit = _contains_any(haystack, profile.get("exclude_if_announcement_contains", []))
    if hit:
        return GateResult("silence", "excluded_by_profile_rule", {"matched": hit})

    # 관심 분야 밖
    interests = profile.get("interest_keywords", [])
    if interests and not _contains_any(haystack, interests):
        return GateResult("silence", "out_of_interest", {"interest_keywords": interests})

    # 나이·거주 자격
    min_age = event.get("min_age")
    if min_age is not None:
        age = age_from_birth(profile.get("birth", ""), state.today())
        if age is not None and age < min_age:
            return GateResult("silence", "ineligible_age", {"age": age, "min_age": min_age})

    region = event.get("region")
    if region and region not in profile.get("regions", [region]):
        return GateResult("silence", "ineligible_region", {"region": region})

    # 마감이 너무 멀면 지금 말하지 않고 모아 둔다
    alert_window = int(profile.get("alert_window_days", 21))
    if d is not None and d > alert_window:
        return GateResult("silence", "too_early", {"days_left": d})

    # 조용한 시간 — 급한 건(3일 이내)만 즉시, 나머지는 브리핑으로 미룬다
    quiet = profile.get("quiet_hours", [])
    hour = _hour_of(event)
    if quiet and hour is not None and hour in quiet and event.get("kind") != "status_reversal":
        urgent = d is not None and d <= int(profile.get("urgent_days", 3))
        if not urgent:
            return GateResult("silence", "deferred_to_briefing", {"days_left": d, "hour": hour})

    return GateResult("judge", "needs_judgment", {"days_left": d, "digest": digest})

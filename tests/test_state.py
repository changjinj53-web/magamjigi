"""상태 파일·기준 날짜·마감 경계 회귀 테스트.

2026-12-11 제출본에서 data/state.json 의 목록 필드가 정수(0)로 저장되어
승인 대기열 테스트가 깨지고 replay 기록이 중복으로 덮인 일이 있었다.
그 회귀를 막기 위해 초기 상태의 모양과 날짜 고정을 검사한다.
"""
from __future__ import annotations

import json
from datetime import date

from magamjigi import state
from magamjigi.gate import evaluate


def test_state_file_has_initial_shape():
    payload = json.loads(state.STATE.read_text(encoding="utf-8"))
    assert isinstance(payload["seen_events"], list) and payload["seen_events"] == []
    assert isinstance(payload["notified"], dict)
    assert isinstance(payload["pending_actions"], list)
    assert isinstance(payload["quiet_queue"], list)
    assert isinstance(payload["runs"], list)


def test_today_env_override(monkeypatch):
    monkeypatch.setenv("MAGAMJIGI_TODAY", "2026-12-11")
    assert state.today() == date(2026, 12, 11)
    monkeypatch.setenv("MAGAMJIGI_TODAY", "not-a-date")
    assert isinstance(state.today(), date)


def test_deadline_boundary_day_is_not_expired():
    profile = state.load_profile()
    registry = state.load_registry()
    event = {
        "id": "evt-boundary",
        "at": "2026-12-11T09:00:00",
        "kind": "new_listing",
        "entry_id": "boundary_new",
        "title": "AI 해커톤 마감 오늘",
        "deadline": "2026-12-11",
        "announcement": None,
        "memo": "AI 공모전, 마감 당일.",
    }
    original = state.today
    state.today = lambda: date(2026, 12, 11)
    try:
        result = evaluate(event, profile, registry, {"seen_events": [], "notified": {}})
    finally:
        state.today = original
    assert result.action == "judge"
    event["deadline"] = "2026-12-10"
    state.today = lambda: date(2026, 12, 11)
    try:
        expired = evaluate(event, profile, registry, {"seen_events": [], "notified": {}})
    finally:
        state.today = original
    assert expired.reason == "expired"


def test_digest_ignores_channel_and_title():
    a = {"kind": "new_listing", "entry_id": "e1", "title": "A 공고", "source": "site-a"}
    b = {"kind": "new_listing", "entry_id": "e1", "title": "A 공고 (재수집)", "source": "site-b"}
    assert state.event_digest(a) == state.event_digest(b)

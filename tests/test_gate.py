"""게이트 규칙 테스트 — LLM 없이 도는 결정적 검사."""
from __future__ import annotations

import json

import pytest

from magamjigi import state
from magamjigi.agent import verify_evidence
from magamjigi.gate import evaluate


@pytest.fixture()
def profile():
    return state.load_profile()


@pytest.fixture()
def registry():
    return state.load_registry()


def event_by_id(event_id: str) -> dict:
    for path in state.event_files():
        data = json.loads(path.read_text(encoding="utf-8"))
        if data["id"] == event_id:
            return data
    raise KeyError(event_id)


def gate_of(event_id: str, profile, registry):
    return evaluate(event_by_id(event_id), profile, registry, {"seen_events": [], "notified": {}})


def test_new_listing_needs_judgment(profile, registry):
    assert gate_of("evt-001", profile, registry).reason == "needs_judgment"


def test_duplicate_event_is_silent(profile, registry):
    event = event_by_id("evt-001")
    st = {"seen_events": [state.event_digest(event)], "notified": {}}
    assert evaluate(event, profile, registry, st).reason == "duplicate_event"


def test_card_required_is_excluded(profile, registry):
    assert gate_of("evt-004", profile, registry).reason == "excluded_by_profile_rule"


def test_out_of_interest_is_silent(profile, registry):
    assert gate_of("evt-005", profile, registry).reason == "out_of_interest"


def test_submitted_entry_is_silent(profile, registry):
    assert gate_of("evt-007", profile, registry).reason == "already_handled"


def test_held_entry_is_silent(profile, registry):
    assert gate_of("evt-010", profile, registry).reason == "held_by_user"


def test_expired_is_silent(profile, registry):
    assert gate_of("evt-009", profile, registry).reason == "expired"


def test_quiet_hours_defers(profile, registry):
    assert gate_of("evt-008", profile, registry).reason == "deferred_to_briefing"


def test_status_reversal_passes_gate(profile, registry):
    assert gate_of("evt-006", profile, registry).reason == "needs_judgment"


def test_personalization_changes_behaviour(profile, registry):
    """관심 분야를 바꾸면 같은 공고의 판정이 달라진다(개인화)."""
    event = event_by_id("evt-005")  # 디저트 레시피 공모
    assert evaluate(event, profile, registry, {"seen_events": [], "notified": {}}).reason == "out_of_interest"

    tuned = dict(profile)
    tuned["interest_keywords"] = profile["interest_keywords"] + ["디저트", "레시피"]
    assert evaluate(event, tuned, registry, {"seen_events": [], "notified": {}}).reason != "out_of_interest"


def test_profile_rule_blocks_only_when_requested(profile, registry):
    """카드 등록 금지 규칙을 빼면 같은 공고가 판정 대상이 된다(개인화)."""
    event = event_by_id("evt-004")
    relaxed = dict(profile)
    relaxed["exclude_if_announcement_contains"] = []
    relaxed["interest_keywords"] = profile["interest_keywords"] + ["디자인"]
    assert evaluate(event, relaxed, registry, {"seen_events": [], "notified": {}}).reason == "needs_judgment"


def test_evidence_verification_drops_invented_quote():
    sources = "접수 2026-11-24 ~ 2026-12-13 / 최대 A4 10페이지"
    check = verify_evidence(["최대 A4 10페이지", "마감은 12월 30일이다"], sources)
    assert check["verified"] == ["최대 A4 10페이지"]
    assert check["failed"] == ["마감은 12월 30일이다"]

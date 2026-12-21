"""도구 경계 테스트 — 에이전트가 바깥으로 나가는 행동을 할 수 없음을 확인한다."""
from __future__ import annotations

import inspect

from magamjigi import state
from magamjigi.tools import build_tools

FORBIDDEN = ("send", "submit", "post", "publish", "upload", "email_send")


def test_tools_have_no_outbound_action():
    tools = build_tools({"id": "evt-test"})
    names = [t.name for t in tools]
    for name in names:
        assert not any(bad in name.lower() for bad in FORBIDDEN), f"외부 행동 도구가 있습니다: {name}"
    assert "request_approval" in names


def test_request_approval_does_not_send(monkeypatch, tmp_path):
    """승인 요청 도구는 대기열에만 남기고 아무것도 보내지 않는다."""
    # 테스트가 저장소의 data/state.json 을 더럽히지 않도록 원본을 백업·복원한다
    original = state.STATE.read_text(encoding="utf-8")
    try:
        tools = {t.name: t for t in build_tools({"id": "evt-test", "entry_id": "kotra_post_export"})}
        before = len(state.load_state().get("pending_actions", []))
        result = tools["request_approval"].invoke({"action": "이메일 발송", "detail": "테스트"})
        after = state.load_state().get("pending_actions", [])
        assert len(after) == before + 1
        assert "승인" in result
        assert after[-1]["action"] == "이메일 발송"
    finally:
        state.STATE.write_text(original, encoding="utf-8")


def test_read_only_tools_exist():
    names = {t.name for t in build_tools({"id": "evt-test"})}
    for required in {"read_event", "read_announcement_file", "read_registry_entry", "read_previous_notifications"}:
        assert required in names

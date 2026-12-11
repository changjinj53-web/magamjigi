"""tools.py — 에이전트가 쓰는 읽기·기록 도구.

원칙: 에이전트는 바깥으로 나가는 행동을 직접 하지 않는다.
초안과 승인 요청까지만 만들고, 실제 발송·제출은 사람의 승인 뒤에 사람이 한다.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Callable

from langchain_core.tools import tool

from . import DATA, OUT, TRACES
from . import state


def build_tools(event: dict) -> list[Callable]:
    """이벤트 하나에 묶인 도구 묶음을 만든다(클로저)."""

    @tool
    def read_event(event_id: str) -> str:
        """수집된 이벤트 원문(JSON)을 읽는다. event_id는 inbox 파일의 id."""
        for path in sorted((DATA / "inbox").glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("id") == event_id:
                return json.dumps(data, ensure_ascii=False, indent=2)
        return f"이벤트를 찾지 못했습니다: {event_id}"

    @tool
    def read_announcement_file(name: str) -> str:
        """공고 원문을 그대로 읽는다. name에는 파일명(langchain_2026.md)이나 entry_id를 넣어도 된다."""
        candidates = [name, f"{name}.md", event.get("announcement") or ""]
        for cand in candidates:
            if not cand:
                continue
            path = DATA / "announcements" / cand
            if path.exists():
                return path.read_text(encoding="utf-8")
        available = ", ".join(sorted(p.name for p in (DATA / "announcements").glob("*.md")))
        return f"공고 원문이 없습니다: {name}. 보관된 원문: {available}"

    @tool
    def read_profile() -> str:
        """사용자 프로필(관심 분야·제외 규칙·알림 창·조용한 시간)을 읽는다."""
        return json.dumps(state.load_profile(), ensure_ascii=False, indent=2)

    @tool
    def read_registry_entry(entry_id: str) -> str:
        """접수 원장에서 이 건의 현재 상태(마감·제출 여부·메모)를 읽는다."""
        entry = state.load_registry().get("entries", {}).get(entry_id)
        if entry is None:
            return f"원장에 없는 건입니다: {entry_id}"
        return json.dumps(entry, ensure_ascii=False, indent=2)

    @tool
    def read_previous_notifications(entry_id: str) -> str:
        """이 건에 대해 이미 보낸 알림 기록을 읽는다(중복 판단용)."""
        st = state.load_state()
        sent = {k: v for k, v in st.get("notified", {}).items() if v.get("entry_id") == entry_id}
        return json.dumps(sent, ensure_ascii=False, indent=2)

    @tool
    def write_result(name: str, content: str) -> str:
        """바로 쓸 수 있는 결과물(체크리스트·초안·변경점 표)을 out/<name>에 저장한다."""
        safe = "".join(ch for ch in name if ch.isalnum() or ch in "-_.가-힣")
        path = OUT / f"{event.get('id', 'event')}_{safe}"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return f"저장했습니다: {path}"

    @tool
    def request_approval(action: str, detail: str) -> str:
        """사람의 승인이 필요한 외부 행동(메일 발송·제출·예약)을 승인 대기에 올린다.

        이 도구는 실제로 아무것도 보내지 않는다. 승인 카드만 만든다.
        """
        st = state.load_state()
        st.setdefault("pending_actions", []).append(
            {
                "event_id": event.get("id"),
                "entry_id": event.get("entry_id"),
                "action": action,
                "detail": detail,
                "requested_at": datetime.now().isoformat(timespec="seconds"),
            }
        )
        state.save_state(st)
        return "승인 대기에 올렸습니다. 승인 전에는 아무것도 보내지 않습니다."

    return [
        read_event,
        read_announcement_file,
        read_profile,
        read_registry_entry,
        read_previous_notifications,
        write_result,
        request_approval,
    ]


def trace_path(event_id: str) -> Path:
    TRACES.mkdir(parents=True, exist_ok=True)
    return TRACES / f"{event_id}.json"

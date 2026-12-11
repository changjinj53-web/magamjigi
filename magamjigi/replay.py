"""replay.py — 수집된 이벤트를 시간 순으로 재생한다(로컬 이벤트 재생).

사용:
    python -m magamjigi.replay                # 전체 재생
    python -m magamjigi.replay --only evt-001 # 하나만

게이트를 통과하면 Deep Agents가 판단하고, 통과하지 못하면 LLM을 부르지 않고
침묵 사유만 기록한다. 실행 기록은 traces/<event_id>.json 에 남는다.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime

from . import OUT, TRACES, state
from .agent import run_event
from .gate import evaluate


def replay(only: str | None = None, approvals: dict | None = None, use_llm: bool = True) -> dict:
    approvals = approvals or {}
    profile = state.load_profile()
    st = state.load_state()
    registry = state.load_registry()
    summary = {"judged": [], "silent": []}

    TRACES.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)

    for path in state.event_files():
        event = state.load_event(path)
        if only and event.get("id") != only:
            continue

        gate = evaluate(event, profile, registry, st)
        digest = state.event_digest(event)

        if gate.action == "silence":
            trace = {
                "event_id": event.get("id"),
                "entry_id": event.get("entry_id"),
                "kind": event.get("kind"),
                "at": event.get("at"),
                "source": event.get("source"),
                "gate": gate.as_dict(),
                "decision": {
                    "speak": False,
                    "reason_code": gate.reason,
                    "headline": "",
                    "body_markdown": "",
                    "evidence_quotes": [],
                    "next_action": "none",
                },
                "llm_called": False,
                "steps": [],
            }
            (TRACES / f"{event.get('id')}.json").write_text(
                json.dumps(trace, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            st.setdefault("seen_events", []).append(digest)
            summary["silent"].append({"id": event.get("id"), "reason": gate.reason})

            # 조용한 시간에 밀린 건은 브리핑 큐에 쌓아 둔다
            if gate.reason == "deferred_to_briefing":
                st.setdefault("quiet_queue", []).append(
                    {"event_id": event.get("id"), "entry_id": event.get("entry_id"), "why": gate.reason}
                )
            state.save_state(st)
            continue

        if not use_llm:
            st.setdefault("seen_events", []).append(digest)
            state.save_state(st)
            summary["judged"].append({"id": event.get("id"), "reason": "would_judge"})
            continue

        trace = run_event(event, approval=approvals.get(event.get("id"), "approve"))
        st = state.load_state()  # 도구가 저장한 승인 대기·기록을 덮어쓰지 않도록 다시 읽는다
        (TRACES / f"{event.get('id')}.json").write_text(
            json.dumps(trace, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        st.setdefault("seen_events", []).append(digest)
        if trace["decision"].get("speak"):
            st.setdefault("notified", {})[event.get("id")] = {
                "entry_id": event.get("entry_id"),
                "reason_code": trace["decision"].get("reason_code"),
                "headline": trace["decision"].get("headline"),
                "notified_at": datetime.now().isoformat(timespec="seconds"),
            }
        state.save_state(st)
        summary["judged"].append(
            {
                "id": event.get("id"),
                "speak": trace["decision"].get("speak"),
                "reason_code": trace["decision"].get("reason_code"),
                "headline": trace["decision"].get("headline"),
            }
        )

    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="마감지기 이벤트 재생")
    parser.add_argument("--only", default=None)
    parser.add_argument("--reject", action="append", default=[], help="승인 거절할 event_id")
    parser.add_argument("--no-llm", action="store_true", help="게이트만 돌린다(비용 0)")
    args = parser.parse_args()

    approvals = {event_id: "reject" for event_id in args.reject}
    summary = replay(only=args.only, approvals=approvals, use_llm=not args.no_llm)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

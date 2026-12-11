"""마감지기 — 공모전·해커톤 마감을 지키는 퍼스널 에이전트.

이 파일은 패키지 초기화와 공용 경로만 정의한다.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
INBOX = DATA / "inbox"
ANNOUNCEMENTS = DATA / "announcements"
OUT = ROOT / "out"
TRACES = ROOT / "traces"
STATE = DATA / "state.json"

__all__ = ["ROOT", "DATA", "INBOX", "ANNOUNCEMENTS", "OUT", "TRACES", "STATE"]

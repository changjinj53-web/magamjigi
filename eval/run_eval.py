"""eval/run_eval.py — 홀드아웃 판단 검증 세트 실행기 (LLM 호출 없음).

data/inbox 의 개발용 12건과 겹치지 않는 24건(ho-01~ho-24)에 대해
게이트(gate.evaluate)의 기대 판단을 채점하고, 개인화 4건과 인용 검증 8건을 함께 확인한다.

실행:
    MAGAMJIGI_TODAY=2026-12-11 python eval/run_eval.py
결과는 eval/results.json 에 저장한다.
"""
from __future__ import annotations

import copy
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("MAGAMJIGI_TODAY", "2026-12-11")

from magamjigi import gate, state  # noqa: E402
from magamjigi.agent import verify_evidence  # noqa: E402


def _run_gate(case: dict, profile: dict, base_registry: dict) -> dict:
    registry = copy.deepcopy(base_registry)
    if case.get("registry_entry") is not None:
        registry["entries"][case["event"]["entry_id"]] = case["registry_entry"]

    st = {"seen_events": [], "notified": {}}
    if case.get("seen_same_digest"):
        st["seen_events"].append(state.event_digest(case["event"]))

    announcement = case.get("announcement_text", "")
    original = state.read_announcement
    state.read_announcement = lambda event: ("eval", announcement)
    try:
        result = gate.evaluate(case["event"], profile, registry, st)
    finally:
        state.read_announcement = original
    return result.as_dict()


def main() -> int:
    spec = json.loads((ROOT / "eval" / "cases.json").read_text(encoding="utf-8"))
    profile = state.load_profile()
    base_registry = state.load_registry()

    cases = spec["cases"]
    rows = []
    for case in cases:
        got = _run_gate(case, profile, base_registry)
        expected = case["expected"]
        passed = got["action"] == expected["action"] and got["reason"] == expected["reason"]
        rows.append(
            {
                "id": case["id"],
                "category": case["category"],
                "expected": expected,
                "actual": {"action": got["action"], "reason": got["reason"]},
                "passed": passed,
            }
        )

    # 혼동행렬 — 양성(판단 대상)을 침묵시킨 false negative 가 가장 치명적이다
    should_judge = [r for r in rows if r["expected"]["action"] == "judge"]
    should_silence = [r for r in rows if r["expected"]["action"] == "silence"]
    fn = [r["id"] for r in should_judge if r["actual"]["action"] != "judge"]
    fp = [r["id"] for r in should_silence if r["actual"]["action"] == "judge"]
    by_category = {}
    for r in rows:
        c = by_category.setdefault(r["category"].split("-")[0], {"total": 0, "passed": 0})
        c["total"] += 1
        c["passed"] += int(r["passed"])

    personalization = []
    for p in spec["personalization"]:
        before = _run_gate(p, profile, base_registry)["reason"]
        changed = copy.deepcopy(profile)
        for key, value in p["profile_change"].items():
            changed[key] = value
        after = _run_gate(p, changed, base_registry)["reason"]
        personalization.append(
            {
                "id": p["id"],
                "title": p["title"],
                "before": before,
                "after": after,
                "expected": {"before": p["before"], "after": p["after"]},
                "passed": before == p["before"] and after == p["after"],
            }
        )

    evidence = []
    for e in spec["evidence_checks"]:
        check = verify_evidence([e["quote"]], e["sources"])
        actual = "verified" if check["verified"] else "failed"
        evidence.append(
            {
                "quote": e["quote"],
                "expected": e["expected"],
                "actual": actual,
                "passed": actual == e["expected"],
            }
        )

    summary = {
        "base_date": spec["base_date"],
        "gate": {
            "total": len(rows),
            "passed": sum(r["passed"] for r in rows),
            "accuracy": round(sum(r["passed"] for r in rows) / len(rows), 4),
            "should_judge": len(should_judge),
            "should_silence": len(should_silence),
            "false_negative": fn,
            "false_positive": fp,
            "by_category": by_category,
        },
        "personalization": {
            "total": len(personalization),
            "passed": sum(p["passed"] for p in personalization),
            "items": personalization,
        },
        "evidence": {
            "total": len(evidence),
            "passed": sum(e["passed"] for e in evidence),
            "items": evidence,
        },
        "rows": rows,
    }
    out = ROOT / "eval" / "results.json"
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    g = summary["gate"]
    print(f"게이트 홀드아웃: {g['passed']}/{g['total']} ({g['accuracy']*100:.1f}%)")
    print(f"  판단 대상 {g['should_judge']}건 · 침묵 대상 {g['should_silence']}건 · FN {len(g['false_negative'])} · FP {len(g['false_positive'])}")
    print(f"  카테고리별: {g['by_category']}")
    p = summary["personalization"]
    print(f"개인화 민감도: {p['passed']}/{p['total']}")
    e = summary["evidence"]
    print(f"인용 검증: {e['passed']}/{e['total']}")
    for r in rows:
        if not r["passed"]:
            print("  FAIL", r)
    return 0 if g["passed"] == g["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

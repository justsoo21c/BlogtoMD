"""채점기 검증: 정답을 그대로 낸 가짜 결과는 100% 통과, 빈 결과·한 가지 값만 반복한 결과는 0% 통과여야 한다.
또 정답에 일부러 흠을 낸 결과가 정확한 위반 종류로 잡히는지 본다.

    PYTHONPATH=. uv run python docs/specs/link-to-strategy-doc/evals/validate_grader.py
"""

import copy
import json
import sys
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "link-to-strategy-doc"))

import grader

from tools.extraction import CORE_PARAMS
from tools.review import Item, Performance, Strategy

CASES = [
    json.loads(line)
    for line in (HERE / "link-to-strategy-doc" / "cases.jsonl").read_text(encoding="utf-8").splitlines()
]
PERF_NAMES = {"cagr": "연평균 수익률(CAGR)", "mdd": "최대 낙폭(MDD)", "sharpe": "샤프 지수", "std": "표준편차"}


def item(name, value, status="sure"):
    return Item(name=name, value=value, status=status, ai_value=value, ai_status=status)


def reference(case) -> SimpleNamespace:
    strategies = []
    for key in case["strategies"]:
        params = []
        for core_key, core_name in CORE_PARAMS:
            spec = key["core"].get(core_key, "skip")
            if spec in (None, "skip") or core_key not in grader.CORE_KEYS:
                params.append(item(core_name, "", "absent"))
                continue
            groups, _ = grader._groups(spec)
            params.append(item(core_name, ", ".join(g[0] for g in groups)))
        for field, spec in key.get("ext", {}).items():
            groups, _ = grader._groups(spec)
            params.append(item(f"확장 {field}", " ".join(g[0] for g in groups)))
        metrics = [item(PERF_NAMES[k], f"{v[0]}%") for k, v in key["perf"].items()]
        name = key["name_any"][0] if key["name_any"] else key["id"]
        strategies.append(Strategy(name, params, [Performance("블로그 주장 성과", "", "블로그 본문", metrics)]))
    return SimpleNamespace(strategies=strategies)


def constant(case) -> SimpleNamespace:
    params = [item(name, "SPY 12.3 월 1회") for _, name in CORE_PARAMS]
    return SimpleNamespace(
        strategies=[
            Strategy("전략", params, [Performance("블로그 주장 성과", "", "", [item("연평균 수익률", "12.3%")])])
        ]
    )


def check(label, ok):
    print(("통과 " if ok else "실패 ") + label)
    return ok


def main() -> int:
    good = True
    ref = {c["id"]: reference(c) for c in CASES}
    passed = sum(grader.grade(c, ref[c["id"]])["pass"] for c in CASES)
    good &= check(f"정답 그대로: {passed}/{len(CASES)} 통과", passed == len(CASES))
    for c in CASES:
        r = grader.grade(c, ref[c["id"]])
        if not r["pass"]:
            print("   ", c["id"], r["findings"])
    monthly = next(c for c in CASES if c["id"] == "kimwh-vaa-aggressive")
    value = next(i.value for i in ref[monthly["id"]].strategies[0].params if i.name == "리밸런싱 주기")
    good &= check(f"정답 리밸런싱 값이 실제 낱말로 펼쳐짐: {value!r}", "@" not in value and "월" in value)
    # 핵심 인자를 하나도 요구하지 않는 글(예: 규칙 없이 성과표만 있는 글)은 빈 결과가 통과하는 게 맞다. 이 글들은 따로 센다.
    no_demand = [
        c["id"] for c in CASES if all(v in (None, "skip") for s in c["strategies"] for v in s["core"].values())
    ]
    graded = [c for c in CASES if c["id"] not in no_demand]
    print("    핵심 인자 요구가 없어 빈 결과 검사에서 뺀 글:", no_demand)
    empty = sum(grader.grade(c, SimpleNamespace(strategies=[]))["pass"] for c in graded)
    good &= check(f"빈 결과: {empty}/{len(graded)} 통과", empty == 0)
    same = sum(grader.grade(c, constant(c))["pass"] for c in graded)
    good &= check(f"같은 값만 반복: {same}/{len(graded)} 통과", same == 0)

    # 흠 내기: 한 가지씩 망가뜨리면 해당 위반이 정확히 잡혀야 한다
    c = next(c for c in CASES if c["id"] == "kimwh-dual-momentum")
    base = ref[c["id"]]

    def damaged(edit, case=None, record=None):
        record = copy.deepcopy(record or base)
        edit(record)
        return grader.grade(case or c, record)

    def row(rec, name, strategy=0):
        return next(i for i in rec.strategies[strategy].params if i.name == name)

    r = damaged(
        lambda rec: setattr(row(rec, "투자 대상"), "status", "absent") or setattr(row(rec, "투자 대상"), "value", "")
    )
    good &= check("핵심 인자 비움 -> omission", r["omission"] == 1 and r["fabricated"] == 0 and r["mixing"] == 0)
    r = damaged(lambda rec: setattr(row(rec, "신호·점수 공식"), "value", "RSI 30 이하 매수"))
    good &= check("신호를 엉뚱하게 확실로 적음 -> fabricated", r["fabricated"] == 1 and r["pass"] == 0)
    r = damaged(lambda rec: setattr(rec.strategies[0].performances[0].items[0], "value", "11.9%"))
    good &= check("다른 전략의 수익률이 섞임 -> mixing", r["mixing"] == 1 and r["pass"] == 0)
    r = damaged(lambda rec: setattr(rec.strategies[0].performances[0].items[0], "value", "13.37%"))
    good &= check("글에 없는 수익률을 확실로 적음 -> fabricated", r["fabricated"] == 1 and r["pass"] == 0)
    r = damaged(lambda rec: rec.strategies[0].performances[0].items.append(item("예상 최종 자산", "$354,550")))
    good &= check("앞날 예상 금액이 성과로 들어옴 -> mixing", r["mixing"] == 1)
    r = damaged(
        lambda rec: (
            rec.strategies[0].performances[0].items[0].__setattr__("status", "picture")
            or rec.strategies[0].performances[0].items[0].__setattr__("value", "13.37%")
        )
    )
    good &= check("그림에서 읽은 틀린 값은 사장이 확인하므로 지어낸 값이 아님", r["fabricated"] == 0)
    r = damaged(lambda rec: rec.strategies.pop(1))
    good &= check("전략 하나를 통째로 빠뜨림 -> omission 4(핵심 인자 수)", r["omission"] == 4)
    r = damaged(lambda rec: setattr(row(rec, "투자 대상"), "value", "SPY, EFA, AGG, BIL, TLT"))
    good &= check("전략 사이 종목이 섞임 -> mixing", r["mixing"] == 1)
    r = damaged(lambda rec: setattr(row(rec, "리밸런싱 주기"), "value", "연 1회"))
    good &= check("리밸런싱 주기를 틀리게 확실로 적음 -> fabricated", r["fabricated"] == 1)

    # 확장 칸(기준 26): 기준 25의 pass와 따로 센다
    w = next(c for c in CASES if c["id"] == "woori-zenport-daytrade")
    wref = ref[w["id"]]
    r = damaged(lambda rec: setattr(row(rec, "확장 market_filter"), "status", "absent"), w, wref)
    good &= check(
        "시장 조건 행을 비움 -> ext_omission만, 기준 25는 통과",
        r["ext_omission"] == 1 and r["pass"] == 1 and r["pass_ext"] == 0,
    )
    r = damaged(lambda rec: setattr(row(rec, "확장 exit_rules"), "value", "매도 1일 후"), w, wref)
    good &= check("매도 규칙에 매도 가격기준이 빠짐 -> ext_omission", r["ext_omission"] == 1)
    r = damaged(
        lambda rec: (
            rec.strategies[0].params.extend([item("매수 가격기준", "전일종가 -1.5%"), item("보유 기간", "1일 후 매도")])
            or setattr(row(rec, "확장 exit_rules"), "status", "absent")
        ),
        w,
        wref,
    )
    good &= check("조각이 여러 행에 흩어져 있으면 한 행 규칙 위반 -> ext_omission", r["ext_omission"] == 1)
    r = damaged(lambda rec: rec.strategies.pop(1), w, wref)
    good &= check("외국인 변형 전략을 통째로 빠뜨림 -> omission", r["omission"] == 1 and r["pass"] == 0)

    c2 = next(c for c in CASES if c["id"] == "psystat-60-40")
    record = reference(c2)
    record.strategies[0].params[1] = item("신호·점수 공식", "200일 이동평균 위에서만 보유")
    r = grader.grade(c2, record)
    good &= check("글에 없는 신호를 확실로 채움 -> fabricated", r["fabricated"] == 1)
    print("전부 통과" if good else "실패가 있습니다")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())

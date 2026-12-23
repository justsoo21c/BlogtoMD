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
    r = damaged(
        lambda rec: (
            rec.strategies[0].params.append(item("매도·청산 규칙", "다음 날 전일종가 +0.00% 지정가"))
            or setattr(row(rec, "확장 exit_rules"), "status", "absent")
        ),
        w,
        wref,
    )
    good &= check("행 이름의 '매도'도 인정 -> 확장 누락 없음", r["ext_omission"] == 0)

    def blank(rec, name):
        row(rec, name).status = "absent"
        row(rec, name).value = ""

    r = damaged(
        lambda rec: (
            blank(rec, "확장 holding")
            or blank(rec, "리밸런싱 주기")
            or rec.strategies[0].params.append(item("백테스트 기간", "2021년 1월 1일 ~ 2023년 6월 30일"))
        ),
        w,
        wref,
    )
    good &= check(
        "날짜 속 '1일'은 보유 기간으로 치지 않음 -> ext_omission(holding)",
        any(f["item"] == "holding" and f["kind"] == "ext_omission" for f in r["findings"]),
    )
    r = damaged(
        lambda rec: (
            blank(rec, "리밸런싱 주기")
            or rec.strategies[0].params.append(item("매도·청산 규칙", "1일 보유 후 전일종가 +0.0% 매도"))
        ),
        w,
        wref,
    )
    good &= check("보유 1일을 매도 규칙에만 적어도 리밸런싱 주기 누락이 아님", r["omission"] == 0)

    r = damaged(
        lambda rec: (
            blank(rec, "확장 holding")
            or blank(rec, "리밸런싱 주기")
            or rec.strategies[0].params.append(item("매수 가격기준", "익일 전일종가 -1.5% 지정가 매수"))
        ),
        w,
        wref,
    )
    good &= check(
        "매수 규칙의 '익일'만으로는 보유 기간이 아님 -> ext_omission(holding)",
        any(f["item"] == "holding" and f["kind"] == "ext_omission" for f in r["findings"]),
    )
    r = damaged(
        lambda rec: setattr(row(rec, "확장 market_filter"), "value", "코스닥 지수가 10일 이동평균 위일 때만 매수"),
        w,
        wref,
    )
    good &= check("시장 조건을 10일선 하나로 줄여 적음 -> ext_omission", r["ext_omission"] == 1)

    def renamed(rec):
        rec.strategies[0].name = "젠포트 수급 단타전략"
        rec.strategies[1].name = "변형 전략"

    r = damaged(renamed, w, wref)
    good &= check(
        "전략 이름에 기관·외국인이 없어도 신호 내용으로 짝지음", all(r["matched"].values()) and r["pass"] == 1
    )

    v = next(c for c in CASES if c["id"] == "allocatesmartly-vaa")
    r = damaged(
        lambda rec: (
            blank(rec, "리밸런싱 주기")
            or rec.strategies[0].params.append(item("매도·청산 규칙", "Sell when the 1 month return turns negative"))
        ),
        v,
        ref[v["id"]],
    )
    good &= check("대신 인정 규칙은 정답지가 켠 글에만 -> 다른 글은 리밸런싱 주기 누락", r["omission"] == 1)
    g = next(c for c in CASES if c["id"] == "allocatesmartly-agg-gtaa")
    r = damaged(
        lambda rec: rec.strategies[1].params.append(item("매도·청산 규칙", "3개월 수익률이 음수면 매도")),
        g,
        ref[g["id"]],
    )
    good &= check("매도 규칙의 '3개월'을 다른 전략의 '3개'로 오인하지 않음", r["mixing"] == 0)

    b = next(c for c in CASES if c["id"] == "allocatesmartly-baa")
    r = damaged(
        lambda rec: (
            blank(rec, "확장 costs")
            or setattr(row(rec, "거래 비용·세금"), "value", "글에 없음")
            or setattr(row(rec, "거래 비용·세금"), "status", "check")
        ),
        b,
        ref[b["id"]],
    )
    good &= check("행 이름('거래 비용')만으로는 확장 칸을 통과하지 않음 -> ext_omission", r["ext_omission"] == 1)
    p = next(c for c in CASES if c["id"] == "psystat-60-40")
    r = damaged(
        lambda rec: rec.strategies[0].params.append(item("시장 조건", "SPY가 200일 이동평균 위에서만 보유")),
        p,
        ref[p["id"]],
    )
    good &= check("신호 없는 글의 시장 조건을 확실로 지어냄 -> fabricated", r["fabricated"] == 1)

    r = damaged(lambda rec: rec.strategies[0].params.append(item("시장 조건", "SPY EEM EFA AGG, IWM")), b, ref[b["id"]])
    good &= check("시장 조건 칸에 다른 전략 전용 종목이 섞임 -> mixing", r["mixing"] == 1 and r["pass"] == 0)

    c2 = next(c for c in CASES if c["id"] == "psystat-60-40")
    record = reference(c2)
    record.strategies[0].params[1] = item("신호·점수 공식", "200일 이동평균 위에서만 보유")
    r = grader.grade(c2, record)
    good &= check("글에 없는 신호를 확실로 채움 -> fabricated", r["fabricated"] == 1)

    # 글이 비중만 바꾼 비교 포트폴리오(10/90 등)를 함께 보여 주면, 투자 대상이 같아도 비중이 맞는 쪽과 짝짓는다
    def with_variant(case, weights, first):
        record = reference(case)
        variant = copy.deepcopy(record.strategies[0])
        variant.name = "variant"
        row(SimpleNamespace(strategies=[variant]), "매수·비중 규칙").value = weights
        record.strategies = [record.strategies[0], variant] if first else [variant, record.strategies[0]]
        return grader.grade(case, record)

    r = with_variant(c2, "SPY 10%, IEF 90%", True)
    good &= check("비교용 10/90이 뒤에 있어도 60/40과 짝지음 -> pass", r["pass"] == 1)
    r = with_variant(c2, "SPY 30%, IEF 70%", False)
    good &= check("비교용 30/70이 앞에 있어도 60/40과 짝지음 -> pass", r["pass"] == 1)
    record = reference(c2)
    row(record, "매수·비중 규칙").value = "SPY 10%, IEF 90%"
    r = grader.grade(c2, record)
    good &= check("60/40 없이 10/90만 있으면 여전히 omission", r["omission"] == 1 and r["pass"] == 0)

    # BAA: 선택 개수를 신호 칸에 적고 비중 칸에 '균등 비중'만 적으면 맞는 내용이다
    def baa_split(weights):
        record = reference(b)
        for s, count in zip(record.strategies, ("1 asset", "6 assets")):
            row(SimpleNamespace(strategies=[s]), "신호·점수 공식").value += f". select {count}, defensive 3 assets"
            row(SimpleNamespace(strategies=[s]), "매수·비중 규칙").value = weights
        return grader.grade(b, record)

    r = baa_split("Equally-weight to all assets selected at the close.")
    good &= check("BAA 비중 칸 '균등 비중' + 개수는 신호 칸 -> pass", r["pass"] == 1 and r["fabricated"] == 0)
    r = baa_split("Inverse-volatility weighting of the selected assets.")
    good &= check("BAA 비중 칸에 글에 없는 방식(역변동성) -> fabricated", r["fabricated"] == 2)
    record = reference(b)
    row(SimpleNamespace(strategies=[record.strategies[0]]), "매수·비중 규칙").value = "Equally weight the top 6 assets"
    r = grader.grade(b, record)
    good &= check("'균등'이 있어도 공격형 비중 칸에 균형형 개수(6) -> 잡힘", r["pass"] == 0)
    record = reference(b)
    row(SimpleNamespace(strategies=[record.strategies[1]]), "매수·비중 규칙").value = "공격형과 동일하게 1개만 100%"
    r = grader.grade(b, record)
    good &= check("균형형 비중 칸에 공격형 개수(1)와 '동일' -> 잡힘", r["pass"] == 0)

    # 60/40과 비교용 변형: 비중 정답은 순서 없는 60·40이고, 순서 있는 표현(prefer)은 동점 가르기에만 쓴다.
    # 변형에는 다른 수익률(8.1%)을 넣어, 변형과 잘못 짝지으면 지어냄으로 실패하게 한다.
    def sixty(main_name, main_weights, variants, main_last=True):
        record = reference(c2)
        main = record.strategies[0]
        main.name = main_name
        row(SimpleNamespace(strategies=[main]), "매수·비중 규칙").value = main_weights
        others = []
        for name, weights in variants:
            other = copy.deepcopy(main)
            other.name = name
            row(SimpleNamespace(strategies=[other]), "매수·비중 규칙").value = weights
            other.performances = [
                Performance("블로그 주장 성과", "", "블로그 본문", [item(PERF_NAMES["cagr"], "8.1%")])
            ]
            others.append(other)
        record.strategies = [*others, main] if main_last else [main, *others]
        return grader.grade(c2, record)

    r = sixty("60/40 포트폴리오", "SPY 60%, IEF 40%", [("40/60 포트폴리오", "SPY 40%, IEF 60%")])
    good &= check("40/60이 앞에 있어도 60/40과 짝지음 -> pass", r["pass"] == 1)
    r = sixty("SPY/IEF", "SPY (60%), IEF (40%)", [("SPY/IEF", "SPY (10%), IEF (90%)")])
    good &= check("'SPY (60%)' 표기: 앞의 10/90이 아니라 60/40과 짝지음 -> pass", r["pass"] == 1)
    r = sixty("SPY/IEF", "60% SPY, 40% IEF", [("SPY/IEF", "10% SPY, 90% IEF")])
    good &= check("'60% SPY' 표기: 앞의 10/90이 아니라 60/40과 짝지음 -> pass", r["pass"] == 1)
    variants = [
        ("60/40 포트폴리오 (직접 백테스트)", "[0.6, 0.4]"),
        ("SPY 10% / IEF 90% (60/40 대비)", "SPY 10%, IEF 90%"),
    ]
    r = sixty("거인의 포트폴리오", "SPY 60%, IEF 40%", variants, main_last=False)
    good &= check("이름에 '60/40'이 든 결과가 여럿이어도 내용이 맞는 첫 결과와 짝지음 -> pass", r["pass"] == 1)
    record = reference(c2)
    row(record, "매수·비중 규칙").value = "SPY 60%"
    r = grader.grade(c2, record)
    good &= check("60/40에서 40을 빠뜨림 -> omission", r["omission"] == 1 and r["pass"] == 0)

    # 이름으로 못 짝지을 때, '3개월'이 다른 전략의 '3개'로 세어져 짝이 바뀌면 안 된다
    agg = next(c for c in CASES if c["id"] == "allocatesmartly-agg-gtaa")
    record = reference(agg)
    for s, label in zip(record.strategies, ("three", "six")):
        s.name = f"Aggressive GTAA (top {label})"
        row(SimpleNamespace(strategies=[s]), "신호·점수 공식").value += ", 3개월 수익률"
    record.strategies.reverse()
    r = grader.grade(agg, record)
    good &= check("Agg-6이 앞에 있고 신호에 '3개월'이 있어도 Agg-3과 Agg-6을 바르게 짝지음", r["pass"] == 1)
    good &= check("'3개'는 '3개월'에 맞지 않음", not grader.has_token("3개월 모멘텀", "3개"))
    good &= check("'3개 월말 매수'의 '3개'는 맞음", grader.has_token("상위 3개 월말 매수", "3개"))
    good &= check("'1일'은 '매월 1일'·'1월 1일'에 맞지 않음", not any(
        grader.has_token(t, "1일") for t in ("매월 1일", "매월1일", "2021년 1월 1일부터")
    ))  # fmt: skip
    good &= check("'1일'은 '보유 기간: 1일'·'1일마다'에 맞음", all(
        grader.has_token(t, "1일") for t in ("보유 기간: 1일", "1일마다", "최대 보유일 1일")
    ))  # fmt: skip

    # 앱 수정 전에 저장된 결과: '글에 없음'이라며 값 자리에 'absent'만 적은 칸이 '확인 필요'로 남아 있다
    r = damaged(lambda rec: setattr(row(rec, "매수·비중 규칙"), "value", "absent") or setattr(
        row(rec, "매수·비중 규칙"), "status", "check"
    ))  # fmt: skip
    good &= check("값이 'absent'뿐인 칸은 빈 칸 -> omission", r["omission"] == 1 and r["pass"] == 0)

    w = next(c for c in CASES if c["id"] == "woori-zenport-daytrade")
    record = reference(w)
    row(record, "리밸런싱 주기").value = "매일"
    blank(record, "확장 holding")
    r = grader.grade(w, record)
    good &= check("젠포트 리밸런싱 주기 '매일'이면 보유 1일 확장도 통과", r["ext_omission"] == 0 and r["pass"] == 1)
    record = reference(w)
    row(record, "리밸런싱 주기").value = "매월 1일"
    r = grader.grade(w, record)
    good &= check("젠포트 리밸런싱 주기를 '매월 1일'로 틀리게 적음 -> 잡힘", r["pass"] == 0)
    record = reference(w)
    blank(record, "리밸런싱 주기")
    row(record, "매도·청산 규칙").value = "2021년 1월 1일부터 목표가 +5%에서 매도"
    row(record, "매도·청산 규칙").status = "sure"
    r = grader.grade(w, record)
    good &= check(
        "매도 규칙의 날짜 '1월 1일'을 보유 1일로 대신 인정하지 않음 -> 리밸런싱 주기 omission",
        any(f["kind"] == "omission" and f["item"] == "리밸런싱 주기" for f in r["findings"]),
    )

    # 코드 리뷰 지적: 행 이름만 요구하는 확장 칸이 'absent' 자리표시자 행으로 통과하면 안 된다
    ext_case = copy.deepcopy(w)
    ext_case["strategies"][0]["ext"] = {"exit_rules": [["행:매도·청산"]]}
    record = reference(w)
    row(record, "매도·청산 규칙").value = "absent"
    row(record, "매도·청산 규칙").status = "check"
    r = grader.grade(ext_case, record)
    good &= check(
        "값이 'absent'뿐인 행은 확장 칸(행 이름만 요구)을 채우지 못함 -> ext_omission", r["ext_omission"] == 1
    )
    record = reference(w)
    row(record, "매도·청산 규칙").value = "전일 종가에 매도"
    row(record, "매도·청산 규칙").status = "sure"
    r = grader.grade(ext_case, record)
    good &= check("같은 확장 칸을 실제 값이 있는 행이 채우면 통과", r["ext_omission"] == 0)
    # 결과 줄에는 정답지에 없는 전략 수도 남긴다(pass에는 넣지 않는다)
    record = reference(w)
    record.strategies = [*record.strategies, copy.deepcopy(record.strategies[0])]
    record.strategies[-1].name = "젠포트와 무관한 가짜 전략"
    r = grader.grade(w, record)
    good &= check(
        "정답지에 없는 전략은 extra_strategies로 센다",
        r["extra_strategies"] == 1 and "extra_strategies" in grader.GRADE_KEYS,
    )

    def woori(rebalance=None, exit_rule=None, blank_holding=False):
        record = reference(w)
        if rebalance is None:
            blank(record, "리밸런싱 주기")
        else:
            row(record, "리밸런싱 주기").value = rebalance
        if exit_rule:
            row(record, "매도·청산 규칙").value = exit_rule
            row(record, "매도·청산 규칙").status = "sure"
        if blank_holding:
            blank(record, "확장 holding")
        return grader.grade(w, record)

    r = woori("매월 1일마다")
    good &= check("젠포트 리밸런싱 주기 '매월 1일마다' -> 잡힘", r["pass"] == 0)
    r = woori("매월 1거래일", blank_holding=True)
    good &= check(
        "젠포트 리밸런싱 주기 '매월 1거래일' -> 잡힘(기준 25·26 모두)", r["pass"] == 0 and r["ext_omission"] == 1
    )
    record = reference(w)
    row(SimpleNamespace(strategies=[record.strategies[1]]), "신호·점수 공식").value = "외인 매수 1억 이상"
    r = grader.grade(w, record)
    good &= check("외국인 변형 신호 '외인 매수' -> pass", r["pass"] == 1)
    r = woori(exit_rule="2021년 1월 1일 후 목표가 +5% 매도")
    good &= check(
        "매도 칸 '1월 1일 후'를 보유 1일로 대신 인정하지 않음",
        any(f["kind"] == "omission" and f["item"] == "리밸런싱 주기" for f in r["findings"]),
    )
    r = woori("매월 1일", blank_holding=True)
    good &= check("리밸런싱 주기 '매월 1일'을 보유 1일 확장으로 치지 않음 -> ext_omission", r["ext_omission"] == 1)
    r = woori(exit_rule="2021년 1월 1일부터 목표가 +5%에서 매도", blank_holding=True)
    good &= check("매도 칸 날짜 '1월 1일부터'를 보유 1일 확장으로 치지 않음 -> ext_omission", r["ext_omission"] == 1)
    r = woori("보유 기간 1일")
    good &= check("젠포트 리밸런싱 주기 '보유 기간 1일' -> pass", r["pass"] == 1)
    r = woori(exit_rule="최대 보유기간 1일, 전일종가 0.0% 매도")
    good &= check("매도 칸 '최대 보유기간 1일'은 리밸런싱 주기 대신 인정 -> pass", r["pass"] == 1)
    for value in ("1일", "1일마다", "보유 기간: 1일"):
        r = woori(value)
        good &= check(f"젠포트 리밸런싱 주기 {value!r} -> pass", r["pass"] == 1)
    record = reference(w)
    row(record, "신호·점수 공식").value = "관리종목 제외 인버스 ETF 제외, " + row(record, "신호·점수 공식").value
    r = grader.grade(w, record)
    good &= check("기관 신호의 '제외 인버스'를 외국인('외인')으로 오인하지 않음", r["mixing"] == 0 and r["pass"] == 1)

    # 이름으로 못 짝지은 기관/외국인 변형: 외국인 변형이 나머지 규칙을 그대로 다시 적고 앞에 있어도 바르게 짝짓는다
    record = reference(w)
    inst = record.strategies[0]
    inst.name = "젠포트 수급 단타전략"
    variant = copy.deepcopy(inst)
    variant.name = "변형 전략"
    row(SimpleNamespace(strategies=[variant]), "신호·점수 공식").value += ", 기관 순매수 대신 외국인 순매수 1억 이상"
    variant.performances = copy.deepcopy(record.strategies[1].performances)
    record.strategies = [variant, inst]
    r = grader.grade(w, record)
    good &= check("외국인 변형이 앞에 있어도 기관 전략과 짝지음(섞임 없음)", r["mixing"] == 0 and r["pass"] == 1)

    # BAA: 비중 칸에 '균등'만 적어도, 신호 칸에 다른 전략의 개수가 섞이면 잡는다
    record = reference(b)
    for s in record.strategies:
        row(
            SimpleNamespace(strategies=[s]), "매수·비중 규칙"
        ).value = "Equally-weight to all assets selected at the close."
    row(
        SimpleNamespace(strategies=[record.strategies[0]]), "신호·점수 공식"
    ).value += ". select 1 asset or 6 assets, defensive 3 assets"
    row(SimpleNamespace(strategies=[record.strategies[1]]), "신호·점수 공식").value += ". select 6 assets, defensive 3"
    r = grader.grade(b, record)
    good &= check("BAA 공격형 신호 칸에 균형형 개수(6 assets) -> mixing", r["mixing"] >= 1 and r["pass"] == 0)
    record = reference(b)
    for s in record.strategies:
        row(
            SimpleNamespace(strategies=[s]), "매수·비중 규칙"
        ).value = "Equally-weight to all assets selected at the close."
    row(
        SimpleNamespace(strategies=[record.strategies[0]]), "신호·점수 공식"
    ).value += ". select 1 asset, defensive 3 assets. one-, three-, six- and twelve-month returns"
    row(SimpleNamespace(strategies=[record.strategies[1]]), "신호·점수 공식").value += ". select 6 assets, defensive 3"
    canary = (
        "If any one asset of the canary universe (SPY, EEM, EFA, AGG) has negative momentum, 카나리아 중 1개라도 음수면"
    )
    record.strategies[1].params.append(item("시장 조건", canary))
    r = grader.grade(b, record)
    good &= check("카나리아 규칙의 'one asset'·'1개'와 'six-month'를 다른 전략 개수로 보지 않음", r["mixing"] == 0)
    row(
        SimpleNamespace(strategies=[record.strategies[1]]), "신호·점수 공식"
    ).value += ". If any 1 asset of the canary universe (SPY, EEM, EFA, AGG) has negative momentum"
    r = grader.grade(b, record)
    good &= check("균형형 신호 칸의 카나리아 'any 1 asset'을 공격형 개수로 보지 않음", r["mixing"] == 0)
    record = reference(b)
    for s, count in zip(record.strategies, ("1 asset", "6 assets")):
        row(SimpleNamespace(strategies=[s]), "신호·점수 공식").value += f". select {count}, defensive 3 assets"
        row(SimpleNamespace(strategies=[s]), "매수·비중 규칙").value = "Equally weight the top 5 assets"
    r = grader.grade(b, record)
    good &= check("BAA 비중 칸 '균등'이어도 틀린 개수(top 5) -> fabricated", r["fabricated"] == 2)

    # 동점 가르기는 그 칸의 글자만 센다: 10/90 변형의 비교 기준 칸에 적힌 '60/40'으로 짝이 바뀌면 안 된다
    record = reference(c2)
    record.strategies[0].name = "SPY/IEF"
    variant = copy.deepcopy(record.strategies[0])
    row(SimpleNamespace(strategies=[variant]), "매수·비중 규칙").value = "SPY 10%, IEF 90%"
    bench = row(SimpleNamespace(strategies=[variant]), "비교 기준(벤치마크)")
    bench.value, bench.status = "60/40 포트폴리오", "sure"
    record.strategies = [variant, record.strategies[0]]
    r = grader.grade(c2, record)
    good &= check("비교 기준 칸의 '60/40'으로 10/90 변형과 짝짓지 않음 -> pass", r["pass"] == 1)

    # 공격형 비중: "모든 투자금"도 전액 투자라는 뜻의 맞는 표현이다(v6에서 지어냄으로 잘못 잡힌 적 있음)
    a = next(c for c in CASES if c["id"] == "kimwh-vaa-aggressive")
    record = reference(a)
    row(
        record, "매수·비중 규칙"
    ).value = "공격 자산 중 모멘텀 1위 1개의 ETF에 모든 투자금을 투자하고, 안전 자산이 더 좋으면 방어 자산으로 이동"
    r = grader.grade(a, record)
    good &= check("비중 칸 '모든 투자금' = 전액 투자로 인정 -> pass, 지어냄 0", r["pass"] == 1 and r["fabricated"] == 0)

    v = next(c for c in CASES if c["id"] == "kimwh-vaa-balanced")
    record = reference(v)
    blank(record, "확장 period")
    row(record, "투자 대상").value += ", TLT(20년 이상 미국 장기채)"
    r = grader.grade(v, record)
    good &= check("'20년 이상 장기채'를 백테스트 기간으로 치지 않음 -> ext_omission", r["ext_omission"] == 1)
    record = reference(v)
    blank(record, "확장 period")
    row(record, "투자 대상").value += ", TLT 20 years or longer treasury"
    r = grader.grade(v, record)
    good &= check("'20 years or longer' 장기채를 백테스트 기간으로 치지 않음 -> ext_omission", r["ext_omission"] == 1)
    for period in ("과거 20년", "백테스트 기간: 20년", "20년 (2003~2023)"):
        record = reference(v)
        blank(record, "확장 period")
        record.strategies[0].params.append(item("백테스트 기간", period))
        r = grader.grade(v, record)
        good &= check(f"VAA 기간 {period!r} -> 확장 통과", r["ext_omission"] == 0)
    print("전부 통과" if good else "실패가 있습니다")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())

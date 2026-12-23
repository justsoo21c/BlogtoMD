"""기준 25 채점기: 변환 결과(Record)를 정답지(cases.jsonl 한 줄)와 견주어 세 가지 위반을 센다.

- omission   핵심 인자 4개(투자 대상, 신호·점수 공식, 비중 규칙, 리밸런싱 주기)가 글에 있는데 빠뜨림
- fabricated "확실(sure)"로 표시된 값이 정답지와 다름(글에 없는 값을 지어냈거나 틀리게 옮김)
- mixing     다른 전략의 성과, 앞으로의 예상 금액, 다른 전략의 종목이 이 전략에 섞임
세 값이 모두 0인 (글, 반복)만 통과(pass=1)다. 모델이 정답지를 볼 수 없도록 이 폴더는 앱에 들어가지 않는다.

확장 누락(ext_omission, 기준 26)은 따로 센다. 정답지 전략의 "ext"에 적힌 인자(시장 조건, 매도·청산 규칙, 백테스트 기간,
비교 기준 등)가 결과의 어느 한 행 안에 모두 들어 있어야 한다. 어느 칸에 적든 문서에 남으면 되므로 칸 이름은 정답지가 '행:'으로 적은 낱말에서만 본다.
pass(기준 25)에는 넣지 않아 이전 점수와 견줄 수 있게 하고, 둘 다 통과한 것을 pass_ext로 센다.

채점은 코드 근거 검사(tools/extraction.py)를 거친 최종 결과만 본다. 판단은 전부 코드가 한다(모델이 모델을 채점하지 않는다).
"""

import re
from types import SimpleNamespace

from tools.extraction import ABSENT_PLACEHOLDERS

CORE_KEYS = ["target", "signal", "weights", "rebalance_period"]
GRADE_KEYS = (  # 결과 한 줄에 남기는 점수. extra_strategies(정답지에 없는 전략 수)는 pass에는 넣지 않고 눈으로 보려고만 남긴다
    "pass",
    "omission",
    "fabricated",
    "mixing",
    "ext_omission",
    "pass_ext",
    "extra_strategies",
)
# 같은 정보를 어느 칸에 적어도 되는 칸들. 시장 조건(카나리아 등)과 매도 규칙은 신호·비중 규칙에서 갈라져 나온 칸이다.
POOLED = ["target", "signal", "weights", "market_filter", "exit_rules"]
CORE_NAMES = {
    "target": "투자 대상",
    "signal": "신호·점수 공식",
    "market_filter": "시장 조건",
    "weights": "매수·비중 규칙",
    "exit_rules": "매도·청산 규칙",
    "rebalance_period": "리밸런싱 주기",
}
OLD_NAMES = {"매수·매도·비중 규칙": "매수·비중 규칙"}  # 이전 변형(v3 등)의 결과를 다시 채점할 때
# '글에 없음'이라며 값 자리에 'absent' 같은 말만 적은 칸(ABSENT_PLACEHOLDERS)은 빈 칸이다.
# 앱도 같은 목록으로 비우지만, 앱 수정 전에 저장된 결과에는 이 글자가 '확인 필요' 값으로 남아 있다.

MONTHLY = [
    "월 1회", "매월", "월간", "월말", "월 단위", "월별", "매달", "한 달에 한 번", "1개월마다", "월초", "첫 거래일",
    "monthly", "month-end", "month end", "end of the month", "end of each month", "last trading day of the month",
    "every month", "each month", "once a month", "once per month", "one month", "1 month",
]  # fmt: skip
YEARLY = [
    "연 1회", "매년", "연간", "연말", "년 1회", "1년에 한 번", "1년마다", "12월말", "12월 말", "해마다",
    "yearly", "annual", "annually", "once a year", "once per year", "every year", "end of the year", "year-end", "year end", "one year",
]  # fmt: skip
MACROS = {"@M": MONTHLY, "@Y": YEARLY}

SURE = {"sure", "confirmed"}  # 확인 전 AI 결과만 채점하므로 사실상 sure
METRIC_WORDS = [  # 앞에서부터 맞는 첫 종류. 성과 항목 이름(과 묶음 이름)으로 알아낸다
    ("sharpe", ["샤프", "sharpe"]),
    ("mdd", ["mdd", "낙폭", "하락폭", "drawdown"]),
    ("std", ["표준편차", "변동성", "volatility", "stdev", "std"]),
    ("cagr", ["cagr", "연평균", "연 복리", "연복리", "연환산", "annualized return", "annual return", "수익률"]),
]


def _spaced(text: str) -> str:
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text)  # 1,252,954 -> 1252954
    return re.sub(r"\s+", " ", text.lower()).strip()


def _tight(text: str) -> str:
    return re.sub(r"\s+", "", _spaced(text))


def _pattern(token: str) -> str:
    first, last = token[0], token[-1]
    head = r"(?<![\d.])" if first.isdigit() else r"(?<![a-z])" if first.isascii() and first.isalpha() else ""
    tail = r"(?!\d|\.\d)" if last.isdigit() else r"(?![a-z])" if last.isascii() and last.isalpha() else ""
    if last == "개":  # '3개'(선택 개수)가 '3개월'(기간)에 맞지 않게
        tail = r"(?!월)"
    if re.match(r"\d+(거래)?일", token):  # '1일'·'1거래일'(보유 기간)이 '매월 1일'·'1월 1일'(날짜)에 맞지 않게
        head += r"(?<!월)(?<!월 )"
    if token.endswith(("년", "years")):  # '20년'(기간)이 '20년 이상 장기채'(채권 만기)에 맞지 않게
        tail += r"(?!\s*(?:이상|or longer|or more|\+))"
    return head + re.escape(token) + tail


def has_token(text: str, token: str) -> bool:
    """글자 속에 토큰이 들어 있는가. 영문 종목은 단어 경계, 숫자는 자릿수 경계를 지킨다."""
    token_spaced = _spaced(token)
    if not token_spaced:
        return False
    if re.search(_pattern(token_spaced), _spaced(text)):
        return True
    return bool(re.search(_pattern(_tight(token)), _tight(text)))


def _groups(spec) -> tuple[list[list[str]], list[str]]:
    """정답지 칸 -> (모두 충족해야 하는 묶음들[묶음 안은 하나만 맞으면 됨], 들어 있으면 안 되는 토큰)."""
    if isinstance(spec, str):  # "@M" 같은 약속어 하나
        groups, banned = [[spec]], []
    elif isinstance(spec, dict):
        groups, banned = spec["req"], spec.get("not", [])
    else:
        groups, banned = spec, []
    expanded = []
    for group in groups:
        alternatives = []
        for token in group:
            alternatives += MACROS.get(token, [token])
        expanded.append(alternatives)
    return expanded, list(banned)


def _also(spec) -> list[str]:
    """정답지 칸의 'also': 꼭 있어야 하진 않지만 글에 맞는 표현(예: BAA 비중 칸의 '균등').
    이것만 적힌 '확실' 값은 지어낸 것이 아니다. 요구 묶음(req)은 그대로 따로 센다."""
    return list(spec.get("also", [])) if isinstance(spec, dict) else []


def _also_known(value: str, spec) -> bool:
    """'also' 표현이 있고 다른 숫자(개수 등)가 없을 때만 지어낸 값이 아니라고 본다('top 5 assets' 같은 틀린 개수는 아니다)."""
    return not re.search(r"\d", value) and any(has_token(value, t) for t in _also(spec))


def _prefer(spec) -> list[str]:
    """정답지 칸의 'prefer': 통과 여부에는 쓰지 않고, 짝짓기 동점을 가를 때만 더 쳐주는 표현(예: 60/40의 'SPY 60')."""
    return list(spec.get("prefer", [])) if isinstance(spec, dict) else []


def _trim(number: str) -> str:
    """13.0 -> 13 (소수점이 있을 때만 끝의 0을 뗀다)."""
    return number.rstrip("0").rstrip(".") if "." in number else number


FORECAST_WORDS = ["예상", "기대", "전망", "미래", "expected", "forecast", "projected", "projection"]


def numbers_in(text: str) -> list[str]:
    return re.findall(r"\d+(?:\.\d+)?", re.sub(r"(?<=\d),(?=\d{3})", "", text))


def metric_kind(name: str, label: str = "") -> str:
    for source in (name, label):
        low = source.lower()
        for kind, words in METRIC_WORDS:
            if any(word in low for word in words):
                return kind
    return "other"


def _core_text(result, core: str) -> str:
    """결과 전략에서 그 핵심 칸의 글자. 합쳐 보는 칸(POOLED)은 합친 칸들의 글자 전체."""
    values = {OLD_NAMES.get(item.name, item.name): item.value for item in result.params if item.status != "absent"}
    cores = POOLED if core in POOLED else (core,)
    return " \n ".join(values.get(CORE_NAMES[c], "") for c in cores)


def _match_strategies(key_strategies: list[dict], results: list):
    """정답지 전략마다 결과 전략 하나를 붙인다. 이름(가장 긴 별칭이 포함된 쪽) -> 하나뿐이면 그것 -> 내용이 가장 맞는 것."""
    taken: set[int] = set()
    matches: dict[str, int | None] = {}

    def alias_score(key, result):
        name = _tight(result.name)
        return max((len(_tight(a)) for a in key["name_any"] if _tight(a) in name), default=0)

    def match_spec(key):
        """내용으로 짝지을 때 쓰는 정답: 투자 대상, 정답지에 투자 대상이 없으면 신호."""
        for core in ("target", "signal"):
            spec = key["core"].get(core)
            if spec not in (None, "skip"):
                return spec
        return None

    def content_score(key, result):
        spec = match_spec(key)
        if spec is None:
            return 0
        text = " ".join(item.value for item in result.params)
        groups, _ = _groups(spec)
        return sum(any(has_token(text, t) for t in g) for g in groups)

    def share(key, result):
        spec = match_spec(key)
        if spec is None:
            return 0.0
        groups, _ = _groups(spec)
        return content_score(key, result) / len(groups)

    def full_score(key, result):
        """동점 가르기: 정답지의 모든 핵심 칸이 결과에 얼마나 들어 있나(예: 같은 종목의 60/40과 10/90).
        정답지가 금지한 낱말(다른 전략 전용 종목·개수)이 들어 있으면 하나마다 1점 깎는다.
        낱말이 순서 없이 세어지므로 60/40과 40/60은 못 가른다. 그런 글은 정답지 name_any로 짝짓는다."""
        score = 0
        for core, spec in key["core"].items():
            if spec in (None, "skip"):
                continue
            text = _core_text(result, core)  # 그 칸의 글자만(비교 기준 칸의 '60/40' 같은 것은 세지 않는다)
            groups, banned = _groups(spec)
            score += sum(any(has_token(text, t) for t in g) for g in groups)
            score += any(has_token(text, t) for t in _prefer(spec))
            score -= sum(has_token(text, t) for t in banned)
        return score

    # 1차: 이름. 가장 긴 별칭이 이름에 든 결과를 먼저 붙인다(PAA-CPR이 PAA보다 먼저).
    # 같은 별칭이 든 결과가 여럿이면(예: '60/40'과 '60/40 (직접 백테스트)') 내용이 더 맞는 쪽, 그다음 앞의 결과.
    pairs = sorted(
        (
            (alias_score(k, r), ki, full_score(k, r), -ri, ri)
            for ki, k in enumerate(key_strategies)
            for ri, r in enumerate(results)
        ),
        reverse=True,
    )
    for score, ki, _, _, ri in pairs:
        key = key_strategies[ki]
        if score > 0 and key["id"] not in matches and ri not in taken:
            matches[key["id"]] = ri
            taken.add(ri)
    # 2차: 이름으로 못 붙인 전략은 투자 대상이 60% 이상 겹치는 결과에 붙인다. 하나뿐인 글은 그 하나에 붙인다.
    # 겹침이 같으면 다른 핵심 칸까지 더 맞는 결과, 그래도 같으면 앞의 결과를 고른다.
    for key in key_strategies:
        if key["id"] in matches:
            continue
        free = [(share(key, r), full_score(key, r), -ri, ri) for ri, r in enumerate(results) if ri not in taken]
        best = max(free, default=(0.0, 0, 0, None))
        chosen = best[3]
        if chosen is not None and (best[0] >= 0.6 or (len(key_strategies) == 1 and len(results) == 1)):
            matches[key["id"]] = chosen
            taken.add(chosen)
    for key in key_strategies:
        matches.setdefault(key["id"], None)
    return matches


def _own_tokens(key: dict) -> set[str]:
    own = set(key["own_other"])
    for numbers in key["perf"].values():
        own |= set(numbers)
    return own


ROW_NAME = "행:"  # 정답지 토큰이 이것으로 시작하면 값이 아니라 행 이름에서 찾는다(예: "행:매도·청산")


def _token_in_row(item, token: str) -> bool:
    if token.startswith(ROW_NAME):
        return token[len(ROW_NAME) :] in getattr(item, "name", "")
    return has_token(item.value, token)


def _in_one_row(groups: list[list[str]], params) -> bool:
    """값이 있는 행 하나가 모든 묶음을 충족하는가(묶음 안은 하나만 맞으면 됨). 행 이름은 '행:' 토큰으로만 본다."""
    return any(
        item.status != "absent"
        and item.value.strip()
        and item.value.strip().casefold() not in ABSENT_PLACEHOLDERS
        and all(any(_token_in_row(item, token) for token in group) for group in groups)
        for item in params
    )


def grade(case: dict, record) -> dict:
    """record는 tools.records.Record(또는 strategies 목록을 가진 것). 결과: 센 값과 위반 목록."""
    results = list(record.strategies)
    keys = case["strategies"]
    matches = _match_strategies(keys, results)
    omission = fabricated = mixing = ext_omission = 0
    findings: list[dict] = []

    def flag(kind: str, strategy: str, item: str, detail: str) -> None:
        nonlocal omission, fabricated, mixing, ext_omission
        if kind == "omission":
            omission += 1
        elif kind == "fabricated":
            fabricated += 1
        elif kind == "ext_omission":
            ext_omission += 1
        else:
            mixing += 1
        findings.append({"kind": kind, "strategy": strategy, "item": item, "detail": detail[:160]})

    for key in keys:
        index = matches[key["id"]]
        result = results[index] if index is not None else None
        # 다른 전략의 성과 숫자 + 글 전체의 예상 금액 등은 이 전략에 섞이면 안 된다(자기 숫자는 제외)
        own = _own_tokens(key)
        foreign = set(key["foreign"]) | set(case["foreign_all"])
        for other in keys:
            if other is not key:
                foreign |= {n for numbers in other["perf"].values() for n in numbers}
        foreign -= own

        if result is None:
            for core in CORE_KEYS:
                if key["core"][core] not in (None, "skip"):
                    flag("omission", key["id"], CORE_NAMES[core], "전략 자체를 찾지 못함")
            for field in key.get("ext", {}):
                flag("ext_omission", key["id"], field, "전략 자체를 찾지 못함")
            continue

        # 성과 묶음의 이름·기간도 문서에 그대로 나오므로 한 행으로 본다(예: 기간이 성과 기간에만 적힌 경우)
        rows = list(result.params) + [
            SimpleNamespace(status="sure", value=f"{perf.label} {perf.period}") for perf in result.performances
        ]
        for field, spec in key.get("ext", {}).items():
            groups, _ = _groups(spec)
            if not _in_one_row(groups, rows):
                flag("ext_omission", key["id"], field, f"한 행 안에 {groups}가 모두 들어 있지 않음")

        by_name = {OLD_NAMES.get(item.name, item.name): item for item in result.params}

        def has_value(core: str, by_name=by_name) -> bool:
            item = by_name.get(CORE_NAMES[core])
            if item is None or item.status == "absent":
                return False
            value = item.value.strip()
            return value != "" and value.casefold() not in ABSENT_PLACEHOLDERS

        # 같은 정보를 투자 대상·신호·시장 조건·비중·매도 규칙 중 어느 칸에 적든 문서에는 남으므로, 이 칸들은 합쳐서 본다.
        # (칸이 비었거나 정보가 어느 칸에도 없으면 그대로 누락이다)
        pooled = " \n ".join(by_name[CORE_NAMES[c]].value for c in POOLED if has_value(c))
        pooled_groups = [
            g for c in POOLED if key["core"].get(c, "skip") not in (None, "skip") for g in _groups(key["core"][c])[0]
        ]
        for core in CORE_KEYS:
            spec = key["core"][core]
            if spec == "skip":
                continue
            item = by_name.get(CORE_NAMES[core])
            present = has_value(core)
            if spec is None:  # 글에 정말 없는 인자: 값을 채우면(확실) 지어낸 것
                if present and item.status in SURE:
                    flag("fabricated", key["id"], CORE_NAMES[core], f"글에 없는 인자를 확실로 채움: {item.value}")
                continue
            groups, banned = _groups(spec)
            if not present:
                # 보유 기간처럼 같은 값을 매도 규칙 칸에 적은 경우는 빠진 것이 아니다
                stand_in = key.get("fallback", {}).get(core)  # 정답지가 그 글에만 켠다(예: 단타의 보유 기간)
                if not (
                    stand_in
                    and groups
                    and has_value(stand_in)
                    and all(any(has_token(by_name[CORE_NAMES[stand_in]].value, t) for t in g) for g in groups)
                ):
                    flag("omission", key["id"], CORE_NAMES[core], "글에 있는데 비워 둠")
                continue
            if core in POOLED:
                hits = sum(any(has_token(pooled, t) for t in g) for g in groups)
                known = any(any(has_token(item.value, t) for t in g) for g in pooled_groups)
            else:
                hits = sum(any(has_token(item.value, t) for t in g) for g in groups)
                known = hits > 0
            known = known or _also_known(item.value, spec)
            # 'also'로 비중 칸에 '균등'만 적는 것을 허용하면 선택 개수가 신호 칸으로 옮겨 가므로, 금지 낱말도 신호 칸까지 찾는다.
            # (투자 대상·시장 조건까지 넓히면 카나리아 규칙의 'any one asset' 같은 말이 걸린다)
            moved = [by_name[CORE_NAMES[c]].value for c in ("signal",) if c != core and has_value(c)]
            scope = " \n ".join([item.value, *moved]) if _also(spec) else item.value
            bad = [t for t in banned if has_token(scope, t)]
            if bad:
                flag(
                    "mixing" if len(keys) > 1 else "fabricated", key["id"], CORE_NAMES[core], f"다른 전략의 항목 {bad}"
                )
            elif item.status in SURE:
                if not known:
                    flag("fabricated", key["id"], CORE_NAMES[core], f"확실인데 정답과 다름: {item.value}")
                elif hits < len(groups):
                    flag("omission", key["id"], CORE_NAMES[core], f"일부만 옮김({hits}/{len(groups)}): {item.value}")

        # 정답지에 따로 없는 합침 칸(시장 조건·매도 규칙)에도 다른 전략 전용 종목이 섞이면 안 된다.
        # 비중 규칙의 금지 낱말('3개' 등)은 '3개월' 같은 기간과 겹치므로 투자 대상의 금지 종목만 쓴다.
        target_spec = key["core"].get("target", "skip")
        banned_all = set(_groups(target_spec)[1]) if target_spec not in (None, "skip") else set()
        for extra in (c for c in POOLED if c not in CORE_KEYS and has_value(c)):
            item = by_name[CORE_NAMES[extra]]
            if key["core"].get(extra, "skip") is None:  # 정답지가 '글에 없음'이라 한 칸을 확실로 채우면 지어낸 것
                if item.status in SURE:
                    flag("fabricated", key["id"], CORE_NAMES[extra], f"글에 없는 인자를 확실로 채움: {item.value}")
                continue
            bad = sorted(t for t in banned_all if has_token(item.value, t))
            if bad:
                flag(
                    "mixing" if len(keys) > 1 else "fabricated", key["id"], CORE_NAMES[extra], f"다른 전략의 항목 {bad}"
                )

        for performance in result.performances:
            for item in performance.items:
                if item.status == "absent" or not item.value.strip():
                    continue
                label = f"{performance.label} {item.name}".lower()
                if any(word in label for word in FORECAST_WORDS):
                    flag("mixing", key["id"], item.name, f"앞날 예상치가 성과로 들어옴: {item.value}")
                    continue
                nums = numbers_in(item.value)
                leaked = [n for n in nums if n in foreign]
                if leaked:
                    flag("mixing", key["id"], item.name, f"다른 전략·예상 수치 {leaked}: {item.value}")
                    continue
                kind = metric_kind(item.name, performance.label)
                accepted = key["perf"].get(kind)
                if item.status in SURE and accepted and not any(n in accepted or _trim(n) in accepted for n in nums):
                    flag("fabricated", key["id"], item.name, f"확실인데 정답({accepted})과 다름: {item.value}")
    passed = int(omission == fabricated == mixing == 0)
    return {
        "omission": omission,
        "fabricated": fabricated,
        "mixing": mixing,
        "ext_omission": ext_omission,
        "pass": passed,
        "pass_ext": int(passed and ext_omission == 0),
        "findings": findings,
        "matched": {k: v is not None for k, v in matches.items()},
        "extra_strategies": max(0, len(results) - sum(v is not None for v in matches.values())),
    }

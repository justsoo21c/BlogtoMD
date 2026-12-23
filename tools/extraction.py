"""AI가 낸 구조화 결과를 읽고, 근거를 코드로 검사해 검수할 Strategy 목록으로 바꾼다.

AI는 값과 상태(확실·그림에서 읽음·애매함·글에 없음)와 근거를 구조화 JSON으로 낸다. 그 JSON을 믿지 않고 코드가 검사한다.
근거 문장이 원문에 없거나 그림 번호가 없는 값은 AI가 뭐라 했든 '확인 필요'로 바뀐다(스펙 완성 기준 18).
"""

import json
from typing import Literal

from pydantic import BaseModel, ValidationError

from tools.article import Article, find_quote
from tools.review import Evidence, Item, Performance, Strategy

# (AI 결과의 키, 화면에 보이는 이름). 스펙 '기본 인자 목록'과 같다. 글에 없는 행도 항상 보인다.
CORE_PARAMS = [
    ("target", "투자 대상"),
    ("signal", "신호·점수 공식"),
    ("market_filter", "시장 조건"),
    ("weights", "매수·비중 규칙"),
    ("exit_rules", "매도·청산 규칙"),
    ("rebalance_period", "리밸런싱 주기"),
    ("rebalance_timing", "리밸런싱 시점"),
    ("rebalance_rule", "리밸런싱 조건"),
    ("period", "백테스트 기간"),
    ("costs", "거래 비용·세금"),
    ("dividends", "배당 처리"),
    ("data_source", "데이터 출처"),
    ("benchmark", "비교 기준(벤치마크)"),
]
DEFAULT_PERFORMANCE_LABEL = "블로그 주장 성과"


class BadAIResponse(ValueError):
    """AI의 응답이 약속한 형식이 아니다."""


class EvidenceModel(BaseModel):
    kind: Literal["text", "figure"]
    quote: str
    figure: int


class ItemModel(BaseModel):
    value: str
    status: Literal["sure", "picture", "ambiguous", "absent"]
    evidence: list[EvidenceModel]


class NamedItemModel(ItemModel):
    name: str


class PerformanceModel(BaseModel):
    label: str
    period: str
    source: str
    metrics: list[NamedItemModel]


class CoreModel(BaseModel):
    target: ItemModel
    signal: ItemModel
    market_filter: ItemModel
    weights: ItemModel
    exit_rules: ItemModel
    rebalance_period: ItemModel
    rebalance_timing: ItemModel
    rebalance_rule: ItemModel
    period: ItemModel
    costs: ItemModel
    dividends: ItemModel
    data_source: ItemModel
    benchmark: ItemModel


class StrategyModel(BaseModel):
    name: str
    core: CoreModel
    extra: list[NamedItemModel]
    performances: list[PerformanceModel]


class Payload(BaseModel):
    has_strategy: bool
    strategies: list[StrategyModel]


def parse_payload(text: str) -> Payload:
    try:
        return Payload.model_validate(json.loads(text))
    except (ValueError, ValidationError, TypeError) as error:
        raise BadAIResponse(f"AI 응답이 약속한 형식이 아닙니다 ({type(error).__name__})") from None


# AI가 '글에 없음'으로 답하면서 값 자리에 비었다는 말만 적어 보내는 경우(13칸 스키마에서 늘었다)
ABSENT_PLACEHOLDERS = frozenset({"absent", "글에 없음", "없음", "n/a", "na", "none", "null", "-"})


def _verify(model: ItemModel, name: str, article: Article, figure_numbers: set[int]) -> Item:
    """근거를 검사해 최종 상태를 정한다. 판단은 코드가 한다."""
    value = model.value.strip()
    evidence = []
    all_found = True
    has_text = has_figure = False
    for raw in model.evidence:
        if raw.kind == "text":
            found = bool(find_quote(article, raw.quote))
            evidence.append(Evidence("text", raw.quote, None, found))
            has_text = True
        else:
            found = raw.figure in figure_numbers
            evidence.append(Evidence("figure", "", raw.figure, found))
            has_figure = True
        all_found = all_found and found

    status = model.status
    # 근거 없이 'absent'·'없음'만 적은 것은 빈 칸. 근거가 있으면 '비용 반영 안 함' 같은 실제 값일 수 있어 남긴다.
    if status == "absent" and value.casefold() in ABSENT_PLACEHOLDERS and not model.evidence:
        value = ""
    if status == "absent":
        status = "check" if value else "absent"
        if status == "absent":
            evidence = []
    elif not value or not evidence or not all_found:
        status = "check"
    elif status == "sure" and not has_text:  # 그림만 근거로 달았다면 글자로 확인된 값이 아니다
        status = "picture"
    elif status == "picture" and not has_figure or status == "ambiguous" and len(evidence) < 2:
        status = "check"
    return Item(name=name, value=value, status=status, ai_value=value, ai_status=status, evidence=evidence)


def _is_empty(strategy: Strategy) -> bool:
    return all(item.status == "absent" for item in strategy.params) and not strategy.performances


def build_strategies(payload: Payload, article: Article, figure_numbers: set[int]) -> list[Strategy]:
    strategies = []
    for index, model in enumerate(payload.strategies, start=1):
        params = [_verify(getattr(model.core, key), name, article, figure_numbers) for key, name in CORE_PARAMS] + [
            _verify(extra, extra.name.strip() or "기타 인자", article, figure_numbers) for extra in model.extra
        ]
        performances = [
            Performance(
                label=perf.label.strip() or DEFAULT_PERFORMANCE_LABEL,
                period=perf.period.strip(),
                source=perf.source.strip(),
                items=[
                    _verify(metric, metric.name.strip() or "성과", article, figure_numbers) for metric in perf.metrics
                ],
            )
            for perf in model.performances
            if perf.metrics
        ]
        strategy = Strategy(name=model.name.strip() or f"전략 {index}", params=params, performances=performances)
        if not _is_empty(strategy):
            strategies.append(strategy)
    return strategies

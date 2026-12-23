"""Gemini에 글과 사진을 보내 인자를 정리하게 한다. 이 프로그램에서 AI를 부르는 유일한 곳.

공식 문서(Interactions API, 구조화 출력, 이미지 입력)를 따른다. SDK 기본 재시도는 끄고(무료 요청 한도를 몇 배로 쓴다)
재시도는 여기서만 한다. AI 응답은 검사 전의 자유 서술로 쓰지 않고, 정해진 칸의 JSON으로만 받아 tools/extraction.py가 검사한다.
"""

import base64
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from google import genai
from google.genai import types

from tools.article import Article
from tools.extraction import CORE_PARAMS, BadAIResponse, Payload, parse_payload
from tools.images import FigureFile
from tools.imaging import for_ai
from tools.settings import Settings

# 인라인 사진은 글·지시문까지 합쳐 요청 하나에 20MB까지다(공식 문서 image-understanding). 여유를 둔다.
# 사진은 base64로 약 4/3배 커져서 보내므로, 이 한도는 base64로 늘어난 크기에 적용한다.
INLINE_BUDGET_BYTES = 18 * 1024 * 1024
_MIN_SEND_SIDE = 512
_SHRINK = 0.8
_ACCOUNT_WORDS = (
    "api key",
    "api_key",
    "billing",
    "permission",
    "location is not supported",
    "suspended",
    "has not been used",
)

PROMPT = """당신은 블로그 글에서 투자 전략의 백테스트 인자와, 블로그가 주장한 성과를 정확하게 옮겨 적는 일을 합니다.
입력은 블로그 글의 제목, 본문 글자(표와 코드 포함), 그리고 "[그림 N]" 표시 바로 뒤에 이어지는 사진입니다.
당신이 낸 결과는 사람이 백테스트를 다시 계산하는 근거가 되므로, 그럴듯한 추측보다 "글에 없음"이 훨씬 낫습니다.

[전략 찾기]
- 글이 하나의 투자 전략으로 소개하는 것을 모두 찾아 전략마다 따로 정리합니다.
  이름이 붙고 종목이나 성과가 따로 적힌 변형·버전·비교 전략(예: 공격형과 균형형, g4와 g12, 표에 종목만 적힌 전략)은 규칙이 일부만 적혀 있어도 빠뜨리지 않고 각각 한 전략으로 만듭니다.
  "같은 조건에서 A만 B로 바꿔" 따로 백테스트하고 성과를 보인 것(예: 매수 지표 하나만 다른 것으로 바꾼 버전)도 변형 전략입니다.
  글이 이름을 붙이지 않았고 성과가 사진에만 있어도 변형 전략으로 만들고, 이름은 바뀐 점으로 짓습니다(예: "원래 전략 이름 - A를 B로 바꾼 버전").
  변형의 성과는 원래 전략에 넣지 않고 변형 전략에만 적습니다.
  변형 전략은 바뀐 규칙을 적고, 글이 같다고 한 나머지 규칙도 그 전략의 칸마다 그대로 다시 적습니다.
  그 전략에 글이 적은 인자만 채우고, 글에 없는 칸은 absent로 둡니다.
  글이 비교 기준으로만 쓴 단순 보유(예: S&P 500 보유, 60/40 비교선)는 전략으로 만들지 않습니다.
- 한 글에 전략이 여러 개면 전략끼리 인자와 성과를 절대 섞지 않습니다. 전략 하나에만 해당하는 내용은 그 전략에만 적습니다.
  글 전체에 공통인 규칙(예: 모든 전략의 리밸런싱 시점)은 해당하는 전략마다 적습니다.
- 시장 전망, 종목 추천, 후기처럼 백테스트할 전략이 없는 글이면 has_strategy를 false로 하고 strategies를 빈 목록으로 합니다.

[인자 칸 채우기]
- 전략마다 core의 칸을 모두 채웁니다. 각 칸은 value(값), status(상태), evidence(근거)로 이루어집니다.
- '시장 조건'에는 개별 종목이 아니라 시장 전체(지수, 카나리아 자산 등)의 상태나 시기(투자하는 달 등)로 매수 여부나 위험 자산 비중을 정하는 규칙을 적습니다.
  지수 이름, 계산(이동평균 기간 등), 임계값, 약세 때 비중을 얼마로 줄이는지, 조건이 둘 이상이면 AND/OR 관계까지 적습니다.
  개별 종목을 고르는 조건은 '신호·점수 공식'에 적습니다.
  글이나 설정 화면이 여러 조건식을 한데 묶어 "매수 조건"·"매도 조건"처럼 부를 때도, 그 목록에 시장 지수로 판단하는 조건이 섞여 있을 수 있습니다.
  묶인 조건식은 하나도 빼지 않고, 시장 지수 조건은 '시장 조건'에, 종목 조건은 '신호·점수 공식'(또는 매도면 '매도·청산 규칙')에 나눠 적습니다.
  카나리아 신호처럼 시장 조건이 전략의 신호 공식 자체이면 '신호·점수 공식'에도 그대로 적습니다.
- '매도·청산 규칙'에는 언제 어떤 가격에 파는지(보유 기간, 매도 가격 기준, 목표가·익절, 손절, 추세 이탈, 포트폴리오 손실 한도)와 매도 뒤 재진입 금지 기간을 적습니다.
  리밸런싱 때 비중을 다시 맞추는 것 말고 따로 정한 매도 규칙이 없으면 absent로 둡니다.
- '리밸런싱 조건'에는 정해진 주기 말고 리밸런싱을 하거나 건너뛰는 규칙(비중 차이가 기준을 넘을 때만 거래, 조기 리밸런싱, 완충 구간,
  여러 묶음으로 나눠 엇갈린 날짜에 리밸런싱)과, 종목을 다시 고르는 주기가 리밸런싱 주기와 다르면 그 주기를 적습니다.
- 매매·백테스트 프로그램의 설정 화면을 찍은 사진은 칸 하나하나가 백테스트 설정입니다.
  기본 조건(자금·기간·수수료·슬리피지), 매수 조건, 매도 조건, 조건식 화면의 입력값을 빠짐없이 읽어 알맞은 칸에 넣고, 0도 보이는 그대로 적습니다.
  조건식 화면에 조건 이름과 그 계산식이 함께 보이면 둘 다 적습니다. 본문의 설명과 화면의 계산식이 다르면 ambiguous로 둡니다.
- '백테스트 기간'과 '비교 기준'은 사진 속 그래프 제목·범례·표 제목에만 있어도 읽어서 picture로 적습니다. 글자로 된 표의 제목에 있으면 sure 규칙을 따릅니다.
- extra에는 core에 없지만 백테스트에 꼭 필요한 다른 규칙(안전자산 선택 방법, 현금 대체 자산, 레버리지, 운용 자금, 매수 우선순위 등)을 이름과 함께 적습니다.
- '투자 대상'에는 그 전략이 사거나 고르거나 신호를 재는 데 쓰는 종목을 빠짐없이 적습니다. 공격 자산뿐 아니라 방어·안전·보호 자산, 현금 대신 쓰는 자산, 신호를 재는 카나리아 자산도 포함합니다.
  보호·방어 자산이 "A 또는 현금"처럼 둘 이상 중에서 고르는 규칙이면, 현금도 선택지이므로 A와 현금을 모두 투자 대상에 적습니다.
  여러 전략이 같은 방어 자산 목록을 함께 쓰면 전략마다 그 목록을 적고, 다른 전략에만 쓰이는 종목은 넣지 않습니다.
- 글쓴이의 백테스트 코드가 있으면 코드 전체를 옮기지 말고, 코드에서 읽어 낸 인자만 근거와 함께 적습니다.
- value는 글에 적힌 내용만으로 씁니다. 백테스트를 구현할 수 있을 만큼 구체적으로(숫자, 비중, 종목 코드, 기간) 적고, 상식·관행·추측으로 채우지 않습니다.
  글이 영어 등 외국어면 value와 근거는 원문 언어 그대로 둡니다. 사진에서 읽은 숫자는 보이는 그대로 적습니다.

[상태]
- sure: 본문 문장, 글자로 된 표, 코드에 분명히 적힌 값. evidence에 원문을 옮긴 문장(kind="text")을 1~3개 답니다.
- picture: 사진 속 글자·숫자·표·그래프에서 읽은 값. evidence에 kind="figure"와 그림 번호(figure)를 답니다. 사진 속 값은 사람이 눈으로 확인합니다.
- ambiguous: 글에 있지만 뜻이 둘 이상으로 읽히거나, 본문과 그림처럼 글 안의 두 곳이 서로 다른 값을 말하는 경우. 값을 임의로 하나 고르지 말고
  value에 두 가지를 모두 적고, evidence에 두 곳의 근거를 모두 답니다.
- absent: 글 어디에도 없는 인자. value는 빈 글자("")로, evidence는 빈 목록으로 둡니다("absent"·"없음" 같은 말도 value에 쓰지 않습니다).
  글에 없는 값을 짐작해서 채우지 않습니다.
  absent로 두기 전에 그 인자가 본문·표·사진 어디에도 정말 없는지 다시 확인합니다. 칸이 많아도 글에 있는 인자를 비워 두지 않습니다.
  사진에 있어도 글자가 흐려 확실히 읽을 수 없으면 absent로 둡니다.

[근거(evidence)]
- kind="text"의 quote는 원문에서 한 글자도 바꾸지 않고 그대로 복사한 부분입니다. 한 문장 또는 한 구절(200자 이내)로, 가장 직접적인 곳을 고릅니다.
  줄임표(…), 요약, 번역, 띄어쓰기 고침, 따옴표·기호 바꿈은 모두 금지입니다. 표나 코드의 글자도 보이는 그대로 복사합니다. 이 필드의 figure는 0으로 둡니다.
- kind="figure"의 figure는 입력의 "[그림 N]" 번호입니다. 이 필드의 quote는 빈 글자로 둡니다.
- 프로그램이 quote가 원문에 그대로 있는지 검사합니다. 원문에 없는 문장을 지어내면 그 값은 틀린 값으로 처리됩니다.

[블로그 주장 성과(performances)]
- 글이 이 전략의 과거 성과라고 적은 수치만 적습니다: 연평균 수익률(CAGR), 최대 낙폭(MDD), 샤프 지수, 변동성, 수익 난 달 비율 등.
- 출처나 기간이 다르면 별도 항목으로 나눕니다. label은 짧은 이름, period는 그 성과의 기간, source는 "블로그 본문"이나 "그림 N" 같은 출처입니다.
- 넣지 않는 것: 같은 글에 함께 나온 다른 전략이나 비교 대상(S&P 500 등)의 성과, 앞으로의 예상·기대 수익률·예상 금액 같은 예측치.
- 각 성과 수치도 인자와 같은 방식으로 value, status, evidence를 채웁니다. 성과 수치가 없으면 performances는 빈 목록입니다.

결과는 주어진 JSON 형식으로만 내고, 설명 글은 덧붙이지 않습니다."""

_EVIDENCE = {
    "type": "object",
    "properties": {
        "kind": {"type": "string", "enum": ["text", "figure"]},
        "quote": {"type": "string", "description": "kind가 text일 때 원문에서 그대로 복사한 부분. figure면 빈 글자"},
        "figure": {"type": "integer", "description": "kind가 figure일 때 그림 번호. text면 0"},
    },
    "required": ["kind", "quote", "figure"],
}


def _item(description: str, named: bool = False) -> dict:
    properties = {
        "value": {"type": "string", "description": description},
        "status": {"type": "string", "enum": ["sure", "picture", "ambiguous", "absent"]},
        "evidence": {"type": "array", "items": _EVIDENCE},
    }
    required = ["value", "status", "evidence"]
    if named:
        properties = {"name": {"type": "string", "description": "항목 이름(한국어)"}} | properties
        required = ["name", *required]
    return {"type": "object", "properties": properties, "required": required}


_CORE_DESCRIPTIONS = {
    "target": "투자 대상(자산·ETF·종목 목록과 선택 대상 전체)",
    "signal": "신호·점수 공식(종목·자산을 고르는 계산과 조건: 모멘텀·가치·팩터 점수, 이동평균, 재무·수급 조건, "
    "유니버스 필터(시가총액·거래대금 기준 등), 순위 방식, 기존 보유 종목 가산점, 신호 평활)",
    "market_filter": "시장 조건(마켓 타이밍): 개별 종목이 아니라 시장 지수·카나리아 자산 등 시장 전체의 상태나 시기로 "
    "투자할지, 위험 자산 비중을 얼마로 줄일지 정하는 규칙(지수 이름, 계산, 임계값, 약세 때 비중 축소 배율, 투자하는 달 등)",
    "weights": "매수·비중 규칙(몇 개를 어떤 비중으로 사는지: 비중 계산 방식(균등, 변동성 역가중 등)과 그 계산 기간, "
    "종목·자산군별 비중 상한과 개수 한도, 매수 가격 기준, 진입 확인 조건, 분할 매수, 현금·안전자산 비중)",
    "exit_rules": "매도·청산 규칙(언제 어떤 가격에 파는지: 보유 기간, 매도 가격 기준, 목표가·익절, 손절, "
    "추세 이탈 매도, 포트폴리오 전체 손실 한도, 매도 뒤 재진입 금지 기간)",
    "rebalance_period": "리밸런싱 주기(월 1회, 20거래일마다, 연 1회 등)",
    "rebalance_rule": "리밸런싱 조건(정해진 주기 말고 리밸런싱을 하거나 건너뛰는 규칙: 비중 차이가 기준을 넘을 때만 거래, "
    "조기 리밸런싱, 완충 구간, 여러 묶음으로 나눠 날짜를 엇갈려 리밸런싱, 리밸런싱과 다른 종목 재선정 주기)",
    "rebalance_timing": "리밸런싱 시점(월말 종가, 첫 거래일 등)",
    "period": "백테스트 기간(성과를 계산한 기간)",
    "costs": "거래 비용·세금(수수료, 슬리피지, 거래세, 계좌 종류에 따른 세금)",
    "dividends": "배당 처리(재투자 여부, 총수익 여부)",
    "data_source": "데이터 출처",
    "benchmark": "비교 기준(벤치마크)",
}

RESPONSE_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "has_strategy": {"type": "boolean", "description": "백테스트할 투자 전략이 글에 있는가"},
        "strategies": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "전략 이름"},
                    "core": {
                        "type": "object",
                        "properties": {key: _item(_CORE_DESCRIPTIONS[key]) for key, _ in CORE_PARAMS},
                        "required": [key for key, _ in CORE_PARAMS],
                    },
                    "extra": {"type": "array", "items": _item("이 밖의 백테스트 인자 값", named=True)},
                    "performances": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "label": {"type": "string", "description": "이 성과 묶음의 짧은 이름"},
                                "period": {"type": "string", "description": "성과의 기간"},
                                "source": {"type": "string", "description": "출처(블로그 본문, 그림 N 등)"},
                                "metrics": {"type": "array", "items": _item("성과 수치", named=True)},
                            },
                            "required": ["label", "period", "source", "metrics"],
                        },
                    },
                },
                "required": ["name", "core", "extra", "performances"],
            },
        },
    },
    "required": ["has_strategy", "strategies"],
}


class AIError(Exception):
    """AI 호출 실패. reason으로 종류를 구별한다: quota, account, model, timeout, network, server, bad_response,
    incomplete, too_large, request, unknown."""

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(detail or reason)
        self.reason = reason
        self.detail = detail


@dataclass
class AIResult:
    payload: Payload
    model: str
    raw_text: str
    usage: dict = field(default_factory=dict)


def quota_reset_hours() -> tuple[int, int]:
    """무료 한도가 다시 채워지는 한국 시간의 시각(겨울, 여름). 한도는 미국 태평양 시간 자정에 채워진다.

    서머타임에 따라 한국 시간으로 오후 5시(겨울)나 4시(여름)가 되며, 시간대 정보에서 계산한다.
    """
    pacific, seoul = ZoneInfo("America/Los_Angeles"), ZoneInfo("Asia/Seoul")

    def hour(month: int) -> int:
        return datetime(2026, month, 15, 0, 0, tzinfo=pacific).astimezone(seoul).hour

    return hour(1), hour(7)


def _text_parts(article: Article) -> list[tuple[str, int | None]]:
    """글을 ('글자', 이어서 올 그림 번호) 조각으로 나눈다. 그림 표시는 앞 글자에 붙인다."""
    lines = [
        f"제목: {article.title}",
        f"글쓴이: {article.author or '글에 없음'}",
        f"게시일: {article.published or '글에 없음'}",
        "(사진은 [그림 N] 표시 바로 뒤에 이어집니다)",
        "--- 본문 ---",
    ]
    parts: list[tuple[str, int | None]] = []
    for block in article.blocks:
        if block.kind == "figure":
            lines.append(f"[그림 {block.figure_no}]")
            parts.append(("\n".join(lines), block.figure_no))
            lines = []
        elif block.kind == "code":
            lines.append(f"[코드 시작]\n{block.text}\n[코드 끝]")
        else:
            lines.append(block.text)
    if lines:
        parts.append(("\n".join(lines), None))
    return parts


def _encode_all(sources: dict[int, bytes], max_side: int, quality: int) -> dict[int, bytes]:
    return {number: for_ai(data, max_side, quality) for number, data in sources.items()}


def _wire_size(encoded: dict[int, bytes]) -> int:
    """사진들을 base64로 실어 보낼 때의 글자 수."""
    return sum(4 * ((len(data) + 2) // 3) for data in encoded.values())


def build_input(article: Article, figures: list[FigureFile], image_dir: Path, settings: Settings) -> list[dict]:
    """AI에 보낼 입력(글자와 사진이 원래 순서대로). 사진이 요청 한도를 넘으면 한도 안에 들어올 때까지 작게 줄인다."""
    files = {f.figure_no: f for f in figures}
    sources = {number: (image_dir / f.file_name).read_bytes() for number, f in files.items() if f.file_name}
    side = settings.send_max_side
    encoded = _encode_all(sources, side, settings.jpeg_quality)
    while _wire_size(encoded) > INLINE_BUDGET_BYTES and side > _MIN_SEND_SIDE:
        side = max(_MIN_SEND_SIDE, int(side * _SHRINK))
        encoded = _encode_all(sources, side, settings.jpeg_quality)
    if _wire_size(encoded) > INLINE_BUDGET_BYTES:
        raise AIError("too_large", "사진이 너무 많거나 커서 AI에 한 번에 보낼 수 없습니다")

    parts: list[dict] = []
    for text, figure_no in _text_parts(article):
        if figure_no is not None and figure_no not in encoded:
            text += " (사진을 받지 못해 볼 수 없습니다)"
        parts.append({"type": "text", "text": text})
        if figure_no in encoded:
            parts.append(
                {
                    "type": "image",
                    "mime_type": "image/jpeg",
                    "data": base64.b64encode(encoded[figure_no]).decode("ascii"),
                }
            )
    return parts


def _names(error: BaseException) -> set[str]:
    return {kind.__name__ for kind in type(error).__mro__}


def _usage(reply) -> dict:
    usage = getattr(reply, "usage", None)
    return {
        name: getattr(usage, name)
        for name in ("total_input_tokens", "total_output_tokens", "total_thought_tokens", "total_tokens")
        if usage is not None and getattr(usage, name, None) is not None
    }


class GeminiExtractor:
    def __init__(
        self, api_key: str, settings: Settings, client=None, sleep: Callable[[float], None] = time.sleep
    ) -> None:
        self._key = api_key
        self._settings = settings
        self._sleep = sleep
        # 재시도는 이 클래스에서만 한다. SDK 기본 재시도를 두면 무료 요청 한도를 몇 배로 쓴다.
        self._client = client or genai.Client(
            api_key=api_key, http_options=types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=1))
        )

    def _safe(self, text: str) -> str:
        return text.replace(self._key, "***")[:300] if self._key else text[:300]

    def _classify(self, error: Exception) -> tuple[AIError, bool]:
        """(오류, 다시 시도해 볼 만한가)"""
        code = getattr(error, "code", None) or getattr(error, "status_code", None)
        code = code if isinstance(code, int) else None
        detail = self._safe(f"{type(error).__name__} {code or ''}: {error}")
        low = detail.lower()
        names = _names(error)
        if code == 401 or (code in (400, 403) and any(word in low for word in _ACCOUNT_WORDS)):
            return AIError("account", detail), False
        if code == 404 and "model" in low:
            return AIError("model", detail), False
        if code == 429:
            return AIError("quota", detail), False
        if code is not None and (code >= 500 or code == 408):
            return AIError("server", detail), True
        if code is not None:
            return AIError("request", detail), False
        if any("Timeout" in name for name in names):
            return AIError("timeout", detail), True
        if any("Connect" in name or "Connection" in name for name in names):
            return AIError("network", detail), True
        return AIError("unknown", detail), False

    def extract(self, article: Article, figures: list[FigureFile], image_dir: Path) -> AIResult:
        contents = build_input(article, figures, image_dir, self._settings)
        attempts = self._settings.retry_count + 1
        for attempt in range(1, attempts + 1):
            final = attempt == attempts
            try:
                reply = self._client.interactions.create(
                    model=self._settings.model,
                    store=False,
                    system_instruction=PROMPT,
                    input=contents,
                    response_format={"type": "text", "mime_type": "application/json", "schema": RESPONSE_SCHEMA},
                    generation_config={
                        "thinking_level": self._settings.thinking_level,
                        "max_output_tokens": self._settings.max_output_tokens,
                    },
                    timeout=self._settings.timeout_seconds,
                )
            except Exception as error:  # noqa: BLE001  SDK·연결 오류를 AIError로 옮긴다. 알 수 없는 오류도 삼키지 않는다.
                problem, retryable = self._classify(error)
                if final or not retryable:
                    raise problem from None
            else:
                status = str(getattr(reply, "status", ""))
                if status != "completed":
                    raise AIError("incomplete", f"AI 답이 끝나지 않았습니다 (상태: {status})")
                text = reply.output_text or ""
                try:
                    payload = parse_payload(text)
                except BadAIResponse as bad:
                    if final:
                        raise AIError("bad_response", str(bad)) from None
                else:
                    return AIResult(payload, self._settings.model, text, _usage(reply))
            self._sleep(self._settings.retry_wait_seconds)
        raise AssertionError("도달할 수 없음")

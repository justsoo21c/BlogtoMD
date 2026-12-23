"""링크 하나를 검수할 수 있는 기록으로 바꾸는 흐름(글 읽기 → 사진 받기 → AI 정리 → 근거 검사)과 완성·다시 검수.

화면은 이 모듈만 부른다. 실패는 모두 ConvertFailure 하나로 모아, 시안의 안내 문구(title, hint)와 함께 돌려준다.
실패하면 기록도 작업 폴더도 남기지 않고, 이미 있던 검수 내용은 그대로 둔다(스펙 22, 21).
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import httpx

from tools.apikey import ENV_PATH, MissingApiKey, load_api_key
from tools.document import DOC_NAME, DocumentError, write_document
from tools.extraction import build_strategies
from tools.fetch import BlockedError, FetchError, fetch_page, make_client
from tools.gemini import AIError, GeminiExtractor, quota_reset_hours
from tools.images import TooManyImages, download_images
from tools.links import InvalidLink, PostRef, parse_link
from tools.reader import LoginRequired, Unreadable, parse_article
from tools.records import Record, Store, StoreError, now_iso
from tools.settings import Settings

Progress = Callable[..., None]  # progress(step, note="") — step은 1~4, note는 단계 옆에 붙일 짧은 글


class ConvertFailure(Exception):
    """변환하지 못했다. title과 hint는 사장에게 그대로 보여 준다. kind로 화면이 안내 종류를 고른다.

    kind: invalid_link, blocked, login, no_strategy, ai, read, too_many_images, storage
    retry: 같은 링크로 [다시 시도]를 보여 줄 만한가
    detail: 로그에만 남길 자세한 내용(비밀 값은 들어 있지 않다)
    """

    def __init__(self, kind: str, title: str, hint: str = "", retry: bool = False, detail: str = "") -> None:
        super().__init__(title)
        self.kind = kind
        self.title = title
        self.hint = hint
        self.retry = retry
        self.detail = detail


@dataclass(frozen=True)
class Lookup:
    ref: PostRef
    record: Record | None  # 같은 글의 저장된 기록. 처음 넣은 글이면 None


def _hour_text(hour: int) -> str:
    return f"{'오후' if hour >= 12 else '오전'} {hour % 12 or 12}시"


def _ai_failure(error: AIError) -> ConvertFailure:
    detail = f"{error.reason}: {error.detail}"
    reason = error.reason
    if reason == "quota":
        winter, summer = quota_reset_hours()
        return ConvertFailure(
            "ai",
            "AI가 응답하지 않았습니다. 오늘의 무료 사용 한도를 넘었을 수 있습니다.",
            f"무료 한도는 매일 한국 시간 {_hour_text(winter)}(여름에는 {summer % 12 or 12}시)에 다시 채워집니다. 그 뒤에 다시 변환해 주세요.",
            retry=True,
            detail=detail,
        )
    if reason == "no_key":
        return ConvertFailure("ai", "AI 키가 아직 없습니다.", error.detail, detail=reason)
    if reason == "account":
        return ConvertFailure(
            "ai",
            "AI를 쓸 수 있는 권한이 없습니다.",
            ".env의 GEMINI_API_KEY 값이 맞는지, Google AI Studio에서 그 키가 살아 있는지 확인해 주세요.",
            detail=detail,
        )
    if reason == "model":
        return ConvertFailure(
            "ai",
            "config.ini에 적힌 AI 모델을 쓸 수 없습니다.",
            "config.ini의 [gemini] model 값이 맞는지 확인해 주세요.",
            detail=detail,
        )
    if reason == "too_large":
        return ConvertFailure(
            "ai",
            "글과 사진이 너무 커서 AI에 한 번에 보낼 수 없습니다.",
            "사진이 매우 많은 글입니다. 사진이 더 적은 글로 시도해 주세요.",
            detail=detail,
        )
    if reason in ("bad_response", "incomplete"):
        return ConvertFailure(
            "ai",
            "AI의 답을 쓸 수 없었습니다.",
            "답이 도중에 끊겼거나 약속한 형식이 아니었습니다. 다시 변환해 주세요. 계속되면 알려 주세요.",
            retry=True,
            detail=detail,
        )
    if reason in ("timeout", "network", "server"):
        return ConvertFailure(
            "ai",
            "AI가 응답하지 않았습니다.",
            "AI 서비스가 바쁘거나 연결이 불안정할 수 있습니다. 잠시 뒤에 다시 시도해 주세요.",
            retry=True,
            detail=detail,
        )
    if reason == "request":
        return ConvertFailure(
            "ai",
            "AI가 요청을 받아들이지 않았습니다.",
            "글이나 사진 때문에 거절됐을 수 있습니다. 다른 글로 시도해 주세요.",
            detail=detail,
        )
    return ConvertFailure(
        "ai",
        "AI 호출 중 알 수 없는 오류가 났습니다.",
        "잠시 뒤에 다시 시도해 주세요. 계속되면 알려 주세요.",
        retry=True,
        detail=detail,
    )


class LazyGemini:
    """처음 AI를 부를 때 키를 읽는다. 키가 없어도 프로그램은 뜨고, 변환할 때 어디에 넣는지 알려 준다."""

    def __init__(self, settings: Settings, env_path: Path = ENV_PATH) -> None:
        self._settings = settings
        self._env_path = env_path

    def extract(self, article, figures, image_dir):
        try:
            key = load_api_key(self._env_path)
        except MissingApiKey as error:
            raise AIError("no_key", str(error)) from None
        return GeminiExtractor(key, self._settings).extract(article, figures, image_dir)


class Pipeline:
    def __init__(
        self,
        store: Store,
        settings: Settings,
        extractor,
        client: httpx.Client | None = None,
        clock: Callable[[], str] = now_iso,
    ) -> None:
        self._store = store
        self._settings = settings
        self._extractor = extractor
        self._client = client
        self._clock = clock

    def lookup(self, text: str) -> Lookup:
        """넣은 글자가 블로그 글 주소인지 보고, 같은 글의 저장된 기록이 있으면 함께 돌려준다. AI는 부르지 않는다."""
        try:
            ref = parse_link(text)
        except InvalidLink:
            raise ConvertFailure(
                "invalid_link", "블로그 글 주소가 아닙니다.", '"https://"로 시작하는 글 주소를 붙여 넣어 주세요.'
            ) from None
        return Lookup(ref, self._find(ref))

    def _find(self, ref: PostRef) -> Record | None:
        try:
            return self._store.find(ref)
        except StoreError as error:
            raise ConvertFailure(
                "storage",
                "저장된 검수 내용을 읽지 못했습니다.",
                f"{error} 파일은 지우지 않았습니다.",
                detail=str(error),
            ) from None

    def convert(self, ref: PostRef, progress: Progress | None = None) -> Record:
        """글을 읽고 AI로 정리해 검수 중 기록으로 저장한다. 이미 기록이 있으면 새 내용으로 바꾼다(완성일·문서 폴더는 이어받는다)."""
        report = progress or (lambda step, note="": None)
        previous = self._find(ref)  # 읽을 수 없는 기록을 덮어쓰지 않도록 먼저 확인한다
        client = self._client or make_client(self._settings)
        try:
            return self._convert(ref, previous, report, client)
        finally:
            if client is not self._client:
                client.close()

    def _convert(self, ref: PostRef, previous: Record | None, report: Progress, client: httpx.Client) -> Record:
        report(1)
        try:
            page = fetch_page(ref.fetch_url, client)
            article = parse_article(page.html, ref, page.url)
        except BlockedError as blocked:
            raise ConvertFailure(
                "blocked",
                f"이 사이트({blocked.host})는 프로그램 접속을 막고 있어 읽을 수 없습니다.",
                "같은 전략을 소개한 다른 글을 찾아 주세요.",
            ) from None
        except LoginRequired:
            raise ConvertFailure(
                "login", "로그인해야 보이는 글입니다.", "지금은 로그인 없이 읽히는 글만 변환합니다."
            ) from None
        except FetchError as error:
            raise ConvertFailure("read", "글을 읽지 못했습니다.", str(error), retry=True) from None
        except Unreadable as error:
            raise ConvertFailure(
                "read",
                "글 본문을 찾지 못했습니다.",
                "글이 아닌 페이지이거나 블로그 구조가 바뀌었을 수 있습니다. 원래 글을 브라우저로 확인해 주세요.",
                detail=str(error),
            ) from None

        try:
            workspace = self._store.new_workspace(ref.slug)
        except OSError as error:
            raise _storage_failure(error) from None
        adopted = False
        try:
            count = sum(1 for block in article.blocks if block.kind == "figure")
            report(2, f"({count}장)" if count else "(사진 없음)")
            try:
                figures = download_images(
                    article,
                    workspace / "images",
                    client,
                    self._settings,
                    progress=lambda done, total: report(2, f"({done}/{total}장)"),
                )
            except TooManyImages as many:
                raise ConvertFailure(
                    "too_many_images",
                    f"사진이 너무 많습니다 ({many.count}장).",
                    f"한 번에 {many.limit}장까지 읽습니다. config.ini의 [images] max_images를 올리면 더 읽지만 AI 무료 한도를 빨리 씁니다.",
                ) from None

            report(3)
            try:
                result = self._extractor.extract(article, figures, workspace / "images")
            except AIError as error:
                raise _ai_failure(error) from None

            report(4)
            if not result.payload.has_strategy:
                raise ConvertFailure(
                    "no_strategy",
                    "이 글에서 백테스트할 투자 전략을 찾지 못했습니다.",
                    "투자 전략의 규칙(투자 대상, 사고파는 조건 등)이 담긴 글인지 확인해 주세요.",
                )
            strategies = build_strategies(result.payload, article, {f.figure_no for f in figures if f.file_name})
            if not strategies:  # 전략이 있다면서 내용이 하나도 없는 답은 '전략 없음'이 아니라 AI의 문제다(스펙 23)
                raise _ai_failure(AIError("bad_response", "전략이 있다고 했지만 채워진 내용이 없습니다"))

            record = Record(
                key=ref.key,
                kind=ref.kind,
                slug=ref.slug,
                source_url=ref.source_url,
                title=article.title,
                converted_at=self._clock(),
                model=result.model,
                author=article.author,
                published=article.published,
                truncated=article.truncated,
                completed_at=previous.completed_at if previous else None,
                doc_folder=previous.doc_folder if previous else None,
                blocks=article.blocks,
                figures=figures,
                strategies=strategies,
            )
            try:
                self._store.adopt_workspace(record)
            except OSError as error:
                raise _storage_failure(error) from None
            adopted = True
            return record
        finally:
            if not adopted:
                self._store.discard_workspace(ref.slug)

    def finish(self, record: Record) -> Path:
        """[MD 완성]. 문서와 사진을 저장하고 기록을 '완성'으로 바꾼다."""
        try:
            return write_document(self._store, record, self._clock())
        except (DocumentError, StoreError) as error:
            raise ConvertFailure("storage", "문서를 만들지 못했습니다.", str(error), detail=str(error)) from None

    def save(self, record: Record) -> None:
        """확인·수정·되돌리기를 누를 때마다 부른다."""
        try:
            self._store.save(record)
        except StoreError as error:
            raise ConvertFailure("storage", "검수 내용을 저장하지 못했습니다.", str(error), detail=str(error)) from None

    def document_path(self, record: Record) -> Path | None:
        """완성한 문서의 위치. 아직 완성하지 않았으면 None."""
        if not record.doc_folder:
            return None
        return self._store.root / record.doc_folder / DOC_NAME

    def image_dir(self, record: Record) -> Path:
        return self._store.image_dir(record.slug)

    def reopen(self, record: Record) -> None:
        """완성한 글을 다시 검수한다. 기존 문서는 다시 완성할 때까지 그대로 둔다."""
        previous = record.stage
        record.stage = "reviewing"
        try:
            self._store.save(record)
        except StoreError as error:
            record.stage = previous
            raise ConvertFailure("storage", "다시 검수로 열지 못했습니다.", str(error), detail=str(error)) from None


def _storage_failure(error: OSError) -> ConvertFailure:
    return ConvertFailure(
        "storage",
        "검수 내용을 저장하지 못했습니다.",
        f"output 폴더에 쓸 수 있는지 확인해 주세요. ({type(error).__name__})",
        detail=str(error),
    )

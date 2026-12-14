@AGENTS.md

# 지침 우선순위

상위 폴더(`Dev/CLAUDE.md`)의 사장 지침과 이 저장소의 템플릿 절차(`.claude/skills/`)가 어긋나면 아래를 따른다. 스킬 본문이 다르게 말해도 이 파일이 우선한다.

## 안전 규칙: 사장 지침을 따른다

- push, PR 생성, 병합, 브랜치·워크트리 삭제는 매번 사장 허락을 받는다. `implement`는 PR 단계 전에 멈추고 묻는다. `babysit-pr`의 push, `merge` 뒤 `clean-branches`의 삭제, `self-ship` 실행 중에도 같다.
- 코드 리뷰(`/code-review`)는 커밋 전에 한다. 기본 `high`, 수치·계약·돈 규칙은 `xhigh`. `implement`의 "마지막에 `medium`으로 한 번"보다 이 규칙이 우선한다.

## 만드는 방식: 템플릿을 따른다

- 웹 앱(Next.js, Bun, shadcn/ui)으로 만든다. 사장 지침의 Python·`tools/`·`workflows/` 기본값은 쓰지 않는다.
- 설계 문서는 `설계서.md` 대신 `PRODUCT.md`와 `docs/specs/<slug>/spec.md`를 쓴다. 사장이 승인하기 전에는 구현하지 않는다.

## 말투

- 코드를 모르는 사장에게 설명하듯 쉬운 말로 쓴다. 출력 스타일의 "개발자 동료" 독자 설정보다 우선한다.
- 커밋 메시지와 PR 문안은 한글로 쓴다.

# 자동 안전장치

- 코드 파일을 고치면 `.claude/hooks/run-tests.mjs`가 전체 테스트를 돌린다. 부품이 없는 폴더(새 워크트리 등)에서는 `bun install`부터 한다.
- 타입 검사(`bun run typecheck`)는 훅이 돌리지 않는다. 새로 받은 폴더에서는 `bunx next typegen`을 먼저 실행해야 통과한다.

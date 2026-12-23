@AGENTS.md

# 지침 우선순위

상위 폴더(`Dev/CLAUDE.md`)의 사장 지침과 이 저장소의 템플릿 절차(`.claude/skills/`)가 어긋나면 아래를 따른다. 스킬 본문이 다르게 말해도 이 파일이 우선한다.

## 안전 규칙: 사장 지침을 따른다

- push, PR 생성, 병합, 브랜치·워크트리 삭제는 매번 사장 허락을 받는다. `implement`는 PR 단계 전에 멈추고 묻는다. `babysit-pr`의 push, `merge` 뒤 `clean-branches`의 삭제, `self-ship` 실행 중에도 같다.
- 코드 리뷰(`/code-review`)는 커밋 전에 한다. 기본 `high`, 수치·계약·돈 규칙은 `xhigh`. `implement`의 "마지막에 `medium`으로 한 번"보다 이 규칙이 우선한다.

## 만드는 방식: 내 PC에서 도는 Python 데스크톱 프로그램 (PySide6)

- 내 PC에서 실행하는 PySide6 데스크톱 창 프로그램으로 만든다. 웹 앱, 로컬 웹 화면, 인터넷 배포는 만들지 않는다. 회사 보안이 막을 수 있어서다. 이유와 재검토 조건은 `docs/decisions/python-desktop-runtime.md`에 있다.
- 화면 코드는 `gui/`, 계산·파일 처리 같은 실제 일은 `tools/`에 둔다. 화면은 `tools/`를 불러 쓰기만 하고, 로직은 창 없이 테스트한다. 파일로 남길 결과는 `output/`에, 알림은 Discord로 보낸다.
- 폴더 구조와 환경은 사장 지침 §7·§8 기본값을 따른다: `gui/`, `tools/`, `tests/`, `config.ini`, `output/`, `logs/`, `.tmp/`, Python 3.12 + uv, 예약 실행은 Windows 작업 스케줄러. `workflows/`는 반복 운영 업무가 생길 때만 만든다.
- 설계 문서는 `설계서.md` 대신 `PRODUCT.md`와 `docs/specs/<slug>/spec.md`를 쓴다. 사장이 승인하기 전에는 구현하지 않는다.
- 화면은 `AGENTS.md`의 "화면 검토" 3단계를 거친다. 사장이 3단계에서 승인하기 전에는 화면 작업을 완료로 보고하지 않는다.

## 말투

- 코드를 모르는 사장에게 설명하듯 쉬운 말로 쓴다. 출력 스타일의 "개발자 동료" 독자 설정보다 우선한다.
- 커밋 메시지와 PR 문안은 한글로 쓴다.

# 자동 안전장치

- `.py`·`pyproject.toml`·`uv.lock`·`config.ini`·`tests/` 아래 파일을 고치면 `.claude/hooks/run_tests.py`가 `uv run pytest`로 전체 테스트를 돌린다. 실패하거나 못 돌리면 막힌다.
- 가상환경은 `C:\Users\justs\.venvs\<원본 폴더 이름>`에 둔다. 워크트리는 `<원본 폴더 이름>__<워크트리 폴더 이름>`으로 따로 둔다. 훅은 알아서 지정한다.
- 직접 `uv` 명령을 칠 때는 변수를 **같은 명령 줄에서** 지정한다. 셸 호출끼리는 변수가 이어지지 않아서, 빠뜨리면 uv가 프로젝트 폴더 안에 `.venv`를 만든다.
  - PowerShell: `$env:UV_PROJECT_ENVIRONMENT="$HOME\.venvs\<원본 폴더 이름>"; uv run pytest`
  - Bash: `UV_PROJECT_ENVIRONMENT="$HOME/.venvs/<원본 폴더 이름>" uv run pytest`
- 실행·검증 명령:
  - 부품 설치: `uv sync`
  - 전체 테스트: `uv run pytest` / 한 파일만: `uv run pytest tests/test_x.py`
  - 린트·서식: `uv run ruff check`, `uv run ruff format --check`. 훅은 린트를 돌리지 않으니 커밋 전에 직접 돌린다.
  - 프로그램 실행: `uv run python -m gui`
  - 화면 사진: `uv run python -m tools.snapshot` (전부) / `uv run python -m tools.snapshot convert-invalid` (일부). `.tmp/screens/`에 기본 크기와 최소 크기로 저장된다. 찍을 화면 상태 목록은 `gui/screens.py`.

# 주의점

- 테스트는 창을 띄우지 않는 offscreen 모드로 돈다(`tests/conftest.py`). 이 모드는 글자를 네모(□)로 그리므로 화면 모양은 반드시 `tools.snapshot` 사진으로 본다.
- 테스트에서 한글을 `qtbot.keyClicks`로 치지 않는다. Windows에서 Qt가 강제 종료된다. `setText`로 넣고 클릭·Enter만 흉내 낸다.

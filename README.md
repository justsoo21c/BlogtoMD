# Claude Code Playbook Template (Python 데스크톱판)

내 PC에서 실행하는 PySide6 데스크톱 프로그램을 Claude Code와 함께 만드는 템플릿입니다. 웹 앱이나 인터넷 배포는 하지 않습니다. 회사 보안에 막힐 수 있어서이며, 자세한 이유는 [docs/decisions/python-desktop-runtime.md](docs/decisions/python-desktop-runtime.md)에 있습니다.

## 프로그램 실행 (BlogtoMD.bat)

블로그 글 링크를 넣으면 전략 문서(MD)로 바꿔 주는 프로그램입니다. 명령어를 칠 필요 없이 파일 하나를 더블클릭하면 됩니다.

**처음 한 번만 준비합니다.**

1. **uv 설치**: [uv 설치 안내](https://docs.astral.sh/uv/)의 Windows 명령을 한 번 실행합니다. 이미 설치했다면 건너뜁니다.
2. **Gemini API 키 넣기**: [Google AI Studio](https://aistudio.google.com/apikey)에서 무료 키를 만듭니다(결제 수단은 연결하지 않습니다). 이 폴더의 `.env.example`을 복사해 이름을 `.env`로 바꾸고, `GEMINI_API_KEY=` 뒤에 키를 붙여 넣습니다. `.env`는 git에 올라가지 않습니다. 키를 채팅이나 문서에 적지 마세요.

**실행합니다.**

1. 이 폴더의 `BlogtoMD.bat`을 더블클릭합니다. 검은 창이 먼저 뜨고 잠시 뒤 프로그램 창이 열립니다. 첫 실행은 부품 설치 때문에 몇 분 걸릴 수 있고, 인터넷이 연결되어 있어야 합니다.
2. 링크 칸에 블로그 글 주소를 붙여 넣고 [변환]을 누릅니다.
3. 원문 옆에서 "확인할 인자"를 모두 처리하면 [MD 완성]이 켜집니다. 문서와 사진은 `output/` 폴더에 저장됩니다.

검은 창은 프로그램이 켜져 있는 동안 열려 있어야 하고, 프로그램 창을 닫으면 같이 닫힙니다. 프로그램이 오류로 끝나면 검은 창에 이유가 남고, 자세한 기록은 `logs/blogtomd.log`에 있습니다. 자주 쓰려면 `BlogtoMD.bat`을 우클릭해 [바로 가기 만들기]로 바탕화면에 두세요.

## 기술 스택

Python 3.12 · uv · PySide6(Qt) · pytest + pytest-qt · ruff

## 시작하기

[uv](https://docs.astral.sh/uv/)가 설치되어 있어야 합니다. 가상환경은 OneDrive 파일 잠김을 피해 프로젝트 밖(`~/.venvs/<폴더 이름>`)에 둡니다. 워크트리는 `~/.venvs/<원본 폴더 이름>__<워크트리 폴더 이름>`을 따로 씁니다.

```powershell
$env:UV_PROJECT_ENVIRONMENT = "$HOME\.venvs\<폴더 이름>"
$env:PYTHONUTF8 = "1"
uv sync
uv run pytest
uv run python -m gui   # 견본 창 실행
```

## 명령

| 명령어 | 설명 |
| --- | --- |
| `uv sync` | 부품(의존성) 설치 |
| `uv run pytest` | 전체 테스트 |
| `uv run pytest tests/test_x.py` | 테스트 한 파일만 |
| `uv run ruff check` | 린트 |
| `uv run ruff format` | 서식 자동 정리 |
| `uv run python -m gui` | 프로그램 실행 |
| `uv run python -m tools.snapshot` | 화면 사진 찍기 (`.tmp/screens/`에 기본·최소 크기로 저장) |

## 폴더

| 폴더·파일 | 내용 |
| --- | --- |
| `gui/` | 화면 코드. `screens.py`는 사진 찍을 화면 상태 목록 |
| `tools/` | 실제 일을 하는 코드와 화면 사진 도구 |
| `tests/` | 자동 테스트 |
| `config.ini` | 사장이 바꿀 수 있는 값 |
| `output/` | 결과 파일 (git에 올리지 않음) |
| `logs/` | 실행 기록 (git에 올리지 않음) |
| `.tmp/` | 임시 작업 공간 (git에 올리지 않음) |
| `PRODUCT.md`, `docs/specs/<slug>/spec.md` | 설계 문서 |

## 자동 안전장치

- Claude가 `.py`·`pyproject.toml`·`uv.lock`·`config.ini`·`tests/` 아래 파일을 고치면 `.claude/hooks/run_tests.py`가 전체 테스트를 돌립니다. 실패하면 Claude에게 오류가 돌아가고, 고치기 전에는 다음 작업으로 넘어가지 않습니다. 이 훅의 동작은 `tests/test_run_tests_hook.py`가 검사합니다.
- `.env`·`credentials.json`·`token.json` 읽기와 되돌릴 수 없는 git 명령은 `.claude/settings.json`에서 막습니다. push·PR·브랜치 삭제는 매번 확인을 받습니다.

## 화면 검토

화면은 세 번 검토합니다. 자세한 절차는 [AGENTS.md](AGENTS.md)에 있습니다.

1. **만들기 전**: 가짜 데이터로 채운 화면 시안(HTML)을 브라우저로 보고 승인합니다.
2. **만드는 중**: Claude가 화면 사진을 찍어 글자 잘림·겹침·깨짐을 직접 확인합니다.
3. **끝내기 전**: 사장이 프로그램을 직접 써 보고 승인합니다.

## Claude Code 워크플로우

```mermaid
flowchart LR
    DP["define-product"] --> PRODUCT[/"PRODUCT.md"/]
    PRODUCT --> SI["shape-idea"]
    SI --> SPEC[/"docs/specs/&lt;slug&gt;/spec.md"/]
    SPEC --> IMP["implement"]
    IMP --> PR["pr"]
    FU[/"docs/follow-ups/*.md"/] --> RF["resolve-follow-ups"]
    RF --> PR
```

파이프라인 밖에서는 `project-knowledge`, `maintain-project-context`, `add-stack-context`, `build-prototype`, `explain-visually`, `tdd`, `llm-evals`가 각자의 조건에 따라 켜집니다. `project-knowledge`는 `GLOSSARY.md`, `docs/decisions/`, `docs/follow-ups/`에 다음 작업에서도 재사용할 지식과 후속 항목을 남깁니다. Git 작업은 `commit`, `pull`, `push`, `pr`, `merge`, `clean-branches`가 해당 요청에 맞춰 처리합니다.

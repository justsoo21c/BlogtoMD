@echo off
rem BlogtoMD 실행 파일. 더블클릭하면 프로그램 창이 열립니다.
chcp 65001 >nul
setlocal
cd /d "%~dp0"

rem 폴더 이름으로 가상환경 위치를 정합니다(OneDrive 파일 잠김을 피해 프로젝트 밖에 둡니다).
for %%I in ("%~dp0.") do set "PROJECT_NAME=%%~nxI"
set "UV_PROJECT_ENVIRONMENT=%USERPROFILE%\.venvs\%PROJECT_NAME%"
set "PYTHONUTF8=1"

where uv >nul 2>nul
if errorlevel 1 (
    echo [BlogtoMD] uv가 설치되어 있지 않아 실행할 수 없습니다.
    echo   설치 방법: https://docs.astral.sh/uv/ 에서 Windows 설치 명령을 한 번 실행한 뒤, 이 파일을 다시 열어 주세요.
    echo.
    pause
    exit /b 1
)

if not exist ".env" (
    echo [BlogtoMD] 안내: .env 파일이 없습니다. 창은 열리지만 변환하려면 Gemini API 키가 필요합니다.
    echo   .env.example을 복사해 .env로 이름을 바꾸고 GEMINI_API_KEY= 뒤에 키를 넣어 주세요. ^(README.md 참고^)
    echo.
)

echo [BlogtoMD] 프로그램을 시작합니다. 처음에는 부품 설치로 몇 분 걸릴 수 있습니다.
uv run python -m gui
if errorlevel 1 (
    echo.
    echo [BlogtoMD] 프로그램이 오류로 끝났습니다. 위 내용이나 logs\blogtomd.log를 확인해 주세요.
    pause
    exit /b 1
)
endlocal

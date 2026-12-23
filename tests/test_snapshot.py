"""tools/snapshot.py 검사. 실제 프로그램처럼 별도 프로세스로 돌린다."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from PySide6.QtCore import QSize
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

from gui.screens import SCREENS
from tools.snapshot import file_name, measure, sizes_to_capture

ROOT = Path(__file__).resolve().parents[1]


def run_snapshot(*args: str) -> subprocess.CompletedProcess[str]:
    # conftest가 켠 QT_QPA_PLATFORM=offscreen을 그대로 물려준다. 도구가 이 설정을 이기는지도 함께 본다.
    env = {**os.environ, "PYTHONUTF8": "1"}
    return subprocess.run(
        [sys.executable, "-m", "tools.snapshot", *args],
        cwd=ROOT,
        env=env,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )


def test_default_and_minimum_sizes():
    assert [label for label, _ in sizes_to_capture(QSize(520, 300), QSize(360, 200))] == ["default", "min"]


@pytest.mark.parametrize("minimum", [QSize(0, 0), QSize(520, 300)])
def test_skips_minimum_when_unset_or_same(minimum):
    assert [label for label, _ in sizes_to_capture(QSize(520, 300), minimum)] == ["default"]


def test_measures_real_size_of_unsized_screen(qtbot):
    """크기를 정하지 않은 화면도 Qt 임시 크기(640x480)가 아니라 실제로 열릴 크기로 잰다."""
    widget = QWidget()
    qtbot.addWidget(widget)
    layout = QVBoxLayout(widget)
    layout.addWidget(QLabel("짧은 안내문"))
    layout.addWidget(QPushButton("확인"))
    default, minimum = measure(widget)
    assert default != QSize(640, 480)
    assert default == widget.sizeHint().expandedTo(widget.minimumSizeHint())
    assert minimum.width() > 0 and minimum.height() > 0


def test_file_name_marks_display_scaling():
    assert file_name("main", "default", QSize(520, 300), 1.0) == "main@default-520x300.png"
    assert file_name("main", "default", QSize(520, 300), 1.5) == "main@default-520x300@1.5x.png"


@pytest.mark.skipif(sys.platform != "win32", reason="화면 사진은 Windows 화면 모드로 찍는다")
def test_removes_stale_pictures_of_captured_screens_only(tmp_path):
    stale = tmp_path / "convert-invalid@default-1x1.png"
    other = tmp_path / "convert-empty@default-1x1.png"
    stale.write_bytes(b"old")
    other.write_bytes(b"old")
    result = run_snapshot("convert-invalid", "--out", str(tmp_path))
    assert result.returncode == 0, result.stderr
    assert not stale.exists()
    assert other.exists()


@pytest.mark.skipif(sys.platform != "win32", reason="화면 사진은 Windows 화면 모드로 찍는다")
def test_saves_every_screen_at_both_sizes(tmp_path):
    result = run_snapshot("--out", str(tmp_path))
    assert result.returncode == 0, result.stderr
    files = sorted(path.name for path in tmp_path.glob("*.png"))
    for name in SCREENS:
        assert any(file.startswith(f"{name}@default-") for file in files)
    # 작은 창 크기를 따로 정하지 않은 상자(확인창)를 뺀 화면은 최소 크기도 찍힌다
    windows = [name for name in SCREENS if name != "convert-reconvert-confirm"]
    for name in windows:
        assert any(file.startswith(f"{name}@min-") for file in files)
    image = QImage(str(tmp_path / files[0]))
    assert not image.isNull()
    assert image.width() >= 360 and image.height() >= 200


@pytest.mark.skipif(sys.platform != "win32", reason="화면 사진은 Windows 화면 모드로 찍는다")
def test_saves_only_requested_screen(tmp_path):
    result = run_snapshot("convert-invalid", "--out", str(tmp_path))
    assert result.returncode == 0, result.stderr
    assert {path.name.split("@")[0] for path in tmp_path.glob("*.png")} == {"convert-invalid"}


def test_unknown_screen_fails_without_files(tmp_path):
    result = run_snapshot("no-such-screen", "--out", str(tmp_path))
    assert result.returncode == 2
    assert "no-such-screen" in result.stderr
    assert not list(tmp_path.glob("*.png"))

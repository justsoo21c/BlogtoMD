"""창 전체 모양. Qt 기본(Windows) 위젯에 안내 상자 색만 더한다. 시안(prototype.html)의 색을 그대로 쓴다."""

STYLE = """
QFrame#notice { border: 1px solid; border-radius: 3px; }
QFrame#notice QLabel { background: transparent; }
QFrame#notice[kind="error"] { background: #fbeaea; border-color: #e7b9b5; }
QFrame#notice[kind="error"] QLabel { color: #b3261e; }
QFrame#notice[kind="warn"] { background: #fff4d6; border-color: #ecd28a; }
QFrame#notice[kind="warn"] QLabel { color: #8a5a00; }
QFrame#notice[kind="info"] { background: #e8f1fb; border-color: #b5d0ee; }
QFrame#notice[kind="info"] QLabel { color: #0b3e6f; }
QFrame#notice[kind="ok"] { background: #e7f4ea; border-color: #a8d5b3; }
QFrame#notice[kind="ok"] QLabel { color: #14532d; }
QLabel[role="hint"] { color: #6b6b6b; }
QLabel[role="done"] { color: #1e7b34; }
QLabel[role="count"] { font-weight: bold; }
QLabel[role="count"][zero="true"] { color: #1e7b34; }
QLabel[role="path"] { color: #6b6b6b; font-family: Consolas; }
QLabel[role="title"] { font-weight: bold; font-size: 14px; }
QLabel[role="mark-done"] { color: #1e7b34; }
QLabel[role="mark-now"] { color: #0067c0; }
QLabel[role="mark-todo"] { color: #6b6b6b; }
QFrame#rfoot { background: #f7f7f7; border-top: 1px solid #dadada; }
QFrame#topbar { border-bottom: 1px solid #dadada; }
QFrame#rhead { border-bottom: 1px solid #dadada; }
QFrame#rbar { background: #fafafa; border-bottom: 1px solid #e3e3e3; }
QTableWidget { background: #ffffff; }
QTableWidget::item { padding: 2px 4px; }
QTableWidget::item:selected { background: #cce4f7; color: #1f1f1f; }
QTextBrowser { background: #ffffff; border: none; }
QPushButton[primary="true"] { background: #0067c0; border: 1px solid #0067c0; color: #ffffff; padding: 4px 12px; border-radius: 3px; }
QPushButton[primary="true"]:hover { background: #005a9e; }
QPushButton[primary="true"]:disabled { background: #f3f3f3; border: 1px solid #d0d0d0; color: #a0a0a0; }
"""

STATUS_COLOR = {
    "sure": "#1e7b34",
    "picture": "#8a5a00",
    "ambiguous": "#8a5a00",
    "check": "#b3261e",
    "absent": "#6b6b6b",
    "confirmed": "#1e7b34",
    "edited": "#1e7b34",
    "filled": "#1e7b34",
}

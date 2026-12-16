"""테스트 공통 설정.

동작 테스트는 창을 화면에 띄우지 않는 offscreen 모드로 돌린다. 자동 테스트 중에 창이 튀어나오지 않고 빠르다.
offscreen 모드는 글자를 네모(□)로 그리므로 화면 모양 확인에는 쓰지 않는다. 그건 tools/snapshot.py가 맡는다.
"""

import os

# PC에 다른 값이 설정돼 있어도 덮어쓴다. 그대로 두면 자동 테스트 중에 진짜 창이 튀어나온다.
os.environ["QT_QPA_PLATFORM"] = "offscreen"

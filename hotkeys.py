import threading
import time
from typing import Any, Dict, Optional

from input_control import keyboard_module


def s_key_listener(
    session_ref: Dict[str, Any],
    session_lock: threading.Lock,
    shutdown_event: threading.Event,
):
    """全程只註冊「一次」's' 熱鍵監聽，透過共用的 session_ref 判斷目前是要
    開始還是停止。

    修正原因：舊版每首歌都會建立一個新的 start_stop_listener 執行緒去呼叫
    keyboard.wait("s")。如果一首歌播放到「自然結束」（沒有人按第二次 's'
    手動停止），那個執行緒不會結束，會繼續卡在 keyboard.wait("s") 等待「第二
    次」按鍵；接著下一首歌又會再建立一個全新的監聽執行緒，於是同時有兩個執行緒
    在等待 's'。使用者按下 's' 時，這次按鍵有時會被「上一首歌」殘留的舊執行緒
    當成第二次按鍵吃掉（印出「停止播放」但操作的是舊的、已經沒人在用的
    start_event/stop_event），導致新的一首歌的監聽執行緒完全沒收到這次按鍵，
    使得 main() 卡在等待 start_event/stop_event 的迴圈裡出不來。

    改成全程只有一個執行緒呼叫 keyboard.wait("s")，每首歌只是更新
    session_ref 內的 start_event/stop_event/started，就不會有多個執行緒互搶
    同一個按鍵事件的問題。
    """
    if keyboard_module is None:
        # print("警告: 某python套件不可用 請檢察")
        return

    while not shutdown_event.is_set():
        try:
            keyboard_module.wait("s")
        except Exception:
            return

        if shutdown_event.is_set():
            return

        with session_lock:
            start_event = session_ref.get("start_event")
            stop_event = session_ref.get("stop_event")
            started = session_ref.get("started", False)

            if start_event is None:
                # 目前不是「等待 's' 開始」的階段（例如還在選歌/下載/選難度），
                # 忽略這次按鍵，避免誤觸發。
                continue

            if not started:
                session_ref["started"] = True
                start_event.set()
                print("偵測到 s → 開始自動演奏。")
            else:
                if stop_event is not None:
                    stop_event.set()
                print("偵測到第二次 's' → 停止自動演奏並回到選歌。")
                session_ref["start_event"] = None
                session_ref["stop_event"] = None
                session_ref["started"] = False


def esc_shutdown_listener(shutdown_event: threading.Event, current_stop_event_ref: Dict[str, Optional[threading.Event]]):
    """全程監聽 Esc；0.3 秒內雙擊即結束整個程式。"""
    if keyboard_module is None:
        # print("警告：keyboard 模組不可用，雙擊 Esc 關閉功能不可用。")
        return

    last_esc = 0.0
    while not shutdown_event.is_set():
        try:
            keyboard_module.wait("esc")
        except Exception:
            return

        now = time.monotonic()
        if now - last_esc <= 0.3:
            print("⛔ 偵測到 0.3 秒內雙擊 Esc → 停止整個程式。")
            shutdown_event.set()
            current_stop_event = current_stop_event_ref.get("event")
            if current_stop_event is not None:
                current_stop_event.set()
            return
        last_esc = now

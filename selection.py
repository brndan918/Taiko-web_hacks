import threading
import time
from typing import Any, Dict, List, Optional

import pyperclip

from input_control import (
    IS_WINDOWS,
    is_c_key_down,
    is_middle_button_down,
    is_r_key_down,
    press_ctrl_c,
    press_enter,
    press_escape,
    read_clipboard_text,
)
from parse_json import find_song_by_clipboard
from ui import open_tja_file_dialog, show_song_selected_feedback


def wait_for_song_selection(
    songs: List[Dict[str, Any]],
    shutdown_event: threading.Event,
    last_played_song: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    """等待中鍵、C 鍵或 R 鍵；事件只在目前不演奏時處理。
    - 中鍵：模擬 Ctrl+C 讀取遊戲內目前選取的歌曲，並比對線上歌曲清單。
    - C 鍵：開啟檔案總管，選擇本機 TJA 檔案直接使用（不經過線上比對/下載）。
    - R 鍵：直接載入上一次演奏的譜面（沒有上一次則忽略）。
    回傳的 song dict 若含有 "_local_tja_bytes"，代表是本機檔案，呼叫端應直接使用該
    bytes 作為 TJA 內容，不需再呼叫 download_tja_to_memory()。
    """
    if not IS_WINDOWS:
        print("⚠️ 目前的中鍵選歌流程使用 Windows GetAsyncKeyState；非 Windows 無法啟用。")
        return None

    print("🖱️ 等待中鍵選歌，或按 C 鍵載入本機 TJA 檔案，按 R 鍵重新載入上一首...")
    previous_middle = False
    previous_c = False
    previous_r = False

    while not shutdown_event.is_set():
        pressed = is_middle_button_down()
        c_pressed = is_c_key_down()
        r_pressed = is_r_key_down()

        if r_pressed and not previous_r:
            if last_played_song is None:
                print("⌨️ 偵測到 R 鍵，但目前沒有上一次演奏的譜面，忽略。")
            else:
                print(f"⌨️ 偵測到 R 鍵 → 重新載入上一次的譜面：{last_played_song.get('title')}")
                show_song_selected_feedback(last_played_song)
                return last_played_song

        elif c_pressed and not previous_c:
            print("⌨️ 偵測到 C 鍵 → 開啟檔案總管，選擇本機 TJA 檔案...")
            local_result = open_tja_file_dialog()

            if local_result is not None:
                filename, data = local_result
                song = {
                    "id": None,
                    "title": filename,
                    "title_en": filename,
                    "url": None,
                    "courses": {},
                    "_local_tja_bytes": data,
                }
                show_song_selected_feedback(song)
                return song

        elif pressed and not previous_middle:
            print("🖱️ 偵測到中鍵 → 讀取目前選取歌曲...")
            try:
                press_ctrl_c()
            except Exception as exc:
                print(f"⚠️ 模擬 Ctrl+C 失敗：{exc}")
                previous_middle = pressed
                previous_c = c_pressed
                previous_r = r_pressed
                time.sleep(0.08)
                continue

            time.sleep(0.06)
            clipboard_text = read_clipboard_text()
            song = find_song_by_clipboard(songs, clipboard_text)

            pyperclip.copy("目前無選取任何歌曲")

            if song is None:
                print(f"❌ JSON 中找不到歌曲：{clipboard_text!r}")
            else:
                song_id = str(song.get("id") or "")
                print(
                    f"✅ 找到歌曲：{song.get('title') or song.get('title_en')} "
                    f"(id={song_id[:5]}...)"
                )

                show_song_selected_feedback(song)
                try:
                    # 成功命中後再送 UI 控制鍵，避免沒找到歌曲時誤切換介面。
                    press_escape()
                    time.sleep(0.03)
                    press_enter()
                except Exception as exc:
                    print(f"⚠️ Esc / Enter 模擬失敗：{exc}")
                return song

        previous_middle = pressed
        previous_c = c_pressed
        previous_r = r_pressed
        time.sleep(0.02)

    return None

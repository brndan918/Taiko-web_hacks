import threading
import time
from typing import Any, Dict, Optional

import requests

from config import DRY_RUN, LEAD_MS
from downloader import download_tja_to_memory
from hotkeys import esc_shutdown_listener, s_key_listener
from input_control import IS_WINDOWS, keyboard_module
from parse_json import fetch_song_list
from parse_tja import detect_tja_courses, parse_tja
from player import adjust_tempo_ms, augment_events_with_auto_hits, play_events
from selection import wait_for_song_selection
from ui import select_course_ui


# ---------- 主流程 ----------
def main():
    if not IS_WINDOWS:
        print("此版本的中鍵選歌 / SendInput 流程需要 Windows。")
        return

    try:
        songs = fetch_song_list()
    except requests.RequestException as exc:
        print(f"❌ 歌曲列表取得失敗：{exc}")
        return
    except Exception as exc:
        print(f"❌ 歌曲列表整理失敗：{exc}")
        return

    if not songs:
        print("❌ 歌曲列表為空，程式結束。")
        return

    shutdown_event = threading.Event()
    current_stop_event_ref: Dict[str, Optional[threading.Event]] = {"event": None}

    # 's' 開始/停止改成全程只用「一個」監聽執行緒 + 共用 session_ref，
    # 避免每首歌重建監聽執行緒導致殘留執行緒互搶按鍵事件（見 s_key_listener 說明）。
    session_lock = threading.Lock()
    session_ref: Dict[str, Any] = {
        "start_event": None,
        "stop_event": None,
        "started": False,
    }

    esc_thread = threading.Thread(
        target=esc_shutdown_listener,
        args=(shutdown_event, current_stop_event_ref),
        daemon=True,
    )
    esc_thread.start()

    s_listener_thread = threading.Thread(
        target=s_key_listener,
        args=(session_ref, session_lock, shutdown_event),
        daemon=True,
    )
    s_listener_thread.start()

    hotkey_refs = []
    if keyboard_module is not None:
        try:
            hotkey_refs.append(keyboard_module.add_hotkey("x", lambda: adjust_tempo_ms(-7.5)))
            hotkey_refs.append(keyboard_module.add_hotkey("z", lambda: adjust_tempo_ms(+7.5)))
        except Exception as exc:
            print("註冊 z/x hotkey 失敗（可能權限問題）。熱鍵功能不可用。", exc)

    # 記住上一次實際開始演奏的歌曲，供選歌階段按 R 直接載入
    last_played_song: Optional[Dict[str, Any]] = None

    try:
        while not shutdown_event.is_set():
            # 1. 等待中鍵或 C 鍵，這個階段才允許選歌。
            song = wait_for_song_selection(songs, shutdown_event, last_played_song)
            if shutdown_event.is_set():
                break
            if song is None:
                time.sleep(0.05)
                continue

            # 2. 若是本機 TJA（按 C 選取），直接使用記憶體 bytes；
            #    否則沿用原本流程：先確認 URL 再真正下載。
            local_tja_bytes = song.get("_local_tja_bytes")
            if local_tja_bytes is not None:
                print(f"📄 使用本機 TJA 檔案：{song.get('title')}")
                tja_data = local_tja_bytes
            else:
                tja_url = song["url"]
                tja_data = download_tja_to_memory(tja_url)
                if tja_data is None:
                    print("回到中鍵選歌。")
                    continue

            # 3. 下載完成後才讀取實際 TJA 難度，UI 只提供存在的難度。
            available_courses = detect_tja_courses(tja_data)
            if not available_courses:
                print("❌ TJA 沒有可用 COURSE；回到中鍵選歌。")
                continue
            print(f"🎵 可用難度：{', '.join(available_courses)}")

            selected_course = select_course_ui(song, available_courses)
            if shutdown_event.is_set():
                break
            if not selected_course:
                print("未選擇難度，回到中鍵選歌。")
                continue

            # 4. 直接用記憶體中的 bytes 解析，不寫入磁碟。
            print(f"🎯 已選擇難度：{selected_course}")
            print("解析 TJA 檔案中...")
            parsed = parse_tja(tja_data, desired_course=selected_course)
            events = parsed["events"]
            balloons_param = parsed.get("balloons", [])
            print(
                "✅ 解析完成。"
            )

            if len(events) == 0:
                print("沒有可播放的事件。回到中鍵選歌。")
                continue

            # 記錄為上一次演奏的歌曲（本機 TJA 會連同 bytes 一起保留）
            last_played_song = song

            augmented_events, balloon_hits_template, balloon_mapping, balloon_expected = augment_events_with_auto_hits(
                events,
                balloons_param,
            )
            _ = balloon_hits_template

            # print("前 10 個事件樣本 (相對於歌曲開始，含 OFFSET)：")
            # for i, (t, payload) in enumerate(augmented_events[:10]):
            #     if isinstance(payload, str):
            #         print(f"  [{i}] +{t * 1000.0:.3f} ms -> note '{payload}'")
            #     elif payload.get("type") == "auto_hit":
            #         print(
            #             f"  [{i}] +{t * 1000.0:.3f} ms -> AUTO_HIT from "
            #             f"'{payload['origin']}' balloon_idx={payload['balloon_idx']}"
            #         )
            #     else:
            #         print(f"  [{i}] +{t * 1000.0:.3f} ms -> payload {payload}")

            # if balloon_mapping:
            #     print("氣球設定 mapping (index -> 原譜面數)：")
            #     for bi, val in sorted(balloon_mapping.items()):
            #         expected = balloon_expected.get(bi, None)
            #         print(f"  #{bi}: raw={val} -> expected_after_adjust={expected}")

            # 5. 選好難度後，才開啟本首的 S 開始/停止流程。
            # 不再每首歌都建立新的監聽執行緒；改成更新共用的 session_ref，
            # 讓全程只存在一個的 s_key_listener 執行緒去判斷這是開始還是停止。
            start_event = threading.Event()
            stop_event = threading.Event()
            current_stop_event_ref["event"] = stop_event

            with session_lock:
                session_ref["start_event"] = start_event
                session_ref["stop_event"] = stop_event
                session_ref["started"] = False

            print("說明： 抓準時機按下 s 開始演奏，再按一次停止演奏並回到選歌。")
            print("進階： 按下 z 或 x 來對準節奏。")
            print("等待 's' 開始...")

            try:
                while not (start_event.is_set() or stop_event.is_set() or shutdown_event.is_set()):
                    time.sleep(0.05)
            except KeyboardInterrupt:
                shutdown_event.set()
                break

            if shutdown_event.is_set():
                break
            if stop_event.is_set() and not start_event.is_set():
                current_stop_event_ref["event"] = None
                with session_lock:
                    session_ref["start_event"] = None
                    session_ref["stop_event"] = None
                    session_ref["started"] = False
                continue

            lead_ms = LEAD_MS
            if lead_ms is None:
                lead_ms = 1500.0

            # print(
            #     f"將在按下 's' 的時刻開始（LEAD_MS={lead_ms} ms 表示的語意已如說明）。"
            #     f" DRY_RUN={DRY_RUN}"
            # )

            play_events(
                augmented_events,
                dry_run=DRY_RUN,
                lead_ms=lead_ms,
                stop_event=stop_event,
                shutdown_event=shutdown_event,
                alternate_hands=True,
                start_with="right",
            )

            current_stop_event_ref["event"] = None
            with session_lock:
                session_ref["start_event"] = None
                session_ref["stop_event"] = None
                session_ref["started"] = False

            if shutdown_event.is_set():
                break

            print("✅ 播放結束或已被停止。重新允許中鍵選歌。")
            time.sleep(0.1)

    except KeyboardInterrupt:
        print("使用者中斷，退出。")
        shutdown_event.set()
    finally:
        current_stop_event = current_stop_event_ref.get("event")
        if current_stop_event is not None:
            current_stop_event.set()

        if keyboard_module is not None:
            try:
                keyboard_module.remove_all_hotkeys()
            except Exception:
                pass

        print("程式結束。")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("發生例外：", exc)
        raise

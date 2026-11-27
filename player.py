import threading
import time
from typing import Any, Dict, List, Tuple

from config import (
    AUTO_HIT_DEFAULT_DUR_S,
    AUTO_HIT_HZ,
    BALLOON_HIT_ADJUST,
    KEY_DON,
    KEY_DON_LEFT,
    KEY_KA,
)
from input_control import input_sender

perf_ns = time.perf_counter_ns


# ---------- TEMPO 調整 ----------
TEMPO_ADJUST_MS = 0.0
tempo_lock = threading.Lock()


def adjust_tempo_ms(delta_ms: float):
    global TEMPO_ADJUST_MS
    with tempo_lock:
        TEMPO_ADJUST_MS += delta_ms
        print(f"音符已調整 {delta_ms:+.1f} ms")


# ---------- 自動連打事件生成 ----------
def augment_events_with_auto_hits(
    events: List[Tuple[float, str]],
    balloons_param: List[int],
    hit_hz: float = AUTO_HIT_HZ,
    default_dur: float = AUTO_HIT_DEFAULT_DUR_S,
):
    """
    掃過原始 events，對於遇到 '5','6','7' 的位置，產生從該時間到下一個 '8' 之前的自動連打時間戳（don）
    對於 5/6，會等到後面第一個 0 才開始。
    """
    new_events: List[Tuple[float, Any]] = []
    n = len(events)

    for ev in events:
        new_events.append(ev)

    balloon_counter = 0
    balloon_hits: Dict[int, int] = {}
    balloon_mapping: Dict[int, int] = {}
    balloon_expected: Dict[int, int] = {}

    for i, (t, ch) in enumerate(events):
        if ch not in ("5", "6", "7"):
            continue

        end_time = None
        for j in range(i + 1, n):
            if events[j][1] == "8":
                end_time = events[j][0]
                break
        if end_time is None:
            end_time = t + default_dur

        if ch in ("5", "6"):
            start_time = None
            for j in range(i + 1, n):
                if events[j][1] == "0":
                    start_time = events[j][0]
                    break
            if start_time is None:
                start_time = t
            balloon_idx = None

            interval = 1.0 / hit_hz
            k = 0
            while True:
                ts = start_time + k * interval
                if ts >= end_time:
                    break
                payload = {
                    "type": "auto_hit",
                    "origin": ch,
                    "balloon_idx": balloon_idx,
                }
                new_events.append((ts, payload))
                k += 1

        elif ch == "7":
            balloon_counter += 1
            balloon_idx = balloon_counter

            if len(balloons_param) >= balloon_idx:
                raw_target = balloons_param[balloon_idx - 1]
            else:
                raw_target = None

            if raw_target is not None:
                try:
                    target_hits = max(0, int(raw_target) + int(BALLOON_HIT_ADJUST))
                except Exception:
                    target_hits = None
            else:
                target_hits = None

            if target_hits == 0:
                balloon_hits[balloon_idx] = 0
                balloon_mapping[balloon_idx] = raw_target
                balloon_expected[balloon_idx] = 0
                continue

            if raw_target is not None:
                balloon_mapping[balloon_idx] = raw_target
                balloon_expected[balloon_idx] = target_hits if target_hits is not None else 0
            else:
                balloon_mapping[balloon_idx] = None

            balloon_hits[balloon_idx] = 0

            interval = 1.0 / hit_hz
            if target_hits is not None:
                # 保留原程式：明確有目標值時依目標數產生，並受時間區間限制。
                start_time = t
                for k in range(target_hits):
                    ts = start_time + k * interval
                    if ts >= end_time:
                        break
                    payload = {
                        "type": "auto_hit",
                        "origin": ch,
                        "balloon_idx": balloon_idx,
                    }
                    new_events.append((ts, payload))
            else:
                start_time = t
                k = 0
                while True:
                    ts = start_time + k * interval
                    if ts >= end_time:
                        break
                    payload = {
                        "type": "auto_hit",
                        "origin": ch,
                        "balloon_idx": balloon_idx,
                    }
                    new_events.append((ts, payload))
                    k += 1

    new_events.sort(key=lambda x: x[0])
    return new_events, balloon_hits, balloon_mapping, balloon_expected


# ---------- 排程與執行 ----------
def wait_until_ns(target_ns, stop_event=None, shutdown_event=None):
    while True:
        if stop_event is not None and stop_event.is_set():
            return False
        if shutdown_event is not None and shutdown_event.is_set():
            return False

        now = perf_ns()
        remaining_ns = target_ns - now
        if remaining_ns <= 0:
            return True
        if remaining_ns > 5_000_000:
            sleep_s = (remaining_ns - 1_000_000) / 1_000_000_000.0
            time.sleep(max(0.0005, sleep_s))
        else:
            time.sleep(0)
            continue


def play_events(
    events: List[Tuple[float, Any]],
    keymap=None,
    dry_run=False,
    lead_ms=0.0,
    stop_event: threading.Event = None,
    shutdown_event: threading.Event = None,
    alternate_hands=True,
    start_with="right",
):
    """支援 auto_hit payload 的 play_events；其原本按鍵/節奏邏輯維持。"""
    if keymap is None:
        keymap = {"1": KEY_DON, "3": KEY_DON, "2": KEY_KA, "4": KEY_KA, "5": KEY_DON}

    right_hand_map = {"1": "f", "3": "f", "2": "d", "4": "d", "5": "f", "6": "f"}
    left_hand_map = {"1": "j", "3": "j", "2": "k", "4": "k", "5": "j", "6": "j"}

    if start_with not in ("right", "left"):
        start_with = "right"

    if dry_run:
        print("DRY RUN: 只列印前 200 個事件（若過多）")
        hand = start_with
        with tempo_lock:
            _adj_ms = TEMPO_ADJUST_MS
        _ = hand, _adj_ms, perf_ns()
        for idx, (t, payload) in enumerate(events[:200]):
            rel_ms = t * 1000.0
            if isinstance(payload, str):
                print(f"[{idx:04}] +{rel_ms:.3f} ms -> note '{payload}' (orig)")
            elif payload.get("type") == "auto_hit":
                print(
                    f"[{idx:04}] +{rel_ms:.3f} ms -> AUTO_HIT from "
                    f"'{payload['origin']}' balloon_idx={payload['balloon_idx']}"
                )
            else:
                print(f"[{idx:04}] +{rel_ms:.3f} ms -> payload {payload}")
        if len(events) > 200:
            print("... (省略其餘事件)")
        return

    if input_sender is None:
        print("警告: 無法進行自動演奏。")
        return

    try:
        now = perf_ns()
        if lead_ms > 0:
            start_time_ns = now + int(lead_ms * 1_000_000)
        else:
            if events:
                first_t = events[0][0]
                margin_ns = 2_000_000
                start_time_ns = now - int(first_t * 1_000_000_000) + margin_ns
            else:
                start_time_ns = now

        # print(
        #     f"準備開始：現在 perf_counter_ns()={perf_ns()}, "
        #     f"start_time_ns={start_time_ns}, 事件數={len(events)}"
        # )

        current_hand = start_with
        balloon_hits: Dict[int, int] = {}

        for idx, (t, payload) in enumerate(events):
            if stop_event is not None and stop_event.is_set():
                print("偵測到停止指令，提前終止播放。")
                break
            if shutdown_event is not None and shutdown_event.is_set():
                print("偵測到雙擊 Esc，提前終止播放。")
                break

            with tempo_lock:
                adj_ms = TEMPO_ADJUST_MS

            target_ns = start_time_ns + int((t + adj_ms / 1000.0) * 1_000_000_000)
            ok = wait_until_ns(
                target_ns,
                stop_event=stop_event,
                shutdown_event=shutdown_event,
            )
            if not ok:
                print("播放在等待期間被中斷。")
                break

            if isinstance(payload, str):
                ch = payload
                if ch in ("5", "6", "7"):
                    continue

                if ch == "3":
                    keys_to_send = ["f", "j"]
                elif ch == "4":
                    keys_to_send = ["d", "k"]
                else:
                    if alternate_hands:
                        key = (
                            right_hand_map.get(ch)
                            if current_hand == "right"
                            else left_hand_map.get(ch)
                        )
                        keys_to_send = [key]
                        current_hand = "left" if current_hand == "right" else "right"
                    else:
                        keys_to_send = [keymap.get(ch)]

                if len(keys_to_send) == 1:
                    key = keys_to_send[0]
                    if key is not None:
                        try:
                            input_sender.send(key)
                        except Exception as exc:
                            print(
                                f"送鍵失敗 idx={idx} ch={ch} key={key} err={exc}"
                            )
                else:
                    try:
                        input_sender.send_simultaneous(keys_to_send)
                    except Exception:
                        for key in keys_to_send:
                            try:
                                input_sender.send(key)
                            except Exception as exc2:
                                print(
                                    f"退回逐鍵送鍵失敗 key={key} err={exc2}"
                                )

            else:
                payload = dict(payload)
                if payload.get("type") != "auto_hit":
                    continue

                balloon_idx = payload.get("balloon_idx")
                key = KEY_DON if current_hand == "right" else KEY_DON_LEFT
                current_hand = "left" if current_hand == "right" else "right"

                try:
                    input_sender.send(key)
                except Exception as exc:
                    print(
                        f"自動連打送鍵失敗 time={t:.6f} key={key} err={exc}"
                    )

                if balloon_idx is not None:
                    balloon_hits[balloon_idx] = balloon_hits.get(balloon_idx, 0) + 1

        if balloon_hits:
            pass
            # print("氣球擊打統計 (balloon_index -> hits):")
            # for bi, cnt in sorted(balloon_hits.items()):
            #     print(f"  balloon #{bi} -> {cnt} hits")

    except KeyboardInterrupt:
        print("使用者中斷 (KeyboardInterrupt)，播放停止。")
        return

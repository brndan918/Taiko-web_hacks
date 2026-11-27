import re
from typing import Any, List, Tuple

from config import PLAYER


def detect_tja_courses(tja_source: bytes) -> List[str]:
    """只讀記憶體內 TJA，找出實際存在的 COURSE。"""
    text = tja_source.decode("utf-8-sig", errors="ignore")
    found: List[str] = []
    course_map = {
        "0": "Easy",
        "easy": "Easy",
        "1": "Normal",
        "normal": "Normal",
        "2": "Hard",
        "hard": "Hard",
        "3": "Oni",
        "oni": "Oni",
        "4": "Edit",
        "edit": "Edit",
        "ura": "Edit",
    }

    for raw in text.splitlines():
        line = strip_inline_comment(raw)
        if not line.upper().startswith("COURSE:"):
            continue
        raw_course = line.split(":", 1)[1].strip()
        normalized = course_map.get(raw_course.lower(), raw_course)
        if normalized not in found:
            found.append(normalized)

    return found


# ---------- Parsing TJA ----------
def strip_inline_comment(s: str) -> str:
    return re.sub(r"//.*", "", s).strip()


def preprocess_branch_blocks(lines: List[str]) -> List[str]:
    """
    展開 #BRANCHSTART 區塊
    分歧優先順序：M → E → N
    """
    out: List[str] = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        up = line.upper().strip()

        if up.startswith("#BRANCHSTART"):
            i += 1
            branches = {"N": [], "M": [], "E": []}
            current = None

            while i < n:
                cur = lines[i]
                up2 = cur.upper().strip()

                if up2 == "#N":
                    current = "N"
                elif up2 == "#M":
                    current = "M"
                elif up2 == "#E":
                    current = "E"
                elif up2.startswith("#BRANCHEND"):
                    i += 1
                    break
                else:
                    if current is not None:
                        branches[current].append(cur)

                i += 1

            if branches["M"]:
                chosen = branches["M"]
            elif branches["E"]:
                chosen = branches["E"]
            else:
                chosen = branches["N"]

            out.extend(chosen)
            continue

        out.append(line)
        i += 1

    return out


def _coerce_tja_lines(source: Any) -> List[str]:
    if isinstance(source, bytes):
        text = source.decode("utf-8-sig", errors="ignore")
    elif isinstance(source, str):
        # 保留原本「傳入檔案路徑」的能力；歌曲流程則直接傳 bytes，不會寫檔。
        with open(source, "r", encoding="utf-8-sig", errors="ignore") as f:
            text = f.read()
    else:
        raise TypeError("TJA source 必須是 bytes 或檔案路徑 str")
    return [strip_inline_comment(line) for line in text.splitlines() if strip_inline_comment(line)]


def parse_tja(source: Any, desired_course: str = None):
    """
    解析 TJA，回傳 dict: { offset_ms, initial_bpm, events }
    支援直接從記憶體 bytes 讀取，不建立暫存 TJA 檔案。
    """
    if isinstance(source, bytes):
        print("正在讀取記憶體中的 TJA...")
    else:
        print(f"正在讀取檔案: {source}")

    try:
        lines = _coerce_tja_lines(source)
    except (FileNotFoundError, OSError) as exc:
        print(f"錯誤：找不到或無法讀取 TJA：{exc}")
        return {"events": [], "initial_bpm": 120, "offset_ms": 0, "balloons": []}
    except Exception as exc:
        print(f"錯誤：TJA 讀取失敗：{exc}")
        return {"events": [], "initial_bpm": 120, "offset_ms": 0, "balloons": []}

    # --- header (Global) ---
    offset_s = 0.0
    initial_bpm = 120.0
    balloons: List[int] = []

    for l in lines:
        upper_l = l.upper()
        if upper_l.startswith("COURSE:"):
            break
        if upper_l.startswith("OFFSET:"):
            try:
                offset_s = float(l.split(":", 1)[1])
            except Exception:
                pass
        elif upper_l.startswith("BPM:"):
            try:
                initial_bpm = float(l.split(":", 1)[1])
            except Exception:
                pass
        elif upper_l.startswith("BALLOON:"):
            nums = re.findall(r"\d+", l)
            balloons.extend([int(n) for n in nums])

    # --- 偵測 COURSE 列表 ---
    course_map = {
        "0": "Easy",
        "Easy": "Easy",
        "1": "Normal",
        "Normal": "Normal",
        "2": "Hard",
        "Hard": "Hard",
        "3": "Oni",
        "Oni": "Oni",
        "4": "Edit",
        "Edit": "Edit",
        "Ura": "Edit",
    }
    course_map.update({k.lower(): v for k, v in course_map.items()})

    found_courses = []
    for l in lines:
        if l.upper().startswith("COURSE:"):
            val = l.split(":", 1)[1].strip()
            mapped = course_map.get(val, val)
            if mapped not in found_courses:
                found_courses.append(mapped)

    if desired_course is None or (isinstance(desired_course, str) and desired_course.strip() == ""):
        preferred_order = ["Edit", "Oni", "Hard", "Normal", "Easy"]
        chosen = None
        for p in preferred_order:
            if p in found_courses:
                chosen = p
                break
        if chosen is None and "Edit" in found_courses:
            chosen = "Edit"
        if chosen is None:
            chosen = "Oni"
        target_course_norm = chosen.lower()
        print(f"自動偵測 COURSE: {found_courses} → 選擇 '{chosen}'")
    else:
        target_course_norm = course_map.get(str(desired_course), str(desired_course)).lower()

    # --- 找 COURSE 區塊 & 讀取 Course 內的 Metadata ---
    target_lines = []
    target_course_norm = target_course_norm.lower()
    current_course = None
    capturing = False
    found_course_block = False

    course_balloons_found = False
    temp_course_balloons = []

    desired_player_str = None
    if PLAYER is not None:
        desired_player_str = str(PLAYER)

    for l in lines:
        upper_l = l.upper()

        if upper_l.startswith("COURSE:"):
            val = l.split(":", 1)[1].strip()
            current_course = course_map.get(val, val).lower()
            capturing = False
            continue

        if current_course == target_course_norm:
            found_course_block = True

            if upper_l.startswith("BALLOON:"):
                if not course_balloons_found:
                    temp_course_balloons = []
                    course_balloons_found = True

                nums = re.findall(r"\d+", l)
                temp_course_balloons.extend([int(n) for n in nums])
                continue

            if upper_l.startswith("#START"):
                m = re.match(r"#START(?:\s+P?([12]))?\b", upper_l, flags=re.IGNORECASE)
                block_player = m.group(1) if m else None

                if block_player is None:
                    capturing = True
                else:
                    if desired_player_str is not None and block_player == desired_player_str:
                        capturing = True
                    else:
                        capturing = False
                continue

            if upper_l.startswith("#END"):
                capturing = False
                continue

            if capturing:
                target_lines.append(l)

    if course_balloons_found:
        balloons = temp_course_balloons

    if not found_course_block:
        print(f"警告: 譜面可能有錯誤")
    if not target_lines:
        print("警告: 譜面可能有錯誤")

    processed_target_lines = preprocess_branch_blocks(target_lines)

    # --- 解析音符 (保持原邏輯) ---
    events: List[Tuple[float, str]] = []
    cur_bpm = initial_bpm
    meas_num = 4
    meas_den = 4
    song_time_s = 0.0
    current_measure_segments = []

    for line in processed_target_lines:
        line = line.strip()
        if not line:
            continue

        if line.startswith("#"):
            cmd = line.upper()
            if cmd.startswith("#BPMCHANGE"):
                try:
                    cur_bpm = float(line.split()[1])
                except Exception:
                    pass
            elif cmd.startswith("#MEASURE"):
                try:
                    mn, md = line.split()[1].split("/")
                    meas_num = int(mn)
                    meas_den = int(md)
                except Exception:
                    pass
            elif cmd.startswith("#DELAY"):
                try:
                    song_time_s += float(line.split()[1])
                except Exception:
                    pass
            continue

        temp_str = line
        while "," in temp_str:
            segment_str, temp_str = temp_str.split(",", 1)
            current_measure_segments.append((segment_str, cur_bpm))

            full_notes_str = ""
            for seg_s, _ in current_measure_segments:
                full_notes_str += "".join(c for c in seg_s if c.isalnum())
            total_notes = len(full_notes_str)

            if total_notes > 0:
                measure_beats = 4.0 * (meas_num / meas_den)
                beats_per_char = measure_beats / total_notes

                for seg_s, seg_bpm in current_measure_segments:
                    clean_seg = [c for c in seg_s if c.isalnum()]
                    if not clean_seg:
                        continue
                    char_duration = beats_per_char * (60.0 / seg_bpm)
                    for char in clean_seg:
                        if char != "0":
                            events.append((song_time_s, char))
                        song_time_s += char_duration
            else:
                measure_beats = 4.0 * (meas_num / meas_den)
                duration = measure_beats * (60.0 / cur_bpm)
                song_time_s += duration

            current_measure_segments = []

        if temp_str:
            current_measure_segments.append((temp_str, cur_bpm))

    final_events: List[Tuple[float, Any]] = []
    for t, ch in events:
        final_t = t - offset_s
        if final_t >= 0:
            final_events.append((final_t, ch))
    final_events.sort(key=lambda x: x[0])

    return {
        "offset_ms": offset_s * 1000,
        "initial_bpm": initial_bpm,
        "events": final_events,
        "balloons": balloons,
    }

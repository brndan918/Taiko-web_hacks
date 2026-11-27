import time
from typing import Any, Dict, List, Optional, Tuple


# ---------- 外部歌曲選擇 / UI ----------
def show_song_selected_feedback(song: Dict[str, Any]):
    """短暫顯示成功選取的歌曲，讓 Esc/Enter 動作有明確視覺回饋。"""
    try:
        import tkinter as tk

        root = tk.Tk()
        root.title("歌曲選取")
        root.geometry("520x110")
        root.resizable(False, False)
        root.attributes("-topmost", True)
        root.configure(bg="#171717")

        _MAX_TITLE_LEN = 6

        title = song.get("title") or song.get("title_en") or "未知歌曲"
        label = tk.Label(
            root,
            text = f"✓ 已選取 {title[:_MAX_TITLE_LEN] + '...' if len(title) > _MAX_TITLE_LEN else title}\n用下拉選單選擇難度 約5秒內會出現",
            fg="white",
            bg="#171717",
            font=("Microsoft JhengHei", 18, "bold"),
            justify="center",
        )
        label.pack(expand=True, fill="both", padx=10, pady=10)
        root.update_idletasks()
        root.geometry(
            f"520x110+{max((root.winfo_screenwidth() - 520) // 2, 0)}+"
            f"{max((root.winfo_screenheight() - 110) // 2, 0)}"
        )
        root.update()
        time.sleep(1.8)
    except Exception as exc:
        print(f"視覺提示顯示失敗：{exc}")
    finally:
        try:
            root.destroy()
        except Exception:
            pass


def open_tja_file_dialog() -> Optional[Tuple[str, bytes]]:
    """開啟原生檔案總管，選擇本機 TJA 檔案，讀取為記憶體 bytes（不寫入暫存檔）。"""
    try:
        import os
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        root.update()

        file_path = filedialog.askopenfilename(
            parent=root,
            title="選擇本機 TJA 檔案",
            filetypes=[("TJA 譜面檔", "*.tja"), ("所有檔案", "*.*")],
        )
        root.destroy()

        if not file_path:
            print("❌ 未選擇任何檔案。")
            return None

        with open(file_path, "rb") as f:
            data = f.read()

        filename = os.path.basename(file_path)
        print(f"✅ 本機 TJA 載入完成：{filename}（{len(data):,} bytes）")
        return filename, data
    except Exception as exc:
        print(f"⚠️ 開啟檔案總管失敗：{exc}")
        return None


def _course_display_name(course: str) -> str:
    mapping = {
        "easy": "簡單",
        "normal": "普通",
        "hard": "困難",
        "oni": "魔王",
        "ura": "裏魔王",
        "edit": "裏魔王",
    }
    return mapping.get(course.lower(), course)


def select_course_ui(song: Dict[str, Any], available_courses: List[str]) -> Optional[str]:
    """強制建立前景 UI，僅顯示下載後 TJA 實際存在的難度。"""
    if not available_courses:
        print("⚠️ TJA 中沒有找到任何 COURSE，無法選擇難度。")
        return None

    try:
        import tkinter as tk
        from tkinter import ttk

        result: Dict[str, Optional[str]] = {"course": None}
        root = tk.Tk()
        root.title("選擇太鼓難度")
        root.geometry("520x230")
        root.resizable(False, False)
        root.attributes("-topmost", True)
        root.protocol("WM_DELETE_WINDOW", root.destroy)

        title_text = song.get("title") or song.get("title_en") or "未知歌曲"
        tk.Label(
            root,
            text="已載入歌曲，請選擇難度",
            font=("Microsoft JhengHei", 15, "bold"),
        ).pack(pady=(18, 6))
        tk.Label(
            root,
            text=title_text,
            font=("Microsoft JhengHei", 11),
            wraplength=470,
        ).pack(pady=(0, 12))

        combo_values = [
            f"{course} ({_course_display_name(course)})" for course in available_courses
        ]
        selected_value = tk.StringVar(value=combo_values[0])
        combo = ttk.Combobox(
            root,
            textvariable=selected_value,
            values=combo_values,
            state="readonly",
            width=42,
        )
        combo.pack(pady=6)

        def confirm():
            raw = selected_value.get().split(" (", 1)[0].strip()
            result["course"] = raw
            root.destroy()

        ttk.Button(root, text="確定", command=confirm).pack(pady=18)
        combo.focus_set()
        root.focus_force()
        root.grab_set()
        combo.event_generate("<<ComboboxSelected>>")
        root.update_idletasks()
        root.deiconify()
        root.attributes("-topmost", True)
        root.after(50, root.focus_force)
        root.after(50, combo.focus_set)
        root.wait_window()
        return result["course"]
    except Exception as exc:
        print(f"⚠️ 難度 UI 建立失敗：{exc}")
        return None

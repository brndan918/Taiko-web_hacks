import ctypes
import sys
from typing import List, Tuple


def read_clipboard_text() -> str:
    """讀取 Windows 剪貼簿；失敗時回傳空字串。"""
    try:
        import tkinter as tk

        root = tk.Tk()
        root.withdraw()
        try:
            return root.clipboard_get().strip()
        finally:
            root.destroy()
    except Exception as exc:
        print(f"⚠️ 讀取剪貼簿失敗：{exc}")
        return ""


# ---------- Windows SendInput wrapper (ctypes) ----------
IS_WINDOWS = sys.platform.startswith("win")

if IS_WINDOWS:
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32

    PUL = ctypes.POINTER(ctypes.c_ulong)

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", ctypes.c_ushort),
            ("wScan", ctypes.c_ushort),
            ("dwFlags", ctypes.c_ulong),
            ("time", ctypes.c_ulong),
            ("dwExtraInfo", PUL),
        ]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [
            ("uMsg", ctypes.c_ulong),
            ("wParamL", ctypes.c_short),
            ("wParamH", ctypes.c_ushort),
        ]

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", ctypes.c_long),
            ("dy", ctypes.c_long),
            ("mouseData", ctypes.c_ulong),
            ("dwFlags", ctypes.c_ulong),
            ("time", ctypes.c_ulong),
            ("dwExtraInfo", PUL),
        ]

    class INPUT_UNION(ctypes.Union):
        _fields_ = [
            ("ki", KEYBDINPUT),
            ("mi", MOUSEINPUT),
            ("hi", HARDWAREINPUT),
        ]

    class INPUT(ctypes.Structure):
        _fields_ = [
            ("type", ctypes.c_ulong),
            ("union", INPUT_UNION),
        ]

    INPUT_KEYBOARD = 1
    KEYEVENTF_EXTENDEDKEY = 0x0001
    KEYEVENTF_KEYUP = 0x0002
    KEYEVENTF_UNICODE = 0x0004
    KEYEVENTF_SCANCODE = 0x0008

    VK_SHIFT = 0x10
    VK_CONTROL = 0x11
    VK_ESCAPE = 0x1B
    VK_RETURN = 0x0D
    VK_MBUTTON = 0x04
    VK_C = 0x43
    VK_R = 0x52

    # 明確指定 ctypes 型別，避免 VkKeyScanW 收到整數時出現：
    # TypeError: unicode string expected instead of int instance
    user32.VkKeyScanW.argtypes = [ctypes.c_wchar]
    user32.VkKeyScanW.restype = ctypes.c_short
    user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    user32.GetAsyncKeyState.restype = ctypes.c_short

    def vk_from_char(ch: str) -> Tuple[int, int]:
        """使用 VkKeyScanW 取得 virtual-key 與 shift 狀態。"""
        if not ch:
            return 0, 0
        ch = ch[0]
        vk_and_state = user32.VkKeyScanW(ch)
        if vk_and_state == -1:
            return 0, 0
        vk = vk_and_state & 0xFF
        state = (vk_and_state >> 8) & 0xFF
        return vk, state

    def make_key_input(vk: int, flags: int = 0) -> INPUT:
        ki = KEYBDINPUT()
        ki.wVk = int(vk)
        ki.wScan = 0
        ki.dwFlags = flags
        ki.time = 0
        ki.dwExtraInfo = None
        inp = INPUT()
        inp.type = INPUT_KEYBOARD
        inp.union.ki = ki
        return inp

    def send_inputs(inputs: List[INPUT]):
        if not inputs:
            return
        n = len(inputs)
        arr = (INPUT * n)(*inputs)
        sent = user32.SendInput(n, ctypes.byref(arr), ctypes.sizeof(INPUT))
        if sent != n:
            raise OSError(f"SendInput 失敗：要求 {n} 個，實際送出 {sent} 個")

    def press_vk(vk: int):
        inputs = [make_key_input(vk, 0), make_key_input(vk, KEYEVENTF_KEYUP)]
        send_inputs(inputs)

    def press_vk_batch(vk_list: List[int]):
        valid_vks = [int(vk) for vk in vk_list if vk]
        if not valid_vks:
            return
        inputs: List[INPUT] = []
        for vk in valid_vks:
            inputs.append(make_key_input(vk, 0))
        for vk in valid_vks:
            inputs.append(make_key_input(vk, KEYEVENTF_KEYUP))
        send_inputs(inputs)

    def send_char(ch: str):
        vk, state = vk_from_char(ch)
        if vk == 0:
            ki_down = KEYBDINPUT(0, ord(ch), KEYEVENTF_UNICODE, 0, None)
            ki_up = KEYBDINPUT(0, ord(ch), KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, None)
            inp1 = INPUT()
            inp1.type = INPUT_KEYBOARD
            inp1.union.ki = ki_down
            inp2 = INPUT()
            inp2.type = INPUT_KEYBOARD
            inp2.union.ki = ki_up
            send_inputs([inp1, inp2])
            return

        need_shift = (state & 1) != 0
        inputs: List[INPUT] = []
        if need_shift:
            inputs.append(make_key_input(VK_SHIFT, 0))
        inputs.append(make_key_input(vk, 0))
        inputs.append(make_key_input(vk, KEYEVENTF_KEYUP))
        if need_shift:
            inputs.append(make_key_input(VK_SHIFT, KEYEVENTF_KEYUP))
        send_inputs(inputs)

    def press_ctrl_c():
        send_inputs(
            [
                make_key_input(VK_CONTROL, 0),
                make_key_input(VK_C, 0),
                make_key_input(VK_C, KEYEVENTF_KEYUP),
                make_key_input(VK_CONTROL, KEYEVENTF_KEYUP),
            ]
        )

    def press_escape():
        press_vk(VK_ESCAPE)

    def press_enter():
        press_vk(VK_RETURN)

    def is_middle_button_down() -> bool:
        return bool(user32.GetAsyncKeyState(VK_MBUTTON) & 0x8000)

    def is_c_key_down() -> bool:
        return bool(user32.GetAsyncKeyState(VK_C) & 0x8000)

    def is_r_key_down() -> bool:
        return bool(user32.GetAsyncKeyState(VK_R) & 0x8000)

else:
    try:
        import keyboard as _keyboard_non_windows
    except Exception:
        _keyboard_non_windows = None

    def send_char(ch: str):
        if _keyboard_non_windows is None:
            raise RuntimeError("非 Windows 平台且無 keyboard 模組，無法送鍵。")
        _keyboard_non_windows.send(ch)

    def press_vk_batch(vk_list: List[int]):
        for vk in vk_list:
            if vk:
                send_char(chr(vk))

    def press_ctrl_c():
        if _keyboard_non_windows is None:
            raise RuntimeError("非 Windows 平台且無 keyboard 模組，無法送 Ctrl+C。")
        _keyboard_non_windows.send("ctrl+c")

    def press_escape():
        if _keyboard_non_windows is None:
            raise RuntimeError("非 Windows 平台且無 keyboard 模組，無法送 Esc。")
        _keyboard_non_windows.send("esc")

    def press_enter():
        if _keyboard_non_windows is None:
            raise RuntimeError("非 Windows 平台且無 keyboard 模組，無法送 Enter。")
        _keyboard_non_windows.send("enter")

    def is_middle_button_down() -> bool:
        return False

    def is_c_key_down() -> bool:
        return False

    def is_r_key_down() -> bool:
        return False


# 試圖載入 keyboard 模組（用來監聽熱鍵/開始/停止）
try:
    import keyboard as _keyboard
    keyboard_module = _keyboard
except Exception:
    keyboard_module = None
    print("警告: 找不到 'keyboard' 套件 某些功能可能不可用")
    print("警告: 無法進行按鍵偵測。")


class KeySender:
    def __init__(self):
        self.windows = IS_WINDOWS

    def send(self, key: str):
        if not key:
            return
        if self.windows:
            for ch in key:
                send_char(ch)
        else:
            send_char(key)

    def send_simultaneous(self, keys: List[str]):
        if not keys:
            return
        if self.windows:
            vk_list = []
            unresolved = []
            for key in keys:
                vk, _state = vk_from_char(key)
                if vk:
                    vk_list.append(vk)
                else:
                    unresolved.append(key)

            try:
                if vk_list:
                    press_vk_batch(vk_list)
                for key in unresolved:
                    send_char(key)
            except Exception:
                for key in keys:
                    try:
                        send_char(key)
                    except Exception as exc:
                        print(f"退回逐鍵送鍵失敗 key={key} err={exc}")
        else:
            for key in keys:
                send_char(key)


input_sender = KeySender()

# ---------- 配置 ----------
SONG_API_URL = "https://taiko.asia/api/songs"
SONG_BASE_URL = "https://taiko.asia/songs/{song_id}/main.tja"

# 玩家選擇:
PLAYER = "1"  # None = 不分 P1/P2 ; "1" = 只抓 P1 ; "2" = 只抓 P2

# --- 不可配置(請勿修改，除非改變代碼邏輯) ---
DRY_RUN = False
KEY_DON = "f"
KEY_DON_LEFT = "j"
KEY_KA = "d"
LEAD_MS = 0.0
AUTO_HIT_HZ = 30.0
AUTO_HIT_DEFAULT_DUR_S = 1.0

# --- 新增與調整的氣球行為設定 ---
BALLOON_HIT_ADJUST = 1
ENFORCE_BALLOON_HIT_LIMIT = True

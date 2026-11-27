import requests
from typing import Optional


def verify_tja_exists(url: str) -> bool:
    """先用 HEAD 確認 URL 存在，不先下載內容。"""
    try:
        response = requests.head(
            url,
            allow_redirects=True,
            timeout=(5, 10),
        )
        if 200 <= response.status_code < 300:
            return True
        print(f"⚠️ TJA URL 無法確認存在：HTTP {response.status_code}")
        return False
    except requests.RequestException as exc:
        print(f"⚠️ TJA URL 檢查失敗：{exc}")
        return False


def download_tja_to_memory(url: str) -> Optional[bytes]:
    """確認存在後才下載 TJA，下載後只保留 bytes 在記憶體。"""
    if not verify_tja_exists(url):
        return None

    try:
        print("⬇️ 正在下載 TJA 到記憶體...")
        response = requests.get(url, timeout=(5, 30))
        response.raise_for_status()
        data = response.content
        print(f"✅ TJA 載入完成：{len(data):,} bytes")
        return data
    except requests.RequestException as exc:
        print(f"❌ TJA 下載失敗：{exc}")
        return None

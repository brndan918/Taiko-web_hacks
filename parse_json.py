import re
import unicodedata
from typing import Any, Dict, List, Optional

import requests

from config import SONG_API_URL, SONG_BASE_URL


# ---------- 外部歌曲資料 ----------
def fetch_song_list() -> List[Dict[str, Any]]:
    """抓取並整理 cjdgrevival 歌曲 JSON；只保留記憶體中的歌曲資料。"""
    print("🌐 正在取得歌曲列表...")
    response = requests.get(SONG_API_URL, timeout=20)
    response.raise_for_status()
    raw_data = response.json()

    songs = [
        {
            "id": song.get("id"),
            "hash": song.get("hash") or "",
            "title": (song.get("title_lang") or {}).get("ja")
            or song.get("title", ""),
            "title_en": song.get("title", ""),
            "url": SONG_BASE_URL.format(song_id=song.get("id")),
            "courses": song.get("courses") or {},
        }
        for song in raw_data
        if "id" in song
    ]
    del raw_data
    print(f"✅ 歌曲列表完成：{len(songs)} 首")
    return songs


def _normalize_song_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    text = re.sub(r"\s+", " ", text).strip().casefold()
    return text


def find_song_by_clipboard(songs: List[Dict[str, Any]], clipboard_text: str) -> Optional[Dict[str, Any]]:
    """先精確比對，再做保守的包含比對，避免誤選。"""
    query = _normalize_song_text(clipboard_text)
    if not query:
        return None

    exact_candidates = []
    contains_candidates = []

    for song in songs:
        hash_name = _normalize_song_text(song.get("hash", ""))
        title = _normalize_song_text(song.get("title", ""))
        title_en = _normalize_song_text(song.get("title_en", ""))
        names = {name for name in (hash_name, title, title_en) if name}

        if query in names:
            exact_candidates.append(song)
            continue

        # 反向包含只接受長度 >= 3 的名稱，避免單字元誤判
        if any(query in name or (len(name) >= 3 and name in query) for name in names):
            contains_candidates.append(song)

    if exact_candidates:
        return exact_candidates[0]
    if len(contains_candidates) == 1:
        return contains_candidates[0]
    if contains_candidates:
        contains_candidates.sort(
            key=lambda song: min(
                len(_normalize_song_text(song.get("title", ""))),
                len(_normalize_song_text(song.get("title_en", ""))) or 10**9,
            )
        )
        return contains_candidates[0]
    return None

import os
import re
import json
import urllib.request
import urllib.parse
import urllib.error
from datetime import datetime

# 기본 설정 (환경변수로 재정의 가능)
CHANNEL_ID = os.environ.get("YOUTUBE_CHANNEL_ID", "UC4QD-dr26X4i0J9FVbIumYQ").strip()
API_KEY = os.environ.get("YOUTUBE_API_KEY", "").strip()
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_PATH = os.environ.get("VIDEOS_JSON_PATH", os.path.join(BASE_DIR, "videos.json"))


def api_get(endpoint: str, params: dict) -> dict:
    if not API_KEY:
        raise RuntimeError("YOUTUBE_API_KEY 환경변수가 설정되지 않았습니다.")
    query = urllib.parse.urlencode({**params, "key": API_KEY})
    url = f"https://www.googleapis.com/youtube/v3/{endpoint}?{query}"
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"YouTube API HTTP {e.code} ({endpoint}): {body}") from e


def parse_iso8601_duration(duration_str: str) -> int:
    """ISO 8601 duration (예: PT1M23S, PT20S, PT1H2M3S) -> 초(int) 변환"""
    if not duration_str:
        return 0
    m = re.match(r"^PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$", duration_str)
    if not m:
        return 0
    hours = int(m.group(1) or 0)
    minutes = int(m.group(2) or 0)
    seconds = int(m.group(3) or 0)
    return hours * 3600 + minutes * 60 + seconds


def get_uploads_playlist_id(channel_id: str) -> str:
    data = api_get("channels", {"part": "contentDetails", "id": channel_id})
    items = data.get("items", [])
    if not items:
        raise RuntimeError(f"채널을 찾을 수 없습니다: {channel_id}")
    return items[0]["contentDetails"]["relatedPlaylists"]["uploads"]


def fetch_all_upload_video_ids(playlist_id: str) -> list[str]:
    video_ids: list[str] = []
    page_token = None
    while True:
        params = {
            "part": "contentDetails",
            "playlistId": playlist_id,
            "maxResults": 50,
        }
        if page_token:
            params["pageToken"] = page_token
        data = api_get("playlistItems", params)
        for item in data.get("items", []):
            vid = item.get("contentDetails", {}).get("videoId")
            if vid:
                video_ids.append(vid)
        page_token = data.get("nextPageToken")
        if not page_token:
            break
    return video_ids


def fetch_public_video_records(video_ids: list[str]) -> list[dict]:
    records: list[dict] = []
    for i in range(0, len(video_ids), 50):
        batch = video_ids[i : i + 50]
        data = api_get(
            "videos",
            {
                "part": "snippet,contentDetails,status",
                "id": ",".join(batch),
                "maxResults": 50,
            },
        )
        for item in data.get("items", []):
            # 공개(public) 상태가 아닌 비공개/일부공개/예약 영상 제외
            if item.get("status", {}).get("privacyStatus") != "public":
                continue

            vid = item.get("id", "")
            snippet = item.get("snippet", {})
            content_details = item.get("contentDetails", {})

            title = (snippet.get("title") or "").strip()
            published_raw = snippet.get("publishedAt") or ""
            published_at = published_raw[:10] if len(published_raw) >= 10 else ""
            year = int(published_at[:4]) if published_at[:4].isdigit() else datetime.now().year

            duration_sec = parse_iso8601_duration(content_details.get("duration", ""))
            fmt = "longform" if duration_sec >= 60 else "shorts"

            thumbs = snippet.get("thumbnails", {})
            thumb = (
                (thumbs.get("high") or {}).get("url")
                or (thumbs.get("medium") or {}).get("url")
                or (thumbs.get("default") or {}).get("url")
                or f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
            )

            records.append(
                {
                    "id": vid,
                    "title": title,
                    "format": fmt,
                    "year": year,
                    "duration_sec": duration_sec,
                    "published_at": published_at,
                    "thumb": thumb,
                }
            )

    # 최신 게시일 순 정렬 (동일 날짜 시 입력 순서 유지)
    records.sort(key=lambda r: r.get("published_at", ""), reverse=True)
    return records


def main() -> None:
    uploads_playlist_id = get_uploads_playlist_id(CHANNEL_ID)
    video_ids = fetch_all_upload_video_ids(uploads_playlist_id)
    records = fetch_public_video_records(video_ids)

    os.makedirs(os.path.dirname(OUTPUT_PATH) or ".", exist_ok=True)
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)

    print(f"총 {len(records)}개 공개 영상 메타데이터 저장 완료 -> {OUTPUT_PATH}")


if __name__ == "__main__":
    main()

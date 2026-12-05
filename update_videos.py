import json
import os
import re
from datetime import datetime, timezone
from urllib.request import urlopen
from urllib.parse import urlencode

API_KEY = os.environ["YOUTUBE_API_KEY"]
CHANNEL_ID = os.environ.get("YOUTUBE_CHANNEL_ID", "")
OUTPUT_FILE = "videos.json"


def parse_iso_duration_to_sec(duration: str) -> int:
    match = re.match(r"^PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$", duration or "")
    if not match:
        return 0
    hours = int(match.group(1) or 0)
    minutes = int(match.group(2) or 0)
    seconds = int(match.group(3) or 0)
    return hours * 3600 + minutes * 60 + seconds


def fetch_json(url: str) -> dict:
    with urlopen(url, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get_uploads_playlist_id(channel_id: str) -> str:
    params = urlencode({
        "part": "contentDetails",
        "id": channel_id,
        "key": API_KEY,
    })
    data = fetch_json(f"https://www.googleapis.com/youtube/v3/channels?{params}")
    items = data.get("items", [])
    if not items:
        raise RuntimeError(f"채널을 찾을 수 없습니다: {channel_id}")
    return items[0]["contentDetails"]["relatedPlaylists"]["uploads"]


def get_all_video_ids(playlist_id: str) -> list[str]:
    video_ids = []
    page_token = None
    while True:
        query = {
            "part": "contentDetails",
            "playlistId": playlist_id,
            "maxResults": 50,
            "key": API_KEY,
        }
        if page_token:
            query["pageToken"] = page_token
        data = fetch_json(f"https://www.googleapis.com/youtube/v3/playlistItems?{urlencode(query)}")
        for item in data.get("items", []):
            vid = item.get("contentDetails", {}).get("videoId")
            if vid:
                video_ids.append(vid)
        page_token = data.get("nextPageToken")
        if not page_token:
            break
    return video_ids


def get_video_details(video_ids: list[str]) -> list[dict]:
    records = []
    for i in range(0, len(video_ids), 50):
        chunk = video_ids[i:i + 50]
        params = urlencode({
            "part": "snippet,contentDetails",
            "id": ",".join(chunk),
            "key": API_KEY,
        })
        data = fetch_json(f"https://www.googleapis.com/youtube/v3/videos?{params}")
        for item in data.get("items", []):
            snippet = item.get("snippet", {})
            duration_sec = parse_iso_duration_to_sec(
                item.get("contentDetails", {}).get("duration", "")
            )
            published_raw = snippet.get("publishedAt", "")
            published_at = published_raw[:10] if published_raw else ""
            year = int(published_at[:4]) if len(published_at) >= 4 else None
            thumbs = snippet.get("thumbnails", {})
            thumb_url = (
                thumbs.get("high", {}).get("url")
                or thumbs.get("medium", {}).get("url")
                or thumbs.get("default", {}).get("url")
                or ""
            )
            fmt = "shorts" if duration_sec <= 60 else "long"
            records.append({
                "id": item.get("id", ""),
                "title": snippet.get("title", ""),
                "format": fmt,
                "year": year,
                "duration_sec": duration_sec,
                "published_at": published_at,
                "thumb": thumb_url,
            })
    return records


def main():
    if not CHANNEL_ID:
        raise RuntimeError("YOUTUBE_CHANNEL_ID 환경변수가 설정되지 않았습니다.")

    uploads_id = get_uploads_playlist_id(CHANNEL_ID)
    video_ids = get_all_video_ids(uploads_id)
    records = get_video_details(video_ids)

    # 최신 공개일(published_at) 순으로 정렬
    records.sort(key=lambda x: (x.get("published_at") or "", x.get("id") or ""), reverse=True)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)

    print(f"총 {len(records)}개 영상 저장 완료 ({datetime.now(timezone.utc).isoformat()})")


if __name__ == "__main__":
    main()
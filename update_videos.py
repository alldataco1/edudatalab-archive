# videos.list 호출 시 part="snippet,contentDetails,status" 로 조회 후 필터링 예시
if item.get("status", {}).get("privacyStatus") != "public":
    continue
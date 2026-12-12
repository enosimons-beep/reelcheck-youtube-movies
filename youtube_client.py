"""
Zero-dependency YouTube search, official movie discovery, and deep video inspection
(full description, tags, synthetic content disclosure, transcript excerpt, and thumbnails).
"""

import concurrent.futures
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html import unescape
from typing import Any

from classifier import classify_movie

WEB_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)
IOS_VERSION = "20.10.4"
IOS_UA = f"com.google.ios.youtube/{IOS_VERSION} (iPhone16,2; U; CPU iOS 18_3_2 like Mac OS X;)"

WEB_HEADERS = {
    "User-Agent": WEB_UA,
    "Accept-Language": "en-US,en;q=0.9",
}

# YouTube search `sp` filter parameters
SP_MOVIES = "EgIQBA%253D%253D"       # Type: Movie
SP_LONG_20M = "EgIYAg%253D%253D"     # Duration: Over 20 minutes


def http_get(url: str, headers: dict | None = None, timeout: int = 12) -> bytes:
    req = urllib.request.Request(url, headers=headers or WEB_HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def http_post_json(url: str, payload: dict, headers: dict | None = None, timeout: int = 12) -> dict:
    hdrs = {**(headers or WEB_HEADERS), "Content-Type": "application/json"}
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=hdrs, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def extract_video_id(url_or_id: str) -> str:
    s = url_or_id.strip()
    patterns = [
        r"(?:v=|/v/|youtu\.be/|shorts/|embed/|live/)([a-zA-Z0-9_-]{11})",
        r"^([a-zA-Z0-9_-]{11})$",
    ]
    for pat in patterns:
        m = re.search(pat, s)
        if m:
            return m.group(1)
    raise ValueError(f"Could not extract a valid 11-character YouTube video ID from: {url_or_id}")


def parse_duration_text(dur_str: str) -> int:
    """Parse '1:42:17' or '45:10' into total seconds."""
    if not dur_str:
        return 0
    parts = dur_str.strip().split(":")
    try:
        nums = [int(p) for p in parts]
    except ValueError:
        return 0
    if len(nums) == 3:
        return nums[0] * 3600 + nums[1] * 60 + nums[2]
    if len(nums) == 2:
        return nums[0] * 60 + nums[1]
    if len(nums) == 1:
        return nums[0]
    return 0


def format_duration(seconds: int) -> str:
    total = max(0, int(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def _extract_yt_initial_data(html: str) -> dict:
    m = re.search(r"ytInitialData\s*=\s*(\{.+?\});", html)
    if not m:
        return {}
    try:
        return json.loads(m.group(1))
    except Exception:
        return {}


def _fetch_search_page(query: str, sp: str | None = None, limit: int = 20) -> list[dict[str, Any]]:
    q = urllib.parse.quote_plus(query)
    url = f"https://www.youtube.com/results?search_query={q}"
    if sp:
        url += f"&sp={sp}"
    try:
        html = http_get(url, headers=WEB_HEADERS, timeout=14).decode("utf-8", errors="replace")
    except Exception:
        return []

    yd = _extract_yt_initial_data(html)
    results: list[dict[str, Any]] = []
    seen: set[str] = set()

    def walk(obj: Any) -> None:
        if len(results) >= limit:
            return
        if isinstance(obj, dict):
            if "movieRenderer" in obj:
                mr = obj["movieRenderer"]
                vid = mr.get("videoId")
                if vid and vid not in seen:
                    seen.add(vid)
                    title = "".join(r.get("text", "") for r in mr.get("title", {}).get("runs", []))
                    dur = mr.get("lengthText", {}).get("simpleText", "")
                    dur_sec = parse_duration_text(dur)
                    badges = [
                        b.get("metadataBadgeRenderer", {}).get("label", "")
                        for b in mr.get("badges", [])
                        if b.get("metadataBadgeRenderer", {}).get("label")
                    ]
                    top_meta = [
                        "".join(r.get("text", "") for r in x.get("runs", []))
                        for x in mr.get("topMetadataItems", [])
                    ]
                    bottom_meta = [
                        "".join(r.get("text", "") for r in x.get("runs", []))
                        for x in mr.get("bottomMetadataItems", [])
                    ]
                    desc_snip = "".join(
                        r.get("text", "") for r in mr.get("descriptionSnippet", {}).get("runs", [])
                    )
                    thumbs = mr.get("thumbnail", {}).get("thumbnails", [])
                    thumb_url = thumbs[-1].get("url") if thumbs else f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
                    results.append({
                        "video_id": vid,
                        "url": f"https://www.youtube.com/watch?v={vid}",
                        "title": title,
                        "channel": "YouTube Movies",
                        "channel_verified": True,
                        "is_official_movie": True,
                        "duration": dur or format_duration(dur_sec),
                        "duration_seconds": dur_sec,
                        "views": "",
                        "published": " · ".join(top_meta[:2]),
                        "badges": badges or ["Official Movie"],
                        "snippet": " ".join([desc_snip] + bottom_meta).strip(),
                        "thumbnail_url": f"/api/thumb?v={vid}",
                        "remote_thumbnail_url": thumb_url,
                        "source_bucket": "official",
                    })
            elif "videoRenderer" in obj:
                vr = obj["videoRenderer"]
                vid = vr.get("videoId")
                if vid and vid not in seen:
                    seen.add(vid)
                    title = "".join(r.get("text", "") for r in vr.get("title", {}).get("runs", []))
                    chan = "".join(r.get("text", "") for r in vr.get("ownerText", {}).get("runs", []))
                    dur = vr.get("lengthText", {}).get("simpleText", "")
                    dur_sec = parse_duration_text(dur)
                    views = vr.get("viewCountText", {}).get("simpleText", "")
                    pub = vr.get("publishedTimeText", {}).get("simpleText", "")
                    badges = [
                        b.get("metadataBadgeRenderer", {}).get("label", "")
                        for b in vr.get("badges", [])
                        if b.get("metadataBadgeRenderer", {}).get("label")
                    ]
                    owner_badges = [
                        b.get("metadataBadgeRenderer", {}).get("tooltip", "")
                        for b in vr.get("ownerBadges", [])
                    ]
                    verified = any("verified" in ob.lower() for ob in owner_badges)
                    snippets = vr.get("detailedMetadataSnippets", [])
                    desc_snip = ""
                    if snippets:
                        desc_snip = "".join(
                            r.get("text", "")
                            for r in snippets[0].get("snippetText", {}).get("runs", [])
                        )
                    thumbs = vr.get("thumbnail", {}).get("thumbnails", [])
                    thumb_url = thumbs[-1].get("url") if thumbs else f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
                    is_official = (
                        any("free with ads" in b.lower() or "buy or rent" in b.lower() for b in badges)
                        or chan.lower() == "youtube movies"
                    )
                    if title:
                        results.append({
                            "video_id": vid,
                            "url": f"https://www.youtube.com/watch?v={vid}",
                            "title": title,
                            "channel": chan,
                            "channel_verified": verified,
                            "is_official_movie": is_official,
                            "duration": dur,
                            "duration_seconds": dur_sec,
                            "views": views,
                            "published": pub,
                            "badges": badges,
                            "snippet": desc_snip,
                            "thumbnail_url": f"/api/thumb?v={vid}",
                            "remote_thumbnail_url": thumb_url,
                            "source_bucket": "official" if is_official else "channel",
                        })
            else:
                for v in obj.values():
                    walk(v)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    walk(yd)
    return results


# Varied query suffixes per page so "Load More" discovers fresh movies across YouTube
_PAGE_EXPANSIONS = {
    1: [
        ("official", "{base}", SP_MOVIES),
        ("channel", "{base} full movie english", SP_LONG_20M),
        ("channel", "{base} full movie hd free", SP_LONG_20M),
        ("ai", "{base} full ai movie", SP_LONG_20M),
        ("official", "{base} free full movie", SP_MOVIES),
    ],
    2: [
        ("official", "{base} classic full movie", SP_MOVIES),
        ("channel", "{base} full length movie 2024", SP_LONG_20M),
        ("channel", "{base} full length movie 2025", SP_LONG_20M),
        ("ai", "{base} ai generated movie film", SP_LONG_20M),
        ("channel", "{base} full movie 4k", SP_LONG_20M),
    ],
    3: [
        ("official", "{base} thriller drama movie", SP_MOVIES),
        ("channel", "{base} indie full movie free", SP_LONG_20M),
        ("channel", "{base} full movie 2026", SP_LONG_20M),
        ("ai", "{base} sora kling runway ai film", SP_LONG_20M),
        ("channel", "{base} cult classic full movie", SP_LONG_20M),
    ],
    4: [
        ("official", "{base} adventure mystery movie", SP_MOVIES),
        ("channel", "{base} complete movie english hd", SP_LONG_20M),
        ("channel", "{base} feature film full", SP_LONG_20M),
        ("ai", "{base} ai cinema sci-fi fantasy movie", SP_LONG_20M),
        ("channel", "{base} movie central full movie", SP_LONG_20M),
    ],
}


def search_movies(
    query: str = "",
    genre: str = "",
    source: str = "all",
    min_duration_sec: int = 1200,
    limit: int = 60,
    page: int = 1,
) -> dict[str, Any]:
    """
    Search YouTube for available movies across both official/licensed catalogs
    and full-length channel uploads (including AI-generated movies), then classify each.
    Supports pagination (`page=1..4+`) for loading additional unique movies.
    """
    base_terms = " ".join(x for x in [query.strip(), genre.strip()] if x).strip()
    page_num = max(1, int(page))
    templates = _PAGE_EXPANSIONS.get(page_num)
    if not templates:
        # Beyond page 4, generate year-sliced expansions
        year = max(1980, 2027 - page_num)
        templates = [
            ("official", f"{{base}} movie {year}", SP_MOVIES),
            ("channel", f"{{base}} full movie {year}", SP_LONG_20M),
            ("channel", f"{{base}} free movie {year} hd", SP_LONG_20M),
            ("ai", f"{{base}} ai movie part {page_num}", SP_LONG_20M),
        ]

    tasks: list[tuple[str, str | None, int]] = []
    per_task_limit = max(18, (limit // 2) + 6)

    for kind, tmpl, sp in templates:
        if source == "official" and kind != "official":
            continue
        if source == "channels" and kind == "official":
            continue
        if kind == "ai" and "ai" in base_terms.lower():
            continue
        q_str = tmpl.format(base=base_terms or "action sci-fi").strip()
        tasks.append((q_str, sp, per_task_limit))

    if not tasks:
        tasks.append((f"{base_terms} full movie".strip(), SP_LONG_20M, limit))

    buckets: list[list[dict[str, Any]]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(6, len(tasks))) as pool:
        futs = [pool.submit(_fetch_search_page, q, sp, lim) for q, sp, lim in tasks]
        for fut in futs:
            try:
                buckets.append(fut.result())
            except Exception:
                buckets.append([])

    merged: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    max_len = max((len(b) for b in buckets), default=0)

    for idx in range(max_len):
        for b in buckets:
            if idx >= len(b):
                continue
            item = b[idx]
            vid = item["video_id"]
            if vid in seen_ids:
                continue
            dur_s = item.get("duration_seconds", 0)
            if dur_s > 0 and dur_s < min_duration_sec and not item.get("is_official_movie"):
                continue
            seen_ids.add(vid)
            item["classification"] = classify_movie(item)
            merged.append(item)
            if len(merged) >= limit:
                break
        if len(merged) >= limit:
            break

    counts = {
        "total": len(merged),
        "real": sum(1 for m in merged if m["classification"]["verdict"] == "real"),
        "ai": sum(1 for m in merged if m["classification"]["verdict"] == "ai"),
        "uncertain": sum(1 for m in merged if m["classification"]["verdict"] == "uncertain"),
    }
    return {
        "query": query,
        "genre": genre,
        "source": source,
        "page": page_num,
        "has_more": page_num < 8,
        "counts": counts,
        "movies": merged,
    }


def _detect_synthetic_disclosure(initial_data: dict) -> bool:
    """Check ytInitialData engagementPanels for YouTube's Altered or Synthetic Content disclosure."""
    for ep in initial_data.get("engagementPanels", []):
        renderer = ep.get("engagementPanelSectionListRenderer", {})
        pid = renderer.get("panelIdentifier") or renderer.get("targetId") or ""
        if pid == "engagement-panel-structured-description":
            dump = json.dumps(renderer).lower()
            if (
                "altered or synthetic content" in dump
                or "how this content was made" in dump
                or "sound or visuals were significantly edited or digitally generated" in dump
            ):
                return True
    return False


def _extract_transcript_excerpt(player_resp: dict, max_chars: int = 2500) -> dict[str, Any]:
    """Fetch a compact transcript excerpt (first ~2500 chars) for AI script analysis."""
    caps = (
        player_resp.get("captions", {})
        .get("playerCaptionsTracklistRenderer", {})
        .get("captionTracks", [])
    )
    if not caps:
        return {"available": False, "excerpt": "", "language": None}

    track = next((t for t in caps if t.get("languageCode", "").startswith("en")), caps[0])
    base_url = track.get("baseUrl")
    if not base_url:
        return {"available": False, "excerpt": "", "language": None}

    try:
        xml_bytes = http_get(base_url, headers={"User-Agent": IOS_UA}, timeout=10)
        root = ET.fromstring(xml_bytes.decode("utf-8", errors="replace"))
        chunks = []
        total_len = 0
        for tag in ("p", "text"):
            for elem in root.iter(tag):
                txt = unescape("".join(elem.itertext())).strip().replace("\n", " ")
                if txt:
                    chunks.append(txt)
                    total_len += len(txt) + 1
                    if total_len >= max_chars:
                        break
            if chunks:
                break
        return {
            "available": bool(chunks),
            "language": track.get("languageCode"),
            "kind": track.get("kind", "manual"),
            "excerpt": " ".join(chunks)[:max_chars],
        }
    except Exception:
        return {"available": False, "excerpt": "", "language": None}


def _extract_storyboard_urls(player_resp: dict, max_sheets: int = 2) -> list[str]:
    """Extract up to `max_sheets` storyboard sheet URLs for visual AI inspection."""
    sb_spec = (
        player_resp.get("storyboards", {})
        .get("playerStoryboardSpecRenderer", {})
        .get("spec", "")
    )
    if not sb_spec:
        return []
    parts = sb_spec.split("|")
    if len(parts) < 2:
        return []
    base_url = parts[0]
    lvl_idx = len(parts) - 2
    lvl_fields = parts[-1].split("#")
    if len(lvl_fields) < 8:
        return []
    sigh = lvl_fields[-1].replace("rs$", "rs=")
    urls = []
    for idx in range(max_sheets):
        urls.append(base_url.replace("$L", str(lvl_idx)).replace("$N", f"M{idx}") + "&" + sigh)
    return urls


def inspect_video(url_or_id: str) -> dict[str, Any]:
    """
    Deeply inspect a single YouTube video: full description, keywords/tags,
    official synthetic content disclosure, transcript excerpt, storyboard URLs,
    and updated heuristic classification.
    """
    video_id = extract_video_id(url_or_id)
    watch_url = f"https://www.youtube.com/watch?v={video_id}"
    html = http_get(watch_url, headers=WEB_HEADERS, timeout=15).decode("utf-8", errors="replace")

    api_key_m = re.search(r'"INNERTUBE_API_KEY":\s*"([a-zA-Z0-9_-]+)"', html)
    api_key = api_key_m.group(1) if api_key_m else ""
    vd_m = re.search(r'"VISITOR_DATA":\s*"([^"]+)"', html)
    visitor_data = vd_m.group(1) if vd_m else ""
    initial_data = _extract_yt_initial_data(html)

    player_resp: dict[str, Any] = {}
    if api_key:
        client_ctx = {
            "clientName": "IOS",
            "clientVersion": IOS_VERSION,
            "deviceMake": "Apple",
            "deviceModel": "iPhone16,2",
            "osName": "iPhone",
            "osVersion": "18.3.2.22D82",
            "hl": "en",
            "gl": "US",
        }
        if visitor_data:
            client_ctx["visitorData"] = visitor_data
        try:
            player_resp = http_post_json(
                f"https://www.youtube.com/youtubei/v1/player?key={api_key}",
                {
                    "context": {"client": client_ctx},
                    "videoId": video_id,
                    "contentCheckOk": True,
                    "racyCheckOk": True,
                },
                headers={"User-Agent": IOS_UA},
                timeout=12,
            )
        except Exception:
            player_resp = {}

    vd = player_resp.get("videoDetails", {})
    duration_sec = int(vd.get("lengthSeconds") or 0)
    description = vd.get("shortDescription", "")
    keywords = vd.get("keywords", []) or []
    thumbs = vd.get("thumbnail", {}).get("thumbnails", [])
    best_thumb = thumbs[-1].get("url") if thumbs else f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"

    has_synthetic = _detect_synthetic_disclosure(initial_data)
    transcript = _extract_transcript_excerpt(player_resp)
    storyboard_urls = _extract_storyboard_urls(player_resp, max_sheets=2)

    # Detect publish date & likes from structured description panel
    publish_date = None
    likes = None
    for ep in initial_data.get("engagementPanels", []):
        renderer = ep.get("engagementPanelSectionListRenderer", {})
        if (renderer.get("panelIdentifier") or renderer.get("targetId")) == "engagement-panel-structured-description":
            items = (
                renderer.get("content", {})
                .get("structuredDescriptionContentRenderer", {})
                .get("items", [])
            )
            for item in items:
                hdr = item.get("videoDescriptionHeaderRenderer", {})
                if hdr:
                    publish_date = hdr.get("publishDate", {}).get("simpleText")
                    for fact in hdr.get("factoid", []):
                        fr = fact.get("factoidRenderer", {})
                        if fr.get("label", {}).get("simpleText", "").lower() == "likes":
                            likes = fr.get("value", {}).get("simpleText")

    is_official = (vd.get("author", "").lower() == "youtube movies") or ("free with ads" in html.lower() and "yt-movies" in html.lower())

    item = {
        "video_id": video_id,
        "url": watch_url,
        "title": vd.get("title", ""),
        "channel": vd.get("author", ""),
        "channel_id": vd.get("channelId", ""),
        "channel_verified": False,
        "is_official_movie": is_official,
        "duration": format_duration(duration_sec),
        "duration_seconds": duration_sec,
        "views": f"{int(vd.get('viewCount') or 0):,} views" if vd.get("viewCount") else "",
        "likes": likes,
        "published": publish_date or "",
        "description": description,
        "keywords": keywords[:25],
        "thumbnail_url": f"/api/thumb?v={video_id}",
        "remote_thumbnail_url": best_thumb,
        "storyboard_urls": storyboard_urls,
        "has_synthetic_disclosure": has_synthetic,
        "transcript": transcript,
        "deep_inspected": True,
    }
    item["classification"] = classify_movie(item)
    return item

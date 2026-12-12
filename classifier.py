"""
Heuristic classifier distinguishing Real (human-made) movies from AI-generated movies
on YouTube using official synthetic-content disclosures, generator signatures,
distributor/studio verification, production credits, and title/channel signals.
"""

import re
from typing import Any

# Known licensed / official movie distributor channels (lowercase substrings)
LICENSED_MOVIE_CHANNELS = {
    "youtube movies",
    "movie central",
    "filmrise",
    "popcornflix",
    "janson tv",
    "dzango movies",
    "maverick movies",
    "shout! studios",
    "shout! factory",
    "paramount movies",
    "warner bros",
    "universal pictures",
    "sony pictures",
    "lionsgate",
    "mgm",
    "miramax",
    "gravitas ventures",
    "samuel goldwyn",
    "korean classic film",
    "mosfilm",
    "timeless classic movies",
    "classic cinema",
    "cult cinema classics",
    "pizzaflix",
    "fawesome",
    "stardust",
    "encore+",
    "kings of horror",
    "screambox",
    "alter",
    "dust",
    "omeleto",
    "idream",
    "goldmines",
    "shemaroo",
    "rajshri",
    "ultra movie parlour",
    "pen movies",
    "aditya movies",
    "cinedigm",
    "screenbound",
    "samuel goldwyn films",
    "v movies",
    "free movies",
    "wu tang collection",
    "midnight pulp",
    "retrocrush",
    "asiancrush",
    "grjngo",
    "artflix",
    "bjgtjme",
    "fight area",
    "b4u movies",
    "eros now",
    "zee studios",
    "t-series",
}

# Explicit AI film / movie declarations
EXPLICIT_AI_PATTERNS = [
    (r"\b(?:full\s+)?ai\s+(?:generated\s+)?(?:movie|film|feature|cinema|sci-?fi|fantasy|horror|thriller|action|anime|animation)\b", "Explicit AI film label"),
    (r"\b(?:movie|film)\s+(?:made|created|generated)\s+(?:with|by|using)\s+ai\b", "Declares made with AI"),
    (r"\bai[-\s]generated\b", "AI-generated label"),
    (r"\b100%\s*ai\b", "100% AI claim"),
    (r"\bgenerative\s+ai\b", "Generative AI mention"),
    (r"#(?:aimovie|aifilm|aigenerated|aicinema|soraai|klingai|runwaygen3|veo3|veo2)\b", "AI film hashtag"),
]

# Specific AI video / image / voice generation tools
AI_TOOL_PATTERNS = [
    (r"\b(?:openai\s+)?sora\s*(?:2|ai)?\b", "Sora"),
    (r"\brunway\s*(?:ml|gen-?[234])\b", "Runway"),
    (r"\bkling\s*(?:ai|1\.[56]|2\.0)?\b", "Kling AI"),
    (r"\b(?:google\s+)?veo\s*[23]\b", "Google Veo"),
    (r"\bmidjourney\b", "Midjourney"),
    (r"\bhailuo\s*(?:ai)?\b", "Hailuo AI"),
    (r"\bminimax\b", "MiniMax"),
    (r"\bluma\s*(?:ai|dream\s*machine|ray)\b", "Luma Dream Machine"),
    (r"\bpika\s*(?:labs|art|1\.5|2\.0)\b", "Pika"),
    (r"\beleven\s*labs\b", "ElevenLabs"),
    (r"\bsuno\s*(?:ai)?\b", "Suno AI"),
    (r"\budio\b", "Udio"),
    (r"\bcomfyui\b", "ComfyUI"),
    (r"\bstable\s*diffusion\b", "Stable Diffusion"),
    (r"\bwan\s*2\.[12]\b", "Wan Video"),
    (r"\bseedance\b", "Seedance"),
    (r"\bhiggsfield\b", "Higgsfield"),
    (r"\bheygen\b", "HeyGen"),
    (r"\bkrea\s*ai\b", "Krea AI"),
    (r"\bflux\s*(?:pro|dev|schnell|ai)\b", "Flux"),
    (r"\bchatgpt\b|\bclaude\b|\bgemini\b", "LLM script credit"),
]

# AI channel name patterns
AI_CHANNEL_PATTERNS = [
    r"\bai\s*(?:cinema|movies?|films?|studios?|pictures|visions?|chronicles|worlds?|stories|shorts|lab|labs|media|productions?)\b",
    r"\b(?:synthetic|neural|prompt|generative|cyber)\s*(?:cinema|films?|movies?|studios?)\b",
    r"\b(?:sora|kling|runway|veo|midjourney)\b",
]

# Clickbait / synthetic concept or vertical-drama slop patterns
SYNTHETIC_STYLE_PATTERNS = [
    (r"\b(?:concept\s+trailer|ai\s+trailer|fan\s+made\s+ai|ai\s+remake|ai\s+reimagined)\b", "AI concept/remake phrasing"),
    (r"\bunreal\s+engine\s+5\b", "Unreal Engine 5 / CGI render"),
    (r"\b(?:billionaire|homeless\s+girl|ceo's|mafia\s+boss|rejected\s+him|walk\s+again)\b.*\bfull\s+movie\b", "Synthetic/viral drama compilation pattern"),
]

# Real human production credit markers
REAL_CREDIT_PATTERNS = [
    (r"\bdirected\s+by\b", "Director credit"),
    (r"\bstarring\b|\bcast\s*:", "Cast credits"),
    (r"\bwritten\s+by\b|\bscreenplay\s+by\b|\bproduced\s+by\b", "Production crew credits"),
    (r"\bimdb\.com/title/tt\d+\b|\bimdb\b", "IMDb reference"),
    (r"\b(?:rated\s+(?:pg-13|pg|r|g|nc-17)|\(pg-13\)|\(pg\)|\(r\))\b", "MPAA rating"),
    (r"\b(?:distributed\s+by|licensed\s+by|all\s+rights\s+reserved|©\s*(?:19\d\d|20[0-2]\d))\b", "Studio copyright/licensing"),
]


def _find_release_year(text: str) -> int | None:
    """Detect a theatrical release year in parentheses/brackets or standalone (1920-2022)."""
    matches = re.findall(r"[\(\[]\s*(19[2-9]\d|20[0-2]\d)\s*[\)\]]", text)
    if matches:
        return int(matches[0])
    bare = re.findall(r"\b(19[2-9]\d|200\d|201\d|202[0-2])\b", text)
    if bare:
        return int(bare[0])
    return None


def _is_uploaded_pre_ai(published: str) -> int | None:
    """Return years ago if video was uploaded >= 4 years ago (before 2023 AI video tools)."""
    if not published:
        return None
    m = re.search(r"(\d+)\s+years?\s+ago", published.lower())
    if m:
        yrs = int(m.group(1))
        if yrs >= 4:
            return yrs
    ym = re.search(r"\b(200\d|201\d|202[0-2])\b", published)
    if ym:
        return 2026 - int(ym.group(1))
    return None


def classify_movie(item: dict[str, Any]) -> dict[str, Any]:
    """
    Classify a YouTube movie dict into verdict ('real' | 'ai' | 'uncertain'),
    confidence (0-99), ai_score (-100..+100), and detailed signal breakdown.
    """
    title = item.get("title") or ""
    channel = item.get("channel") or ""
    description = item.get("description") or item.get("snippet") or ""
    keywords = " ".join(item.get("keywords") or [])
    badges = [b.lower() for b in (item.get("badges") or [])]

    title_l = title.lower()
    channel_l = channel.lower()
    full_text_l = f"{title}\n{description}\n{keywords}".lower()

    signals: list[dict[str, Any]] = []
    score = 0  # Positive => AI-generated, Negative => Real / Human-made

    # 1. YouTube official "Altered or synthetic content" disclosure
    if item.get("has_synthetic_disclosure"):
        score += 90
        signals.append({
            "label": "YouTube Synthetic Content Disclosure",
            "impact": +90,
            "direction": "ai",
            "detail": "Creator or YouTube flagged this video as 'Altered or synthetic content'.",
        })

    # 2. Official YouTube Movie / Free with ads badge
    is_official_movie = (
        item.get("is_official_movie")
        or "free with ads" in badges
        or "buy or rent" in badges
        or channel_l == "youtube movies"
    )
    if is_official_movie:
        score -= 75
        signals.append({
            "label": "Official YouTube Movies Catalog",
            "impact": -75,
            "direction": "real",
            "detail": "Listed in YouTube's official Movies storefront / Free with ads catalog.",
        })

    # 3. Explicit AI film declarations in title/description/tags
    explicit_hits = []
    for pat, label in EXPLICIT_AI_PATTERNS:
        if re.search(pat, title_l, re.I):
            explicit_hits.append(f"{label} (in title)")
        elif re.search(pat, full_text_l, re.I):
            explicit_hits.append(f"{label} (in description/tags)")
    if explicit_hits:
        in_title = any("(in title)" in h for h in explicit_hits)
        weight = 70 if in_title else 50
        score += weight
        signals.append({
            "label": "Explicit AI Movie Declaration",
            "impact": +weight,
            "direction": "ai",
            "detail": "; ".join(explicit_hits[:3]),
        })

    # 4. AI generator tool mentions (Sora, Kling, Runway, Veo, Midjourney, etc.)
    found_tools = []
    for pat, tool_name in AI_TOOL_PATTERNS:
        if re.search(pat, full_text_l, re.I):
            found_tools.append(tool_name)
    if found_tools:
        # Don't let a single LLM mention alone outweigh a licensed film unless paired with video tools
        video_tools = [t for t in found_tools if t != "LLM script credit"]
        if video_tools:
            weight = min(75, 45 + 10 * (len(video_tools) - 1))
            score += weight
            signals.append({
                "label": f"AI Video Tools: {', '.join(video_tools[:4])}",
                "impact": +weight,
                "direction": "ai",
                "detail": f"Mentions generative AI tools in metadata: {', '.join(video_tools)}.",
            })
        else:
            score += 15
            signals.append({
                "label": "AI Script/LLM Mention",
                "impact": +15,
                "direction": "ai",
                "detail": "Mentions an LLM tool in description/tags.",
            })

    # 5. AI-focused channel name
    ai_channel_match = any(re.search(pat, channel_l, re.I) for pat in AI_CHANNEL_PATTERNS)
    if ai_channel_match:
        score += 40
        signals.append({
            "label": "AI-Themed Channel Name",
            "impact": +40,
            "direction": "ai",
            "detail": f"Channel '{channel}' matches AI cinema/studio naming patterns.",
        })

    # 6. Synthetic / clickbait style indicators
    for pat, label in SYNTHETIC_STYLE_PATTERNS:
        if re.search(pat, title_l, re.I):
            score += 30
            signals.append({
                "label": label,
                "impact": +30,
                "direction": "ai",
                "detail": f"Title matches synthetic/viral pattern: {label}.",
            })
            break

    # 7. Known licensed / studio movie channel
    matched_distributor = None
    for dist in LICENSED_MOVIE_CHANNELS:
        if dist in channel_l:
            matched_distributor = dist
            break
    if matched_distributor and not ai_channel_match:
        score -= 55
        signals.append({
            "label": "Licensed Movie Channel",
            "impact": -55,
            "direction": "real",
            "detail": f"Published by recognized movie distributor channel '{channel}'.",
        })

    # 8. Pre-2023 release year in title or pre-AI YouTube upload date
    rel_year = _find_release_year(title)
    if rel_year and rel_year <= 2022 and not explicit_hits:
        score -= 40
        signals.append({
            "label": f"Pre-AI Release Year ({rel_year})",
            "impact": -40,
            "direction": "real",
            "detail": f"Title references release year {rel_year}, predating generative AI film tools.",
        })

    pre_ai_yrs = _is_uploaded_pre_ai(item.get("published") or "")
    if pre_ai_yrs is not None:
        score -= 50
        signals.append({
            "label": f"Uploaded {pre_ai_yrs}+ Years Ago",
            "impact": -50,
            "direction": "real",
            "detail": "Uploaded before generative AI movie tools existed (pre-2023).",
        })

    # 8b. Classic / retro / full-length archive cinema patterns
    if (
        not explicit_hits
        and not found_tools
        and not ai_channel_match
        and re.search(r"\b(?:classic|retro|vintage|b-movie|noir|silent\s+film|public\s+domain|full\s+length\s+classic)\b", f"{title_l} {channel_l}")
    ):
        score -= 28
        signals.append({
            "label": "Classic / Archive Cinema",
            "impact": -28,
            "direction": "real",
            "detail": "Labeled as classic, retro, or archive cinema with no synthetic indicators.",
        })

    # 9. Production credits (Director, Cast, IMDb, MPAA rating, Copyright)
    credit_hits = []
    for pat, label in REAL_CREDIT_PATTERNS:
        if re.search(pat, full_text_l, re.I):
            credit_hits.append(label)
    if credit_hits:
        weight = min(40, 15 + 10 * (len(credit_hits) - 1))
        score -= weight
        signals.append({
            "label": "Human Production Credits",
            "impact": -weight,
            "direction": "real",
            "detail": f"Found {', '.join(credit_hits[:4])} in title/description.",
        })

    # 10. Verified YouTube channel badge (when no AI signals)
    if item.get("channel_verified") and not ai_channel_match and not explicit_hits:
        score -= 15
        signals.append({
            "label": "Verified YouTube Channel",
            "impact": -15,
            "direction": "real",
            "detail": f"'{channel}' has a verified YouTube channel badge.",
        })

    # 11. Feature-length runtime (65+ min) with zero AI signals
    duration_sec = int(item.get("duration_seconds") or 0)
    if duration_sec >= 3900 and score <= 0 and not explicit_hits and not found_tools:
        score -= 18
        signals.append({
            "label": "Feature-Length Runtime (65+ min)",
            "impact": -18,
            "direction": "real",
            "detail": "Full feature-length runtime with no AI generator or synthetic indicators.",
        })

    # 12. Check for "2025/2026" + "4K" + "Full Movie" with no credits on unverified channel (mild suspicion)
    if (
        re.search(r"\b202[56]\b", title_l)
        and re.search(r"\b4k\b", title_l)
        and not credit_hits
        and not matched_distributor
        and not is_official_movie
        and not explicit_hits
    ):
        score += 18
        signals.append({
            "label": "Unverified 4K 2025/2026 Upload",
            "impact": +18,
            "direction": "ai",
            "detail": "Recent 4K full-movie upload with no studio/cast credits; common for AI-generated films.",
        })

    # Clamp score and compute verdict + confidence
    clamped = max(-100, min(100, score))

    if clamped >= 25:
        verdict = "ai"
        confidence = min(99, 55 + int(clamped * 0.44))
    elif clamped <= -20:
        verdict = "real"
        confidence = min(99, 55 + int(abs(clamped) * 0.44))
    else:
        verdict = "uncertain"
        confidence = max(40, 60 - abs(clamped))

    if not signals:
        signals.append({
            "label": "Limited Search Metadata",
            "impact": 0,
            "direction": "neutral",
            "detail": "Click 'Inspect Signals' to fetch full description, tags, synthetic disclosure, and optional AI vision check.",
        })

    return {
        "verdict": verdict,
        "confidence": confidence,
        "ai_score": clamped,
        "signals": signals,
        "source_method": "deep_metadata" if item.get("deep_inspected") else "search_heuristics",
    }

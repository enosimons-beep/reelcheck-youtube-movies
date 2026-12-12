"""
Optional multimodal AI Visual + Transcript analyzer using Gemini or OpenAI REST APIs
(zero external dependencies — Python stdlib urllib only).
"""

import base64
import json
import os
import urllib.error
import urllib.request
from typing import Any

from youtube_client import WEB_HEADERS, http_get

ANALYSIS_PROMPT = """You are a film forensics expert distinguishing REAL (human-made live-action or traditional CGI/animation) movies from AI-GENERATED movies (made with Sora, Runway, Kling, Veo, Midjourney, Hailuo, Pika, ElevenLabs, etc.) on YouTube.

Analyze the provided video metadata, transcript excerpt, cover thumbnail, and storyboard contact-sheet frames (if attached).

Look for:
1. Visual cues in the thumbnail and storyboard frames: consistent human actors & camera framing vs. AI morphing/plastic skin/hyper-symmetrical Midjourney aesthetics/inconsistent character faces across shots/static panning stills.
2. Transcript & narration cues: natural multi-character movie dialogue vs. continuous AI-narrated voiceover or repetitive LLM storytelling tropes.
3. Metadata cues: real cast/director/studio credits vs. AI tool mentions or uncredited 2025/2026 4K uploads.

Return ONLY valid JSON matching this exact schema:
{
  "verdict": "real" | "ai" | "uncertain",
  "confidence": 0-99,
  "summary": "2-sentence plain-English conclusion.",
  "visual_findings": ["short bullet 1", "short bullet 2"],
  "transcript_findings": ["short bullet 1", "short bullet 2"]
}
"""


def _fetch_image_b64(url: str) -> str | None:
    try:
        raw = http_get(url, headers=WEB_HEADERS, timeout=10)
        if len(raw) > 4_000_000:
            return None
        return base64.b64encode(raw).decode("ascii")
    except Exception:
        return None


def _build_context_text(video_data: dict[str, Any]) -> str:
    tr = video_data.get("transcript") or {}
    excerpt = tr.get("excerpt") or "(No captions available)"
    desc = (video_data.get("description") or "")[:1500]
    kws = ", ".join((video_data.get("keywords") or [])[:20])
    return (
        f"Title: {video_data.get('title', '')}\n"
        f"Channel: {video_data.get('channel', '')}\n"
        f"Duration: {video_data.get('duration', '')}\n"
        f"Published: {video_data.get('published', '')}\n"
        f"YouTube Synthetic Disclosure Flag: {video_data.get('has_synthetic_disclosure', False)}\n"
        f"Tags: {kws}\n"
        f"Description:\n{desc}\n\n"
        f"Transcript Excerpt:\n{excerpt[:1800]}"
    )


def _extract_json_block(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1]
        if cleaned.endswith("```"):
            cleaned = cleaned.rsplit("```", 1)[0]
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1:
        cleaned = cleaned[start : end + 1]
    return json.loads(cleaned)


def analyze_with_ai(
    video_data: dict[str, Any],
    provider: str = "gemini",
    api_key: str = "",
) -> dict[str, Any]:
    """Run multimodal visual + transcript analysis via Gemini or OpenAI."""
    provider = (provider or "gemini").lower().strip()
    key = api_key.strip()
    if not key:
        key = os.environ.get("GEMINI_API_KEY", "") if provider == "gemini" else os.environ.get("OPENAI_API_KEY", "")
    if not key:
        raise ValueError(
            f"No {provider.upper()} API key configured. Open 'AI Analysis Settings' to enter a key, "
            f"or set {provider.upper()}_API_KEY in the environment."
        )

    # Collect cover thumbnail + first storyboard sheet for visual inspection
    image_urls = []
    remote_thumb = video_data.get("remote_thumbnail_url") or video_data.get("thumbnail_url")
    if remote_thumb and remote_thumb.startswith("http"):
        image_urls.append(remote_thumb)
    elif video_data.get("video_id"):
        image_urls.append(f"https://i.ytimg.com/vi/{video_data['video_id']}/hqdefault.jpg")
    for sb in (video_data.get("storyboard_urls") or [])[:1]:
        image_urls.append(sb)

    images_b64 = [b for u in image_urls if (b := _fetch_image_b64(u))]
    context_text = _build_context_text(video_data)

    if provider == "gemini":
        parts: list[dict[str, Any]] = [
            {"text": ANALYSIS_PROMPT + "\n\n---\nVIDEO DATA:\n" + context_text}
        ]
        for b64 in images_b64:
            parts.append({"inline_data": {"mime_type": "image/jpeg", "data": b64}})

        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={key}"
        payload = {
            "contents": [{"parts": parts}],
            "generationConfig": {
                "temperature": 0.2,
                "responseMimeType": "application/json",
            },
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="replace")[:300]
            raise RuntimeError(f"Gemini API error ({e.code}): {err_body}")

        raw_text = (
            data.get("candidates", [{}])[0]
            .get("content", {})
            .get("parts", [{}])[0]
            .get("text", "")
        )
        parsed = _extract_json_block(raw_text)
        parsed["provider"] = "gemini-2.5-flash"
        parsed["images_analyzed"] = len(images_b64)
        return parsed

    elif provider == "openai":
        content: list[dict[str, Any]] = [
            {"type": "text", "text": ANALYSIS_PROMPT + "\n\n---\nVIDEO DATA:\n" + context_text}
        ]
        for b64 in images_b64:
            content.append({
                "type": "image_url",
                "image_url": {"url": f"data:image/jpeg;base64,{b64}", "detail": "low"},
            })

        payload = {
            "model": "gpt-4o-mini",
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "user", "content": content}],
        }
        req = urllib.request.Request(
            "https://api.openai.com/v1/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="replace")[:300]
            raise RuntimeError(f"OpenAI API error ({e.code}): {err_body}")

        raw_text = data["choices"][0]["message"]["content"]
        parsed = _extract_json_block(raw_text)
        parsed["provider"] = "gpt-4o-mini"
        parsed["images_analyzed"] = len(images_b64)
        return parsed

    raise ValueError(f"Unsupported AI provider: {provider}. Use 'gemini' or 'openai'.")

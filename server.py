#!/usr/bin/env python3
"""
ReelCheck — YouTube Movie Finder & AI-Generated Film Detector
Zero-dependency HTTP server serving the web UI and live YouTube search/inspection APIs.
"""

import argparse
import json
import mimetypes
import os
import urllib.parse
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re

from ai_analyzer import analyze_with_ai
from youtube_client import WEB_HEADERS, http_get, inspect_video, search_movies

STATIC_DIR = Path(__file__).parent / "static"
VIDEO_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{11}$")


@lru_cache(maxsize=400)
def _fetch_thumbnail_bytes(video_id: str) -> bytes | None:
    """Fetch a YouTube video thumbnail server-side and cache it in memory."""
    for name in ("hqdefault.jpg", "mqdefault.jpg", "default.jpg"):
        url = f"https://i.ytimg.com/vi/{video_id}/{name}"
        try:
            data = http_get(url, headers=WEB_HEADERS, timeout=8)
            if data and len(data) > 500:
                return data
        except Exception:
            continue
    return None


class ReelCheckHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:
        # Compact access log
        print(f"[ReelCheck] {self.address_string()} - {format % args}", flush=True)

    def _send_json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _serve_static(self, rel_path: str) -> None:
        if rel_path in ("", "/"):
            rel_path = "index.html"
        rel_path = rel_path.lstrip("/")
        target = (STATIC_DIR / rel_path).resolve()
        if not str(target).startswith(str(STATIC_DIR.resolve())) or not target.is_file():
            self.send_error(404, "Not Found")
            return
        ctype, _ = mimetypes.guess_type(str(target))
        data = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path == "/api/thumb":
            vid = qs.get("v", [""])[0].strip()
            if not VIDEO_ID_RE.match(vid):
                self.send_error(400, "Invalid video ID")
                return
            img = _fetch_thumbnail_bytes(vid)
            if not img:
                self.send_error(404, "Thumbnail not found")
                return
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(img)))
            self.send_header("Cache-Control", "public, max-age=3600")
            self.end_headers()
            self.wfile.write(img)
            return

        if path == "/api/health":
            self._send_json({
                "status": "ok",
                "has_env_gemini": bool(os.environ.get("GEMINI_API_KEY")),
                "has_env_openai": bool(os.environ.get("OPENAI_API_KEY")),
            })
            return

        if path == "/api/search":
            try:
                query = qs.get("q", [""])[0]
                genre = qs.get("genre", [""])[0]
                source = qs.get("source", ["all"])[0]
                min_dur = int(qs.get("min_duration", ["1200"])[0])
                limit = min(120, max(10, int(qs.get("limit", ["60"])[0])))
                page = max(1, int(qs.get("page", ["1"])[0]))
                result = search_movies(
                    query=query,
                    genre=genre,
                    source=source,
                    min_duration_sec=min_dur,
                    limit=limit,
                    page=page,
                )
                self._send_json(result)
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=500)
            return

        if path == "/api/inspect":
            video = qs.get("v", [""])[0].strip()
            if not video:
                self._send_json({"error": "Missing 'v' parameter (YouTube URL or video ID)."}, status=400)
                return
            try:
                result = inspect_video(video)
                self._send_json(result)
            except ValueError as exc:
                self._send_json({"error": str(exc)}, status=400)
            except Exception as exc:
                self._send_json({"error": f"Failed to inspect video: {exc}"}, status=500)
            return

        self._serve_static(path)

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/analyze-ai":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
                body = json.loads(raw)
                video_id = body.get("video_id", "").strip()
                provider = body.get("provider", "gemini")
                api_key = body.get("api_key", "")
                video_data = body.get("video_data")

                if not video_data:
                    if not video_id:
                        self._send_json({"error": "Missing video_id or video_data."}, status=400)
                        return
                    video_data = inspect_video(video_id)

                analysis = analyze_with_ai(video_data, provider=provider, api_key=api_key)
                self._send_json({
                    "video_id": video_data.get("video_id"),
                    "ai_analysis": analysis,
                })
            except ValueError as exc:
                self._send_json({"error": str(exc)}, status=400)
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=500)
            return

        self.send_error(404, "Not Found")


def main() -> None:
    default_port = int(os.environ.get("PORT", "8765"))
    parser = argparse.ArgumentParser(description="ReelCheck YouTube Movie Finder Server")
    parser.add_argument("--host", default="0.0.0.0", help="Bind host (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=default_port, help="Port (default: $PORT or 8765)")
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), ReelCheckHandler)
    print(f"ReelCheck running at http://localhost:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()

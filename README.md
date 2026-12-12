# ReelCheck — YouTube Movie Finder & AI-Generated Film Detector

Search available YouTube movies (official Free-with-Ads catalog + full-length channel uploads) and clearly separate **Real / Human-Made** movies from **AI-Generated** films.

## Features
- **Zero external dependencies**: Pure Python 3.12 standard library backend + vanilla HTML/CSS/JS frontend.
- **Same-origin thumbnail proxy** (`/api/thumb?v=<id>`) with in-memory caching.
- **Multi-page movie loading** (60+ movies per page with **Load More Movies**).
- **Real vs. AI-Generated classification**: Checks YouTube's official *Altered or synthetic content* disclosure, AI generator tool mentions (Sora, Kling, Runway, Veo, Midjourney, Hailuo, Luma, etc.), licensed movie distributor channels, pre-2023 release/upload dates, and production credits.
- **Side-by-Side (Real vs AI) View** & **Forensic Signal Inspector**.
- **Optional Multimodal AI Visual & Transcript Check**: Supports Google Gemini (`gemini-2.5-flash`) or OpenAI (`gpt-4o-mini`) via `GEMINI_API_KEY` / `OPENAI_API_KEY` environment variables or the in-app **AI Vision Key** settings modal.

## Run Locally
```bash
python3 server.py
# Open http://localhost:8765
```

## Deploy to Render
This repository includes a `render.yaml` Blueprint:
1. Push this repository to GitHub.
2. In [Render](https://dashboard.render.com/), click **New + -> Blueprint** (or **New + -> Web Service**) and select this repository.
3. Render automatically detects `render.yaml`, binds to `$PORT`, and runs `python3 server.py`.
4. *(Optional)* Add `GEMINI_API_KEY` or `OPENAI_API_KEY` in Render's **Environment** tab to enable AI visual & transcript checks for all visitors.

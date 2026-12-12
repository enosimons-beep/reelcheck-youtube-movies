(() => {
  const state = {
    query: "",
    genre: "",
    source: "all",
    minDuration: 3600,
    verdictFilter: "all",
    viewMode: "grid", // "grid" | "split"
    page: 1,
    hasMore: true,
    loadingMore: false,
    movies: [],
    loading: false,
    inspectedVideo: null,
    envHealth: { has_env_gemini: false, has_env_openai: false },
  };

  const els = {
    searchForm: document.getElementById("search-form"),
    searchInput: document.getElementById("search-input"),
    sourceSelect: document.getElementById("source-select"),
    durationSelect: document.getElementById("duration-select"),
    searchBtn: document.getElementById("search-btn"),
    genreChips: document.getElementById("genre-chips"),
    verdictTabs: document.getElementById("verdict-tabs"),
    countTotal: document.getElementById("count-total"),
    countReal: document.getElementById("count-real"),
    countAi: document.getElementById("count-ai"),
    countUncertain: document.getElementById("count-uncertain"),
    viewGridBtn: document.getElementById("view-grid-btn"),
    viewSplitBtn: document.getElementById("view-split-btn"),
    statusBanner: document.getElementById("status-banner"),
    resultsArea: document.getElementById("results-area"),
    drawerBackdrop: document.getElementById("drawer-backdrop"),
    drawer: document.getElementById("inspector-drawer"),
    drawerTitle: document.getElementById("drawer-title"),
    drawerBody: document.getElementById("drawer-body"),
    closeDrawerBtn: document.getElementById("close-drawer-btn"),
    openUrlCheckBtn: document.getElementById("open-url-check-btn"),
    urlModal: document.getElementById("url-modal"),
    urlCheckForm: document.getElementById("url-check-form"),
    urlCheckInput: document.getElementById("url-check-input"),
    openSettingsBtn: document.getElementById("open-settings-btn"),
    settingsModal: document.getElementById("settings-modal"),
    settingsForm: document.getElementById("settings-form"),
    aiProviderSelect: document.getElementById("ai-provider-select"),
    aiApiKeyInput: document.getElementById("ai-api-key-input"),
    clearKeyBtn: document.getElementById("clear-key-btn"),
    aiKeyDot: document.getElementById("ai-key-dot"),
    envKeyStatus: document.getElementById("env-key-status"),
  };

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  async function safeJson(resp) {
    const text = await resp.text();
    try {
      return JSON.parse(text);
    } catch {
      throw new Error(`Server returned ${resp.status} ${resp.statusText || ""}`.trim());
    }
  }

  function getAiSettings() {
    return {
      provider: localStorage.getItem("reelcheck_ai_provider") || "gemini",
      apiKey: localStorage.getItem("reelcheck_ai_key") || "",
    };
  }

  function updateAiKeyIndicator() {
    const { apiKey } = getAiSettings();
    const hasAny = Boolean(apiKey || state.envHealth.has_env_gemini || state.envHealth.has_env_openai);
    els.aiKeyDot.classList.toggle("configured", hasAny);
  }

  function showBanner(msg, isError = false) {
    if (!msg) {
      els.statusBanner.classList.add("hidden");
      return;
    }
    els.statusBanner.textContent = msg;
    els.statusBanner.classList.toggle("error", isError);
    els.statusBanner.classList.remove("hidden");
  }

  function verdictLabel(verdict) {
    if (verdict === "real") return "REAL MOVIE";
    if (verdict === "ai") return "AI-GENERATED";
    return "UNCERTAIN";
  }

  function renderSkeletons() {
    const cards = Array.from({ length: 8 }, () => `
      <div class="skeleton-card">
        <div class="skeleton-thumb"></div>
        <div class="skeleton-lines">
          <div class="skeleton-line"></div>
          <div class="skeleton-line short"></div>
        </div>
      </div>
    `).join("");
    els.resultsArea.innerHTML = `<div class="movies-grid">${cards}</div>`;
  }

  function updateCounts() {
    const real = state.movies.filter((m) => m.classification.verdict === "real").length;
    const ai = state.movies.filter((m) => m.classification.verdict === "ai").length;
    const uncertain = state.movies.filter((m) => m.classification.verdict === "uncertain").length;
    els.countTotal.textContent = state.movies.length;
    els.countReal.textContent = real;
    els.countAi.textContent = ai;
    els.countUncertain.textContent = uncertain;
  }

  function renderMovieCard(movie) {
    const cls = movie.classification || { verdict: "uncertain", confidence: 50, signals: [] };
    const v = cls.verdict;
    const topSignals = (cls.signals || []).slice(0, 2);

    const signalHtml = topSignals
      .map((s) => {
        const sc = s.direction === "ai" ? "sig-ai" : s.direction === "real" ? "sig-real" : "";
        return `<span class="sig-tag ${sc}">${escapeHtml(s.label)}</span>`;
      })
      .join("");

    const officialBadge = movie.is_official_movie
      ? `<span class="official-pill">Official Movie</span>`
      : "";

    const metaParts = [
      `<span class="channel-name">${escapeHtml(movie.channel || "YouTube")}${movie.channel_verified ? " ✓" : ""}</span>`,
      movie.views ? `<span>${escapeHtml(movie.views)}</span>` : "",
      movie.published ? `<span>${escapeHtml(movie.published)}</span>` : "",
    ].filter(Boolean);

    return `
      <article class="movie-card verdict-${v}" data-vid="${escapeHtml(movie.video_id)}">
        <div class="thumb-wrap">
          <img src="${escapeHtml(movie.thumbnail_url)}" alt="${escapeHtml(movie.title)}" loading="lazy" />
          <span class="verdict-pill pill-${v}">
            ${verdictLabel(v)}
            <span class="conf">${cls.confidence}%</span>
          </span>
          ${officialBadge}
          ${movie.duration ? `<span class="duration-pill">${escapeHtml(movie.duration)}</span>` : ""}
        </div>
        <div class="card-body">
          <h3 class="movie-title" title="${escapeHtml(movie.title)}">${escapeHtml(movie.title)}</h3>
          <div class="movie-meta">${metaParts.join(" · ")}</div>
          <div class="signal-tags">${signalHtml}</div>
          <div class="card-actions">
            <a class="btn btn-primary" href="${escapeHtml(movie.url)}" target="_blank" rel="noopener noreferrer">Watch on YouTube</a>
            <button type="button" class="btn btn-secondary inspect-btn" data-vid="${escapeHtml(movie.video_id)}">Inspect Signals</button>
          </div>
        </div>
      </article>
    `;
  }

  function renderLoadMoreBar() {
    if (!state.movies.length || !state.hasMore) return "";
    return `
      <div class="load-more-bar">
        <span class="load-more-info">Showing ${state.movies.length} movies</span>
        <button type="button" class="btn btn-secondary" id="load-more-btn" ${state.loadingMore ? "disabled" : ""}>
          ${state.loadingMore ? "Loading more movies..." : "Load More Movies"}
        </button>
      </div>
    `;
  }

  function wireLoadMore() {
    const btn = document.getElementById("load-more-btn");
    if (btn) {
      btn.addEventListener("click", () => runSearch({ append: true }));
    }
  }

  function renderResults() {
    updateCounts();

    if (state.viewMode === "split") {
      const realMovies = state.movies.filter((m) => m.classification.verdict === "real");
      const aiMovies = state.movies.filter((m) => m.classification.verdict === "ai");

      els.resultsArea.innerHTML = `
        <div class="split-layout">
          <div class="split-col split-col-real">
            <div class="split-col-header">
              <h2 class="split-col-title"><span class="dot dot-real"></span> Real / Human-Made Movies</h2>
              <span class="split-col-count">${realMovies.length} found</span>
            </div>
            <div class="split-stack">
              ${realMovies.length ? realMovies.map(renderMovieCard).join("") : `<div class="empty-state"><p>No confirmed real movies in this search yet. Try loading more or inspecting uncertain titles.</p></div>`}
            </div>
          </div>
          <div class="split-col split-col-ai">
            <div class="split-col-header">
              <h2 class="split-col-title"><span class="dot dot-ai"></span> AI-Generated Movies</h2>
              <span class="split-col-count">${aiMovies.length} found</span>
            </div>
            <div class="split-stack">
              ${aiMovies.length ? aiMovies.map(renderMovieCard).join("") : `<div class="empty-state"><p>No AI-generated movies detected in this result set yet. Try clicking Load More Movies.</p></div>`}
            </div>
          </div>
        </div>
        ${renderLoadMoreBar()}
      `;
      wireLoadMore();
      return;
    }

    const filtered = state.verdictFilter === "all"
      ? state.movies
      : state.movies.filter((m) => m.classification.verdict === state.verdictFilter);

    if (!filtered.length) {
      els.resultsArea.innerHTML = `
        <div class="empty-state">
          <h3>No movies match this filter</h3>
          <p>Switch back to "All Available", load more movies, or search another genre.</p>
          <button type="button" class="btn btn-secondary" id="reset-filter-btn">Show All Results</button>
        </div>
        ${renderLoadMoreBar()}
      `;
      const resetBtn = document.getElementById("reset-filter-btn");
      if (resetBtn) {
        resetBtn.addEventListener("click", () => setVerdictFilter("all"));
      }
      wireLoadMore();
      return;
    }

    els.resultsArea.innerHTML = `
      <div class="movies-grid">${filtered.map(renderMovieCard).join("")}</div>
      ${renderLoadMoreBar()}
    `;
    wireLoadMore();
  }

  function setVerdictFilter(verdict) {
    state.verdictFilter = verdict;
    els.verdictTabs.querySelectorAll(".vtab").forEach((btn) => {
      const active = btn.dataset.verdict === verdict;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", String(active));
    });
    if (verdict !== "all" && state.viewMode === "split") {
      setViewMode("grid", false);
    }
    renderResults();
  }

  function setViewMode(mode, shouldRender = true) {
    state.viewMode = mode;
    els.viewGridBtn.classList.toggle("active", mode === "grid");
    els.viewSplitBtn.classList.toggle("active", mode === "split");
    if (shouldRender) renderResults();
  }

  async function runSearch({ append = false } = {}) {
    if (append) {
      if (state.loadingMore || !state.hasMore) return;
      state.loadingMore = true;
      state.page += 1;
      renderResults();
    } else {
      state.loading = true;
      state.page = 1;
      state.hasMore = true;
      els.searchBtn.disabled = true;
      els.searchBtn.textContent = "Searching...";
      showBanner("");
      renderSkeletons();
    }

    const params = new URLSearchParams({
      q: state.query,
      genre: state.genre,
      source: state.source,
      min_duration: String(state.minDuration),
      limit: "60",
      page: String(state.page),
    });

    try {
      const resp = await fetch(`/api/search?${params.toString()}`);
      const data = await safeJson(resp);
      if (!resp.ok || data.error) {
        throw new Error(data.error || "Search request failed.");
      }
      const incoming = data.movies || [];
      state.hasMore = Boolean(data.has_more);

      if (append) {
        const existingIds = new Set(state.movies.map((m) => m.video_id));
        const fresh = incoming.filter((m) => !existingIds.has(m.video_id));
        state.movies = state.movies.concat(fresh);
        if (!fresh.length && state.page >= 6) {
          state.hasMore = false;
        }
      } else {
        state.movies = incoming;
      }
      renderResults();
    } catch (err) {
      if (!append) {
        els.resultsArea.innerHTML = "";
      }
      showBanner(`Could not fetch YouTube movies: ${err.message}`, true);
    } finally {
      state.loading = false;
      state.loadingMore = false;
      els.searchBtn.disabled = false;
      els.searchBtn.textContent = "Find Movies";
      if (append) renderResults();
    }
  }

  function openDrawer() {
    els.drawerBackdrop.classList.remove("hidden");
    els.drawer.classList.remove("hidden");
  }

  function closeDrawer() {
    els.drawerBackdrop.classList.add("hidden");
    els.drawer.classList.add("hidden");
  }

  function renderDrawerContent(video, aiResult = null, aiLoading = false, aiError = "") {
    const cls = video.classification;
    const v = aiResult ? aiResult.verdict : cls.verdict;
    const conf = aiResult ? aiResult.confidence : cls.confidence;
    // Map ai_score (-100..+100) to 0..100% on the Real <-> AI spectrum bar
    const markerPct = Math.max(4, Math.min(96, Math.round((cls.ai_score + 100) / 2)));

    const signalsHtml = (cls.signals || [])
      .map((s) => {
        const sign = s.impact > 0 ? `+${s.impact}` : `${s.impact}`;
        const ic = s.direction === "ai" ? "impact-ai" : s.direction === "real" ? "impact-real" : "impact-neutral";
        return `
          <li class="signal-row">
            <div>
              <strong>${escapeHtml(s.label)}</strong>
              <p>${escapeHtml(s.detail)}</p>
            </div>
            <span class="signal-impact ${ic}">${sign}</span>
          </li>
        `;
      })
      .join("");

    const disclosureStatus = video.has_synthetic_disclosure
      ? `<span class="sig-tag sig-ai">Flagged: Altered or Synthetic Content</span>`
      : `<span class="sig-tag">No YouTube synthetic disclosure flag</span>`;

    const transcriptInfo = video.transcript && video.transcript.available
      ? `<span class="sig-tag sig-real">Captions available (${escapeHtml(video.transcript.language || "en")})</span>`
      : `<span class="sig-tag">No captions available</span>`;

    let aiSectionBody = "";
    if (aiLoading) {
      aiSectionBody = `<p class="modal-desc" style="margin:0;">Analyzing cover frame, storyboard contact sheet, metadata, and transcript...</p>`;
    } else if (aiError) {
      aiSectionBody = `<p style="margin:0;color:#fca5a5;font-size:12.5px;">${escapeHtml(aiError)}</p>`;
    } else if (aiResult) {
      const vf = (aiResult.visual_findings || []).map((x) => `<li>${escapeHtml(x)}</li>`).join("");
      const tf = (aiResult.transcript_findings || []).map((x) => `<li>${escapeHtml(x)}</li>`).join("");
      aiSectionBody = `
        <div>
          <strong style="font-size:13px;">${verdictLabel(aiResult.verdict)} (${aiResult.confidence}% · ${escapeHtml(aiResult.provider)})</strong>
          <p style="margin:6px 0 8px;font-size:12.5px;color:var(--text-secondary);">${escapeHtml(aiResult.summary)}</p>
          ${vf ? `<div style="font-size:12px;color:var(--text-muted);font-weight:600;">Visual findings (${aiResult.images_analyzed || 0} images)</div><ul class="ai-findings">${vf}</ul>` : ""}
          ${tf ? `<div style="font-size:12px;color:var(--text-muted);font-weight:600;margin-top:8px;">Transcript findings</div><ul class="ai-findings">${tf}</ul>` : ""}
        </div>
      `;
    } else {
      aiSectionBody = `<p class="modal-desc" style="margin:0;">Inspect storyboard frames &amp; spoken dialogue with Gemini or OpenAI for higher accuracy on borderline uploads.</p>`;
    }

    els.drawerTitle.textContent = video.title || video.video_id;
    els.drawerBody.innerHTML = `
      <img class="drawer-thumb" src="${escapeHtml(video.thumbnail_url)}" alt="${escapeHtml(video.title)}" />

      <div class="verdict-box verdict-${v}">
        <div class="verdict-box-top">
          <span class="verdict-label">${verdictLabel(v)}${aiResult ? " (AI-Verified)" : ""}</span>
          <span class="verdict-score">${conf}% confidence</span>
        </div>
        <div class="spectrum-bar">
          <div class="spectrum-marker" style="left: ${markerPct}%"></div>
        </div>
        <div class="spectrum-labels">
          <span>Real / Human-Made</span>
          <span>Uncertain</span>
          <span>AI-Generated</span>
        </div>
      </div>

      <div class="signal-tags">
        ${disclosureStatus}
        ${transcriptInfo}
        ${video.duration ? `<span class="sig-tag">Runtime: ${escapeHtml(video.duration)}</span>` : ""}
        ${video.published ? `<span class="sig-tag">Published: ${escapeHtml(video.published)}</span>` : ""}
      </div>

      <div class="card-actions" style="padding-top:0;">
        <a class="btn btn-primary" href="${escapeHtml(video.url)}" target="_blank" rel="noopener noreferrer">Open on YouTube</a>
        <button type="button" class="btn btn-secondary" id="run-ai-vision-btn" ${aiLoading ? "disabled" : ""}>
          ${aiLoading ? "Running AI Vision..." : "Run AI Visual + Transcript Check"}
        </button>
      </div>

      <div class="ai-panel">
        <div style="display:flex;justify-content:space-between;align-items:center;">
          <strong style="font-size:13px;">Multimodal AI Visual &amp; Transcript Analysis</strong>
          <button type="button" class="btn btn-ghost" style="padding:4px 8px;font-size:11.5px;" id="drawer-settings-btn">Configure Key</button>
        </div>
        ${aiSectionBody}
      </div>

      <div class="section-block">
        <h3>Detected Heuristic Signals</h3>
        <ul class="signal-list">${signalsHtml}</ul>
      </div>

      ${video.description ? `
        <div class="section-block">
          <h3>YouTube Description</h3>
          <div class="desc-box">${escapeHtml(video.description)}</div>
        </div>
      ` : ""}
    `;

    const aiBtn = document.getElementById("run-ai-vision-btn");
    if (aiBtn) {
      aiBtn.addEventListener("click", () => runAiAnalysis(video));
    }
    const cfgBtn = document.getElementById("drawer-settings-btn");
    if (cfgBtn) {
      cfgBtn.addEventListener("click", openSettingsModal);
    }
  }

  async function inspectMovie(videoIdOrUrl) {
    openDrawer();
    els.drawerTitle.textContent = "Inspecting YouTube video...";
    els.drawerBody.innerHTML = `<p class="modal-desc">Fetching full description, YouTube synthetic disclosure flag, tags, captions, and storyboards...</p>`;

    try {
      const resp = await fetch(`/api/inspect?v=${encodeURIComponent(videoIdOrUrl)}`);
      const data = await safeJson(resp);
      if (!resp.ok || data.error) {
        throw new Error(data.error || "Could not inspect this video.");
      }
      state.inspectedVideo = data;

      // Sync updated deep classification back into grid if present
      const idx = state.movies.findIndex((m) => m.video_id === data.video_id);
      if (idx !== -1) {
        state.movies[idx].classification = data.classification;
        state.movies[idx].has_synthetic_disclosure = data.has_synthetic_disclosure;
        renderResults();
      }
      renderDrawerContent(data);
    } catch (err) {
      els.drawerTitle.textContent = "Inspection Failed";
      els.drawerBody.innerHTML = `<div class="status-banner error">${escapeHtml(err.message)}</div>`;
    }
  }

  async function runAiAnalysis(video) {
    const { provider, apiKey } = getAiSettings();
    renderDrawerContent(video, null, true, "");

    try {
      const resp = await fetch("/api/analyze-ai", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          video_id: video.video_id,
          video_data: video,
          provider,
          api_key: apiKey,
        }),
      });
      const data = await safeJson(resp);
      if (!resp.ok || data.error) {
        throw new Error(data.error || "AI analysis failed.");
      }
      const aiRes = data.ai_analysis;

      // Update movie in list if present
      const idx = state.movies.findIndex((m) => m.video_id === video.video_id);
      if (idx !== -1 && aiRes && aiRes.verdict) {
        state.movies[idx].classification.verdict = aiRes.verdict;
        state.movies[idx].classification.confidence = aiRes.confidence;
        state.movies[idx].classification.signals.unshift({
          label: `AI Vision (${aiRes.provider})`,
          impact: aiRes.verdict === "ai" ? 50 : aiRes.verdict === "real" ? -50 : 0,
          direction: aiRes.verdict,
          detail: aiRes.summary,
        });
        renderResults();
      }
      renderDrawerContent(video, aiRes, false, "");
    } catch (err) {
      renderDrawerContent(video, null, false, err.message);
    }
  }

  function openSettingsModal() {
    const { provider, apiKey } = getAiSettings();
    els.aiProviderSelect.value = provider;
    els.aiApiKeyInput.value = apiKey;
    const envNotes = [];
    if (state.envHealth.has_env_gemini) envNotes.push("GEMINI_API_KEY detected in server environment");
    if (state.envHealth.has_env_openai) envNotes.push("OPENAI_API_KEY detected in server environment");
    els.envKeyStatus.textContent = envNotes.length
      ? `Server status: ${envNotes.join(" · ")}.`
      : "No server environment API key detected — enter a key above to enable AI visual analysis.";
    els.settingsModal.classList.remove("hidden");
  }

  // Event wiring
  els.searchForm.addEventListener("submit", (e) => {
    e.preventDefault();
    state.query = els.searchInput.value.trim();
    state.source = els.sourceSelect.value;
    state.minDuration = Number(els.durationSelect.value);
    runSearch();
  });

  els.sourceSelect.addEventListener("change", () => {
    state.source = els.sourceSelect.value;
    runSearch();
  });

  els.durationSelect.addEventListener("change", () => {
    state.minDuration = Number(els.durationSelect.value);
    runSearch();
  });

  els.genreChips.addEventListener("click", (e) => {
    const btn = e.target.closest(".chip");
    if (!btn) return;
    els.genreChips.querySelectorAll(".chip").forEach((c) => c.classList.remove("active"));
    btn.classList.add("active");
    state.genre = btn.dataset.genre || "";
    runSearch();
  });

  els.verdictTabs.addEventListener("click", (e) => {
    const btn = e.target.closest(".vtab");
    if (!btn) return;
    setVerdictFilter(btn.dataset.verdict);
  });

  els.viewGridBtn.addEventListener("click", () => setViewMode("grid"));
  els.viewSplitBtn.addEventListener("click", () => setViewMode("split"));

  els.resultsArea.addEventListener("click", (e) => {
    const btn = e.target.closest(".inspect-btn");
    if (!btn) return;
    inspectMovie(btn.dataset.vid);
  });

  els.closeDrawerBtn.addEventListener("click", closeDrawer);
  els.drawerBackdrop.addEventListener("click", closeDrawer);

  els.openUrlCheckBtn.addEventListener("click", () => {
    els.urlCheckInput.value = "";
    els.urlModal.classList.remove("hidden");
    els.urlCheckInput.focus();
  });

  els.urlCheckForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const val = els.urlCheckInput.value.trim();
    if (!val) return;
    els.urlModal.classList.add("hidden");
    inspectMovie(val);
  });

  els.openSettingsBtn.addEventListener("click", openSettingsModal);

  els.settingsForm.addEventListener("submit", (e) => {
    e.preventDefault();
    localStorage.setItem("reelcheck_ai_provider", els.aiProviderSelect.value);
    localStorage.setItem("reelcheck_ai_key", els.aiApiKeyInput.value.trim());
    updateAiKeyIndicator();
    els.settingsModal.classList.add("hidden");
  });

  els.clearKeyBtn.addEventListener("click", () => {
    localStorage.removeItem("reelcheck_ai_key");
    els.aiApiKeyInput.value = "";
    updateAiKeyIndicator();
  });

  document.querySelectorAll("[data-close-modal]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.getElementById(btn.dataset.closeModal).classList.add("hidden");
    });
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      closeDrawer();
      els.urlModal.classList.add("hidden");
      els.settingsModal.classList.add("hidden");
    }
  });

  // Boot
  fetch("/api/health")
    .then((r) => r.json())
    .then((h) => {
      state.envHealth = h;
      updateAiKeyIndicator();
    })
    .catch(() => {});

  updateAiKeyIndicator();
  runSearch();
})();

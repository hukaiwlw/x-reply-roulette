(() => {
  const STORAGE_PREFIX = "x_reply_roulette_v01";
  const THEME_KEY = "x_reply_roulette_theme";
  const DAILY_GOAL = 5;

  const SOURCE_LABELS = {
    x: "X",
    hn: "HN",
    github: "GitHub",
    hf: "HF",
    arxiv: "arXiv",
    rss: "RSS",
  };

  const state = {
    items: [],
    updatedAt: null,
    selectedTag: "全部",
    onlyX: false,
    viewMode: "card", // 'card' | 'list'
    currentId: null,
    recentIds: [],
  };

  const elStats = document.getElementById("feed-stats");
  const elTagFilters = document.getElementById("tag-filters");
  const elOnlyX = document.getElementById("only-x-checkbox");
  const elCardWrap = document.getElementById("card-container");
  const elListWrap = document.getElementById("list-container");
  const elBtnCard = document.getElementById("btn-view-card");
  const elBtnList = document.getElementById("btn-view-list");
  const elInteractedCount = document.getElementById("interacted-count");
  const elResetBtn = document.getElementById("btn-reset-today");
  const elGoalLabel = document.getElementById("goal-label");
  const elGoalFill = document.getElementById("goal-fill");
  const elThemeBtn = document.getElementById("btn-theme");
  const elLogo = document.querySelector(".logo-mark");
  const elBipModal = document.getElementById("bip-modal");
  const elOpenBip = document.getElementById("btn-open-bip");
  const elFooterBip = document.getElementById("btn-footer-bip");
  const elCloseBip = document.getElementById("btn-close-bip");
  const elToast = document.getElementById("toast");

  let toastTimer = null;

  function showToast(msg) {
    elToast.textContent = msg;
    elToast.classList.remove("hidden");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => elToast.classList.add("hidden"), 2200);
  }

  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem(THEME_KEY, theme);
    elThemeBtn.textContent = theme === "dark" ? "☀️" : "🌙";
  }

  function initTheme() {
    const saved = localStorage.getItem(THEME_KEY) || "dark";
    applyTheme(saved === "light" ? "light" : "dark");
  }

  function spinLogo() {
    if (!elLogo) return;
    elLogo.classList.remove("spin");
    void elLogo.offsetWidth;
    elLogo.classList.add("spin");
  }

  function todayKey() {
    const d = new Date();
    const yyyy = d.getFullYear();
    const mm = String(d.getMonth() + 1).padStart(2, "0");
    const dd = String(d.getDate()).padStart(2, "0");
    return `${yyyy}-${mm}-${dd}`;
  }

  function loadDayRecord() {
    const key = `${STORAGE_PREFIX}:${todayKey()}`;
    try {
      const raw = localStorage.getItem(key);
      if (!raw) return { interacted: [], skipped: [] };
      const parsed = JSON.parse(raw);
      return {
        interacted: Array.isArray(parsed.interacted) ? parsed.interacted : [],
        skipped: Array.isArray(parsed.skipped) ? parsed.skipped : [],
      };
    } catch {
      return { interacted: [], skipped: [] };
    }
  }

  function updateGoalUI(count) {
    elInteractedCount.textContent = String(count);
    elGoalLabel.textContent = count >= DAILY_GOAL ? `${count} / ${DAILY_GOAL} 条 🎉` : `${count} / ${DAILY_GOAL} 条`;
    const pct = Math.min(100, Math.round((count / DAILY_GOAL) * 100));
    elGoalFill.style.width = `${pct}%`;
  }

  function saveDayRecord(rec) {
    const key = `${STORAGE_PREFIX}:${todayKey()}`;
    localStorage.setItem(key, JSON.stringify(rec));
    updateGoalUI(rec.interacted.length);
  }

  function markInteracted(id) {
    const rec = loadDayRecord();
    if (!rec.interacted.includes(id)) {
      rec.interacted.push(id);
      saveDayRecord(rec);
      if (rec.interacted.length === DAILY_GOAL) {
        showToast("🎉 今日 5 条高质量互动达成！");
      }
    }
  }

  function markSkipped(id) {
    const rec = loadDayRecord();
    if (!rec.skipped.includes(id)) {
      rec.skipped.push(id);
      saveDayRecord(rec);
    }
  }

  function formatRelativeTime(iso) {
    const ts = Date.parse(iso);
    if (Number.isNaN(ts)) return "";
    const diffMin = Math.max(0, Math.floor((Date.now() - ts) / 60000));
    if (diffMin < 60) return `${diffMin} 分钟前`;
    const diffHr = Math.floor(diffMin / 60);
    if (diffHr < 24) return `${diffHr} 小时前`;
    const diffDay = Math.floor(diffHr / 24);
    return `${diffDay} 天前`;
  }

  function formatHeaderTime(iso) {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return "未知";
    return d.toLocaleString("zh-CN", {
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function getFilteredItems(includeDone = false) {
    const rec = loadDayRecord();
    const doneSet = new Set([...rec.interacted, ...rec.skipped]);
    return state.items.filter((item) => {
      if (state.onlyX && item.source !== "x") return false;
      if (state.selectedTag !== "全部" && !(item.tags || []).includes(state.selectedTag)) {
        return false;
      }
      if (!includeDone && doneSet.has(item.id)) return false;
      return true;
    });
  }

  function pickNextItem() {
    const pool = getFilteredItems(false);
    if (pool.length === 0) {
      state.currentId = null;
      return null;
    }

    const nonRecent = pool.filter((item) => item.id !== state.currentId && !state.recentIds.includes(item.id));
    const candidates = nonRecent.length > 0 ? nonRecent : pool.filter((item) => item.id !== state.currentId);
    const finalPool = candidates.length > 0 ? candidates : pool;

    const weights = finalPool.map((item) => Math.max(10, Number(item.score) || 50));
    const totalWeight = weights.reduce((a, b) => a + b, 0);
    let r = Math.random() * totalWeight;
    let chosen = finalPool[0];
    for (let i = 0; i < finalPool.length; i++) {
      r -= weights[i];
      if (r <= 0) {
        chosen = finalPool[i];
        break;
      }
    }

    state.currentId = chosen.id;
    state.recentIds.push(chosen.id);
    if (state.recentIds.length > Math.min(8, Math.max(1, pool.length - 1))) {
      state.recentIds.shift();
    }
    return chosen;
  }

  function renderCard(animate = false) {
    const pool = getFilteredItems(false);
    let item = pool.find((it) => it.id === state.currentId);
    if (!item) {
      item = pickNextItem();
    }

    if (!item) {
      elCardWrap.innerHTML = `
        <div class="empty-state">
          <p>当前筛选条件下没有更多未读好帖了 🎉</p>
          <p style="margin-top: 8px;">可以切换标签、取消「仅看 X 帖子」，或点击底部「重置今日」。</p>
        </div>
      `;
      return;
    }

    const srcKey = (item.source || "rss").toLowerCase();
    const srcLabel = SOURCE_LABELS[srcKey] || srcKey.toUpperCase();
    const score = Math.max(1, Math.min(100, Number(item.score) || 75));
    const tagsHtml = (item.tags || [])
      .map((t) => `<span class="mini-tag">#${escapeHtml(t)}</span>`)
      .join("");

    elCardWrap.innerHTML = `
      <article class="post-card ${animate ? "switching" : ""}">
        <div class="card-meta">
          <div class="card-meta-left">
            <span class="source-pill source-${escapeHtml(srcKey)}">${escapeHtml(srcLabel)}</span>
            <span>${escapeHtml(item.author || "unknown")}</span>
            <span>·</span>
            <span>${escapeHtml(formatRelativeTime(item.published_at))}</span>
          </div>
          <div class="score-wrap" title="讨论潜力与真人可切入度评分">
            <div class="score-bar"><div class="score-bar-fill" style="width:${score}%"></div></div>
            <span class="score-pill">${score}</span>
          </div>
        </div>

        <h2 class="post-title">${escapeHtml(item.title)}</h2>
        <p class="post-summary">${escapeHtml(item.summary)}</p>

        <div class="post-tags">${tagsHtml}</div>

        <div class="hook-box">
          <div class="hook-header">
            <span class="hook-label">💡 切入角度（真人回复提示）</span>
            <button id="btn-copy-hook" class="copy-hook-btn" type="button">复制提示</button>
          </div>
          <p class="hook-text">${escapeHtml(item.reply_hook)}</p>
        </div>

        <div class="card-actions">
          <button id="btn-next" class="btn btn-primary" type="button">🎲 再抽一条</button>
          <a id="btn-go" class="btn btn-secondary" href="${escapeHtml(item.url)}" target="_blank" rel="noopener noreferrer">
            去原帖互动 ↗
          </a>
          <button id="btn-skip" class="btn btn-ghost" type="button">跳过</button>
        </div>
      </article>
    `;

    if (animate) {
      requestAnimationFrame(() => {
        const card = elCardWrap.querySelector(".post-card");
        if (card) card.classList.remove("switching");
      });
    }

    document.getElementById("btn-next").addEventListener("click", () => {
      spinLogo();
      pickNextItem();
      renderCard(true);
    });

    document.getElementById("btn-go").addEventListener("click", () => {
      markInteracted(item.id);
      setTimeout(() => {
        pickNextItem();
        render();
      }, 160);
    });

    document.getElementById("btn-skip").addEventListener("click", () => {
      markSkipped(item.id);
      spinLogo();
      pickNextItem();
      renderCard(true);
    });

    document.getElementById("btn-copy-hook").addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(item.reply_hook || "");
        showToast("✓ 已复制切入角度提示");
      } catch {
        showToast("复制失败，请手动选中复制");
      }
    });
  }

  function renderList() {
    const items = getFilteredItems(true);
    const rec = loadDayRecord();
    const doneSet = new Set([...rec.interacted, ...rec.skipped]);

    if (items.length === 0) {
      elListWrap.innerHTML = `<div class="empty-state">当前筛选条件下暂无条目。</div>`;
      return;
    }

    elListWrap.innerHTML = items
      .map((item) => {
        const srcKey = (item.source || "rss").toLowerCase();
        const srcLabel = SOURCE_LABELS[srcKey] || srcKey.toUpperCase();
        const isDone = doneSet.has(item.id);
        return `
          <div class="list-item ${isDone ? "is-done" : ""}">
            <div class="list-item-top">
              <div>
                <span class="source-pill source-${escapeHtml(srcKey)}">${escapeHtml(srcLabel)}</span>
                <span>${escapeHtml(item.author)}</span>
                <span>· ${escapeHtml(formatRelativeTime(item.published_at))}</span>
              </div>
              <span class="score-pill">潜力分 ${escapeHtml(item.score)}</span>
            </div>
            <a class="list-item-title" data-item-id="${escapeHtml(item.id)}" href="${escapeHtml(item.url)}" target="_blank" rel="noopener noreferrer">
              ${escapeHtml(item.title)} ↗
            </a>
            <div class="list-item-hook">💡 ${escapeHtml(item.reply_hook)}</div>
          </div>
        `;
      })
      .join("");

    elListWrap.querySelectorAll(".list-item-title").forEach((link) => {
      link.addEventListener("click", () => {
        const id = link.getAttribute("data-item-id");
        if (id) markInteracted(id);
      });
    });
  }

  function render() {
    if (state.viewMode === "card") {
      elCardWrap.classList.remove("hidden");
      elListWrap.classList.add("hidden");
      renderCard(false);
    } else {
      elCardWrap.classList.add("hidden");
      elListWrap.classList.remove("hidden");
      renderList();
    }
  }

  function openBipModal() {
    elBipModal.classList.remove("hidden");
  }

  function closeBipModal() {
    elBipModal.classList.add("hidden");
  }

  function bindEvents() {
    elTagFilters.addEventListener("click", (e) => {
      const btn = e.target.closest(".tag-btn");
      if (!btn) return;
      state.selectedTag = btn.getAttribute("data-tag") || "全部";
      elTagFilters.querySelectorAll(".tag-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      pickNextItem();
      render();
    });

    elOnlyX.addEventListener("change", () => {
      state.onlyX = elOnlyX.checked;
      pickNextItem();
      render();
    });

    elBtnCard.addEventListener("click", () => {
      state.viewMode = "card";
      elBtnCard.classList.add("active");
      elBtnList.classList.remove("active");
      render();
    });

    elBtnList.addEventListener("click", () => {
      state.viewMode = "list";
      elBtnList.classList.add("active");
      elBtnCard.classList.remove("active");
      render();
    });

    elThemeBtn.addEventListener("click", () => {
      const cur = document.documentElement.getAttribute("data-theme") || "dark";
      applyTheme(cur === "dark" ? "light" : "dark");
    });

    elOpenBip.addEventListener("click", openBipModal);
    elFooterBip.addEventListener("click", openBipModal);
    elCloseBip.addEventListener("click", closeBipModal);
    elBipModal.addEventListener("click", (e) => {
      if (e.target === elBipModal) closeBipModal();
    });

    elResetBtn.addEventListener("click", () => {
      const key = `${STORAGE_PREFIX}:${todayKey()}`;
      localStorage.removeItem(key);
      updateGoalUI(0);
      state.recentIds = [];
      pickNextItem();
      render();
      showToast("已重置今日互动记录");
    });

    document.addEventListener("keydown", (e) => {
      if (!elBipModal.classList.contains("hidden")) {
        if (e.key === "Escape") closeBipModal();
        return;
      }
      const tag = ((e.target && e.target.tagName) || "").toLowerCase();
      if (tag === "input" || tag === "textarea" || tag === "select") return;
      if (state.viewMode !== "card") return;

      if (e.code === "Space") {
        e.preventDefault();
        spinLogo();
        pickNextItem();
        renderCard(true);
      } else if (e.key === "s" || e.key === "S") {
        const skipBtn = document.getElementById("btn-skip");
        if (skipBtn) skipBtn.click();
      } else if (e.key === "Enter") {
        const goBtn = document.getElementById("btn-go");
        if (goBtn) goBtn.click();
      }
    });
  }

  async function init() {
    initTheme();
    bindEvents();
    saveDayRecord(loadDayRecord());

    try {
      const res = await fetch(`./data/feed.json?t=${Date.now()}`, { cache: "no-store" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      state.items = Array.isArray(data.items) ? data.items : [];
      state.updatedAt = data.updated_at || null;
      elStats.textContent = `收录 ${state.items.length} 条 · 更新于 ${formatHeaderTime(state.updatedAt)}`;
      pickNextItem();
      render();
    } catch (err) {
      elStats.textContent = "数据加载失败";
      elCardWrap.innerHTML = `
        <div class="empty-state">
          <p>无法读取 <code>/data/feed.json</code>（${escapeHtml(err.message)}）</p>
        </div>
      `;
    }
  }

  init();
})();

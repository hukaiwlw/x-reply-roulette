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
  const elShareToday = document.getElementById("btn-share-today");
  const elVisitorStats = document.getElementById("visitor-stats");
  const elXStaleNotice = document.getElementById("x-stale-notice");
  const X_STALE_HOURS = 6;
  const elNewMembers = document.getElementById("new-members");
  const elNewMembersList = document.getElementById("new-members-list");

  let toastTimer = null;
  let warpBoost = 0;

  /* Animated Cosmic Starfield Canvas */
  function initStarfield() {
    const canvas = document.getElementById("starfield");
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let width = 0;
    let height = 0;
    let dpr = Math.min(window.devicePixelRatio || 1, 2);
    let stars = [];
    let meteors = [];
    let mouseX = 0;
    let mouseY = 0;
    let targetMouseX = 0;
    let targetMouseY = 0;

    function resize() {
      width = window.innerWidth;
      height = window.innerHeight;
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      const count = Math.min(220, Math.max(90, Math.floor((width * height) / 7500)));
      stars = Array.from({ length: count }, () => {
        const layer = Math.random();
        const palette = ["#ffffff", "#e0e7ff", "#bae6fd", "#fde68a", "#fed7aa"];
        return {
          x: Math.random() * width,
          y: Math.random() * height,
          r: layer < 0.7 ? 0.6 + Math.random() * 0.8 : 1.2 + Math.random() * 1.1,
          depth: 0.25 + layer * 0.95,
          alpha: 0.25 + Math.random() * 0.7,
          twinkleSpeed: 0.008 + Math.random() * 0.02,
          phase: Math.random() * Math.PI * 2,
          color: palette[Math.floor(Math.random() * palette.length)],
        };
      });
    }

    function spawnMeteor() {
      if (meteors.length >= 2) return;
      meteors.push({
        x: Math.random() * width * 0.85 + width * 0.1,
        y: Math.random() * height * 0.35,
        vx: -5.5 - Math.random() * 3.5,
        vy: 3.2 + Math.random() * 2.2,
        len: 70 + Math.random() * 65,
        life: 0,
        maxLife: 42 + Math.random() * 22,
      });
    }

    window.addEventListener("resize", resize);
    window.addEventListener("mousemove", (e) => {
      targetMouseX = (e.clientX / Math.max(1, width) - 0.5) * 24;
      targetMouseY = (e.clientY / Math.max(1, height) - 0.5) * 24;
    });

    resize();

    function frame() {
      if (document.documentElement.getAttribute("data-theme") !== "light") {
        ctx.clearRect(0, 0, width, height);
        mouseX += (targetMouseX - mouseX) * 0.05;
        mouseY += (targetMouseY - mouseY) * 0.05;
        warpBoost *= 0.92;

        const speedMult = reducedMotion ? 0 : 1 + warpBoost * 10;

        for (let i = 0; i < stars.length; i++) {
          const s = stars[i];
          if (!reducedMotion) {
            s.y -= 0.08 * s.depth * speedMult;
            s.x -= 0.03 * s.depth * speedMult;
            s.phase += s.twinkleSpeed;
            if (s.y < -4) {
              s.y = height + 4;
              s.x = Math.random() * width;
            }
            if (s.x < -4) s.x = width + 4;
          }
          const twinkle = 0.65 + 0.35 * Math.sin(s.phase);
          const drawX = s.x + mouseX * s.depth;
          const drawY = s.y + mouseY * s.depth;

          ctx.globalAlpha = Math.min(1, s.alpha * twinkle);
          ctx.fillStyle = s.color;
          ctx.beginPath();
          if (warpBoost > 0.15) {
            ctx.moveTo(drawX, drawY);
            ctx.lineTo(drawX, drawY + s.r * (2 + warpBoost * 10));
            ctx.strokeStyle = s.color;
            ctx.lineWidth = s.r;
            ctx.stroke();
          } else {
            ctx.arc(drawX, drawY, s.r, 0, Math.PI * 2);
            ctx.fill();
          }
        }

        if (!reducedMotion && Math.random() < 0.0045) {
          spawnMeteor();
        }

        for (let i = meteors.length - 1; i >= 0; i--) {
          const m = meteors[i];
          m.x += m.vx;
          m.y += m.vy;
          m.life += 1;
          const progress = m.life / m.maxLife;
          const alpha = Math.sin(progress * Math.PI) * 0.75;
          const grad = ctx.createLinearGradient(m.x, m.y, m.x - m.vx * 10, m.y - m.vy * 10);
          grad.addColorStop(0, `rgba(255, 255, 255, ${alpha})`);
          grad.addColorStop(0.4, `rgba(251, 146, 60, ${alpha * 0.55})`);
          grad.addColorStop(1, "rgba(255, 255, 255, 0)");

          ctx.globalAlpha = 1;
          ctx.strokeStyle = grad;
          ctx.lineWidth = 1.5;
          ctx.beginPath();
          ctx.moveTo(m.x, m.y);
          ctx.lineTo(m.x - m.vx * 10, m.y - m.vy * 10);
          ctx.stroke();

          if (m.life >= m.maxLife) {
            meteors.splice(i, 1);
          }
        }
        ctx.globalAlpha = 1;
      }
      requestAnimationFrame(frame);
    }

    requestAnimationFrame(frame);
  }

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
    warpBoost = 1;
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

  function newestXPublishedAt(items) {
    let newest = "";
    for (const item of items || []) {
      if (item && item.source === "x" && item.published_at && item.published_at > newest) {
        newest = item.published_at;
      }
    }
    return newest;
  }

  function updateXStaleNotice(data) {
    if (!elXStaleNotice) return;
    const failed = Boolean(data && data.x_last_fetch_failed);
    const lastSuccess = (data && data.x_last_success_at) || newestXPublishedAt(data && data.items);
    const lastTs = lastSuccess ? Date.parse(lastSuccess) : NaN;
    const stale = Number.isNaN(lastTs) || Date.now() - lastTs > X_STALE_HOURS * 3600 * 1000;
    if (!failed && !stale) {
      elXStaleNotice.classList.add("hidden");
      elXStaleNotice.textContent = "";
      return;
    }
    const when = lastSuccess ? formatHeaderTime(lastSuccess) : "未知";
    elXStaleNotice.textContent = `X 数据已暂停更新（最后更新：${when}）`;
    elXStaleNotice.classList.remove("hidden");
  }

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  const HANDLE_RE = /^[A-Za-z0-9_]{1,15}$/;
  const JOIN_DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

  function normalizeNewMembers(rawMembers) {
    if (!Array.isArray(rawMembers)) return [];
    const seen = new Set();
    const members = [];
    for (const raw of rawMembers) {
      if (!raw || typeof raw !== "object") continue;
      const handle = String(raw.handle || "").trim().replace(/^@/, "");
      if (!HANDLE_RE.test(handle)) continue;
      const key = handle.toLowerCase();
      if (seen.has(key)) continue;
      const joinedAt = String(raw.joined_at || raw.date || "").trim();
      if (!JOIN_DATE_RE.test(joinedAt)) continue;
      seen.add(key);
      members.push({
        handle,
        name: String(raw.name || handle).trim() || handle,
        joined_at: joinedAt,
        note: String(raw.note || "").trim(),
        recommended_by: String(raw.recommended_by || raw.recommendedBy || "").trim().replace(/^@/, ""),
      });
    }
    members.sort((a, b) => {
      if (a.joined_at === b.joined_at) return a.handle.localeCompare(b.handle);
      return a.joined_at < b.joined_at ? 1 : -1;
    });
    return members;
  }

  function closeNewMemberTips() {
    if (!elNewMembersList) return;
    elNewMembersList.querySelectorAll(".new-member-avatar-link.is-open").forEach((el) => {
      el.classList.remove("is-open");
    });
  }

  function renderNewMembers(rawMembers) {
    if (!elNewMembers || !elNewMembersList) return;
    const members = normalizeNewMembers(rawMembers);
    if (members.length === 0) {
      elNewMembers.classList.add("hidden");
      elNewMembersList.innerHTML = "";
      return;
    }

    const visible = members.slice(0, 3);
    const extra = members.length - visible.length;
    const avatarHtml = visible
      .map((member) => {
        const initial = escapeHtml((member.name || member.handle).slice(0, 1).toUpperCase());
        const profileUrl = `https://x.com/${encodeURIComponent(member.handle)}`;
        const avatarUrl = `https://unavatar.io/x/${encodeURIComponent(member.handle)}?fallback=false`;
        return `
          <a class="new-member-avatar-link" href="${escapeHtml(profileUrl)}" target="_blank" rel="noopener noreferrer" aria-label="${escapeHtml(member.name)} @${escapeHtml(member.handle)}">
            <span class="new-member-avatar">
              <img src="${escapeHtml(avatarUrl)}" alt="" loading="lazy" referrerpolicy="no-referrer" />
              <span class="new-member-fallback" aria-hidden="true">${initial}</span>
            </span>
            <span class="new-member-tip" role="tooltip">
              <strong>${escapeHtml(member.name)}</strong>
              <span>@${escapeHtml(member.handle)}</span>
            </span>
          </a>
        `;
      })
      .join("");
    const moreHtml = extra > 0
      ? `<span class="new-members-more" title="还有 ${extra} 位新入池博主">+${extra}</span>`
      : "";

    elNewMembersList.innerHTML = avatarHtml + moreHtml;

    elNewMembersList.querySelectorAll(".new-member-avatar img").forEach((img) => {
      const markBroken = () => img.classList.add("is-broken");
      img.addEventListener("error", markBroken);
      if (img.complete && img.naturalWidth === 0) markBroken();
    });

    elNewMembersList.querySelectorAll(".new-member-avatar-link").forEach((link) => {
      link.addEventListener("click", (e) => {
        const coarse = window.matchMedia("(hover: none), (pointer: coarse)").matches;
        if (coarse && !link.classList.contains("is-open")) {
          e.preventDefault();
          closeNewMemberTips();
          link.classList.add("is-open");
        }
      });
    });

    elNewMembers.classList.remove("hidden");
  }

  async function loadNewMembers(feedMembers) {
    try {
      const res = await fetch(`./data/new_members.json?t=${Date.now()}`, { cache: "no-store" });
      if (res.ok) {
        const data = await res.json();
        const members = Array.isArray(data) ? data : data.members || data.new_members || [];
        renderNewMembers(members);
        return;
      }
    } catch {
      // Fall through to feed.json copy when the dedicated file is missing.
    }
    renderNewMembers(feedMembers);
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

    document.addEventListener("click", (e) => {
      if (!e.target.closest(".new-member-avatar-link")) closeNewMemberTips();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closeNewMemberTips();
    });

    elOpenBip.addEventListener("click", openBipModal);
    elFooterBip.addEventListener("click", openBipModal);
    elCloseBip.addEventListener("click", closeBipModal);
    elBipModal.addEventListener("click", (e) => {
      if (e.target === elBipModal) closeBipModal();
    });

    if (elShareToday) {
      elShareToday.addEventListener("click", () => {
        const rec = loadDayRecord();
        const interactedItems = state.items.filter((it) => rec.interacted.includes(it.id));
        const samplePool = interactedItems.length > 0 ? interactedItems.slice(0, 3) : getFilteredItems(true).slice(0, 3);
        const authors = [...new Set(samplePool.map((it) => it.author).filter(Boolean))].slice(0, 3).join(" / ");
        const count = rec.interacted.length;
        const text =
          count > 0
            ? `今天用 X-Reply-Roulette 抽盲盒完成了 ${count} 条真人高质量 AI 互动（抽到了 ${authors}）🎲\n\n绝不写 AI 水评，只看切入角度手写回复：\nhttps://ai-reply-roulette.jikehukai.workers.dev/ by @kaihuCalcium`
            : `刚试了下这个零成本「简中 AI 圈互动抽盲盒」小站（刚抽到 ${authors}）🎲\n\n每天 3 分钟挑高潜好帖，绝不生成 AI 水评：\nhttps://ai-reply-roulette.jikehukai.workers.dev/ by @kaihuCalcium`;
        window.open(`https://x.com/intent/tweet?text=${encodeURIComponent(text)}`, "_blank", "noopener,noreferrer");
      });
    }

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

  async function initVisitorCounter() {
    if (!elVisitorStats) return;
    const isLocal = ["localhost", "127.0.0.1"].includes(window.location.hostname);
    const trackUrl = isLocal ? "https://ai-reply-roulette.jikehukai.workers.dev/" : `${window.location.origin}/`;
    try {
      const res = await fetch("https://events.vercount.one/api/v2/log", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: trackUrl }),
      });
      if (!res.ok) return;
      const json = await res.json();
      const d = json && json.data;
      if (!d) return;
      const uv = Number(d.site_uv) || 0;
      const pv = Number(d.site_pv) || Number(d.page_pv) || 0;
      if (uv > 0) {
        elVisitorStats.textContent = `👀 ${uv} 位访客 · ${pv} 次访问`;
        elVisitorStats.classList.remove("hidden");
      } else if (pv > 0) {
        elVisitorStats.textContent = `👀 累计 ${pv} 次访问`;
        elVisitorStats.classList.remove("hidden");
      }
    } catch {
      // Silently ignore if visitor counter service is unreachable
    }
  }

  async function init() {
    initTheme();
    initStarfield();
    bindEvents();
    initVisitorCounter();
    saveDayRecord(loadDayRecord());

    try {
      const res = await fetch(`./data/feed.json?t=${Date.now()}`, { cache: "no-store" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      state.items = Array.isArray(data.items) ? data.items : [];
      state.updatedAt = data.updated_at || null;
      elStats.textContent = `收录 ${state.items.length} 条 · 更新于 ${formatHeaderTime(state.updatedAt)}`;
      updateXStaleNotice(data);
      pickNextItem();
      render();
      await loadNewMembers(data.new_members);
    } catch (err) {
      elStats.textContent = "数据加载失败";
      elCardWrap.innerHTML = `
        <div class="empty-state">
          <p>无法读取 <code>/data/feed.json</code>（${escapeHtml(err.message)}）</p>
        </div>
      `;
      await loadNewMembers([]);
    }
  }

  init();
})();

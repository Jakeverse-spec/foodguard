(() => {
  const state = {
    data: null,
    scannerMode: "single", // "single" | "barcode" | "menu"
    chatHistory: [],
    cameraStream: null,
    barcodeLoopId: null,
    lastChefTranslation: null,
  };

  // --- Register PWA Service Worker ---
  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => {
      navigator.serviceWorker.register("/sw.js").catch(() => {});
    });
  }

  // --- Utilities ---
  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function renderMarkdown(md) {
    if (!md) return "";
    const lines = md.replace(/\r\n/g, "\n").split("\n");
    let html = "";
    let inList = false;
    let inTable = false;
    let tableHeaderDone = false;

    const inlineFormat = (text) => {
      let s = escapeHtml(text);
      s = s.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
      s = s.replace(/\*(.+?)\*/g, "<em>$1</em>");
      s = s.replace(/`([^`]+)`/g, "<code>$1</code>");
      return s;
    };

    const closeOpenBlocks = () => {
      if (inList) {
        html += "</ul>";
        inList = false;
      }
      if (inTable) {
        html += "</tbody></table>";
        inTable = false;
        tableHeaderDone = false;
      }
    };

    for (const rawLine of lines) {
      const line = rawLine.trim();
      if (!line) {
        closeOpenBlocks();
        continue;
      }

      if (line.startsWith("|") && line.endsWith("|")) {
        if (inList) {
          html += "</ul>";
          inList = false;
        }
        const cells = line
          .slice(1, -1)
          .split("|")
          .map((c) => c.trim());
        const isSeparator = cells.every((c) => /^:?-+:?$/.test(c));
        if (isSeparator) continue;

        if (!inTable) {
          html += "<table><thead><tr>";
          cells.forEach((c) => {
            html += `<th>${inlineFormat(c)}</th>`;
          });
          html += "</tr></thead><tbody>";
          inTable = true;
          tableHeaderDone = true;
        } else if (tableHeaderDone) {
          html += "<tr>";
          cells.forEach((c) => {
            html += `<td>${inlineFormat(c)}</td>`;
          });
          html += "</tr>";
        }
        continue;
      } else if (inTable) {
        html += "</tbody></table>";
        inTable = false;
        tableHeaderDone = false;
      }

      if (line.startsWith("### ")) {
        closeOpenBlocks();
        html += `<h3>${inlineFormat(line.slice(4))}</h3>`;
      } else if (line.startsWith("## ")) {
        closeOpenBlocks();
        html += `<h3>${inlineFormat(line.slice(3))}</h3>`;
      } else if (line.startsWith("# ")) {
        closeOpenBlocks();
        html += `<h3>${inlineFormat(line.slice(2))}</h3>`;
      } else if (/^[-*•]\s+/.test(line)) {
        if (!inList) {
          html += "<ul>";
          inList = true;
        }
        html += `<li>${inlineFormat(line.replace(/^[-*•]\s+/, ""))}</li>`;
      } else {
        closeOpenBlocks();
        html += `<p>${inlineFormat(line)}</p>`;
      }
    }
    closeOpenBlocks();
    return html;
  }

  async function api(path, options = {}) {
    const res = await fetch(path, {
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      ...options,
    });
    const payload = await res.json().catch(() => ({}));
    if (!res.ok) {
      const err = new Error(payload.error || "Request failed");
      err.status = res.status;
      throw err;
    }
    return payload;
  }

  // --- DOM Refs ---
  const authView = document.getElementById("auth-view");
  const appShell = document.getElementById("app-shell");
  const loginForm = document.getElementById("login-form");
  const loginError = document.getElementById("login-error");
  const loginSubmit = document.getElementById("login-submit");

  const railLinks = document.querySelectorAll(".rail-link");
  const views = {
    scanner: document.getElementById("view-scanner"),
    chef: document.getElementById("view-chef"),
    coach: document.getElementById("view-coach"),
    trends: document.getElementById("view-trends"),
  };

  // --- First-Use Safety Notice ---
  const safetyNotice = document.getElementById("safety-notice");
  if (!localStorage.getItem("fg_safety_ack")) {
    safetyNotice.hidden = false;
  }
  document.getElementById("dismiss-safety-btn").addEventListener("click", () => {
    localStorage.setItem("fg_safety_ack", "1");
    safetyNotice.hidden = true;
  });

  // --- View Switching ---
  function switchView(name) {
    railLinks.forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.view === name);
    });
    Object.entries(views).forEach(([key, el]) => {
      el.hidden = key !== name;
      el.classList.toggle("is-active", key === name);
    });
    if (name === "trends" && state.data) {
      renderTrends(state.data);
    }
  }

  railLinks.forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.view));
  });

  // --- Scanner Mode Switcher (Food Check / Barcode / Menu Scan) ---
  const modeButtons = document.querySelectorAll(".mode-btn");
  const textScanForm = document.getElementById("text-scan-form");
  const barcodeForm = document.getElementById("barcode-form");
  const foodSearchInput = document.getElementById("food-search-input");
  const analyzeSubmitBtn = document.getElementById("analyze-submit-btn");

  function setScannerMode(mode) {
    stopCamera();
    state.scannerMode = mode;
    modeButtons.forEach((b) => {
      const active = b.dataset.mode === mode;
      b.classList.toggle("is-active", active);
      b.setAttribute("aria-selected", String(active));
    });

    textScanForm.hidden = mode === "barcode";
    barcodeForm.hidden = mode !== "barcode";

    document.getElementById("quick-checks-single").hidden = mode !== "single";
    document.getElementById("quick-checks-barcode").hidden = mode !== "barcode";
    document.getElementById("quick-checks-menu").hidden = mode !== "menu";

    if (mode === "menu") {
      foodSearchInput.placeholder =
        "Paste menu items or snap/upload a restaurant menu photo...";
      analyzeSubmitBtn.textContent = "Scan menu";
      document.getElementById("idle-heading").textContent = "Scan a full restaurant menu";
      document.getElementById("idle-sub").textContent =
        "Upload a photo of any menu page or paste dish names to sort into Safest Picks, Ask Server, and Avoid:";
    } else if (mode === "barcode") {
      document.getElementById("idle-heading").textContent = "Check official packaged labels";
      document.getElementById("idle-sub").textContent =
        "Free, unlimited Open Food Facts lookups with exact serving sugar and ingredient matching:";
    } else {
      foodSearchInput.placeholder =
        "Type any food or dish (e.g. Oreo, Pad Thai, Greek yogurt)...";
      analyzeSubmitBtn.textContent = "Check";
      document.getElementById("idle-heading").textContent = "Check a meal before eating";
      document.getElementById("idle-sub").textContent =
        "Type an item above, snap a photo, or try one of these quick checks:";
    }
  }

  modeButtons.forEach((btn) => {
    btn.addEventListener("click", () => setScannerMode(btn.dataset.mode));
  });

  // --- Offline Chef Card Cache ---
  function cacheChefCard(displayName, tracked, translation) {
    try {
      localStorage.setItem(
        "fg_cached_chef_card",
        JSON.stringify({ displayName, tracked, translation })
      );
    } catch {}
  }

  // --- Render Full State ---
  function renderState(data) {
    state.data = data;
    const u = data.user;
    const displayName = (u.name || "").trim() || u.username;
    const tracked = [...(u.common_allergies || []), ...(u.custom_list || [])];
    const used = data.total_sugar || 0;
    const goal = u.sugar_goal || 50;
    const rem = goal - used;
    const pct = Math.min(100, Math.round((used / goal) * 100));

    // Rail user & quota
    document.getElementById("rail-user-name").textContent = displayName;
    document.getElementById("rail-user-meta").textContent = `${u.age} yrs · ${u.weight} lbs`;
    if (data.ai_usage) {
      document.getElementById(
        "rail-quota"
      ).textContent = `${data.ai_usage.used} / ${data.ai_usage.limit} AI checks today`;
    }

    // Top instrument bar
    document.getElementById("bar-sugar-used").textContent = `${used}g`;
    document.getElementById("bar-sugar-limit").textContent = `/ ${goal}g`;
    const fill = document.getElementById("bar-sugar-fill");
    fill.style.width = `${pct}%`;
    fill.style.backgroundColor =
      used > goal ? "var(--danger)" : pct >= 75 ? "var(--warn)" : "var(--safe)";

    const statusEl = document.getElementById("bar-sugar-status");
    statusEl.textContent =
      rem < 0 ? `${Math.abs(rem)}g over daily limit` : `${rem}g remaining today`;
    statusEl.style.color = used > goal ? "var(--danger)" : "var(--ink-2)";

    const shortGoal = (u.fitness_profile || "Custom").split("(")[0].trim();
    document.getElementById("bar-sport-label").textContent = shortGoal;

    const barAllergens = document.getElementById("bar-allergens");
    if (tracked.length) {
      barAllergens.innerHTML = tracked
        .map((a) => `<span class="allergen-tag">${escapeHtml(a)}</span>`)
        .join("");
    } else {
      barAllergens.innerHTML = `<span class="allergen-none">None set</span>`;
    }

    // Daily log list
    renderDailyLog(data.daily_logs || []);

    // Chef Card & language sync
    const chefLangSelect = document.getElementById("chef-lang-select");
    if (!state.lastChefTranslation) {
      chefLangSelect.value = u.travel_mode ? u.travel_language : "English";
    }
    renderChefCard(displayName, tracked, state.lastChefTranslation);

    // Coach profile controls (only show custom synced goal callout when it differs from preset)
    const archSelect = document.getElementById("archetype-select");
    const matchingOpt = Array.from(archSelect.options).find((o) => o.value === u.fitness_profile);
    archSelect.value = matchingOpt ? u.fitness_profile : "Custom (Use Chat)";
    const activeGoalBlock = document.getElementById("active-goal-block");
    if (!matchingOpt && u.fitness_profile && u.fitness_profile !== "Custom (Use Chat)") {
      activeGoalBlock.hidden = false;
      document.getElementById("coach-active-goal").textContent = u.fitness_profile;
    } else {
      activeGoalBlock.hidden = true;
    }

    // Populate profile drawer fields
    document.getElementById("prof-name").value = u.name || "";
    document.getElementById("prof-age").value = u.age;
    document.getElementById("prof-weight").value = u.weight;
    document.getElementById("prof-sugar").value = u.sugar_goal;
    document.getElementById("prof-custom-allergies").value = u.custom_allergies || "";
    document.getElementById("prof-travel-mode").checked = Boolean(u.travel_mode);
    document.getElementById("prof-travel-lang").value = u.travel_language || "Spanish";
    document.querySelectorAll("#common-allergen-toggles .toggle-chip").forEach((chip) => {
      chip.classList.toggle("is-selected", (u.common_allergies || []).includes(chip.dataset.allergen));
    });

    if (!views.trends.hidden) {
      renderTrends(data);
    }
  }

  function renderDailyLog(logs) {
    const list = document.getElementById("daily-log-list");
    const clearBtn = document.getElementById("clear-today-btn");
    clearBtn.hidden = logs.length === 0;

    if (!logs.length) {
      list.innerHTML = `<div class="log-empty">Nothing logged yet today.</div>`;
      return;
    }
    list.innerHTML = logs
      .map((item) => {
        const isDanger = item.safety_status === "Allergen Found";
        return `
          <div class="log-row">
            <div class="log-main">
              <span class="status-indicator ${isDanger ? "danger" : "safe"}" title="${escapeHtml(
          item.safety_status
        )}"></span>
              <div style="min-width:0;">
                <div class="log-food">${escapeHtml(item.food_name)}</div>
                <div class="log-time">${escapeHtml(item.time)}</div>
              </div>
            </div>
            <div class="log-right">
              <span class="log-sugar tabular">${item.sugar}g</span>
              <button type="button" class="log-delete" data-log-id="${item.id}" title="Remove entry">&times;</button>
            </div>
          </div>
        `;
      })
      .join("");

    list.querySelectorAll(".log-delete").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          const updated = await api("/api/logs/clear", {
            method: "POST",
            body: JSON.stringify({ log_id: Number(btn.dataset.logId) }),
          });
          renderState(updated);
        } catch (err) {
          console.error(err);
        }
      });
    });
  }

  function renderChefCard(displayName, tracked, translation = null) {
    cacheChefCard(displayName, tracked, translation);
    document.getElementById("chef-guest-name").textContent = displayName;
    const headingEl = document.getElementById("chef-heading");
    const allergensEl = document.getElementById("chef-allergen-display");
    const protocolEl = document.getElementById("chef-protocol-text");

    if (translation) {
      headingEl.textContent = translation.heading || "ALLERGY ALERT — ATTENTION CHEF";
      const list =
        Array.isArray(translation.allergens) && translation.allergens.length
          ? translation.allergens
          : tracked;
      allergensEl.innerHTML = list.length
        ? list.map((a) => `<span class="chef-allergen-chip">${escapeHtml(a)}</span>`).join("")
        : `<span style="color:var(--ink-3);font-size:1rem;font-weight:500;">No allergens selected</span>`;
      protocolEl.textContent = translation.protocol || protocolEl.textContent;
    } else {
      headingEl.textContent = "ALLERGY ALERT — ATTENTION CHEF";
      allergensEl.innerHTML = tracked.length
        ? tracked.map((a) => `<span class="chef-allergen-chip">${escapeHtml(a)}</span>`).join("")
        : `<span style="color:var(--ink-3);font-size:1rem;font-weight:500;">No allergens selected — open Profile &amp; Safety to add yours.</span>`;
      protocolEl.textContent =
        "I have a severe food allergy to the ingredients listed above. Please use clean utensils, separate prep surfaces, and fresh gloves to prevent any cross-contamination.";
    }
  }

  // --- Download High-DPI Lock-Screen PNG of Medical Chef Card ---
  function downloadChefCardPng() {
    const canvas = document.createElement("canvas");
    canvas.width = 1080;
    canvas.height = 1440;
    const ctx = canvas.getContext("2d");

    // White card background
    ctx.fillStyle = "#FFFFFF";
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    // Outer crimson border
    ctx.strokeStyle = "#DC2626";
    ctx.lineWidth = 18;
    ctx.strokeRect(9, 9, canvas.width - 18, canvas.height - 18);

    // Top crimson banner
    ctx.fillStyle = "#DC2626";
    ctx.fillRect(0, 0, canvas.width, 230);

    // Medical cross + heading
    ctx.fillStyle = "#FFFFFF";
    ctx.fillRect(72, 82, 16, 64);
    ctx.fillRect(48, 106, 64, 16);

    ctx.font = "700 44px 'DM Sans', -apple-system, sans-serif";
    const heading = document.getElementById("chef-heading").textContent;
    ctx.fillText(heading.slice(0, 34), 140, 128);

    ctx.font = "700 24px 'DM Sans', -apple-system, sans-serif";
    ctx.fillStyle = "rgba(255,255,255,0.88)";
    ctx.fillText("SEVERE LIFE-THREATENING MEDICAL ALLERGY", 140, 174);

    // Allergens label
    ctx.fillStyle = "#63635D";
    ctx.font = "600 28px 'DM Sans', -apple-system, sans-serif";
    ctx.fillText("DO NOT SERVE ANYTHING CONTAINING", 72, 324);

    // Allergen pills
    const chips = Array.from(document.querySelectorAll("#chef-allergen-display .chef-allergen-chip")).map(
      (el) => el.textContent.trim()
    );
    const allergenList = chips.length ? chips : ["No allergens listed"];
    let x = 72;
    let y = 374;
    ctx.font = "700 48px 'DM Sans', -apple-system, sans-serif";
    allergenList.forEach((item) => {
      const textW = ctx.measureText(item).width;
      const boxW = textW + 64;
      const boxH = 92;
      if (x + boxW > canvas.width - 72) {
        x = 72;
        y += boxH + 22;
      }
      ctx.fillStyle = "#FEF2F2";
      ctx.strokeStyle = "#DC2626";
      ctx.lineWidth = 5;
      ctx.beginPath();
      ctx.roundRect(x, y, boxW, boxH, 16);
      ctx.fill();
      ctx.stroke();

      ctx.fillStyle = "#991B1B";
      ctx.fillText(item, x + 32, y + 62);
      x += boxW + 22;
    });

    // Divider
    const divY = Math.max(y + 150, 620);
    ctx.strokeStyle = "#E6E6E1";
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(72, divY);
    ctx.lineTo(canvas.width - 72, divY);
    ctx.stroke();

    // Guest name
    ctx.fillStyle = "#63635D";
    ctx.font = "600 28px 'DM Sans', -apple-system, sans-serif";
    ctx.fillText("GUEST", 72, divY + 72);

    ctx.fillStyle = "#141413";
    ctx.font = "700 48px 'DM Sans', -apple-system, sans-serif";
    ctx.fillText(document.getElementById("chef-guest-name").textContent, 72, divY + 134);

    // Protocol wrapped text
    ctx.fillStyle = "#63635D";
    ctx.font = "600 28px 'DM Sans', -apple-system, sans-serif";
    ctx.fillText("KITCHEN PROTOCOL", 72, divY + 230);

    ctx.fillStyle = "#141413";
    ctx.font = "500 36px 'DM Sans', -apple-system, sans-serif";
    const words = document.getElementById("chef-protocol-text").textContent.split(/\s+/);
    let line = "";
    let lineY = divY + 290;
    const maxW = canvas.width - 144;
    words.forEach((word) => {
      const test = line ? `${line} ${word}` : word;
      if (ctx.measureText(test).width > maxW) {
        ctx.fillText(line, 72, lineY);
        line = word;
        lineY += 52;
      } else {
        line = test;
      }
    });
    if (line) ctx.fillText(line, 72, lineY);

    // Footer brand mark
    ctx.fillStyle = "#63635D";
    ctx.font = "600 26px 'DM Sans', -apple-system, sans-serif";
    ctx.fillText("FoodGuard Medical Allergy Card", 72, canvas.height - 64);

    const a = document.createElement("a");
    a.download = "foodguard-chef-card.png";
    a.href = canvas.toDataURL("image/png");
    a.click();
  }

  document.getElementById("download-card-png-btn").addEventListener("click", downloadChefCardPng);

  // --- Trends View ---
  function renderTrends(data) {
    const weekly = data.weekly_sugar || [];
    const goal = data.user.sugar_goal || 50;
    const mount = document.getElementById("trends-chart");

    if (!weekly.length) {
      mount.innerHTML = `<p class="log-empty">Log a food item in the Scanner to see daily sugar trends.</p>`;
    } else {
      const width = 760;
      const height = 240;
      const pad = { top: 28, right: 24, bottom: 36, left: 42 };
      const plotW = width - pad.left - pad.right;
      const plotH = height - pad.top - pad.bottom;
      const maxVal = Math.max(goal, ...weekly.map((d) => d.total_sugar), 10) * 1.18;
      const yFor = (val) => pad.top + plotH - (val / maxVal) * plotH;
      const goalY = yFor(goal);

      const step = plotW / Math.max(weekly.length, 1);
      const barW = Math.min(54, Math.max(22, step * 0.48));

      const barsSvg = weekly
        .map((d, i) => {
          const cx = pad.left + step * i + step / 2;
          const x = cx - barW / 2;
          const y = yFor(d.total_sugar);
          const h = Math.max(2, pad.top + plotH - y);
          const fill = d.total_sugar > goal ? "#DC2626" : "#141413";
          return `
            <rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${barW.toFixed(1)}" height="${h.toFixed(1)}" rx="4" fill="${fill}" />
            <text x="${cx.toFixed(1)}" y="${(y - 7).toFixed(1)}" text-anchor="middle" font-size="11.5" font-weight="600" fill="#141413">${d.total_sugar}g</text>
            <text x="${cx.toFixed(1)}" y="${height - 10}" text-anchor="middle" font-size="11.5" fill="#63635D">${escapeHtml(d.label)}</text>
          `;
        })
        .join("");

      mount.innerHTML = `
        <svg viewBox="0 0 ${width} ${height}" style="width:100%;height:auto;display:block;" role="img" aria-label="Daily sugar intake bar chart">
          <line x1="${pad.left}" y1="${pad.top + plotH}" x2="${width - pad.right}" y2="${pad.top + plotH}" stroke="#E6E6E1" stroke-width="1" />
          <line x1="${pad.left}" y1="${goalY.toFixed(1)}" x2="${width - pad.right}" y2="${goalY.toFixed(1)}" stroke="#B45309" stroke-width="1.5" stroke-dasharray="5 4" />
          <text x="${width - pad.right}" y="${(goalY - 6).toFixed(1)}" text-anchor="end" font-size="11" font-weight="600" fill="#B45309">Goal ${goal}g</text>
          ${barsSvg}
        </svg>
      `;
    }

    const logs = data.recent_logs || data.daily_logs || [];
    const totalAll = logs.reduce((acc, item) => acc + (item.sugar || 0), 0);
    document.getElementById("history-summary").textContent = `${logs.length} ${
      logs.length === 1 ? "entry" : "entries"
    } · ${totalAll}g logged`;

    const tableWrap = document.getElementById("trends-table-wrap");
    if (!logs.length) {
      tableWrap.innerHTML = `<p class="log-empty">No meals logged yet.</p>`;
    } else {
      tableWrap.innerHTML = `
        <table class="data-table">
          <thead>
            <tr>
              <th>Date</th>
              <th>Time</th>
              <th>Food</th>
              <th>Sugar</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            ${logs
              .map(
                (l) => `
              <tr>
                <td class="tabular" style="color:var(--ink-2);">${escapeHtml(l.date || data.today || "")}</td>
                <td class="tabular" style="color:var(--ink-2);">${escapeHtml(l.time)}</td>
                <td style="font-weight:500;">${escapeHtml(l.food_name)}</td>
                <td class="tabular" style="font-weight:600;">${l.sugar}g</td>
                <td style="font-weight:600;color:${
                  l.safety_status === "Allergen Found" ? "var(--danger)" : "var(--safe)"
                };">${escapeHtml(l.safety_status)}</td>
              </tr>
            `
              )
              .join("")}
          </tbody>
        </table>
      `;
    }
  }

  // --- Auth Flow (Signed HTTP-Only Cookie) ---
  loginForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    loginError.hidden = true;
    const username = document.getElementById("login-username").value.trim();
    const password = document.getElementById("login-password").value;

    loginSubmit.disabled = true;
    loginSubmit.textContent = "Signing in...";
    try {
      const data = await api("/api/login", {
        method: "POST",
        body: JSON.stringify({ username, password }),
      });
      enterWorkspace(data);
    } catch (err) {
      loginError.textContent = err.message;
      loginError.hidden = false;
    } finally {
      loginSubmit.disabled = false;
      loginSubmit.textContent = "Continue";
    }
  });

  function enterWorkspace(data) {
    authView.hidden = true;
    appShell.hidden = false;
    document.getElementById("offline-banner").hidden = true;
    renderState(data);
    switchView("scanner");
  }

  document.getElementById("logout-btn").addEventListener("click", async () => {
    stopCamera();
    await api("/api/logout", { method: "POST" }).catch(() => {});
    state.data = null;
    state.chatHistory = [];
    state.lastChefTranslation = null;
    appShell.hidden = true;
    authView.hidden = false;
    document.getElementById("login-password").value = "";
  });

  // --- Analysis Result Renderer (Shared by AI Food, Menu, and Barcode) ---
  function showAnalysisResult(a) {
    const verdict = document.getElementById("analysis-verdict");
    verdict.className = `verdict-banner ${a.alert_status}`;
    if (a.source === "menu") {
      verdict.textContent = "Menu scan complete — confirm sauces and shared fryers with your server.";
    } else if (a.alert_status === "danger") {
      verdict.textContent =
        "Allergen warning — likely contains one or more of your tracked allergens.";
    } else if (a.alert_status === "safe") {
      verdict.textContent =
        "Clear of tracked allergens. Always verify packaging and cross-contact.";
    } else {
      verdict.textContent = "No tracked allergens set. Showing nutrition and portion guidance.";
    }

    document.getElementById("analysis-food-title").textContent = a.food_name;
    const srcNote = document.getElementById("analysis-source-note");
    if (a.source === "barcode") {
      srcNote.textContent = "Official Open Food Facts label (0 AI quota used)";
      srcNote.hidden = false;
    } else {
      srcNote.hidden = true;
    }

    const sugarTag = document.getElementById("analysis-sugar-tag");
    if (a.sugar !== null && a.sugar !== undefined) {
      sugarTag.textContent = `${a.sugar}g sugar`;
      sugarTag.hidden = false;
    } else {
      sugarTag.hidden = true;
    }

    document.getElementById("analysis-markdown").innerHTML = renderMarkdown(a.markdown);
    document.getElementById("analysis-result").hidden = false;
  }

  async function runFoodAnalysis(payload) {
    const loading = document.getElementById("analysis-loading");
    const loadingText = document.getElementById("analysis-loading-text");
    const empty = document.getElementById("analysis-empty");
    const result = document.getElementById("analysis-result");

    loadingText.textContent =
      state.scannerMode === "menu"
        ? "Scanning menu dishes against your allergies and sport goal..."
        : "Checking ingredients, sugar content, and portion limits...";

    empty.hidden = true;
    result.hidden = true;
    loading.hidden = false;
    analyzeSubmitBtn.disabled = true;

    try {
      const data = await api("/api/analyze", {
        method: "POST",
        body: JSON.stringify({ mode: state.scannerMode, ...payload }),
      });
      renderState(data);
      showAnalysisResult(data.analysis);
    } catch (err) {
      showAnalysisResult({
        food_name: "Check could not complete",
        sugar: null,
        alert_status: "danger",
        markdown: err.message,
      });
    } finally {
      loading.hidden = true;
      analyzeSubmitBtn.disabled = false;
    }
  }

  async function runBarcodeLookup(code) {
    const clean = String(code || "").replace(/\D+/g, "");
    if (!clean) return;

    const loading = document.getElementById("analysis-loading");
    const loadingText = document.getElementById("analysis-loading-text");
    const empty = document.getElementById("analysis-empty");
    const result = document.getElementById("analysis-result");
    const btn = document.getElementById("barcode-submit-btn");

    loadingText.textContent = `Looking up barcode ${clean} on Open Food Facts...`;
    empty.hidden = true;
    result.hidden = true;
    loading.hidden = false;
    btn.disabled = true;

    try {
      const data = await api("/api/barcode", {
        method: "POST",
        body: JSON.stringify({ barcode: clean }),
      });
      renderState(data);
      showAnalysisResult(data.analysis);
    } catch (err) {
      showAnalysisResult({
        food_name: `Barcode ${clean}`,
        sugar: null,
        alert_status: "danger",
        markdown: err.message,
      });
    } finally {
      loading.hidden = true;
      btn.disabled = false;
    }
  }

  textScanForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const val = foodSearchInput.value.trim();
    if (!val) return;
    runFoodAnalysis({ text: val });
  });

  barcodeForm.addEventListener("submit", (e) => {
    e.preventDefault();
    runBarcodeLookup(document.getElementById("barcode-input").value);
  });

  document.querySelectorAll(".quick-check-btn[data-food]").forEach((btn) => {
    btn.addEventListener("click", () => {
      foodSearchInput.value = btn.dataset.food;
      runFoodAnalysis({ text: btn.dataset.food });
    });
  });

  document.querySelectorAll(".barcode-sample-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.getElementById("barcode-input").value = btn.dataset.barcode;
      runBarcodeLookup(btn.dataset.barcode);
    });
  });

  document.querySelectorAll(".menu-sample-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      foodSearchInput.value = btn.dataset.menu;
      runFoodAnalysis({ text: btn.dataset.menu });
    });
  });

  // Photo Upload
  const photoUploadInput = document.getElementById("photo-upload-input");
  document.getElementById("upload-photo-btn").addEventListener("click", () => {
    photoUploadInput.click();
  });
  photoUploadInput.addEventListener("change", (e) => {
    const file = e.target.files && e.target.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => runFoodAnalysis({ image_base64: reader.result });
    reader.readAsDataURL(file);
    e.target.value = "";
  });

  // Live Camera (Photo & Live BarcodeDetector)
  const cameraPanel = document.getElementById("camera-panel");
  const cameraVideo = document.getElementById("camera-video");
  const cameraCanvas = document.getElementById("camera-canvas");
  const captureBtn = document.getElementById("capture-photo-btn");
  const barcodeScanStatus = document.getElementById("barcode-scan-status");

  function stopCamera() {
    if (state.barcodeLoopId) {
      cancelAnimationFrame(state.barcodeLoopId);
      state.barcodeLoopId = null;
    }
    if (state.cameraStream) {
      state.cameraStream.getTracks().forEach((t) => t.stop());
      state.cameraStream = null;
    }
    cameraPanel.hidden = true;
    captureBtn.hidden = false;
    barcodeScanStatus.hidden = true;
  }

  document.getElementById("open-camera-btn").addEventListener("click", async () => {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      alert("Camera access is not available in this browser. Use the Photo button to upload an image.");
      return;
    }
    try {
      state.cameraStream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "environment" },
      });
      cameraVideo.srcObject = state.cameraStream;
      captureBtn.hidden = false;
      barcodeScanStatus.hidden = true;
      cameraPanel.hidden = false;
    } catch {
      alert("Could not open camera. Check browser permissions or upload a photo instead.");
    }
  });

  document.getElementById("scan-barcode-cam-btn").addEventListener("click", async () => {
    if (!("BarcodeDetector" in window)) {
      alert(
        "Live camera barcode scanning isn't supported in this browser. Type the UPC digits in the bar or try one of the sample barcodes below."
      );
      return;
    }
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      alert("Camera access is unavailable. Enter the barcode digits manually.");
      return;
    }
    try {
      const detector = new window.BarcodeDetector({
        formats: ["ean_13", "ean_8", "upc_a", "upc_e", "code_128"],
      });
      state.cameraStream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "environment" },
      });
      cameraVideo.srcObject = state.cameraStream;
      captureBtn.hidden = true;
      barcodeScanStatus.hidden = false;
      cameraPanel.hidden = false;

      const scanFrame = async () => {
        if (!state.cameraStream) return;
        try {
          const codes = await detector.detect(cameraVideo);
          if (codes && codes.length && codes[0].rawValue) {
            const code = codes[0].rawValue;
            document.getElementById("barcode-input").value = code;
            stopCamera();
            runBarcodeLookup(code);
            return;
          }
        } catch {}
        state.barcodeLoopId = requestAnimationFrame(scanFrame);
      };
      state.barcodeLoopId = requestAnimationFrame(scanFrame);
    } catch {
      alert("Could not start camera barcode scanner. Enter the digits manually instead.");
    }
  });

  document.getElementById("close-camera-btn").addEventListener("click", stopCamera);

  captureBtn.addEventListener("click", () => {
    const w = cameraVideo.videoWidth || 640;
    const h = cameraVideo.videoHeight || 480;
    cameraCanvas.width = w;
    cameraCanvas.height = h;
    cameraCanvas.getContext("2d").drawImage(cameraVideo, 0, 0, w, h);
    const dataUrl = cameraCanvas.toDataURL("image/jpeg", 0.85);
    stopCamera();
    runFoodAnalysis({ image_base64: dataUrl });
  });

  // Clear Today
  document.getElementById("clear-today-btn").addEventListener("click", async () => {
    const updated = await api("/api/logs/clear", {
      method: "POST",
      body: JSON.stringify({}),
    });
    renderState(updated);
  });

  // --- Medical Chef Card Actions ---
  document.getElementById("translate-card-btn").addEventListener("click", async () => {
    const lang = document.getElementById("chef-lang-select").value;
    const u = state.data.user;
    const displayName = (u.name || "").trim() || u.username;
    const tracked = [...(u.common_allergies || []), ...(u.custom_list || [])];

    if (lang === "English") {
      state.lastChefTranslation = null;
      renderChefCard(displayName, tracked, null);
      return;
    }

    const btn = document.getElementById("translate-card-btn");
    btn.disabled = true;
    btn.textContent = "Translating...";
    try {
      const res = await api("/api/chef-card/translate", {
        method: "POST",
        body: JSON.stringify({ language: lang }),
      });
      state.lastChefTranslation = res.translation;
      renderChefCard(displayName, tracked, res.translation);
      // refresh quota count
      api("/api/state").then(renderState).catch(() => {});
    } catch (err) {
      alert(err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "Translate";
    }
  });

  const fsOverlay = document.getElementById("fullscreen-overlay");
  const fsMount = document.getElementById("fullscreen-card-mount");

  document.getElementById("fullscreen-card-btn").addEventListener("click", () => {
    fsMount.innerHTML = "";
    const clone = document.getElementById("chef-card-surface").cloneNode(true);
    clone.removeAttribute("id");
    fsMount.appendChild(clone);
    fsOverlay.hidden = false;
  });

  document.getElementById("exit-fullscreen-btn").addEventListener("click", () => {
    fsOverlay.hidden = true;
  });

  // --- AI Coach ---
  document.getElementById("archetype-select").addEventListener("change", async (e) => {
    const archetype = e.target.value;
    const planWrap = document.getElementById("coach-plan-wrap");
    const planBody = document.getElementById("coach-plan-body");

    if (archetype === "Custom (Use Chat)") {
      planWrap.hidden = true;
    } else {
      planWrap.hidden = false;
      planBody.innerHTML = `<div class="loading-row"><span class="spinner"></span><span>Generating program overview...</span></div>`;
    }

    try {
      const data = await api("/api/coach/archetype", {
        method: "POST",
        body: JSON.stringify({ archetype }),
      });
      renderState(data);
      if (data.plan_markdown) {
        planWrap.hidden = false;
        planBody.innerHTML = renderMarkdown(data.plan_markdown);
      } else {
        planWrap.hidden = true;
      }
    } catch (err) {
      planBody.innerHTML = `<p style="color:var(--danger);">${escapeHtml(err.message)}</p>`;
    }
  });

  function renderChatStream() {
    const stream = document.getElementById("coach-messages");
    if (!state.chatHistory.length) return;
    stream.innerHTML = state.chatHistory
      .map((m) => {
        if (m.role === "user") {
          return `<div class="chat-bubble user">${escapeHtml(m.content)}</div>`;
        }
        const syncNote = m.updated_goal
          ? `<div class="goal-sync-note">Synced new goal to scanner: ${escapeHtml(m.updated_goal)}</div>`
          : "";
        return `
          <div class="chat-bubble assistant">
            <div class="chat-role-label">Coach</div>
            <div class="prose">${renderMarkdown(m.content)}</div>
            ${syncNote}
          </div>
        `;
      })
      .join("");
    stream.scrollTop = stream.scrollHeight;
  }

  async function sendCoachMessage(text) {
    const msg = text.trim();
    if (!msg) return;

    state.chatHistory.push({ role: "user", content: msg });
    renderChatStream();

    const stream = document.getElementById("coach-messages");
    const pending = document.createElement("div");
    pending.className = "loading-row";
    pending.innerHTML = `<span class="spinner"></span><span>Thinking...</span>`;
    stream.appendChild(pending);
    stream.scrollTop = stream.scrollHeight;

    const sendBtn = document.getElementById("coach-send-btn");
    sendBtn.disabled = true;

    try {
      const data = await api("/api/coach/chat", {
        method: "POST",
        body: JSON.stringify({ history: state.chatHistory }),
      });
      state.chatHistory.push({
        role: "assistant",
        content: data.reply,
        updated_goal: data.updated_goal,
      });
      renderState(data);
      renderChatStream();
    } catch (err) {
      state.chatHistory.push({ role: "assistant", content: `Error: ${err.message}` });
      renderChatStream();
    } finally {
      sendBtn.disabled = false;
    }
  }

  document.getElementById("coach-chat-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const input = document.getElementById("coach-chat-input");
    const val = input.value;
    input.value = "";
    sendCoachMessage(val);
  });

  document.querySelectorAll(".coach-prompt-btn").forEach((btn) => {
    btn.addEventListener("click", () => sendCoachMessage(btn.dataset.prompt));
  });

  // --- Profile & Safety Drawer ---
  const drawer = document.getElementById("profile-drawer");
  const backdrop = document.getElementById("drawer-backdrop");

  function openDrawer() {
    drawer.hidden = false;
    backdrop.hidden = false;
  }

  function closeDrawer() {
    drawer.hidden = true;
    backdrop.hidden = true;
  }

  document.getElementById("open-profile-btn").addEventListener("click", openDrawer);
  document.getElementById("edit-safety-btn").addEventListener("click", openDrawer);
  document.getElementById("close-drawer-btn").addEventListener("click", closeDrawer);
  backdrop.addEventListener("click", closeDrawer);

  document.querySelectorAll("#common-allergen-toggles .toggle-chip").forEach((chip) => {
    chip.addEventListener("click", () => chip.classList.toggle("is-selected"));
  });

  document.getElementById("profile-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = document.getElementById("save-profile-btn");
    btn.disabled = true;
    btn.textContent = "Saving...";

    const selectedCommon = Array.from(
      document.querySelectorAll("#common-allergen-toggles .toggle-chip.is-selected")
    ).map((c) => c.dataset.allergen);

    try {
      const updated = await api("/api/profile", {
        method: "POST",
        body: JSON.stringify({
          name: document.getElementById("prof-name").value.trim(),
          age: Number(document.getElementById("prof-age").value) || 30,
          weight: Number(document.getElementById("prof-weight").value) || 150,
          sugar_goal: Number(document.getElementById("prof-sugar").value) || 50,
          common_allergies: selectedCommon,
          custom_allergies: document.getElementById("prof-custom-allergies").value.trim(),
          travel_mode: document.getElementById("prof-travel-mode").checked,
          travel_language: document.getElementById("prof-travel-lang").value,
        }),
      });
      state.lastChefTranslation = null;
      renderState(updated);
      closeDrawer();
    } catch (err) {
      alert(err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "Save changes";
    }
  });

  // --- Keyboard Escape Handling ---
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (!fsOverlay.hidden) fsOverlay.hidden = true;
      else if (!drawer.hidden) closeDrawer();
    }
  });

  // --- Bootstrap (Cookie Session + Offline Chef Card Fallback) ---
  async function bootstrap() {
    try {
      const data = await api("/api/state");
      enterWorkspace(data);
      return;
    } catch (err) {
      if (err.status !== 401) {
        const cached = localStorage.getItem("fg_cached_chef_card");
        if (cached) {
          try {
            const parsed = JSON.parse(cached);
            authView.hidden = true;
            appShell.hidden = false;
            document.getElementById("offline-banner").hidden = false;
            renderChefCard(parsed.displayName, parsed.tracked || [], parsed.translation || null);
            switchView("chef");
            return;
          } catch {}
        }
      }
    }
    authView.hidden = false;
    appShell.hidden = true;
  }

  bootstrap();
})();

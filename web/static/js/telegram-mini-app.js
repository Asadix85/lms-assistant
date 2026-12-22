"use strict";

(() => {
  const tg = window.Telegram?.WebApp;
  const $ = (selector) => document.querySelector(selector);
  let accessToken = null;
  let syncTimer = null;

  if (tg) {
    tg.ready();
    tg.expand();
    try { tg.setHeaderColor("bg_color"); } catch (_) {}
    try { tg.setBackgroundColor(tg.themeParams?.bg_color || "#101827"); } catch (_) {}
  }

  function setStatus(target, message, kind = "") {
    const el = $(target);
    if (!el) return;
    el.textContent = message || "";
    el.className = "status" + (kind ? " " + kind : "");
  }

  async function api(path, options = {}) {
    const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
    if (accessToken) headers.Authorization = "Bearer " + accessToken;
    const response = await fetch("/api" + path, {
      ...options,
      headers,
      credentials: "omit",
      cache: "no-store",
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const error = new Error(data.detail || data.error || "خطای ارتباط با سرور");
      error.status = response.status;
      throw error;
    }
    return data;
  }

  function escapeText(value) {
    return String(value ?? "");
  }

  function renderList(selector, items, dateField) {
    const root = $(selector);
    root.replaceChildren();
    if (!items?.length) {
      const empty = document.createElement("p");
      empty.className = "empty";
      empty.textContent = "موردی برای نمایش نیست.";
      root.append(empty);
      return;
    }
    for (const item of items.slice(0, 6)) {
      const card = document.createElement("article");
      card.className = "item";
      const title = document.createElement("b");
      title.textContent = escapeText(item.title);
      const meta = document.createElement("small");
      const rawDate = item[dateField];
      let date = "";
      if (rawDate) {
        const parsed = new Date(rawDate);
        date = Number.isNaN(parsed.getTime())
          ? String(rawDate)
          : new Intl.DateTimeFormat("fa-IR", { dateStyle: "medium", timeStyle: "short" }).format(parsed);
      }
      meta.textContent = date || "زمان ثبت نشده";
      card.append(title, meta);
      root.append(card);
    }
  }

  async function loadDashboard() {
    setStatus("#global-status", "در حال دریافت اطلاعات…");
    const [dashboard, me] = await Promise.all([
      api("/dashboard"),
      api("/telegram/me"),
    ]);
    $("#name").textContent = me.user.full_name || "دانشجو";
    $("#username").textContent = me.user.username ? "شناسه LMS: " + me.user.username : "";
    const stats = dashboard.stats || {};
    $("#courses").textContent = stats.active_courses ?? stats.courses ?? 0;
    $("#pending").textContent = stats.pending_assignments ?? 0;
    $("#events").textContent = stats.events ?? 0;
    $("#overdue").textContent = stats.overdue_assignments ?? 0;
    $("#last-sync").textContent = dashboard.last_sync?.message || "هنوز گزارشی از همگام‌سازی ثبت نشده است.";
    renderList("#assignments", dashboard.upcoming_assignments, "deadline");
    renderList("#upcoming", dashboard.upcoming_events, "start_at");
    $("#auth").classList.add("hidden");
    $("#app").classList.remove("hidden");
    setStatus("#global-status", "اطلاعات به‌روز شد.", "success");
  }

  async function authenticate(linkCode = "") {
    if (!tg?.initData) {
      setStatus("#auth-status", "این صفحه باید از داخل تلگرام و در مینی‌اپ رسمی Uimate باز شود.", "error");
      return;
    }
    const button = $("#connect");
    button.disabled = true;
    setStatus("#auth-status", "در حال بررسی هویت تلگرام…");
    try {
      const body = { init_data: tg.initData };
      if (linkCode) body.link_code = linkCode;
      const result = await api("/telegram/auth", {
        method: "POST",
        body: JSON.stringify(body),
      });
      accessToken = result.access_token;
      await loadDashboard();
    } catch (error) {
      if (error.status === 400 && !linkCode) {
        setStatus("#auth-status", "حساب هنوز متصل نشده؛ کد اتصال سایت را وارد کن.");
      } else {
        setStatus("#auth-status", error.message, "error");
      }
      $("#auth").classList.remove("hidden");
    } finally {
      button.disabled = false;
    }
  }

  async function refresh() {
    try {
      await loadDashboard();
    } catch (error) {
      setStatus("#global-status", error.message, "error");
    }
  }

  async function syncLms() {
    $("#sync").disabled = true;
    $("#progress").style.width = "0%";
    setStatus("#sync-status", "در حال شروع همگام‌سازی…");
    try {
      const started = await api("/sync/start", { method: "POST", body: "{}" });
      if (!started.ok) throw new Error(started.error || "همگام‌سازی شروع نشد.");
      let attempts = 0;
      clearInterval(syncTimer);
      syncTimer = setInterval(async () => {
        try {
          const status = await api("/sync/status");
          const progress = status.progress;
          if (progress) {
            $("#progress").style.width = Math.max(0, Math.min(100, progress.percent || 0)) + "%";
            setStatus("#sync-status", progress.message || "در حال همگام‌سازی…");
          }
          attempts += 1;
          if (!status.running || attempts >= 90) {
            clearInterval(syncTimer);
            $("#sync").disabled = false;
            setStatus("#sync-status", status.running ? "همگام‌سازی همچنان در سرور ادامه دارد." : "همگام‌سازی پایان یافت.");
            await loadDashboard();
          }
        } catch (error) {
          clearInterval(syncTimer);
          $("#sync").disabled = false;
          setStatus("#sync-status", error.message, "error");
        }
      }, 2000);
    } catch (error) {
      $("#sync").disabled = false;
      setStatus("#sync-status", error.message, "error");
    }
  }

  $("#connect").addEventListener("click", () => {
    const code = $("#code").value.trim().toUpperCase();
    if (!/^[A-HJ-NP-Z2-9]{8}$/.test(code)) {
      setStatus("#auth-status", "کد باید ۸ حرف یا رقم معتبر باشد.", "error");
      return;
    }
    authenticate(code);
  });
  $("#refresh").addEventListener("click", refresh);
  $("#sync").addEventListener("click", syncLms);

  if (!tg?.initData) {
    setStatus("#auth-status", "برای استفاده، این صفحه را از داخل تلگرام باز کن.", "error");
  } else {
    const startParam = tg.initDataUnsafe?.start_param || "";
    const match = startParam.match(/^connect_([A-HJ-NP-Z2-9]{8})$/);
    if (match) $("#code").value = match[1];
    authenticate(match ? match[1] : "");
  }
})();

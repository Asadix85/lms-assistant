/* Telegram Mini App adapter for the shared Uimate frontend.
 * The short-lived access token is intentionally memory-only.
 */
"use strict";

(() => {
  const tg = window.Telegram?.WebApp;
  const initData = typeof tg?.initData === "string" ? tg.initData : "";
  const isTelegram = !!(tg && initData);
  const meta = document.querySelector('meta[name="uimate-api-base"]');
  const apiBase = (meta?.content || window.location.origin).replace(/\/$/, "");

  if (!isTelegram) {
    window.UimateTelegram = Object.freeze({
      isTelegram: false,
      apiBase,
      accessToken: null,
      ready: Promise.resolve(),
    });
    return;
  }

  try { tg.ready(); tg.expand(); } catch (_) {}

  // Telegram-native presentation and navigation, without changing the
  // shared app's saved/manual theme preference.
  document.documentElement.classList.add("telegram-mini-app");

  function applyTelegramTheme() {
    const params = tg.themeParams || {};
    const savedMode = localStorage.getItem("lms-theme-mode");
    const savedTheme = localStorage.getItem("lms-theme");
    if (savedMode === "system" || (savedMode !== "manual" && !savedTheme)) {
      document.body.dataset.theme = tg.colorScheme === "dark" ? "dark" : "light";
    }
    const cssVars = {
      "--tg-theme-bg-color": params.bg_color,
      "--tg-theme-text-color": params.text_color,
      "--tg-theme-hint-color": params.hint_color,
      "--tg-theme-link-color": params.link_color,
      "--tg-theme-button-color": params.button_color,
      "--tg-theme-button-text-color": params.button_text_color,
      "--tg-theme-secondary-bg-color": params.secondary_bg_color,
      "--tg-theme-header-bg-color": params.header_bg_color,
      "--tg-theme-section-bg-color": params.section_bg_color,
    };
    for (const [name, value] of Object.entries(cssVars)) {
      if (typeof value === "string" && value) {
        document.documentElement.style.setProperty(name, value);
      }
    }
    document.documentElement.style.colorScheme = tg.colorScheme === "dark" ? "dark" : "light";
  }

  function applyTelegramInsets() {
    const safe = tg.safeAreaInset || {};
    const content = tg.contentSafeAreaInset || {};
    const setInset = (name, value) => {
      const n = Number(value);
      document.documentElement.style.setProperty(name, Number.isFinite(n) && n > 0 ? n + "px" : "0px");
    };
    setInset("--tg-safe-top", safe.top);
    setInset("--tg-safe-bottom", safe.bottom);
    setInset("--tg-content-safe-top", content.top);
    setInset("--tg-content-safe-bottom", content.bottom);
  }

  function syncTelegramBackButton() {
    const hash = window.location.hash || "#/";
    const atRoot = hash === "#" || hash === "#/" || hash === "#";
    if (atRoot) tg.BackButton?.hide();
    else tg.BackButton?.show();
  }

  applyTelegramTheme();
  applyTelegramInsets();
  syncTelegramBackButton();
  try {
    tg.onEvent("themeChanged", applyTelegramTheme);
    tg.onEvent("safeAreaChanged", applyTelegramInsets);
    tg.onEvent("contentSafeAreaChanged", applyTelegramInsets);
    tg.onEvent("viewportChanged", applyTelegramInsets);
    tg.onEvent("viewportChanged", syncTelegramBackButton);
    tg.BackButton?.onClick(() => {
      if ((window.location.hash || "#/") !== "#/" && window.location.hash !== "#") {
        window.location.hash = "#/";
      } else {
        tg.close();
      }
    });
  } catch (_) {}
  window.addEventListener("hashchange", syncTelegramBackButton);

  let accessToken = null;
  let resolveReady;
  let rejectReady;
  const ready = new Promise((resolve, reject) => {
    resolveReady = resolve;
    rejectReady = reject;
  });

  window.UimateTelegram = {
    isTelegram: true,
    apiBase,
    get accessToken() { return accessToken; },
    ready,
  };

  function makeGate() {
    let root = document.getElementById("uimate-telegram-auth-gate");
    if (root) return root;
    root = document.createElement("div");
    root.id = "uimate-telegram-auth-gate";
    root.dir = "rtl";
    root.style.cssText = "position:fixed;inset:0;z-index:2147483000;background:#0b1428;color:#edf3ff;display:grid;place-items:center;padding:20px;font-family:Tahoma,Arial,sans-serif";
    const panel = document.createElement("section");
    panel.style.cssText = "width:min(100%,440px);padding:26px;border:1px solid #ffffff26;border-radius:22px;background:#14213b;box-shadow:0 20px 70px #0008";
    const title = document.createElement("h2");
    title.textContent = "اتصال امن به Uimate";
    title.style.cssText = "margin:0 0 10px;font-size:20px";
    const description = document.createElement("p");
    description.textContent = "برای ورود اولیه، در سایت Uimate وارد حساب خودت شو و از صفحه اتصال تلگرام یک کد یک‌بارمصرف بگیر.";
    description.style.cssText = "line-height:1.9;color:#b9c7df;font-size:14px";
    const open = document.createElement("button");
    open.type = "button";
    open.textContent = "باز کردن صفحه اتصال Uimate";
    open.style.cssText = "width:100%;padding:13px;border:0;border-radius:12px;background:#4f7cff;color:white;font:inherit;font-weight:bold;margin:8px 0;cursor:pointer";
    open.addEventListener("click", () => {
      const url = apiBase + "/telegram-connect";
      try { tg.openLink(url); } catch (_) { window.open(url, "_blank", "noopener"); }
    });
    const input = document.createElement("input");
    input.type = "text";
    input.inputMode = "text";
    input.autocomplete = "one-time-code";
    input.maxLength = 8;
    input.placeholder = "کد ۸ رقمی";
    input.setAttribute("aria-label", "کد اتصال");
    input.style.cssText = "width:100%;box-sizing:border-box;padding:14px;border-radius:12px;border:1px solid #ffffff35;background:#0b1428;color:white;text-align:center;letter-spacing:5px;font-size:20px;margin:10px 0;direction:ltr";
    input.addEventListener("input", () => { input.value = input.value.toUpperCase().replace(/[^A-HJ-NP-Z2-9]/g, "").slice(0, 8); });
    const submit = document.createElement("button");
    submit.type = "button";
    submit.textContent = "اتصال حساب";
    submit.style.cssText = "width:100%;padding:13px;border:0;border-radius:12px;background:#2563eb;color:white;font:inherit;font-weight:bold;cursor:pointer";
    const status = document.createElement("p");
    status.setAttribute("role", "status");
    status.style.cssText = "min-height:24px;color:#ffb4b4;font-size:13px;line-height:1.8";
    const note = document.createElement("p");
    note.textContent = "کد فقط ۱۰ دقیقه اعتبار دارد و یک‌بار قابل استفاده است. آن را برای هیچ‌کس ارسال نکن.";
    note.style.cssText = "color:#92a4c4;font-size:12px;line-height:1.8";
    panel.append(title, description, open, input, submit, status, note);
    root.append(panel);
    document.body.append(root);
    root._codeInput = input;
    root._submit = submit;
    root._status = status;
    return root;
  }

  async function exchange(linkCode) {
    const response = await fetch(apiBase + "/api/telegram/auth", {
      method: "POST",
      credentials: "omit",
      cache: "no-store",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ init_data: initData, ...(linkCode ? { link_code: linkCode } : {}) }),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const error = new Error(data.detail || "ورود به Uimate ناموفق بود.");
      error.status = response.status;
      throw error;
    }
    if (!data.access_token) throw new Error("سرور توکن دسترسی معتبری برنگرداند.");
    accessToken = data.access_token;
    const gate = document.getElementById("uimate-telegram-auth-gate");
    if (gate) gate.remove();
    resolveReady();
  }

  async function start() {
    try {
      await exchange("");
      return;
    } catch (error) {
      if (error.status !== 400) {
        const gate = makeGate();
        gate._status.textContent = error.message || "ارتباط با سرور برقرار نشد. دوباره تلاش کن.";
        const expired = error.status === 401;
        gate._submit.textContent = expired ? "بستن و باز کردن دوباره مینی‌اپ" : "تلاش دوباره";
        gate._submit.addEventListener("click", () => {
          if (expired) {
            try { tg.close(); } catch (_) { window.location.reload(); }
            return;
          }
          gate._submit.disabled = true;
          start().catch((e) => { gate._status.textContent = e.message; })
            .finally(() => { gate._submit.disabled = false; });
        });
        return;
      }
    }

    const gate = makeGate();
    gate._status.textContent = "حساب تلگرام هنوز متصل نیست. کد اتصال سایت را وارد کن.";
    const submitCode = async () => {
      const code = gate._codeInput.value.trim();
      if (!/^[A-HJ-NP-Z2-9]{8}$/.test(code)) {
        gate._status.textContent = "کد باید دقیقاً ۸ حرف یا رقم معتبر باشد.";
        return;
      }
      gate._submit.disabled = true;
      gate._status.textContent = "در حال اتصال حساب…";
      try {
        await exchange(code);
      } catch (error) {
        gate._status.textContent = error.message;
      } finally {
        gate._submit.disabled = false;
      }
    };
    gate._submit.addEventListener("click", submitCode);
    gate._codeInput.addEventListener("keydown", (event) => {
      if (event.key === "Enter") submitCode();
    });
  }

  async function createProxyNavigationUrl(url) {
    const response = await fetch(apiBase + "/api/jaam-proxy/navigation-ticket", {
      method: "POST",
      credentials: "omit",
      cache: "no-store",
      headers: {
        "Content-Type": "application/json",
        Authorization: "Bearer " + accessToken,
      },
      body: JSON.stringify({ url }),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok || !data.navigation_url) {
      throw new Error(data.detail || "باز کردن صفحه LMS ناموفق بود.");
    }
    return apiBase + data.navigation_url;
  }

  async function openProxy(url) {
    const popup = window.open("about:blank", "_blank");
    if (popup) popup.opener = null;
    try {
      const navigationUrl = await createProxyNavigationUrl(url);
      if (popup) popup.location.replace(navigationUrl);
      else window.location.assign(navigationUrl);
    } catch (error) {
      if (popup) popup.close();
      window.alert(error.message || "باز کردن صفحه LMS ناموفق بود.");
    }
    return popup;
  }

  window.UimateTelegram.openProxy = openProxy;

  // Intercept ordinary proxy anchors; the Bearer token never enters the URL.
  document.addEventListener("click", async (event) => {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    const link = event.target?.closest?.('a[href]');
    if (!link || link.hasAttribute("download")) return;

    let target;
    try { target = new URL(link.href, window.location.href); } catch (_) { return; }
    let apiOrigin;
    try { apiOrigin = new URL(apiBase).origin; } catch (_) { return; }
    if (
      (target.origin !== window.location.origin && target.origin !== apiOrigin)
      || target.pathname !== "/api/jaam-proxy"
      || !target.searchParams.has("url")
    ) return;

    event.preventDefault();
    const popup = link.target === "_blank" ? window.open("about:blank", "_blank") : null;
    if (popup) popup.opener = null;
    try {
      const navigationUrl = await createProxyNavigationUrl(target.searchParams.get("url"));
      if (popup) popup.location.replace(navigationUrl);
      else window.location.assign(navigationUrl);
    } catch (error) {
      if (popup) popup.close();
      window.alert(error.message || "باز کردن صفحه LMS ناموفق بود.");
    }
  });

  // Download-only API links need an authenticated fetch because an anchor
  // navigation cannot attach the in-memory Bearer token.
  document.addEventListener("click", async (event) => {
    const link = event.target?.closest?.('a[download][href^="/api/"]');
    if (!link || !link.download) return;
    event.preventDefault();
    try {
      const response = await fetch(apiBase + link.getAttribute("href"), {
        credentials: "omit",
        cache: "no-store",
        headers: { Authorization: "Bearer " + accessToken },
      });
      if (!response.ok) throw new Error("دانلود ناموفق بود.");
      const blob = await response.blob();
      const objectUrl = URL.createObjectURL(blob);
      const temp = document.createElement("a");
      temp.href = objectUrl;
      temp.download = link.download;
      document.body.append(temp);
      temp.click();
      temp.remove();
      setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
    } catch (error) {
      window.alert(error.message || "دانلود ناموفق بود.");
    }
  });

  start().catch((error) => {
    const gate = makeGate();
    gate._status.textContent = error.message || "خطای غیرمنتظره در ورود.";
  });
})();

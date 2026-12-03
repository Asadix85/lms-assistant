/* =========================================================================
   DEMO FETCH — همهٔ درخواست‌های /api/* را از DEMO_DATA جواب می‌دهد.
   قبل از app.js بارگذاری می‌شود؛ app.js اصلی بدون تغییر می‌ماند.
   ========================================================================= */
(function () {
  const D = window.DEMO_DATA;
  const clone = (x) => JSON.parse(JSON.stringify(x));
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  const db = {
    courses: clone(D.courses), assignments: clone(D.assignments), events: clone(D.events),
    posts: clone(D.posts), contents: clone(D.contents), changes: clone(D.changes),
    members: clone(D.members), locations: clone(D.locations),
    queraCourses: clone(D.queraCourses), queraAssignments: clone(D.queraAssignments),
    libraryCourses: clone(D.libraryCourses), libraryTopics: clone(D.libraryTopics),
    libraryItems: clone(D.libraryItems), libraryComments: clone(D.libraryComments),
    supportTickets: clone(D.supportTickets), supportMessages: clone(D.supportMessages),
    adminUsers: clone(D.adminUsers), audit: clone(D.audit),
    pending: clone(D.libraryPending), reports: clone(D.libraryReports),
    catalog: clone(D.catalogCourses), sessions: clone(D.sessions),
    places: clone(D.mapPlaces), groups: clone(D.mapGroups), myBuildings: clone(D.myBuildings),
  };

  const S = {
    logged: sessionStorage.getItem("demo:logged") === "1",
    role: sessionStorage.getItem("demo:role") || "user",
    name: sessionStorage.getItem("demo:name") || "",
    username: sessionStorage.getItem("demo:user") || "",
    running: false,
    lastSync: JSON.parse(sessionStorage.getItem("demo:lastSync") || "null"),
    prefs: Object.assign({ auto_sync: "1", auto_sync_hours: "6", default_page: "dashboard", deadline_warn_hours: "48", nav_badges: "1", density: "cozy", font_scale: "100", reduce_motion: "0", sync_order: "courses,contents,events,wall,members" }, JSON.parse(sessionStorage.getItem("demo:prefs") || "{}")),
    sync: Object.assign({ courses: true, contents: true, events: true, wall: true, members: true }, JSON.parse(sessionStorage.getItem("demo:sync") || "{}")),
    maintenance: false, maintenance_message: "",
  };
  const save = () => {
    sessionStorage.setItem("demo:logged", S.logged ? "1" : "0");
    sessionStorage.setItem("demo:role", S.role);
    sessionStorage.setItem("demo:name", S.name);
    sessionStorage.setItem("demo:user", S.username);
    sessionStorage.setItem("demo:prefs", JSON.stringify(S.prefs));
    sessionStorage.setItem("demo:sync", JSON.stringify(S.sync));
    if (S.lastSync) sessionStorage.setItem("demo:lastSync", JSON.stringify(S.lastSync));
  };

  const statsFor = (cid) => {
    const as = db.assignments.filter((a) => a.course_id === cid);
    return {
      open: as.filter((a) => !a.is_done).length,
      overdue: as.filter((a) => !a.is_done && a.is_expired).length,
      contents: db.contents.filter((c) => c.course_id === cid).length,
      posts: db.posts.filter((p) => p.course_id === cid).length,
    };
  };
  const detail = (cid) => ({
    course: db.courses.find((c) => c.id === cid) || {},
    assignments: db.assignments.filter((a) => a.course_id === cid),
    contents: db.contents.filter((c) => c.course_id === cid),
    posts: db.posts.filter((p) => p.course_id === cid),
    members: db.members.filter((m) => m.course_id === cid),
    locations: db.locations.filter((l) => l.course_id === cid),
    events: db.events.filter((e) => e.course_id === cid),
  });
  const findAssign = (id) => db.assignments.find((a) => a.id === id) || db.queraAssignments.find((a) => a.id === id);

  function route(method, path, q, body) {
    const J = (b, status = 200) => ({ status, body: b });
    // ---- auth ----
    if (path === "/auth/status") return J({ ok: true, lms_logged_in: S.logged, role: S.logged ? S.role : "user", full_name: S.name || (S.logged ? "دانشجوی نمونه" : ""), username: S.username || (S.logged ? "4043613005" : ""), quera_logged_in: S.logged, lms_session_live: S.logged });
    if (path === "/auth/login" && method === "POST") { S.logged = true; S.role = "user"; S.username = body.lms_username || "4043613005"; S.name = "دانشجوی نمونه"; save(); return J({ ok: true, full_name: S.name, username: S.username }); }
    if (path === "/auth/local-login" && method === "POST") { S.logged = true; S.role = "admin"; S.username = body.username || "admin"; S.name = "ادمین دمو"; save(); return J({ ok: true, full_name: S.name, username: S.username }); }
    if (path === "/auth/logout" && method === "POST") { S.logged = false; S.role = "user"; save(); return J({ ok: true }); }
    if (path === "/settings/theme") return J({ ok: true, theme: localStorage.getItem("lms-theme") || "dark" });
    if (path === "/settings/prefs") { if (method === "POST") { Object.assign(S.prefs, (body && body.prefs) || {}); save(); } return J({ ok: true, prefs: S.prefs }); }
    if (path === "/settings/sync") { if (method === "POST") { Object.assign(S.sync, body || {}); save(); } return J({ ok: true, ...S.sync }); }
    // ---- sync ----
    if (path === "/sync/status") return J({ ok: true, running: S.running, progress: { percent: S.running ? 45 : 0 }, last_sync: S.lastSync || { status: "never" } });
    if (path === "/sync/start" && method === "POST") { S.running = true; return J({ ok: true }); }
    // ---- dashboard / courses ----
    if (path === "/dashboard") { const d = clone(D.dashboard); d.stats.full_name = S.name; d.stats.pending_assignments = db.assignments.filter((a) => !a.is_done).length; d.recent_posts = db.posts.slice(0, 3); return J(d); }
    if (path === "/courses/overview") return J({ courses: db.courses.map((c) => ({ ...c, stats: statsFor(c.id) })) });
    if (path === "/courses" && method === "GET") return J(db.courses);
    let m = path.match(/^\/courses\/([^/]+)\/detail$/);
    if (m) return J(detail(decodeURIComponent(m[1])));
    // ---- assignments ----
    if (path === "/assignments" && method === "GET") return J(db.assignments.concat(db.queraAssignments.map((a) => ({ id: a.id, course_id: a.course_id, course_name: a.course_name, title: a.name, description: "", deadline: a.finish_time, submit_url: a.url, view_url: a.url, is_new: false, is_manual: false, is_done: a.is_done, is_expired: a.is_expired, source: "quera", response_count: 0 }))));
    if (path === "/assignments/manual" && method === "POST") { const id = "manual_demo_" + Date.now(); db.assignments.unshift({ id, course_id: body.course_id, course_name: (db.courses.find((c) => c.id === body.course_id) || {}).name || "", title: body.title, description: body.description || "", deadline: `${body.date}T${body.time}:00`, submit_url: null, view_url: null, is_new: true, is_manual: true, is_done: false, is_expired: false, source: "lms", response_count: 0 }); return J({ ok: true, id }); }
    if (path === "/assignments/bulk-done" && method === "POST") { (body.ids || []).forEach((id) => { const a = findAssign(id); if (a) a.is_done = !!body.done; }); return J({ ok: true, skipped: [] }); }
    m = path.match(/^\/assignments\/([^/]+)\/done$/);
    if (m && method === "POST") { const a = findAssign(decodeURIComponent(m[1])); if (a) a.is_done = q.get("done") === "true"; return J({ ok: true }); }
    m = path.match(/^\/assignments\/([^/]+)$/);
    if (m) { const a = db.assignments.find((x) => x.id === decodeURIComponent(m[1])); if (!a) return J({ detail: "پیدا نشد" }, 404); if (method === "PATCH") Object.assign(a, body); if (method === "DELETE") db.assignments.splice(db.assignments.indexOf(a), 1); return J({ ok: true }); }
    // ---- events ----
    if (path === "/events" && method === "GET") return J(db.events);
    if (path === "/events/manual" && method === "POST") { const id = "manual_demo_e" + Date.now(); db.events.push({ id, title: body.title, event_type: body.event_type, url: null, start_at: `${body.date}T${body.time}:00`, end_at: null, description: body.description || "", course_id: body.course_id, course_name: (db.courses.find((c) => c.id === body.course_id) || {}).name || "عمومی", is_new: true }); return J({ ok: true, id }); }
    m = path.match(/^\/events\/([^/]+)$/);
    if (m) { const e = db.events.find((x) => x.id === decodeURIComponent(m[1])); if (!e) return J({ detail: "پیدا نشد" }, 404); if (method === "PATCH") Object.assign(e, body); if (method === "DELETE") db.events.splice(db.events.indexOf(e), 1); return J({ ok: true }); }
    // ---- posts / contents / changes ----
    if (path === "/posts") return J(q.get("new_only") ? db.posts.filter((p) => p.is_new) : db.posts);
    if (path === "/posts/read" && method === "POST") { db.posts.forEach((p) => { p.is_new = false; }); return J({ ok: true }); }
    if (path === "/posts/read-bulk" && method === "POST") { db.posts.forEach((p) => { if ((body.ids || []).includes(String(p.id))) p.is_new = !!body.read; }); return J({ ok: true, updated: body.ids || [] }); }
    if (path === "/contents") return J(db.contents);
    if (path === "/contents/read-bulk" && method === "POST") { db.contents.forEach((c) => { if ((body.ids || []).includes(String(c.id))) c.is_new = !!body.read; }); return J({ ok: true, updated: body.ids || [] }); }
    if (path === "/changes") return J(db.changes);
    // ---- quera ----
    if (path === "/quera/assignments") return J(db.queraAssignments);
    if (path === "/quera/courses") return J(db.queraCourses);
    if (path === "/quera/sync" && method === "POST") return J({ ok: true, new: 1, updated: 2, total: db.queraAssignments.length });
    if (path === "/quera/connection") return J({ ok: true, configured: true, username: "demo_quera" });
    if (path === "/quera/cookie-status") return J({ ok: true, has_cookie: true });
    if (path === "/quera/cookie" || path === "/quera/credentials") return J({ ok: true });
    m = path.match(/^\/quera\/assignments\/([^/]+)\/done$/);
    if (m && method === "POST") { const a = db.queraAssignments.find((x) => x.id === decodeURIComponent(m[1])); if (a) a.is_done = q.get("done") === "true"; return J({ ok: true }); }
    // ---- map ----
    if (path === "/map/places" && method === "GET") return J({ ok: true, categories: [
      { id: "class", title: "کلاس و دانشکده", icon: "🏛" }, { id: "bus", title: "ایستگاه اتوبوس", icon: "🚌" }, { id: "metro", title: "مترو", icon: "🚇" }, { id: "food", title: "تغذیه و سلف", icon: "🍽" }, { id: "study", title: "کتابخانه و مطالعه", icon: "📚" }, { id: "dorm", title: "خوابگاه", icon: "🛏" }, { id: "sport", title: "ورزشی", icon: "🏅" }, { id: "health", title: "درمانی", icon: "🩺" }, { id: "service", title: "خدمات و اداری", icon: "🏢" }, { id: "gate", title: "درها و ورودی", icon: "🚪" }, { id: "parking", title: "پارکینگ", icon: "🅿️" },
    ], places: db.places, groups: db.groups, center: [32.60722, 51.6583], bbox: [32.59217, 51.64977, 32.62226, 51.66634], source: "demo", code_count: db.places.length, count: db.places.length, overlay_count: 0 });
    if (path === "/map/places" && method === "POST") { const id = "demo_p" + Date.now(); db.places.push(Object.assign({ id, readonly: false }, body)); return J({ ok: true, id }); }
    if (path === "/map/locations") return J(db.locations);
    if (path === "/map/my-classes") return J({ ok: true, supported: true, buildings: db.myBuildings });
    m = path.match(/^\/map\/places\/([^/]+)$/);
    if (m) { const p = db.places.find((x) => x.id === decodeURIComponent(m[1])); if (!p) return J({ detail: "پیدا نشد" }, 404); if (method === "PATCH") Object.assign(p, body); if (method === "DELETE") db.places.splice(db.places.indexOf(p), 1); return J({ ok: true }); }
    // ---- library ----
    if (path === "/library/terms") return J({ ok: true, accepted: true, required: false, is_admin: S.role === "admin", text: "منابع باید مرتبط با درس و قابل دسترس برای همه باشند. لینک‌های شخصیِ موقت حذف می‌شوند." });
    if (path === "/library/terms/accept" && method === "POST") return J({ ok: true });
    if (path === "/library/course-names") return J({ ok: true, names: db.libraryCourses.map((c) => c.course_name) });
    if (path === "/library/courses" && method === "GET") return J({ ok: true, courses: db.libraryCourses });
    if (path === "/library/search") return J({ ok: true, items: Object.values(db.libraryItems).flat().filter((i) => i.status === "approved") });
    m = path.match(/^\/library\/courses\/([^/]+)\/topics$/);
    if (m) { const n = decodeURIComponent(m[1]); if (method === "POST") { db.libraryTopics[n] = db.libraryTopics[n] || []; db.libraryTopics[n].push({ id: "t" + Date.now(), title: body.title }); return J({ ok: true }); } return J({ ok: true, topics: db.libraryTopics[n] || [] }); }
    m = path.match(/^\/library\/courses\/([^/]+)$/);
    if (m) { const n = decodeURIComponent(m[1]); return J({ ok: true, items: (db.libraryItems[n] || []).filter((i) => i.status === "approved" || i.submitter_name === "شما" || S.role === "admin"), topics: db.libraryTopics[n] || [] }); }
    m = path.match(/^\/library\/items\/([^/]+)\/(rating|comments|report)$/);
    if (m && method === "POST") { const it = Object.values(db.libraryItems).flat().find((x) => x.id === m[1]); if (m[2] === "rating" && it) { it.my_rating = body.score; it.rating_count = (it.rating_count || 0) + 1; } if (m[2] === "comments" && it) { (db.libraryComments[it.id] = db.libraryComments[it.id] || []).push({ id: "cm" + Date.now(), author_name: S.name || "شما", body: body.body, created_at: "الان" }); it.comment_count = (it.comment_count || 0) + 1; } if (m[2] === "report" && it) it.reported = true; return J({ ok: true }); }
    m = path.match(/^\/library\/items\/([^/]+)$/);
    if (m) { const it = Object.values(db.libraryItems).flat().find((x) => x.id === m[1]); if (!it) return J({ detail: "پیدا نشد" }, 404); if (method === "PATCH") Object.assign(it, body); if (method === "DELETE") { for (const k of Object.keys(db.libraryItems)) db.libraryItems[k] = db.libraryItems[k].filter((x) => x.id !== it.id); } return J({ ok: true, item: it, comments: db.libraryComments[it.id] || [] }); }
    if (path === "/library/items" && method === "POST") { const id = "l" + Date.now(); const it = Object.assign({ id, status: "pending", avg_rating: 0, rating_count: 0, my_rating: 0, comment_count: 0, submitter_name: "شما", created_at: "الان", can_edit: true, can_delete: true, reported: false }, body); (db.libraryItems[body.course_name] = db.libraryItems[body.course_name] || []).unshift(it); return J({ ok: true, item: it }); }
    // ---- library admin ----
    if (path === "/library/admin/catalog") { if (method === "POST") { db.catalog.push({ id: "cat" + Date.now(), name: body.name, code: body.code || "", term: body.term || "", is_active: true, item_count: 0 }); return J({ ok: true }); } return J({ ok: true, courses: db.catalog }); }
    if (path === "/library/admin/catalog/bulk" && method === "POST") { (body.courses || []).forEach((c, i) => db.catalog.push({ id: "cat" + Date.now() + i, name: c.name, code: c.code || "", term: c.term || "", is_active: true, item_count: 0 })); return J({ ok: true, created: (body.courses || []).length, skipped: 0 }); }
    if (path === "/library/admin/pending") return J({ ok: true, items: db.pending });
    if (path === "/library/admin/reports") return J({ ok: true, reports: db.reports });
    m = path.match(/^\/library\/admin\/(catalog|items|reports)\/([^/]+)(\/status|\/resolve)?$/);
    if (m && (method === "POST" || method === "PATCH" || method === "DELETE")) {
      if (m[1] === "items" && m[3] === "/status") { const it = Object.values(db.libraryItems).flat().find((x) => x.id === m[2]); if (it) { it.status = body.status; db.pending = db.pending.filter((x) => x.id !== it.id); } return J({ ok: true }); }
      if (m[1] === "reports" && m[3] === "/resolve") { db.reports = db.reports.filter((x) => x.id !== m[2]); return J({ ok: true }); }
      if (m[1] === "catalog") { const c = db.catalog.find((x) => x.id === m[2]); if (c && method === "PATCH") Object.assign(c, body); if (method === "DELETE") db.catalog = db.catalog.filter((x) => x.id !== m[2]); return J({ ok: true }); }
      return J({ ok: true });
    }
    // ---- support ----
    if (path === "/support/tickets" && method === "GET") return J({ ok: true, tickets: db.supportTickets });
    if (path === "/support/tickets" && method === "POST") { const id = "tk" + Date.now(); db.supportTickets.unshift({ id, subject: body.subject, status: "open", message_count: 1, created_at: "الان", updated_at: "الان", full_name: S.name, lms_username: S.username }); db.supportMessages[id] = [{ id: "sm" + Date.now(), author_name: S.name || "شما", body: body.body, created_at: "الان", is_staff: false }]; return J({ ok: true, ticket: { id, subject: body.subject, status: "open" } }); }
    m = path.match(/^\/support\/tickets\/([^/]+)(\/messages|\/status)?$/);
    if (m) { const id = m[1]; const tk = db.supportTickets.find((t) => t.id === id); if (!tk) return J({ detail: "پیدا نشد" }, 404);
      if (m[2] === "/messages" && method === "POST") { (db.supportMessages[id] = db.supportMessages[id] || []).push({ id: "sm" + Date.now(), author_name: S.name || "شما", body: body.body, created_at: "الان", is_staff: S.role === "admin" }); tk.message_count = (tk.message_count || 0) + 1; return J({ ok: true }); }
      if (m[2] === "/status" && method === "PATCH") { tk.status = body.status; return J({ ok: true }); }
      return J({ ok: true, ticket: tk, messages: db.supportMessages[id] || [] }); }
    if (path === "/support/admin/tickets") return J({ ok: true, tickets: db.supportTickets });
    m = path.match(/^\/support\/admin\/tickets\/([^/]+)\/status$/);
    if (m && method === "PATCH") { const tk = db.supportTickets.find((t) => t.id === m[1]); if (tk) tk.status = body.status; return J({ ok: true }); }
    // ---- admin ----
    if (S.role !== "admin" && path.startsWith("/admin")) return J({ detail: "دسترسی ادمین لازم است" }, 403);
    if (path === "/admin/users") return J({ ok: true, users: db.adminUsers, stats: { admins: db.adminUsers.filter((u) => u.role === "admin" && u.is_active).length, max_admins: 3 } });
    m = path.match(/^\/admin\/users\/([^/]+)\/(role|active|revoke-sessions)$/);
    if (m) { const u = db.adminUsers.find((x) => x.id === m[1]); if (u) { if (m[2] === "role") u.role = body.role; if (m[2] === "active") u.is_active = !!body.active; if (m[2] === "revoke-sessions") u.session_count = 0; } return J({ ok: true }); }
    if (path === "/admin/users/bulk" && method === "POST") { (body.ids || []).forEach((id) => { const u = db.adminUsers.find((x) => x.id === id); if (!u) return; if (body.action === "activate") u.is_active = true; if (body.action === "deactivate" && !u.is_self) u.is_active = false; if (body.action === "revoke") u.session_count = 0; }); return J({ ok: true, updated: body.ids || [], skipped: [] }); }
    if (path === "/admin/system") return J({ ok: true, maintenance: S.maintenance, maintenance_message: S.maintenance_message });
    if (path === "/admin/system/maintenance" && method === "POST") { S.maintenance = !!body.enabled; S.maintenance_message = body.message || ""; return J({ ok: true }); }
    if (path === "/admin/audit") return J({ ok: true, items: db.audit });
    if (path === "/admin/backup" && method === "POST") return J({ ok: true, filename: "demo-backup.db", size_bytes: 245760, download: "#" });
    // ---- account ----
    if (path === "/account/sessions") return J({ ok: true, sessions: db.sessions, supported: true });
    if (path === "/account/sessions/revoke-all" && method === "POST") { db.sessions = []; return J({ ok: true }); }
    if (path === "/account" && method === "DELETE") { S.logged = false; save(); return J({ ok: true }); }
    // ---- fallback ----
    if (method === "GET") return J([]);
    return J({ ok: true });
  }

  // ---------- رهگیری fetch ----------
  const realFetch = window.fetch ? window.fetch.bind(window) : null;
  window.fetch = async (input, init = {}) => {
    const url = typeof input === "string" ? input : (input && input.url) || "";
    if (!url.startsWith("/api/")) return realFetch ? realFetch(input, init) : Promise.reject(new Error("fetch unavailable"));
    await sleep(80 + Math.random() * 140);
    const method = (init.method || "GET").toUpperCase();
    const clean = url.slice(4).split("?")[0];
    const q = new URLSearchParams(url.split("?")[1] || "");
    let body = null;
    try { body = init.body ? JSON.parse(init.body) : null; } catch (_) {}
    const r = route(method, clean, q, body);
    return new Response(JSON.stringify(r.body), { status: r.status, headers: { "Content-Type": "application/json" } });
  };

  // ---------- شبیه‌سازی SSE همگام‌سازی ----------
  window.EventSource = class DemoEventSource {
    constructor(url) { this.url = url; this._h = {}; this._closed = false; if (String(url).includes("/sync/stream")) setTimeout(() => this._run(), 250); }
    addEventListener(t, f) { (this._h[t] = this._h[t] || []).push(f); }
    removeEventListener() {}
    close() { this._closed = true; }
    _emit(t, d) { (this._h[t] || []).forEach((f) => f({ data: JSON.stringify({ data: d }) })); }
    _run() {
      const phases = [["login", 8, "ورود به LMS"], ["courses", 24, "دریافت درس‌ها"], ["schedules", 38, "دریافت برنامه هفتگی"], ["contents", 52, "دریافت محتواها"], ["events", 64, "دریافت رویدادها"], ["wall", 78, "دریافت وال و تکالیف"], ["members", 88, "دریافت اعضا"], ["quera", 96, "همگام‌سازی کوئرا"], ["done", 100, "پایان"]];
      let i = 0;
      const step = () => {
        if (this._closed) return;
        const [ph, pc, msg] = phases[i++];
        this._emit("progress", { phase: ph, percent: pc, current: i, total: phases.length, message: msg });
        if (i < phases.length) setTimeout(step, 380);
        else {
          S.running = false;
          S.lastSync = { at: new Date().toISOString().replace("T", " ").slice(0, 19), status: "success", summary: "۵ درس · ۹ تکلیف · ۵ رویداد" };
          save();
          this._emit("result", { ok: true, summary: S.lastSync.summary });
        }
      };
      step();
    }
  };

  // ---------- سرویس‌ورکر در دمو غیرفعال ----------
  try {
    if (navigator.serviceWorker) {
      navigator.serviceWorker.register = () => Promise.resolve(null);
      navigator.serviceWorker.getRegistration = () => Promise.resolve(null);
    }
  } catch (_) {}
})();
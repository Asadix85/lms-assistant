/* =========================================================================
   DEMO DATA — دادهٔ ساختگی برای نسخهٔ نمایشی (GitHub Pages)
   ========================================================================= */
(function () {
  const now = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  const day = (off) => { const d = new Date(now); d.setDate(d.getDate() + off); return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`; };
  const iso = (off, hm = "23:59") => `${day(off)}T${hm}:00`;
  const ago = (h) => new Date(Date.now() - h * 3600e3).toISOString().replace("T", " ").slice(0, 19);

  const courses = [
    { id: "c1", name: "مدارهای منطقی", teacher: "دکتر رضایی", code: "36-20-101", term: "04", domain: "lms4", status: "active", source: "lms", url: "https://lms4.ui.ac.ir/course/view.php?id=101", group_id: "101", last_activity: ago(3) },
    { id: "c2", name: "ریاضی مهندسی", teacher: "دکتر محمدی", code: "36-20-001", term: "04", domain: "lms4", status: "active", source: "lms", url: "https://lms4.ui.ac.ir/course/view.php?id=102", group_id: "102", last_activity: ago(26) },
    { id: "c3", name: "برنامه‌سازی پیشرفته", teacher: "دکتر کریمی", code: "36-20-205", term: "04", domain: "lms4", status: "active", source: "lms", url: "https://lms4.ui.ac.ir/course/view.php?id=103", group_id: "103", last_activity: ago(50) },
    { id: "c4", name: "فیزیک ۱", teacher: "دکتر احمدی", code: "36-20-010", term: "03", domain: "lms4", status: "finished", source: "lms", url: "https://lms4.ui.ac.ir/course/view.php?id=90", group_id: "90", last_activity: ago(2400) },
    { id: "quera_7701", name: "برنامه‌نویسی پیشرفته (کوئرا)", teacher: "کوئرا", code: "", term: "04", domain: "quera", status: "active", source: "quera", url: "https://quera.org/course/7701", group_id: "7701", last_activity: ago(8) },
  ];

  const assignments = [
    { id: "a1", course_id: "c1", course_name: "مدارهای منطقی", title: "تمرین فصل ۲: ساده‌سازی عبارات", description: "مسائل ۱ تا ۸ فصل دوم کتاب", deadline: iso(2, "18:00"), deadline_jalali: null, submit_url: "https://lms4.ui.ac.ir/mod/assign/view.php?id=11", view_url: "https://lms4.ui.ac.ir/mod/assign/view.php?id=11", is_new: true, is_manual: false, is_done: false, is_expired: false, source: "lms", response_count: 0 },
    { id: "a2", course_id: "c1", course_name: "مدارهای منطقی", title: "گزارش آزمایشگاه: گیت‌های پایه", description: "", deadline: iso(-1, "23:59"), deadline_jalali: null, submit_url: null, view_url: null, is_new: false, is_manual: false, is_done: false, is_expired: true, source: "lms", response_count: 0 },
    { id: "a3", course_id: "c2", course_name: "ریاضی مهندسی", title: "مسائل سری ۳: تبدیل لاپلاس", description: "فقط مسائل فرد", deadline: iso(5, "20:00"), deadline_jalali: null, submit_url: "https://lms4.ui.ac.ir/mod/assign/view.php?id=22", view_url: null, is_new: false, is_manual: false, is_done: false, is_expired: false, source: "lms", response_count: 0 },
    { id: "a4", course_id: "c3", course_name: "برنامه‌سازی پیشرفته", title: "پروژه میان‌ترم: سیستم کتابخانه", description: "پیاده‌سازی با Java و ساختار داده مناسب", deadline: iso(9, "23:59"), deadline_jalali: null, submit_url: null, view_url: null, is_new: true, is_manual: false, is_done: false, is_expired: false, source: "lms", response_count: 0 },
    { id: "a5", course_id: "c2", course_name: "ریاضی مهندسی", title: "تمرین سری ۲", description: "", deadline: iso(-4, "20:00"), deadline_jalali: null, submit_url: null, view_url: null, is_new: false, is_manual: false, is_done: true, is_expired: false, source: "lms", response_count: 1 },
    { id: "a6", course_id: "c1", course_name: "مدارهای منطقی", title: "تکلیف دستی: مرور فصل ۱", description: "فقط برای خودم", deadline: iso(1, "21:00"), deadline_jalali: null, submit_url: null, view_url: null, is_new: false, is_manual: true, is_done: false, is_expired: false, source: "lms", response_count: 0 },
  ];

  const queraAssignments = [
    { id: "quera_q1", course_id: "quera_7701", course_name: "برنامه‌نویسی پیشرفته (کوئرا)", name: "تمرین سری اول", finish_time: iso(3, "23:59"), is_done: false, is_expired: false, url: "https://quera.org/assignments/1", problems_count: 4, problems: [{ id: "p1", name: "مسئله ۱", is_submitted: true }, { id: "p2", name: "مسئله ۲", is_submitted: true }, { id: "p3", name: "مسئله ۳", is_submitted: false }, { id: "p4", name: "مسئله ۴", is_submitted: false }] },
    { id: "quera_q2", course_id: "quera_7701", course_name: "برنامه‌نویسی پیشرفته (کوئرا)", name: "تمرین سری دوم", finish_time: iso(-2, "23:59"), is_done: false, is_expired: true, url: "https://quera.org/assignments/2", problems_count: 3, problems: [{ id: "p5", name: "مسئله ۱", is_submitted: false }, { id: "p6", name: "مسئله ۲", is_submitted: false }, { id: "p7", name: "مسئله ۳", is_submitted: false }] },
    { id: "quera_q3", course_id: "quera_7701", course_name: "برنامه‌نویسی پیشرفته (کوئرا)", name: "تمرین سری سوم", finish_time: iso(12, "23:59"), is_done: true, is_expired: false, url: "https://quera.org/assignments/3", problems_count: 3, problems: [{ id: "p8", name: "مسئله ۱", is_submitted: true }, { id: "p9", name: "مسئله ۲", is_submitted: true }, { id: "p10", name: "مسئله ۳", is_submitted: true }] },
  ];
  const queraCourses = [{ id: "quera_7701", name: "برنامه‌نویسی پیشرفته (کوئرا)", url: "https://quera.org/course/7701" }];

  const events = [
    { id: "e1", title: "آزمون میان‌ترم مدارهای منطقی", event_type: "exam", url: null, start_at: iso(6, "10:00"), end_at: iso(6, "11:30"), description: "فصل ۱ تا ۳", course_id: "c1", course_name: "مدارهای منطقی", is_new: false },
    { id: "e2", title: "جلسهٔ رفع اشکال ریاضی", event_type: "live_session", url: "https://lms4.ui.ac.ir/mod/page/view.php?id=31", start_at: iso(0, "16:00"), end_at: iso(0, "17:30"), description: "آنلاین", course_id: "c2", course_name: "ریاضی مهندسی", is_new: true },
    { id: "e3", title: "کلاس آنلاین برنامه‌سازی", event_type: "live_session", url: "https://lms4.ui.ac.ir/mod/page/view.php?id=32", start_at: iso(0, "08:00"), end_at: iso(0, "09:30"), description: "", course_id: "c3", course_name: "برنامه‌سازی پیشرفته", is_new: false },
    { id: "e4", title: "اطلاعیهٔ تمدید مهلت پروژه", event_type: "announcement", url: null, start_at: iso(-1, "12:00"), end_at: null, description: "مهلت یک هفته تمدید شد", course_id: "c3", course_name: "برنامه‌سازی پیشرفته", is_new: false },
    { id: "e5", title: "آزمون کلاسی برنامه‌سازی", event_type: "exam", url: null, start_at: iso(13, "14:00"), end_at: null, description: "", course_id: "c3", course_name: "برنامه‌سازی پیشرفته", is_new: false },
  ];

  const posts = [
    { id: "p1", course_id: "c1", author: "دکتر رضایی", text: "سلام. مهلت تمرین فصل ۲ تا پایان روز چهارشنبه تمدید شد. حتماً بخش ساده‌سازی را با نقشهٔ کارنو حل کنید.", posted_at: ago(2), posted_at_jalali: null, post_url: null, is_new: true },
    { id: "p2", course_id: "c2", author: "دکتر محمدی", text: "جزوهٔ فصل ۴ (سری‌های فوریه) آپلود شد؛ قبل از جلسهٔ پنجشنبه مطالعه کنید.", posted_at: ago(20), posted_at_jalali: null, post_url: null, is_new: true },
    { id: "p3", course_id: "c3", author: "دکتر کریمی", text: "یادآوری: تحویل پروژه فقط از طریق سامانه، بدون ایمیل.", posted_at: ago(49), posted_at_jalali: null, post_url: null, is_new: false },
    { id: "p4", course_id: "c1", author: "دستیار درس", text: "کلاس جبرانی روز دوشنبه ساعت ۱۴ در همین کلاس برگزار می‌شود.", posted_at: ago(75), posted_at_jalali: null, post_url: null, is_new: false },
  ];

  const contents = [
    { id: "n1", course_id: "c1", course_name: "مدارهای منطقی", teacher: "دکتر رضایی", title: "جزوهٔ فصل ۳: فلاپ‌فلاپ‌ها", url: "https://example.com/files/f3.pdf", content_type: "pdf", filename: "chapter3.pdf", first_seen_at: ago(5), last_seen_at: ago(5) },
    { id: "n2", course_id: "c2", course_name: "ریاضی مهندسی", teacher: "دکتر محمدی", title: "اسلایدهای جلسهٔ ۵", url: "https://example.com/files/s5.pdf", content_type: "pdf", filename: "session5.pdf", first_seen_at: ago(26), last_seen_at: ago(26) },
    { id: "n3", course_id: "c3", course_name: "برنامه‌سازی پیشرفته", teacher: "دکتر کریمی", title: "سورس نمونهٔ پروژه", url: "https://example.com/files/sample.zip", content_type: "zip", filename: "sample.zip", first_seen_at: ago(9), last_seen_at: ago(9) },
    { id: "n4", course_id: "c1", course_name: "مدارهای منطقی", teacher: "دکتر رضایی", title: "حل تمرین سری ۱", url: "https://example.com/files/sol1.pdf", content_type: "pdf", filename: "sol1.pdf", first_seen_at: ago(120), last_seen_at: ago(120) },
    { id: "n5", course_id: "c2", course_name: "ریاضی مهندسی", teacher: "دکتر محمدی", title: "فیلم جلسهٔ ۴", url: "https://example.com/files/v4.mp4", content_type: "video", filename: "v4.mp4", first_seen_at: ago(60), last_seen_at: ago(60) },
  ];

  const members = [
    { id: "m1", course_id: "c1", name: "دکتر رضایی", member_type: "teacher", profile_url: null },
    { id: "m2", course_id: "c1", name: "محمد احمدی", member_type: "support", profile_url: null },
    { id: "m3", course_id: "c1", name: "سارا احمدی", member_type: "student", profile_url: null },
    { id: "m4", course_id: "c1", name: "علی رضایی", member_type: "student", profile_url: null },
    { id: "m5", course_id: "c1", name: "مریم کریمی", member_type: "student", profile_url: null },
    { id: "m6", course_id: "c2", name: "دکتر محمدی", member_type: "teacher", profile_url: null },
    { id: "m7", course_id: "c2", name: "حسین موسوی", member_type: "student", profile_url: null },
    { id: "m8", course_id: "c2", name: "زهرا نادری", member_type: "student", profile_url: null },
  ];

  const locations = [
    { course_id: "c1", course_name: "مدارهای منطقی", weekday: "شنبه", start_time: "10:00", end_time: "12:00", faculty: "دانشکده فنی و مهندسی", building: "مجتمع کلاس‌ها", location_text: "ساختمان فنی قدیم - کلاس ۱۰۱", lat: 32.6017, lng: 51.6586 },
    { course_id: "c1", course_name: "مدارهای منطقی", weekday: "دوشنبه", start_time: "14:00", end_time: "16:00", faculty: "دانشکده فنی و مهندسی", building: "مجتمع کلاس‌ها", location_text: "ساختمان فنی قدیم - کلاس ۱۰۱", lat: 32.6017, lng: 51.6586 },
    { course_id: "c2", course_name: "ریاضی مهندسی", weekday: "یکشنبه", start_time: "08:00", end_time: "10:00", faculty: "دانشکده ریاضی و آمار", building: "ساختمان ریاضی", location_text: "کلاس ۲۰۴", lat: 32.60578, lng: 51.66097 },
    { course_id: "c3", course_name: "برنامه‌سازی پیشرفته", weekday: "چهارشنبه", start_time: "16:00", end_time: "18:00", faculty: "دانشکده مهندسی کامپیوتر", building: "ساختمان کامپیوتر", location_text: "سایت ۲", lat: 32.60296, lng: 51.65729 },
  ];

  const changes = [
    { id: "ch1", entity_type: "content", type: "new", title: "جزوهٔ فصل ۳ اضافه شد", course_id: "c1", course_name: "مدارهای منطقی", teacher_name: "دکتر رضایی", detected_at: ago(5) },
    { id: "ch2", entity_type: "assignment", type: "new", title: "پروژهٔ میان‌ترم منتشر شد", course_id: "c3", course_name: "برنامه‌سازی پیشرفته", teacher_name: "دکتر کریمی", detected_at: ago(26) },
    { id: "ch3", entity_type: "post", type: "new", title: "پیام جدید: تمدید مهلت", course_id: "c1", course_name: "مدارهای منطقی", teacher_name: "دکتر رضایی", detected_at: ago(2) },
    { id: "ch4", entity_type: "event", type: "updated", title: "تاریخ آزمون میان‌ترم ثبت شد", course_id: "c1", course_name: "مدارهای منطقی", teacher_name: "دکتر رضایی", detected_at: ago(50) },
    { id: "ch5", entity_type: "content", type: "updated", title: "اسلایدهای جلسهٔ ۵ به‌روز شد", course_id: "c2", course_name: "ریاضی مهندسی", teacher_name: "دکتر محمدی", detected_at: ago(26) },
  ];

  const libraryCourses = [
    { course_name: "مدارهای منطقی", code: "36-20-101", term: "04", item_count: 3 },
    { course_name: "ریاضی مهندسی", code: "36-20-001", term: "04", item_count: 2 },
  ];
  const libraryTopics = {
    "مدارهای منطقی": [{ id: "t1", title: "جزوه" }, { id: "t2", title: "حل تمرین" }, { id: "t3", title: "ویدیو" }],
    "ریاضی مهندسی": [{ id: "t4", title: "جزوه" }, { id: "t5", title: "نمونه سؤال" }],
  };
  const libraryItems = {
    "مدارهای منطقی": [
      { id: "l1", course_name: "مدارهای منطقی", title: "جزوهٔ کامل دکتر رضایی", description: "همهٔ فصل‌ها با مثال حل‌شده", url: "https://example.com/lib/1", topic_id: "t1", topic_title: "جزوه", status: "approved", avg_rating: 4.6, rating_count: 12, my_rating: 0, comment_count: 2, submitter_name: "سارا احمدی", created_at: ago(200), can_edit: false, can_delete: false, reported: false },
      { id: "l2", course_name: "مدارهای منطقی", title: "حل‌التمرین سری ۲", description: "", url: "https://example.com/lib/2", topic_id: "t2", topic_title: "حل تمرین", status: "approved", avg_rating: 4.2, rating_count: 7, my_rating: 4, comment_count: 0, submitter_name: "علی رضایی", created_at: ago(90), can_edit: false, can_delete: false, reported: false },
      { id: "l3", course_name: "مدارهای منطقی", title: "ویدیوی آموزشی گیت‌های NAND", description: "ضبط جلسهٔ جبرانی", url: "https://example.com/lib/3", topic_id: "t3", topic_title: "ویدیو", status: "approved", avg_rating: 3.9, rating_count: 5, my_rating: 0, comment_count: 0, submitter_name: "مریم کریمی", created_at: ago(40), can_edit: false, can_delete: false, reported: false },
    ],
    "ریاضی مهندسی": [
      { id: "l4", course_name: "ریاضی مهندسی", title: "فرمول‌نامهٔ تبدیل‌ها", description: "خلاصهٔ یک‌صفحه‌ای", url: "https://example.com/lib/4", topic_id: "t4", topic_title: "جزوه", status: "approved", avg_rating: 4.8, rating_count: 9, my_rating: 5, comment_count: 0, submitter_name: "حسین موسوی", created_at: ago(150), can_edit: false, can_delete: false, reported: false },
      { id: "l5", course_name: "ریاضی مهندسی", title: "نمونه سؤال میان‌ترم ترم قبل", description: "با پاسخ تشریحی", url: "https://example.com/lib/5", topic_id: "t5", topic_title: "نمونه سؤال", status: "pending", avg_rating: 0, rating_count: 0, my_rating: 0, comment_count: 0, submitter_name: "شما", created_at: ago(6), can_edit: true, can_delete: true, reported: false },
    ],
  };
  const libraryComments = { l1: [
    { id: "cm1", author_name: "علی رضایی", body: "فصل ۳ عالی توضیح داده شده، ممنون.", created_at: ago(80) },
    { id: "cm2", author_name: "سارا احمدی", body: "نسخهٔ به‌روز با اصلاح صفحهٔ ۴۲ جایگزین شد.", created_at: ago(30) },
  ] };

  const supportTickets = [
    { id: "tk1", subject: "خطای همگام‌سازی در نسخهٔ دمو", status: "open", message_count: 1, created_at: ago(30), updated_at: ago(30), full_name: "دانشجوی نمونه", lms_username: "4043613005" },
    { id: "tk2", subject: "پیشنهاد: حالت تاریک برای نقشه", status: "answered", message_count: 2, created_at: ago(120), updated_at: ago(96), full_name: "دانشجوی نمونه", lms_username: "4043613005" },
  ];
  const supportMessages = {
    tk1: [{ id: "sm1", author_name: "دانشجوی نمونه", body: "در نسخهٔ دمو همگام‌سازی شبیه‌سازی می‌شود؛ فقط گزارش رابط.", created_at: ago(30), is_staff: false }],
    tk2: [
      { id: "sm2", author_name: "دانشجوی نمونه", body: "امکان تیره‌شدن کاشی‌های نقشه هست؟", created_at: ago(120), is_staff: false },
      { id: "sm3", author_name: "پشتیبانی", body: "بله؛ در تم تیره به‌صورت خودکار اعمال می‌شود. ممنون از پیشنهادت.", created_at: ago(96), is_staff: true },
    ],
  };

  const adminUsers = [
    { id: "u1", full_name: "محمد اسدی", lms_username: "4043613005", role: "admin", is_active: true, is_self: true, session_count: 2, created_at: ago(2400), last_login_at: ago(1) },
    { id: "u2", full_name: "سارا احمدی", lms_username: "4043613011", role: "user", is_active: true, is_self: false, session_count: 1, created_at: ago(1800), last_login_at: ago(5) },
    { id: "u3", full_name: "علی رضایی", lms_username: "4043613022", role: "user", is_active: false, is_self: false, session_count: 0, created_at: ago(1500), last_login_at: ago(700) },
    { id: "u4", full_name: "مریم کریمی", lms_username: "4043613033", role: "user", is_active: true, is_self: false, session_count: 3, created_at: ago(900), last_login_at: ago(20) },
  ];
  const audit = [
    { id: "au1", action: "login", actor_name: "محمد اسدی", actor_username: "4043613005", detail: "ورود موفق", created_at: ago(1) },
    { id: "au2", action: "library.approve", actor_name: "محمد اسدی", actor_username: "4043613005", detail: "l4", created_at: ago(40) },
    { id: "au3", action: "user.deactivate", actor_name: "محمد اسدی", actor_username: "4043613005", detail: "u3", created_at: ago(300) },
    { id: "au4", action: "sync", actor_name: "سیستم", actor_username: "", detail: "همگام‌سازی خودکار", created_at: ago(6) },
  ];
  const libraryPending = [libraryItems["ریاضی مهندسی"][1]];
  const libraryReports = [{ id: "rp1", item_id: "l3", item_title: "ویدیوی آموزشی گیت‌های NAND", item_url: "https://example.com/lib/3", course_name: "مدارهای منطقی", reporter_name: "سارا احمدی", reason: "لینک خراب", created_at: ago(12) }];
  const catalogCourses = libraryCourses.map((c, i) => ({ id: "cat" + i, name: c.course_name, code: c.code, term: c.term, is_active: true, item_count: c.item_count }));
  const sessions = [
    { id: "s1", user_agent: "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36", created_at: ago(1), expires_at: iso(6, "00:00") },
    { id: "s2", user_agent: "Mozilla/5.0 (Linux; Android 14) Chrome/125 Mobile", created_at: ago(50), expires_at: iso(2, "00:00") },
  ];

  const mapGroups = [
    { id: "bus_ui", cat: "bus", title: "سرویس داخلی دانشگاه اصفهان", inst: "ui" },
    { id: "bus_mui", cat: "bus", title: "خط اتوبوس دانشگاه علوم پزشکی", inst: "mui" },
    { id: "bus_city", cat: "bus", title: "ایستگاه‌های شهری (شهرداری)", inst: "city" },
    { id: "cls_ui", cat: "class", title: "دانشکده‌های دانشگاه اصفهان", inst: "ui" },
    { id: "cls_mui", cat: "class", title: "دانشکده‌های علوم پزشکی", inst: "mui" },
  ];
  const P = (id, cat, name, lat, lng, extra = {}) => Object.assign({ id, cat, name, lat, lng, desc: "", hours: "", tags: [], lines: [], aliases: [], stop_code: "", headway: 0, service_start: "", service_end: "", origin_offset: 0, group: "", inst: "", readonly: false }, extra);
  const mapPlaces = [
    P("p_bus_1", "bus", "توقفگاه ۱ — مصلی", 32.62013, 51.65982, { group: "bus_ui", inst: "ui", stop_code: "1", lines: ["سرویس داخلی دانشگاه"], desc: "نخستین توقفگاه سرویس داخلی" }),
    P("p_bus_4", "bus", "توقفگاه ۴ — علوم تربیتی", 32.61016, 51.65838, { group: "bus_ui", inst: "ui", stop_code: "4", lines: ["سرویس داخلی دانشگاه"] }),
    P("p_bus_6", "bus", "توقفگاه ۶ — فنی مهندسی", 32.60149, 51.65806, { group: "bus_ui", inst: "ui", stop_code: "6", lines: ["سرویس داخلی دانشگاه"] }),
    P("p_bus_med", "bus", "ایستگاه اتوبوس علوم پزشکی", 32.61655, 51.66204, { group: "bus_mui", inst: "mui", lines: ["خط علوم پزشکی"] }),
    P("p_bus_azadi", "bus", "ایستگاه میدان آزادی", 32.62224, 51.66304, { group: "bus_city", inst: "city", lines: ["خط ۱۲ شهری", "خط ۴۵ شهری"] }),
    P("p_fac_ce", "class", "دانشکده مهندسی کامپیوتر", 32.60296, 51.65729, { group: "cls_ui", inst: "ui", hours: "۷ تا ۲۰", desc: "کلاس‌ها و سایت‌های کامپیوتر", tags: ["کلاس", "سایت"] }),
    P("p_fac_math", "class", "دانشکده ریاضی و آمار", 32.60578, 51.66097, { group: "cls_ui", inst: "ui", hours: "۷ تا ۲۰" }),
    P("p_fac_lit", "class", "دانشکده ادبیات و علوم انسانی", 32.6136, 51.65801, { group: "cls_ui", inst: "ui", hours: "۷ تا ۲۰" }),
    P("p_fac_dent", "class", "دانشکده دندانپزشکی", 32.60497, 51.6524, { group: "cls_mui", inst: "mui", hours: "۷ تا ۲۰" }),
    P("p_metro_ui", "metro", "ایستگاه مترو دانشگاه", 32.61487, 51.66354, { inst: "metro", headway: 12, service_start: "06:00", service_end: "22:00", line_order: 1, headway_peak: 8, desc: "نزدیک‌ترین ایستگاه مترو به دانشگاه" }),
    P("p_metro_azadi", "metro", "ایستگاه مترو آزادی", 32.62215, 51.6645, { inst: "metro", headway: 12, service_start: "06:00", service_end: "22:00", line_order: 0, headway_peak: 8 }),
    P("p_food", "food", "سلف دانشجویی اختران", 32.60243, 51.66008, { hours: "۱۰:۴۵ تا ۱۴:۱۵", tags: ["رزرو", "کارت تغذیه"] }),
    P("p_lib", "study", "کتابخانه مرکزی", 32.60938, 51.65894, { hours: "شنبه تا چهارشنبه ۷:۳۰–۱۹", tags: ["مطالعه", "امانت"] }),
    P("p_pool", "sport", "استخر دانشگاه", 32.62134, 51.66285, { hours: "سانس‌بندی" }),
    P("p_gate", "gate", "درب شمالی دانشگاه", 32.62219, 51.66013, { hours: "۶ تا ۲۲" }),
    P("p_health", "health", "مرکز درمانی الزهرا", 32.60935, 51.65325, { hours: "۲۴ ساعته" }),
  ];
  const myBuildings = [
    { key: "b1", name: "دانشکده فنی و مهندسی", lat: 32.60318, lng: 51.65766, building: "مجتمع کلاس‌ها", faculty: "دانشکده فنی و مهندسی",
      courses: [{ id: "c1", name: "مدارهای منطقی" }],
      sessions: [{ weekday: "شنبه", start: "10:00", end: "12:00", course_id: "c1", course_name: "مدارهای منطقی", room: "کلاس ۱۰۱" }, { weekday: "دوشنبه", start: "14:00", end: "16:00", course_id: "c1", course_name: "مدارهای منطقی", room: "کلاس ۱۰۱" }] },
    { key: "b2", name: "دانشکده مهندسی کامپیوتر", lat: 32.60296, lng: 51.65729, building: "ساختمان کامپیوتر", faculty: "دانشکده مهندسی کامپیوتر",
      courses: [{ id: "c3", name: "برنامه‌سازی پیشرفته" }],
      sessions: [{ weekday: "چهارشنبه", start: "16:00", end: "18:00", course_id: "c3", course_name: "برنامه‌سازی پیشرفته", room: "سایت ۲" }] },
  ];

  window.DEMO_DATA = {
    courses, assignments, events, posts, contents, members, locations, changes,
    queraCourses, queraAssignments,
    libraryCourses, libraryTopics, libraryItems, libraryComments,
    supportTickets, supportMessages,
    adminUsers, audit, libraryPending, libraryReports, catalogCourses, sessions,
    mapGroups, mapPlaces, myBuildings,
    dashboard: {
      stats: { courses: courses.length, active_courses: courses.filter((c) => c.status === "active").length, pending_assignments: assignments.filter((a) => !a.is_done).length, events: events.length, posts: posts.length, contents: contents.length, assignments: assignments.length, full_name: "" },
      alerts: [], recent_posts: posts.slice(0, 3), today_events: [], upcoming_assignments: [], upcoming_events: [], recent_changes: changes.slice(0, 3),
    },
  };
})();
import { fetch } from 'sdk';
import { UIMATE_BOT_SECRET } from './project_config.js';

const API_URL = 'https://uimate.onrender.com/api/telegram/bot/action';

export async function runAction(telegramUserId, action) {
  if (!UIMATE_BOT_SECRET || UIMATE_BOT_SECRET.includes('REPLACE_ME')) {
    throw new Error('تنظیم امن اتصال ربات هنوز انجام نشده است.');
  }
  const response = await fetch(API_URL, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-Uimate-Bot-Secret': UIMATE_BOT_SECRET,
    },
    body: JSON.stringify({ telegram_user_id: String(telegramUserId), action }),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail || 'ارتباط با Uimate ناموفق بود.');
  return data;
}

export function dashboardKeyboard() {
  return {
    inline_keyboard: [
      [{ text: '📋 مشاهده تکالیف', callback_data: 'assignments' }, { text: '📢 پیام‌های وال', callback_data: 'posts' }],
      [{ text: '📅 رویدادها و مهلت‌ها', callback_data: 'events' }, { text: '📚 لیست درس‌ها', callback_data: 'courses' }],
      [{ text: '➕ افزودن تکلیف دستی', callback_data: 'manual' }, { text: '🔄 همگام‌سازی فوری', callback_data: 'sync' }],
      [{ text: '⚙️ تنظیمات ربات', callback_data: 'settings' }, { text: '🚪 خروج از حساب', callback_data: 'logout' }],
      [{ text: '🚀 باز کردن مینی‌اپ Uimate', web_app: { url: 'https://app8931423726.tgcloud.ai/' } }],
    ],
  };
}

export function resultKeyboard(action) {
  const rows = [[{ text: '🔙 بازگشت به داشبورد', callback_data: 'dashboard' }]];
  if (action === 'manual' || action === 'settings' || action === 'logout') {
    rows.unshift([{ text: '🚀 باز کردن مینی‌اپ Uimate', web_app: { url: 'https://app8931423726.tgcloud.ai/' } }]);
  }
  return { inline_keyboard: rows };
}

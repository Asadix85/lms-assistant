import { api } from 'sdk';
import { dashboardKeyboard } from '../lib/bridge.js';

export default async function (message) {
  const text = (message.text || '').trim();
  if (text === '/start' || text.startsWith('/start ')) {
    await api.sendMessage({
      chat_id: message.chat.id,
      text: '🎓 <b>به Uimate خوش آمدی!</b>\n\nاز داشبورد زیر یکی از بخش‌ها را انتخاب کن. برای استفاده از امکانات شخصی، ابتدا حساب تلگرامت را از طریق مینی‌اپ به Uimate متصل کن.',
      parse_mode: 'HTML',
      reply_markup: dashboardKeyboard(),
      disable_web_page_preview: true,
    });
    return;
  }
  await api.sendMessage({
    chat_id: message.chat.id,
    text: 'برای نمایش داشبورد، دستور /start را بفرست.',
  });
}

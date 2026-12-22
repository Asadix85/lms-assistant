import { api } from 'sdk';
import { dashboardKeyboard, resultKeyboard, runAction } from '../lib/bridge.js';

export default async function (query) {
  const data = query.data || '';
  const chatId = query.message?.chat?.id;
  const messageId = query.message?.message_id;
  const telegramUserId = query.from?.id;

  if (!chatId || !messageId || !telegramUserId) {
    await api.answerCallbackQuery({ callback_query_id: query.id, text: 'درخواست نامعتبر است.' });
    return;
  }

  if (data === 'dashboard') {
    await api.editMessageText({
      chat_id: chatId,
      message_id: messageId,
      text: '🎓 <b>داشبورد Uimate</b>\n\nچه کاری برات انجام بدم؟',
      parse_mode: 'HTML',
      reply_markup: dashboardKeyboard(),
    });
    await api.answerCallbackQuery({ callback_query_id: query.id });
    return;
  }

  const allowed = ['assignments', 'posts', 'events', 'courses', 'manual', 'sync', 'settings', 'logout'];
  if (!allowed.includes(data)) {
    await api.answerCallbackQuery({ callback_query_id: query.id, text: 'گزینه نامعتبر است.' });
    return;
  }

  await api.answerCallbackQuery({ callback_query_id: query.id, text: 'در حال دریافت اطلاعات…' });
  try {
    const result = await runAction(telegramUserId, data);
    await api.editMessageText({
      chat_id: chatId,
      message_id: messageId,
      text: '<b>' + result.title + '</b>\n\n' + result.text,
      parse_mode: 'HTML',
      reply_markup: resultKeyboard(data),
      disable_web_page_preview: true,
    });
  } catch (error) {
    await api.editMessageText({
      chat_id: chatId,
      message_id: messageId,
      text: '❌ ' + String(error?.message || 'خطا در ارتباط با Uimate').slice(0, 800),
      reply_markup: resultKeyboard(data),
    });
  }
}

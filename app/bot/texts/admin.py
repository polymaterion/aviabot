"""Тексты админ-команд. Всегда на русском, не переводятся: админов мало, и
это внутренний инструмент (/users, /new_users, /broadcast, /stats и оповещения)."""

# --- Админ-команды ---

ADMIN_ONLY = "Эта команда доступна только администраторам бота."
USERS_LIST_HEADER = "👥 Всего пользователей: {count}"
NEW_USERS_LIST_HEADER = "🆕 Новых пользователей: {count}"
NO_NEW_USERS = "🆕 Новых пользователей нет."
USER_LINE = "{index}. {display_name} — id: {telegram_id}"

# --- Рассылка (/broadcast) ---

BROADCAST_ASK_CONTENT = (
    "📣 <b>Рассылка</b>\n\n"
    "Пришлите сообщение, которое получат все пользователи бота. "
    "Подойдёт текст, фото или видео с подписью - оформление сохранится."
)
BROADCAST_ASK_BUTTONS = (
    "Добавьте кнопки-ссылки: по одной на строку в формате\n"
    "<code>Текст кнопки - https://example.com</code>\n\n"
    "Максимум {max_buttons} кнопок. Если кнопки не нужны, нажмите «Без кнопок»."
)
BROADCAST_BAD_BUTTONS = "⚠️ {error}\n\nИсправьте и отправьте кнопки ещё раз."
BROADCAST_PREVIEW_FAILED = (
    "⚠️ Не удалось показать предпросмотр: {error}\nРассылка отменена."
)
BROADCAST_CONFIRM = "Так сообщение увидят пользователи. Получателей: {count}. Отправить?"
BROADCAST_SKIPPED_BLOCKED = "\nПропущено заблокировавших бота: {count}."
BROADCAST_NO_RECIPIENTS = "В базе нет пользователей - рассылать некому."
BROADCAST_STARTED = "🚀 Рассылка запущена ({count} получателей). Пришлю отчёт, когда закончу."
BROADCAST_ALREADY_RUNNING = "Другая рассылка ещё выполняется. Дождитесь отчёта."
BROADCAST_CANCELLED = "Рассылка отменена."
BROADCAST_NOTHING_TO_CANCEL = "Нет активной рассылки для отмены."
BROADCAST_EXPIRED = "Черновик рассылки устарел - начните заново командой /broadcast."
BROADCAST_REPORT = (
    "✅ Рассылка завершена\n"
    "Всего: {total}\n"
    "Доставлено: {sent}\n"
    "Заблокировали бота: {blocked} (в следующих рассылках пропускаются)\n"
    "Ошибок: {failed}"
)
BTN_BROADCAST_NO_BUTTONS = "Без кнопок"
BTN_BROADCAST_SEND = "✅ Отправить"
BTN_BROADCAST_CANCEL = "✖️ Отмена"

# --- Статистика (/stats) ---

STATS_REPORT = (
    "📊 <b>Статистика</b>\n\n"
    "👥 Пользователи\n"
    "Всего: {users_total}\n"
    "Новых за сутки: {users_24h}\n"
    "Новых за неделю: {users_7d}\n"
    "Заблокировали бота: {users_blocked}\n\n"
    "🔔 Подписки на цены\n"
    "Активных: {subscriptions_active}\n\n"
    "🔎 Поиски\n"
    "За сутки: {searches_24h}\n"
    "За неделю: {searches_7d}\n\n"
    "✉️ Уведомлений о ценах за неделю: {notifications_7d}\n\n"
    "🛫 Частые направления за неделю\n"
    "{top_routes}"
)
STATS_NO_ROUTES = "пока нет поисков"
STATS_ROUTE_LINE = "{index}. {origin} ➜ {destination}: {count}"

# --- Оповещения администратору ---

ALERT_HANDLER_ERROR = (
    "⚠️ <b>Ошибка в боте</b>\n"
    "Тип: <code>{error_type}</code>\n"
    "Сообщение: {message}\n"
    "Место: <code>{location}</code>\n"
    "Пользователь: {user_id}"
)
ALERT_MONITORING_DOWN = (
    "🚨 <b>Мониторинг цен не работает</b>\n"
    "Циклов подряд со сбоем: {failures}.\n"
    "{detail}\n"
    "Подписчики не получают уведомления о ценах."
)
ALERT_MONITORING_RECOVERED = "✅ Мониторинг цен снова работает."

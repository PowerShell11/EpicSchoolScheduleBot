# Импорт библиотек
from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
import os
from dotenv import load_dotenv
import datetime

# Загрузка переменных среды
load_dotenv("venv.env")

# Глобальные данные
schedule_data = {}  # {"monday": [...], "tuesday": [...], ...}
admin_ids = set(map(int, os.getenv("ADMIN_IDS", "").split(",")))  # ADMIN_IDS=123456789,987654321

# Состояния админа
admin_state = {}  # {user_id: {"action": "awaiting_day", "day": None}}

# Дни недели
DAYS_RU = {
    "monday": "Понедельник",
    "tuesday": "Вторник",
    "wednesday": "Среда",
    "thursday": "Четверг",
    "friday": "Пятница",
    "saturday": "Суббота",
    "sunday": "Воскресенье"
}

DAYS_EN = list(DAYS_RU.keys())

# Инициализация расписания
def init_schedule():
    global schedule_data
    if not schedule_data:
        schedule_data = {day: [] for day in DAYS_EN}

init_schedule()

# Проверка, админ ли пользователь
def is_admin(user_id: int) -> bool:
    return user_id in admin_ids

# Начало работы бота
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    if is_admin(user_id):
        await update.message.reply_text(
            "Привет, администратор! Используй:\n"
            "/set_schedule — загрузить расписание\n"
            "/view_schedule — посмотреть расписание\n"
            "/clear_schedule — очистить всё"
        )
    else:
        await update.message.reply_text(
            "Привет, ученик! Используй:\n"
            "/today — расписание на сегодня\n"
            "/tomorrow — на завтра\n"
            "/monday, /tuesday ... — по дням недели\n"
            "/week — вся неделя"
        )

# --- АДМИН: Загрузка расписания ---
async def set_schedule(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    if not is_admin(user_id):
        await update.message.reply_text("У вас нет прав администратора.")
        return

    admin_state[user_id] = {"action": "awaiting_day"}
    keyboard = [[day] for day in DAYS_RU.values()]
    reply_markup = ReplyKeyboardMarkup(keyboard, one_time_keyboard=True, resize_keyboard=True)
    await update.message.reply_text("Выберите день недели для редактирования:", reply_markup=reply_markup)

# --- АДМИН: Обработка выбора дня ---
async def handle_admin_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    if user_id not in admin_state:
        return  # не в режиме админ-ввода

    state = admin_state[user_id]
    text = update.message.text.strip()

    # Этап 1: ожидание дня
    if state["action"] == "awaiting_day":
        # Найти английский ключ по русскому названию
        selected_day = None
        for en, ru in DAYS_RU.items():
            if ru == text:
                selected_day = en
                break
        if not selected_day:
            await update.message.reply_text("Неверный день. Попробуйте снова.")
            return

        state["day"] = selected_day
        state["action"] = "awaiting_subjects"
        await update.message.reply_text(
            f"Введите предметы для {DAYS_RU[selected_day]} через запятую (например: Математика, Русский, Физ-ра):"
        )

    # Этап 2: ожидание списка предметов
    elif state["action"] == "awaiting_subjects":
        day = state["day"]
        subjects = [subj.strip() for subj in text.split(",") if subj.strip()]
        schedule_data[day] = subjects
        await update.message.reply_text(f"✅ Расписание для {DAYS_RU[day]} обновлено!")
        del admin_state[user_id]  # выходим из режима

# --- АДМИН: Просмотр расписания ---
async def view_schedule(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    if not is_admin(user_id):
        await update.message.reply_text("У вас нет прав администратора.")
        return

    msg = "📅 Текущее расписание:\n\n"
    for en_day, ru_day in DAYS_RU.items():
        subjects = schedule_data.get(en_day, [])
        if subjects:
            msg += f"🔹 {ru_day}: {', '.join(subjects)}\n"
        else:
            msg += f"🔹 {ru_day}: —\n"
    await update.message.reply_text(msg)

# --- АДМИН: Очистка расписания ---
async def clear_schedule(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    if not is_admin(user_id):
        await update.message.reply_text("У вас нет прав администратора.")
        return

    global schedule_data
    schedule_data = {day: [] for day in DAYS_EN}
    await update.message.reply_text("🗑️ Расписание полностью очищено.")

# --- УЧЕНИК: Расписание на сегодня ---
async def today(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    now = datetime.datetime.now()
    weekday = now.weekday()  # 0=Monday, 6=Sunday
    if weekday >= len(DAYS_EN):
        await update.message.reply_text("Сегодня выходной!")
        return

    day_en = DAYS_EN[weekday]
    subjects = schedule_data.get(day_en, [])
    if subjects:
        await update.message.reply_text(f"📅 {DAYS_RU[day_en]}:\n" + "\n".join([f"{i+1}. {subj}" for i, subj in enumerate(subjects)]))
    else:
        await update.message.reply_text(f"📅 {DAYS_RU[day_en]}: Уроков нет.")

# --- УЧЕНИК: Расписание на завтра ---
async def tomorrow(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    now = datetime.datetime.now()
    weekday = (now.weekday() + 1) % 7
    day_en = DAYS_EN[weekday]
    subjects = schedule_data.get(day_en, [])
    if subjects:
        await update.message.reply_text(f"📅 Завтра ({DAYS_RU[day_en]}):\n" + "\n".join([f"{i+1}. {subj}" for i, subj in enumerate(subjects)]))
    else:
        await update.message.reply_text(f"📅 Завтра ({DAYS_RU[day_en]}): Уроков нет.")

# --- УЧЕНИК: Расписание по дням недели ---
async def day_schedule(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    command = update.message.text.strip().lstrip('/')
    day_en = command.lower()
    if day_en not in DAYS_RU:
        await update.message.reply_text("Используйте: /monday, /tuesday и т.д.")
        return

    subjects = schedule_data.get(day_en, [])
    if subjects:
        await update.message.reply_text(f"📅 {DAYS_RU[day_en]}:\n" + "\n".join([f"{i+1}. {subj}" for i, subj in enumerate(subjects)]))
    else:
        await update.message.reply_text(f"📅 {DAYS_RU[day_en]}: Уроков нет.")

# --- УЧЕНИК: Всё расписание на неделю ---
async def week(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = "📅 Расписание на неделю:\n\n"
    for en_day, ru_day in DAYS_RU.items():
        subjects = schedule_data.get(en_day, [])
        if subjects:
            lessons = "\n    ".join([f"{i+1}. {subj}" for i, subj in enumerate(subjects)])
            msg += f"🔹 {ru_day}:\n    {lessons}\n"
        else:
            msg += f"🔹 {ru_day}: —\n"
    await update.message.reply_text(msg)

# Главная функция
if __name__ == '__main__':
    TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
    application = Application.builder().token(TOKEN).build()

    # Общие команды
    application.add_handler(CommandHandler("start", start))

    # Админ команды
    application.add_handler(CommandHandler("set_schedule", set_schedule))
    application.add_handler(CommandHandler("view_schedule", view_schedule))
    application.add_handler(CommandHandler("clear_schedule", clear_schedule))

    # Ученические команды
    application.add_handler(CommandHandler("today", today))
    application.add_handler(CommandHandler("tomorrow", tomorrow))
    application.add_handler(CommandHandler("monday", day_schedule))
    application.add_handler(CommandHandler("tuesday", day_schedule))
    application.add_handler(CommandHandler("wednesday", day_schedule))
    application.add_handler(CommandHandler("thursday", day_schedule))
    application.add_handler(CommandHandler("friday", day_schedule))
    application.add_handler(CommandHandler("saturday", day_schedule))
    application.add_handler(CommandHandler("sunday", day_schedule))
    application.add_handler(CommandHandler("week", week))

    # Обработчик текста для админа (ввод дня и предметов)
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_admin_input))

    print("Бот запущен...")
    application.run_polling()
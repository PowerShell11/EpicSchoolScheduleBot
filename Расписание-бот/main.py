# Импорт библиотек
from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
from telegram.constants import ParseMode
import os
from dotenv import load_dotenv
import datetime
import openpyxl

# Загрузка переменных среды
load_dotenv("info.env")

# Глобальные данные
schedule_data = {}  # {"10А": {"monday": [...], ...}, ...}
user_data = {}      # {user_id: {"class": "10А", "state": ...}, ...}

# Безопасная загрузка ADMIN_IDS
admin_ids_raw = os.getenv("ADMIN_IDS", "").strip()
admin_ids = set(
    int(x.strip()) for x in admin_ids_raw.split(",") if x.strip().isdigit()
) if admin_ids_raw else set()

# Дни недели
DAYS_RU_TO_EN = {
    "Понедельник": "monday",
    "Вторник": "tuesday",
    "Среда": "wednesday",
    "Четверг": "thursday",
    "Пятница": "friday",
    "Суббота": "saturday",
    "Воскресенье": "sunday"
}

DAYS_EN_TO_RU = {en: ru for ru, en in DAYS_RU_TO_EN.items()}
DAYS_EN = list(DAYS_RU_TO_EN.values())

# Инициализация пустого расписания для примера
def init_schedule():
    global schedule_data
    if not schedule_data:
        # Пример: создадим пустое расписание для 10А и 9Б
        for cls in ["10А", "9Б"]:
            schedule_data[cls] = {day: [] for day in DAYS_EN}

init_schedule()

# Проверка, админ ли пользователь
def is_admin(user_id: int) -> bool:
    return user_id in admin_ids

# Начало работы бота
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    user_class = user_data.get(user_id, {}).get("class", None)

    if is_admin(user_id):
        await update.message.reply_text(
            "👋 Привет, администратор!\n"
            "Команды:\n"
            "/upload_excel — загрузить расписание из Excel\n"
            "/set_schedule — вручную задать расписание\n"
            "/view_schedule — посмотреть расписание\n"
            "/clear_schedule — очистить всё"
        )
    else:
        if user_class:
            await update.message.reply_text(
                f"👋 Привет! Твой класс: *{user_class}*.\n"
                "Команды:\n"
                "/today — расписание на сегодня\n"
                "/tomorrow — на завтра\n"
                "/week — вся неделя\n"
                "/setclass — сменить класс",
                parse_mode=ParseMode.MARKDOWN
            )
        else:
            await update.message.reply_text(
                "👋 Привет! Сначала установи свой класс командой:\n"
                "/setclass 10А"
            )

# --- УЧЕНИК: Установка класса ---
async def setclass(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    args = context.args

    if not args:
        await update.message.reply_text("Используй: /setclass 10А")
        return

    class_name = args[0].upper().strip()
    # Можно добавить валидацию: if class_name not in ["10А", "9Б", ...]

    if user_id not in user_data:
        user_data[user_id] = {}
    user_data[user_id]["class"] = class_name

    # Инициализируем расписание для класса, если его нет
    if class_name not in schedule_data:
        schedule_data[class_name] = {day: [] for day in DAYS_EN}

    await update.message.reply_text(f"✅ Твой класс установлен: *{class_name}*", parse_mode=ParseMode.MARKDOWN)

# --- АДМИН: Загрузка Excel ---
async def upload_excel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    if not is_admin(user_id):
        await update.message.reply_text("У вас нет прав администратора.")
        return

    if not update.message.document:
        await update.message.reply_text("Прикрепите Excel-файл (.xlsx).")
        return

    file = await update.message.document.get_file()
    file_path = f"temp_{user_id}.xlsx"
    await file.download_to_drive(file_path)

    try:
        await parse_excel_and_update_schedule(update, context, file_path, "10А")  # пока жёстко 10А, позже можно спросить
    except Exception as e:
        await update.message.reply_text(f"❌ Ошибка при обработке файла: {e}")
    finally:
        if os.path.exists(file_path):
            os.remove(file_path)

# --- Парсинг Excel ---
async def parse_excel_and_update_schedule(update: Update, context: ContextTypes.DEFAULT_TYPE, file_path: str, class_name: str):
    wb = openpyxl.load_workbook(file_path)
    ws = wb.active  # первый лист

    # Получаем заголовки (дни недели) из первой строки
    headers = []
    for col in ws.iter_cols(min_row=1, max_row=1, values_only=True):
        for cell in col:
            if cell and isinstance(cell, str):
                headers.append(cell.strip())
            else:
                headers.append(None)

    # Определяем, какие столбцы соответствуют дням
    day_columns = {}
    for col_idx, header in enumerate(headers):
        if header in DAYS_RU_TO_EN:
            day_columns[col_idx] = DAYS_RU_TO_EN[header]

    if not day_columns:
        await update.message.reply_text("❌ Не найдены дни недели в первой строке. Используйте: Понедельник, Вторник и т.д.")
        return

    # Инициализируем расписание для класса
    if class_name not in schedule_data:
        schedule_data[class_name] = {day: [] for day in DAYS_EN}

    # Читаем предметы по дням
    max_row = ws.max_row
    for col_idx, day_en in day_columns.items():
        subjects = []
        for row in range(2, max_row + 1):  # со второй строки
            cell_value = ws.cell(row=row, column=col_idx + 1).value
            if cell_value and isinstance(cell_value, str):
                subjects.append(cell_value.strip())
            elif cell_value is not None:
                subjects.append(str(cell_value).strip())
        schedule_data[class_name][day_en] = subjects

    await update.message.reply_text(f"✅ Расписание для класса *{class_name}* успешно загружено из Excel!", parse_mode=ParseMode.MARKDOWN)

# --- АДМИН: Ручной ввод расписания ---
async def set_schedule(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    if not is_admin(user_id):
        await update.message.reply_text("У вас нет прав администратора.")
        return

    # Спрашиваем класс
    await update.message.reply_text("Введите класс (например, 10А):")
    user_data[user_id] = {"state": "awaiting_class_for_schedule"}

# Обработчик текста для админа
async def handle_admin_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    text = update.message.text.strip()

    if user_id not in user_data or "state" not in user_data[user_id]:
        return

    state = user_data[user_id]["state"]

    # Этап 1: ожидание класса
    if state == "awaiting_class_for_schedule":
        class_name = text.upper()
        if class_name not in schedule_data:
            schedule_data[class_name] = {day: [] for day in DAYS_EN}
        user_data[user_id]["class"] = class_name
        user_data[user_id]["state"] = "awaiting_day_for_schedule"

        keyboard = [[day] for day in DAYS_RU_TO_EN.keys()]
        reply_markup = ReplyKeyboardMarkup(keyboard, one_time_keyboard=True, resize_keyboard=True)
        await update.message.reply_text(f"Выберите день для класса {class_name}:", reply_markup=reply_markup)

    # Этап 2: ожидание дня
    elif state == "awaiting_day_for_schedule":
        if text not in DAYS_RU_TO_EN:
            await update.message.reply_text("Неверный день. Выберите из кнопок.")
            return

        day_en = DAYS_RU_TO_EN[text]
        user_data[user_id]["day"] = day_en
        user_data[user_id]["state"] = "awaiting_subjects_for_schedule"
        await update.message.reply_text(
            f"Введите предметы для {text} через запятую (например: Математика, Русский, Физ-ра):"
        )

    # Этап 3: ожидание предметов
    elif state == "awaiting_subjects_for_schedule":
        class_name = user_data[user_id]["class"]
        day_en = user_data[user_id]["day"]
        subjects = [subj.strip() for subj in text.split(",") if subj.strip()]
        schedule_data[class_name][day_en] = subjects
        await update.message.reply_text(f"✅ Расписание для {class_name} ({DAYS_EN_TO_RU[day_en]}) обновлено!")
        del user_data[user_id]  # выходим из режима

# --- АДМИН: Просмотр расписания ---
async def view_schedule(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    if not is_admin(user_id):
        await update.message.reply_text("У вас нет прав администратора.")
        return

    msg = "📅 Расписание по классам:\n\n"
    for class_name, days in schedule_data.items():
        msg += f"🔸 *{class_name}*:\n"
        for en_day, ru_day in DAYS_EN_TO_RU.items():
            subjects = days.get(en_day, [])
            if subjects:
                subj_str = ", ".join(subjects)
                msg += f"   • {ru_day}: {subj_str}\n"
            else:
                msg += f"   • {ru_day}: —\n"
        msg += "\n"

    if len(msg) > 4000:  # Telegram message limit
        msg = msg[:3990] + "\n...(обрезано)"

    await update.message.reply_text(msg, parse_mode=ParseMode.MARKDOWN)

# --- АДМИН: Очистка ---
async def clear_schedule(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    if not is_admin(user_id):
        await update.message.reply_text("У вас нет прав администратора.")
        return

    global schedule_data
    schedule_data = {}
    init_schedule()
    await update.message.reply_text("🗑️ Всё расписание очищено.")

# --- УЧЕНИК: Расписание на сегодня ---
async def today(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await send_schedule_for_day(update, context, "today")

# --- УЧЕНИК: Расписание на завтра ---
async def tomorrow(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await send_schedule_for_day(update, context, "tomorrow")

# Вспомогательная функция
async def send_schedule_for_day(update: Update, context: ContextTypes.DEFAULT_TYPE, when: str):
    user_id = update.effective_user.id
    user_class = user_data.get(user_id, {}).get("class", None)

    if not user_class:
        await update.message.reply_text("Сначала установите класс: /setclass 10А")
        return

    now = datetime.datetime.now()
    if when == "today":
        weekday = now.weekday()
    else:  # tomorrow
        weekday = (now.weekday() + 1) % 7

    if weekday >= len(DAYS_EN):
        await update.message.reply_text("Сегодня выходной!")
        return

    day_en = DAYS_EN[weekday]
    day_ru = DAYS_EN_TO_RU[day_en]
    subjects = schedule_data.get(user_class, {}).get(day_en, [])

    if subjects:
        lessons = "\n".join([f"{i+1}. {subj}" for i, subj in enumerate(subjects)])
        await update.message.reply_text(f"📅 *{day_ru} ({user_class})*:\n{lessons}", parse_mode=ParseMode.MARKDOWN)
    else:
        await update.message.reply_text(f"📅 {day_ru} ({user_class}): Уроков нет.")

# --- УЧЕНИК: Расписание на неделю ---
async def week(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    user_class = user_data.get(user_id, {}).get("class", None)

    if not user_class:
        await update.message.reply_text("Сначала установите класс: /setclass 10А")
        return

    msg = f"📅 Расписание на неделю (*{user_class}*):\n\n"
    for en_day, ru_day in DAYS_EN_TO_RU.items():
        subjects = schedule_data.get(user_class, {}).get(en_day, [])
        if subjects:
            lessons = "\n    ".join([f"{i+1}. {subj}" for i, subj in enumerate(subjects)])
            msg += f"🔹 *{ru_day}*:\n    {lessons}\n"
        else:
            msg += f"🔹 *{ru_day}*: —\n"
        msg += "\n"

    if len(msg) > 4000:
        msg = msg[:3990] + "\n...(обрезано)"

    await update.message.reply_text(msg, parse_mode=ParseMode.MARKDOWN)

# --- Ученик: Узнать свой ID (удобно для админов) ---
async def myid(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    await update.message.reply_text(f"Ваш ID: `{user_id}`", parse_mode=ParseMode.MARKDOWN)

# Главная функция
if __name__ == '__main__':
    TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
    if not TOKEN:
        raise ValueError("TELEGRAM_BOT_TOKEN не задан в venv.env")

    application = Application.builder().token(TOKEN).build()

    # Общие команды
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("setclass", setclass))
    application.add_handler(CommandHandler("myid", myid))

    # Админ команды
    application.add_handler(CommandHandler("upload_excel", upload_excel))
    application.add_handler(CommandHandler("set_schedule", set_schedule))
    application.add_handler(CommandHandler("view_schedule", view_schedule))
    application.add_handler(CommandHandler("clear_schedule", clear_schedule))

    # Ученические команды
    application.add_handler(CommandHandler("today", today))
    application.add_handler(CommandHandler("tomorrow", tomorrow))
    application.add_handler(CommandHandler("week", week))

    # Обработчик документов (Excel)
    application.add_handler(MessageHandler(filters.Document.FileExtension("xlsx"), upload_excel))

    # Обработчик текста для админа (ввод класса, дня, предметов)
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_admin_input))

    print("✅ Бот запущен...")
    print(f"👮 Админы: {admin_ids}")
    application.run_polling()
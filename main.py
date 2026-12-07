import asyncio
import os
import aiosqlite
from aiohttp import web
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from config import BOT_TOKEN, ADMIN_IDS

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

WEBHOOK_PATH = "/webhook"
WEBHOOK_SECRET = "schoolbot2026"

async def init_db():
    async with aiosqlite.connect("school.db") as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS schedule (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                day TEXT,
                lesson_num INTEGER,
                subject TEXT
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS homework (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                subject TEXT,
                task TEXT,
                date_added TEXT
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT,
                date TEXT,
                description TEXT
            )
        """)
        await db.commit()

def main_menu(is_admin=False):
    buttons = [
        [InlineKeyboardButton(text="📅 Расписание", callback_data="schedule")],
        [InlineKeyboardButton(text="📚 Домашка", callback_data="homework")],
        [InlineKeyboardButton(text="🏆 Мероприятия", callback_data="events")],
    ]
    if is_admin:
        buttons.append([InlineKeyboardButton(text="⚙️ Админ-панель", callback_data="admin")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def days_keyboard():
    days = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота"]
    buttons = [[InlineKeyboardButton(text=d, callback_data=f"day_{d}")] for d in days]
    buttons.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def admin_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Добавить ДЗ", callback_data="add_hw")],
        [InlineKeyboardButton(text="➕ Добавить мероприятие", callback_data="add_event")],
        [InlineKeyboardButton(text="📝 Изменить расписание", callback_data="edit_schedule")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="back")]
    ])

class AddHomework(StatesGroup):
    subject = State()
    task = State()

class AddEvent(StatesGroup):
    title = State()
    date = State()
    description = State()

class EditSchedule(StatesGroup):
    day = State()
    content = State()

@dp.message(Command("start"))
async def start(message: Message):
    is_admin = message.from_user.id in ADMIN_IDS
    await message.answer(
        "Привет! Я помощник твоего класса 📚\nВыбери, что нужно:",
        reply_markup=main_menu(is_admin)
    )

@dp.callback_query(F.data == "back")
async def back(callback: CallbackQuery):
    is_admin = callback.from_user.id in ADMIN_IDS
    await callback.message.edit_text("Главное меню:", reply_markup=main_menu(is_admin))

@dp.callback_query(F.data == "schedule")
async def schedule_menu(callback: CallbackQuery):
    await callback.message.edit_text("Выбери день:", reply_markup=days_keyboard())

@dp.callback_query(F.data.startswith("day_"))
async def show_day(callback: CallbackQuery):
    day = callback.data.split("_", 1)[1]
    async with aiosqlite.connect("school.db") as db:
        cursor = await db.execute(
            "SELECT lesson_num, subject FROM schedule WHERE day = ? ORDER BY lesson_num", (day,)
        )
        rows = await cursor.fetchall()
    if rows:
        text = f"📅 {day}:\n\n"
        for num, subject in rows:
            text += f"{num}. {subject}\n"
    else:
        text = f"На {day} расписание пока не добавлено."
    await callback.message.edit_text(text, reply_markup=days_keyboard())

@dp.callback_query(F.data == "homework")
async def show_homework(callback: CallbackQuery):
    async with aiosqlite.connect("school.db") as db:
        cursor = await db.execute("SELECT subject, task, date_added FROM homework ORDER BY id DESC LIMIT 15")
        rows = await cursor.fetchall()
    if rows:
        text = "📚 Домашние задания:\n\n"
        for subject, task, date in rows:
            text += f"• {subject}: {task}\n  ({date})\n\n"
    else:
        text = "Домашних заданий пока нет."
    is_admin = callback.from_user.id in ADMIN_IDS
    await callback.message.edit_text(text, reply_markup=main_menu(is_admin))

@dp.callback_query(F.data == "events")
async def show_events(callback: CallbackQuery):
    async with aiosqlite.connect("school.db") as db:
        cursor = await db.execute("SELECT title, date, description FROM events ORDER BY date")
        rows = await cursor.fetchall()
    if rows:
        text = "🏆 Мероприятия:\n\n"
        for title, date, desc in rows:
            text += f"• {title} — {date}\n  {desc}\n\n"
    else:
        text = "Мероприятий пока нет."
    is_admin = callback.from_user.id in ADMIN_IDS
    await callback.message.edit_text(text, reply_markup=main_menu(is_admin))

@dp.callback_query(F.data == "admin")
async def admin_panel(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет доступа", show_alert=True)
        return
    await callback.message.edit_text("Админ-панель:", reply_markup=admin_menu())

@dp.callback_query(F.data == "add_hw")
async def add_hw_start(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        return
    await state.set_state(AddHomework.subject)
    await callback.message.edit_text("Напиши предмет:")

@dp.message(AddHomework.subject)
async def add_hw_subject(message: Message, state: FSMContext):
    await state.update_data(subject=message.text)
    await state.set_state(AddHomework.task)
    await message.answer("Теперь напиши само задание:")

@dp.message(AddHomework.task)
async def add_hw_task(message: Message, state: FSMContext):
    data = await state.get_data()
    from datetime import datetime
    date = datetime.now().strftime("%d.%m.%Y")
    async with aiosqlite.connect("school.db") as db:
        await db.execute(
            "INSERT INTO homework (subject, task, date_added) VALUES (?, ?, ?)",
            (data["subject"], message.text, date)
        )
        await db.commit()
    await state.clear()
    await message.answer("✅ Домашка добавлена!", reply_markup=main_menu(True))

@dp.callback_query(F.data == "add_event")
async def add_event_start(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        return
    await state.set_state(AddEvent.title)
    await callback.message.edit_text("Напиши название мероприятия:")

@dp.message(AddEvent.title)
async def add_event_title(message: Message, state: FSMContext):
    await state.update_data(title=message.text)
    await state.set_state(AddEvent.date)
    await message.answer("Напиши дату (например 15.12.2026):")

@dp.message(AddEvent.date)
async def add_event_date(message: Message, state: FSMContext):
    await state.update_data(date=message.text)
    await state.set_state(AddEvent.description)
    await message.answer("Напиши краткое описание:")

@dp.message(AddEvent.description)
async def add_event_desc(message: Message, state: FSMContext):
    data = await state.get_data()
    async with aiosqlite.connect("school.db") as db:
        await db.execute(
            "INSERT INTO events (title, date, description) VALUES (?, ?, ?)",
            (data["title"], data["date"], message.text)
        )
        await db.commit()
    await state.clear()
    await message.answer("✅ Мероприятие добавлено!", reply_markup=main_menu(True))

@dp.callback_query(F.data == "edit_schedule")
async def edit_schedule_start(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        return
    await state.set_state(EditSchedule.day)
    await callback.message.edit_text("Напиши день недели (например Понедельник):")

@dp.message(EditSchedule.day)
async def edit_schedule_day(message: Message, state: FSMContext):
    await state.update_data(day=message.text)
    await state.set_state(EditSchedule.content)
    await message.answer(
        "Теперь напиши расписание в таком формате:\n"
        "1. Математика\n2. Русский язык\n3. Физика\n\n"
        "(каждый урок с новой строки)"
    )

@dp.message(EditSchedule.content)
async def edit_schedule_content(message: Message, state: FSMContext):
    data = await state.get_data()
    day = data["day"]
    lines = message.text.strip().split("\n")
    async with aiosqlite.connect("school.db") as db:
        await db.execute("DELETE FROM schedule WHERE day = ?", (day,))
        for line in lines:
            if ". " in line:
                try:
                    num, subject = line.split(". ", 1)
                    await db.execute(
                        "INSERT INTO schedule (day, lesson_num, subject) VALUES (?, ?, ?)",
                        (day, int(num), subject.strip())
                    )
                except:
                    pass
        await db.commit()
    await state.clear()
    await message.answer(f"✅ Расписание на {day} обновлено!", reply_markup=main_menu(True))

async def on_startup(bot: Bot):
    await init_db()
    domain = os.getenv("RAILWAY_PUBLIC_DOMAIN")
    if domain:
        webhook_url = f"https://{domain}{WEBHOOK_PATH}"
        await bot.set_webhook(url=webhook_url, secret_token=WEBHOOK_SECRET)
        print(f"Webhook set to {webhook_url}")
    else:
        print("RAILWAY_PUBLIC_DOMAIN not found")

async def on_shutdown(bot: Bot):
    await bot.delete_webhook()

async def main():
    app = web.Application()
    webhook_handler = SimpleRequestHandler(
        dispatcher=dp,
        bot=bot,
        secret_token=WEBHOOK_SECRET,
    )
    webhook_handler.register(app, path=WEBHOOK_PATH)
    setup_application(app, dp, bot=bot)

    await on_startup(bot)

    port = int(os.getenv("PORT", 8080))
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, host="0.0.0.0", port=port)
    await site.start()
    print(f"Server started on port {port}")
    await asyncio.Event().wait()

if __name__ == "__main__":
    asyncio.run(main())

import asyncio
import aiosqlite
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from config import BOT_TOKEN, ADMIN_IDS

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# === База данных ===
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

# === Клавиатуры ===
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

# === Состояния ===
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

# === Хендлеры ===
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
    await callback.message.edit_text(
        "Главное меню:",
        reply_markup=main_menu(is_admin)
    )

@dp.callback_query(F.data == "schedule")
async def schedule_menu(callback: CallbackQuery):
    await callback.message.edit_text("Выбери день:", reply_markup=days_keyboard())

@dp.callback_query(F.data.startswith("day_"))
async def show_day(callback: CallbackQuery):
    day = callback.data.split("_", 1)[1]
    async with aiosqlite.connect("school.db") as db:
        cursor = await db.execute(
            "SELECT lesson_num, subject FROM schedule WHERE day = ? ORDER BY lesson_num",
            (day,)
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

# === Добавление ДЗ ===

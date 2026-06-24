import asyncio
import sqlite3
import json
from datetime import datetime
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from apscheduler.schedulers.asyncio import AsyncIOScheduler

# ======== НАСТРОЙКИ ========
BOT_TOKEN = "8821900744:AAEL9I3cQIv2Q-btAOd9wEXEQWOUHpY6D0A"
ADMIN_ID = 6590748606
# ============================

bot = Bot(token=BOT_TOKEN)
storage = MemoryStorage()
dp = Dispatcher(storage=storage)
scheduler = AsyncIOScheduler()

# ==========================================
# БАЗА ДАННЫХ
# ==========================================

def init_db():
    conn = sqlite3.connect("scheduler.db")
    cur = conn.cursor()
    
    cur.execute("""
        CREATE TABLE IF NOT EXISTS channels (
            id INTEGER PRIMARY KEY,
            channel_id TEXT UNIQUE,
            name TEXT
        )
    """)
    
    cur.execute("""
        CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER,
            message_id INTEGER,
            text TEXT,
            created_at TEXT
        )
    """)
    
    cur.execute("""
        CREATE TABLE IF NOT EXISTS schedules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER,
            channel_id TEXT,
            channel_name TEXT,
            time TEXT,
            status TEXT DEFAULT 'pending',
            FOREIGN KEY (post_id) REFERENCES posts (id)
        )
    """)
    
    conn.commit()
    conn.close()

init_db()

# ==========================================
# СОСТОЯНИЯ FSM
# ==========================================

class ScheduleStates(StatesGroup):
    selecting_channel = State()
    entering_datetime = State()

# ==========================================
# ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ
# ==========================================

def get_channels():
    conn = sqlite3.connect("scheduler.db")
    cur = conn.cursor()
    cur.execute("SELECT channel_id, name FROM channels")
    rows = cur.fetchall()
    conn.close()
    return [{"id": row[0], "name": row[1]} for row in rows]

def add_channel(channel_id, name):
    conn = sqlite3.connect("scheduler.db")
    cur = conn.cursor()
    cur.execute("INSERT OR IGNORE INTO channels (channel_id, name) VALUES (?, ?)", (channel_id, name))
    conn.commit()
    conn.close()

def delete_channels():
    conn = sqlite3.connect("scheduler.db")
    cur = conn.cursor()
    cur.execute("DELETE FROM channels")
    conn.commit()
    conn.close()

def save_post(chat_id, message_id, text):
    conn = sqlite3.connect("scheduler.db")
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO posts (chat_id, message_id, text, created_at) VALUES (?, ?, ?, ?)",
        (chat_id, message_id, text, datetime.now().isoformat())
    )
    post_id = cur.lastrowid
    conn.commit()
    conn.close()
    return post_id

def get_last_post():
    conn = sqlite3.connect("scheduler.db")
    cur = conn.cursor()
    cur.execute("SELECT id, chat_id, message_id, text FROM posts ORDER BY id DESC LIMIT 1")
    row = cur.fetchone()
    conn.close()
    if row:
        return {"id": row[0], "chat_id": row[1], "message_id": row[2], "text": row[3]}
    return None

def add_schedule(post_id, channel_id, channel_name, time_str):
    conn = sqlite3.connect("scheduler.db")
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO schedules (post_id, channel_id, channel_name, time, status) VALUES (?, ?, ?, ?, ?)",
        (post_id, channel_id, channel_name, time_str, "pending")
    )
    schedule_id = cur.lastrowid
    conn.commit()
    conn.close()
    return schedule_id

def get_schedules():
    conn = sqlite3.connect("scheduler.db")
    cur = conn.cursor()
    cur.execute("SELECT id, channel_name, time, status FROM schedules ORDER BY id DESC")
    rows = cur.fetchall()
    conn.close()
    return [{"id": row[0], "channel_name": row[1], "time": row[2], "status": row[3]} for row in rows]

def clear_schedules():
    conn = sqlite3.connect("scheduler.db")
    cur = conn.cursor()
    cur.execute("DELETE FROM schedules")
    conn.commit()
    conn.close()

def clear_posts():
    conn = sqlite3.connect("scheduler.db")
    cur = conn.cursor()
    cur.execute("DELETE FROM posts")
    conn.commit()
    conn.close()

def count_posts():
    conn = sqlite3.connect("scheduler.db")
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM posts")
    count = cur.fetchone()[0]
    conn.close()
    return count

# ==========================================
# КОМАНДЫ
# ==========================================

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        await message.answer("⛔ Доступ запрещён.")
        return
    
    await message.answer(
        "🤖 **Бот-планировщик пересылки постов**\n\n"
        "📌 **Инструкция:**\n"
        "1. Добавьте канал: `/add_channel -1001234567890 Название`\n"
        "2. Отправьте пост (любое сообщение)\n"
        "3. Создайте расписания: `/schedule`\n"
        "   → Можно создать НЕСКОЛЬКО расписаний для одного поста\n"
        "   → Просто используйте `/schedule` снова\n\n"
        "📋 **Команды:**\n"
        "/add_channel [ID] [Название] - Добавить канал\n"
        "/my_channels - Показать каналы\n"
        "/schedule - Создать расписание\n"
        "/my_schedules - Показать расписания\n"
        "/clear_post - Удалить сохраненный пост\n"
        "/clear_channels - Удалить все каналы\n"
        "/clear_schedules - Удалить все расписания\n"
        "/reset_all - Сбросить всё\n"
        "/help - Помощь",
        parse_mode="Markdown"
    )

@dp.message(Command("add_channel"))
async def cmd_add_channel(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    
    parts = message.text.replace("/add_channel", "").strip().split(" ", 1)
    
    if not parts or not parts[0]:
        await message.answer("❌ Укажите ID канала.\n\nПример:\n`/add_channel -1001234567890 Мой канал`", parse_mode="Markdown")
        return
    
    channel_id = parts[0]
    channel_name = parts[1] if len(parts) > 1 else channel_id
    
    add_channel(channel_id, channel_name)
    
    await message.answer(f"✅ Канал **{channel_name}** ({channel_id}) успешно добавлен!", parse_mode="Markdown")

@dp.message(Command("my_channels"))
async def cmd_my_channels(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    
    channels = get_channels()
    
    if not channels:
        await message.answer("ℹ️ У вас нет добавленных каналов.")
        return
    
    text = "📋 **Ваши каналы:**\n\n"
    for i, ch in enumerate(channels, 1):
        text += f"{i}. **{ch['name']}**\n   ID: `{ch['id']}`\n\n"
    
    await message.answer(text, parse_mode="Markdown")

@dp.message(Command("schedule"))
async def cmd_schedule(message: types.Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    
    channels = get_channels()
    
    if not channels:
        await message.answer("❌ У вас нет добавленных каналов.\n\nДобавьте канал:\n`/add_channel -1001234567890 Название`", parse_mode="Markdown")
        return
    
    # Проверяем, есть ли сохраненный пост
    last_post = get_last_post()
    if not last_post:
        await message.answer("ℹ️ Сначала отправьте мне пост (сообщение).")
        return
    
    # Показываем информацию о посте
    post_info = f"📌 **Текущий пост:**\n`{last_post['text'][:200]}`\n\n"
    post_count = count_posts()
    if post_count > 0:
        post_info += f"📊 Создано расписаний для этого поста: {len(get_schedules())}"
    
    # Создаем клавиатуру с каналами
    keyboard = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=ch['name'])] for ch in channels],
        resize_keyboard=True,
        one_time_keyboard=True
    )
    
    await state.set_state(ScheduleStates.selecting_channel)
    await message.answer(
        post_info + "\n📨 Выберите канал для пересылки:",
        reply_markup=keyboard,
        parse_mode="Markdown"
    )

@dp.message(Command("my_schedules"))
async def cmd_my_schedules(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    
    schedules = get_schedules()
    
    if not schedules:
        await message.answer("ℹ️ У вас нет запланированных пересылок.")
        return
    
    text = "📋 **Ваши расписания:**\n\n"
    for i, sched in enumerate(schedules, 1):
        status = "✅ Выполнено" if sched['status'] == 'done' else "⏳ Ожидает"
        text += f"{i}. Канал: **{sched['channel_name']}**\n   Время: {sched['time']}\n   Статус: {status}\n\n"
    
    await message.answer(text, parse_mode="Markdown")

@dp.message(Command("clear_post"))
async def cmd_clear_post(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    
    clear_posts()
    await message.answer("🗑️ Сохраненный пост удален.")

@dp.message(Command("clear_channels"))
async def cmd_clear_channels(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    
    delete_channels()
    await message.answer("🗑️ Все каналы удалены.")

@dp.message(Command("clear_schedules"))
async def cmd_clear_schedules(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    
    clear_schedules()
    await message.answer("🗑️ Все расписания удалены.")

@dp.message(Command("reset_all"))
async def cmd_reset_all(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    
    conn = sqlite3.connect("scheduler.db")
    cur = conn.cursor()
    cur.execute("DELETE FROM channels")
    cur.execute("DELETE FROM posts")
    cur.execute("DELETE FROM schedules")
    conn.commit()
    conn.close()
    
    await message.answer("🗑️ **Все данные полностью очищены!**\n\nМожно начинать заново.", parse_mode="Markdown")

@dp.message(Command("help"))
async def cmd_help(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    
    await message.answer(
        "🤖 **Доступные команды:**\n\n"
        "`/add_channel [ID] [Название]` - Добавить канал\n"
        "   Пример: `/add_channel -1001234567890 Мой канал`\n\n"
        "`/my_channels` - Показать все каналы\n\n"
        "`/schedule` - Создать расписание пересылки\n"
        "   Можно использовать несколько раз для одного поста\n\n"
        "`/my_schedules` - Показать все расписания\n\n"
        "`/clear_post` - Удалить сохраненный пост\n\n"
        "`/clear_channels` - Удалить все каналы\n\n"
        "`/clear_schedules` - Удалить все расписания\n\n"
        "`/reset_all` - Полностью очистить ВСЕ данные\n\n"
        "`/help` - Показать эту справку\n\n"
        "📌 **Инструкция:**\n"
        "1. Добавьте канал: `/add_channel -1001234567890 Мой канал`\n"
        "2. Отправьте пост (любое сообщение)\n"
        "3. Используйте `/schedule` для каждого канала\n"
        "4. Выберите канал\n"
        "5. Введите дату и время: `2026-06-25 15:30`\n\n"
        "🔄 **Можно создать несколько расписаний**\n"
        "для одного поста в разные каналы с разным временем!",
        parse_mode="Markdown"
    )

# ==========================================
# ОБРАБОТЧИКИ СОСТОЯНИЙ
# ==========================================

@dp.message(ScheduleStates.selecting_channel)
async def process_channel_selection(message: types.Message, state: FSMContext):
    selected_name = message.text
    channels = get_channels()
    
    found = None
    for ch in channels:
        if ch['name'] == selected_name:
            found = ch
            break
    
    if not found:
        await message.answer("❌ Пожалуйста, выберите канал из списка.")
        return
    
    await state.update_data(channel_id=found['id'], channel_name=found['name'])
    await state.set_state(ScheduleStates.entering_datetime)
    
    await message.answer(
        f"✅ Выбран канал: **{found['name']}**\n\n"
        "📅 Введите дату и время в формате:\n"
        "`ГГГГ-ММ-ДД ЧЧ:ММ`\n\n"
        "Пример: `2026-06-25 15:30`\n\n"
        "💡 После создания расписания вы можете\n"
        "снова использовать `/schedule` для другого канала.",
        parse_mode="Markdown",
        reply_markup=types.ReplyKeyboardRemove()
    )

@dp.message(ScheduleStates.entering_datetime)
async def process_datetime(message: types.Message, state: FSMContext):
    try:
        time_str = message.text.strip()
        scheduled_time = datetime.strptime(time_str, "%Y-%m-%d %H:%M")
        
        if scheduled_time <= datetime.now():
            await message.answer("❌ Время должно быть в будущем!")
            return
        
        data = await state.get_data()
        channel_id = data.get('channel_id')
        channel_name = data.get('channel_name')
        
        last_post = get_last_post()
        if not last_post:
            await message.answer("❌ Пост не найден. Отправьте сообщение заново.")
            await state.clear()
            return
        
        schedule_id = add_schedule(last_post['id'], channel_id, channel_name, time_str)
        
        scheduler.add_job(
            send_post,
            "date",
            run_date=scheduled_time,
            args=[schedule_id]
        )
        
        await message.answer(
            f"✅ **Расписание создано!**\n\n"
            f"📤 В канал: **{channel_name}**\n"
            f"⏰ Время: `{time_str}`\n\n"
            f"ID задачи: `{schedule_id}`\n\n"
            "🔄 **Пост сохранен!**\n"
            "Вы можете создать еще одно расписание,\n"
            "снова использовав `/schedule`",
            parse_mode="Markdown"
        )
        
        await state.clear()
        
    except ValueError:
        await message.answer(
            "❌ Неверный формат!\n\n"
            "Используйте: `ГГГГ-ММ-ДД ЧЧ:ММ`\n"
            "Пример: `2026-06-25 15:30`",
            parse_mode="Markdown"
        )

# ==========================================
# ОБРАБОТЧИК СООБЩЕНИЙ (СОХРАНЕНИЕ ПОСТА)
# ==========================================

@dp.message()
async def save_post_handler(message: types.Message, state: FSMContext):
    """Сохраняет любое сообщение как пост"""
    
    print(f"📩 Получено сообщение: {message.text}")
    
    if message.from_user.id != ADMIN_ID:
        print(f"⛔ Пользователь {message.from_user.id} не админ")
        return
    
    if message.text and message.text.startswith('/'):
        return
    
    current_state = await state.get_state()
    if current_state:
        print(f"⏳ Пользователь в процессе: {current_state}")
        return
    
    chat_id = message.chat.id
    message_id = message.message_id
    text = message.text if message.text else "Медиа-сообщение"
    
    post_id = save_post(chat_id, message_id, text)
    
    await message.answer(
        f"✅ **Пост сохранен!** (ID: {post_id})\n\n"
        "📌 Теперь используйте `/schedule`\n"
        "🔄 Можно создать НЕСКОЛЬКО расписаний\n"
        "для этого поста в разные каналы!",
        parse_mode="Markdown"
    )

# ==========================================
# ФУНКЦИЯ ОТПРАВКИ
# ==========================================

async def send_post(schedule_id):
    """Пересылает пост по расписанию"""
    conn = sqlite3.connect("scheduler.db")
    cur = conn.cursor()
    
    cur.execute("""
        SELECT s.channel_id, s.channel_name, p.chat_id, p.message_id 
        FROM schedules s
        JOIN posts p ON s.post_id = p.id
        WHERE s.id = ?
    """, (schedule_id,))
    row = cur.fetchone()
    
    if not row:
        conn.close()
        return
    
    channel_id, channel_name, source_chat_id, message_id = row
    
    try:
        await bot.forward_message(
            chat_id=int(channel_id),
            from_chat_id=source_chat_id,
            message_id=message_id
        )
        print(f"✅ Переслано в канал {channel_name} ({channel_id})")
        
        cur.execute("UPDATE schedules SET status='done' WHERE id=?", (schedule_id,))
        conn.commit()
        
    except Exception as e:
        print(f"❌ Ошибка при пересылке в {channel_name}: {e}")
    
    conn.close()

# ==========================================
# ЗАПУСК
# ==========================================

async def main():
    scheduler.start()
    print("✅ Бот запущен!")
    print("🔄 Можно создавать несколько расписаний для одного поста!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
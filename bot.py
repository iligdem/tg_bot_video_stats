import asyncio
import asyncpg
import requests
import os
import time
from datetime import datetime, timezone
from aiogram import Bot, Dispatcher, F
from aiogram.types import Message

# === Настройки ===
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
DATABASE_URL = os.getenv("DATABASE_URL")
GIGA_OAUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
GIGA_API_URL = "https://gigachat.devices.sberbank.ru/api/v1/chat/completions"
GIGA_AUTH_KEY = os.getenv("GIGA_AUTH_KEY")  # Это base64(client_id:client_secret)

# Проверка переменных
if not all([TELEGRAM_TOKEN, DATABASE_URL, GIGA_AUTH_KEY]):
    raise RuntimeError("Установите TELEGRAM_TOKEN, DATABASE_URL и GIGA_AUTH_KEY")

bot = Bot(token=TELEGRAM_TOKEN)
dp = Dispatcher()

# Храним токен и время его истечения
access_token = None
token_expire_time = 0


def get_new_token():
    """Получает новый access_token через OAuth"""
    global access_token, token_expire_time

    headers = {
        'Content-Type': 'application/x-www-form-urlencoded',
        'Accept': 'application/json',
        'RqUID': '30e63f81-cfeb-4627-ab00-34010d761a30',  # Можно генерировать UUID4
        'Authorization': f'Basic {GIGA_AUTH_KEY}'
    }
    data = {'scope': 'GIGACHAT_API_PERS'}

    try:
        # verify=False — из-за самоподписанного сертификата
        response = requests.post(GIGA_OAUTH_URL, headers=headers, data=data, verify=False, timeout=10)
        if response.status_code != 200:
            print(f"❌ Ошибка OAuth: {response.status_code} — {response.text}")
            return None

        data = response.json()
        access_token = data["access_token"]

        # Обработка времени жизни токена
        if "expires_in" in data:
            token_expire_time = time.time() + data["expires_in"]
        elif "expires_at" in data:
            expires_at = data["expires_at"]
            if isinstance(expires_at, int):
                # Переводим из миллисекунд в секунды, если нужно
                if expires_at > 1e10:
                    expires_at //= 1000
                token_expire_time = expires_at
            else:
                token_expire_time = time.time() + 3600  # fallback
        else:
            token_expire_time = time.time() + 3600  # fallback

        print(f"🔐 Новый токен получен, будет жить до {datetime.fromtimestamp(token_expire_time)}")
        return access_token

    except Exception as e:
        print(f"❌ Ошибка получения токена: {e}")
        return None


def ensure_token():
    """Гарантирует, что токен валиден (обновляет, если просрочен)"""
    if access_token is None or time.time() >= token_expire_time - 60:
        return get_new_token()
    return access_token


SYSTEM_PROMPT = """
Ты — SQL-ассистент для Telegram-бота. Пользователь задаёт вопросы на русском языке о видео и их статистике.

Ты должен отвечать **ТОЛЬКО валидным SQL-запросом**, который возвращает **одно число**.

---

### Схема базы данных:

**Таблица `videos`** — итоговая статистика по видео.
Поля:
- id (UUID) — ID видео
- creator_id (UUID) — ID автора
- video_created_at (TIMESTAMPTZ) — дата публикации видео
- views_count, likes_count, comments_count, reports_count — финальные счётчики
- created_at, updated_at — служебные

**Таблица `video_snapshots`** — почасовые замеры
Поля:
- video_id (UUID) — ссылка на видео
- views_count, likes_count, ... — текущие значения на момент замера
- delta_views_count, delta_likes_count, ... — прирост с предыдущего замера
- created_at (TIMESTAMPTZ) — время замера (каждый час)

---

### Правила:
1. Возвращай ТОЛЬКО SQL-запрос, без пояснений.
2. Запрос должен возвращать **одно число** (COUNT, SUM, или скалярное значение).
3. Используй только указанные таблицы и поля.
4. Все даты сравнивай через `created_at`.
5. Для диапазона дат используй `BETWEEN`.
6. Для прироста просмотров — суммируй `delta_views_count`.
7. Для подсчёта видео, получавших просмотры — `WHERE delta_views_count > 0`.

Примеры:

Пользователь: «Сколько всего видео?»
Ответ: SELECT COUNT(*) FROM videos;

Пользователь: «Сколько видео у креатора с id aca1061a9d324ecf8c3fa2bb32d7be63 вышло с 1 ноября 2025 по 5 ноября 2025?»
Ответ: SELECT COUNT(*) FROM videos WHERE creator_id = 'aca1061a9d324ecf8c3fa2bb32d7be63' AND video_created_at BETWEEN '2025-11-01' AND '2025-11-05 23:59:59';

Пользователь: «Сколько видео набрало больше 100 000 просмотров?»
Ответ: SELECT COUNT(*) FROM videos WHERE views_count > 100000;

Пользователь: «На сколько просмотров в сумме выросли все видео 28 ноября 2025?»
Ответ: SELECT SUM(delta_views_count) FROM video_snapshots WHERE DATE(created_at) = '2025-11-28';

Пользователь: «Сколько разных видео получали новые просмотры 27 ноября 2025?»
Ответ: SELECT COUNT(DISTINCT video_id) FROM video_snapshots WHERE DATE(created_at) = '2025-11-27' AND delta_views_count > 0;
"""


async def get_sql_query(user_question: str) -> str:
    """Запрашивает SQL-запрос у GigaChat"""
    if not ensure_token():
        print("❌ Не удалось получить токен")
        return "SELECT 0;"

    headers = {
        'Authorization': f'Bearer {access_token}',
        'Content-Type': 'application/json'
    }
    payload = {
        "model": "GigaChat",
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_question}
        ],
        "temperature": 0.0,
        "max_tokens": 200
    }

    try:
        response = requests.post(GIGA_API_URL, headers=headers, json=payload, verify=False, timeout=10)
        response.raise_for_status()
        data = response.json()
        return data["choices"][0]["message"]["content"].strip()
    except Exception as e:
        print(f"❌ Ошибка GigaChat: {e}")
        return "SELECT 0;"


async def execute_sql(sql: str) -> int:
    """Выполняет SQL-запрос в базе"""
    conn = await asyncpg.connect(DATABASE_URL)
    try:
        result = await conn.fetchval(sql)
        return result if result is not None else 0
    except Exception as e:
        print(f"❌ SQL ошибка: {e}")
        return 0
    finally:
        await conn.close()


@dp.message(F.text == "/start")
async def cmd_start(message: Message):
    welcome_text = """
🚀 Привет! Я — SQL-бот для анализа статистики видео.

Задай мне вопрос на русском языке, например:
• Сколько всего видео?
• Сколько видео вышло 1 ноября 2025?
• На сколько просмотров выросли видео 28 ноября?
• Сколько видео набрало больше 100 000 просмотров?

Я верну число — результат анализа из базы данных.
"""
    await message.answer(welcome_text.strip())


@dp.message(F.text)
async def handle_message(message: Message):
    try:
        sql = await get_sql_query(message.text)
        print(f"📝 SQL: {sql}")
        result = await execute_sql(sql)
        await message.answer(str(result))
    except Exception as e:
        print(f"❌ Ошибка: {e}")
        await message.answer("❌ Произошла ошибка при обработке запроса.")


async def main():
    print("🚀 Бот запущен и ожидает сообщения...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())

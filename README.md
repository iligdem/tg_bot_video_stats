# 📊 Video Stats Telegram Bot

Telegram-бот, который отвечает на вопросы о видео и статистике, используя LLM для парсинга естественного языка и PostgreSQL для хранения данных.

## 🧰 Технологии
- Python 3.11
- aiogram 3.x (async)
- PostgreSQL
- asyncpg
- GigaChat API 
- Docker

## 📥 Подготовка

1. Установите Docker и Docker Compose
2. Скачайте JSON-файл `videos.json` и запустите файл `json_to_sql.py`  для генерации SQL-файла `init.sql`,
чтобы создать базу данных
3. Создайте `.env` файл (см. ниже)

## 🔐 Переменные окружения

```bash
# .env.example
TELEGRAM_TOKEN=...

# GigaChat — используем напрямую ваш authorization key
GIGA_AUTH_KEY=...
# База данных (в docker-compose.yml)
DATABASE_URL=postgresql://bot_user:bot_pass@localhost:5432/video_stats

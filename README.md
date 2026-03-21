# Swagging Gift - Telegram Gift Roulette Bot

Telegram бот-рулетка для выигрыша подарков с Mini App интерфейсом.

## Архитектура

- **Backend**: Python (aiogram + aiohttp)
  - Telegram Bot API (aiogram) - обработка команд и платежей
  - Web API (aiohttp) - REST API для Mini App
  - SQLite база данных (⚠️ эфемерная на Railway)
  
- **Frontend**: React + Vite + TailwindCSS
  - Telegram Mini App с анимированной рулеткой
  - Framer Motion для анимаций

- **Workflows**: Render Workflows SDK
  - Рассылки (broadcast)
  - Отправка подарков (send_gift)
  - Возвраты платежей (refund_payment)
  - Синхронизация Gift IDs (populate_gift_ids)

## Деплой на Railway

### 1. Создайте проект на Railway

```bash
railway login
railway init
```

### 2. Настройте переменные окружения

В Railway Dashboard добавьте:

```
TELEGRAM_BOT_TOKEN=your_bot_token_here
MINI_APP_URL=https://your-app.railway.app/
PORT=8080
```

### 3. Деплой

```bash
railway up
```

Railway автоматически:
- Установит Python 3.11 и Node.js 20
- Установит зависимости из requirements.txt
- Соберет frontend (npm install && npm run build)
- Запустит `python run.py`

## ⚠️ Важные замечания

### SQLite на Railway

Railway использует эфемерную файловую систему - данные SQLite сохраняются между деплоями, но могут быть потеряны при миграции контейнера.

**Для продакшена рекомендуется:**
- Регулярные бэкапы БД
- Или миграция на PostgreSQL (Railway предоставляет бесплатно)

### Workflows

Render Workflows работают через их API. Для использования на Railway:
- Workflows триггерятся через Render API
- Нужен Render аккаунт для Workflows
- Альтернатива: Celery + Redis на Railway

## Структура проекта

```
.
├── backend/
│   ├── api.py          # REST API endpoints
│   ├── bot.py          # Telegram bot handlers
│   ├── config.py       # Конфигурация
│   ├── db.py           # Database layer
│   └── main.py         # Entry point
├── mini_app/
│   ├── src/
│   │   ├── App.jsx     # Main React component
│   │   └── main.jsx
│   └── dist/           # Built frontend (served by aiohttp)
├── workflows_app/
│   └── tasks.py        # Render Workflows tasks
├── requirements.txt
├── run.py              # Main entry point
└── railway.toml        # Railway config
```

## Команды разработки

```bash
# Backend
python run.py

# Frontend dev
cd mini_app
npm run dev

# Frontend build
cd mini_app
npm run build
```

## Команды бота

### Пользователи
- `/start` - Главное меню
- `/inventory` - Мои призы

### Владелец
- `/broadcast <текст>` - Рассылка
- `/refund <charge_id>` - Возврат платежа
- `/setcost <цена>` - Изменить цену спина
- `/find <user_id>` - Найти пользователя
- `/ban <user_id>` - Забанить
- `/unban <user_id>` - Разбанить
- `/demo` - Переключить демо-режим
- `/gifts` - Показать Gift IDs

## API Endpoints

- `GET /` - Frontend (index.html)
- `GET /api/user/me` - Данные пользователя
- `POST /api/spin` - Крутить рулетку
- `GET /assets/*` - Static assets

## Лицензия

MIT

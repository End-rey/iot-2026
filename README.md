# Мониторинг воздуха на базе Qingping CGS2

Проект собирает данные с датчика `Qingping Air Monitor 2 (CGS2)` через `Self-built MQTT`, сохраняет измерения в локальную базу `SQLite` и показывает их в веб-интерфейсе.

## Архитектура

`Qingping CGS2 -> MQTT broker -> Python ingest service -> SQLite -> FastAPI -> Web dashboard`

Что входит в систему:

- приём JSON-сообщений из MQTT;
- нормализация телеметрии (`temperature`, `humidity`, `CO2`, `PM2.5`, `PM10`, `TVOC`, `noise`);
- хранение истории измерений;
- API для графиков и таблиц;
- веб-панель.

## Структура

- `app/config.py` — конфигурация из `.env`
- `app/db.py` — схема БД и операции чтения/записи
- `app/mqtt_ingest.py` — подписка на MQTT и разбор JSON
- `app/main.py` — FastAPI и HTTP API
- `templates/index.html` — интерфейс мониторинга

## Быстрый старт

### 1. Создать виртуальное окружение

```
py -3.12 -m venv .venv
```

### 2. Установить зависимости

```
python -m pip install -e .[dev]
```

### 3. Подготовить конфигурацию
Минимально проверить параметры:

- `MQTT_HOST`
- `MQTT_PORT`
- `MQTT_TOPIC`
- `MQTT_USERNAME` и `MQTT_PASSWORD`, если брокер закрыт логином

### 4. Запустить веб-приложение

```
python -m uvicorn app.main:app --reload
```

Панель откроется по адресу [http://127.0.0.1:8000](http://127.0.0.1:8000).

## Настройка MQTT broker

Самый простой локальный вариант — `Mosquitto`.

Пример локальных параметров:

- host: `127.0.0.1`
- port: `1883`
- topic: `qingping/#`

Можно имитировать уже настоящий MQTT-поток:

```
$env:MQTT_HOST='127.0.0.1'
$env:MQTT_PORT='1883'
$env:MQTT_TOPIC='qingping/cgs2/demo'
python .\scripts\publish_sample.py
```

## Настройка Qingping Developer Portal

Нужен сценарий `Private Configuration -> Self-built MQTT`.

Общий порядок такой:

1. Зарегистрироваться или войти в Qingping Developer Platform.
2. Добавить устройство `CGS2` в свой аккаунт Qingping.
3. Открыть настройки устройства в developer portal.
4. Найти раздел `Private Configuration` или `Push Configuration`.
5. Выбрать `Self-built MQTT`.
6. Указать:
   - адрес брокера;
   - порт;
   - topic;
   - при необходимости логин и пароль;
   - формат данных для `CGS2` должен быть `JSON`.
7. Сохранить конфигурацию и дождаться первых сообщений на брокере.

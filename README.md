# ci-demo

![CI](https://github.com/k0t1K228/ci-demo/actions/workflows/ci.yml/badge.svg)

Учебный проект по DevOps: маленькое FastAPI-приложение и вокруг него полный цикл: CI/CD, версионирование, автоматическое обновление контейнера, мониторинг и алерты в Telegram.

## Как это устроено

```
git push / git tag vX.Y.Z
        │
        ▼
GitHub Actions
  ├─ test:              ruff (линтер) + pytest
  ├─ validate-configs:  promtool / amtool / docker compose config
  └─ build:             docker build → Trivy scan → push в GHCR
                                                      │
                                                      ▼
Машина с контейнерами (docker compose)      ghcr.io/k0t1k228/ci-demo
  ├─ app            приложение, отдаёт /metrics
  ├─ watchtower     раз в минуту проверяет GHCR и обновляет app
  ├─ prometheus     собирает метрики, считает правила алертов
  ├─ alertmanager   отправляет алерты в Telegram
  └─ grafana        дашборд (создаётся из файлов репозитория)
```

## Образы и версии

- Пуш в `main`: образ с тегами `latest` и хэш коммита, `/version` показывает `main-<хэш>`.
- Git-тег `vX.Y.Z`: образ с тегом `X.Y.Z`, `/version` показывает `X.Y.Z`.
- Перед публикацией Trivy проверяет образ на HIGH/CRITICAL уязвимости, для которых уже есть исправление. Если они найдены, образ не публикуется.
- Откат: в `docker-compose.yml` замените `latest` на нужную версию (например, `ci-demo:0.1.0`) и выполните `docker compose up -d`. Закреплённый тег Watchtower не меняет.

## Приложение

| Эндпоинт | Назначение |
|---|---|
| `GET /health` | проверка живости, `{"status": "ok"}` |
| `GET /version` | версия образа, берётся из аргумента сборки |
| `GET /hello` | тестовый эндпоинт |
| `GET /metrics` | метрики для Prometheus |

## Запуск

Для разработки:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
pytest
ruff check .
uvicorn app.main:app --reload
```

Только приложение из готового образа:

```bash
docker run --rm -p 8000:8000 ghcr.io/k0t1k228/ci-demo:latest
```

## Мониторинг и алерты

Весь стек поднимается через compose. Порты Prometheus, Alertmanager и Grafana привязаны к `127.0.0.1`.

| Сервис | Адрес |
|---|---|
| Приложение | http://localhost:8000 |
| Prometheus | http://localhost:9090 |
| Alertmanager | http://localhost:9093 |
| Grafana | http://localhost:3000 (логин `admin`, пароль по умолчанию `admin`, смените при первом входе) |

Источник данных и дашборд Grafana создаются из файлов в `grafana/`, настраивать их руками не нужно. Правило `AppDown` (`prometheus/alerts.yml`) срабатывает, если Prometheus не может опросить приложение дольше минуты.

### Первый запуск: секреты Telegram

Токен бота и рабочий конфиг Alertmanager не хранятся в git (они в `.gitignore`), поэтому на новой машине их нужно создать:

1. Создайте бота у @BotFather, откройте его и отправьте любое сообщение.
2. Сохраните токен в файл (ввод скрыт, токен не попадает в историю команд):

   ```bash
   read -rs -p "Bot token: " TOKEN; echo
   printf '%s' "$TOKEN" > alertmanager/telegram_token
   chmod 644 alertmanager/telegram_token
   ```

3. Узнайте chat id:

   ```bash
   curl -s "https://api.telegram.org/bot$TOKEN/getUpdates" | grep -o '"chat":{"id":-\?[0-9]*'
   unset TOKEN
   ```

4. Создайте рабочий конфиг из шаблона (подставьте свой chat id):

   ```bash
   sed "s/123456789/<chat_id>/" alertmanager/alertmanager.yml.example > alertmanager/alertmanager.yml
   ```

5. Запустите стек: `docker compose up -d`.

Проверка доставки без остановки приложения:

```bash
curl -XPOST localhost:9093/api/v2/alerts -H 'Content-Type: application/json' \
  -d '[{"labels":{"alertname":"TestAlert"},"annotations":{"summary":"Test"}}]'
```

## Структура

```
app/                          приложение FastAPI
tests/                        тесты pytest
Dockerfile                    сборка образа
docker-compose.yml            app + watchtower + prometheus + alertmanager + grafana
prometheus/                   конфиг Prometheus и правила алертов
alertmanager/                 шаблон конфига Alertmanager (секреты не в git)
grafana/                      источник данных и дашборд
infra/                        Ansible: подготовка сервера и деплой стека
.github/workflows/ci.yml      конвейер
```

## Развёртывание на сервере (Ansible)

Папка `infra/` описывает сервер кодом: playbook ставит Docker, копирует файлы стека и запускает контейнеры. Секреты (токен Telegram-бота и chat id) хранятся в зашифрованном файле `infra/group_vars/all/vault.yml`.

Нужны: Ansible, SSH-доступ к серверу с Ubuntu 24.04 (пользователь с sudo без пароля) и пароль от Vault.

1. Укажите сервер в `infra/inventory.ini`.
2. Положите пароль от хранилища в `infra/.vault_pass` (файл не попадает в git).
3. Запустите:

   ```bash
   cd infra
   ansible-playbook site.yml
   ```

Повторный запуск безопасен: если сервер уже в нужном состоянии, ничего не меняется. Мониторинг перезапускается только при изменении конфигов. Образ приложения обновляет Watchtower, а не Ansible.

Чтобы использовать свои секреты, создайте `infra/group_vars/all/vault.yml` с переменными `telegram_bot_token` и `telegram_chat_id` и зашифруйте его командой `ansible-vault encrypt`.

Вместо VPS в лаборатории используется локальная виртуальная машина QEMU (Ubuntu 24.04 cloud image, вход по SSH-ключу, порт 2222 на localhost).

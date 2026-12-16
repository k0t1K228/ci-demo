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
  └─ build:             docker build → Trivy scan → push в GHCR → SBOM + подпись cosign
                                                      │
                                                      ▼
Машина с контейнерами (docker compose)      ghcr.io/k0t1k228/ci-demo
  ├─ app            приложение, отдаёт /metrics
  ├─ prometheus     собирает метрики, считает правила алертов
  ├─ alertmanager   отправляет алерты в Telegram
  └─ grafana        дашборд (создаётся из файлов репозитория)
```

Обновляет `app` не compose-сервис, а скрипт с проверкой подписи по таймеру (см. «Обновление образа на машине со стеком»).

## Образы и версии

- Пуш в `main`: образ с тегами `latest` и хэш коммита, `/version` показывает `main-<хэш>`.
- Git-тег `vX.Y.Z`: образ с тегом `X.Y.Z`, `/version` показывает `X.Y.Z`.
- Перед публикацией Trivy проверяет образ на HIGH/CRITICAL уязвимости, для которых уже есть исправление. Если они найдены, образ не публикуется.
- Откат: остановите таймер (`systemctl --user stop ci-demo-update.timer`) и выполните `TAG=0.5.0 ./scripts/verified-update.sh`. Скрипт проверит подпись версии и закрепит её digest в `.env`. Откатиться можно только на подписанные версии (с 0.5.0). Чтобы снова идти за `main`, запустите таймер: `systemctl --user start ci-demo-update.timer`.

## Подпись образов

Job `build` после публикации образа в GHCR делает следующее (идентичность подписи берётся из OIDC-токена workflow, ключей в репозитории нет):

1. Строит SBOM (SPDX) через Syft.
2. Подписывает образ и прикладывает SBOM как аттестацию (Cosign, keyless).
3. Проверяет подпись командой `cosign verify`; если проверка не прошла, сборка падает.

Проверить подпись любого образа можно так:

```bash
cosign verify ghcr.io/k0t1k228/ci-demo:<версия> \
  --certificate-identity-regexp '^https://github.com/k0t1K228/ci-demo/\.github/workflows/ci\.yml@refs/(heads/main|tags/v.+)$' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
```

В Kubernetes неподписанные образы `ci-demo` блокирует политика Kyverno (репозиторий [supply-chain-demo](https://github.com/k0t1K228/supply-chain-demo), раздел политик). Там принимаются только релизные теги `v*`.

## Обновление образа на машине со стеком

Образ `app` обновляет `scripts/verified-update.sh` по таймеру systemd (раз в 5 минут). Скрипт:

1. проверяет через `cosign verify`, что `ghcr.io/k0t1k228/ci-demo:latest` подписан workflow `ci.yml` этого репозитория (ветка `main` или тег `v*`);
2. берёт digest из проверенной подписи и скачивает образ именно по нему;
3. записывает его в `.env` (`APP_IMAGE=...@sha256:...`) и пересоздаёт только сервис `app`.

Если подписи нет или нет сети, ничего не меняется и продолжает работать прежняя версия. Хост идёт за сборками `main`, а кластер Kubernetes только за релизными тегами: это осознанное различие.

Установка таймера (пользовательский systemd):

```bash
mkdir -p ~/.config/systemd/user
for u in service timer; do
  sed "s|@STACK_DIR@|$PWD|g" scripts/systemd/ci-demo-update.$u > ~/.config/systemd/user/ci-demo-update.$u
done
systemctl --user daemon-reload
systemctl --user enable --now ci-demo-update.timer
```

Без `.env` (то есть до первого запуска скрипта) compose использует `latest` без проверки подписи.

## Трассировка

Приложение инструментировано OpenTelemetry (`app/telemetry.py`). Трассировка включается, только если задана переменная `OTEL_EXPORTER_OTLP_ENDPOINT` (OTLP/HTTP); имя сервиса берётся из `OTEL_SERVICE_NAME` (по умолчанию `ci-demo`). Запросы `/health` и `/metrics` не трассируются. В строки логов добавляются `trace_id` и `span_id` (формат `trace_id=<hex>`), по ним Grafana связывает логи и трейсы. Без переменной окружения трассировка выключена, OpenTelemetry не загружается. В Kubernetes переменные задаёт чарт в репозитории k8s-demo, в compose-стеке на хосте трассировка не включена.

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
docker-compose.yml            app + prometheus + alertmanager + grafana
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

Повторный запуск безопасен: если сервер уже в нужном состоянии, ничего не меняется. Мониторинг перезапускается только при изменении конфигов. Образ приложения обновляет `scripts/verified-update.sh`, а не Ansible; установку скрипта и таймера на сервер Ansible пока не выполняет (см. «Обновление образа»).

Чтобы использовать свои секреты, создайте `infra/group_vars/all/vault.yml` с переменными `telegram_bot_token` и `telegram_chat_id` и зашифруйте его командой `ansible-vault encrypt`.

Вместо VPS в лаборатории используется локальная виртуальная машина QEMU (Ubuntu 24.04 cloud image, вход по SSH-ключу, порт 2222 на localhost).

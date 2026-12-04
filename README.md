# ci-demo

![CI](https://github.com/k0t1K228/ci-demo/actions/workflows/ci.yml/badge.svg)

Учебный проект по DevOps: маленькое FastAPI-приложение и вокруг него полный конвейер от `git push` до автоматического обновления запущенного контейнера.

## Конвейер

```
git push → GitHub Actions
             ├─ test:  ruff (линтер) + pytest
             └─ build: docker build → Trivy scan → push в GHCR
                                                    ↓
              Watchtower (на машине с контейнером) замечает новый образ
              и пересоздаёт контейнер приложения
```

- Образ публикуется в GitHub Container Registry: `ghcr.io/k0t1k228/ci-demo` (теги `latest` и хэш коммита).
- Trivy проверяет образ на HIGH/CRITICAL уязвимости, для которых уже есть исправление. Если находки есть, публикация не выполняется.
- Образ уменьшен и очищен: пакеты ОС обновляются при сборке, `pip` удаляется из итогового образа.

## Приложение

| Эндпоинт | Ответ |
|---|---|
| `GET /health` | `{"status": "ok"}` |
| `GET /version` | `{"version": "0.1.0"}` |

## Запуск

Локально, для разработки:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
pytest
ruff check .
uvicorn app.main:app --reload
```

Из готового образа:

```bash
docker run --rm -p 8000:8000 ghcr.io/k0t1k228/ci-demo:latest
```

Как "сервер" с автообновлением (приложение + Watchtower):

```bash
docker compose up -d
```

Watchtower раз в минуту проверяет GHCR и обновляет только контейнеры с меткой `com.centurylinklabs.watchtower.enable=true`. Для доступа ему нужен сокет Docker, то есть фактически права root на хосте, поэтому используется поддерживаемый форк `nickfedor/watchtower`.

## Структура

```
app/            приложение FastAPI
tests/          тесты pytest
Dockerfile      сборка образа
docker-compose.yml   приложение + Watchtower
.github/workflows/ci.yml   конвейер
```

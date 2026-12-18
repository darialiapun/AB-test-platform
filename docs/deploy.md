# Деплой на Railway

Адрес: https://ab-test-platform-production.up.railway.app

Сервис собирается из `Dockerfile` в корне репозитория и обновляется после каждого слияния в `main`.

**Почему Railway, а не Render** (оба названы в `spec.md` §2; условия на 2026-12-18): на бесплатном Render локальная база SQLite [стирается при каждом засыпании и перезапуске](https://render.com/docs/free), диск подключить нельзя. У Railway на бесплатном плане [есть постоянный диск 0,5 ГБ, карта не нужна](https://docs.railway.com/reference/pricing/plans).

## Настройки сервиса

| Настройка | Значение | Зачем |
|---|---|---|
| Источник | репозиторий `AB-test-platform`, ветка `main` | Railway сам находит `Dockerfile` |
| Volume, mount path | `/data` | Здесь лежит база; без диска данные исчезнут при следующем деплое |
| Переменная `RAILWAY_RUN_UID` | `0` | [Диск принадлежит root](https://docs.railway.com/reference/volumes). Контейнер стартует от root, `docker-entrypoint.sh` передаёт `/data` пользователю `abtest` и запускает сервис уже без прав root |
| Healthcheck path | `/health` | Новая версия включается, только если отвечает |
| Wait for CI | включено | Версия с красным CI [не выкладывается](https://docs.railway.com/guides/github-autodeploys) |
| Public Networking | Generate Domain | Публичный адрес |

`PORT` задаёт Railway, `AB_TEST_DB_PATH=/data/ab_test.db` уже записан в образе.

## Ограничения

- **Пробный период — 30 дней и $5.** Потом [сервис останавливается](https://docs.railway.com/reference/pricing/free-trial): нужно вручную перейти на план Free ($5 использования в месяц) и запустить деплой заново. Диск пробного аккаунта удаляется через 30 дней после окончания.
- **Пароля нет**, только демонстрационные данные (`docs/security.md`).

## Проверка после деплоя

```bash
curl https://ab-test-platform-production.up.railway.app/health   # {"status":"ok"}
python3 -m demo.simulate --base-url https://ab-test-platform-production.up.railway.app --users 1000 --rates control=0.10,treatment=0.18
```

Затем перезапустить сервис (Redeploy) и убедиться, что эксперимент остался в списке: значит, диск подключён правильно.

**Результат 2026-12-18:** `/health` ответил `{"status":"ok"}`, имитатор провёл 1000 пользователей; после Redeploy, который сделал владелец, эксперимент `demo` (`exp_1`) и его данные на месте: control 505/42, treatment 495/83.

# Приёмка товара на склад

[![CI/CD](https://github.com/MrL1gh7/rgz-30-warehouse-receiving/actions/workflows/pipeline.yml/badge.svg)](https://github.com/MrL1gh7/rgz-30-warehouse-receiving/actions/workflows/pipeline.yml)

Расчётно-графическое задание по дисциплине «Разработка программных приложений», вариант 30. Приложение обрабатывает поставки от регистрации накладной до оприходования, отказа или закрытия по сроку.

## Запуск

Запишите своё значение `POSTGRES_PASSWORD` в локальный файл `.env`.

```sh
docker compose up -d --build
curl http://localhost:8000/health
docker compose down
```

Схему PostgreSQL создаёт сервис `migrate`. Маршруты поставок начинаются с `/api/v1/supplies` и доступны в [Swagger UI](http://localhost:8000/docs). Для создания и выполнения действия укажите роль в `X-Role` и имя исполнителя в `X-Actor`. Коды ролей — `supplier`, `storekeeper`, `quality_control`, `accounting`, `system`.

На первичной проверке кладовщик передаёт `actual_quantity`. Контроль качества и бухгалтерия передают `result`, каждый в своём действии. После возврата поставщик может исправить сведения при повторной отправке черновика.

## Проверки

Для локального запуска с Python 3.12 нужна доступная PostgreSQL 16 с базой `warehouse` и пользователем `postgres` на порту 5432. Укажите `POSTGRES_PASSWORD` и при необходимости `POSTGRES_HOST`.

```sh
python -m pip install -r requirements.txt
python -m scripts.create_schema
ruff check
python -m pytest -q
```

Модель процесса — [BPMN](docs/process.png), [диаграмма состояний](docs/states.png) и [таблица переходов](docs/transitions.md).

# Дашборды: Superset и DataLens

## Superset (в Docker)

`make up` поднимает Superset на http://localhost:8088 (логин и пароль `admin` / `admin`,
только для локального стенда). Скрипт [docker/superset/init.sh](../docker/superset/init.sh)
создаёт подключение «Kadr ClickHouse» к базе `marts`.

## DataLens

1. Создайте подключение ClickHouse: хост вашего сервера, порт 8123, база `marts`.
2. Создайте датасеты на витринах из таблицы ниже.
3. Соберите чарты по описанию и разместите их на дашборде из трёх вкладок.

## Дашборд «Кадр: продукт»

| Вкладка | Чарт | Источник | Настройка |
|---|---|---|---|
| Обзор | DAU по платформам | `fct_daily_activity` | линия, `date` × `sum(dau)`, цвет — `platform` |
| Обзор | MAU и выручка | SQL ниже | две отдельные линии (без второй оси) |
| Обзор | Воронка | `fct_funnel` | горизонтальные столбцы, фильтр по `cohort_month` |
| Удержание | Retention по когортам | `fct_subscription_retention` | тепловая карта `cohort_month` × `month_number` |
| Удержание | Retention по каналам | `fct_subscription_retention` | линии, цвет — `channel` |
| Маркетинг | Юнит-экономика | `fct_channel_unit_economics` | таблица: CAC, платящие, ROAS 180 дней |
| Маркетинг | LTV по каналам | `fct_ltv` | линии `month_number` × `ltv_per_install` |
| Контент | Жизненный цикл хитов | `fct_title_lifecycle` | `week_number` × `avg(share_of_peak)`, цвет — `is_english` |
| Контент | Охват по странам | `fct_title_country` | столбцы: число стран на тайтл |

Фильтры дашборда: период, платформа, канал, регион.

### SQL: MAU и выручка по месяцам

```sql
select
    toStartOfMonth(e.event_date) as month,
    uniqExact(e.user_id) as mau,
    any(r.revenue) as revenue
from stg.stg_app_events as e
left join (
    select toStartOfMonth(paid_date) as month, sum(net_amount_rub) as revenue
    from stg.stg_payments
    group by month
) as r on toStartOfMonth(e.event_date) = r.month
where e.event_name != 'install'
group by month
order by month
```

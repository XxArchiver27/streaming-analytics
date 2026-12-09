{{ config(order_by='(title_key, week)') }}
-- Жизненный цикл хита: неделя с дебюта, часы просмотра, доля от пиковой недели.
select
    t.title_key as title_key,
    t.show_title as show_title,
    t.content_type as content_type,
    t.is_english as is_english,
    t.week as week,
    toUInt16(dateDiff('week', min(t.week) over (partition by t.title_key), t.week))
        as week_number,
    t.best_rank as best_rank,
    t.hours_viewed as hours_viewed,
    t.views as views,
    t.hours_viewed / max(t.hours_viewed) over (partition by t.title_key) as share_of_peak,
    d.tconst as tconst,
    d.genres as genres,
    d.average_rating as imdb_rating,
    d.num_votes as imdb_votes
from {{ ref('int_title_week') }} as t
left join {{ ref('stg_dim_title') }} as d on t.title_key = d.title_key

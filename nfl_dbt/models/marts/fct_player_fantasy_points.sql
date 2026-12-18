with active_snaps as (
    select distinct
        m.player_id,
        s.season,
        s.week
    from {{ source('raw', 'snap_counts') }} s
    inner join {{ source('raw', 'player_id_map') }} m
        on s.pfr_player_id = m.pfr_id
    where s.offense_snaps > 0
)

select
    w.player_id,
    w.season,
    w.week,
    (
        w.passing_yards * sc.pass_yd
        + w.passing_tds * sc.pass_td
        + w.interceptions * sc.pass_int
        + w.passing_2pt_conversions * sc.pass_2pt
        + w.rushing_yards * sc.rush_yd
        + w.rushing_tds * sc.rush_td
        + w.rushing_2pt_conversions * sc.rush_2pt
        + w.receptions * sc.rec
        + w.receiving_yards * sc.rec_yd
        + w.receiving_tds * sc.rec_td
        + w.receiving_2pt_conversions * sc.rec_2pt
        + w.fumbles_lost * sc.fum_lost
        + case when w.rushing_yards >= 100 then sc.bonus_rush_yd_100 else 0.0 end
        + case when w.rushing_yards >= 200 then sc.bonus_rush_yd_200 else 0.0 end
        + case when w.receiving_yards >= 100 then sc.bonus_rec_yd_100 else 0.0 end
        + case when w.receiving_yards >= 200 then sc.bonus_rec_yd_200 else 0.0 end
        + case when w.passing_yards >= 300 then sc.bonus_pass_yd_300 else 0.0 end
        + case when w.passing_yards >= 400 then sc.bonus_pass_yd_400 else 0.0 end
    ) as fantasy_points
from {{ ref('stg_weekly_stats') }} w
inner join active_snaps a
    on w.player_id = a.player_id
    and w.season = a.season
    and w.week = a.week
cross join {{ ref('stg_scoring_settings') }} sc
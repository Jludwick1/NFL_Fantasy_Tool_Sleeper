select
    player_id,
    season,
    week,
    stats->>'position' as position,
    stats->>'opponent_team' as opponent_team,
    coalesce(cast(stats->>'passing_yards' as double), 0.0) as passing_yards,
    coalesce(cast(stats->>'passing_tds' as double), 0.0) as passing_tds,
    coalesce(cast(stats->>'interceptions' as double), 0.0) as interceptions,
    coalesce(cast(stats->>'passing_2pt_conversions' as double), 0.0) as passing_2pt_conversions,
    coalesce(cast(stats->>'rushing_yards' as double), 0.0) as rushing_yards,
    coalesce(cast(stats->>'rushing_tds' as double), 0.0) as rushing_tds,
    coalesce(cast(stats->>'rushing_2pt_conversions' as double), 0.0) as rushing_2pt_conversions,
    coalesce(cast(stats->>'receptions' as double), 0.0) as receptions,
    coalesce(cast(stats->>'receiving_yards' as double), 0.0) as receiving_yards,
    coalesce(cast(stats->>'receiving_tds' as double), 0.0) as receiving_tds,
    coalesce(cast(stats->>'receiving_2pt_conversions' as double), 0.0) as receiving_2pt_conversions,
    coalesce(cast(stats->>'fumbles_lost' as double), 0.0) as fumbles_lost
from {{ source('raw', 'weekly_stats') }}
where week between 1 and 18
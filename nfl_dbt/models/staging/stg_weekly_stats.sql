select
    player_id,
    season,
    week,
    stats->>'position' as position,
    stats->>'opponent_team' as opponent_team,
    cast(stats->>'passing_yards' as double) as passing_yards,
    cast(stats->>'passing_tds' as double) as passing_tds,
    cast(stats->>'interceptions' as double) as interceptions,
    cast(stats->>'rushing_yards' as double) as rushing_yards,
    cast(stats->>'rushing_tds' as double) as rushing_tds,
    cast(stats->>'receptions' as double) as receptions,
    cast(stats->>'receiving_yards' as double) as receiving_yards,
    cast(stats->>'receiving_tds' as double) as receiving_tds,
    cast(stats->>'fumbles_lost' as double) as fumbles_lost
from {{ source('raw', 'weekly_stats') }}
where week between 1 and 18
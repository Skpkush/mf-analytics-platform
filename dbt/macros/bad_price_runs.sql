{#
  List prices inside a short run that a jump opens and an opposite jump closes.
  Example: 100, 100, 10, 10, 100 holds a run of two bad prices.

  Returns fund, price_day and run_start, one row per bad price. Zero prices are
  skipped, but they still split a run in two, as in adjust_nav.py.
#}
{% macro bad_price_runs(relation, fund, day, price) %}
    WITH placed AS (
        SELECT
            {{ fund }} AS fund,
            {{ day }} AS price_day,
            {{ price }} AS price,
            ROW_NUMBER() OVER (PARTITION BY {{ fund }} ORDER BY {{ day }}) AS file_position
        FROM {{ relation }}
    ),

    moves AS (
        SELECT
            fund,
            price_day,
            file_position,
            ROW_NUMBER() OVER by_day AS position,
            price / LAG(price) OVER by_day - 1 AS move
        FROM placed
        WHERE price > 0
        WINDOW by_day AS (PARTITION BY fund ORDER BY price_day)
    ),

    jumps AS (
        SELECT
            fund,
            position,
            move,
            LEAD(position) OVER by_position AS next_position,
            LEAD(move) OVER by_position AS next_move
        FROM moves
        WHERE ABS(move) > {{ var('bad_tick_move') }}
        WINDOW by_position AS (PARTITION BY fund ORDER BY position)
    ),

    bad AS (
        SELECT
            moves.fund,
            moves.price_day,
            moves.file_position - ROW_NUMBER() OVER (
                PARTITION BY moves.fund ORDER BY moves.file_position
            ) AS run_number
        FROM moves
        INNER JOIN jumps
            ON moves.fund = jumps.fund
            AND moves.position >= jumps.position
            AND moves.position < jumps.next_position
        WHERE jumps.move * jumps.next_move < 0
            AND jumps.next_position - jumps.position <= {{ var('max_bad_run') }}
    )

    SELECT
        fund,
        price_day,
        MIN(price_day) OVER (PARTITION BY fund, run_number) AS run_start
    FROM bad
{% endmacro %}

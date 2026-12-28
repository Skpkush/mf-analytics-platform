-- A new move above 20% needs a decision in data/reference/nav_break_decisions.csv.
-- It only warns, because the fund is left out of comparisons until someone decides.
{{ config(severity='warn') }}
{{ unexplained_moves() }}

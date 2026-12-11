CREATE FUNCTION example_ratio(
    numerator numeric,
    denominator numeric
)
RETURNS numeric
LANGUAGE sql
IMMUTABLE
AS $$
    SELECT numerator / (NULLIF(denominator, 0))
$$;

-- Synthetic legacy H.15 interface. Never install these tables outside disposable CI.
CREATE TABLE public.market_indicators (
    indicator_code text PRIMARY KEY, unit text, preferred_source text, source_series_code text
);
CREATE TABLE public.market_observations (
    observation_id bigint PRIMARY KEY, indicator_code text, observation_date date,
    observed_value numeric NOT NULL, source_provider text, source_series_code text,
    quality_status text, retrieved_at timestamptz, published_at timestamptz, revision_number integer
);
INSERT INTO public.market_indicators
SELECT 'DR_RAW_TSY_'||m,'PERCENT','Federal Reserve Board H.15 HTML',m
FROM unnest(ARRAY['3M','2Y','10Y','30Y']) m;

-- Moment Machine: ClickHouse schema (ClickHouse 26.x). Safe to re-run.
-- All positions in metres: x 0..105 left->right, y 0..68 top->bottom, home attacks right in both halves.
-- t = seconds from kick-off, continuous across halves. Player ids '#P<n>', ball '#B'.
-- Every table: MergeTree, ORDER BY (match_id, t, id), PARTITION BY match_id
-- (one partition per match, so a loader can re-run with ALTER TABLE ... DROP PARTITION '<match_id>').

CREATE TABLE IF NOT EXISTS frames
(
    match_id LowCardinality(String),
    t        Float64,                      -- 10 Hz grid (0.1 s)
    period   UInt8,
    id       LowCardinality(String),       -- '#P<n>' or '#B'
    name     String DEFAULT '',
    num      Nullable(UInt16),
    team     LowCardinality(String),       -- 'home' | 'away' | 'ball'
    x        Float32,
    y        Float32,
    speed    Nullable(Float32),            -- m/s, smoothed, NULL where not measured (StatsBomb pseudo-tracking)
    visible  Bool DEFAULT true,            -- false = position estimated (interpolated), not seen
    source   LowCardinality(String) DEFAULT ''   -- 'metrica' | 'statsbomb' | 'video' ...
)
ENGINE = MergeTree
PARTITION BY match_id
ORDER BY (match_id, t, id);

CREATE TABLE IF NOT EXISTS events
(
    match_id        LowCardinality(String),
    t               Float64,
    id              String DEFAULT '',     -- actor '#P<n>' ('' if none)
    idx             UInt32,
    period          UInt8,
    minute          Nullable(UInt16),
    second          Nullable(UInt8),
    type            LowCardinality(String),
    subtype         Nullable(String),
    team            String,                -- team name (StatsBomb) or 'home'/'away' (Metrica)
    team_side       LowCardinality(String),-- 'home' | 'away'
    to_id           String DEFAULT '',     -- receiver '#P<n>' (Metrica passes)
    player_id       Nullable(UInt32),      -- StatsBomb player id
    player_name     Nullable(String),
    jersey          Nullable(UInt16),
    x               Nullable(Float32),
    y               Nullable(Float32),
    end_x           Nullable(Float32),
    end_y           Nullable(Float32),
    end_t           Nullable(Float64),
    outcome         Nullable(String),
    under_pressure  Bool DEFAULT false,
    possession      Nullable(UInt32),
    possession_team Nullable(String),
    possession_side LowCardinality(String) DEFAULT '',
    duration        Nullable(Float32),
    xg              Nullable(Float32)
)
ENGINE = MergeTree
PARTITION BY match_id
ORDER BY (match_id, t, id);

-- StatsBomb 360 freeze frames. id = pseudo id from Hungarian matching ('' = unmatched), actor/keeper ids are reliable.
CREATE TABLE IF NOT EXISTS freeze
(
    match_id  LowCardinality(String),
    t         Float64,
    id        String DEFAULT '',
    event_idx UInt32,
    team      LowCardinality(String),      -- 'home' | 'away' (resolved from the teammate flag)
    teammate  Bool,                        -- relative to the event's actor
    actor     Bool,
    keeper    Bool,
    x         Float32,
    y         Float32
)
ENGINE = MergeTree
PARTITION BY match_id
ORDER BY (match_id, t, id);

-- Per player per 5-minute window. t = window start (s). Metrica fills the physical columns,
-- StatsBomb fills the event-count columns + load_index. Unused columns stay NULL.
CREATE TABLE IF NOT EXISTS load_5min
(
    match_id           LowCardinality(String),
    t                  Float64,
    id                 String,
    name               String DEFAULT '',
    num                Nullable(UInt16),
    team               LowCardinality(String),
    period             Nullable(UInt8),
    minute_start       Nullable(UInt16),
    minutes_on         Float32,
    distance_m         Nullable(Float32),
    hsr_m              Nullable(Float32),  -- distance at speed > 5.5 m/s
    sprints            Nullable(UInt16),   -- runs > 7 m/s lasting >= 1 s
    pct_vs_first15     Nullable(Float32),  -- distance per minute vs own first 15 min, %
    hsr_pct_vs_first15 Nullable(Float32),
    pressures          Nullable(UInt16),
    duels              Nullable(UInt16),
    carries            Nullable(UInt16),
    carry_m            Nullable(Float32),
    passes             Nullable(UInt16),
    load_index         Nullable(Float32)   -- sum of z-scores (see data/README.md)
)
ENGINE = MergeTree
PARTITION BY match_id
ORDER BY (match_id, t, id);

-- Detected moments (written by the api). id = moment_id, payload = full moment JSON.
CREATE TABLE IF NOT EXISTS moments
(
    match_id   LowCardinality(String),
    t          Float64,
    id         String,
    kind       LowCardinality(String),
    title      String,
    payload    String DEFAULT '',
    created_at DateTime64(3) DEFAULT now64(3)
)
ENGINE = MergeTree
PARTITION BY match_id
ORDER BY (match_id, t, id);

-- Columns the api's moment detector writes (api/moments.py store_moments). Idempotent, safe on an existing table.
ALTER TABLE moments ADD COLUMN IF NOT EXISTS moment_id String DEFAULT '';
ALTER TABLE moments ADD COLUMN IF NOT EXISTS score Float32 DEFAULT 0;
ALTER TABLE moments ADD COLUMN IF NOT EXISTS team LowCardinality(String) DEFAULT '';
ALTER TABLE moments ADD COLUMN IF NOT EXISTS facts String DEFAULT '';
ALTER TABLE moments ADD COLUMN IF NOT EXISTS source LowCardinality(String) DEFAULT '';

-- One row per drawn claim (the "Why?" drawer). id = why_id.
CREATE TABLE IF NOT EXISTS draw_log
(
    match_id     LowCardinality(String),
    t            Float64,
    id           String,
    moment_id    String DEFAULT '',
    claim        String DEFAULT '',
    refs         Array(String),
    sql          String DEFAULT '',
    computed     Nullable(Float64),
    claimed      Nullable(Float64),
    tolerance    Nullable(Float64),
    verified     Bool DEFAULT false,
    model        String DEFAULT '',
    langfuse_url String DEFAULT '',
    created_at   DateTime64(3) DEFAULT now64(3)
)
ENGINE = MergeTree
PARTITION BY match_id
ORDER BY (match_id, t, id);

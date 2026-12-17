"""Tables the API needs. IF NOT EXISTS, so ../data/ddl.sql (run first) wins where it defines the same table."""

STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS frames (
        match_id LowCardinality(String), source LowCardinality(String), t Float64, id LowCardinality(String),
        name String, num UInt16, team LowCardinality(String), x Float32, y Float32, speed Float32, visible UInt8
    ) ENGINE = MergeTree ORDER BY (match_id, t, id)""",
    """CREATE TABLE IF NOT EXISTS moments (
        match_id LowCardinality(String), moment_id String, t Float64, kind LowCardinality(String), title String,
        score Float32, team LowCardinality(String), facts String, source LowCardinality(String)
    ) ENGINE = ReplacingMergeTree ORDER BY (match_id, moment_id)""",
    """CREATE TABLE IF NOT EXISTS draw_log (
        why_id String, moment_id String, match_id LowCardinality(String), beat UInt8, draw_type LowCardinality(String),
        claim String, refs Array(String), sql String, computed Nullable(Float64), claimed Nullable(Float64),
        tolerance Nullable(Float64), verified UInt8, corrected UInt8, model String, trace_id String, langfuse_url String,
        engine LowCardinality(String), ts DateTime64(3) DEFAULT now64(3)
    ) ENGINE = ReplacingMergeTree(ts) ORDER BY why_id""",
    """CREATE TABLE IF NOT EXISTS ask_log (
        ts DateTime64(3) DEFAULT now64(3), question String, code String, answer String, ms UInt32, exit_code Int32,
        rows UInt32, trace_id String
    ) ENGINE = MergeTree ORDER BY ts""",
    """CREATE TABLE IF NOT EXISTS lf_traces (
        id String, name String, timestamp DateTime64(3), tags Array(String), latency Float64, total_cost Float64,
        session_id String, metadata String, input String, output String, scores String
    ) ENGINE = ReplacingMergeTree ORDER BY id""",
    """CREATE TABLE IF NOT EXISTS lf_observations (
        id String, trace_id String, parent_id String, name String, type LowCardinality(String),
        start_time DateTime64(3), end_time Nullable(DateTime64(3)), latency_ms Float64, model String,
        input_tokens UInt32, output_tokens UInt32, total_tokens UInt32, level String, status_message String,
        metadata String
    ) ENGINE = ReplacingMergeTree ORDER BY (trace_id, id)""",
    """CREATE TABLE IF NOT EXISTS lf_scores (
        id String, trace_id String, observation_id String, name String, value Float64, timestamp DateTime64(3),
        comment String
    ) ENGINE = ReplacingMergeTree ORDER BY (trace_id, id)""",
    # data/ddl.sql creates draw_log first (keyed by id); add the columns the Why drawer needs.
    "ALTER TABLE draw_log ADD COLUMN IF NOT EXISTS why_id String DEFAULT ''",
    "ALTER TABLE draw_log ADD COLUMN IF NOT EXISTS beat UInt8 DEFAULT 0",
    "ALTER TABLE draw_log ADD COLUMN IF NOT EXISTS draw_type LowCardinality(String) DEFAULT ''",
    "ALTER TABLE draw_log ADD COLUMN IF NOT EXISTS corrected UInt8 DEFAULT 0",
    "ALTER TABLE draw_log ADD COLUMN IF NOT EXISTS trace_id String DEFAULT ''",
    "ALTER TABLE draw_log ADD COLUMN IF NOT EXISTS engine LowCardinality(String) DEFAULT ''",
    "ALTER TABLE draw_log ADD COLUMN IF NOT EXISTS ts DateTime64(3) DEFAULT now64(3)",
]

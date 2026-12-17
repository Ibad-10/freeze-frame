import pathlib

p = pathlib.Path('modal_video.py')
s = p.read_text(encoding='utf-8')


def rep(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:70])
    s = s.replace(old, new)


rep('''    .pip_install("git+https://github.com/roboflow/sports.git")
''', '''    .pip_install("git+https://github.com/roboflow/sports.git")
    .pip_install("clickhouse-connect==0.8.11")
''')

rep('''def pitch_vertices_m():''', '''VIDEO_FRAMES_DDL = """CREATE TABLE IF NOT EXISTS video_frames (
    match_id LowCardinality(String), t Float64, period UInt8, id LowCardinality(String), name String DEFAULT '', num Nullable(UInt16),
    team LowCardinality(String), x Float32, y Float32, speed Nullable(Float32), visible Bool DEFAULT true, source LowCardinality(String) DEFAULT '',
    frame UInt32, track_id UInt32, px Float32, py Float32, chunk UInt16, gpu_ms UInt32,
    role LowCardinality(String) DEFAULT '', conf Float32 DEFAULT 0, run_id LowCardinality(String) DEFAULT '', inserted_at DateTime64(3) DEFAULT now64(3)
) ENGINE = MergeTree PARTITION BY match_id ORDER BY (match_id, t, id)"""
VIDEO_PROGRESS_DDL = """CREATE TABLE IF NOT EXISTS video_progress (
    match_id LowCardinality(String), run_id LowCardinality(String), chunk UInt16, start_frame UInt32, end_frame UInt32, frames UInt32, rows UInt32,
    ms UInt32, load_ms UInt32, infer_ms UInt32, container String, gpu LowCardinality(String), cold Bool, inserted_at DateTime64(3) DEFAULT now64(3)
) ENGINE = MergeTree ORDER BY (match_id, run_id, chunk)"""


def _publish(clip, run_id, res):
    """Insert a finished chunk into ClickHouse straight from its GPU container: rows -> video_frames, one row -> video_progress.

    Never fails the chunk (the parquet written by `run` is the backup); the outcome comes back in the result.
    """
    t0 = time.time()
    try:
        import clickhouse_connect

        client = clickhouse_connect.get_client(
            host=os.environ["CLICKHOUSE_HOST"], port=int(os.environ.get("CLICKHOUSE_PORT") or 8443), username=os.environ["CLICKHOUSE_USER"],
            password=os.environ["CLICKHOUSE_PASSWORD"], database=os.environ.get("CLICKHOUSE_DATABASE") or "default", secure=True)
        r = res["rows"]
        n = len(r["frame"])
        ms = round(res["total_s"] * 1000)
        frames = {
            "match_id": [clip] * n, "t": r["t"], "period": [1] * n, "id": ["#B" if team == "ball" else f"#P{tid}" for team, tid in zip(r["team"], r["track_id"])],
            "name": [""] * n, "num": [None] * n, "team": r["team"], "x": r["x"], "y": r["y"], "speed": [None] * n, "visible": [True] * n, "source": ["video"] * n,
            "frame": r["frame"], "track_id": r["track_id"], "px": r["px"], "py": r["py"], "chunk": [res["chunk"]] * n, "gpu_ms": [ms] * n,
            "role": r["role"], "conf": r["conf"], "run_id": [run_id] * n,
        }
        progress = {
            "match_id": [clip], "run_id": [run_id], "chunk": [res["chunk"]], "start_frame": [res["start_frame"]], "end_frame": [res["end_frame"]],
            "frames": [res["frames"]], "rows": [n], "ms": [ms], "load_ms": [round(res["load_s"] * 1000)], "infer_ms": [round(res["infer_s"] * 1000)],
            "container": [res["container"]], "gpu": ["L4"], "cold": [res["cold"]],
        }
        for table, ddl, data in (("video_frames", VIDEO_FRAMES_DDL, frames), ("video_progress", VIDEO_PROGRESS_DDL, progress)):
            client.command(ddl)
            types = {row[0]: row[1] for row in client.query(f"DESCRIBE TABLE {table}").result_rows}
            cols = [c for c in data if c in types]  # the table may have been created by someone else: write the columns it has
            for c in cols:
                if data[c] and data[c][0] is None and not types[c].startswith("Nullable"):
                    data[c] = [0] * len(data[c])
            if len(data[cols[0]]):
                client.insert(table, list(zip(*[data[c] for c in cols])), column_names=cols)
        return {"rows": n, "ms": round((time.time() - t0) * 1000), "error": None}
    except Exception as e:  # noqa: BLE001
        text = f"{type(e).__name__}: {e}"
        for key in ("CLICKHOUSE_HOST", "CLICKHOUSE_USER", "CLICKHOUSE_PASSWORD"):
            if os.environ.get(key):
                text = text.replace(os.environ[key], f"<{key.lower()}>")
        return {"rows": 0, "ms": round((time.time() - t0) * 1000), "error": text[:300]}


def pitch_vertices_m():''')

# smooth along each track inside the chunk, so ClickHouse gets the same positions as the parquet
rep('''    for t, d in gk_votes.items():
        team[t] = min(d, key=lambda k: float(np.mean(d[k])))
''', '''    for t, d in gk_votes.items():
        team[t] = min(d, key=lambda k: float(np.mean(d[k])))

    off_pitch = 0
    if recs:
        import pandas as pd

        rd = pd.DataFrame(recs, columns=["f", "t", "r", "px", "py", "x", "y", "conf", "bw", "bh"])
        seen_pitch = rd.x.notna() & rd.y.notna()
        off_pitch, rd = int((~seen_pitch).sum()), rd[seen_pitch].copy()
        moving = rd.r != BALL
        for c in ("x", "y"):  # centred rolling mean along each track takes out per-frame box jitter
            rd.loc[moving, c] = rd[moving].groupby("t")[c].transform(lambda v: v.rolling(SMOOTH_FRAMES, center=True, min_periods=1).mean())
        recs = list(rd.itertuples(index=False, name=None))
''')
rep('''    rows, warm = {c: [] for c in cols}, {c: [] for c in cols}
    off_pitch = 0
    for f, t, r, px, py, x, y, conf, bw, bh in recs:
        if not''', '''    rows, warm = {c: [] for c in cols}, {c: [] for c in cols}
    for f, t, r, px, py, x, y, conf, bw, bh in recs:
        f, t, r = int(f), int(t), int(r)
        px, py, x, y, conf, bw, bh = (float(v) for v in (px, py, x, y, conf, bw, bh))
        if not''')
rep('''    t_end = time.time()
    return {
        "chunk": chunk,''', '''    t_end = time.time()
    res = {
        "chunk": chunk,''')
rep('''        "post_s": round(t_end - t_infer, 2),
        "total_s": round(t_end - t0, 2),
    }


@app.function(**GPU)
def process_chunk(clip: str, start_frame: int, end_frame: int, chunk: int = 0, warmup: int = WARMUP) -> dict:''', '''        "post_s": round(t_end - t_infer, 2),
        "total_s": round(t_end - t0, 2),
    }
    if run_id:
        res["clickhouse"] = _publish(clip, run_id, res)
    return res


@app.function(**GPU, secrets=[modal.Secret.from_name("clickhouse-writer")])
def process_chunk(clip: str, start_frame: int, end_frame: int, chunk: int = 0, warmup: int = WARMUP, run_id: str = "") -> dict:''')
rep('''    track ids across chunks.
    """
    return _process(clip, start_frame, end_frame, chunk, warmup)''', '''    track ids across chunks. With a run_id, the rows go into ClickHouse the moment the chunk finishes.
    """
    return _process(clip, start_frame, end_frame, chunk, warmup, run_id=run_id)''')
rep('''def _process(clip, start_frame, end_frame, chunk=0, warmup=WARMUP, batch_size=4):''', '''def _process(clip, start_frame, end_frame, chunk=0, warmup=WARMUP, batch_size=4, run_id=""):''')

# merge no longer smooths
rep('''    df = df.sort_values(["player_id", "frame"]).reset_index(drop=True)
    df["x_raw"], df["y_raw"] = df.x, df.y
    moving = df.team != "ball"
    for c in ("x", "y"):
        df.loc[moving, c] = df[moving].groupby("player_id")[c].transform(lambda s: s.rolling(SMOOTH_FRAMES, center=True, min_periods=1).mean()).round(2)
    df = df.sort_values''', '''    df = df.sort_values''')
rep('''"""Chunk results -> one table: stitched player_id, one team per player, positions smoothed along each track."""''',
    '''"""Chunk results -> one table: stitched player_id and one team per player."""''')

# ring colour for white/grey shirts
rep('''        return hex_color if v > 0.6 else "#1b1b1b"''', '''        return "#f4f4f4" if v > 0.35 else "#1b1b1b"''')

# run: run_id, publish, report
rep('''        t0 = time.time()
        results = list(process_chunk.map([clip] * len(spans), [s for s, _ in spans], [e for _, e in spans], range(len(spans))))
        wall_ms = round((time.time() - t0) * 1000)
        cache.write_text(json.dumps({"results": results, "wall_ms": wall_ms, "t0": t0}))''', '''        t0 = time.time()
        run_id = time.strftime("%Y%m%dT%H%M%S", time.gmtime()) if publish else ""
        results = list(process_chunk.map([clip] * len(spans), [s for s, _ in spans], [e for _, e in spans], range(len(spans)), kwargs={"run_id": run_id}))
        wall_ms = round((time.time() - t0) * 1000)
        cache.write_text(json.dumps({"results": results, "wall_ms": wall_ms, "t0": t0, "run_id": run_id}))''')
rep('''        results, wall_ms, t0 = saved["results"], saved["wall_ms"], saved["t0"]''', '''        results, wall_ms, t0, run_id = saved["results"], saved["wall_ms"], saved["t0"], saved.get("run_id", "")''')
rep('''        primary: bool = True, cached: bool = False):''', '''        primary: bool = True, cached: bool = False, publish: bool = True):''')
rep('''              f"queue+boot={r['started_at'] - t0:.1f}s load={r['load_s']}s infer={r['infer_s']}s post={r['post_s']}s pitch={r['frames_with_pitch']}/{r['frames_inferred']}")''',
    '''              f"queue+boot={r['started_at'] - t0:.1f}s load={r['load_s']}s infer={r['infer_s']}s post={r['post_s']}s pitch={r['frames_with_pitch']}/{r['frames_inferred']} "
              f"clickhouse={r.get('clickhouse')}")''')
rep('''    calib = OUT / f"{clip}_calib.json"
    if calib.exists():''', '''    sent = [r["clickhouse"] for r in results if r.get("clickhouse")]
    if sent:
        video["clickhouse"] = {"table": "video_frames", "progress_table": "video_progress", "match_id": clip, "run_id": run_id,
                               "rows_inserted": sum(c["rows"] for c in sent), "errors": sorted({c["error"] for c in sent if c["error"]})}
    calib = OUT / f"{clip}_calib.json"
    if calib.exists():''')
p.write_text(s, encoding='utf-8')
print('ok')

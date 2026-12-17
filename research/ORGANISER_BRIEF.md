# What the organisers provide (17 Dec 2026)

Sources: https://github.com/malgamves/cottage-classico (README and `data/sources.csv`) and https://modal-com.notion.site/kickoff

## Kit and rules
- **No data is pre-loaded.** Pull what you need, and point at 2 or 3 sources rather than all of them.
- **Schedule:** pens down and judging at 17:45. The 17:15 slot is "30 minutes to go". Submit one link (a repo or a live URL) through the Luma form.
- **ClickHouse and Langfuse are optional and have their own awards.** Each prize is tickets to Tottenham v Fulham on 6 Jan.
- **ClickHouse Cloud:** free at https://clickhou.se/london-hack.
  - Agent skills: `npx skills add clickhouse/agent-skills`.
  - MCP server: github.com/ClickHouse/mcp-clickhouse.
  - Playground: sql.clickhouse.com.
- **Tip from the organisers:** ClickHouse's `url()` table function reads a CSV straight from the web, for example `FROM url('https://www.football-data.co.uk/mmz4281/2627/E0.csv','CSVWithNames')`.
- **Langfuse:** free Cloud account at langfuse.com. LibreChat is suggested as a chat front end.
- **AWS starter kit** has `scripts/langfuse_clickhouse_report.py`. It pulls Langfuse traces and scores, then answers judges' questions with ClickHouse SQL in chDB. It's a good pattern for both bonus prizes: our Langfuse traces analysed in ClickHouse.

## Data sources the organisers suggest for Modal
| Source | What it is | Terms |
|---|---|---|
| StatsBomb open data | Events and lineups; **360 freeze frames** (everyone's position at each event) for some games; Euro 2024 has 51 matches at about 3,400 events per game | Research and non-commercial use |
| SkillCorner open data | Broadcast tracking for 10 A-League 2024/25 matches, plus season physical stats | MIT |
| Metrica sample | Anonymised tracking plus events | GitHub |

Others in the list (not tagged for Modal): Transfermarkt, the FPL API (injury news, form), football-data.co.uk, Wyscout, SoccerNet (no videos today: they need an NDA), openfootball, football-data.org, TheSportsDB, and the TfL API.

## Modal's Notion page: what Modal steers towards
- **Claim the credits** at modal-com.notion.site/credits. Ibad does this himself.
- **Setup:** `pip install modal`, `modal setup`. Run `modal skills install` to give Claude Code the Modal skill. The docs index for agents is at modal.com/llms.txt.
- **What Modal offers:** Sandboxes (run agent-written code), inference (Model APIs paid per token, or your own model on GPUs), training, Volumes, web endpoints, scheduled jobs, Dicts, Queues and Secrets.
- **Building the Moment Machine on Modal.** Their suggested pieces:
  - **Taking in the feed:** WebRTC and YOLO (examples/webrtc_yolo) for players and ball in video, **or a scheduled job** that polls a feed or steps the simulation forward (examples/schedule_simple).
  - **Keeping match state:** **Dicts and Queues**, with events in a Queue and per-player numbers in a Dict (examples/dicts_and_queues).
  - **Turning it into insights:** **an LLM you serve yourself** (examples/llm_inference_quickstart, examples/vllm_low_latency), Model APIs, or **a vision-language model that reads frames** (examples/sglang_vlm).
  - **Showing it live:** **FastAPI streaming responses** (examples/streaming).
- **Going further:** Modal Dojo (fine-tuning and RL, `modal-dojo skills install`), Spindle (a Tinker-compatible training API), and fine-tuning YOLO on football footage (examples/finetune_yolo).
- **Stuck?** Modal Slack. For credits, send the organisers your workspace name and email.

## What this means for us
1. **Modal judges will look for their own pieces:** Queue/Dict match state, a scheduled job or loop that steps the match, **a self-served LLM or VLM on a Modal GPU**, Sandboxes, and streaming. Using only Claude for insight is weaker for the tiebreaker. Serve an open model on Modal (vLLM, low latency) as the live pundit, and use Claude for the deeper Sandbox analysis (or the other way round).
2. **Data:** Metrica (full-match tracking, so fatigue works) plus StatsBomb 360 (freeze frames at real events, real teams and players: Euro 2024!) is the best mix. A real Euro 2024 game with real player names makes it feel far more like matchday than anonymous Metrica.
3. **ClickHouse:** load straight from the GitHub raw URLs with `url()`. That's a nice "best use" moment, with no ETL step. Plus our Langfuse traces analysed in ClickHouse.

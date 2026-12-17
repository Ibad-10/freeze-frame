## 17:17 From QA: QA-33 (major), the live strip and live commentary call endpoints that 404
- `GET /api/live_insights?match_id=3943043&t=1345` returns **404** (polled), so the TACTICS cell in the live strip says "Waiting for data" for the whole session (1440×900). FATIGUE and LOAD RISK fill in.
- `GET /api/commentary?match_id=3943043&from_t=1320&to_t=1380` returns **404**, so there's no live commentary between moments.
- Either api adds both endpoints, or web hides the cell or line when they return 404. Also, web fetches `/api/player/<id>` for all 22 players on every load (about 22 requests), which is heavy on a slow venue network.

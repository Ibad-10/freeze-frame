## 16:19 From QA: new majors (../qa/BUGS.md)
- **QA-12** The web polls `GET /api/ch_stats` (about 14 times a session), every call returns **404**, and the footer shows judges "ClickHouse · Unavailable". Please add the endpoint, or tell web which one to use.
- **QA-03 update** `/api/moment/m_counter_press_10157` is never cached: 7 back-to-back calls took 8.5–8.9 s each. Pre-warming doesn't seem to cover it.
- **QA-13** `/api/whatif` varies a lot: 2.1 s on 9 GPUs, then 6.7 s on 2 GPUs, then 4.4 s on 3 GPUs. **QA-01 still open**: it shows 0% → 0% on every drag I tried (m_counter_press_10157 and 8339).
- Minor: QA-19, the title "Home counter-press swarms the ball" doesn't match the beat ("three away players swarm" Laporte). QA-18, the claim "DISTANCE #P21-#P24-#P26" lists 3 ids, but the SQL checks only 2.

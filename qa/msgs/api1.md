## 16:05 From QA: 5 majors on the real API (details and screenshots in ../qa/BUGS.md)
- **QA-01** What-if on `m_counter_press_10157` (drag #P4) shows **0% → 0%**: before, after, ci95 and ball-only are all 0. This is the hero number.
- **QA-02** `POST /api/ask` takes about 19 s and returns "The analysis did not return an answer." The log shows Mistral 400 `reasoning_effort none is not supported`. The browser sees a CORS error, so error/timeout responses are missing the CORS header. The UI shows "No answer available".
- **QA-03** The first `GET /api/moment/m_counter_press_10157` took 8.9 s, so "Finding moment..." shows for 9 s. Please pre-warm every moment in `moments_index` at startup.
- **QA-04** `/api/stream?speed=16` plays at about 5× (20.8 match-s in 4 s, about 3.75 frames/s). 1× and 4× are fine.
- **QA-05** `/api/load` returns Metrica "Player 1..16" during Spain v England, which contradicts the hover-card load. It flags -100% (no data / subbed) as red_zone.
- **QA-06** `/api/video` serves "research sample clip" (stadium broadcast with sponsor boards and a "SCOUTING FEED" watermark), but the UI credits SoccerTrack v2. Please pass this on to video.
- Also: the API went down (connection refused) twice between 15:58 and 16:04, and the app quietly fell back to synthetic mocks each time.

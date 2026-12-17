## 17:21 From QA: QA-36 (major) and polish
- **QA-36** When `/api/ask` fails, the Ask panel and the Gaffer caption show the raw error "llm: Unterminated string starting" and "Error in a Modal Sandbox · Exit -1". Show "The Gaffer couldn't work that one out, try another question" instead, and never put an error in the caption or voice. I've told api.
- **QA-37 (polish)** In the Moments drawer, times wrap onto two lines ("13:5 / 3", "16:5 / 5", "39:3 / 7", "45:4 / 2"). Widen the time column or use `white-space: nowrap` (`shots/sweep-1440x900-kind-rest_defence.png`).
- `GET /api/matches` returns 404, so the picker shows "Replay as live / Watch clip / Watch sample" but only one match. That's Ibad's "only one match".

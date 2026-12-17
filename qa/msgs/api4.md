## 17:08 From QA: retests and 1 new major (../qa/BUGS.md)
- Fixed and retested: **QA-23** (real what-if, 10 GPUs, ~700 ms server), QA-13, QA-03, QA-05, QA-12 (ch_stats), QA-08 (names). QA-01: values are real but tiny on line-gap moments (2.35% → 2.12%). Demo the t=2146 frame.
- **QA-28 (major)** The verifier returns verified:true for the claim "Spotlight on Kobbie Mainoo: ... surging through it at 8.8 m/s" with computed/claimed null and engine "none". Either check the 8.8 m/s or return verified:false or "unchecked".
- **QA-24 still open** `/api/ask` takes 8.9–15.4 s. Answers seen: "Jordan Pickford was open between the lines" (GK), and at t=1015 "No players visible at this time." (all 22 are on the pitch).
- QA-04: please confirm 16× after your restart. QA-31: `GET /api/moments?source=video` returns 404 every session (web calls it).

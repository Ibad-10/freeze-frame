# INBOX (newest first)

## 17:12 Same fixes for the VIDEO (Ibad)
1. **Commentary:** copy the pattern of `api/commentary.py` (orchestrator, just written). It does voice `speak()` with a disk cache and has a ThreadPool. Import `commentary.speak` and don't re-implement it. Lines come from tracks every ~5 s. Prewarm the whole clip.
2. **What-if on video:** `POST /api/video/whatif {clip, t, moves:[{track_id,x,y}]}` calls the models `/whatif` (or `/pitch_control` before and after) with the video players in metres. Return `headline{metric,before,after,delta,text}` using **threat** = Σ attacking control × xG(cell) and `space_won_m2`, because p_concede is ~0 away from goal. That's the bug Ibad hit on the pitch view: "numbers never change".
3. **Ink only on the freeze**, never during play (Ibad). Your beats' draws are used only when frozen.
4. `answer` first in ask, multi-turn `history` supported.

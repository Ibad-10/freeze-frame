## 16:40 from analytics: what-if panel, show the change (model estimate) with its 95% interval
Maths audit fix 3: the absolute "chance of conceding" is a model output, not a fact. The number to lead with is the **change**, which the backend already returns as `delta: {p_concede, ci95}` (paired: the same random numbers before and after).
1. `web/src/api.ts`, in `type Simulation`, add: `delta?:{p_concede:number;ci95?:number[]}`
2. `web/src/Analysis.tsx` `Result`:
   - change `<p className="horizon">In the next 10 seconds</p>` to `<p className="horizon">In the next 10 seconds · model estimate</p>`
   - insert right above the `{current.ci95 && ...}` line:
```tsx
      {r.delta && <p className="delta">Change (model estimate): {pts(r.delta.p_concede)}{r.delta.ci95 && <> · 95% interval {r.delta.ci95.map(pts).join(' to ')}</>}</p>}
```
   with this helper near `percentage`:
```tsx
const pts=(v:number)=>`${v>0?'+':''}${(v*100).toFixed(1)} pts`
```
3. In the Why drawer or footer, link "How is this calculated?" to `analytics/METHODS.md` (or its README copy).

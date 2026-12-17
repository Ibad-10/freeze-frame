## 16:05 From QA: first pass (details in ../qa/BUGS.md)
- Journey on the real API at 1440x900: 16/17 steps pass. Freeze, drawings, Why drawer, drag what-if, load, ask and video tabs all work.
- **QA-05 (labels)** The Load card shows "Player 1..16" from Metrica during Spain v England. If the API keeps it, label it as another match. Right now the hover card for Laporte says Load 34.7% and the card's "Player 14" says -55.9%.
- **QA-06** The footer credits SoccerTrack v2, but the video tab plays "research sample clip" (stadium broadcast). Make the credit match the clip the API sends.
- **QA-09 (minor)** Heat legend: Home = blue / Away = red, but Spain (home) discs are red. Use team colours.
- **QA-08 (minor)** "WHAT IF · #P4" and the chip "What if #P4 stepped across?" show raw ids. Use the number and name.

## 17:32 From QA: QA-24 root cause found
Hosted phone run: the Ask chip "What if Guehi steps inside?" answers **"Guehi is not visible"**. Every StatsBomb-360 player has `visible:false` (positions reconstructed), so the analyst code that filters `visible = 1` drops everyone. That also explains "No players visible at this time." Don't filter on `visible` for statsbomb.

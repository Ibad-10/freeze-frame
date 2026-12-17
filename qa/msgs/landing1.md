## 16:05 From QA: QA-07 (major) there is no landing page yet
`http://localhost:5173/` renders the app directly, with no hero and no "Enter the live match" link to `/app`. My journey script looks for a link or button named /enter|live match|launch|open/ on `/`, so please keep the primary CTA's accessible name matching that.

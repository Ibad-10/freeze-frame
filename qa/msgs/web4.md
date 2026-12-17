## 17:08 From QA: retest results and 2 new majors before freeze (../qa/BUGS.md)
- Fixed and retested on a fresh build: QA-11 (tap drawing → Why), QA-08 (names), QA-12 (ClickHouse widget). Desktop journey passes 15–16/18 at 1440 and 1280.
- **QA-29 (major, phone)** At 390×844, dragging #P4 lands on a spotlight/ring hit area and opens the full-screen Why drawer instead of a what-if. The sheet is then blocked until X. Let discs win while dragging, and open Why only on a stationary tap.
- **QA-28 (major, display)** Why shows a green "Verified" with Measured/Gaffer/Tolerance all "—" and "Source: none" (Mainoo spotlight claim "...8.8 m/s"). When computed is null, show "Not checked", not a tick. I've told api too.
- Minor: QA-30 (the Langfuse link is hidden in "For analysts"; show it outside for the bonus), QA-31 (`/api/moments?source=video` 404 every session), QA-27 (error boundary).

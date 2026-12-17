# Progress
- 16:25 Read rules, brief, the 16:24 spec, the contract and the Alfrd reference (ScreenInk, Eraser, NarrationPlayer, Rough). Installed @fontsource/caveat (roughjs was already there). Building in web/src/ink/.
- 16:32 First version written: rough.ts, geometry.ts, InkLayer.tsx (all nine kinds, word clock, eraser, pen), demo page. tsc clean for src/ink.
- 16:40 Screenshots at 1440x900 look right (all kinds, eraser, tilt, pen; 60 fps, no console errors). Added Fulham tones, videoInk() projection for the video (homography fit: mean 1 px error on the sample clip). Mount snippet posted to web/INBOX.md.
- 16:56 Added ringMetres (1.2 m rings for footage), a video demo mode (marks computed from frame 238 of the sample clip), phone-sized labels, brackets and line labels that open away from the other marks, spotlight dim moved to its own HTML layer. Told web about ringMetres.

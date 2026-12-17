# Landing research (10 minutes, 17 Dec)

Method: one headless Chromium pass (`research.mjs`) loaded each home page at 1440×900, took a top screenshot and one after a 1,800 px scroll into `shots/ref/`, and read the computed style of the first `h1`. Inspiration only. No assets, code, logos or copy were taken.

## What was measured

| Site | Hero h1 (computed) | Page |
|---|---|---|
| raycast.com | 64 px, weight 600, tracking -1.28 px, line-height 1.0 | near-black `rgb(7,8,10)`, 15,872 px tall |
| linear.app | 44 px, weight 590, tracking -0.44 px, line-height 1.0 | 8,819 px tall, dark panels with 1 px hairlines |
| vercel.com | 64 px, weight 400, tracking -3.84 px (-6%) | 5,333 px tall |
| stripe.com | 48 px, weight 300, tracking -0.96 px | 14,810 px tall |
| apple.com/iphone | 80 px, weight 600, tracking -1.2 px | 16,851 px tall |
| arc.net | 76 px, weight 600, tracking -4.3 px (-5.7%), serif display | dark `rgb(11,11,11)` |
| formula1.com | cookie wall covered the hero; visible: condensed italic section heads, dark charcoal, one red accent | 5,703 px |
| nike.com | blocked the headless browser (blank page) | not used |

## Ten moves taken

1. **The product is the hero image** (Raycast, Apple). Raycast puts one glowing object behind a centred headline and nothing else. Ours is the live pitch itself, rendered in three.js from `/mock/frames.json`, so the first thing a judge sees is the thing they are about to open.
2. **Tight negative tracking and line-height at or under 1.0 on the display size** (all seven measured between -1% and -6%). We use Barlow Condensed 800 italic, uppercase, tracking -0.02em, line-height 0.84, because condensed italic is the matchday voice (F1 section heads) and it lets the headline run far larger than the 44–80 px the SaaS pages use.
3. **One accent, used sparingly** (Raycast red, F1 red). Ours is the app's acid yellow on one word of the headline, the primary button and live values. Danger red and safe green appear only inside the pitch drawings, where they carry meaning.
4. **Near-black background, not pure black** (Raycast `rgb(7,8,10)`, Arc `rgb(11,11,11)`). We use the app's navy `#070c16` so the landing and `/app` feel like one product.
5. **A single primary action plus a quiet secondary line under the headline** (Raycast: one button, a mono hint below). Ours: "Enter the live match" filled, "Watch a moment" as a ghost button that auto-plays the freeze chapter.
6. **Floating pill nav with a hairline border and backdrop blur** (Raycast, Linear). Brand left, two anchors, one small CTA right. It stays out of the way of the pitch.
7. **Long pages built from pinned chapters** (Apple at 16,851 px, Stripe at 14,810 px). Each of our four chapters is a tall section with a sticky 100 vh stage, and scroll position drives the animation directly, so the judge controls the pace and can scrub back.
8. **Hairline panels, dim until active** (Linear's 1 px bordered cards with low-contrast content that lights on focus). Our GPU tiles, trace spans and SQL card start at about 20% and light up as the scroll reaches them.
9. **Small mono labels for technical truth** (Raycast "Install via WinGet", Linear issue ids). SQL, ids such as `#P4`, and every "example" or "synthetic" tag are set in a mono face at 11–12 px, so the honesty labels read as part of the design.
10. **Depth through light, grain and blur instead of boxes** (Raycast's lit shards, Apple product photography). Depth of field on the 3D pitch, a soft floodlight pool, a vignette and a faint static grain layer over the page.

## Things deliberately not copied
- No carousels, cookie walls, mega menus or pricing grids.
- No photography or footage. Every picture on the page is drawn from the mock data files.

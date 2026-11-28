# CI round 2: real browser and OCR regression (2026-11-28)

Run: https://github.com/shaxiaoguang123/github-home2/actions/runs/46152098392
Browser: Chromium 158.0.8127.0. Type checking, build, and the HTTP suite passed. Browser setup/login, Markdown create/preview/persistence, search, active recall, review/wrong book, guest privacy, native PDF and image OCR passed. Scan OCR assertion failed; subsequent browser scenarios were not reached.

The exact synthetic 1200 x 380 scan was reproduced locally: 144 DPI rasterization misread RAII as RAIN, while higher resolution recognized the original technical term. Change to a 300 DPI target capped at 24 million pixels and 8192 pixels per side. Actual HTTP regression suite (including both scan aspect ratios) then passed 9/9 (4.99s). No original assertions removed. CI timeout raised to 35 minutes; browser action timeout 45s, assertion timeout 15s, OCR polling deadline 180s. Correct study and import route keys for live polling.

## Actual screenshot review

Downloaded the seven screenshots from run 46152098392, artifact 15265229197, and inspected the contact sheet and detailed home, editor and question views. Editorial home, initialization form, dashboard, question library, recall, and command search are visibly rendered. Desktop home and navigation have consistent warm paper/green visual language, but initial content is empty (expected on new install). The library screenshot was captured before route fade-in completed; wait for final opacity in later captures. The editor screenshot was scrolled while filling fields, so the upper inputs were not visible; capture at scroll origin and verify sticky header/footer. Category tree density and editor layout still need improvement. This is a preliminary desktop review, not full visual or motion acceptance. Mobile/dark screenshot review remains pending.

Local Chromium 144.0.7559.96 still starts but navigation to the loopback service returns ERR_BLOCKED_BY_ADMINISTRATOR; no policy changes. GitHub Actions is the separate permitted browser test environment. Third CI run pending after this commit.

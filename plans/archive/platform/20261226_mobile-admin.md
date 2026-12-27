# Use LLM Admin from a phone

Implemented and deployed · 2026-12-26. The release covered the mobile UI only. Service, routes and network settings are unchanged.

## Goal and baseline

Open the existing admin URL from a phone, sign in when required, check engine health and send a chat without pinching or scrolling sideways. Keep the same routes and desktop experience.

Both login.html and base.html set a device-width viewport. In src/local_llm_admin/static, app.css and app.js already collapse navigation at 760 CSS pixels, enlarge many controls and stack Chat at 800 pixels. The Playwright suite in tests/browser/test_splash_ui.py checks overflow at 390 pixels on Dashboard, Models, Chat, Quality, Performance and Outputs. These are source observations. Phone reachability and browser behavior remain unverified.

## Work sequence

1. **Check access first.** On the same trusted Wi-Fi, open the existing LAN admin address on the phone and verify the expected login or Dashboard appears. Compare with a desktop using that same address. If it times out, distinguish name resolution, loopback-only binding, firewall and Wi-Fi client isolation before pursuing layout fixes. Record only sanitized results. Preserve authentication and CSRF. Any change to network exposure or live deployment needs separate review.
2. **Reproduce gaps before editing.** Run the existing browser suite with Playwright and its browser installed in the dev container. Extend the mocked tests with 320, 360 and 430 pixel widths alongside 390 and a 1440 desktop baseline. Test rotation across 760/761 pixels. Include long model names, stale status, errors and populated tables. Capture a failing case for each defect before fixing it.
3. **Prioritize everyday tasks.** Walk through login, opening both navigation levels, reading the active model and health, then sending and stopping a streaming chat. Check that the keyboard leaves the prompt and send action reachable. Verify model switching up to cancellation using mocks. Adjust shared CSS first, then affected templates or scripts only where needed. Preserve confirmations, focus and feature visibility.
4. **Check remaining screens.** Cover Images, Logs, Usage, Alerts and enabled service pages alongside the existing matrix. Wrap controls and long labels. Keep wide tables, timelines and logs scrollable inside their own panels. Check dialogs, pagination, uploads and media previews.
5. **Verify and document.** Run the browser tests explicitly and check for skips, then run pytest with the 80% coverage gate, Ruff and mypy. Document the trusted-network opening steps in README.md. Record device and browser checks separately from emulation, including any checks still pending.

## Acceptance

- No page-wide horizontal scrolling or clipped actions at the tested widths. Dense panels can scroll independently.
- Primary tap targets are at least 44 by 44 CSS pixels. Navigation, keyboard focus and dialog dismissal work in portrait and landscape.
- On a real phone, verify the access and chat flow with the software keyboard open. Check Safari on iOS and Chrome on Android where available. Record any untested platform.
- Desktop navigation, model controls and chat continue to work. If the audit passes without UI changes, retain the tests and access notes and close the plan with that finding.


## Implementation record

- [x] 🟩 The LAN root served the Dashboard from the dev container. The physical phone is a separate check.
- [x] 🟩 The default Playwright download expected a different browser revision. With the cached compatible Playwright version, all 119 baseline tests passed.
- [x] 🟩 New tests first reproduced overflowing checkpoint text and audio, small links and selectors, an obscured send action, and lost focus on cancellation. The targeted touch and dense history tests passed after the changes.
- [x] 🟩 All 128 Chromium tests and seven WebKit phone checks passed. Chromium and WebKit each passed all 42 read-only layout checks against live data at 320, 390 and 844 pixels before and after deployment.
- [x] 🟩 The first coverage run had one unrelated download checksum failure with an interrupted state. Two focused retries passed. A fresh full run passed 4,196 tests with four skips and 96.09% coverage. Ruff and mypy passed.
- [x] 🟩 Verified and backed up the three original static files before replacing app.css, chat.js and models.js. A full source sync would also have changed unrelated OCR files. The health check and byte comparisons against the served files passed.
- [x] 🟩 With the live engine ready, mobile WebKit opened Chat from the Dashboard, focused the prompt and shrank the viewport from 390 × 844 to 390 × 358. The prompt and Send remained visible. A short live request returned a nonempty answer and completion stats without horizontal overflow.
- [ ] 🟨 Real iPhone Safari access and chat with the keyboard open await confirmation. Android Chrome was unavailable. WebKit and Chromium checks used emulation.

See the [phone access steps](../../../README.md#open-the-admin-on-a-phone).

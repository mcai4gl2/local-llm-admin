# Mobile bottom navigation

Implement the approved Home, Models, Chat, Usage and More layout in the shared shell. Preserve desktop navigation, feature flags, authentication and alert semantics. A native dialog supplies focus handling for the More sheet. Keep content clear of the tab bar, safe areas and keyboard.

- Add failing touch, keyboard, overflow, badge, theme and breakpoint tests first.
- Update the template, shared styles and scripts. Document access in README.md.
- Run browser checks in Chromium and WebKit, repository gates and public scanning.
- Verify original files, back up and deploy only changed UI files, then check served assets and navigation on the LAN. Restore the backup if checks fail.

## Implementation and testing

The initial test failed on the missing tabs. A touch test also caught the sheet ignoring taps beside it in landscape. The first full Chromium run after that test exposed an intermittent Models failure. Delaying the page script reproduced a missed status notification. The first status request now starts after page scripts register their listeners.

The final Chromium run passed 132 tests. WebKit passed all 11 phone tests in the dev container. These were browser simulations. Physical Safari testing is separate. Ruff and mypy passed. The four original files on the Mac matched the previous UI release. The release checks are recorded below.

## Outcome

Deployed on 2026-12-27. The Python suite passed 4,196 tests with four skips and 96.09% coverage. The browser suites ran separately. The public scan found no hits.

Verified and backed up the shared template and three static assets. Deployed only those files. Health, rendered navigation and served asset checks passed without a service restart. Before and after deployment, WebKit and Chromium navigated all 14 routes, checked overflow and tab positioning at 320, 390 and 844 pixels, simulated keyboard resizing on Chat and checked desktop navigation at 1440 pixels. Physical iPhone behavior remains unverified.

See the [phone access guide](../../../README.md#open-the-admin-on-a-phone).

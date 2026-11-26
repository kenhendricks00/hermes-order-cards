# Changelog

## 1.1.0

- Add expandable delivery snapshots for confirmed, preparing, on the way and delivered stages. Equal milestones show reported stages, not GPS or completion estimates.
- Require an explicit tracking stage, preserve first-item quantities and escape tracking labels. Show optional observation time/source without inventing missing data.
- Compute readable Pay text on hosts without `--card` and retain a card-background fallback. Improve the phone tracking header.
- Clarify that purchase approval and optional status checks are agent instructions, not enforced gates or a tracking service. Email/SMS, browser checks and requested scheduling require separately available tools.
- Add stdlib regression tests and local Chromium phone, desktop, escaping and print checks. Refresh the tracking screenshot using labeled demo data.

## 1.0.0

- Initial purchase approval cards, address/payment pickers and placed/cancelled pills.

# Meh deal alerts

Checks meh.com and pushes an alert to your phone through the free ntfy app.

- New daily deal (just after midnight Eastern): normal alert, "Today's Meh deal".
- Deal changes at any other time (Meh-a-thon): urgent, loud alert, "MEH-A-THON: new item!".
- Tap the alert to open the deal.

## On/off switches

`settings.json` turns features on and off: `mehathon_alerts` (loud alert for each extra Meh-a-thon item), `toy_alerts` (Slickdeals/SideDeal/Woot keyword alerts) and `check_every_minutes`. As of Dec 29, 2026 only the daily Meh deal is on. Edit the file on GitHub and set a switch to `true` to turn it back on.

## Toy deal alerts

New deals on Slickdeals (front page, popular and hot deals), SideDeal and Woot alert you (high priority, gift icon) when the title matches a line in `keywords.txt`. Edit that file on GitHub to change what you watch; the change is tested right away.

## Phone setup (2 minutes)
1. Install **ntfy** (App Store or Google Play). No account needed.
2. Tap **+**, subscribe to your topic name (stored here only as the NTFY_TOPIC secret) (keep it secret; anyone with the name can see or send alerts).
3. iPhone: allow notifications. Android: in the topic's settings, set urgent alerts to override Do Not Disturb if you want them even at night.

## Run it
- GitHub Actions: put `meh_tracker.py` and `.github/workflows/meh.yml` in a repo and add the repo secret `NTFY_TOPIC` (and optionally `MEH_API_KEY`).
- Any computer that stays on: `NTFY_TOPIC=your-topic LOOP_SECONDS=120 python3 meh_tracker.py`

Data source: the Meh API if `MEH_API_KEY` is set (get one at https://meh.com/api), else https://meh.com/deals.rss, else the meh.com page.

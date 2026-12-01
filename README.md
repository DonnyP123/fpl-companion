# FPL Companion

A personal Fantasy Premier League app for **Southgate of Hormuz**. It runs for free on GitHub:

- **Twice a day** (08:30 and 20:30 Bahrain time), and whenever you tap ↻ in the app, a GitHub Action pulls FPL data, runs the analysis, sends any notifications and publishes the app.
- **The app** is a web app you add to your iPhone Home Screen. It works like a normal app, including push notifications.

## What it does

| Tab | What's on it |
| --- | --- |
| Home | Flagged price alerts for your players and suggested buys, this week's suggested transfers and captain, the rivals table, recent alerts |
| My team | Squad with projected points (xP) and fixtures, transfer options ranked by xP gain, chip planner (doubles and blanks), what rivals own that you don't |
| Stats | Every player's xG, xA, xGI and xGC per 90, plus over/underperformance (G−xG); team xG and xGA per match with upcoming fixtures |
| Prices | Your players and suggested buys first, then the top risers and fallers, plus confirmed changes |
| Rivals | Combined table for you and your six rivals (live during gameweeks), each rival's week-by-week log, predicted moves before the deadline, full mini-league tables |

**Notifications:** a player you own or are told to buy is close to a price change; a confirmed change; the deadline is within 24h or 12h (with your suggested moves); and a summary of rivals' moves after each deadline. Quiet hours are 01:00–08:00 Bahrain time, but deadline reminders and likely price changes always come through.

## One-time setup (about 10 minutes, all doable on iPhone in Safari)

1. **Create the repo.** Sign in at github.com and create a **public** repository called `fpl-companion`. Upload all the files from this folder, keeping the folder structure, including the hidden `.github` folder.
2. **Let the workflow save data.** Go to Settings → Actions → General → Workflow permissions, choose **Read and write permissions**, then Save.
3. **Turn on Pages.** Go to Settings → Pages → Build and deployment → Source, and choose **GitHub Actions**.
4. **Run it once.** Open the Actions tab, enable workflows if asked, then choose **Update FPL data** → **Run workflow**. It takes about a minute.
5. **Install the app.** In Safari, open `https://<your-username>.github.io/fpl-companion/`, tap **Share → Add to Home Screen**, and open it from the Home Screen from now on.

### Turn on notifications

1. In Safari, open `https://<your-username>.github.io/fpl-companion/setup.html` and tap **Generate keys**.
2. On GitHub, go to Settings → Secrets and variables → Actions:
   - **Variables** tab → New variable: `VAPID_PUBLIC_KEY` = the public key.
   - **Secrets** tab → New secret: `VAPID_PRIVATE_KEY` = the private key.
   - Optional: add a variable `VAPID_SUBJECT` = `mailto:you@example.com`.
3. Run the workflow again (Actions → Update FPL data → Run workflow).
4. Open the app **from the Home Screen** → ⚙ → **Enable notifications** → Allow → **Copy**.
5. Back on GitHub, add a secret `PUSH_SUBSCRIPTION` and paste in what you copied.

That's it. You need iOS 16.4 or later.

## Update now button

Tap ↻ in the app to run an update straight away. The first time, it asks for a GitHub key: create one at github.com/settings/personal-access-tokens/new with access to only this repository and **Actions: Read and write**. The key is stored only on your phone.

## Changing things

Edit `config.json`: your team ID, leagues, the six rivals, how many gameweeks to project, and notification settings. Changes take effect on the next run.

## How the numbers work

- **xP (projected points):** each player's xG and xA per 90, adjusted for opponent strength (team xG and xGA per match) and home advantage. It also counts clean-sheet chance, DefCon chance, saves, bonus rate and availability (injury and suspension news), then sums the next 5 GWs with later weeks weighted less. Code: `pipeline/model.py`.
- **Transfers:** tests every single swap and the best pairs within your budget and the 3-per-club limit, scoring the best XI plus captain over 5 GWs. A hit costs 4 points, and a banked free transfer is worth about 1.5 xP. Code: `pipeline/advisor.py`.
- **Chips:** finds doubles and blanks from the fixture list and points each remaining chip at the best week. It also previews the second set (GW20–38) while the first is still live.
- **Prices:** FPL doesn't publish its formula. The app tracks each player's net transfers since their last change, at each run, and compares that with a threshold that grows with ownership. The threshold recalibrates itself every time it sees a real change. Give it a few days to warm up. The 20:30 run is the one that warns you before the overnight price changes. Code: `pipeline/prices.py`.
- **Rivals' predicted moves:** each rival's injured, suspended, falling-price and blanking players, paired with the best-value replacement most managers are buying. Rivals' real moves stay hidden until the deadline passes, then appear in their weekly log.

## Running it yourself

```
pip install -r requirements.txt
python pipeline/run.py --out site/data --state state/state.json --dry-run
cp -r web/. site/ && python -m http.server -d site
```

Tests use a fake copy of the FPL API: `python tests/make_fixtures.py /tmp/fx && FPL_FIXTURE_DIR=/tmp/fx python pipeline/run.py --dry-run --out /tmp/out --state /tmp/state.json`.

## Notes

- The FPL API is unofficial and can change, usually between seasons. If a run fails, the Actions tab shows why, and the app keeps showing the last good data.
- GitHub can pause scheduled workflows on repos with no activity for 60 days. The twice-daily data commits should keep it active, but if it ever stops, re-enable it in the Actions tab.

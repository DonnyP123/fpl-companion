"""Build one self-contained GitHub workflow file with the whole app embedded in it.

Handy when you can only paste one file into GitHub (e.g. from an iPhone).
    python tools/build_single_file.py OUT.yml
"""
import base64
import io
import os
import sys
import tarfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INCLUDE = ["pipeline", "web", "config.json", "requirements.txt"]

TEMPLATE = """# FPL Companion - the whole app lives in this one file.
# Paste it into your repo at .github/workflows/update.yml. Twice a day (and on demand) it unpacks the app,
# pulls FPL data, sends alerts and publishes the site to GitHub Pages.
# To change your settings, add a config.json file at the top of the repo (optional).
name: Update FPL data

on:
  schedule:
    - cron: "30 5,17 * * *"   # 08:30 and 20:30 Bahrain time
  workflow_dispatch: {{}}

permissions:
  contents: write
  pages: write
  id-token: write

concurrency:
  group: update
  cancel-in-progress: false

jobs:
  update:
    runs-on: ubuntu-latest
    timeout-minutes: 20
    environment:
      name: github-pages
      url: ${{{{ steps.deploy.outputs.page_url }}}}
    steps:
      - uses: actions/checkout@v4

      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"

      - name: Unpack app
        run: |
          mkdir -p "$RUNNER_TEMP/app"
          base64 -d > "$RUNNER_TEMP/app.tar.xz" <<'BUNDLE'
{bundle}
          BUNDLE
          tar -xJf "$RUNNER_TEMP/app.tar.xz" -C "$RUNNER_TEMP/app"
          if [ -f config.json ]; then cp config.json "$RUNNER_TEMP/app/config.json"; fi
          pip install -q -r "$RUNNER_TEMP/app/requirements.txt"

      - name: Pull FPL data, analyse, send alerts
        env:
          VAPID_PRIVATE_KEY: ${{{{ secrets.VAPID_PRIVATE_KEY }}}}
          PUSH_SUBSCRIPTION: ${{{{ secrets.PUSH_SUBSCRIPTION }}}}
          VAPID_PUBLIC_KEY: ${{{{ vars.VAPID_PUBLIC_KEY }}}}
          VAPID_SUBJECT: ${{{{ vars.VAPID_SUBJECT }}}}
        run: python "$RUNNER_TEMP/app/pipeline/run.py" --config "$RUNNER_TEMP/app/config.json" --out site/data --state state/state.json

      - name: Save tracking state
        run: |
          git config user.name "fpl-bot"
          git config user.email "fpl-bot@users.noreply.github.com"
          git add state/state.json
          git diff --cached --quiet || git commit -m "Update state $(date -u +%FT%H:%M)"
          git push || (git pull --rebase && git push)

      - name: Assemble site
        run: cp -r "$RUNNER_TEMP/app/web/." site/

      - uses: actions/upload-pages-artifact@v3
        with:
          path: site

      - id: deploy
        uses: actions/deploy-pages@v4
"""


def main():
    out = sys.argv[1]
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:xz") as tar:
        for name in INCLUDE:
            tar.add(os.path.join(ROOT, name), arcname=name,
                    filter=lambda ti: None if "__pycache__" in ti.name else ti)
    b64 = base64.b64encode(buf.getvalue()).decode()
    lines = "\n".join("          " + b64[i:i + 76] for i in range(0, len(b64), 76))
    with open(out, "w") as f:
        f.write(TEMPLATE.format(bundle=lines))
    print(f"wrote {out} ({os.path.getsize(out) // 1024} KB)")


if __name__ == "__main__":
    main()

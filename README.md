<img src="kiln_ledger/logo.png" alt="Kiln Ledger logo: a fired witness cone drawn on a ledger page" width="250" height="100">

# Kiln Ledger: Kiln Firing Log for Home Assistant

Kiln Ledger is a self-hosted **pottery kiln firing log for Home Assistant OS**. Save Orton witness cone photos with the firing date, kiln, optional firing schedule, and notes. Look up previous firings across multiple kilns without sorting through physical cone packs or a phone’s photo library.

[![Add the Kiln Ledger app repository to Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fldab%2Fkiln-ledger)
[![GitHub Actions CI](https://github.com/ldab/kiln-ledger/actions/workflows/ci.yml/badge.svg)](https://github.com/ldab/kiln-ledger/actions/workflows/ci.yml)

![Kiln Ledger firing history with witness cone photos, kiln names and schedules (illustrative data)](docs/assets/firing-history.png)

## What it does

- A compact firing history, with **List** and **Photos** views and a filter by kiln.
- Reusable kiln and schedule choices. Schedule and notes are optional; changing a future schedule doesn’t rewrite your firing history.
- Cone photo uploads from your phone, including HEIC. Photos are compressed where the browser supports it and stored as JPEGs.
- One local SQLite file for firing records and photos. No separate account, service, or subscription.

Kiln Ledger is a **logbook**, not a kiln controller or a temperature monitor.

## Install on Home Assistant OS

Requires Home Assistant OS on **amd64** or **aarch64**. Kiln Ledger is a Home Assistant app (formerly called an add-on), not a HACS integration.

1. Click the **Add repository** badge above and confirm in Home Assistant. Alternatively, open **Settings → Apps → Install app → ⋮ → Repositories** and add https://github.com/ldab/kiln-ledger. Older versions label these menus **Add-ons** and **Add-on Store**.
2. Open **Kiln Ledger** in the app store, then select **Install** and **Start**. The first install builds the app on your Home Assistant host.
3. Select **Open Web UI**. Turn on **Show in sidebar** if you want quick access.
4. Choose **Log firing → Add kiln**, then record your first firing.

Once installed from this repository, update it from the Home Assistant app page when a new version appears. No Samba copy is required.

### Already using a local install?

Home Assistant treats an app installed from a repository as a separate instance from a copy installed through Samba or SSH. Your existing records **do not move automatically**. If you have data in the local install, keep it installed and back it up before trying the repository version. Do not uninstall the original until you’ve verified your data in the new instance.

## Backups and privacy

Records and photos are stored in the app’s private `/data/kiln-ledger.sqlite3` file. Include **Kiln Ledger** in your Home Assistant backups, not just the **Local apps** source folder. The app does not send records or photos to GitHub or another service.

## Report a problem or contribute

- [Open an issue](https://github.com/ldab/kiln-ledger/issues/new/choose) for a bug or feature request. For installation problems, include the app version and a short, redacted log excerpt.
- Run the app locally with Python 3.12:

      python3 -m venv .venv
      . .venv/bin/activate
      pip install -r kiln_ledger/requirements.txt
      python -m unittest discover -s tests -v
      flask --app 'kiln_ledger.app:create_app("./local-data", False)' run

  Open http://127.0.0.1:5000. The development server is for local testing, not network access. For Home Assistant development, copy only the `kiln_ledger` folder into the host’s `local_apps` share (also called `addons`), then install the local app.
- See the [app changelog](kiln_ledger/CHANGELOG.md) for what changed.

## License

Copyright © 2026 Leonardo Bispo. Kiln Ledger is licensed under the [WTFPL, version 2](LICENSE). Third-party dependencies retain their own licenses.

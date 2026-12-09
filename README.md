# Kiln Ledger: Kiln Firing Log for Home Assistant

Log pottery kiln firings with a witness cone photo, date, and kiln. Add a cone, reusable firing schedule, energy usage in kWh, or notes when you need them. Data stays on your Home Assistant instance.

## Install on Home Assistant OS

1. [Add the Kiln Ledger repository to Home Assistant](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fldab%2Fkiln-ledger) and confirm. To do it manually, go to **Settings → Apps → Install app → ⋮ → Repositories** and add `https://github.com/ldab/kiln-ledger`.
2. Find **Kiln Ledger** in the app store, then select **Install** and **Start**.
3. Select **Open Web UI**. For quick access, enable **Show in sidebar**.

Requires Home Assistant OS on **amd64** or **aarch64**. It’s an app (formerly called an add-on), not a HACS integration.

## Log a firing

Select **Log firing**, choose a kiln and firing date, then select **Save firing**. To save a new kiln, choose **Add kiln…** at the bottom of the kiln dropdown. **Schedule, energy used (kWh), and notes are optional.** Choose **Add schedule…** in the schedule dropdown to save a reusable firing program.

You can attach an Orton witness cone photo when you log the firing or choose **Edit** in history to add it later.

Choose **List** for the most compact history, **Cards** for slightly larger thumbnails, or **Grid** for the largest pictures. Choose a kiln, a cone, or both to compare matching firings over time. **Manage** lets you rename kilns and edit saved schedules.

<img src="docs/assets/firing-history.png" width="640" alt="Example Kiln Ledger history showing witness cone photos for two kilns">

## Updates and backups

- **Updates:** Install new versions from the app’s page in Home Assistant. No Samba copy needed for a repo install.
- **Backups:** Include **Kiln Ledger** under **Apps** to save your records and photos. The separate **Local apps** folder is only the app source.
- **Switching from a local install:** The repository install does not automatically import the local copy’s records. Back up the local app and keep it installed until you’ve verified any data you want to keep.

Kiln Ledger stores records and photos in SQLite on your host. It doesn’t monitor or control the kiln.

## Help and development

[Home Assistant quick-start](kiln_ledger/DOCS.md) · [Report a problem](https://github.com/ldab/kiln-ledger/issues/new/choose) · [Changelog](kiln_ledger/CHANGELOG.md) · [CI checks](https://github.com/ldab/kiln-ledger/actions/workflows/ci.yml)

To develop locally with Python 3.12:

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r kiln_ledger/requirements.txt
python -m unittest discover -s tests -v
flask --app 'kiln_ledger.app:create_app("./local-data", False)' run
```

Open `http://127.0.0.1:5000`. The development server is for local testing only.

## License

Copyright © 2026 Leonardo Bispo. Kiln Ledger is licensed under the [WTFPL, version 2](LICENSE). Third-party dependencies retain their own licenses.

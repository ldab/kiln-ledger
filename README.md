# Kiln Ledger

History opens in a compact list. Use **Photos** for larger images or
**Log firing** to open the entry form.

A small firing log for Home Assistant OS. Save an Orton witness cone photo with
the firing date, kiln, schedule actually used, and optional notes. Browse firing
history by kiln. Add reusable kilns and schedules from the log form.
Choosing a schedule is optional. The schedule is text stored with each firing, so it never changes
because a controller program was renamed or edited.

Kiln Ledger uses one local SQLite file for everything, including the photos.
It doesn't connect to or control a kiln, and has no separate login, cloud account,
inventory, or recipe management.

## Install on Home Assistant OS

Supported architectures: amd64 and aarch64. This is a Supervisor-managed app
(formerly an add-on), not a HACS integration.

- **If this repository is publicly readable:** Go to **Settings → Apps → Install
  app → ⋮ → Repositories**, add https://github.com/ldab/kiln-ledger, then
  install **Kiln Ledger**. On older releases look for **Add-ons** and **Add-on Store**.
- **If the repository is private:** Copy the `kiln_ledger` folder, including its
  Dockerfile and subfolders, to `/addons/kiln_ledger` on your Home Assistant
  host (for example via the Samba share named `addons`). Reload the app store
  and install **Kiln Ledger** under **Local apps**.

Start the app and choose **Open Web UI**. You can also enable **Show in sidebar**.
No app configuration is required.

## Try it locally

Use Python 3.12. This mode binds to loopback only; don't expose the development
server on your network.

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r kiln_ledger/requirements.txt
python -m unittest discover -s tests -v
flask --app 'kiln_ledger.app:create_app("./local-data", False)' run
```

Open http://127.0.0.1:5000. The installed app stores its data in
`/data/kiln-ledger.sqlite3`. Include Kiln Ledger in Home Assistant backups;
the database contains the photos as well as the entries. Photos are reduced before upload when supported by the browser. The server
stores JPEGs up to 1,600 pixels on the longest side without camera metadata.

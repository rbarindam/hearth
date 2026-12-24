# Hearth

Hearth is a local, single-page home inventory app. It uses only the Python standard library and stores its JSON database and ordinary image files in one folder. The interface follows the supplied indigo and lavender preview.

## Start Hearth on macOS

Double-click `start.command`. The launcher keeps inventory data in `~/Library/Mobile Documents/com~apple~CloudDocs/Home Inventory/`, starts the server on `localhost:8765`, and opens the app in your default browser. Running it again reuses an already-running server.

To launch it with Shortcuts, create a Shortcut with **Run Shell Script** and enter:

```sh
"/absolute/path/to/hearth/start.command"
```

The script exits after starting the local server and opening the browser, so the Shortcut is not held open. The server log and PID file are in the iCloud app folder. To stop Hearth, terminate the PID shown in `hearth.pid` or use Activity Monitor.

For development, set `HEARTH_HOME` to a disposable folder before calling `start.command`; that folder becomes the app root. The app has no build or install step.

## Data and backups

`data/inventory.json` is the only structured database. Images are ordinary files in `media/items/` and items refer to them by relative URL. Use **Export** for a portable JSON copy, **Import JSON** to validate and replace the current database (after confirmation), and **Download full backup** to save a ZIP containing the database and media. Multiple renewal, warranty, or maintenance entries can be entered one per line as `Name | YYYY-MM-DD`. Keep a backup before importing or editing data from multiple devices. Hearth stops reads and writes when it finds an iCloud conflict or incomplete inventory file, so review those files before continuing. Only run one Hearth server at a time because iCloud Drive does not merge simultaneous JSON edits.

The repository ignores `data/`, `media/`, backups, logs, and PID files so personal inventory details and images are not committed. Inventory management works locally through the UI.

## Files

- `index.html` — single-page application shell
- `assets/style.css`, `assets/app.js` — styling and UI behaviour
- `server.py` — local API and atomic JSON writes
- `start.command` — macOS and Shortcuts launcher

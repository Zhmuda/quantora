"""Wait up to 15 minutes for an existing analysis before a deployment."""
import json
import re
import subprocess
import time
import urllib.error
import urllib.request

base = "http://127.0.0.1:8010/api/"
for _ in range(180):
    try:
        with urllib.request.urlopen(base + "deployment-status", timeout=5) as response:
            busy = json.load(response)["busy"]
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            raise
        log = subprocess.run(["docker", "logs", "quantora-backend-1"],
                             capture_output=True, text=True, check=True)
        ids = set(re.findall(r"GET /api/jobs/([\w-]+)", log.stdout + log.stderr))
        busy = False
        for key in ids:
            try:
                with urllib.request.urlopen(base + "jobs/" + key, timeout=5) as response:
                    busy |= json.load(response)["state"] == "running"
            except urllib.error.HTTPError as err:
                if err.code != 404:
                    raise
        # Legacy scheduled/manual experiments also write their in-flight state.
        import sqlite3
        from pathlib import Path
        path = Path("/opt/quantora/.local/paper.sqlite3")
        if path.exists():
            with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as db:
                for table in ("trials", "manual_items"):
                    if db.execute("SELECT 1 FROM sqlite_master WHERE name=?", (table,)).fetchone():
                        busy |= bool(db.execute(
                            f"SELECT 1 FROM {table} WHERE state IN ('queued','scan','debate') LIMIT 1"
                        ).fetchone())
    if not busy:
        break
    time.sleep(5)
else:
    raise SystemExit("Active analysis did not finish. Deployment cancelled.")

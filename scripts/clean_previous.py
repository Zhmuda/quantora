"""Delete this rollout's backup and its immediate predecessor after success."""
import re
import shutil
import subprocess
import sys
from pathlib import Path

sha, previous, backup, old_image = sys.argv[1:]
if not re.fullmatch(r"[0-9a-f]{40}", sha):
    raise SystemExit("Unsafe cleanup target")
root = Path("/opt/quantora")
if (root / "current").resolve() != root / "releases" / sha:
    raise SystemExit("Unsafe cleanup target")
running = subprocess.check_output(
    ["docker", "inspect", "-f", "{{.Config.Image}}", "quantora-backend-1"], text=True).strip()
if running != "quantora-release:" + sha:
    raise SystemExit("Unsafe cleanup target")
saved = Path(backup)
if saved.parent != root / "backups":
    raise SystemExit("Unsafe cleanup target")
if not re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-" + sha, saved.name):
    raise SystemExit("Unsafe cleanup target")
if saved.is_symlink():
    raise SystemExit("Unsafe cleanup target")
if previous:
    old = Path(previous)
    if (old.parent != root / "releases" or not re.fullmatch(r"[0-9a-f]{40}", old.name)
            or old.name == sha or old.is_symlink() or old_image != "quantora-release:" + old.name):
        raise SystemExit("Unexpected previous release")
elif old_image not in ("quantora-backend", "quantora-backend:latest"):
    raise SystemExit("Unknown legacy image")
if subprocess.run(["docker", "image", "inspect", old_image],
                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0:
    subprocess.run(["docker", "image", "rm", old_image], check=True)
if previous:
    shutil.rmtree(old)
for name in ("nginx", "index.html", "legacy-compose.yaml", "sqlite.tar.gz", "postgres.dump"):
    (saved / name).unlink(missing_ok=True)
saved.rmdir()

"""Delete this rollout's backup and its immediate predecessor after success."""
import re
import shutil
import subprocess
import sys
from pathlib import Path

sha, previous, backup = sys.argv[1:]
assert re.fullmatch(r"[0-9a-f]{40}", sha)
root = Path("/opt/quantora")
assert (root / "current").resolve() == root / "releases" / sha
running = subprocess.check_output(
    ["docker", "inspect", "-f", "{{.Config.Image}}", "quantora-backend-1"], text=True).strip()
assert running == "quantora-release:" + sha
saved = Path(backup)
assert saved.parent == root / "backups"
assert re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-" + sha, saved.name)
assert not saved.is_symlink()
# The exit handler still needs nginx until it restores the original configuration.
for item in saved.iterdir():
    if item.name != "nginx" and item.is_file() and not item.is_symlink():
        item.unlink()
if previous:
    old = Path(previous)
    if old.parent == root / "releases" and re.fullmatch(r"[0-9a-f]{40}", old.name) and old.name != sha and not old.is_symlink():
        subprocess.run(["docker", "image", "rm", "quantora-release:" + old.name], check=True)
        shutil.rmtree(old)

"""Create a small, explicitly synthetic repository; never reuse user source."""

import os
import subprocess
from pathlib import Path

from .errors import FixmarkError

FILES = {
    ".gitignore": "._*\n.DS_Store\n",
    "leases.py": '''class Lease:
    def __init__(self):
        self.value = 42
        self.closed = False


def lease_acquire():
    """Return a new owned lease. Caller must eventually release it."""
    return Lease()


def lease_release(item):
    """Release the caller's owned lease exactly once."""
    if item.closed:
        raise RuntimeError("already released")
    item.closed = True
''',
    "checks.py": '''def can_use(item, enabled):
    # Pure state check: this helper neither releases nor stores the lease.
    return enabled and not item.closed
''',
    "reader.py": '''from leases import lease_acquire, lease_release


def read():
    item = lease_acquire()
    return item.value
''',
    "writer.py": '''from leases import lease_acquire, lease_release
from checks import can_use


def write(enabled):
    item = lease_acquire()
    if not can_use(item, enabled):
        return None
    try:
        return item.value
    finally:
        lease_release(item)
''',
    "checker.py": '''from leases import lease_acquire, lease_release
from checks import can_use


def check(enabled):
    item = lease_acquire()
    try:
        if not can_use(item, enabled):
            return None
        return item.value
    finally:
        lease_release(item)
''',
    "session.py": '''from leases import lease_acquire, lease_release

_active = None


def start():
    global _active
    if _active is not None:
        raise RuntimeError("already started")
    _active = lease_acquire()


def stop():
    global _active
    if _active is not None:
        lease_release(_active)
        _active = None
''',
}

FIXED_READER = '''from leases import lease_acquire, lease_release


def read():
    item = lease_acquire()
    try:
        return item.value
    finally:
        lease_release(item)
'''


def _git(root, *args):
    # Fixture identities, dates and config must not depend on the caller's Git
    # environment. Do not write global config or inherit external Git directories.
    environment = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
    environment.update({
        'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_ATTR_NOSYSTEM': '1',
        'GIT_AUTHOR_NAME': 'Fixmark Demo', 'GIT_AUTHOR_EMAIL': 'demo@fixmark.invalid',
        'GIT_COMMITTER_NAME': 'Fixmark Demo', 'GIT_COMMITTER_EMAIL': 'demo@fixmark.invalid',
        'GIT_AUTHOR_DATE': '2000-01-01T00:00:00+0000',
        'GIT_COMMITTER_DATE': '2000-01-01T00:00:00+0000',
    })
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "-c", "core.hooksPath=/dev/null", "-c",
             "commit.gpgsign=false", '-c', 'core.autocrlf=false',
             '-c', 'core.excludesFile=' + os.devnull,
             '-c', 'core.attributesFile=' + os.devnull, *args],
            env=environment, capture_output=True, timeout=30, check=True,
        )
        return result.stdout.decode().strip()
    except (OSError, subprocess.SubprocessError) as exc:
        raise FixmarkError("Could not create synthetic Git fixture; check Git and destination permissions.") from exc


def create_demo(path):
    path = Path(path).expanduser().resolve()
    if path.exists() and (not path.is_dir() or any(path.iterdir())):
        raise FixmarkError("Demo requires a new or empty directory; existing contents are preserved.")
    path.mkdir(parents=True, exist_ok=True)
    _git(path, "init", "--template=", "--object-format=sha1", "-b", "demo")
    for name, code in FILES.items():
        (path / name).write_text(code, encoding="utf-8")
    _git(path, "add", "--all")
    _git(path, "-c", "user.name=Fixmark Demo", "-c", "user.email=demo@fixmark.invalid",
         "commit", "-m", "Synthetic source for an explicit lease API")
    (path / "reader.py").write_text(FIXED_READER, encoding="utf-8")
    _git(path, "add", "reader.py")
    _git(path, "-c", "user.name=Fixmark Demo", "-c", "user.email=demo@fixmark.invalid",
         "commit", "-m", "Balance reader's successful lease_acquire with lease_release on every exit")
    return {"repo": str(path), "fix_commit": _git(path, "rev-parse", "HEAD"),
            "fixture": "synthetic; demonstrates plumbing, not model generalization"}

"""Replay missed 07:00 Berlin runs from explicitly dated synthetic snapshots."""
import argparse
import base64
import fcntl
from datetime import date, datetime, timedelta
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

import digest
import window


MARK = b"\n<!-- synthetic-batch-v1 "


def _encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def _current(path, day):
    if path.is_symlink():
        raise ValueError("refusing output link")
    if not path.exists():
        return None
    html, sep, trailer = path.read_bytes().rpartition(MARK)
    if not sep or not trailer.endswith(b" -->\n"):
        raise ValueError("unrecognized edition")
    meta = json.loads(base64.b64decode(trailer[:-5], validate=True))
    if (set(meta) != {"day", "complete", "gaps", "following_complete", "accounts", "posts", "html"}
            or type(meta["complete"]) is not bool or meta["day"] != day
            or meta["html"] != sha256(html).hexdigest()):
        raise ValueError("existing edition changed")
    return meta


def _publish(path, html, meta):
    # Keep the checkpoint in the same file so a reader can never see a
    # corrected body with an old status or vice versa.
    tmp = NamedTemporaryFile(dir=path.parent, delete=False)
    try:
        with tmp:
            tmp.write(html + MARK + base64.b64encode(_encode(meta)) + b" -->\n")
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def _report(day, action, state):
    return dict(day=day, action=action, complete=bool(state and state["complete"]),
                gaps=state["gaps"] if state else [],
                following_complete=bool(state and state["following_complete"]))


def _day(day, source, path, old):
    file = source / (day + ".json")
    if file.is_symlink():
        raise ValueError("refusing input link")
    if not file.exists():
        return _report(day, "missing", old)
    snapshot = json.loads(file.read_text(encoding="utf-8"))
    if not isinstance(snapshot, dict) or snapshot.get("synthetic") is not True or snapshot.get("day") != day:
        raise ValueError("expected synthetic snapshot for filename day")
    result = digest.edition(snapshot, day)
    html = digest.render(result).encode()
    meta = {k: result[k] for k in ("day", "complete", "gaps", "following_complete")}
    meta["accounts"] = sorted({a["handle"] for a in snapshot["accounts"]})
    # A late page can change engagement counts but must preserve prior content.
    meta["posts"] = sorted(sha256(_encode({k: p[k] for k in ("id","at","kind","text","handle")})).hexdigest()
                           for t in result["topics"] for p in t["posts"])
    meta["html"] = sha256(html).hexdigest()
    if old == meta:
        return _report(day, "unchanged", old)
    if old:
        if old["complete"] or not meta["complete"]:
            raise ValueError("only partial-to-full corrections are accepted")
        if any(not set(old[key]) <= set(meta[key]) for key in ("accounts", "posts")):
            raise ValueError("correction drops accounts or previously observed posts")
    _publish(path, html, meta)
    return _report(day, "corrected" if old else "written", meta)


def run(start, now, snapshots, out):
    """Revisit all due days. An invalid day cannot erase or block other days."""
    first = date.fromisoformat(start)
    if first.isoformat() != start:
        raise ValueError("expected YYYY-MM-DD")
    last = date.fromisoformat(window.due(now, set()))
    source, out = Path(snapshots), Path(out)
    if out.is_symlink() or source.resolve() == out.resolve():
        raise ValueError("use a separate private output directory")
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    reports = []
    fd = os.open(out / ".batch.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "r+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for offset in range((last - first).days + 1):
            day = (first + timedelta(days=offset)).isoformat()
            path = out / (day + ".html")
            old = None
            try:
                old = _current(path, day)
                reports.append(_day(day, source, path, old))
            except (ValueError, KeyError, TypeError, AttributeError, OverflowError, OSError) as exc:
                reports.append(dict(_report(day, "rejected", old), error=str(exc)))
    return reports


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", required=True)
    parser.add_argument("--now", required=True, type=lambda s: datetime.fromisoformat(s.replace("Z", "+00:00")))
    parser.add_argument("--snapshots", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    try:
        rows = run(args.start, args.now, args.snapshots, args.out)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(rows, indent=2))
    raise SystemExit(int(any(r["action"] in ("missing", "rejected") or not r["complete"] for r in rows)))

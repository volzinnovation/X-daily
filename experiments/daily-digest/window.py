"""Pure Berlin calendar and coverage rules for synthetic daily digests."""

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo


BERLIN = ZoneInfo("Europe/Berlin")
DAY = timedelta(days=1)


def due(now, done):
    """Return only the latest scheduled issue, even after a late startup."""
    if now.utcoffset() is None:
        raise ValueError("now must include a time zone")
    local = now.astimezone(BERLIN)
    issue = local.date() - (DAY if local.hour >= 7 else 2 * DAY)
    key = issue.isoformat()
    return None if key in done else key


def _midnight(day):
    return datetime.combine(day, time.min, tzinfo=BERLIN).astimezone(timezone.utc)


def _count(record, field):
    value = record.get(field)
    if value is not None and (type(value) is not int or not 0 <= value <= 2**53 - 1):
        raise ValueError(f"{field} must be a nonnegative safe integer or null")
    return value


def _post(raw, handle, followers):
    if not isinstance(raw, dict) or not all(
        isinstance(raw.get(k), str) for k in ("id", "at", "kind", "text")
    ):
        raise ValueError("missing or malformed post fields")
    if not raw["id"].strip() or raw["kind"] not in ("post", "reply", "quote", "repost"):
        raise ValueError("invalid post identity or kind")
    stamp = raw["at"]
    instant = datetime.fromisoformat(stamp[:-1] + "+00:00" if stamp.endswith("Z") else stamp)
    if instant.utcoffset() is None:
        raise ValueError("post timestamp must include a time zone")
    post = {k: raw[k] for k in ("id", "at", "kind", "text")}
    post.update(handle=handle, likes=_count(raw, "likes"), followers=followers)
    return instant.astimezone(timezone.utc), post


def collect(snapshot, day):
    """Collect [midnight, next midnight), counting duplicate deliveries inside it.

    An explicit empty list can establish silence. Missing pages or any degraded
    status leave a gap even if another page for the account was successful.
    Completeness is relative to the supplied synthetic following manifest.
    """
    if snapshot.get("synthetic") is not True:
        raise ValueError("synthetic snapshots only")
    accounts = snapshot.get("accounts")
    following = snapshot.get("following_complete", False)
    if not isinstance(accounts, list) or type(following) is not bool:
        raise ValueError("invalid following manifest")
    target = date.fromisoformat(day)
    if day != target.isoformat():
        raise ValueError("expected YYYY-MM-DD")
    start, end = _midnight(target), _midnight(target + DAY)

    handles, gaps, active = set(), set(), set()
    seen, selected = {}, []
    duplicates = 0
    for account in accounts:
        handle = account.get("handle")
        status = account.get("status")
        if not isinstance(handle, str) or not handle.strip() or "@" in handle:
            raise ValueError("expected a bare account handle")
        if status not in ("ok", "partial", "unavailable"):
            raise ValueError("invalid account status")
        followers = _count(account, "followers")
        handles.add(handle)
        posts = account.get("posts")
        if status != "ok" or posts is None:
            gaps.add(handle)
        if posts is None:
            continue
        if not isinstance(posts, list):
            raise ValueError("expected a list of posts")
        for raw in posts:
            instant, post = _post(raw, handle, followers)
            key = post["id"]
            if key in seen:
                if seen[key] != post:
                    raise ValueError(f"conflicting post ID {key}")
                if start <= instant < end:
                    duplicates += 1
                continue
            seen[key] = post
            if start <= instant < end:
                selected.append((instant, key, post))
                active.add(handle)

    return {
        "posts": [post for _, _, post in sorted(selected)],
        "complete": following and not gaps,
        "covered": len(handles - gaps),
        "total": len(handles),
        "gaps": sorted(gaps),
        "quiet": sorted(handles - gaps - active),
        "duplicates": duplicates,
        "hours": (end - start) // timedelta(hours=1),
        "following_complete": following,
    }

import unittest
from copy import deepcopy
from datetime import datetime

from window import collect, due


DAY = "2026-12-26"


def post(key, stamp="2026-12-26T12:00:00Z", kind="post"):
    return {"id": key, "at": stamp, "kind": kind, "text": "Synthetic example"}


def page(handle, *posts, status="ok"):
    return {"handle": handle, "status": status, "posts": list(posts)}


def fixture(*accounts):
    return {"synthetic": True, "following_complete": True, "accounts": list(accounts)}


class WindowTests(unittest.TestCase):
    def test_midnights_dst_and_repeated_local_hour(self):
        for day, hours, first, last in (
            ("2026-03-29", 23, "2026-03-28T23:00:00Z", "2026-03-29T22:00:00Z"),
            ("2026-10-25", 25, "2026-10-24T22:00:00Z", "2026-10-25T23:00:00Z"),
            (DAY, 24, "2026-12-25T23:00:00Z", "2026-12-26T23:00:00Z"),
        ):
            result = collect(fixture(page("a", post("end", last), post("start", first))), day)
            self.assertEqual(result["hours"], hours)
            self.assertEqual([p["id"] for p in result["posts"]], ["start"])
        repeated = page("a", post("a", "2026-10-25T02:05:00+01:00"),
                        post("b", "2026-10-25T02:55:00+02:00"))
        result = collect(fixture(repeated), "2026-10-25")
        self.assertEqual([p["id"] for p in result["posts"]], ["b", "a"])

    def test_pages_coverage_and_no_account_cap(self):
        pages = [page(f"user{i}", post(f"p{i:02}")) for i in range(25)]
        pages.extend([
            page("quiet", post("old", "2026-12-25T22:59:59Z")),
            page("empty"),
            {"handle": "missing", "status": "ok"},
            page("unavailable", status="unavailable"),
            page("partial", post("r", kind="reply"), status="partial"),
            page("partial", post("q", kind="quote"), post("s", kind="repost")),
            pages[0],
        ])
        snapshot = fixture(*pages)
        original = deepcopy(snapshot)
        result = collect(snapshot, DAY)
        self.assertEqual(snapshot, original)
        self.assertEqual(result, collect(fixture(*reversed(pages)), DAY))
        self.assertEqual((result["covered"], result["total"]), (27, 30))
        self.assertEqual(result["gaps"], ["missing", "partial", "unavailable"])
        self.assertEqual(result["quiet"], ["empty", "quiet"])
        self.assertEqual(result["duplicates"], 1)
        self.assertFalse(result["complete"])
        self.assertEqual(len(result["posts"]), 28)
        self.assertEqual(result["posts"][-1], dict(post("s", kind="repost"), handle="partial",
                                                   likes=None, followers=None))

    def test_metrics_keep_unknown_zero_and_maximum_distinct(self):
        limit = 2**53 - 1
        account = dict(page("a", post("1"), dict(post("2"), likes=0)), followers=limit)
        other = dict(page("b", dict(post("3"), likes=limit)), followers=0)
        unknown = page("c", dict(post("4"), likes=None))
        result = collect(fixture(account, account, other, unknown), DAY)
        self.assertEqual(result["duplicates"], 2)
        self.assertEqual([(p["likes"], p["followers"]) for p in result["posts"]],
                         [(None, limit), (0, limit), (limit, 0), (None, None)])

    def test_invalid_metrics_rejected_even_for_quiet_accounts(self):
        for value in (True, False, -1, 2**53, 1.0, "4"):
            for account in (dict(page("a"), followers=value),
                            page("a", dict(post("1"), likes=value))):
                with self.subTest(account=account), self.assertRaises(ValueError):
                    collect(fixture(account), DAY)

    def test_disagreeing_metrics_cannot_depend_on_delivery_order(self):
        first = dict(page("a", dict(post("1"), likes=1)), followers=25)
        for second in (dict(first, followers=26), dict(first, posts=[dict(post("1"), likes=2)])):
            with self.assertRaisesRegex(ValueError, "conflicting post ID"):
                collect(fixture(first, second), DAY)

    def test_following_manifest_is_separate_from_account_coverage(self):
        snap = fixture(page("a"))
        self.assertTrue(collect(snap, DAY)["complete"])
        snap["following_complete"] = False
        result = collect(snap, DAY)
        self.assertFalse(result["complete"])
        self.assertFalse(result["following_complete"])
        self.assertEqual(result["gaps"], [])

    def test_reject_ambiguous_identity_time_or_provenance(self):
        for snap in (
            fixture(page("a", post("a")), page("b", post("a"))),
            fixture(page("a", post("a"), post("a", "2026-12-20T12:00:00Z"))),
            fixture(page("a", post("a", "2026-12-26T12:00:00"))),
            dict(fixture(), synthetic=1),
            fixture(page("@bad")),
        ):
            with self.assertRaises(ValueError):
                collect(snap, DAY)

    def test_latest_due_on_both_clock_changes_late_start_and_repeat(self):
        for today, hour, previous, earlier in (
            ("2026-03-29", 5, "2026-03-28", "2026-03-27"),
            ("2026-10-25", 6, "2026-10-24", "2026-10-23"),
        ):
            def at(h, m):
                return datetime.fromisoformat(f"{today}T{h:02}:{m:02}:00+00:00")
            self.assertEqual(due(at(hour - 1, 59), set()), earlier)
            self.assertEqual(due(at(hour, 0), set()), previous)
            self.assertEqual(due(at(19, 30), set()), previous)
            self.assertIsNone(due(at(19, 30), {previous}))
        with self.assertRaises(ValueError):
            due(datetime(2026, 12, 27), set())


if __name__ == "__main__":
    unittest.main()

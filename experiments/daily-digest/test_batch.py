import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import batch


DAY = "2026-12-26"
NOW = datetime.fromisoformat("2026-12-27T06:00:00+00:00")


class BatchTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.source = Path(tmp.name) / "snapshots"
        self.source.mkdir()
        self.out = Path(tmp.name) / "editions"
        self.issue = self.out / (DAY + ".html")

    def put(self, key=DAY, **changes):
        post = dict(id="01", at=key + "T12:00:00Z", kind="post", text="Demo")
        snapshot = dict(synthetic=True, day=key, following_complete=True,
                        accounts=[dict(handle="a", status="ok", posts=[post]),
                                  dict(handle="b", status="ok", posts=[])])
        snapshot.update(changes)
        (self.source / (key + ".json")).write_text(json.dumps(snapshot))
        return snapshot

    def replay(self, start=DAY, now=NOW):
        return batch.run(start, now, self.source, self.out)

    def test_outage_and_missing_input_catch_up(self):
        self.put("2026-12-24")
        self.put()
        self.put("2026-12-27")
        rows = self.replay("2026-12-24")
        self.assertEqual([r["action"] for r in rows], ["written", "missing", "written"])
        self.assertFalse((self.out / "2026-12-25.html").exists())
        self.assertFalse((self.out / "2026-12-27.html").exists())
        self.put("2026-12-25")
        rows = self.replay("2026-12-24")
        self.assertEqual([r["action"] for r in rows], ["unchanged", "written", "unchanged"])

    def test_misdated_or_untrusted_input_does_not_block_next_day(self):
        self.put("2026-12-24", day=DAY)
        self.put("2026-12-25", synthetic=1)
        self.put()
        rows = self.replay("2026-12-24")
        self.assertEqual([r["action"] for r in rows], ["rejected", "rejected", "written"])
        self.assertEqual(list(self.out.glob("*.html")), [self.issue])

    def test_partial_alerts_and_safe_correction(self):
        accounts = self.put()["accounts"]
        accounts[1]["status"] = "unavailable"
        self.put(accounts=accounts)
        for action in ("written", "unchanged"):
            result = self.replay()[0]
            self.assertEqual(result["action"], action)
            self.assertEqual(result["gaps"], ["b"])
            self.assertFalse(result["complete"])
        initial = self.issue.read_bytes()
        self.assertIn(b"Partial collection", initial)
        (self.source / (DAY + ".json")).unlink()
        missing = self.replay()[0]
        self.assertEqual((missing["action"], missing["gaps"]), ("missing", ["b"]))
        self.put(accounts=accounts[:1])
        refused = self.replay()[0]
        self.assertEqual((refused["action"], refused["gaps"]), ("rejected", ["b"]))
        accounts[1]["status"] = "ok"
        accounts[0]["posts"].clear()
        self.put(accounts=accounts)
        self.assertEqual(self.replay()[0]["action"], "rejected")
        self.put()
        with patch("batch.os.replace", side_effect=OSError("interrupted")):
            self.assertEqual(self.replay()[0]["action"], "rejected")
        self.assertEqual(self.issue.read_bytes(), initial)
        self.assertEqual(self.replay()[0]["action"], "corrected")
        final = self.issue.read_bytes()
        self.assertIn(b"All sample pages received", final)
        for edits in (dict(following_complete=False), dict(accounts=accounts)):
            self.put(**edits)
            self.assertEqual(self.replay()[0]["action"], "rejected")
            self.assertEqual(self.issue.read_bytes(), final)

    def test_partial_correction_can_refresh_counts_but_not_replace_content(self):
        accounts = self.put()['accounts']
        accounts[0]['posts'][0]['likes']=2
        self.put(accounts=accounts,following_complete=False)
        self.assertEqual(self.replay()[0]['action'],'written')
        accounts[0]['followers']=200
        accounts[0]['posts'][0].update(likes=3,text='Changed')
        self.put(accounts=accounts)
        self.assertEqual(self.replay()[0]['action'],'rejected')
        accounts[0]['posts'][0]['text']='Demo'
        self.put(accounts=accounts)
        self.assertEqual(self.replay()[0]['action'],'corrected')
        self.assertIn('3 likes',self.issue.read_text())
        self.assertIn('200 followers',self.issue.read_text())

    def test_concurrent_replay_and_privacy(self):
        self.put()
        with ThreadPoolExecutor(4) as pool:
            actions = list(pool.map(lambda _: self.replay()[0]["action"], range(12)))
        self.assertEqual(actions.count("written"), 1)
        self.assertEqual(actions.count("unchanged"), 11)
        self.assertEqual(self.out.stat().st_mode & 0o777, 0o700)
        self.assertEqual(self.issue.stat().st_mode & 0o777, 0o600)
        self.issue.write_text("external edit")
        self.assertEqual(self.replay()[0]["action"], "rejected")
        self.assertEqual(self.issue.read_text(), "external edit")

    def test_seven_am_boundary_after_both_dst_transitions(self):
        for day, next_day, hour in (("2026-03-29", "2026-03-30", 5),
                                     ("2026-10-25", "2026-10-26", 6)):
            self.put(day)
            early = datetime.fromisoformat(f"{next_day}T{hour-1:02}:59:59+00:00")
            ready = datetime.fromisoformat(f"{next_day}T{hour:02}:00:00+00:00")
            self.assertEqual(self.replay(day, early), [])
            self.assertEqual(self.replay(day, ready)[0]["action"], "written")
        with self.assertRaises(ValueError):
            self.replay(now=datetime(2026, 12, 27, 7))


if __name__ == "__main__":
    unittest.main()

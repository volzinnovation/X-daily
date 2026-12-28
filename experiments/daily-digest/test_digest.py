import json
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from digest import HERE, BERLIN, edition, render, generate

DAY = '2026-12-26'
NOW = datetime(2026,12,27,7,30,tzinfo=BERLIN)


class DigestTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((HERE/'example.json').read_text())
        self.report = edition(self.data, DAY)

    def test_exact_membership(self):
        expected = [[14,1,10,5],[6,2,15,8,16],[4,11,7],[13,3,9],[12]]
        self.assertEqual([[int(p['id'][1:]) for p in t['posts']] for t in self.report['topics']], expected)
        self.assertEqual(self.report['quiet'], ['quiet_studio'])
        self.assertEqual(self.report['duplicates'],1)
        self.assertTrue(self.report['complete'])
        for t in self.report['topics']:
            source = {p['id']:p['text'] for p in t['posts']}
            for pid,text in t['summary']:
                self.assertIn(text,source[pid])

    def test_transient_gap_suppresses_update(self):
        nxt = next(a for a in self.data['accounts'] if a['handle']=='last_crossing')
        nxt.update(status='unavailable',posts=[])
        gap = edition(self.data, DAY)
        self.assertFalse(gap['complete'])
        self.assertIn('Partial collection',render(gap))
        self.assertNotIn('resumed passenger',render(gap))
        self.assertIn('resumed passenger',render(self.report))
        ferry = self.report['topics'][0]
        self.assertEqual([pid for pid,_ in ferry['summary']],['p01','p14'])
        self.assertIn('14:45',ferry['summary'][1][1])

    def test_followers_break_like_ties_and_missing_is_below_zero(self):
        depot = self.report['topics'][1]['posts']
        self.assertEqual([p['likes'] for p in depot[:2]], [186,186])
        self.assertEqual([p['followers'] for p in depot[:2]], [27300,11950])
        for account in self.data['accounts']:
            for post in account['posts']:
                if post['id']=='p06':
                    post['likes']=None
        issue = edition(self.data, DAY)
        offers = next(t for t in issue['topics'] if t['title']=='Depot tariff')
        self.assertEqual([p['id'] for p in offers['posts']],['p02','p15','p08','p16','p06'])
        self.assertIn('Likes unavailable',render(issue))
        self.assertIn('0 likes',render(issue))

    def test_topics_are_ranked_by_their_best_post(self):
        for account in self.data['accounts']:
            if account['handle']=='gardeners':
                account['posts'][0]['likes']=1000
        edition2=edition(self.data, DAY)
        self.assertEqual(edition2['topics'][0]['title'],'Winter seed exchange')
        self.assertEqual(edition2['topics'][1],self.report['topics'][0])

    def test_escaped_text_and_singletons(self):
        p = self.data['accounts'][0]['posts'][1]
        p['text'] = '<script>alert(1)</script> {{BODY}}'
        text = render(edition(self.data,DAY))
        self.assertIn('&lt;script&gt;',text)
        self.assertNotIn('<script>alert',text)

    def test_concurrent_replays_and_conflicting_rewrite(self):
        with TemporaryDirectory() as tmp:
            out=Path(tmp)
            with ThreadPoolExecutor(4) as pool:
                results = list(pool.map(lambda _: generate(NOW,out,self.data),range(12)))
            self.assertEqual(list(out.iterdir()),[results[0]])
            self.assertEqual(results[0].read_text(),render(self.report))
            self.data['following_complete']=False
            with self.assertRaises(ValueError):
                generate(NOW,out,self.data)
            self.assertEqual(results[0].read_text(),render(self.report))

    def test_arrival_order(self):
        data = deepcopy(self.data)
        data['accounts'].reverse()
        for a in data['accounts']:
            a['posts'].reverse()
        self.assertEqual(self.report,edition(data,DAY))

    def test_collection_wider_than_a_home_timeline_or_popup_sample(self):
        accounts = [dict(handle=f'reader{i}',status='ok',posts=[]) for i in range(41)]
        for i in range(3501):
            accounts[i%len(accounts)]['posts'].append(dict(
                id=str(10**19+i), at='2026-12-26T14:00:00+01:00',
                kind=['quote','post','reply','repost'][i%4],
                text=f'Ferry queue update {i}.'))
        data = dict(synthetic=True, following_complete=True,accounts=accounts)
        report = edition(data,DAY)
        self.assertEqual(report['covered'],41)
        self.assertEqual(len(report['topics']),1)
        self.assertEqual([p['id'] for p in report['topics'][0]['posts']],
                         [str(10**19+i) for i in range(3501)])
        self.assertEqual(render(report).count('<li tabindex='),3501)

    def test_no_live_or_misdated_issue(self):
        with TemporaryDirectory() as t:
            with self.assertRaises(ValueError):
                generate(datetime(2026,12,28,8,tzinfo=BERLIN),Path(t),self.data)
            self.data['synthetic']=False
            with self.assertRaises(ValueError):
                generate(NOW,Path(t),self.data)
            self.assertEqual(list(Path(t).iterdir()),[])

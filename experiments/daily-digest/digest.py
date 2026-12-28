"""Daily offline X-Daily demonstration. Accepts the bundled synthetic coverage snapshot."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
from html import escape
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from zoneinfo import ZoneInfo
from window import collect, due

HERE = Path(__file__).resolve().parent
BERLIN = ZoneInfo('Europe/Berlin')
STOP = set('the an and or to for from per at in it was but news by of with our no are a might have has on over this as we after is before that be'.split())


def phrases(text):
    words = re.findall(r"[^\W\d_]+", text.casefold())
    return [(a, b) for a, b in zip(words, words[1:]) if len(a) > 2 and len(b) > 2 and not {a,b} & STOP]


def cluster(posts):
    """Use recurring phrases across distinct texts. Keep one-offs visible."""
    counts = Counter(pair for text in dict.fromkeys(p['text'] for p in posts) for pair in set(phrases(text)))
    groups = {}
    for post in posts:
        options = [pair for pair in phrases(post['text']) if counts[pair] >= 2]
        if options:
            best = max(options, key=counts.get)
            key, title = ('topic', best), ' '.join(best).capitalize()
        else:
            title = ' '.join(w for w in re.findall(r"[^\W\d_]+", post['text']) if w.casefold() not in STOP)
            key, title = ('single', post['text']), ' '.join(title.split()[:3]).capitalize() or 'Single post'
        groups.setdefault(key, (title, []))[1].append(post)
    return sorted(groups.values(), key=lambda item: (-len(item[1]), item[1][0]['id']))


def summary(rows):
    """Extract the first report and last distinct update with their source IDs."""
    seen, changes = set(), []
    for p in rows:
        key = ' '.join(p['text'].casefold().split())
        if key not in seen:
            changes.append(p)
            seen.add(key)
    keep = [changes[0]] + ([changes[-1]] if len(changes)>1 else [])
    return [(p['id'], re.split(r'(?<=[.!?])\s+',p['text'].strip(),maxsplit=1)[0]) for p in keep]


def order_key(post, by):
    """Rank known counts above missing ones. Resolve ties by instant then stable ID."""
    at = datetime.fromisoformat(post['at'].replace('Z','+00:00')).astimezone(timezone.utc)
    if by == 'time':
        return at, post['id']
    first, second = ('likes','followers') if by == 'likes' else ('followers','likes')
    def descending(field):
        return -post[field] if post.get(field) is not None else 1
    return descending(first), descending(second), at, post['id']


def edition(snapshot, day):
    stats = collect(snapshot, day)
    groups = cluster(stats['posts'])
    assert Counter(row['id'] for _,rows in groups for row in rows) == Counter(p['id'] for p in stats['posts'])
    # Extract the news before ranking so the reader always sees the latest update.
    topics = [dict(title=title, summary=summary(rows),
                   posts=sorted(rows,key=lambda p: order_key(p,'likes'))) for title,rows in groups]
    topics.sort(key=lambda t: order_key(t['posts'][0], 'likes'))
    return dict(day=day, **{k:v for k,v in stats.items() if k != 'posts'}, topics=topics)


def metric(value, noun):
    if value is None:
        return f'{noun.capitalize()}s unavailable'
    return f'{value:,} {noun}' + ('' if value==1 else 's')


def render(result):
    page = (HERE / 'reader.html').read_text()
    stamp = datetime.fromisoformat(result['day']).strftime('%A, %d %B %Y')
    count = sum(len(t['posts']) for t in result['topics'])
    covered = f"{result['covered']} of {result['total']} accounts checked"
    gaps = ', '.join('@'+h for h in result['gaps'])
    quiet = ', '.join('@'+h for h in result['quiet'])
    note = 'All sample pages received.' if result['complete'] else 'Partial edition. Missing pages or accounts.'
    if gaps:
        note += ' Gaps for '+gaps+'.'
    if not result['following_complete']:
        note += ' The following list is incomplete.'
    if quiet:
        note += ' No posts from '+quiet+'.'
    note += f" Duplicate records removed: {result['duplicates']}. Distinct reposts stay visible."
    sections, toc = [], []
    posts = [p for t in result['topics'] for p in t['posts']]
    ranks = {mode: {p['id']:n for n,p in enumerate(sorted(posts,key=lambda p:order_key(p,mode)))}
             for mode in ('likes','followers','time')}
    def anchor(pid):
        return 'p'+hashlib.sha256(pid.encode()).hexdigest()[:20]
    for i, t in enumerate(result['topics'], 1):
        title = escape(t['title'])
        toc.append(f'<a href="#topic{i}"><span>{title}</span> <b>{len(t["posts"])}</b></a>')
        items = []
        numbers = {p['id']:n for n,p in enumerate(t['posts'],1)}
        for p in t['posts']:
            local = datetime.fromisoformat(p['at'].replace('Z','+00:00')).astimezone(BERLIN)
            label = escape(p['kind'].capitalize())
            order = ' '.join(f'data-{mode}="{positions[p["id"]]}"' for mode,positions in ranks.items())
            items.append(f'<li tabindex="-1" id="{anchor(p["id"])}" {order}><div><b>@{escape(p["handle"])}</b>'
                         f' · {label} <time>{local:%H:%M}</time></div><p>{escape(p["text"])}</p>'
                         f'<div class="metrics"><span>{metric(p.get("likes"),"like")}</span>'
                         f'<span>{metric(p.get("followers"),"follower")}</span></div></li>')
        abstract = ' '.join(f'{escape(line)} <a class="source" href="#{anchor(pid)}" aria-label="Source {numbers[pid]}">[{numbers[pid]}]</a>'
                            for pid,line in t['summary'])
        sections.append(f'<section id="topic{i}"><small>TOPIC <span>{i:02}</span> / {len(items)} '+('POSTS' if len(items)!=1 else 'POST')+'</small>'
                        f'<h2>{title}</h2><p class="abstract">{abstract}</p><details open>'
                        f'<summary>Source posts ({len(items)})</summary><ol>{"".join(items)}</ol></details></section>')
    replacements = dict(DAY=stamp, STATUS='All sample pages' if result['complete'] else 'Partial collection',
                        COVERED=covered, HOURS=str(result['hours']), DETAIL=escape(note), COUNT=str(count),
                        TOPICS=str(len(sections)), LIST=''.join(toc), BODY=''.join(sections) or '<p>No posts received for this day.</p>')
    return re.sub(r'\{\{([A-Z]+)\}\}', lambda m:replacements[m[1]],page)


def generate(now, target, snapshot):
    """Publish at most once per due day, by atomic hard link. No network or cron access."""
    if not snapshot.get('synthetic'):
        raise ValueError('Synthetic input required')
    day = due(now, set())
    if not day:
        return None
    if day != '2026-12-26' or day != snapshot.get('day'):
        raise ValueError('The fixture covers 26 December only')
    target.mkdir(mode=0o700,parents=True,exist_ok=True)
    result = edition(snapshot, day)
    out = target / (day + '.html')
    data = render(result).encode()
    if out.exists():
        if out.read_bytes() != data:
            raise ValueError('Existing edition differs. Review before replacing it.')
        return out
    with NamedTemporaryFile(dir=target,delete=False) as temp:
        temp.write(data)
    path = Path(temp.name)
    try:
        try:
            out.hardlink_to(path)
        except FileExistsError:
            if out.read_bytes() != data:
                raise ValueError('Conflicting edition')
    finally:
        path.unlink()
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--missing',action='store_true',help='Model one account failing')
    args = parser.parse_args()
    snapshot = json.loads((HERE / 'example.json').read_text())
    if args.missing:
        failed = next(a for a in snapshot['accounts'] if a['handle']=='last_crossing')
        failed.update(status='unavailable',posts=[])
    print(generate(datetime(2026,12,27,7,tzinfo=BERLIN),args.out,snapshot))

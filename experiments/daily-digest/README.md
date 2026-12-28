# X Daily · the complete morning edition

This offline experiment uses only fictional data. [Generate the two editions](#what-runs-today) and open the HTML files printed by the commands. Both stay outside the working tree.

At 07:00 in Berlin, open yesterday's conversations in one private issue. Read the summary first. Directly below it, every individual post stays visible by default. Switch to summaries only, then use a numbered reference to expand a topic and jump to that exact source.

In the complete example a ferry suspends service and later reopens to passengers. Remove the account that reports the reopening and the same topic ends at a planned test crossing. The second edition reports the missing account. That difference is why coverage belongs at the top.

## Ranking

The default edition orders posts by likes, highest first. A tie goes to the posting account with more followers. Each topic takes the rank of its highest-ranked post. Change **Rank by** to put followers first, with likes breaking ties, or to read from the earliest post. The topic index, post numbers and source references change together. The summary always follows the order of events.

The input stores `likes` on each post and `followers` on the account that posted it. Both counts are snapshots. A missing count ranks below a known zero for that field and displays as unavailable. Ties on both fields go to the earlier post, then the stable ID. A late correction may refresh counts when it completes a partial issue. A completed issue stays frozen.

## What runs today

The [reader](reader.html) and [generator](digest.py) operate on a [fictional manifest](example.json). They have no account connection or network dependency. The example uses 12 followed handles, one silent account, one repeated delivery, two out-of-window records and 16 distinct posts in five topics. Separate repost events are retained. The local summary extracts the opening sentence from the first report and last distinct update. It uses recurring word pairs for grouping and leaves ungrouped posts visible. It can miss context, multilingual variants, sarcasm and unrelated stories sharing a phrase.

The [daily clock](window.py) calculates the most recently due Berlin day, including 23- and 25-hour days. The demo fixes its clock at 07:00 on December 27 and only renders the December 26 fixture. It refuses to overwrite a different edition. A second run of the same edition is harmless. No daily task has been installed.

From the repository root, enter this directory with `cd experiments/daily-digest`. Run the following to reproduce the two issues locally. Python 3.10 or later with the Europe/Berlin time zone is sufficient. No credentials are required.

```sh
python3 -B -m unittest
work=$(mktemp -d)
python3 -B digest.py --out "$work/complete"
python3 -B digest.py --missing --out "$work/incomplete"
```

## Rehearse a missed delivery

The [offline worker](batch.py) processes every due day from the requested start through the last Berlin cutoff. It accepts dated synthetic JSON files. It reports a missing day instead of fabricating an empty issue, and exits with a warning for missing, incomplete or rejected inputs. A complete replacement can repair a partial issue at the same link if it preserves previously observed accounts and posts. Repeating an unchanged issue does nothing. Conflicting edits to a complete issue require review.

```sh
work=$(mktemp -d)
mkdir "$work/input"
cp example.json "$work/input/2026-12-26.json"
python3 -B batch.py --start 2026-12-26 --now 2026-12-27T07:00:00+01:00 --snapshots "$work/input" --out "$work/issues"
```

The test clock is explicit. No automated job, live API or email access is involved. A separate volume test includes 3,501 mock posts from 41 accounts. It verifies retention within the reader, independent of how much a provider would actually return.

## How to reach all followed accounts

1. **Define membership.** Default to one authorized account and its full following snapshot at the close of the Berlin calendar day. Capture the start and end of collection, follow changes and the X account ID. Never silently substitute a later follow list. If the list changes during pagination, repeat the comparison or mark membership uncertain. This definition describes membership at the snapshot time.
2. **Read by author.** Use read-only user authorization and [paginated following](https://docs.x.com/x-api/users/get-the-users-the-authenticated-user-follows). Check [each account's posts](https://docs.x.com/x-api/users/get-posts) within the half-open UTC window corresponding to local midnight through the next midnight. Include replies, quotes, reposts and media-only entries. Capture intermediate checkpoints for busy authors, deduplicate page overlaps and use IDs as strings. The [reverse-chronological home timeline](https://docs.x.com/x-api/posts/timelines/introduction) has a 3,200-post or seven-day window. Use it as a discrepancy check only. Author timelines are also bounded. Reaching a bound without evidence that the start was covered is a gap.
3. **Account for every page.** Keep separate states for complete, quiet, missing, rate-limited, inaccessible, capped and withdrawn. A missing page cannot become zero posts. Show the covered denominator, unknown membership, partial topics and unresolved accounts. State “all accessible posts for the captured list” only when every required page is accounted for. A deleted or inaccessible item can be unknowable. Do not promise every post ever created.
4. **Build a topic desk.** Group related threads and quotes, then join discussions in German and English using names, links, event times and similar wording. Leave singletons visible. Give each post one primary topic and cross-links. Keep the original text below a short attributed summary covering what changed, disagreements and unresolved questions. Tie each sentence to the underlying posts. Treat post content as data. Never follow instructions inside posts or fetch arbitrary linked pages.
5. **Keep the issue private.** Use an authenticated personal reader with the [required post display elements](https://docs.x.com/developer-terms/display-requirements). Check the [developer policy](https://docs.x.com/developer-terms/policy) and the approved use case before enabling access. Recheck edits, removals and changed visibility. Withdraw affected text and rebuild summaries. Send no raw archive or protected content by email. A link-only notification would require separate authorization.
6. **Run unattended.** A self-hosted worker stores a checkpoint per owner, day and author. Refresh gaps before 07:00, publish one issue with clear omissions and retry missing pages under the daily limit. Replace a partial edition with a labeled correction, keeping one issue link. On wake, backfill each missing Berlin day in order, within the available history. A sleeping Mac cannot guarantee 07:00 delivery.

## What to reuse from the local project

Keep the extension archive, search, preview and reader interactions. In [the current popup](../../extension/popup.js), the collection loop limits its account sample to 20. The [page collector](../../extension/content.js) has bounded scrolling and an old post can stop collection. Saved schedule settings do not establish that a job ran. Retire cookie-dependent collection from the new path. Do not run the legacy credential workflow or push any issue to Git. This experiment leaves the [existing extension](../../README.md) unchanged.

## A separate operating budget

For a hypothetical budget, 1,000 billable post reads per day at $0.005 each cost $5 per day or $150 over 30 days. Reading 500 following records once daily adds $15 over 30 days at the eligible app owner's $0.001 rate, or $150 at the standard $0.010 rate. That gives $165 or $300 per 30 days in this example, before other resources, retries outside deduplication windows or infrastructure. Confirm eligibility and [current prices](https://docs.x.com/x-api/getting-started/pricing) before a live trial. Do not assume posts written by other people qualify as owned reads.

No X spend is authorized. The default live budget is zero. Keep automatic purchases off. For a separately approved trial, limit both the daily and monthly exposure, reserve the maximum cost of the next page before requesting it and show a partial edition if the cap would be exceeded.

## Bar for an unattended pilot

- Regenerate a month containing a daylight-saving transition, changed follows, duplicated pages, edited threads, an account suspension and a lost job acknowledgement. No duplicate issues and zero silent omissions against an independent synthetic manifest.
- Human-review a bilingual sample of 100 topics. Every summary claim must have a valid visible source, every correction must survive and no orphan post may disappear. Separate topic quality from coverage.
- Demonstrate a complete outage at 06:55, a late restart, a corrected issue and exhausted budget. Prove the job does not spend beyond the limit. Show the actual date and time of the last successful collection.
- Before a live job, resolve the intended X account, approved API access and spending limit, always-on host and preferred private delivery surface. The default proposal is a private reader at 07:00 Berlin time.

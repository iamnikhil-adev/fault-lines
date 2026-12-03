# Where the collector can run instead of the Cloudflare Worker

Written 2026-12-02 after G10 failed (Worker CPU p95 22.1 ms against 10 ms) and the builder chose
option (c), a different host. Nothing here was signed up for; the builder creates any account.

**Needs, from the builder:** zero spend; no card at sign-up; always-on or scheduled runs; the
collector in Python (the repository already has one: `collector/`). **What the job is:** about
286 status pages polled once every 30 minutes at no more than 5 requests a second in total and
1 a second per host (so one full pass takes about a minute), conditional requests with stored
ETags, and writes to Neon. That is a few CPU-seconds per run and a few thousand runs a month.

Each cell says where it came from. "Verified" means read on the host's own page on 2026-12-02;
"not stated" means the page I read does not say, so it must be checked at sign-up.

## Table

| Host and plan | Card at sign-up | Always-on or sleeps | CPU and RAM | Permanent or trial | Scheduled runs | Terms for scheduled automated fetching | Fits? |
|---|---|---|---|---|---|---|---|
| **Modal, Starter** | **Yes. Excluded.** Modal's billing page says "you must have a payment method on file in order to use Modal", and its workspaces page mentions a payment method to verify an account (verified 2026-12-02; the $30 of credit comes with the account but a card is still on file) | Not always-on: a function runs when scheduled, billed per second, nothing for idle time | Per-second billing of CPU and memory from a $30 monthly allowance | Permanent: "$30 / month free credits"; Starter "has no monthly fee"; billed only if the $30 is exceeded | Python-native `modal.Cron` or `modal.Period`; pricing lists "5 deployed crons" on Starter | Terms bar crypto mining, DoS, peer-to-peer sharing and file hosting, and require lawful use; no ban on scheduled fetching. They refer to separate "No-Fee Use Limitations", which I could not find | **No: needs a card, so excluded by the zero-spend, no-card rule** |
| **GitHub Actions, scheduled workflow (public repo, hosted runner)** | No | Scheduled, not always-on; runs can be delayed or dropped at high load; shortest interval 5 minutes | Standard hosted runner | Permanent for public repositories, but scheduled workflows are switched off after 60 days without repository activity (the repo already has a keep-alive for this) | Yes, Python, cron | **Risk.** Hosted runners may not be used for "any other activity unrelated to the production, testing, deployment, or publication of the software project associated with the repository", nor for activity that places a disproportionate burden; "excessive usage may result in the restriction of access". A 24/7 poller of third-party sites is a data pipeline, which is arguably outside that | Technically yes; terms are a real risk |
| **Render, free web service** | Not required to create one (the docs speak of a payment method being optional) | **Sleeps**: spins down after 15 minutes without inbound traffic; wakes on the next request in about a minute; may restart at any time | Free instance; local files lost on spin-down | Permanent, 750 free hours a month | **No free cron jobs**: "Other service types don't support Free instances". Would need an outside trigger to keep it awake | Free services may be suspended for "uncommonly high" outbound traffic (this job is small) | No: needs a second scheduler to wake it |
| **Railway, Free plan** | No | Sleeps after 5 to 10 minutes without outbound traffic | $1 a month of usage buys about 0.05 vCPU or 100 MB RAM around the clock; up to 1 vCPU / 0.5 GB per service | Permanent $1 a month; the $5 trial is one-time for 30 days | **Cron jobs are not available on Free** (only on Trial and Hobby, $5 a month) | Fair-use terms apply | No: no scheduler, and $1 a month is tight |
| **Appwrite Cloud, Free plan** | **No card needed so far**: the builder created the account and the free project with no card (organisation on plan tier-0) | Scheduled functions, not always-on. **Free projects are paused after 1 week of inactivity** (pricing page; "activity" is not defined, test in progress below) | 0.5 vCPU / 512 MB runtime; **2 functions per project (tested: the third was rejected)**; 750K executions a month; build limit 15 minutes; one execution up to 900 s | Permanent | Python 3.12 runtime works. **The free plan rejects cron expressions** ("Your current plan doesn't support cron schedules") **and allows intervals of 60 minutes or longer only** ("Your current plan allows intervals of 60 minutes or longer"). Appwrite picks the moment inside each interval | Terms not read | **Tested, see below: scheduling every 60 minutes is too coarse for a 30-minute cycle** |
| **Hugging Face Spaces** | Not stated | Free hardware "goes to sleep" after a period unused | CPU Basic 2 vCPU, 16 GB | Docker and Gradio Spaces **require a paid plan to create** ("Static Spaces are free for everyone") | Not a scheduler | Not read | **No** |
| **Koyeb** | n/a | n/a | n/a | **No free tier on its pricing page** (Pro $29 a month; a 5-hour free database only); the company is joining Mistral AI | n/a | n/a | **No** |
| **Fly.io** | **Yes** for anything lasting: without a card only "$1 of credit that lasts 7 days"; $5 a month needs a card | Machines | n/a | Trial-like | n/a | n/a | **No** (card) |
| **PythonAnywhere, free (Beginner)** | No | Scheduled tasks hourly or daily; no always-on task | 100 CPU-seconds a day | Permanent | Yes, but **outbound internet is limited to an allowlist of sites**, so it cannot reach arbitrary status pages | n/a | **No** |
| Oracle Cloud Always Free, Google Cloud, Azure, AWS | Card required (the builder's rule; I could not read Oracle's page this session, so this row is not independently verified) | n/a | n/a | n/a | n/a | n/a | Excluded by the no-card rule |
| **The builder's laptop (the plan's own fallback)** | n/a | On only while the laptop is on | Whatever the laptop has | Permanent | Windows Task Scheduler, already used for the nightly job | n/a | Works; the site must say live status pauses when it is off |

Sources read: render.com/docs/free, docs.railway.com/pricing/free-plan, huggingface.co/docs/hub/spaces-overview,
koyeb.com/pricing, docs.fly.io/about/free-plan, modal.com/pricing and modal.com/legal/terms,
appwrite.io/pricing, pythonanywhere.com/pricing, docs.github.com (events that trigger workflows;
GitHub terms for additional products and features).

## Recommendation: no free host fits cleanly; the laptop fallback is the answer

Correction, same day: the first version of this file recommended Modal. That was wrong. Modal's
own billing page says "you must have a payment method on file in order to use Modal", so it is
excluded by the no-card rule, and the Modal row above now says so.

With Modal out, here is what is left, in order of how well it fits "zero spend, no card, scheduled,
Python, within the host's terms":

1. **The builder's laptop** (the plan's own G10 fallback). Costs nothing, no sign-up, Python as it
   is, scheduling already in use (the nightly Windows task). Its cost is that live status only
   updates while the laptop is on, and the site must say so. **This is the one option with no
   unresolved question, so it is my recommendation.**
2. **GitHub Actions on a schedule.** No card, Python, free for a public repository, and the
   repository already uses it. Two problems: (a) the terms limit hosted runners to activity
   related to the repository's software and bar disproportionate burden, which a 24/7 poller of
   third-party sites may breach, with "excessive usage" able to restrict the account; (b) runs
   are best-effort (delayed or dropped at high load, shortest interval 5 minutes) and are switched
   off after 60 days without repository activity. The first is a judgement the builder would be
   accepting; I will not decide it for them. Running the same job on a self-hosted runner is the
   laptop option again.
3. **Appwrite Cloud, Free plan.** Python and cron on paper, 0.5 CPU and 512 MB, but free projects
   pause after a week of inactivity (not stated whether scheduled runs count as activity) and I
   could not confirm whether sign-up wants a card, nor read its terms. Worth a closer read only if
   the builder wants a hosted option over the laptop.

Nothing here has been signed up for. Whichever the builder picks, the Worker keeps running
unchanged until a replacement is proven, and the G10 deviation stays open until then.

## What changes if the collector moves

The Python collector in `collector/` already normalises incidents the same way as the Worker, so
the new job would poll, normalise and write to Neon directly. Two things need a design, not just a
move: the per-host ETag and seen-hash state (now in Cloudflare KV; it would go to a Neon table),
and the two read endpoints the site calls (`/v1/freshness`, `/v1/open-incidents`; the Worker could
keep serving them from Neon, or the site could read a published file). The Worker keeps running
unchanged until a replacement is proven, and the G10 deviation stays open until then.

## Appwrite Cloud Free: test results (2026-12-02, in progress)

Run on the builder's own free project FaultLines (id 6b103397001d02998dfe, region Singapore,
organisation on the free tier-0 plan). Nothing paid was used; no card was involved; no credentials
were typed by me.

What was created: a TablesDB database `ops` with a table `heartbeat` (ran_at, hosts_ok,
hosts_tried, total_ms, note), and one Python 3.12 function `heartbeat` (stdlib only, 1 KB, scope
`rows.write` only, no public execute permission) that requests `history.json?page=1` from the
first five collector hosts with the project user agent, times each request, and writes one
heartbeat row. An empty disabled function `probe2` was also created to find the function limit;
the builder declined its deletion, so it is still there (disabled, empty).

Verified so far:

| Question | Result |
|---|---|
| Cron schedule on Free? | **No.** Creating the function with `*/5 * * * *` was refused: "Your current plan doesn't support cron schedules. Use an interval instead." |
| Shortest interval on Free? | **60 minutes.** An interval of 5 was refused: "Your current plan allows intervals of 60 minutes or longer." |
| Function limit | **2 per project.** A second function was accepted and a third refused ("The maximum number of functions allowed for the selected plan has reached"). The Free-plan docs page says 5 functions in one place; the account says 2. |
| Build | A 1 KB Python function builds and deploys in about 5 seconds. |
| Max execution time | 900 s system-wide (docs); the function's own timeout was set to 60 s. |
| Project pause rule | Pricing page: "Free projects are paused after 1 week of inactivity." The docs do not define "activity". The project record carries `consoleAccessedAt`, `firstAccessedAt` and `$updatedAt`; baseline right after setup: console 15:04:56, first access 15:19:36. Whether scheduled runs move these is checked below. |

**What this means for the collector.** The plan polls every host every 30 minutes. A free Appwrite
function can run at most once an hour, at a time Appwrite picks, so a host would be polled hourly
at best, and the freshness figure (target: p95 under 60 minutes) would sit right at its limit with
no margin. Two functions could be run at independent intervals to get two polls an hour, but their
start times are not under our control and could coincide. One run could cover all 286 hosts in
about a minute (the five-host test shows the real timing below), and the 900-second ceiling is not
the constraint; the schedule is.

## Appwrite collector: first manual run (2026-12-02)

Function `heartbeat` (renamed "collector"), python-3.12, interval 60 minutes, timeout 600 s. First full run, execution 6b1039f5cade80526f15: completed, 188 s, 282 of 286 hosts ok, 17 open incidents, 286 state rows written, `site/now` row written, heartbeat row appended. 1,120 incident detail fetches were deferred by the per-run budget (1,200) and catch up on later runs. The website, on https://fault-lines-eight.vercel.app, read the public row directly from Appwrite (CORS ok, 17 rows shown, "Updated once an hour. Last full check 8 minutes ago.").
Not yet shown: that scheduled (not manual) runs fire, and whether they count as activity for the 7-day inactivity pause. Both are checked below as runs arrive.

## Numbers side by side (2026-12-02)

| | Cloudflare Worker (30 shards, one run a minute) | Appwrite function (hourly) |
|---|---|---|
| Limit hit | 10 ms CPU line: latest 100 runs p50 8.4 ms, p95 22.1 ms, p99 27.0 ms, **42% of runs over 10 ms**, every run still ended `success` | none: 600 s timeout, 0.5 vCPU, 512 MB |
| Run time | milliseconds of CPU, a slice of the hosts each minute | first full run 188 s for 286 hosts (heavy: every host's state was new); later runs should be shorter, see below |
| Freshness | each host every 30 minutes | each host once an hour (deviation logged) |
| Writes Neon | yes | no (credential stays with the builder) |
Scheduled-run times are added here as they arrive.

## Appwrite can write to Neon: prepared, off (2026-12-02)

The function carries a Neon writer that stays dormant until a function variable named `NEON_COLLECTOR_URL` exists (the same variable and the same `collector` role as the Worker). Code: `appwrite/collector/neon.py` (the Worker's upserts from `worker/src/flush.ts`, sent as one transaction through Neon's HTTP SQL endpoint, standard library only) and the hook in `appwrite/collector/main.py`. With the variable set, each run normalises the incident details it fetched (`collector/normalise.py`, shipped beside `main.py` with a `requirements.txt` for pydantic), writes them with the `ingest_run` row (`shard = -1` marks Appwrite), and a failed write fails the run and makes the next run fetch those incidents again. It writes only what changed since the last run, so it does not re-send history; the upserts are idempotent, so running beside the Worker is safe.
Tested: 9 tests with a fake transport; and one read-only check of the real endpoint with the read-only role (`select`s only: 13 Twilio incidents, last Worker flush 16:00 UTC, one result per statement). Nothing was written to Neon and no credential was put in Appwrite. The live function has not been redeployed with this code yet, so the scheduled-run check stays clean.
To turn it on the builder adds the variable in Appwrite (Functions, collector, Settings, Variables) and says so; then the new package is deployed.

## Appwrite to Neon: live (2026-12-02 16:29 UTC)

The user approved storing the collector URL in Appwrite and added `NEON_COLLECTOR_URL` to the function themselves. Deployed `appwrite/dist/collector.tar.gz` (the archive is built by `appwrite/package.py` and uploaded by public URL, since the hosted tool cannot read local paths). The function's build command is `pip install -r requirements.txt` (pydantic for `normalise.py`); the first Neon run before that failed with `No module named 'pydantic'` and failed the run, as designed, with nothing lost (the incidents were forgotten and fetched again).
Verified run 6b104737cb9e597f6916 (manual, new deployment): completed in 42 s, 285 of 286 hosts ok, 20 open incidents, no errors. Read back from Neon with the read-only role: an `ingest_run` row with `shard = -1`, 285 ok, 0 failed, `rows_new` 4. The Worker keeps running beside it as backup; both write idempotent upserts.
Scheduled run 15:50 UTC: completed in 102 s, 285 ok. Scheduled runs with the Neon writer are checked next.
Security note: the variable was created as non-secret, so Appwrite's API returns its value in plain text to anyone with project access. Recreate it with Secret on and consider rotating the collector password (the user's step).

Scheduled runs so far: 15:50:49 UTC (102 s, 285 ok, before the Neon writer), 16:50:49 UTC (47 s, 285 ok, no errors, wrote to Neon: `ingest_run` shard -1, 3 new incidents). The schedule is a steady 60 minutes. Cloudflare keeps running as backup; a third scheduled run is due 17:50 UTC.

## Three scheduled runs with the Neon writer (2026-12-02 to 12-03)

Scheduled runs 16:50, 17:50 and 18:50 UTC all completed (47 s, 108 s, 43 s; 285 of 286 hosts ok; no errors) and each wrote an `ingest_run` row with `shard = -1` to Neon (3, 10 and 9 new incidents), read back with the read-only role. The schedule is a steady 60 minutes. Project timestamps visible through the API (`$updatedAt`, console, first and MCP access) did not move during these runs, so whether scheduled runs count as activity for the 7-day pause is still unconfirmed; the daily freshness check reads the latest Appwrite row and will show if the feed stops.
Retiring the Cloudflare cron: not done. Terraform could not plan it safely from here (without the GitHub and Vercel tokens its plan wanted to replace the KV namespace and the Worker script, so it was discarded unapplied), and a direct Cloudflare API call to clear the schedule was blocked by the session's permission mode. It needs the builder's go-ahead to run one narrow call (clear the schedules of `faultlines-collector`) or a change of permission mode. The Worker keeps running as the backup writer until then.

## Credential rotation and the next scheduled runs (2026-12-03)

The builder rotated the Neon collector password and recreated `NEON_COLLECTOR_URL` in Appwrite as a Secret (the API now returns an empty value for it), and updated the Worker secret. Checked afterwards with the read-only role: the Appwrite runs at 22:50 and 23:50 UTC wrote `shard -1` rows (285 and 282 hosts ok), and the Worker flushed at 00:30 UTC (`shard 0`). Nine scheduled Appwrite runs in a row have completed. The Worker cron is still on; retiring it waits for the builder's go-ahead, because the one earlier attempt was denied.

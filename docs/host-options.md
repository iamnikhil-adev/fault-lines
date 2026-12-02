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
| **Modal, Starter** | Not stated on its pricing or billing pages. GPUs need a payment method; this job does not use GPUs. Check at sign-up | Not always-on: a function runs when scheduled, billed per second, nothing for idle time | Per-second billing of CPU and memory from a $30 monthly allowance | Permanent: "$30 / month free credits"; Starter "has no monthly fee"; billed only if the $30 is exceeded | Python-native `modal.Cron` or `modal.Period`; pricing lists "5 deployed crons" on Starter | Terms bar crypto mining, DoS, peer-to-peer sharing and file hosting, and require lawful use; no ban on scheduled fetching. They refer to separate "No-Fee Use Limitations", which I could not find | **Yes, best fit** |
| **GitHub Actions, scheduled workflow (public repo, hosted runner)** | No | Scheduled, not always-on; runs can be delayed or dropped at high load; shortest interval 5 minutes | Standard hosted runner | Permanent for public repositories, but scheduled workflows are switched off after 60 days without repository activity (the repo already has a keep-alive for this) | Yes, Python, cron | **Risk.** Hosted runners may not be used for "any other activity unrelated to the production, testing, deployment, or publication of the software project associated with the repository", nor for activity that places a disproportionate burden; "excessive usage may result in the restriction of access". A 24/7 poller of third-party sites is a data pipeline, which is arguably outside that | Technically yes; terms are a real risk |
| **Render, free web service** | Not required to create one (the docs speak of a payment method being optional) | **Sleeps**: spins down after 15 minutes without inbound traffic; wakes on the next request in about a minute; may restart at any time | Free instance; local files lost on spin-down | Permanent, 750 free hours a month | **No free cron jobs**: "Other service types don't support Free instances". Would need an outside trigger to keep it awake | Free services may be suspended for "uncommonly high" outbound traffic (this job is small) | No: needs a second scheduler to wake it |
| **Railway, Free plan** | No | Sleeps after 5 to 10 minutes without outbound traffic | $1 a month of usage buys about 0.05 vCPU or 100 MB RAM around the clock; up to 1 vCPU / 0.5 GB per service | Permanent $1 a month; the $5 trial is one-time for 30 days | **Cron jobs are not available on Free** (only on Trial and Hobby, $5 a month) | Fair-use terms apply | No: no scheduler, and $1 a month is tight |
| **Appwrite Cloud, Free plan** | Not stated | Scheduled functions; **free projects are paused after 1 week of inactivity** (whether scheduled runs count as activity is not stated) | 0.5 CPU, 512 MB; 2 functions per project; 750K executions a month | Permanent | Python runtime and cron schedules (not verified from the page I could open; the docs host did not resolve) | Not read | Possible; the pause rule is a risk |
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

## Recommendation: Modal, Starter plan

It is the only listed host that meets every stated need on paper: free permanently, Python is the
native language, a scheduler is built in, and the job is far inside the allowance. Rough size:
a pass of about a minute at the smallest container, 1,440 passes a month, is well under a dollar
of the $30 monthly compute, and the terms do not forbid polite scheduled fetching.

Conditions, all to be checked by the builder at sign-up (I will not sign up for anything):
1. **If any step asks for a card, stop and tell me.** The pages I could read do not say whether
   Starter needs one. If it does, Modal is out and the choice is GitHub Actions or the laptop.
2. **Set a spend limit of $0** (Modal bills only if the $30 is exceeded); I will confirm it exists.
3. The "No-Fee Use Limitations" the terms refer to must not forbid scheduled outbound fetching;
   I could not find that document.

If Modal fails a condition: **GitHub Actions** is the next technical fit (the repository already
uses it), but its terms are a real risk for a continuous poller and runs are best-effort; the
**laptop fallback** is the safe, plan-sanctioned answer, with live status only while it is on.

## What changes if the collector moves

The Python collector in `collector/` already normalises incidents the same way as the Worker, so
the new job would poll, normalise and write to Neon directly. Two things need a design, not just a
move: the per-host ETag and seen-hash state (now in Cloudflare KV; it would go to a Neon table),
and the two read endpoints the site calls (`/v1/freshness`, `/v1/open-incidents`; the Worker could
keep serving them from Neon, or the site could read a published file). The Worker keeps running
unchanged until a replacement is proven, and the G10 deviation stays open until then.

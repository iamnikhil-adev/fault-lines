# Labelling guide

You label **one status-page update at a time**, using only its text and the name of the service
that posted it. Do not look the incident up, and do not use what you know about the service's
architecture. Two fields.

## `upstream_named`

Which **other** provider does this text name as involved in the problem?

| Value | Use when |
|---|---|
| a provider from the list | The text names another company or its product as a cause of, or involved in, this problem. |
| `unknown` | The text says or clearly implies an outside party is involved but does not say who ("our provider", "an upstream vendor", "third party"), **or** it names an outside party that is not in the provider list. |
| `none` | The text points at no outside party for this problem. This includes silence about causes. |

Rules, applied in this order:

1. **The poster is never its own upstream.** A service naming itself, its own products, regions or
   teams is `none`. A subsidiary or brand of the same company as the poster is also the poster.
2. **Naming must be tied to this problem.** A mention that is only a feature, an integration list,
   a workaround or a support channel is `none`.
3. **Integrations count when the other side is blamed.** "Slack notifications are failing because
   Slack is having an incident" → Slack. "Slack notifications are delayed" with no word on Slack's
   side being at fault → `none`: the integration's name describes what broke, not why.
4. **A product or region name identifies its owner.** "us-east-1", "S3", "EC2" → Amazon Web
   Services. "europe-west2", "GCS" → Google Cloud. "Workers", "Cloudflare" → Cloudflare. A bare
   geography ("our EU region", "Frankfurt") names no provider.
5. **Explicit denial wins.** "This is not related to AWS" → ignore that mention.
6. **Suspicion counts.** "We believe this is caused by Fastly" → Fastly.
7. **Several providers:** pick the one the text calls the root cause; if none is singled out, the
   first one named as involved.

## Unclear and skip

- **Unclear** is for an update where, after applying the rules above, you still cannot choose
  between two values (for example, the text is cut off mid-sentence or is unreadable). It is stored
  as a label, left out of the scores, and the number of unclear items is reported.
- **Skip** is not a label: it moves the update to the end of your queue for this session. Use it
  when you want to think or look at the guide, then come back. Do not use it to avoid hard cases;
  a hard case that stays hard is "unclear".

## `stated_start_at`

The time the text says the **problem started**, converted to UTC (`YYYY-MM-DD HH:MM`).

- Fill it only if the text states a start ("since 14:05 UTC", "starting at 09:30 PT",
  "between 10:00 and 10:40 UTC" → 10:00).
- Leave it empty for post times, resolution times, "earlier today", "a few hours ago" or any
  relative wording.
- Time zone given: convert it. No zone given: assume UTC only if the page posts in UTC; otherwise
  leave empty.
- Date not given: use the date of the update. If that would put the start after the update was
  posted, use the previous day.

## Worked examples

All examples are made up. "Poster" is the service whose page carries the update. Unless noted, the
update was posted on 2025-03-02.

| # | Poster | Update text | `upstream_named` | `stated_start_at` | Why |
|---|---|---|---|---|---|
| 1 | Acme CI | "We are investigating elevated build failures." | none | empty | No outside party. |
| 2 | Acme CI | "Builds are failing due to an outage at our upstream provider." | unknown | empty | Outside party, unnamed. |
| 3 | Acme CI | "Since 14:05 UTC, GitHub webhooks are not reaching us because of an incident at GitHub." | GitHub | 2025-03-02 14:05 | Named and blamed; start stated. |
| 4 | Acme Mail | "Slack notifications from Acme are delayed. We are working on a fix." | none | empty | Rule 3: Slack is what broke, not the stated cause. |
| 5 | Acme Mail | "AWS reports connectivity problems in us-east-1, affecting message sending." | Amazon Web Services | empty | Named and tied to the problem. |
| 6 | Acme Shop | "S3 error rates are high, so product images may not load." | Amazon Web Services | empty | Rule 4: S3 identifies AWS. |
| 7 | Acme Shop | "Customers in our EU region may see slow checkouts starting 09:30 CET." | none | 2025-03-02 08:30 | A geography names no provider; CET converted. |
| 8 | Acme Pay | "Acme Pay's own fraud service is returning errors, which delays payouts." | none | empty | Rule 1: self-mention. |
| 9 | Acme Auth | "Logins failed between 10:00 and 10:40 UTC. This was not related to Fastly, our CDN." | none | 2025-03-02 10:00 | Rule 5: denial. |
| 10 | Acme Docs | "While our site is down, follow us on X for updates." | none | empty | Rule 2: support channel. |
| 11 | Acme Docs | "We suspect the Cloudflare issue reported this morning is causing 5xx errors." | Cloudflare | empty | Rule 6; "this morning" is not a stated start. |
| 12 | Acme CRM | "Our database vendor is performing emergency maintenance." | unknown | empty | Outside vendor, unnamed. |
| 13 | Acme CRM | "Email delivery via TinyRelay is delayed." | none | empty | Rule 3, even for a small vendor. |
| 14 | Acme CRM | "TinyRelay, our email vendor, is down, so invites are not arriving." (TinyRelay is not in the list) | unknown | empty | Outside party not in the list. |
| 15 | Acme Maps | "Fastly traffic is affected by a Google Cloud networking incident, which is the root cause." | Google Cloud | empty | Rule 7: the stated root cause. |
| 16 | Acme Video | "Resolved at 18:20 UTC. The incident began at 23:50 UTC yesterday." | none | 2025-03-01 23:50 | Start stated, previous day. |

## Edge cases

- **`unknown` vs `none`:** ask "does the text point outside this company for this problem?" Yes but
  no usable name → `unknown`. No → `none`. "Third-party" in a sentence about something unrelated to
  the problem is `none`.
- **A provider mentioning itself:** always `none`, including the parent company and its brands.
- **Regional names:** cloud region codes (`us-east-1`, `europe-west2`) identify the cloud. City or
  continent names do not.
- **Non-English or truncated text:** label what you can read. If the text is unreadable, skip the
  item.
- **Copied provider notices** (the poster quotes another company's status text): label the quoted
  company if it is presented as relevant to this problem.
- **Unsure between two values:** choose by the rules above, not by what is probably true.

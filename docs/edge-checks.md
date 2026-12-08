# Hand checks of dependency edges (step 4.3)

Map: the 12-03 `docs/results/dependency_map.json` (W = 60 minutes, 5,955 tested pairs, 42 edges at FDR 5%). The 12-08 rerun on 270 services (Google Cloud added, plus the incidents synced since) has 65 edges of 6,188 pairs; its new edges are not hand-checked.
A check asks whether public documentation shows the downstream relying on, or being run by the same
owner as, the upstream. Searched 2026-12-03; only the first three search results of each query were
read, so "not documented" means "not found in that look", not "no dependency".

| Edge (upstream to downstream) | Verdict | Source |
|---|---|---|
| linode to cloudways | documented dependency: Cloudways offers Linode as an infrastructure provider | https://support.cloudways.com/en/articles/5120648-which-infrastructure-provider-do-i-have-to-choose |
| github to spacelift | documented dependency: Spacelift runs stacks from GitHub through a GitHub App and push webhooks | https://docs.spacelift.io/integrations/source-control/github |
| github to codefresh | documented dependency: Codefresh pipelines integrate with GitHub through a GitHub App | https://codefresh.io/docs/docs/integrations/git-providers/ |
| mailgun to gorgias | documented dependency: Gorgias sends email through Mailgun or SendGrid | https://docs.gorgias.com/en-US/articles/email-faq-280158 |
| snowflake to launchdarkly | documented integration only (data export to Snowflake); not shown to be needed for the product to work | https://launchdarkly.com/docs/integrations/data-export/snowflake |
| twilio to segment | same owner, not a technical dependency: Segment is a Twilio division | https://www.twilio.com/en-us/press/releases/twilio-completes-acquisition-segment-market-leading-customer-data-platform |
| bitbucket to confluence | same owner (Atlassian); both run on the Micros platform | https://www.atlassian.com/trust/reliability/cloud-architecture-and-operational-practices |
| bitbucket to jira-software | same owner and platform, as above | same |
| bitbucket to jira-service-management | same owner and platform (Jira family), as above | same |
| bitbucket to jira-product-discovery | same owner and platform, as above | same |
| bitbucket to trello | same owner, but Trello runs on the non-Micros platform, so a shared platform does not explain it | same |
| linode to infura | no public documentation found | search "Infura Linode hosting" (3 results read), none relevant |
| snowflake to vimeo | documented use only: Vimeo uses Snowflake as a marketing and BI platform (its real-time video analytics run elsewhere), so an outage there would not stop the product | https://www.casestudies.com/company/snowflake/case-study/how-vimeo-leverages-billions-of-streaming-events-to-generate-customer-insights-with-snowflake |
| twilio to bandwidth, twilio to sinch, vonage to sinch | no independent source: competitors; only vendor marketing mentions shared aggregators, so a common upstream carrier cause is possible but undocumented | https://www.bandwidth.com/twilio-plateau/ (vendor claim, not evidence) |
| mailgun to harvest | no public documentation that Harvest sends through Mailgun; only third-party automation connectors | none found |
| github to assemblyai | no first-party integration found; AssemblyAI has a guide for transcribing files hosted on GitHub | https://www.assemblyai.com/docs/pre-recorded-audio/guides/transcribing-github-files |
| workos to frontegg | no integration; they are competing SSO products | https://workos.com/compare/frontegg |
| crates-io to substack | no link found | none |

Result (20 edges listed above, counting the five Bitbucket rows separately): 4 documented technical
dependencies (Cloudways, Spacelift, Codefresh, Gorgias), 2 documented uses that are not
service-critical (LaunchDarkly, Vimeo), 6 shared-owner pairs (Twilio to Segment, five from
Bitbucket), 8 with no public documentation found. Only the first look was made (a few search results
each), so "not found" does not mean "no dependency". The 20 edges were chosen from the top of the
list by q-value without regard to whether they would pass; about half the checked edges have an
explanation in public documentation, and the rest are unexplained correlations. Edges between
members of one company's product family (the Atlassian rows) are a known weakness of a correlation
map: shared owners explain them, not provider dependence.

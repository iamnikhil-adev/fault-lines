# Hand checks of dependency edges (step 4.3)

Map: `docs/results/dependency_map.json` (W = 60 minutes, 5,955 tested pairs, 42 edges at FDR 5%).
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
| linode to infura | not documented in a quick search | none found |
| twilio to bandwidth | not checked (competitors; no documented link known) | none |
| twilio to sinch, vonage to sinch | not checked (competitors; a shared carrier or a common cause is possible) | none |
| mailgun to harvest, github to assemblyai, snowflake to vimeo, workos to frontegg, crates-io to substack | not checked | none |

Result: 11 of 20 chosen edges checked with a source (6 shared-owner or platform, 5 documented
technical dependency or integration), 1 searched and not found, 8 not checked. The 20-edge check of
step 4.3 is therefore not complete. Edges between members of one company's product family (the
Atlassian rows) are a known weakness of a correlation map: shared owners explain them, not provider
dependence.

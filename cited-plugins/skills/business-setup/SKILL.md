---
name: business-setup
description: Add a business to Cited, fill in its profile, buyer personas and offerings, and draft the buyer questions its audits ask
---

# Business Setup Workflow

Use the Cited tools to add a business and give the audit enough context to ask good buyer questions.

## Steps

1. **Account**: call `account_status`. If no one is signed in: where `agent_signup` is among your tools, call it and show the user the link and code with which they take over the business (until they do, the account can add 1 business); on a hosted connector, call `setup_business` and the assistant asks the user to sign in to Cited, where a new user creates a free account.
2. **Add the business**: call `setup_business` with `website`. Cited reads the site and fills in the name, industry, profile, buyer personas and offerings you don't pass; `prefilled_from_site` lists what it filled and `site_read` says if the read failed. Show the user what it found.
3. **Profile**: call `setup_business` again with `business_id` to fix anything wrong or add what you learn from the user: `one_line_description`, `primary_customer`, `problem_solved`, `offering_type`, `primary_market`, `service_areas`, `goals`.
4. **Personas and offerings**: in the same call pass `personas` (`{name, description}`) and `offerings` (`{name, description, category}`). Change one with `{id, ...}` and remove one with `{id, remove: true}`.
5. **Questions**: `draft_questions` drafts the buyer questions each audit asks AI (5 by default, `count` for more, up to 25 in the set). It returns `job_id`; call it again with `job_id` to collect them. Pass `focus` to steer them toward one product, service or market, `add=true` to draft more into the set, or `regenerate=true` for a new set. Review them with the user and pass `questions=[...]` to save their edits. Keep the same questions from one audit to the next so `compare_audits` can measure change.
6. **Check**: `get_business` with `business_id` shows the profile, personas, offerings, question set and recent audits.

Then continue with the `geo-audit` skill for the quote and the audit.

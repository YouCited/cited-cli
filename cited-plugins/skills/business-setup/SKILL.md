---
name: business-setup
description: Add a business to Cited, fill in its profile, buyer personas and offerings, and draft the buyer questions its audits ask
---

# Business Setup Workflow

Use the Cited tools to add a business and give the audit enough context to ask good buyer questions.

## Steps

1. **Account**: call `account_status`. If no one is signed in: where `agent_signup` is among your tools, call it and show the user the link and code with which they take over the business (until they do, the account can add 1 business); on a hosted connector, call `setup_business` and the assistant asks the user to sign in to Cited, where a new user creates a free account.
2. **Propose**: call `setup_business` with `website`. Cited reads the site and returns a `proposal` (name, industry, profile, goals, discovery channels, success in six months, buyer personas, offerings) and saves nothing. `guessed` lists the answers it guessed (goals, channels, success: a site rarely states them); the rest came from the site, and `site_read` says if the read failed. If the account already has this website, the result names that business instead.
3. **Confirm**: show the user the answers as a short list, say which are guesses, and ask whether they look right. Then call `setup_business` with `website`, their corrections and `confirm=true` to add the business (pass `offerings` or `personas` as the full list to keep; `[]` keeps none). Never add it without their yes. Some apps show the user a form or an editable card for this instead; when the user confirmed there, the result already says the business was added.
4. **A business an audit filled in**: a free or voucher audit fills in the business it makes from the site, and the user confirms it once they take it over. When `get_business` says `profile_confirmed: false`, call `setup_business` with that `business_id` and no `confirm` for its answers, show them as in step 3, then call it again with their corrections and `confirm=true`.
5. **Changes later**: call `setup_business` with `business_id` to fix anything or add what you learn from the user (saved at once): `one_line_description`, `primary_customer`, `problem_solved`, `offering_type`, `primary_market`, `service_areas`, `goals`. In the same call pass `personas` (`{name, description}`) and `offerings` (`{name, description, category}`). Change one with `{id, ...}` and remove one with `{id, remove: true}`.
6. **Questions**: `draft_questions` drafts the buyer questions each audit asks AI (5 by default, `count` for more, up to 25 in the set). It returns `job_id`; call it again with `job_id` to collect them. Pass `focus` to steer them toward one product, service or market, `add=true` to draft more into the set, or `regenerate=true` for a new set. Review them with the user and pass `questions=[...]` to save their edits. Keep the same questions from one audit to the next so `compare_audits` can measure change.
7. **Check**: `get_business` with `business_id` shows the profile, personas, offerings, question set and recent audits.

Then continue with the `geo-audit` skill for the quote and the audit.

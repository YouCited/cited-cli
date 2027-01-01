# Submitting Cited to the ChatGPT plugin directory

How the package in `chatgpt-plugin/` gets into ChatGPT's plugin directory, who does each step, and what the review checks. Written 2027-01-01 from OpenAI's pages as they read that day: [Submit plugins](https://developers.openai.com/apps-sdk/deploy/submission), [Plugin guidelines](https://developers.openai.com/plugins/plugin-guidelines), [Submission errors](https://developers.openai.com/plugins/deploy/submission-errors). Read them again before a resubmit; they change.

The Claude directory's story, and why its address offers fewer tools, is in YouCited/cited `backend/docs/features/MCP_ADDRESSES.md`.

## Where it stands

| Piece | State on 2027-01-01 |
|---|---|
| Package (`plugin.json`, `mcp.json`, skill, icons) | Ready. `tests/test_chatgpt_plugin.py` keeps it in step with the server |
| Server address `https://mcp.youcited.com/mcp/chatgpt` | Live: 18 tools, no purchases, starts with no sign-in |
| Organization verification at OpenAI | Not started (the Grattan Solutions organization shows "Start" for both Individual and Business) |
| Demo recording | Not recorded |
| Reviewer test account | To be checked: it needs a password sign-in and sample data |
| Domain token | Route is live and answers 404 until the token is set |

## Steps, in order

1. **John: verify the organization** as a business at platform.openai.com/settings/organization/general. The directory shows the name of the verified identity, not `developerName` from the ZIP, so verify the name that should appear (Grattan Solutions LLC, the company the terms and privacy pages name). Only an organization owner can submit.
2. **Build the ZIP** from `chatgpt-plugin/` (command in its README) after adding `review.demo_recording_url`.
3. **John: upload the ZIP** at platform.openai.com/plugins and pick the verified identity.
4. **Domain token.** The dashboard gives a token and a URL, `https://mcp.youcited.com/.well-known/openai-apps-challenge`. Set `OPENAI_APPS_CHALLENGE_TOKEN` in YouCited/cited `backend/routes/mcp.py`, merge, wait for the deploy, check the URL returns the token alone as plain text, then John presses Verify Domain. The token is not a secret.
5. **Automated checks.** The dashboard scans the live server (up to 2 hours) and lists findings. Package findings need a new ZIP; server findings need a backend change and a rescan.
6. **John: enter the reviewer account** under Review details: login URL https://youcited.com/login, the email and the password. Never put them in the ZIP, this repo or a project file.
7. **John: tick the policy attestations and press Submit for review.** One review at a time per plugin. The answer comes by email.
8. **After approval, John presses Publish plugin.**

## What the review checks, and how the package answers

- **Name (1.3).** No "generic single-word dictionary names not tied to your brand", and no "MCP" or "Plugin" in the name. Cited is the product's name. On 2027-01-01 no plugin in ChatGPT's directory was named exactly Cited (CitedSEO, Citedy, Get AI Cited and others exist). Claude's directory had one, and the listing there went live as YouCited; use that name here too if the review objects.
- **Description (1.3).** No comparisons, no claims that can't be checked, no prices, trials, discounts or promotions. The copy says what Cited measures and does, and never names a price. It once promised "the fixes that get you cited"; don't bring that back.
- **Side effects are never hidden (1.2d).** The long description lists what the tools change and when credits are used, including that a scheduled re-check uses credits each time it runs. Claude's directory declined a listing that said every spend asks first.
- **No purchases (5.1).** No credits, plans or checkout links inside the plugin. `/mcp/chatgpt` hides `buy_credits` and `agent_signup` and points to the pricing page; `review.commerce` is `false`.
- **Test account (1.4).** Fully featured, with sample data, no new sign-up and no code by email, text or app.
- **Tool hints (6.3).** Every tool sets `readOnlyHint`, `destructiveHint` and `openWorldHint` as plain booleans, and each must be true to what the tool does. See the table below.
- **Tool descriptions (6.1).** They describe; they never tell the model to prefer Cited or to call another plugin.
- **Cards (6.5).** The two cards load nothing from outside domains, so there is no frame domain to explain.

## The reviewer account needs

The five positive cases in `plugin.json` are what the reviewer runs. The account must make the last three work:

- a password sign-in at youcited.com/login, with the email already verified;
- one business with a question set of five questions (case 3 reads it);
- at least 15 credits (case 4 runs a full audit when it costs under 15; a five-question audit is 10);
- one finished paid audit with open recommendations (case 5 lists them and writes a fix, which is free once per open item).

Top it up with an admin voucher, and never turn mock mode on for it.

## The demo recording

One take in ChatGPT with the plugin connected, showing the five positive cases in order: the quick check with no sign-in and its report card, a docs question, the sign-in ask and the account, the price and the confirmation before a full audit, then recommendations and one fix. It needs a link the reviewer can open without an account.

## Tool hints

OpenAI's reading: read-only means it changes nothing; destructive means it deletes, overwrites, spends or cannot be taken back; open world means it reads or writes public or open-ended things such as websites and web addresses, and "a tool confined to a bounded private account" may say false. The guidelines say a written reason for each hint is no longer required, while the errors page still lists one; the table has a reason ready for each.

| Tool | Read-only | Destructive | Open world |
|---|---|---|---|
| `free_audit` | false: Starts an audit and saves its report page. | false: Only adds a new report; changes or deletes nothing that exists. | true: Reads the public website it is given and asks an AI model about it. |
| `account_status` | true: Only reads. | false: Read-only. | false: Reads the signed-in user's Cited account and Cited's price list. |
| `setup_business` | false: Saves a business to the user's Cited account. | true: An update overwrites the saved profile and can remove buyer personas and offerings. | true: Reads the website it is given to propose the answers. |
| `get_business` | true: Only reads. | false: Read-only. | false: Reads the user's own Cited account. |
| `get_agent_brief` | true: Only reads. | false: Read-only. | false: Reads the user's own Cited account. |
| `draft_questions` | false: Drafts and saves the business's question set. | true: Replaces the saved question set. | false: Works from the business profile saved in the user's Cited account. |
| `quote_audit` | true: Only reads; nothing is charged. | false: Read-only. | false: Reads the user's own Cited account and Cited's prices. |
| `run_audit` | false: Starts an audit and spends credits. | true: Spends the user's credits. It returns the cost first and runs only with confirm=true. | true: Reads the business's website and asks AI models that search the web; with a voucher the website is any address the user gives. |
| `get_audit` | true: Only reads. | false: Read-only. | false: Reads an audit saved in the user's Cited account. |
| `check_audit` | true: Only reads. | false: Read-only. | false: Reads one saved Cited report by its token. |
| `compare_audits` | true: Only reads. | false: Read-only. | false: Reads two audits saved in the user's Cited account. |
| `schedule_recheck` | false: Saves or stops a schedule of repeat audits. | true: Each scheduled run spends credits, and a new schedule replaces the old one. | true: Each run is an audit, and alerts can go to a web address the user gives. |
| `get_recommendations` | true: Only reads. | false: Read-only. | false: Reads recommendations saved in the user's Cited account. |
| `update_recommendation` | false: Saves a recommendation's status. | false: Only marks an item done, dismissed or open again; nothing is deleted and the mark can be set back. | false: Changes one item in the user's own Cited account. |
| `generate_fixes` | false: Writes fix files and saves them. | true: Can spend credits and, with regenerate, replaces an earlier fix. A call that would spend returns the price first. | false: Writes from the audit and site check already saved in the user's Cited account. |
| `get_fixes` | true: Only reads. | false: Read-only. | false: Reads fixes saved in the user's Cited account. |
| `update_fix` | false: Saves a fix's status. | false: Only marks a fix done or re-checks it; nothing is deleted. | true: The verify action reads the user's live website. |
| `search_docs` | true: Only reads. | false: Read-only. | true: Reads Cited's public help pages. |

The hints come from the tool definitions in YouCited/cited `backend/services/agent_tools/`; a test there pins which tools are open world.

## After it is listed

- A new package version replaces the listing when John publishes it.
- A change to the server's tools is published from the dashboard too, and publishing it makes signed-in users reconnect. So batch tool changes for this address and tell John before one ships.
- A rejection email says why. Fix and upload a corrected ZIP, or reply to that email to appeal.

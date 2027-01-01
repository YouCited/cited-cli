# Cited plugin for ChatGPT

Submission package for the ChatGPT plugin directory: `plugin.json` (listing, review test cases, publication), `mcp.json` (the hosted server's ChatGPT variant at `https://mcp.youcited.com/mcp/chatgpt`, with its sign-in settings), the onboarding skill and the icons.

Build the ZIP from this folder, then upload it at https://platform.openai.com/plugins:

```bash
cd chatgpt-plugin && zip -r ../cited-chatgpt-plugin.zip . -x README.md
```

**No purchases in ChatGPT.** OpenAI's plugin guidelines (5.1) ban selling credits or linking to checkout inside a plugin. The `/mcp/chatgpt` variant (`backend/services/mcp_profiles.py` in YouCited/cited) hides `buy_credits` and `agent_signup` and points users at https://youcited.com/pricing when the balance is short, so `review.commerce` is `false` and the listing copy names no prices. Keep it that way when editing the copy.

**Sign-in is `mixed`.** The address answers `free_audit`, `check_audit`, `search_docs` and `account_status` with no sign-in and asks for one on every other tool, so `mcp.json` declares `extensions["com.openai"].auth` with `type: "mixed"`. OpenAI requires `authorizationUrl`, `tokenUrl` and `client.mode` there even though the server publishes discovery metadata; with `dcr` it also needs `registrationUrl`. The values are the hosted server's own (`https://mcp.youcited.com/.well-known/oauth-authorization-server`), and `tests/test_chatgpt_plugin.py` (and the live check) fail when they drift. Never set the type to `none`: most tools are protected.

**The listing says what each audit asks.** The quick check asks ChatGPT only; a full audit asks ChatGPT, Gemini and Claude models. Keep the copy in step with prod (`LIGHT_AUDIT_CITATION_PROVIDERS` and the default models in YouCited/cited).

**Review cases start with no sign-in.** OpenAI wants exactly five positive and three negative cases. The first two positives run before any sign-in, the third shows the sign-in ask, and the last two need the reviewer account. A negative case has only `description` and `prompt`, so its description also says what should happen.

The steps, who does each and what the review checks are in [docs/chatgpt-directory-submission.md](../docs/chatgpt-directory-submission.md).

**The listing states what the tools change.** The long description says when credits are used, including that a scheduled re-check uses credits each time it runs, and never promises a result ("get cited"). The directory shows the developer name of the verified OpenAI identity, whatever `developerName` says.

Before submitting, add `"demo_recording_url": "<video URL>"` under `review` in `plugin.json` and enter the reviewer test account in the portal (never in this package).

`free_audit`, `run_audit` and `get_audit` results show as a report card in ChatGPT (the MCP Apps standard). The card is served by the hosted server (`backend/services/mcp_apps/` in YouCited/cited), so nothing in this package changes when the card does.

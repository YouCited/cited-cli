# Cited plugin for ChatGPT

Submission package for the ChatGPT plugin directory: `plugin.json` (listing, review test cases, publication), `mcp.json` (the hosted server's ChatGPT variant at `https://mcp.youcited.com/mcp/chatgpt`, OAuth through discovery and dynamic client registration), the onboarding skill and the icons.

Build the ZIP from this folder, then upload it at https://platform.openai.com/plugins:

```bash
cd chatgpt-plugin && zip -r ../cited-chatgpt-plugin.zip . -x README.md
```

**No purchases in ChatGPT.** OpenAI's plugin guidelines (5.1) ban selling credits or linking to checkout inside a plugin. The `/mcp/chatgpt` variant (`backend/services/mcp_profiles.py` in YouCited/cited) hides `buy_credits` and `agent_signup` and points users at https://youcited.com/pricing when the balance is short, so `review.commerce` is `false` and the listing copy names no prices. Keep it that way when editing the copy.

Before submitting, add `"demo_recording_url": "<video URL>"` under `review` in `plugin.json` and enter the reviewer test account in the portal (never in this package).

`free_audit`, `run_audit` and `get_audit` results show as a report card in ChatGPT (the MCP Apps standard). The card is served by the hosted server (`backend/services/mcp_apps/` in YouCited/cited), so nothing in this package changes when the card does.

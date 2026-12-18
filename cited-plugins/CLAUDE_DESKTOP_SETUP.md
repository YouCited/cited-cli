# Setting Up Cited for Claude Desktop

This guide walks you through connecting Claude Desktop to the Cited GEO platform. Once set up, you can ask Claude to audit your business's AI search presence, get recommendations, and make fixes, all through conversation.

## What You Need

- **Claude Desktop** app installed
- **A Cited account** at [youcited.com](https://youcited.com)

## Option A: Custom Connector (recommended)

The simplest setup — no local software required. Claude connects to Cited's hosted MCP server directly.

1. Open Claude Desktop
2. Go to **Settings** (gear icon or Claude menu)
3. Navigate to **Customize > Connectors**
4. Click **"+"** then **"Add custom connector"**
5. Enter the server URL: `https://mcp.youcited.com/mcp`
6. Click **Add**

Your browser will open to authenticate with your Cited account. After logging in, you'll be redirected back automatically.

> **Note:** Custom Connectors require Claude Pro, Max, Team, or Enterprise. See [Anthropic's guide](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp) for details.

## Option B: Developer Config (mcp-remote)

If Custom Connectors aren't available on your plan, or you prefer the developer config approach:

**Prerequisite:** [Node.js](https://nodejs.org) (LTS) must be installed.

1. Open Claude Desktop
2. Click the **Claude** menu (top-left on Mac, top bar on Windows)
3. Click **Settings**
4. Click **Developer** in the left sidebar
5. Click **Edit Config**

This opens `claude_desktop_config.json`. Add the `mcpServers` section:

```json
{
  "mcpServers": {
    "cited": {
      "command": "npx",
      "args": ["mcp-remote", "https://mcp.youcited.com/mcp"]
    }
  }
}
```

Save the file, then quit and reopen Claude Desktop (Cmd+Q on Mac, or close fully on Windows).

> **Shortcut:** if you have the [Cited CLI](https://github.com/YouCited/cited-cli) installed, `cited agent setup --client claude-desktop --desktop-config` adds this entry for you (it merges into your existing config and backs the file up first). Use either the connector (Option A) or this config, not both — otherwise Cited's tools appear twice.

## Try It Out

Start a new conversation in Claude Desktop and try any of these:

- **"Run a free Cited audit of example.com"** — works before you log in

- **"List my businesses"** — shows all your businesses on Cited
- **"Run a GEO audit on [business name]"** — audits your AI search presence
- **"Check my Cited account status"** — verifies you're connected

On first use, your browser will open to log in to your Cited account. After logging in, you'll be redirected back automatically. This only happens once per session.

## Troubleshooting

**"Not authenticated" or 401 errors:**
- Disconnect and reconnect the Cited connector — this triggers a fresh login
- Or restart Claude Desktop fully (not just close the window)

**Browser login popup doesn't appear (Option B):**
- Make sure Node.js is installed: open a terminal and type `node --version`
- Make sure you saved the config file correctly
- Restart Claude Desktop fully

**"npx not found" error (Option B):**
- Install Node.js from [nodejs.org](https://nodejs.org) (LTS version recommended)
- Restart Claude Desktop after installing Node.js

## What Can Claude Do With Cited?

Once connected, Claude can:

- **Run a free audit** of any site, no account needed
- **Set up your business** and draft the buyer questions an audit asks
- **Run paid audits**: check whether ChatGPT, Gemini, Claude and Google's AI answers cite you, and who they cite instead. Claude shows the price and asks before spending credits
- **Show the report as a card** in the chat, with scores, each question and links to the full report and PDF
- **Get recommendations and fixes**: files and install steps for each one, then verify them on your live site
- **Check your credits** and help you buy more: Claude gives you a checkout link, or charges the card you saved only after you say yes

Just ask Claude in plain English — no commands to memorize.

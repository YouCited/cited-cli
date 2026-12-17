# Cited CLI: testing and hands-off releases

> Moved here on 2026-12-17 from the Claude Doc [Cited CLI: testing and hands-off releases](https://claude.ai/artifact/Fid4t8WYrv8PpaUhMRfVnw) (written Oct 29, 2026). It records what was true then; the code may have moved on, so check it before building on this. The Claude Doc link opens only for the project owner.

## Summary

Move CLI testing and releases into GitHub Actions. That way I can test any change against prod and ship a release without your laptop. Releases still only go out when you ask for one.

- **Testing:** add five automated layers to the 110 mocked unit tests:
  - a fresh install from the built packages
  - a check that the bundled tool list matches prod
  - live prod smoke tests
  - a real Homebrew install on a macOS runner
  - interactive prompt tests
- **Releases:** I start a release workflow from GitHub. It bumps the version, tags and publishes to PyPI, and then a workflow in homebrew-cited updates and tests the formula. The release now needs no laptop: PyPI already publishes from GitHub Actions with the existing `PYPI_TOKEN` secret, and the Mac was only needed for tagging, the formula push and the MCP Registry.
- **What you do:** nothing for the first four PRs. Two optional one-time steps come later: a test account's agent key saved as a GitHub secret, for the logged-in smoke tests, and the MCP Registry key from issue #245.
- **First real run:** 0.8.1 ships through the new pipeline, so there is no Terminal step for you.

## Where we are today

CI is green and fast, but it only tests the source tree with the API mocked. Every bug we hit during the 0.8.0 week (the Homebrew Rust build, the keychain crash, the stale dev environment) got past it, and you found each one on your Mac.

- **What runs:** 138 offline tests on Linux with Python 3.11, 3.12 and 3.13, plus ruff and mypy. The run takes about a minute.
- **What never runs:** the 4 tests in `packages/mcp/tests`, because pytest only looks in `tests/`. There is a `--live` marker, but no live tests use it.
- **Not covered:**
  - macOS, where the keychain bugs lived
  - the packages as users install them (wheels, `uv tool install`, Homebrew)
  - drift between the bundled `tools.json` and the tools prod actually serves
  - anything against the real API
- **Releases:** `release.sh` runs on your Mac, and auto mode won't let me run it there. PyPI publishing already happens in GitHub Actions (`release.yml`, triggered by a version tag). The Mac does only three things: push the tag, rebuild and push the formula, and publish to the MCP Registry.
- **0.8.1:** not released yet. PyPI still shows 0.8.0.

## Testing plan

Six layers. Each one catches a kind of bug the layer below can't, and all but one run without you.

| Layer | What it catches | Runs | Needs from you |
| --- | --- | --- | --- |
| 1. Offline tests | Logic bugs, plus macOS-only and Windows-only path and keychain bugs | Every PR: Linux, macOS and Windows, Python 3.11 to 3.14. Adds the cited-mcp tests and a coverage floor | Nothing |
| 2. Install test | Missing dependencies, broken entry points, version mismatches between the three packages | Every PR: build the wheels, install them in a clean venv and with `uv tool install`, then run `cited --version`, `--help` on every command, and an MCP handshake with `cited-mcp` | Nothing |
| 3. Tool-list drift | A backend tool change that the CLI hasn't picked up | Nightly: compare the bundled `tools.json` with prod's `GET /agent/tools`, and open a PR when they differ | Nothing |
| 4a. Live smoke, no login | API or response-shape changes that break the CLI or cited-mcp | Nightly, after each release, and whenever I need it: `audit free` on a cached domain, `docs search`, `tools list`, and a cited-mcp stdio session against prod | Nothing |
| 4b. Live smoke, logged in | Breaks in the logged-in tools | Same schedule: `status`, `business get`, `audit run` without confirm (returns only a price), `credits buy` (returns only a checkout link), and listing audits, recommendations and fixes | A test account's agent key saved as a GitHub secret |
| 5. macOS keychain | The keychain prompt and crash we hit in 0.8.0 | Every PR, on the macOS runner: run `audit free`, `status` and `logout` with a timeout, with no keychain and with a locked one. A prompt shows up as a hang, which fails the test | Nothing |
| 6. Interactive prompts | Broken confirm and paste prompts | Every PR: drive `audit run` and the login paste fallback through a real terminal with pexpect | Nothing |

Guardrails for the live tests:

- They never pass `confirm=true`, so they never spend credits. The one paid path, a real audit run, stays manual.
- They send a `cited-ci` user agent, so their traffic can be filtered out of usage numbers.
- The free audit always uses the same domain, so it adds at most one free audit a day toward the $50 a day cap.

Still manual: the macOS keychain dialog itself, browser sign-in, a real Stripe purchase, and the Claude and ChatGPT connector screens. Before a big release I'll give you a 5-minute checklist for those.

## Release plan

A release becomes a pull request. When you ask for one, I open a "Release 0.8.x" PR and merge it once every layer above is green. GitHub Actions does the rest.

1. **Release PR (cited-cli):** a small script bumps the version in the four version files and `server.json`, replacing the `sed` lines in `release.sh`. CI runs every layer on that exact code.
2. **Publish (cited-cli `release.yml`):** on merge, the workflow sees a version on main with no tag yet. It builds the three packages and publishes them in order (core, mcp, cli) with the existing `PYPI_TOKEN`. It then creates the GitHub release and the `v0.8.x` tag. The old trigger, pushing a tag, keeps working, so `release.sh` stays as a fallback.
3. **Homebrew (new workflow in homebrew-cited):** runs on a macOS runner every 30 minutes, and whenever I start it.
   - It checks PyPI for a version newer than the formula and regenerates the formula with the same logic as `release.sh`, including the check that adds Rust only when a resource needs it.
   - It runs `brew install`, `brew test` and `cited audit free`, and commits the formula only if they pass.
   - Because it lives in the tap and pushes with its own built-in token, there is no cross-repo token to manage. A formula that fails to build never reaches users.
4. **MCP Registry:** a step in `release.yml` runs `mcp-publisher` with the DNS key from a GitHub secret. Until that secret exists the step is skipped with a warning, the same as today on your Mac. Setting it up is issue #245.
5. **Verify:** after publishing, the workflow installs the new version from PyPI on Linux and macOS and runs the live smoke tests (4a and 4b). It's the same check you did by hand for 0.8.0.

Nothing in this needs your laptop. You can also start a release from the GitHub app by merging the release PR yourself. Later, PyPI trusted publishing can replace `PYPI_TOKEN` (about 5 minutes on pypi.org per package), but it isn't needed to start.

## Order of work and decisions

I start PRs 1 to 4 now and merge each one when it's green, because none of them publishes anything. 0.8.1 is then the first release through the pipeline.

1. cited-cli: layers 1, 2, 5 and 6 (CI matrix, cited-mcp tests, install test, keychain and prompt tests).
2. cited-cli: layers 3 and 4a (tool-list drift, live smoke with no login), plus the version-bump script.
3. cited-cli: `release.yml` publishes on a merged release PR, with the post-release check and the MCP Registry step.
4. homebrew-cited: the formula workflow with `brew install` and `brew test`.
5. Release 0.8.1 through the pipeline. I'll check PyPI, Homebrew and the cached-result line, then report.
6. Layer 4b, once the test account exists.

Decisions for you:

- **Release gate:** my recommendation is no extra gate. A release PR is only merged when you ask for a release, and the tests run first. The other choice is a required approval on the GitHub "Prod" environment, which is one tap in the GitHub app for each release.
- **0.8.1:** my recommendation is to hold it for the pipeline, which should take a day or two. Otherwise you can run `release.sh 0.8.1` in Terminal today.
- **Test account for 4b:** I can create one with `agent_signup` and send you its claim link. You would claim it so it isn't removed after 7 days, then save its agent key as a GitHub secret. I'll write exact steps when we get there.

* [ ] PR 1: offline, install, keychain and prompt tests
* [ ] PR 2: drift check, no-login live smoke, version-bump script
* [ ] PR 3: release workflow
* [ ] PR 4: Homebrew formula workflow
* [ ] Release 0.8.1 through the pipeline
* [ ] Logged-in live smoke (needs the test account)

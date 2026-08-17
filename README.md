# 🐙 GitHub Repo Analyst Agent

Ask natural-language questions about any GitHub repository — issues, pull
requests, activity — powered by Google Gemini and GitHub's **official remote
MCP server**.

## How it's different from the typical MCP GitHub tutorial

Most reference implementations run GitHub's MCP server locally via Docker
(`ghcr.io/github/github-mcp-server`, spawned as a subprocess over stdio).
This project instead connects to GitHub's **hosted** MCP endpoint
(`https://api.githubcopilot.com/mcp/`) over the Streamable HTTP transport.

Practical effect:
- No Docker required, locally or in production
- No container to keep updated — GitHub maintains the server
- Deployable to a plain web host (e.g. Render) since it's just an outbound
  HTTPS call, same as any other API integration

## Architecture

```
Streamlit UI  →  Agno Agent (Gemini)  →  MCPTools (streamable-http)
                                              │
                                              ▼
                          https://api.githubcopilot.com/mcp/
                          (Authorization: Bearer <GitHub PAT>)
                          (X-MCP-Toolsets: repos,issues,pull_requests)
                          (X-MCP-Readonly: true)
```

The agent is stateless per-query — no conversation memory across runs (see
Risks below for why, and what a v2 could add).

## Packages used, and why

| Package | Version | Why |
|---|---|---|
| `streamlit` | `>=1.28.0` | Lightweight web UI, no separate frontend build step — matches the podcast project's stack philosophy |
| `agno` | `>=2.3.0` | Agent orchestration layer with a built-in `MCPTools` class that supports the Streamable HTTP transport, so we don't hand-roll MCP protocol handling |
| `google-genai` | `>=1.0.0` | Required by Agno's `agno.models.google.Gemini` class to talk to the Gemini API |
| `mcp` | `>=0.1.0` | The underlying Model Context Protocol client SDK that Agno's `MCPTools` builds on |

Install:
```bash
pip install -r requirements.txt
```

Docs:
- Agno: https://docs.agno.com
- Agno MCP / Streamable HTTP transport: https://docs.agno.com/tools/mcp/transports/streamable_http
- GitHub MCP server: https://github.com/github/github-mcp-server
- Gemini API: https://ai.google.dev/gemini-api/docs

## Creating your GitHub PAT

We use a **fine-grained** PAT scoped to read-only access — the agent cannot
modify, comment on, or delete anything.

1. Go to `github.com/settings/personal-access-tokens/new`
2. **Repository access**: all repos, or select specific ones
3. **Permissions → Repository permissions**:
   - Contents: Read-only
   - Issues: Read-only
   - Pull requests: Read-only
4. Set an expiration (30–90 days recommended)
5. Generate, copy immediately — GitHub won't show it again

## Running locally

```bash
cp .env.example .env
# fill in GOOGLE_API_KEY and GITHUB_PAT in .env, or paste them in the sidebar at runtime
streamlit run github_agent.py
```

## Deploying to Render

Same pattern as a standard Python web service deployment:

1. Push this project to a GitHub repo
2. Create a new **Web Service** on Render, pointing at the repo
3. Build command: `pip install -r requirements.txt`
4. Start command: `streamlit run github_agent.py --server.port $PORT --server.address 0.0.0.0`
5. Add environment variables in the Render dashboard: `GOOGLE_API_KEY`, `GITHUB_PAT`

I have **not** yet walked through this deployment step live, so treat step 4's
flag syntax as needing verification against Render's current Streamlit
deployment docs before you rely on it — flagging this rather than asserting
it's guaranteed to work first try.

## Risks

- **Rate limits**: GitHub's API (and the MCP server proxying it) is subject to
  GitHub's standard rate limits per token. Not yet measured/benchmarked for
  this project — don't have real numbers to quote here.
- **Prompt injection via repo content**: issue/PR text is untrusted user input
  from the repo's contributors. A malicious issue body could contain text
  designed to manipulate the agent's behavior. The `X-MCP-Readonly: true`
  header mitigates the *impact* (agent can't take destructive actions even if
  manipulated) but doesn't prevent misleading output.
- **No memory**: each query is independent; the agent can't answer "what
  about the second one" as a follow-up. Documented here as a known v1
  limitation, not a bug.
- **PAT expiration**: fine-grained PATs expire; the app will start failing
  auth silently until you notice and rotate the token.

## Validation

To verify this works end-to-end before treating it as "done":
1. Run locally with a real PAT and Gemini key against a small public repo
   you know well (so you can eyeball whether the issue/PR data returned is
   accurate)
2. Try one query per toolset (an issues query, a PR query, a general repo
   question) to confirm all three toolsets are actually reachable
3. Try a query naming a repo that doesn't exist, to confirm it fails
   gracefully rather than hallucinating a fake repo's contents
4. Check the sidebar's read-only claim by attempting a request that implies
   a write action (e.g. "close issue #1") — it should refuse or fail, not
   silently succeed

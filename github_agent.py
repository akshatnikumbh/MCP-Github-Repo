"""
GitHub Repo Analyst Agent
-------------------------
Streamlit app that lets you ask natural-language questions about a GitHub
repository. Built with:
  - Agno (agent orchestration)
  - Google Gemini (reasoning / LLM)
  - GitHub's official REMOTE MCP server (https://api.githubcopilot.com/mcp/)
    connected over Streamable HTTP — no Docker, no local subprocess.

Auth: a GitHub fine-grained Personal Access Token (PAT), sent as a Bearer
token in the Authorization header. See README.md for how to create one.
"""

import os
import asyncio
from textwrap import dedent

import streamlit as st
from agno.agent import Agent
from agno.models.google import Gemini
from agno.tools.mcp import MCPTools, StreamableHTTPClientParams

# GitHub's hosted MCP endpoint. No Docker/local server needed.
GITHUB_MCP_URL = "https://api.githubcopilot.com/mcp/"

# Restrict which GitHub tool groups the agent can see/use.
# Kept identical to the reference implementation on purpose.
GITHUB_TOOLSETS = "repos,issues,pull_requests"

st.set_page_config(page_title="🐙 GitHub Repo Analyst Agent", page_icon="🐙", layout="wide")
st.title("🐙 GitHub Repo Analyst Agent")
st.markdown(
    "Ask natural-language questions about any GitHub repo. Powered by "
    "Gemini + GitHub's official remote MCP server."
)

with st.sidebar:
    st.header("🔑 Configuration")

    gemini_key = st.text_input(
        "Gemini API Key",
        type="password",
        value=os.getenv("GOOGLE_API_KEY", ""),
        help="Get one at aistudio.google.com/apikey",
    )
    if gemini_key:
        os.environ["GOOGLE_API_KEY"] = gemini_key

    github_pat = st.text_input(
        "GitHub Personal Access Token",
        type="password",
        value=os.getenv("GITHUB_PAT", ""),
        help="Fine-grained PAT with read-only Contents, Issues, Pull requests scopes. "
             "See README.md for setup steps.",
    )

    st.markdown("---")
    st.markdown("### Example Queries")
    st.markdown("**Issues**")
    st.markdown("- Show me issues labeled as bugs")
    st.markdown("- What issues are being actively discussed?")
    st.markdown("**Pull Requests**")
    st.markdown("- What PRs need review?")
    st.markdown("- Show me recent merged PRs")
    st.markdown("**Repository**")
    st.markdown("- Summarize the repo's purpose and structure")
    st.markdown("- Show recent activity patterns")

    st.markdown("---")
    st.caption(
        "This agent runs in read-only mode: it cannot open, close, comment on, "
        "or modify anything in the repository."
    )

col1, col2 = st.columns([3, 1])
with col1:
    repo = st.text_input("Repository", value="", placeholder="owner/repo (e.g. facebook/react)")
with col2:
    query_type = st.selectbox("Query Type", ["Issues", "Pull Requests", "Repository Activity", "Custom"])

_templates = {
    "Issues": f"List open issues labeled as bugs in {repo}" if repo else "",
    "Pull Requests": f"Show recent open pull requests in {repo}" if repo else "",
    "Repository Activity": f"Summarize what this repository does and its recent activity: {repo}" if repo else "",
    "Custom": "",
}
query = st.text_area(
    "Your Query",
    value=_templates[query_type],
    placeholder="What would you like to know about this repository?",
)


async def run_github_agent(message: str, pat: str) -> str:
    """Connect to GitHub's remote MCP server and run one query through the agent."""
    server_params = StreamableHTTPClientParams(
        url=GITHUB_MCP_URL,
        headers={
            "Authorization": f"Bearer {pat}",
            "X-MCP-Toolsets": GITHUB_TOOLSETS,
            "X-MCP-Readonly": "true",
        },
    )

    async with MCPTools(server_params=server_params, transport="streamable-http") as mcp_tools:
        agent = Agent(
            model=Gemini(id="gemini-flash-latest"),
            tools=[mcp_tools],
            instructions=dedent("""\
                You are a GitHub repository analyst.
                - Ground every claim strictly in tool results. Never invent issue
                  numbers, PR titles, usernames, or statistics.
                - If the tools return no data for part of the question, say so
                  plainly instead of guessing or filling gaps.
                - Present numeric or tabular data (counts, lists of issues/PRs)
                  as markdown tables when it improves readability.
                - Include direct links to GitHub issues/PRs when the tool
                  results provide them.
                - Keep responses focused and skimmable.
            """),
            markdown=True,
        )
        response = await asyncio.wait_for(agent.arun(message), timeout=120.0)
        return response.content


if st.button("🚀 Run Query", type="primary", use_container_width=True):
    if not gemini_key:
        st.error("Please enter your Gemini API key in the sidebar.")
    elif not github_pat:
        st.error("Please enter your GitHub Personal Access Token in the sidebar.")
    elif not repo:
        st.error("Please specify a repository (owner/repo).")
    elif not query:
        st.error("Please enter a query.")
    else:
        full_query = query if repo in query else f"{query} in the repository {repo}"
        with st.spinner("Analyzing GitHub repository..."):
            try:
                result = asyncio.run(run_github_agent(full_query, github_pat))
                st.markdown("### Results")
                st.markdown(result)
            except asyncio.TimeoutError:
                st.error("Request timed out after 120 seconds. Try a narrower query.")
            except Exception as e:
                st.error(f"Error: {e}")
else:
    st.info(
        "Enter your Gemini API key and GitHub PAT in the sidebar, specify a "
        "repository, then run a query to get started."
    )

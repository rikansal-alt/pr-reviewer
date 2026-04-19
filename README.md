# LangGraph PR Reviewer

Reviews GitHub pull requests with Claude, orchestrated deterministically with LangGraph and deployed on LangGraph Platform.

## Graph

```
START → fetch → plan ──(Send per file)──▶ analyze_file (parallel) → critic → format → post → END
                                                                                        ↑
                                                            interrupt() — human approval
```

- **fetch**: pulls PR metadata + per-file diffs from the GitHub API.
- **plan → analyze_file**: `plan`'s conditional edge emits one `Send` per changed file. LangGraph runs `analyze_file` in parallel. Each returns `findings`, which are appended to state via the `operator.add` reducer.
- **critic**: Claude Opus 4.7 audits the whole review; verdict `pass` | `fail` with notes.
- **format**: deterministic Markdown assembly grouped by severity. If critic failed, a warning banner is prepended.
- **post**: `interrupt()` pauses the run. A caller must resume with `{"approve": true}` or `{"approve": false}`. On approve, the review is posted as a GitHub issue comment.

## Prerequisites

- Python 3.11+
- `ANTHROPIC_API_KEY`
- `GITHUB_TOKEN` (personal access token with `repo` + `pull_requests:write`)
- `LANGSMITH_API_KEY` (required to deploy to LangGraph Platform)

## Local development

```bash
pip install -e .
pip install "langgraph-cli[inmem]"

cp .env.example .env
# fill in ANTHROPIC_API_KEY, GITHUB_TOKEN, LANGSMITH_API_KEY

langgraph dev
```

Open LangGraph Studio at the URL it prints, pick the `pr_reviewer` graph, and invoke with:

```json
{"pr_url": "https://github.com/OWNER/REPO/pull/123"}
```

At the `post` node the run pauses. Resume with:

```json
{"approve": true}
```

## Deploy to LangGraph Platform

1. `git init && git add . && git commit -m "init" && git push` to a new GitHub repo.
2. In [LangSmith](https://smith.langchain.com) → **Deployments → LangGraph Platform → New Deployment**.
3. Connect GitHub, pick your repo, confirm `langgraph.json` is detected.
4. Add env vars: `ANTHROPIC_API_KEY`, `GITHUB_TOKEN`.
5. Deploy. You get a REST endpoint, a hosted Studio, and durable state (so the HITL interrupt survives across restarts).

Invoke the deployed graph via the LangGraph SDK:

```python
from langgraph_sdk import get_client

client = get_client(url="https://YOUR-DEPLOYMENT.us.langgraph.app", api_key="lsv2_...")
thread = await client.threads.create()
run = await client.runs.create(
    thread["thread_id"],
    assistant_id="pr_reviewer",
    input={"pr_url": "https://github.com/OWNER/REPO/pull/123"},
)
# ... later, when it pauses at `post`:
await client.runs.create(
    thread["thread_id"],
    assistant_id="pr_reviewer",
    command={"resume": {"approve": True}},
)
```

## Extensions (in order of payoff)

1. **Retry loop on critic fail** — add a `refine` node that takes the current findings + critique and rewrites them; route `critic → refine → critic` with `attempts < 3` as the guard. This is where the "cycle" feature of LangGraph really earns its keep.
2. **File filters** — skip `package-lock.json`, generated code, vendored deps before fan-out.
3. **Per-line GitHub review comments** — swap `post_issue_comment` for `POST /repos/{o}/{r}/pulls/{n}/reviews` with a `comments[]` array that references exact line numbers from findings.
4. **Webhook trigger** — tiny FastAPI receiver that validates GitHub's `pull_request.opened` webhook signature and kicks off a run on your deployed graph.
5. **Budget guards** — if `len(diff_files) > N` or total patch bytes exceed a limit, summarize first or refuse politely.

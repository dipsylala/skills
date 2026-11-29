# Runtime capabilities

Before you choose model B or C, spawn any agent, run a review the skill requires, or create a worktree, check what this runtime can do by looking at your own tools and settings, not by the client's name. The execution models in step 4 depend on it. For multi-stage work, record the result in the progress file.

| Capability | How to tell | Without it |
| --- | --- | --- |
| Spawn subagents | A tool that starts another agent with its own context | Work as the single owner (model A). For a review the skill requires, do it yourself as a separate pass against the reviewer brief, say it was not independent, offer an independent review in a fresh session with a ready prompt (the reviewer brief's path, the lenses, the requirements and acceptance criteria, and the diff from the baseline to a snapshot of the work saved with `dmw.py snapshot --save review`, keeping both refs until the review is done or declined), and continue without waiting |
| Run subagents in parallel | Several spawn calls in one message, or a background option | Run subagents one at a time, and use model B instead of model C |
| Isolate a subagent's files | A worktree or sandbox option on the spawn tool | Never run parallel writers in one checkout. If you can run git, create worktrees yourself, as below, and give each agent its path; otherwise run engineers one at a time |
| Choose each agent's model | A model parameter on the spawn tool, or agent definitions that set one | Every agent uses the session's model; skip `briefing.md`'s "Choosing models" |
| Message or resume an agent | A tool that sends a follow-up to an agent you spawned | Spawn a replacement as [briefing.md](briefing.md) says |
| Ask the user mid-run | A question tool, or a live conversation | You are unattended ([autonomy.md](autonomy.md)) |

**Where to create worktrees:** outside the repository folder (for example `git worktree add ../<repo>-<name>`) when the runtime allows writes there; otherwise inside the git directory (`$(git rev-parse --git-common-dir)/do-my-work-worktrees/<name>`), where git never tracks it and test and lint tools don't scan it. If neither is writable, work without worktrees and run engineers one at a time. Set up every worktree the run creates, your own included, as [briefing.md](briefing.md), "Setting up a worktree", says.

Use the agent definitions a runtime already has. Gaining a capability by creating or editing agent definition files (such as `.agent.md` or `.cursor/agents/*.md`) changes the user's configuration, so leave those files alone and use the fallback instead.

## Client notes

Reviewed November 2026. Clients change quickly; when these notes disagree with your tools, trust your tools.

- **Claude Code:** subagents through its agent tool, in parallel when several calls are sent in one message, with optional worktree isolation, a model per agent, and follow-up messages to running agents. `claude -p` and cloud sessions started without a user are unattended.
- **Codex:** subagents in local clients, on by default in current releases (older ones need the `multi_agent` feature), with custom agents that set their own model. `codex exec` and Codex cloud are unattended.
- **GitHub Copilot:** in VS Code agent mode, subagents run through the `runSubagent` tool, and custom agents (`.agent.md`) can give one its own model; the Copilot CLI runs custom agents as subagents. The cloud coding agent works from an issue and opens a pull request, so it is unattended.
- **Cursor:** subagents through its task tool, in the foreground or background, in parallel when several are started in one message, with a model set per agent in `.cursor/agents/*.md`. Background and cloud agents work in worktrees or on remote machines and are unattended.
- **Gemini CLI and Antigravity CLI:** Google replaced Gemini CLI with Antigravity CLI (`agy`) in 2026; both have subagents and Agent Skills. `gemini -p` and other non-interactive runs are unattended.

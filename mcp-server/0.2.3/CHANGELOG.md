# Changelog

## 0.2.3

- Everything the agent is connected to is managed the same way: listed, added, removed and tested. MCP servers: `harness mcp list | add | get | remove | enable | disable | test` (`harness mcp add NAME URL`, or `harness mcp add NAME -- COMMAND ARGS`; `test` connects once and lists the tools), `/api/app/mcp`, `harness.sdk.connectors`. The Harness as an MCP server is `harness mcp serve`; `harness mcp` alone still does that. External agents: `harness agents list [--registry] | add | get | remove | test` (`test` asks the agent for one word), `/api/app/acp`; `harness agents ls` now prints a table (`--json` for JSON). Skill sources, new: `harness skills sources | add SOURCE | test | update | remove` takes skills from a folder, a `SKILL.md`, a repository or an archive into an identity, each as proposed (`/api/agent/skill_sources`, `Agent.skill_source_add`). `harness channels test ACCOUNT` says whether a channel account works. A `SKILL.md` whose description is a YAML block (`description: >`) is read whole.
- Update remaining user-facing error hints, tray menu labels, TUI messages, and CLI help/fix strings across the desktop app, TUI, core, and packages to reference `the-harness` consistently instead of `harness`.

## 0.2.2

- A conversation goes on until you end it. The agent's answer, a reply in plain text, ends its turn, not the conversation: the next message goes to the same conversation, which keeps its messages, the variables of its programs, its rules, its facts and the environment. What the agent left running goes on after the answer, and the end of a unit or an event starts its next turn without a message. Model calls and time are limits of a turn and begin anew with the next one; a turn that reaches one, fails or is cancelled (`/cancel`) ends with that reason and the conversation waits; cost is counted for the whole conversation. Every turn ends with a `turn_result` record. `/clear` is another name of `/new`. Sessions are kept on disk as they go (`conversation.json` beside the trace), and one that ended is continued in its own session id with a new kernel: `harness --continue`, `harness --resume ID`, `harness run --continue | --session ID "task"`, `harness sessions resume ID`, `/resume`, `Host.resume_session()`; what lived in the old process (variables, rules, running programs) is gone, and the agent is told so. A sub-agent whose turn ended can be sent another message (`send_agent`) and goes on with its history. A conversation whose workspace is needed by another is parked, and its next message continues it. A run nobody talks to keeps its conversation as well: `harness program CONFIG --continue EPISODE --message "..."` gives the episode in that directory one more turn, in its own session, against the worker that runs. What breaks: the prompt no longer teaches `<finish>`; `<finish>` and `finish()` are still accepted and mean the same as a text answer. In a run without a user (a benchmark), a reply in plain text now ends the run as its answer instead of being sent back as a format error. A frontend that waited for `FINISHED` after an answer waits for the `turn_result` record instead (the state after it is `IDLE`, whose `reason` is how the turn ended); `harness run "task"` and the MCP server's `run_task` still end the session they started after its turn. A sub-agent's report has no `question` and no `asks` status: what it asks is its answer. ACP `session/cancel` ends the turn and keeps the conversation. A task the agent package gives (`harness agent`) ends with its turn, so a question it asks comes back as the task's answer. In `summary.json`, a conversation closed between turns keeps the status of its last turn; `closed` is a turn that was cut short. The evaluator's outcome is read when the conversation ends, as before, since a worker evaluates once. A kernel that dies ends the conversation; it is continued with `--resume`. Esc in the terminal chat still pauses.

## 0.2.1

- The package summary and the help of `harness mcp` say who it is for: apps, editors and agents that are MCP clients.

## 0.2.0

- `run_task` and `start_session` accept an explicit project folder and task budget. Workspace names come from installed providers, without a product allowlist or automatic installation. Requires Harness 0.78 or later.

## Unreleased (S7)

- A session that waits for approval says the user approves it in the app or with /approve in the terminal chat (`harness sessions` is gone).

## 0.1.0

- First release: `harness mcp`, The Harness as an MCP server on stdio or streamable HTTP
  (127.0.0.1), with the tools run_task, list_sessions, start_session, send_message,
  stop_session, get_session, observe_screen, read_events, list_packages, install_package
  and list_library. A session that waits for the user's approval is reported, never
  approved: the user approves it in a harness frontend.

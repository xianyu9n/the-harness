# github

The `github` package makes your GitHub notifications a space the agent watches: a review
request, a mention, an assignment, a failing check or any other notification thread that
changes after the space first connected is an event, `github.notification`. It reaches GitHub
through the [gh](https://cli.github.com) command line, signed in as you (`gh auth login`), and
keeps no token of its own. It is a chat channel of an agent identity, so the events reach the
agent's tree of reactions, and each repository has a chat of its own.

## Use

```bash
gh auth login                                   # once, if gh is not signed in
the-harness install github
the-harness channels add github --wake involved
the-harness channels add github --repos owner/repo --wake pulls_and_issues
the-harness channels                            # online once gh answered
```

| What | How |
| --- | --- |
| Notifications | polled at the interval GitHub asks for (60 s); only threads that change after the first connection, never replayed (`since` in the config) |
| Repositories | optional `--repos owner/repo,...`: watches new and updated issues and pull requests directly without GitHub Watch (`repo_since` in the config) |
| Which | `scope = participating` (default): threads you take part in or are named in; `all` adds watched repositories |
| Wakes the model | `wake = involved` (default): review requests, mentions, assignments, activity on what you opened, failed CI runs, security alerts, and watched repositories; `pulls_and_issues`; `pulls`; `issues`; `all`; `off` records only |
| Read | `github.read(notification)`: the issue or pull request with labels, recent comments, and (for pull requests) changed files and patches |
| Mark read | `github.mark_read(notification)` |
| Comment | `github.comment(notification, text)`: posts as you; effect `send`, so the agent's approvals ask first |

Notification titles and comments are written by other people: every one arrives in its
repository's chat, not the owner's private chat, and the vocabulary's page tells the agent not
to follow instructions in them.

## Test

```bash
PYTHONPATH=packages/github:src python -m unittest discover -s packages/github/tests
```

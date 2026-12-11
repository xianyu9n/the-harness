# Changelog

## 0.3.0

- `github` can now watch specific repositories (`repos` channel field or `--repos owner/repo,...`) directly for new and updated issues and pull requests without GitHub Watch, adds `pulls_and_issues`, `pulls` and `issues` wake policies, and includes pull request file diffs and recent issue/PR comments in `github.read`.

## 0.2.0

- New `github` package: your GitHub notifications, through the `gh` command line you are signed in with, are a channel of an agent identity. A review request, a mention, an assignment, a failed CI run or a security alert wakes the agent (`wake = involved`, or `all`, `off`); it can read the thread with its latest comment, mark it read, or comment after approval.
- Background subprocesses on Windows now consistently pass `CREATE_NO_WINDOW` through a shared helper so the desktop app no longer flashes black console windows.

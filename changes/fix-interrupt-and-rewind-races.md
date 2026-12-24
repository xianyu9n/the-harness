---
agent: patch
---
Interrupting or hitting an early turn startup error right after sending a message now preserves the user's message in the chat transcript instead of dropping it, and rewinding immediately after sending waits for the active turn to settle and retries transient run-directory removal locks instead of failing with `rewind_incomplete`.

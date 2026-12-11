# watch

Services an agent should hear about, read by polling with the logins their own tools already keep.
Each is a space and a chat channel of an agent identity, like `github`: a new thing is an event in
its own chat, the account's `wake` policy says whether it wakes the model, and what was there before
the account was connected is never replayed. No model is called to read them.

| Space | What becomes an event | Signs in with | Polls |
| --- | --- | --- | --- |
| `overleaf` | New commits on your Overleaf projects: how many, who made them, the files they touched (`overleaf.changed`) | git and its credential helper, with an Overleaf git token | 15 min |
| `huggingface` | Your Hugging Face notifications: discussions, pull requests and comments on your repositories, papers, posts, mentions (`huggingface.notification`) | `hf auth login` (or `HF_TOKEN`) | 30 min |
| `wandb` | Runs of your W&B projects that finished, failed, crashed or were killed (`wandb.run`) | `wandb login` (or `WANDB_API_KEY`) | 30 min |

## Use

Install the package and connect an account as a channel of an identity:

```bash
harness install watch
harness channels
```

Or serve one directly and enter it from a conversation:

```bash
python -m harness.space.serve huggingface --config huggingface.json --listen ws://127.0.0.1:7910
```

Every space takes `--config FILE` (the account's file: it keeps what it has told under `seen`),
`--wake`, `--poll SECONDS`, `--data FOLDER` (a lasting record; in memory without) and `--owner`.

## Settings

**overleaf**

- `projects` (required): project ids or links, separated by commas; `name=id` names one. The name
  is the project's chat (`paper:<name>`) and the start of its events' text.
- `wake`: `all` (every new commit, the default) or `off`.

Each poll asks every project for its head with `git ls-remote`, which downloads nothing. When a
head moves, the space keeps a shallow bare copy of the project (30 commits, in a folder next to
the account's file) to list the commits and the changed files. It never touches your own working
copies and never pushes. Overleaf's git integration needs a git token as the password: clone a
project once with `git clone https://git@git.overleaf.com/<project id>` so your credential helper
keeps it.

**huggingface**

- `wake`: `all` (the default) or `off`.

A repository's notifications arrive in its chat (`hf:<owner>-<name>`); papers in `hf:papers`,
posts in `hf:posts`.

**wandb**

- `entity`: the user or team whose projects to watch; empty for the key's own.
- `wake`: `failed` (a run that failed or crashed, the default), `all` (every run that ends) or
  `off`.

Each poll reads the latest 20 runs of each of the entity's first 50 projects. A run is told once
when it reaches an ended state, in its project's chat (`wandb:<project>`).

## Acting on them

The spaces only read: each has `<name>.login` (whether it is signed in, or how to sign in) and
shows its recent events. A service that stops answering is told as `<name>.online` with the
reason (`watch.missing` when it is not signed in, `watch.failed`, `watch.unreachable`), and the
space polls again later, waiting longer each time up to an hour.

## Limits

- The spaces keep no key: each is read where its own tool keeps it and sent only to its service.
- Overleaf names commit authors as Overleaf does; its git integration is a paid Overleaf feature.
- Hugging Face's notifications endpoint returns the latest 50; more than 50 between two polls are
  not all told.
- Commit messages, discussion titles and run names are written by other people: the agent reads
  them as data.

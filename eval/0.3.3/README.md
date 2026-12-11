# eval

Evaluate the agent: an experiment (`configs/experiments/<name>.toml`) runs the agent with
a model over a benchmark's tasks and seeds. `harness run EXPERIMENT` starts the workers
and runs every episode into a suite directory that resumes where it stopped; `harness
program` runs a task's seeds against a worker that already runs. `harness config` and
`harness lock` say what the agent resolves to and what decides its behaviour, `harness
runs`, `harness inspect`, `harness view` and the TUI's suite pages read the suites, and
`harness self-improve` grows a library on development seeds, and `harness checkout NAMES`
installs a benchmark's checkout and assets ahead of its first run. Every benchmark package
depends on it.

```bash
harness install eval
harness run dev --model grok-low --tasks stack_bowls --seeds 0-2
```

## Benchmark & evaluation conventions

When developing or evaluating agents and policies with `packages/eval`:

### One agent and ablations

- **One canonical agent**: `configs/default.toml` with the code it runs. Every result identifies the agent by its lock (the hash of the agent and every component) and git commit; `harness.__version__` names a release, not a change.
- **No named harnesses**: code, configs, and directories carry no harness or iteration names (`z1`, `z2`, `r4`, `v03`, ...). Express a variant as an ablation (`configs/ablations/<what it changes>.toml`, including `../default.toml`) or an experiment override, never a copy. Retired harnesses belong on archive tags or branches (`archive/pre-default-agent`, `archive/z2`, `archive/step-loop`), not in `main`.
- **Plugin capabilities**: capabilities live as skill packages (`skills/<name>/`: `skill.toml` + code), service manifests (`services/<name>.toml`, with model-facing description in `client.description`), or prompt pack sections. Skill calls are bounded executions ending with an event and keep no state across episodes (experience passes through the library, frozen during evaluation).

### Configuration layers

- Later layers override earlier ones: code defaults < `configs/default.toml` < `configs/models/<name>.toml` (`--model`) < `configs/experiments/<name>.toml` < `--agent`, `--set`.
- Service placement belongs in deploys (`configs/deploy/`). API keys live in environment variables, never in files.
- Every configuration key read by code is documented in the dictionary next to its validator.
- Every result records the lock and identity (agent version, prompt, skills, models, services, runtime), the git commit, and whether the tree was dirty.

### Evidence and layouts

- The agent sees only what the evaluator hands a policy (`runtime.contract`); extra signals are development diagnostics or separately reported settings.
- Develop on development and evaluation layouts alike; an evaluation run measures one frozen configuration (`layouts = "eval"` resolves strictly). Compare the agent with the learned policy it wraps on the same layouts.
- **One hypothesis per change**: a change enters `configs/default.toml` when paired development runs (same tasks, seeds, budget, model) beat the noise—report the spread of repeated runs next to the difference, and calls and cost per episode next to the score. Keep failed cases in the denominator.
- The paper is a reference, not a specification: when results contradict it, update the code first, then the paper text, and keep `docs/src/content/docs/concepts/method-conformance.md` accurate.

### Worker environments and traces

- Keep `src/harness` standard-library Python 3.11 at import: Isaac, CUDA, torch, and benchmark code stay in worker, kernel, and service processes.
- Each service and benchmark gets an isolated environment from the `[environment]` section of its manifest on first use, pinned under `environment/lock/pip-freeze.txt` (`environment/README.md`). Commit a new manifest dependency together with its pin.
- No downloads or paid API calls in tests; a quickstart installs only what its run uses on first use.
- Preserve original observations, action receipts, and errors in traces. A recorded observation replay is not a new closed-loop evaluation, and a mock is never a result.
- Motion requests are tied to an episode and observation step. Never silently retry a possibly executed motion.
- Never commit credentials, simulator assets, checkpoints, environments, or run artifacts.

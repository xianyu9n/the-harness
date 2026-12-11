# Changelog

## 0.10.1

- Background subprocesses on Windows now consistently pass `CREATE_NO_WINDOW` through a shared helper so the desktop app no longer flashes black console windows.

## 0.10.0

- The Harness reaches every environment through the Agent Space Protocol: every action ends with exactly one typed outcome (done, refused, failed, cancelled or unknown), an action sent again never acts twice, and what an environment pushes goes into the trace and to the reflexes before it wakes the model. Existing workers work unchanged behind a translation layer; workspace, computer and browser declare their spaces. `--space ADDRESS` enters any space that speaks the protocol, and the agent acts there through its vocabulary. The new `qq` package makes a QQ account a space (OneBot 11), with group allowlists, owner binding and pairing codes. The core now depends on the protocol's Python SDK, which needs only the standard library.
- Buttons and menu items named in Chinese that pay, send, delete or erase (立即支付, 确认转账, 发送, 删除, 永久删除, ...) and Chinese card fields (卡号, 安全码) are now sensitive steps that wait for you, as their English names already were.
- Update remaining user-facing error hints, tray menu labels, TUI messages, and CLI help/fix strings across the desktop app, TUI, core, and packages to reference `the-harness` consistently instead of `harness`.
- Promote the resident identity layer to **Ghost Bot** with first-class `ghost` parity across CLI (`the-harness ghost` ≡ `the-harness agent`), slash commands (`/ghost` ≡ `/agent`), Python SDK (`Ghost is Agent`), HTTP/SSE API (`/api/ghost/*` ≡ `/api/agent/*`), and settings (`ghost.*` ≡ `agent.*`), while landing the first-principles autonomous architecture: unified `scope="world"` vs `scope="internal"` observation stream, 21-node zero-cron Behavior Tree (`FORMAT = 4`) with cooldown-gated `unhandled_world` System 2 fallback, `SOUL.md` as first-class decision prior, asymmetric `life.place_policy`, fixed Skill proof/entrypoint/promotion chain, and 0-LLM replay-gated `PolicyCompiler`.
- On macOS, a task on your desktop now checks Accessibility and Screen Recording before it starts, as background applications already did, and says where to allow a missing one instead of working blind on a blank screen.
- On macOS, the first task that needs Accessibility or Screen Recording has macOS ask for it, and when one is still missing the message names what macOS actually asks you to allow.
- Removed arbitrary hardcoded interactive caps in favor of first-principles bounds: `limits.max_steps`, `limits.max_minutes`, `approvals.timeout_minutes`, `computer.workspaces`, and `computer.chromes` now default to `0` (unlimited / scale-on-demand in interactive sessions); live user terminals are no longer killed after 30 minutes idle or capped at 12 sessions; silent UI/backend truncations on Git branches, worktrees, timeline lanes, model catalog options, and directory listings are lifted; and inline image/attachment caps share `chats.ATTACHMENT_BYTES`.
- Every setting has a title, a description and a name for each of its choices in English and Chinese, including the computer package's (`computer.*`, `physical.rules`, `privacy.rules`) and `workspace.workers`. A setting's description says whether it is shown to a person at all (`shown`: false for the two `model.think_*` keys that no longer do anything and for `personal.*`, which only carry what an earlier version kept) and whether it is tuning few people need (`advanced`); a package's `settings.toml` gives `shown = false` and `advanced = true`. `harness config show` leaves out what is not shown (`--all` lists it).
- Replace telegraphic tool activity headers (such as `6 读 · 6 运行` / `6 reads · 6 cmds`) with standard `Working` / `Worked for …` status copy and remove the duplicate running badge beside the spinner; standardize colloquial, anthropomorphic, and inconsistent UI and settings copy across the desktop app and packages.
- Usage covers a stretch of days: `harness usage --range week|month` (or `--from`/`--to`), `Agent.usage("week")` and `GET /api/agent/usage?range=` give the total, the calls with a price, under your own plan and without a price, every day of the stretch, and the split by conversation and by task. A calendar entry can be changed (`harness calendar update ID --title/--at/--until/--kind`, `Agent.calendar_update`) and one that was removed put back (`harness calendar restore`). A setting has one name everywhere, `section.key`; an identity's own values are read and written by that name (`Agent.settings()`, `Agent.set("agent.daily_budget", 3)`, `POST /api/agent/settings {key, value}`), and writing one no longer falls through to the global value. Every setting is described with a title, a description and a name for each choice, in English and Chinese. New per identity: `agent.model` (its model) and `agent.keep_days` (days the raw record of its conversations is kept, 90 by default). A chat can use a model of its own (`Agent.chat_model`). A change of the model takes effect at the next turn, without restarting the session host. A node of the reaction tree can be named by its path.

## 0.9.0

- The core prompt is less than half as long. It keeps what every reply needs: how to reply, how to work, and one line for each call. The details of the tree of reflexes (every setting of a node) and of units (waits, what the model is told and in what order, units of its own, who has the environment) are in two pages that a program reads on demand, `guide("tree")` and `guide("units")`. A page that was read is given again after a summary of the conversation. `reflex_method()` still works and returns `guide("tree")`. The other sections are brought to the same standard. The request for a reflection after an episode, the same whatever the agent acts in, asks for a note, a memory entry or a skill and no longer for a reactive helper: the nodes of a tree are kept from the tree the agent set. The library section gives `setup` in the signature of `library.propose` and no longer names a `tree` call. The checklist section has no example task. The section on world memory, which no setting could switch on and whose calls do not exist, is removed. The core names no kind of environment any more. Its default configuration has no table for a computer or a game and no table of prompts: a kind's package says its prompt and the agent's settings on it in its `kinds.toml` (`prompt`, `agent`), and may declare what is particular to the kind (`unnamed_in_lock`, `library_experience`, `record_waits`, `memory_report`, `interfaces`). Where nothing names a kind, it is `none`, a conversation with no environment, not a robot. What breaks: a `skill.toml` must say `embodiments` (the kinds it runs on, or `["*"]`); an embodiment file and a worker's profile must name their `kind`; `harness.embodiments.profile()` is gone (it built one kind's worker profile and is that kind's package's). `verify(claim)` is a call of every kind. The rest of what the core held of one package is that package's now. The session host and the command line name no workspace kind: a provider says where its kinds stand among those offered (`order` in `describe`), what it preselects (`preselected`), and a package adds its own flags to `harness run` (its host module's `run_arguments` and `run_sets`; `--vm-image` is the computer package's). `environment_kinds()` lists what a conversation can take, so no prompt lists kinds. A package brings the third-party sources it uses (`third_party/sources.toml` in the package); the core's list is empty. A service of a protocol that is not the core's (`http`, `openai_chat`, `mcp`) names it and gives that protocol's own table, read as `ServiceSpec.options` (it was `ServiceSpec.xpolicylab`). The guard actions `OPEN_GRIPPER` and `BACK_OFF` and the prompt feature `measured_gripper` are no longer the core's: the package of the kind that has them names them. The pins `environment/constraints.txt` of the core, which were one benchmark's, are gone: the browser benchmark's environment no longer names them (it is built anew on its next use). A prompt pack needs `pack.toml`: the section list for packs without one, which named skills of packages, is removed. Direct mode's action vocabulary (`runtime.actions`) is called with `skills`, the enabled skills, in place of `allow_policy`.

## 0.8.1

- Package removal retains shared immutable cache files for other projects and independently configured data directories, and updates choose compatible versions while keeping your declared ranges. Explicit updates refresh published versions, including in a running app. A project install paused for trust refuses changed declarations instead of overwriting them. Preparing path, Git or URL sources and waiting for trust leave other package commands available. If another package change is already publishing files or records, a new request stops promptly and asks you to retry after it finishes. Broken environment caches rebuild on first use; installation errors show their cause and retry only transient network failures, and the terminal uses its declared dependency pins. Browser depends on computer 0.8, and current browser, computer and external-agents packages require Harness 0.82 or newer. The core refuses older computer packages with an upgrade command instead of running an incompatible managed-workspace protocol. Project updates change the lock without turning indirect dependencies into declarations; outside a project, `--update --project` refuses to touch user packages. Installing from a project's declarations preserves its source references and ranges, including legacy local-path records. Named dependency updates respect retained parent packages' constraints; jointly updated or replaced parents use their new dependencies. Local sources stay local and resolve relative to the project root; older URL records remain usable. Manifest installs retain compatible registry locks. Dependency changes, including local replacements, respect retained parents and recorded ranges; incompatible existing records are refused before writes. The old computer/browser pair has one joint-upgrade command, and obsolete project lock conflicts explain explicit removal. Cache reuse checks source identity and compatibility, including identical-version switches from development copies or another registry. Cleanup refuses the working directory, its ancestors, the home directory and filesystem roots. Registry mirrors are recognized by identical archive checksums; implicit lock restore refuses different or missing content until you explicitly update or select a source. Source selection updates project declarations and dependencies together. Automatic installation respects development/disabled choices and pinned ranges; updates preserve enabled state and select versions compatible with the current platform. Capability recovery refreshes an already installed provider and restores missing selected cache files without dropping owner settings. Recovery commands retain saved ranges; unnamed development dependencies and unavailable project locks refuse before writes, and missing-cache lock restoration checks its archive checksum. Automatic recovery validates existing registry content in every scope, while explicit updates keep their selection authority. Dependency recovery names compatible joint commands, registry read failures preserve their real cause, and ready installed capabilities remain available before installation-policy gates without repeated change notifications. Recovery commands stay limited to the related installed packages, including with obsolete lock entries or a stray lock. First-use installation of a new provider applies the same protection to already selected shared dependencies.

## 0.8.0

- What the model is given has a limit everywhere, and says so where it leaves something out. - A conversation is compacted instead of cut: when the context a call read reaches `runtime.compact_at_tokens` (default 150000), the model writes a summary, which replaces the conversation before its recent messages (the last 10,000 to 40,000 tokens, at least five messages). After `runtime.clear_results_after_minutes` (default 60) without a reply, when the provider's cache is cold, the results of all programs but the last five are cleared. Requests to Anthropic's and Qwen's models on OpenRouter mark the system prompt and the last message for the provider's cache. `runtime.max_history_turns` is gone (a configuration that sets it is refused): set `compact_at_tokens` instead. The trace records `compaction`; `context_shortened` is gone. - What a unit printed or returned is told whole up to 30,000 characters (it was cut to 8,000 and 2,000); more is saved to a file a program can read, and the model is told the file and the first 2,000 characters. `output_of` reads up to 30,000 characters. - Every turn tells how many nodes act in the tree of reflexes and which changed since the model was last told (at most 10), not the whole tree. `reflexes()` gives the nodes at the top and `reflexes("name")` those under a node, at most 50 at a time; a node's `under` is now the names of the nodes under it. - The system prompt stays the same from call to call: what an active run has learned is told with a program's result, whole when it changed. The library's skills are listed within 8,000 characters (past that by name only) and its notes within 200 lines or 25,000 characters.
- A run is now one model and the units it starts. Every program the model writes runs as a unit beside the others, with its own output and result: the model's turn comes back at once (with the result when the program was over within `runtime.turn_grace_seconds`, 2 s by default, else while it still runs), and the model may start another program, cancel one, or reply `<wait>` until a unit ends, a message or an event reaches it, or its time is over (`runtime.longest_wait_seconds`). A rule is a condition, a priority and a program: `rule(begins, program, ends=..., priority=...)` starts the program as a unit when its condition comes to hold; `facts` is a store of named values that programs and rule conditions share. A unit of higher priority takes the environment from a lower one, whose call is started again afterwards. A sub-agent that ends wakes the model that started it. What breaks: the look-ahead during a program (`<assume>`), `watch(every=seconds)`, the reflex rule (`reflex`, `remove_reflex`, the named priorities) and the `USER_MESSAGE` event are gone; `runtime.think_while_acting`, `model.think_while_acting` and `--think` are still accepted and have no effect. A worker's profile says how it is driven with `max_hz` and `step_seconds` instead of `clock` (an old `clock` is still read); an environment that needs a command every period while nothing runs now needs a rule on time. A pause stops every unit and holds until the conversation is continued. The traces lose `ahead`, `side_program`, `side_program_end` and `program_stopped` and gain `unit_end`, `wait`, `wait_end`, `rule`, `fact` and `preempted`.

## 0.7.3

- Declares the environments its host gives (`workspaces`: desktop, browser, apps, display), so a new installation finds and installs this package when one of them is chosen. Requires Harness 0.81.1.

## 0.7.2

- The browser workspace loads the browser package's skill by name, so `computer` no longer imports a package it does not depend on and passes the package check again.

## 0.7.1

- Desktop tasks expose screen observation and real mouse/keyboard input only. Background window tools and their prompt belong to apps/display/browser tasks; the desktop worker rejects window and element operations before dispatch.
- Remove the first-use recording question. Screen recording remains off by default and can be explicitly enabled for demos.

## 0.7.0

- The computer's kinds describe themselves for the per-conversation environment choice; `computer.mode` is the kind that choice highlights first and is no longer asked on first use. Real input, other-window information and screen recording are still explicit first-use choices.
- The screen is no longer sent with every turn: programs look (`look()`, `watch()`), and a window's elements are the first evidence. The verifier also gets the elements and, in a background browser, the page text.
- The desktop, background applications and a separate display can be taken into another conversation (`use_environment`); real mouse and keyboard stay under the physical-input policy. Requires Harness 0.80.0.

## 0.6.0

- Require explicit first-use choices before computer tasks: workspace mode, real mouse/keyboard input, other-window information and screen recording. Preserve saved settings and per-task overrides; unresolved child workspace requests do not allocate a worker. Requires Harness 0.79.0.

## 0.5.25

- Start browser and desktop tasks without the removed optional chat skill.

## 0.5.24

- Own desktop/browser host configuration, skill selection and managed-pipe/window state through the package provider.
- Use the shared host worker lease lifecycle while retaining desktop/browser provisioning. Read desktop operation values separately from execution events. Common agent prompts now live in the core; requires Harness 0.75.0.

## 0.5.23

- The physical-input rule schema declares its per-rule idle timeout for the terminal settings editor.

## 0.5.22

- The README and the docstrings name the terminal chat's `/settings` where they named the TUI's settings page.

## 0.5.21

- A page's file input is matched to its own row only ("<label>: <what it holds>"): a button of the label alone,
  such as a page's visible Attach, got set_value and the file's name before. The prompts have the agent check the
  page for the file's name after set_value: a page may remove the input once it has the file, and programs
  cannot read the user's files.

## 0.5.20

- The pictures the model gets (the screen's, a window's) are JPEG at quality 80, not 90: a 1920 x 1080 screen
  is ~180 KB rather than ~230 KB, and each model call carries a few of them (one place: apps.JPEG_QUALITY).

## 0.5.19

- In a page driven over DevTools (a Chromium launched here), a file input opens no native dialog (the file
  chooser is intercepted): the agent gives the file with set_value(id, path) on the input's row (a button
  "<label>: No file chosen"), DOM.setFileInputFiles with ~ as the browser's home, and the row's value is the
  file's name then. Native dialogs of other apps are unchanged.

## 0.5.18

- The prompts give a file dialog a file in the home folder as ~/...: the agent guessed the home folder's place
  from its name (/home/<name>) and typed a path that does not exist.

## 0.5.17

- A window with no accessible of its own (a Chromium's GTK file chooser) has no elements: before, its app's
  nearest frame (the page) was given as its tree, and the agent read the page's elements as the dialog's.
  A Chromium's own dialogs take GTK's input (events sent to them are dropped), so their steps go as the
  user's settings allow rather than unverified and lost.

## 0.5.16

- The prompts steer forms to element actions: list fields by role (a row says required and its value), fill
  with set_value, choose a dropdown's option by its id and read the value back, give a file dialog the path
  and click its Open button (Enter after a typed path can close a Linux dialog without the file); a point
  read off the screenshot is not a window's point. Before finish(), a form's required fields are checked.

## 0.5.15

- A form's fields say what the form requires: element rows carry `required` (and `invalid`) where the
  accessibility tree has them (AT-SPI on Linux), and a web page's script-built dropdown, whose text box stays
  empty, shows the choice beside it as its value (its placeholder is not a value).
- `finish()` names the fields of the window you work in that the form marks required and that are still
  empty, once: fill them, or call finish() again when the task leaves them empty.

## 0.5.14

- Keys and text go into a window the agent's own action opened, as into one it clicked into: a dialog of an
  app it launched (Chrome's file chooser after its Attach click) and a popup or dialog of a window it works in
  (`window_at` reports the window it is transient for, or its owner on Windows). Before, ctrl+l, a path and
  enter into the file chooser were refused until the agent clicked into it.

## 0.5.13

- On Linux, an app launched for the agent starts in the home folder, as a person's would; its own folder keeps
  only its state (a browser's profile). Before, it started in that folder, and a file dialog showed it.

## 0.5.12

- DevTools reaches a launched browser's pages, never a dialog of its own: its file chooser (Linux: transient
  for its window or a dialog by type; Windows: an owned window) is not `cdp`, and its input goes the window's
  way. Before, a click or a key there went over DevTools to the page: the chooser never got it, and ctrl+l and
  a path typed into it navigated the page away from its form.

## 0.5.11

- In a window driven over DevTools (a Chromium launched here), a click on an element or at a point is the
  mouse's (DevTools input at the element's middle, an element out of sight scrolled into view first), not
  the accessibility action standing for it: a script-built control (a custom dropdown's option) ignored
  that action while it was reported done. An action asked for by name (invoke, select, ...) is unchanged.

## 0.5.10

- `elements()` says when it left elements out: past `limit` (200), it prints how many more matched and how to
  filter (role=, text=) or raise the limit; the worker's `elements` call returns `more`. Before, the list was
  cut silently, and a long page's form fields were missing without a word.

## 0.5.9

- In a Chromium window launched on Linux, `scroll_into_view` and `set_value` go over DevTools: the page's
  element of that accessible name nearest to where the accessibility tree has it is scrolled into view
  (`DOM.scrollIntoViewIfNeeded`), or focused, its text selected and the value inserted as typing does
  (`Input.insertText`). Over AT-SPI, Chromium answers `ScrollTo` for an element out of sight and nothing
  moves, and its fields have no EditableText, so their `set_value` was never offered.

## 0.5.8

- For the harness 0.66.1: the worker RPC calls (the pointer's name, a workspace's preview, the start-up check) use the core's `post_json`.

## 0.5.7

- For the harness 0.66: `show()` is the episode core's; the screen and preview data URLs are the core's `data_url`, the session and the workspaces' preview decode with `decode_data_url`.

## 0.5.6

- For the harness 0.65.2: one physical input layer for every worker that drives the real keyboard and mouse (this one and Minecraft's). `presence.py` tells the user's hand: raw input on Windows (injected input has no device), the idle time on an X display and macOS (the worker's own input and another agent's dispatch left out), the quiet time, took_over and hand_back. `physical.PhysicalStep` turns the verdict into a refusal, takes the input lock (at most 120 s) and checks the window again once it holds it, records the step and its delivery, and serves the `physical` method. `desktop/inject.py` has the SendInput and XTest devices and one key table (rfb.py and linux.py use it). `desktop/windows.py` and `linux.py` have the window helpers (processes, image_path, window_at, foreground, bring_to_front, english_input, keyboard_ready, dpi_aware, WGCSession).
- Keys and text sent with the real keyboard wait for the window's input method as Minecraft's do: put in English mode first, refused (`input_method`) when it stays open.

## 0.5.5

- Cascaded browser windows step less (an eighth of the area across, a tenth down), so the first four
  do not start again from the top left: each one's top left, where its agent's pointer rests, stays
  outside the windows opened after it. Before, the fourth came back over the first three.

## 0.5.4

- For the harness 0.65: the pack's last section lists the installed skills (`{ installed = true }`); coordination and the physical-input grants are written with the core's `atomic_write`, the worker options with `toml_dumps`.

## 0.5.3

- A sub-agent's browser is told its name and colour through the worker's `call` (core/worker.py), as an
  environment's own method goes: the request 0.4.2 sent (`{"method": "pointer"}`) was refused, so no
  pointer was drawn.

## 0.5.2

- A Chromium or Electron app launched here (input over DevTools, which reaches the page, never the browser's
  own bar): ctrl+l, alt+d or f6, then the typed address and enter, navigate the page (`cdp.navigate`,
  Page.navigate on the same session); backspace and ctrl+a edit it, escape or any other input leaves it.
  Before, the keys and the address went to the page and nothing navigated.

## 0.5.1

- For the harness 0.64: The screen recording's first-frame time is the core's `probe()` read from the frames' own times; the copy of ffmpeg's start parsing goes.

## 0.5.0

- For the harness 0.63: the computer's worker shares the core's BenchWorker (call dispatch, state, the screen view's check, the outcome behind a token claimed once); its workspaces' and the macOS desktop's ports come from the core (free_port), and the bench names no port of its own.

## 0.4.4

- For the harness 0.62.2: The outcome token is the core's OutcomeToken; process checks and the VM folders use the core's pid_alive (a process we may not query counts as running, so its folder stays); the shield's checks are the core's (finite, in_screen, bounded, reject).

## 0.4.3

- The screen, the input steps and the way of working are in prompts/desktop/steps.md and
  programs.md, shared by this computer, the desktop benches and the browser; each
  core.md keeps what differs (the system, the screen size, what type_text can type, the
  settle time, the user first). The desktop benches now get the print and show() advice
  and the think-while-acting paragraph this computer had.

## 0.4.2

- `browser_windows = "cascade"`: background browsers' windows open as each agent starts, in a few sizes,
  each a little lower and to the right of the one before, overlapping (`cascade()`); the worker is told
  the layout (`HARNESS_BROWSER_LAYOUT`).
- A sub-agent's browser (windows shown) is told its name and its lane's colour on the timeline
  (`AGENT_COLORS`, the app's) when it takes a worker; another run clears them.
- `record_screen` also records a desktop conversation: the whole screen with its pointer (Windows; Linux
  on the X display it is on), and cascaded browser windows.

## 0.4.1

- For the harness 0.62: declares its practice sandbox: none.

## 0.4.0

- The sub-agents section tells the model that `delegate(task, agent="claude-code")` (or "codex") hands a task to that coding agent (the external-agents package).

## 0.3.0

- For the harness 0.59: Workers start as python -m harness.core.worker; the assistant's configuration is the core's configs/assistant.toml.

## 0.2.2

- Linux: `launch` takes an application by the name its menu shows ("Google Chrome", "Text Editor":
  its .desktop entry), as well as a path or a program on PATH.

## 0.2.1

- Typing a text with the real keyboard stops between two lines when the user takes the mouse or
  keyboard (`yield_on_user_input`): the refusal says how much was typed and carries `wait_seconds`;
  the rest is not typed. Before, the user's input was checked there only when another agent
  waited for the input lock.

## 0.2.0

- For the harness 0.58: This computer's code is the package's library (harness_computer: the desktop backends, the workspace pool, the physical-input policy, window privacy, the input lock and window ownership, screen recordings, the desktop's session and shield), with the desktop kind, the computer, physical and privacy settings and its host module (the session host's workspaces).

## 0.1.0

- First release as a package of its own (moved out of the harness core).

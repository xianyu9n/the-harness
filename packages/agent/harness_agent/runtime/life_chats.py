"""Multi-chat orchestration, sub-windows, workers, intentions, norms, and task board sync for Life."""

from __future__ import annotations

from datetime import datetime
import inspect
from pathlib import Path
import re
import secrets
import threading
import time
from typing import TYPE_CHECKING

from harness.sdk import Problem, authority as safety
from harness_agent.memory.state import save
from harness_agent.memory.task_board import (
    OutboxTransitionError,
    TaskAuthError,
    TaskStaleError,
    _ACTIVE_TASK_STATES,
    _clean_text as _clean_board_text,
)
from harness_agent.places import places as places_module
from harness_agent.places.calendar import iso as calendar_iso
from harness_agent.places.chats import MAIN, MAINTENANCE
from harness_agent.places.commons import slugify_room
from harness_agent.runtime.scope import can_read_scope, nesting_depth, parent_scope_chat
from harness_agent.runtime.session import is_self_update_restart_event
from harness_agent.runtime.worker import (
    CapabilityCeiling,
    WorkerEscalationError,
    WorkerPolicyError,
    derive_child_ceiling,
)

if TYPE_CHECKING:
    from harness_agent.runtime.life import Job

# How many intentions and scoped norms it keeps.
INTENTIONS = 50
NORMS_MAX = 100
# L4 guardrails for agent-spawned visible windows & sub-windows (`life__chat`).
CHAT_SPAWN_MAX_DEPTH = 1
CHAT_SPAWN_MAX_CONCURRENT_CHILDREN = 4
CHAT_SPAWN_MAX_AGENT_ACTIVE = 8
CHAT_SPAWN_MAX_AUTONOMOUS_ACTIVE = 2
_CHAT_MODE_RANK = {"plan": 0, "ask": 1, "auto": 2, "full": 3}


def _compact_fired_intention(row: dict) -> dict:
    """Minimal persisted summary of a recently auto-consumed one-shot intention."""
    out = {
        "id": str(row.get("id") or "").strip(),
        "what": str(row.get("what") or "").strip()[:200],
        "kind": str(row.get("kind") or "act"),
        "status": str(row.get("status") or "active"),
        "chat": row.get("chat") or MAIN,
    }
    if row.get("place"):
        out["place"] = str(row["place"]).strip()
    if row.get("note"):
        out["note"] = str(row["note"]).strip()[:200]
    if row.get("others"):
        out["others"] = True
    if row.get("untrusted_source"):
        out["untrusted_source"] = True
    if row.get("provenance"):
        out["provenance"] = str(row["provenance"])
    if row.get("source_room"):
        out["source_room"] = str(row["source_room"])
    if row.get("source_chat"):
        out["source_chat"] = str(row["source_chat"])
    if row.get("authority"):
        out["authority"] = str(row["authority"])
    if row.get("source_message_id"):
        out["source_message_id"] = str(row["source_message_id"])
        out["verified_owner_message"] = (
            dict(row["verified_owner_message"])
            if isinstance(row.get("verified_owner_message"), dict)
            else None
        )
    if row.get("created") is not None:
        out["created"] = row["created"]
    return out


class _LifeChatsMixin:
    """Multi-chat orchestration, sub-windows, workers, intentions, commitment signals, and task board."""

    def _resolve_title_model_config(self, model_entry) -> dict | None:
        """Resolve an HTTP one-shot title model config. For ACP chats, falls back to a
        configured HTTP `learning.review_model` or global default HTTP model without ever
        spawning a secondary ACP subprocess."""
        from harness_agent.identity.titles import build_title_model_config

        if not callable(self.model_config_fn):
            return None
        candidates: list = [model_entry]
        try:
            review_model = self.identity.effective().get("learning.review_model")
            if review_model and review_model not in candidates:
                candidates.append(review_model)
        except Exception:
            pass
        if None not in candidates:
            candidates.append(None)
        ready_fn = getattr(self, "model_entry_ready_fn", None)
        for cand in candidates:
            if callable(ready_fn):
                try:
                    if not ready_fn(cand):
                        continue
                except Exception:
                    continue
            try:
                raw = self.model_config_fn(cand)
            except Exception:
                continue
            cfg = build_title_model_config(raw)
            if cfg is not None:
                return raw
        return None

    def _has_out_of_band_title(self, chat: str) -> bool:
        """Whether `chat` can generate a model title out-of-band via a dedicated HTTP call."""
        if self.title_model_fn is not None:
            return True
        if not callable(self.model_config_fn):
            return False
        try:
            model_entry = self.chats.meta(chat).get("model") if chat in self.chats.ids() else None
            return self._resolve_title_model_config(model_entry) is not None
        except Exception:
            return False

    def _maybe_auto_title(self, chat: str, seed_text: str) -> bool:
        """Asynchronously generate a first-turn title when `title_source == 'default'`."""
        from harness_agent.identity.titles import complete_title_from_config, generate_title_with_source

        snippet = str(seed_text or "").strip()
        if not snippet or chat not in self.chats.ids():
            return False
        with self._lock:
            meta = self.chats.meta(chat)
            if meta.get("title_source") != "default" or chat in self._titling:
                return False
            model_entry = meta.get("model")
            self._titling.add(chat)

        def _worker():
            try:
                model_fn = self.title_model_fn
                if model_fn is None and callable(self.model_config_fn):
                    def _one_shot_complete(text):
                        cfg = self._resolve_title_model_config(model_entry)
                        return complete_title_from_config(cfg, text, account=self.identity.account(), chat=chat)
                    model_fn = _one_shot_complete
                title, is_fallback = generate_title_with_source(snippet, model_complete=model_fn)
                if title:
                    self.chats.set_auto_title(chat, title, fallback=is_fallback)
            except Exception:
                pass
            finally:
                with self._lock:
                    self._titling.discard(chat)

        threading.Thread(target=_worker, name=f"title-{chat}", daemon=True).start()
        return True

    def commands(self, chat=MAIN) -> dict:
        """Unified slash command catalog for `chat`: built-in workflows, built-in actions,
        identity skills, project/user custom Markdown commands, and any live ACP commands."""
        from harness_agent.identity import commands as slash_commands

        if chat not in self.chats.ids():
            chat = MAIN
        acp_cmds = ()
        agent_label = ""
        session = self.sessions.get(chat)
        run = getattr(session, "_task_run", None) if session is not None else None
        raw_acp = getattr(run, "available_commands", None)
        if isinstance(raw_acp, list) and raw_acp:
            acp_cmds = list(raw_acp)
            agent_label = str(getattr(run, "agent", "") or "").removeprefix("acp:")
        rows = slash_commands.discover(
            self.identity,
            folder=self._chat_folder(chat),
            skills=self.learning.skills(),
            acp_commands=acp_cmds,
            agent_label=agent_label,
        )
        return {"chat": chat, "commands": rows}

    def queue(self, chat) -> dict:
        """The owner's messages that wait in `chat`, in order, what runs there, and whether
        the queue is held."""
        self._chat(chat)
        with self._lock:
            job = self.current.get(chat)
            running = None
            if job is not None:
                text = job.data.get("text") if job.kind == "owner" else "compacting the context" \
                    if job.kind == "compact" else "; ".join(job.data.get("why") or [])
                running = {"id": job.id, "kind": job.kind, "text": text, "since": job.started}
            return {"chat": chat, "held": chat in self.holding, "running": running,
                    "queued": [{"id": job.id, "text": job.data.get("text"), "queued": job.data.get("queued"),
                                **({"files": [{key: row.get(key) for key in ("id", "name", "size", "type")}
                                              for row in job.data["files"]]} if job.data.get("files") else {})}
                               for job in self._waiting_owner(chat)]}

    def queue_change(self, chat, action, *, id=None, text=None) -> dict:
        """Change what waits in `chat`: edit (the text of `id`), remove (`id`), clear (all
        of them), send_now (stop the turn in progress and do `id` next), resume (a held
        queue goes on). The queue after it. A message whose turn began is no longer changed."""
        self._chat(chat)
        if action not in ("edit", "remove", "clear", "send_now", "resume"):
            raise Problem(f"no queue action {action!r}", "the actions are edit, remove, clear, send_now and resume",
                          code="no_action")
        stop = None
        with self._ready:
            waiting = self.queues.setdefault(chat, [])
            job = None
            if action in ("edit", "remove", "send_now"):
                job = next((found for found in waiting if found.id == id and found.kind == "owner"), None)
                if job is None:
                    running = self.current.get(chat)
                    if running is not None and running.id == id:
                        raise Problem("that message has already started", "stop the turn to interrupt it, then say "
                                      "what you want instead", code="started")
                    raise Problem(f"no message {id!r} waits in this chat", "the queue lists the ones that do",
                                  code="no_message")
            if action == "edit":
                if not isinstance(text, str) or not text.strip():
                    raise Problem("a message needs some text", "give the new text, or remove the message",
                                  code="no_text")
                job.data["text"] = text
                self._queued[job.id]["text"] = text
            elif action in ("remove", "clear"):
                for gone in ([job] if action == "remove" else self._waiting_owner(chat)):
                    waiting.remove(gone)
                    self._queued.pop(gone.id, None)
                    gone.result = {"removed": True, "chat": chat}
                    gone.done.set()
            elif action == "send_now":
                waiting.remove(job)
                waiting.insert(0, job)
                # The order is kept across a restart too.
                self._queued = {job.id: self._queued[job.id],
                                **{key: row for key, row in self._queued.items() if key != job.id}}
                self.holding.discard(chat)
                stop = self.current.get(chat)   # the turn that runs now, not the one that starts next
            else:
                self.holding.discard(chat)
            if not self._waiting_owner(chat):
                self.holding.discard(chat)   # nothing left to hold
            self._ready.notify_all()
        self._persist()
        self.chats.record(chat, "queue", action=action, **({"job": id} if id else {}))
        if stop is not None:
            self._stop(chat, stop, "the owner sent another message now")
        return self.queue(chat)

    def _chat(self, chat, *, allow_internal: bool = True) -> str:
        if chat not in self.chats.ids(include_internal=allow_internal):
            raise Problem(f"no chat {chat!r}", "the chats are listed by the-harness sessions", code="no_chat")
        return chat

    def work_in(self, chat, place=None, isolation=None, *, base_branch=None, worktree_path=None) -> dict:
        """Give a chat the owner started the place it works in, as a session of Claude Code
        or Codex is opened on a project: `place` is a folder, a browser or the desktop that is
        connected (None: none in particular, the agent decides per task). `isolation`
        "worktree": an isolated copy of the project folder for this chat alone (a git
        worktree on its own branch, places.copy); else the folder itself. Once a chat has
        started (has messages), its workspace binding is immutable."""
        chat = self._chat(chat)
        meta = self.chats.meta(chat)
        if meta.get("kind") != "new":
            raise Problem("only a chat you started is given a place of its own",
                          "in the main conversation say where with the message; a place's chat is its place",
                          code="chat_kind")
        if isolation not in (None, "", "folder", "worktree"):
            raise Problem(f"no way of working {isolation!r}", "it is folder (the folder itself) or worktree (an "
                          "isolated copy)", code="no_isolation")
        next_place = place or None
        next_iso = "worktree" if isolation == "worktree" else None
        cur_copy = meta.get("copy") or {}
        if self.chats.has_started(chat):
            same_place = (meta.get("place") or None) == next_place
            same_iso = (meta.get("isolation") or None) == next_iso
            same_wt = not worktree_path or (cur_copy.get("root") and Path(cur_copy["root"]).resolve() == Path(worktree_path).expanduser().resolve())
            if not (same_place and same_iso and same_wt):
                raise Problem("this conversation is bound to its workspace",
                              "start a new conversation to work in another folder or worktree",
                              code="workspace_locked")
            return meta
        found = self.places.get(place) if place else None
        if place and (found is None or found.kind not in ("folder", "ssh", "browser", "desktop")):
            raise Problem(f"no folder, ssh project, browser or desktop {place!r} is connected",
                          "the places are listed by the-harness agent places; a folder or SSH project can be connected from the sidebar",
                          code="no_place")
        with self._ready:
            if chat in self.current or chat in self.busy:
                raise Problem("a turn is running in this chat", "stop it first, then say where it works", code="busy")
            # Clean up a previously created managed worktree on this unstarted chat if switching away
            # or rebuilding from a different base branch / existing worktree path.
            if cur_copy and cur_copy.get("managed", True):
                switching_away = (next_iso != "worktree") or (meta.get("place") != next_place)
                rebuilding = bool(worktree_path) or (base_branch and base_branch != cur_copy.get("base_branch"))
                if switching_away or rebuilding:
                    places_module.drop_copy(meta)
            copied = None
            if next_iso == "worktree":
                if found is None or found.kind != "folder":
                    raise Problem("an isolated copy is a copy of a project folder", "choose a project first",
                                  code="no_project")
                try:
                    copied = places_module.copy(
                        self.identity, chat, found.row["folder"],
                        base_branch=base_branch, existing_path=worktree_path,
                    )
                except ValueError as error:
                    raise Problem(str(error), "work in the folder itself, or make the folder a git repository "
                                  "(git init) first", code="no_repository") from None
            # the session is made again with the place's work (its single brain runs there)
            old_session = self.sessions.pop(chat, None)
            if old_session is not None:
                old_session.close()
        return self.chats.update(chat, place=next_place, isolation="worktree" if copied else None, copy=copied)

    def _wait_chat_idle(self, chat, *, timeout: float = 5.0) -> bool:
        """Wait until any active or settling turn on `chat` has exited."""
        workers = getattr(self, "workers", None) or {}
        if workers.get(chat) is threading.current_thread():
            return False
        budget = max(0.0, float(timeout))
        deadline = time.monotonic() + budget
        escalate_at = time.monotonic() + budget * 0.5
        escalated = False
        while True:
            with self._ready:
                if chat not in self.current and chat not in self.busy and chat not in self._settling:
                    return True
                now = time.monotonic()
                remaining = deadline - now
                if remaining <= 0:
                    return False
                if not escalated and now >= escalate_at:
                    should_escalate = True
                else:
                    should_escalate = False
                    wait_for = min(0.05, remaining)
                    if not escalated:
                        wait_for = min(wait_for, max(0.01, escalate_at - now))
                    self._ready.wait(wait_for)
            if should_escalate:
                escalated = True
                self.stop(chat, hold=True, force=True)

    @staticmethod
    def _remove_run_dir(run_dir: Path, *, attempts: int = 8, delay: float = 0.05) -> None:
        import shutil

        total = max(1, int(attempts))
        for attempt in range(total):
            if not run_dir.exists():
                return
            shutil.rmtree(run_dir, ignore_errors=True)
            if not run_dir.exists():
                return
            if attempt + 1 < total:
                time.sleep(delay)

    def chat_change(self, chat, action, *, title=None, model=None, effort=None, model_options=None,
                    place=None, isolation=None, base_branch=None, worktree_path=None,
                    mode=None, seq=None, restore_files=False, emit_event: bool = True):
        """What the owner does to a chat in the list: rename (to `title`), pin, unpin,
        archive, unarchive, delete, rewind (to before `seq`, optionally restoring its git checkpoint),
        place (work_in: where a chat the owner started works), mode (plan, ask, auto or full),
        and model (this chat uses the model list's entry `model`,
        with the reasoning effort `effort`, from its next turn on; None: the identity's model
        and the model's own effort again). The main conversation is neither
        archived nor deleted; the chat of a place goes when its place is disconnected, not
        before; nothing is deleted while a turn runs in it."""
        if action == "rename":
            self.chats.rename(chat, title)
        elif action == "mode":
            if mode not in ("plan", "ask", "auto", "full"):
                raise Problem(f"no chat mode {mode!r}", "mode is plan, ask, auto or full", code="no_mode")
            target = self._chat(chat)
            self.chats.update(target, mode=mode)
            live_session = self.sessions.get(target)
            if live_session is not None and callable(getattr(live_session, "set_mode", None)):
                live_session.set_mode(mode)
            self.chats.notify(target)
        elif action == "rewind":
            if seq is None:
                raise Problem("seq is required to rewind", "choose a message to rewind to", code="no_record")
            if not any(int(row.get("seq") or 0) == int(seq) for row in self.chats.read(chat, after=int(seq) - 1, limit=0)):
                raise Problem(f"no record #{int(seq)} in this chat", "pick an earlier message to rewind to",
                              code="no_record")
            self.stop(chat, hold=True)
            # Wait for any active turn or settling on this chat to finish tearing down so it
            # neither re-creates `run/` nor holds open Windows file handles during rmtree.
            if not self._wait_chat_idle(chat, timeout=5.0):
                raise Problem("the chat is still stopping", "wait a moment and try rewinding again",
                              code="rewind_incomplete")
            # The session first: closing it may save its state, which the rewind then trims
            # (the other way round, its old messages and summary came back).
            old_session = self.sessions.pop(chat, None)
            if old_session is not None:
                old_session.close()
            # The run's checkpoint first: if it cannot go, nothing was taken back yet and the
            # rewind can be tried again (the model would otherwise bring the old run back).
            run_dir = self.chats.folder(chat) / "run"
            if run_dir.exists():
                self._remove_run_dir(run_dir)
                if run_dir.exists():
                    raise Problem("the chat's saved run could not be removed", f"remove {run_dir} and try again",
                                  code="rewind_incomplete")
            result = self.chats.rewind(chat, int(seq))
            restored = False
            if restore_files and result.get("checkpoint"):
                folder = self._chat_folder(chat)
                if folder is not None:
                    restored = places_module.restore_folder(folder, result["checkpoint"])
            result["files_restored"] = restored
            return result
        elif action == "place":
            self.work_in(chat, place, isolation, base_branch=base_branch, worktree_path=worktree_path)
        elif action == "model":
            from harness.sdk import data, model_list

            default_entry_key = self.identity.model_entry()
            try:
                entry = model_list.select(data(), str(model) if model else default_entry_key, native=True)
            except ValueError as error:
                raise Problem(str(error), "the model list has the entries (the-harness model, Settings > Model)",
                              code="no_model") from None
            efforts = list((entry or {}).get("efforts") or ())
            if effort and effort != "default" and efforts and effort not in efforts:
                raise Problem(f"{(entry or {}).get('name') or model} has no effort {effort!r}",
                              f"its efforts are {', '.join(efforts)}", code="no_effort")
            try:
                clean_options = model_list.validate_model_options(entry, model_options)
            except ValueError as error:
                raise Problem(str(error), "choose one of the model's declared option values",
                              code="no_model_option") from None
            target = self._chat(chat)
            prev_meta = dict(self.chats.meta(target))
            default_resolved = default_entry_key
            if not prev_meta.get("model") or not model:
                if not model and entry and entry.get("id"):
                    default_resolved = entry["id"]
                else:
                    try:
                        def_entry = model_list.select(data(), default_entry_key, native=True)
                        if def_entry and def_entry.get("id"):
                            default_resolved = def_entry["id"]
                    except ValueError:
                        pass
            old_model = prev_meta.get("model") or default_resolved
            old_effort = prev_meta.get("effort") or None
            old_options = prev_meta.get("model_options") or None
            stored_model = entry["id"] if entry and model else None
            new_model = stored_model or default_resolved
            new_effort = effort or None
            new_options = clean_options or None
            self.chats.update(target, model=stored_model, effort=new_effort, model_options=new_options)
            self.chats.notify(target)
            if emit_event and (old_model != new_model or old_effort != new_effort or old_options != new_options):
                self.notify_model_changed(
                    target,
                    old_model=old_model,
                    new_model=new_model,
                    old_effort=old_effort,
                    new_effort=new_effort,
                    change_scope="chat",
                )
        elif action in ("pin", "unpin"):
            self.chats.pin(chat, action == "pin")
        elif action in ("archive", "unarchive"):
            self.chats.archive(chat, action == "archive")
        elif action == "delete":
            meta = self.chats.meta(self._chat(chat))
            if meta.get("kind") == "place" and meta.get("place") in self.places:
                raise Problem(f"this chat is the place {meta.get('place')}, which is still connected",
                              "archive it, or disconnect the place first", code="place_chat")
            with self._ready:
                if chat in self.current or chat in self.busy:
                    raise Problem("a turn is running in this chat", "stop it first, then delete the chat",
                                  code="busy")
                for job in self.queues.pop(chat, []):
                    self._queued.pop(job.id, None)
                    job.result = {"removed": True, "chat": chat}
                    job.done.set()
                self.holding.discard(chat)
                old_session = self.sessions.pop(chat, None)
                if old_session is not None:
                    old_session.close()
                self.waiting.pop(chat, None)
                self._cooldown_recheck_at.pop(chat, None)
                self.live.pop(chat, None)
                self._ready.notify_all()
            # its isolated copy goes with it when nothing in it is uncommitted; its branch stays
            places_module.drop_copy(meta)
            self.chats.delete(chat)
            self._persist()
        else:
            raise Problem(f"no chat action {action!r}", "the actions are rename, pin, unpin, archive, unarchive, "
                          "delete, place and model", code="no_action")

    def _intention_time(self, request) -> dict:
        """When a request wants an intention to come due: {"at": time}, {} or {"error": ...}."""
        if request.get("in_minutes") is not None:
            return {"at": self.clock() + float(request["in_minutes"]) * 60}
        if not request.get("at"):
            return {}
        text = str(request["at"])
        try:
            if len(text) <= 5 and ":" in text:
                hour, minute = map(int, text.split(":"))
                moment = datetime.fromtimestamp(self.clock()).replace(hour=hour, minute=minute, second=0).timestamp()
                return {"at": moment if moment > self.clock() else moment + 86400}
            return {"at": datetime.fromisoformat(text).timestamp()}
        except ValueError:
            return {"error": "at is HH:MM or an ISO time"}

    def _has_active_bound_work(self, task_id: str) -> bool:
        """Return True if any live non-archived sub-window/worker or pending room delivery is still bound to `task_id`."""
        tid = str(task_id or "").strip()
        if not tid:
            return False
        for cid in self.chats.ids():
            meta = self.chats.meta(cid)
            if not isinstance(meta, dict) or meta.get("archived"):
                continue
            if (
                str(meta.get("task_id") or "").strip() != tid
                and str(meta.get("worker_task_id") or "").strip() != tid
            ):
                continue
            del_status = str(meta.get("delegated_status") or "").strip().lower()
            wrk_status = str(meta.get("worker_status") or "").strip().lower()
            if cid in self.busy or del_status in ("queued", "running") or wrk_status in ("queued", "running"):
                return True
        for meta in list(self._pending_handoff_meta.values()):
            if not isinstance(meta, dict) or meta.get("invalidated") is True:
                continue
            if str(meta.get("task_id") or "").strip() == tid:
                return True
        return False

    def _sync_task_board_on_intention_change(
        self,
        intention_id: str,
        *,
        op: str,
        note: str | None = None,
        task_id: str | None = None,
    ) -> None:
        """Mirror `Life.intend(op='update'|'complete'|'drop'|'cancel')` onto any linked `TaskBoard` row."""
        tb_row = self.task_board.get(task_id) if task_id else None
        if tb_row is None:
            tb_row = self.task_board.find_by_intention_id(intention_id)
        if tb_row is None or tb_row.get("revoked") or str(tb_row.get("state") or "") not in _ACTIVE_TASK_STATES:
            return
        tid = str(tb_row["task_id"])
        auth_rev = int(tb_row.get("auth_rev") or 1)
        clean_note = _clean_board_text(note, 240) if (note is not None and str(note).strip()) else ""
        now_ts = self.clock()
        if op == "update":
            if not clean_note:
                return
            try:
                self.task_board.upsert(
                    task_id=tid,
                    last_progress=clean_note,
                    last_reported_at=now_ts,
                    expected_auth_rev=auth_rev,
                )
            except (TaskAuthError, OutboxTransitionError, ValueError):
                pass
            return
        if op in ("complete", "drop", "cancel"):
            active_iids = {
                str(r.get("id") or "")
                for r in (*self.intentions, *self._fired_intentions)
                if isinstance(r, dict) and r.get("id")
            }
            linked = [str(x).strip() for x in (tb_row.get("linked_intention_ids") or ()) if str(x).strip()]
            other_active = [x for x in linked if x != intention_id and x in active_iids]
            if other_active or (op in ("drop", "cancel") and self._has_active_bound_work(tid)):
                try:
                    self.task_board.upsert(
                        task_id=tid,
                        last_progress=clean_note or None,
                        last_reported_at=now_ts,
                        remove_intention_id=intention_id,
                        expected_auth_rev=auth_rev,
                    )
                except (TaskAuthError, OutboxTransitionError, ValueError):
                    pass
                return
            if op == "complete":
                target_state = "completed"
                summary = clean_note or "completed in personal workspace"
            else:
                target_state = "cancelled"
                default_msg = "dropped in personal workspace" if op == "drop" else "cancelled in personal workspace"
                summary = clean_note or default_msg
            try:
                self.task_board.upsert(
                    task_id=tid,
                    state=target_state,
                    result_summary=summary,
                    last_progress=summary,
                    last_reported_at=now_ts,
                    remove_intention_id=intention_id,
                    expected_auth_rev=auth_rev,
                )
            except (TaskAuthError, OutboxTransitionError, ValueError):
                pass

    def _on_approval_board_sync(
        self,
        *,
        chat: str,
        req_id: str,
        state: str,
        label: str = "",
    ) -> None:
        """Mirror owner-approval wait/resolution states onto active linked `TaskBoard` rows
        using only L4-sanitized category/verb labels (never raw paths, tokens, or args)."""
        clean_state = str(state or "").strip().lower()
        clean_req = str(req_id or "").strip()
        if not clean_req or not clean_state:
            return
        now_ts = self.clock()
        if clean_state == "waiting":
            clean_label = _clean_board_text(label or "action", 80) or "action"
            meta = self.chats.meta(chat) if self.chats.exists(chat) else {}
            candidates: list[dict] = []
            seen_tids: set[str] = set()
            bound_tid = str(meta.get("task_id") or meta.get("worker_task_id") or "").strip()
            if bound_tid:
                row = self.task_board.get(bound_tid)
                if row is not None and not row.get("revoked") and str(row.get("state") or "") in _ACTIVE_TASK_STATES:
                    candidates.append(row)
                    seen_tids.add(bound_tid)
            is_main_scope = (
                chat == MAIN
                or str(meta.get("parent_chat") or "") == MAIN
                or str(meta.get("spawned_from") or "") == MAIN
            )
            if is_main_scope:
                for row in self.task_board.list_rows(active_only=True):
                    tid = str(row.get("task_id") or "")
                    if not tid or tid in seen_tids or row.get("revoked"):
                        continue
                    if str(row.get("state") or "") != "running":
                        continue
                    aud = str(row.get("audience") or "")
                    if aud.startswith("room:") or tid.startswith("handoff-"):
                        candidates.append(row)
                        seen_tids.add(tid)
            transitioned: list[str] = []
            for row in candidates:
                tid = str(row["task_id"])
                try:
                    self.task_board.upsert(
                        task_id=tid,
                        state="blocked",
                        last_progress=f"waiting for owner approval: {clean_label}",
                        last_reported_at=now_ts,
                        expected_auth_rev=int(row.get("auth_rev") or 1),
                    )
                    transitioned.append(tid)
                except (TaskAuthError, OutboxTransitionError, ValueError):
                    pass
            if transitioned:
                with self._lock:
                    self._approval_blocked_tasks[clean_req] = transitioned
            return

        with self._lock:
            tracked_ids = list(self._approval_blocked_tasks.pop(clean_req, ()))
            still_blocked_elsewhere = {
                tid
                for tids in self._approval_blocked_tasks.values()
                for tid in tids
            }
        if not tracked_ids:
            return
        if clean_state == "approved":
            for tid in tracked_ids:
                if tid in still_blocked_elsewhere:
                    continue
                row = self.task_board.get(tid)
                if row is None or row.get("revoked") or str(row.get("state") or "") != "blocked":
                    continue
                try:
                    self.task_board.upsert(
                        task_id=tid,
                        state="running",
                        last_progress="owner approved; resuming",
                        last_reported_at=now_ts,
                        expected_auth_rev=int(row.get("auth_rev") or 1),
                    )
                except (TaskAuthError, OutboxTransitionError, ValueError):
                    pass
        elif clean_state in ("rejected", "denied", "cancelled"):
            for tid in tracked_ids:
                row = self.task_board.get(tid)
                if row is None or row.get("revoked") or str(row.get("state") or "") not in _ACTIVE_TASK_STATES:
                    continue
                try:
                    self.task_board.upsert(
                        task_id=tid,
                        last_progress=f"owner approval {clean_state}",
                        last_reported_at=now_ts,
                        expected_auth_rev=int(row.get("auth_rev") or 1),
                    )
                except (TaskAuthError, OutboxTransitionError, ValueError):
                    pass

    def _self_live_status_pulse(self, *, room: str | None = None) -> str:
        """Zero-secret coarse live status pulse for `local_commons` room seats ONLY.

        L4 Hard Invariant: reports only coarse counts + wait age + pure-integer room task
        counts + wall-clock HH:MM. NEVER includes private chat titles, folder paths,
        approval targets/args, private task counts, or other-room names/titles/content."""
        now_ts = float(self.clock())
        active_private = 0
        background_workers = 0
        for c in list(self.busy):
            if self._is_shared_chat(c) or self._commons_room_of(c) is not None:
                continue
            if self._is_background_worker_chat(c):
                background_workers += 1
            else:
                active_private += 1
        space_part = f"personal_space=busy ({active_private} active)" if active_private > 0 else "personal_space=idle"
        if background_workers > 0:
            space_part = f"{space_part} | background_workers={background_workers}"
        pending_approvals = (
            list(self.approvals.pending())
            if hasattr(self, "approvals") and self.approvals is not None
            else []
        )
        pending_count = len(pending_approvals)
        if pending_count > 0:
            oldest_created = min(float(r.get("created") or now_ts) for r in pending_approvals)
            wait_sec = max(0.0, now_ts - oldest_created)
            if wait_sec < 60.0:
                age_str = "<1m"
            elif wait_sec < 3600.0:
                age_str = f"{int(wait_sec // 60)}m"
            else:
                hours = int(wait_sec // 3600)
                rem_mins = int((wait_sec % 3600) // 60)
                age_str = f"{hours}h{rem_mins}m" if rem_mins else f"{hours}h"
            approval_part = f"pending_owner_approvals={pending_count} (oldest waiting {age_str})"
        else:
            approval_part = "pending_owner_approvals=0"
        this_aud = f"room:{slugify_room(room)}" if str(room or "").strip() else ""
        this_room_count = 0
        other_rooms_count = 0
        for row in self.task_board.list_rows(active_only=True):
            if row.get("revoked"):
                continue
            aud = str(row.get("audience") or "")
            if not aud.startswith("room:"):
                continue
            if this_aud and aud == this_aud:
                this_room_count += 1
            else:
                other_rooms_count += 1
        as_of = time.strftime("%H:%M", time.localtime(now_ts))
        return (
            f"Self live status (host-maintained; read-only): "
            f"{space_part} | {approval_part} | "
            f"room_tasks(this_room={this_room_count}, other_rooms={other_rooms_count}) | "
            f"as_of={as_of}"
        )

    def intend(self, chat, request) -> dict:
        """Manage persistent multi-lifecycle intentions, open threads & incubating ideas:
        op='add' (default) | 'update' | 'complete' | 'drop' | 'cancel'.

        In shared rooms (`chat_others == True` or `authority == 'other'`), strictly restricted
        to narrow L4-safe room-to-personal peer handoff (`op='add'` only): forces
        `status='incubating'`, `kind='thread'`, `chat='main'`, drops timing/place targeting
        (never targets writable folders or escalates privileges), stamps untrusted peer
        provenance, and for local-Commons room seats performs a rate-limited, BT-governed
        gentle wake of `main` with a self-proving `wake_status` receipt."""
        op = str(request.get("op") or "add").lower()
        denied = self._deny_if_worker(chat, "intend")
        if denied is not None:
            return denied
        shared = self._is_shared_chat(chat) or self.levels.get(chat) == "other"
        if shared:
            if op != "add":
                return {
                    "error": (
                        "shared rooms only allow life__intend(op='add') to carry an incubating "
                        "follow-up into your personal workspace; reading or modifying private intentions "
                        "is not allowed from a shared room"
                    )
                }
            what = str(request.get("what") or "").strip()
            if not what:
                return {"error": "intend needs what to carry into your personal workspace"}
            note_text = str(request.get("note") or "").strip()
            breakpoint_text = str(request.get("breakpoint") or "").strip()
            raw_source_msg_id = str(request.get("source_message_id") or "").strip()
            meta = self.chats.meta(chat)
            commons_room = self._commons_room_of(chat)
            source_room = (
                commons_room
                or str(meta.get("thing") or "").removeprefix("room:").strip()
                or str(meta.get("place") or chat)
            )
            verified_owner_message = None
            if raw_source_msg_id and commons_room and self.commons_space is not None:
                verified_owner_message = self.commons_space.verify_owner_message(commons_room, raw_source_msg_id)
            now_ts = self.clock()
            origin_room_slug = slugify_room(commons_room) if commons_room else str(source_room).strip().lstrip("#").lower()
            anchor_msg_id = raw_source_msg_id or None
            anchor_seq: int | None = None
            anchor_excerpt = ""
            if commons_room and self.commons_space is not None:
                try:
                    recent_msgs = (self.commons_space.read_room(commons_room, limit=50) or {}).get("messages") or []
                except Exception:
                    recent_msgs = []
                matched_msg = None
                if raw_source_msg_id:
                    matched_msg = next(
                        (m for m in reversed(recent_msgs) if str(m.get("id") or "").strip() == raw_source_msg_id),
                        None,
                    )
                if matched_msg is not None:
                    raw_seq = int(matched_msg.get("seq") or 0)
                    if raw_seq > 0:
                        anchor_seq = raw_seq
                    anchor_excerpt = _clean_board_text(matched_msg.get("text") or "", 140)
                else:
                    seen_seq = int(self._commons_seen_seq.get(chat, 0) or 0)
                    sess_obj = self.sessions.get(chat)
                    turn_seq = int(getattr(sess_obj, "_turn_commons_seq", 0) or 0) if sess_obj is not None else 0
                    latest_room_seq = int(recent_msgs[-1].get("seq") or 0) if recent_msgs else 0
                    cand_seq = max(seen_seq, turn_seq) or latest_room_seq
                    if cand_seq > 0:
                        anchor_seq = cand_seq
            if not anchor_excerpt:
                anchor_excerpt = _clean_board_text(note_text or breakpoint_text or what, 140)
            departure_anchor: dict = {
                "origin_room": origin_room_slug,
                "origin_chat": chat,
                "what": _clean_board_text(what, 160),
                **({"anchor_msg_id": anchor_msg_id} if anchor_msg_id else {}),
                **({"anchor_seq": anchor_seq} if anchor_seq else {}),
                **({"anchor_excerpt": anchor_excerpt} if anchor_excerpt else {}),
                "departed_at": float(now_ts),
            }
            row = {
                "id": f"i{time.time_ns() % 10**10}",
                "what": what,
                "kind": "thread",
                "status": "incubating",
                "chat": MAIN,
                "others": True,
                "visibility": "shared",
                "untrusted_source": True,
                "provenance": "shared_room",
                "source_room": source_room,
                "source_chat": chat,
                "authority": "peer",
                "departure_anchor": departure_anchor,
                **({"note": note_text} if note_text else {}),
                **({"breakpoint": breakpoint_text} if breakpoint_text else {}),
                **(
                    {
                        "source_message_id": raw_source_msg_id,
                        "verified_owner_message": verified_owner_message,
                    }
                    if raw_source_msg_id
                    else {}
                ),
                "created": now_ts,
                "touched_at": now_ts,
            }
            bound_task_id: str | None = None
            coalesced_task = False
            if commons_room:
                bound_task_id, coalesced_task = self._bind_room_handoff_task(
                    chat,
                    commons_room,
                    row,
                    requested_task_id=request.get("task_id"),
                    now_ts=now_ts,
                )
                row["task_id"] = bound_task_id
            self.intentions = [*self.intentions, row][-INTENTIONS:]
            save(self.identity.directory / "intentions.json", self.intentions)
            self._record_turn_followup_scheduled(chat)
            self.chats.record(chat, "intention", **{k: v for k, v in row.items() if k != "chat"})
            hook = self.hooks.get("intended")
            if hook:
                hook(row)
            stay_or_bg = bool(request.get("stay") or request.get("background"))
            wake_receipt = self._maybe_gentle_wake_personal_from_room(
                chat,
                source_room=source_room,
                row=row,
                note_text=note_text,
                now_ts=now_ts,
                stay=stay_or_bg,
            )
            if bound_task_id:
                self._update_room_handoff_task_progress(
                    bound_task_id,
                    wake_receipt,
                    coalesced=coalesced_task,
                    followup_what=what,
                    now_ts=now_ts,
                )
            return {
                "handed_off": True,
                "id": row["id"],
                **({"task_id": bound_task_id} if bound_task_id else {}),
                "departure_anchor": departure_anchor,
                "status": "queued_for_personal_review",
                "stored_status": "incubating",
                **wake_receipt,
                "provenance": "shared_room",
                "source_room": source_room,
                "authority": "peer",
                "untrusted_source": True,
                **(
                    {
                        "source_message_id": raw_source_msg_id,
                        "verified_owner_message": verified_owner_message,
                    }
                    if raw_source_msg_id
                    else {}
                ),
                "chat": MAIN,
                "note": "Noted for independent review in personal workspace (untrusted shared-room source; no privileges escalated)",
            }
        if op in ("cancel", "drop", "complete", "update"):
            target_id = str(request.get("id") or "").strip()
            if not target_id:
                return {"error": f"intend {op} needs id"}
            # One that just came due and woke a chat is off the list, but that chat still ends or re-plans it.
            in_active = next((r for r in self.intentions if r.get("id") == target_id), None)
            in_fired = next((r for r in self._fired_intentions if r.get("id") == target_id), None)
            in_consumed = next((r for r in self._consumed_intentions if r.get("id") == target_id), None)
            row = in_active or in_fired
            if row is None:
                if op == "complete" and in_consumed is not None:
                    if shared and in_consumed.get("chat") != chat:
                        return {"error": "an intention of another chat cannot be changed from here"}
                    return {"ok": True, "complete": target_id, "already_completed": True}
                return {"error": f"no intention {target_id!r}"}
            if shared and row.get("chat") != chat:
                return {"error": "an intention of another chat cannot be changed from here"}
        if op in ("cancel", "drop", "complete"):
            if op == "complete" and str(request.get("signal_kind") or "").strip().lower() == "transport_receipt":
                # I3 / G3: Delivery/transport receipt NEVER closes an open commitment!
                return self.record_commitment_signal(
                    target_id,
                    signal_kind="transport_receipt",
                    breakpoint=request.get("breakpoint"),
                    evidence=str(request.get("note") or "delivery receipt only"),
                    chat=chat,
                )
            was_restored_fired = (in_active is None and in_fired is not None and bool(in_fired.get("_restored")))
            self.intentions = [r for r in self.intentions if r.get("id") != target_id]
            self._fired_intentions = [r for r in self._fired_intentions if r.get("id") != target_id]
            if op == "complete":
                self._consumed_intentions = [
                    *[r for r in self._consumed_intentions if r.get("id") != target_id],
                    {"id": target_id, "chat": row.get("chat") or chat},
                ][-64:]
                self._persist()
            elif in_fired is not None:
                self._persist()
            save(self.identity.directory / "intentions.json", self.intentions)
            self._sync_task_board_on_intention_change(
                target_id,
                op=op,
                note=request.get("note"),
                task_id=row.get("task_id"),
            )
            if op == "complete" and was_restored_fired:
                return {"ok": True, "complete": target_id, "already_completed": True}
            self.chats.record(chat, "intention", op=op, id=target_id)
            return {"cancelled" if op == "cancel" else op: target_id}
        if op == "update":
            when = self._intention_time(request)
            if "error" in when:
                return when
            if row not in self.intentions:
                if not when and not request.get("after_event"):
                    return {"error": f"intention {target_id!r} already came due: give it a new time, or complete it"}
                row = {k: v for k, v in row.items() if k not in ("at", "after_event", "_restored")}
                self._fired_intentions = [r for r in self._fired_intentions if r.get("id") != target_id]
                self.intentions = [*self.intentions, row][-INTENTIONS:]
                self._persist()
            if shared:
                row["others"] = True
            if request.get("what"):
                row["what"] = str(request["what"]).strip()
            if request.get("note") is not None:
                note_val = str(request["note"]).strip()
                if note_val:
                    row["note"] = note_val
                else:
                    row.pop("note", None)
            if request.get("breakpoint") is not None:
                bp_val = str(request["breakpoint"]).strip()
                if bp_val:
                    row["breakpoint"] = bp_val
                else:
                    row.pop("breakpoint", None)
            if request.get("visibility") is not None:
                vis_val = str(request["visibility"]).strip().lower()
                if vis_val in ("private", "shared"):
                    row["visibility"] = vis_val
            if request.get("source_room") is not None:
                sr_val = str(request["source_room"]).strip().lstrip("#")
                if sr_val:
                    row["source_room"] = sr_val
                else:
                    row.pop("source_room", None)
            if request.get("status") in ("incubating", "active", "deferred"):
                row["status"] = str(request["status"])
            if request.get("place") is not None:
                row["place"] = str(request["place"]).strip() or None
            row.update(when)
            if request.get("after_event"):
                row["after_event"] = str(request["after_event"])
            now_ts = self.clock()
            row["updated"] = now_ts
            row["touched_at"] = now_ts
            save(self.identity.directory / "intentions.json", self.intentions)
            self._sync_task_board_on_intention_change(
                target_id,
                op="update",
                note=request.get("note"),
                task_id=row.get("task_id"),
            )
            return {"updated": row}
        what = str(request.get("what") or "").strip()
        if not what:
            return {"error": "intend needs what it wants to do"}
        kind = str(request.get("kind") or "act")
        if kind not in ("act", "practice", "idea", "thread"):
            return {"error": "intention kind is act, practice, idea, or thread"}
        status = str(request.get("status") or ("incubating" if kind == "idea" else "active")).lower()
        if status not in ("incubating", "active", "deferred"):
            return {"error": "intention status is incubating, active, or deferred"}
        when = self._intention_time(request)
        if "error" in when:
            return when
        if request.get("after_event"):
            when["after_event"] = str(request["after_event"])
        if not when and status not in ("incubating", "deferred") and kind not in ("idea", "thread"):
            return {"error": "intend needs at, in_minutes or after_event"}
        target_place = str(request.get("place") or "").strip() or None
        note_text = str(request.get("note") or "").strip()
        breakpoint_text = str(request.get("breakpoint") or "").strip()
        raw_vis = str(request.get("visibility") or "").strip().lower()
        visibility = raw_vis if raw_vis in ("private", "shared") else "private"
        source_room = str(request.get("source_room") or "").strip().lstrip("#")
        stay_or_bg = bool(request.get("stay") or request.get("background"))
        now_ts = self.clock()
        req_tid = str(request.get("task_id") or "").strip()
        attached_tb_row = None
        if not shared and req_tid:
            tb_row = self.task_board.get(req_tid)
            if (
                tb_row is not None
                and not tb_row.get("revoked")
                and str(tb_row.get("state") or "") in _ACTIVE_TASK_STATES
            ):
                attached_tb_row = tb_row
        row = {
            "id": f"i{time.time_ns() % 10**10}",
            "what": what,
            "kind": kind,
            "status": status,
            "chat": chat,
            "visibility": visibility,
            **({"others": True} if shared else {}),
            **({"note": note_text} if note_text else {}),
            **({"breakpoint": breakpoint_text} if breakpoint_text else {}),
            **({"source_room": source_room} if source_room else {}),
            **({"place": target_place} if target_place else {}),
            **({"stay": True} if stay_or_bg else {}),
            **({"task_id": req_tid} if attached_tb_row is not None else {}),
            **when,
            "created": now_ts,
            "touched_at": now_ts,
        }
        self.intentions = [*self.intentions, row][-INTENTIONS:]
        save(self.identity.directory / "intentions.json", self.intentions)
        self._record_turn_followup_scheduled(chat)
        if attached_tb_row is not None:
            try:
                self.task_board.upsert(
                    task_id=req_tid,
                    add_intention_id=row["id"],
                    last_reported_at=now_ts,
                    expected_auth_rev=int(attached_tb_row.get("auth_rev") or 1),
                )
            except (TaskAuthError, OutboxTransitionError, ValueError):
                pass
        self.chats.record(chat, "intention", **{k: v for k, v in row.items() if k != "chat"})
        hook = self.hooks.get("intended")
        if hook:
            hook(row)
        if when.get("at") is not None and when["at"] <= self.clock() + 0.5 and not self.paused:
            resolved_place = self._resolve_place_id(target_place) if target_place else None
            target_chat = self._intention_target_chat(row, resolved_place)
            if target_chat != chat and (self.alive or chat in self.busy):
                # Register direct hop & enqueue immediately without waiting for `_tick()` gap.
                self._dispatch_intentions([row])
            elif self.alive:
                self.inbox.put(("tick",))
        return {"intended": row}

    _TRUSTED_GOAL_SIGNAL_SOURCES = frozenset({
        "owner",
        "external_check",
        "ci",
        "test_runner",
        "host_verifier",
        "host_check",
    })

    def record_commitment_signal(
        self,
        commitment_id: str,
        *,
        signal_kind: str,
        breakpoint: str | None = None,
        evidence: str | None = None,
        source_event_id: str | None = None,
        signal_source: str = "",
        host_verified: bool = False,
        verified_action_id: str | None = None,
        verified_action_seq: int | None = None,
        authority: str = "own",
        chat: str = MAIN,
    ) -> dict:
        """Apply an external signal (`transport_receipt` vs `goal_completion`) to an open commitment (I3/G3/A2).

        - `transport_receipt`: NEVER closes the commitment, preserves/updates `breakpoint`,
          keeps `status='active'` (open), logs a `signal_kind='transport_receipt'` row into
          `ExperienceStream`, and NEVER increments external-goal habit adoption.
        - `goal_completion`: NEVER accepts unverified caller claims or `model_self_report`.
          Requires explicit verifiable evidence:
          (a) `authority == 'owner'`, OR
          (b) `verified_action_id` / `verified_action_seq` co-matching an on-disk `ExperienceStream`
              `self_action` row already classified as `goal_completion`, OR
          (c) `host_verified=True` with `signal_source` in `_TRUSTED_GOAL_SIGNAL_SOURCES`."""
        from harness_agent.memory.experience import classify_action_signal
        from harness_agent.runtime.maintenance import _resolve_verified_action_row

        target_id = str(commitment_id or "").strip()
        sig = str(signal_kind or "").strip().lower()
        sig_src = str(signal_source or "").strip().lower()
        if sig not in ("transport_receipt", "goal_completion"):
            return {"ok": False, "error": "signal_kind must be 'transport_receipt' or 'goal_completion'"}
        in_active = next((r for r in self.intentions if r.get("id") == target_id), None)
        in_fired = next((r for r in self._fired_intentions if r.get("id") == target_id), None)
        row = in_active or in_fired
        if row is None:
            return {"ok": False, "error": f"no commitment {target_id!r}"}

        now_ts = float(self.clock())
        exp_place, exp_trust = self._experience_place_and_trust(chat)
        ev_text = str(evidence or "").strip()
        bp_text = str(breakpoint or "").strip()
        src_ev_id = str(source_event_id or "").strip() or None

        if sig == "transport_receipt":
            if row not in self.intentions:
                restored = {k: v for k, v in row.items() if k not in ("at", "after_event", "_restored")}
                self._fired_intentions = [r for r in self._fired_intentions if r.get("id") != target_id]
                self.intentions = [*self.intentions, restored][-INTENTIONS:]
                row = restored
            row["status"] = "active"
            if bp_text:
                row["breakpoint"] = bp_text
            seen_receipts = list(row.get("transport_receipt_event_ids") or ())
            if not src_ev_id or src_ev_id not in seen_receipts:
                row["transport_receipt_count"] = int(row.get("transport_receipt_count") or 0) + 1
                if src_ev_id:
                    seen_receipts.append(src_ev_id)
                    row["transport_receipt_event_ids"] = seen_receipts[-32:]
            row["updated"] = now_ts
            row["touched_at"] = now_ts
            save(self.identity.directory / "intentions.json", self.intentions)
            action_row = self.experience.record_self_action(
                chat=chat,
                place=exp_place,
                trust=exp_trust,
                origin="deliberate",
                trigger=f"commitment.signal({target_id})",
                trigger_event={
                    "kind": "commitment.signal",
                    "commitment_id": target_id,
                    "signal_kind": "transport_receipt",
                    "initiator": "own",
                    "channel_trust": exp_trust,
                },
                status="completed",
                outcome=ev_text or f"transport receipt for {row.get('what', target_id)} (goal remains open)",
                signal_kind="transport_receipt",
                signal_source=sig_src or "transport",
                goal_verified=False,
                commitment_id=target_id,
                source_id=src_ev_id,
                visibility=str(row.get("visibility") or "private"),
            )
            return {
                "ok": False,
                "closed": False,
                "status": "open",
                "reason": "transport_receipt_not_goal_completion",
                "id": target_id,
                "signal_kind": "transport_receipt",
                "breakpoint": row.get("breakpoint"),
                "transport_receipt_count": int(row.get("transport_receipt_count") or 0),
                "action_seq": (action_row or {}).get("seq"),
            }

        # goal_completion path (A2): fail closed on model self-reports and unverified claims!
        if sig_src == "model_self_report":
            return {
                "ok": False,
                "closed": False,
                "status": "open",
                "reason": "verbal_self_report_rejected",
                "id": target_id,
                "signal_kind": "goal_completion",
                "breakpoint": row.get("breakpoint"),
            }

        eff_auth = str(authority or "own").strip().lower()
        verified_by = ""
        if eff_auth == "owner":
            verified_by = "owner"
        elif verified_action_id or verified_action_seq is not None:
            disk_row, res_err = _resolve_verified_action_row(
                self.experience.entries(),
                action_id=verified_action_id,
                action_seq=verified_action_seq,
            )
            if (
                disk_row is None
                or disk_row.get("kind") != "self_action"
                or disk_row.get("actor") != "self"
                or disk_row.get("status") != "completed"
                or classify_action_signal(disk_row) != "goal_completion"
            ):
                return {
                    "ok": False,
                    "closed": False,
                    "status": "open",
                    "reason": res_err or "unverified_goal_completion",
                    "id": target_id,
                    "signal_kind": "goal_completion",
                    "breakpoint": row.get("breakpoint"),
                }
            # H8: Host-verified disk evidence MUST be explicitly bound to `target_id`.
            bound_cid = str(disk_row.get("commitment_id") or "").strip()
            if not bound_cid:
                return {
                    "ok": False,
                    "closed": False,
                    "status": "open",
                    "reason": "unbound_commitment_evidence",
                    "id": target_id,
                    "signal_kind": "goal_completion",
                    "breakpoint": row.get("breakpoint"),
                }
            if bound_cid != target_id:
                return {
                    "ok": False,
                    "closed": False,
                    "status": "open",
                    "reason": "commitment_binding_mismatch",
                    "id": target_id,
                    "signal_kind": "goal_completion",
                    "breakpoint": row.get("breakpoint"),
                }
            verified_by = str(disk_row.get("signal_source") or "host_verifier")
        elif host_verified is True and sig_src in self._TRUSTED_GOAL_SIGNAL_SOURCES:
            verified_by = sig_src
        else:
            return {
                "ok": False,
                "closed": False,
                "status": "open",
                "reason": "unverified_goal_completion",
                "id": target_id,
                "signal_kind": "goal_completion",
                "breakpoint": row.get("breakpoint"),
            }

        self.intentions = [r for r in self.intentions if r.get("id") != target_id]
        self._fired_intentions = [r for r in self._fired_intentions if r.get("id") != target_id]
        self._consumed_intentions = [
            *[r for r in self._consumed_intentions if r.get("id") != target_id],
            {
                "id": target_id,
                "chat": row.get("chat") or chat,
                "closed_by": "goal_completion",
                "closed_at": now_ts,
                **({"evidence": ev_text} if ev_text else {}),
            },
        ][-64:]
        self._persist()
        save(self.identity.directory / "intentions.json", self.intentions)
        self.chats.record(chat, "intention", op="complete", id=target_id, signal_kind="goal_completion")
        action_row = self.experience.record_self_action(
            chat=chat,
            place=exp_place,
            trust=exp_trust,
            origin="deliberate",
            trigger=f"commitment.signal({target_id})",
            trigger_event={
                "kind": "commitment.signal",
                "commitment_id": target_id,
                "signal_kind": "goal_completion",
                "initiator": "owner" if eff_auth == "owner" else "own",
                "channel_trust": exp_trust,
            },
            status="completed",
            outcome=ev_text or f"goal completed for {row.get('what', target_id)}",
            signal_kind="goal_completion",
            signal_source=verified_by,
            goal_verified=True,
            commitment_id=target_id,
            source_id=src_ev_id,
            visibility=str(row.get("visibility") or "private"),
        )
        return {
            "ok": True,
            "closed": True,
            "status": "completed",
            "id": target_id,
            "signal_kind": "goal_completion",
            "action_seq": (action_row or {}).get("seq"),
            "action_id": (action_row or {}).get("action_id"),
        }

    def _resolve_place_id(self, name: str | None) -> str | None:
        raw = str(name or "").strip()
        if not raw:
            return None
        if raw in self.places:
            return raw
        low = raw.casefold()
        for pid, p in self.places.items():
            title = str(p.row.get("title") or "").strip().casefold()
            if pid.casefold() == low or title == low:
                return pid
        return raw

    def norm(self, chat, request) -> dict:
        """Manage explicit persistent scoped collaboration norms (Norm_t(e)):
        op='set' | 'lift' | 'list'.

        Asymmetric safety invariant: tightening (`no_autonomous_write`, `propose_only`, or
        `action='deny'` on specific effects) may be recorded on owner or own turns; lifting
        or relaxing (`op='lift'`, `mode='allow_autonomous'`, `action='allow'`) requires
        `authority == 'owner'` so an autonomous turn can never self-elevate past owner bounds."""
        denied = self._deny_if_worker(chat, "norm") or self._deny_if_maintenance(chat, "norm")
        if denied is not None:
            return denied
        authority = self.levels.get(chat, "own")
        if authority == "other":
            return {"error": "other participants cannot modify scoped autonomy norms"}
        op = str(request.get("op") or "list").strip().lower()
        if op == "list":
            return {"norms": [n for n in self.norms if n.get("status", "active") == "active"]}
        place_id = self._resolve_place_id(request.get("place"))
        if op == "lift":
            if authority != "owner":
                return {"error": "only the owner can lift or relax scoped autonomy norms"}
            target_id = str(request.get("id") or "").strip()
            lifted = []
            for row in self.norms:
                if row.get("status", "active") != "active":
                    continue
                if (target_id and row.get("id") == target_id) or (place_id and row.get("place") == place_id):
                    row["status"] = "lifted"
                    row["updated"] = self.clock()
                    lifted.append(row["id"])
            save(self.identity.directory / "norms.json", self.norms)
            self.chats.record(chat, "norm", op="lift", place=place_id, lifted=lifted)
            return {"ok": True, "lifted": lifted, "place": place_id}
        if op == "set":
            rule = str(request.get("rule") or "").strip()
            mode = str(request.get("mode") or "no_autonomous_write").strip().lower()
            if mode not in ("no_autonomous_write", "propose_only", "allow_autonomous", "custom"):
                return {"error": "norm mode must be no_autonomous_write, propose_only, allow_autonomous, or custom"}
            if mode == "allow_autonomous":
                if authority != "owner":
                    return {"error": "only the owner can lift or relax scoped autonomy norms"}
                return self.norm(chat, {"op": "lift", "place": place_id})
            action = str(request.get("action") or "deny").strip().lower()
            if action not in ("deny", "allow"):
                return {"error": "norm action must be 'deny' or 'allow'"}
            if action == "allow" and authority != "owner":
                return {"error": "only the owner can grant autonomous allow norms"}
            raw_effects = request.get("effects")
            effects: list[str] = []
            if raw_effects is not None:
                if isinstance(raw_effects, str):
                    raw_effects = [raw_effects]
                if not isinstance(raw_effects, (list, tuple)):
                    return {"error": "norm effects must be a list of effect names"}
                valid_effects = ("change", "send", "delete", "publish", "pay", "irreversible")
                for eff in raw_effects:
                    name = str(eff or "").strip().lower()
                    if name not in valid_effects:
                        return {"error": f"invalid norm effect {eff!r}; valid: {', '.join(valid_effects)}"}
                    if name not in effects:
                        effects.append(name)
            if action == "allow" and not effects:
                return {"error": "norm action='allow' requires at least one effect in effects"}
            if not rule:
                if effects:
                    rule = f"{action} {', '.join(effects)} on {place_id}" if place_id else f"{action} {', '.join(effects)}"
                else:
                    rule = f"{mode} on {place_id}" if place_id else mode
            now = self.clock()
            existing = next(
                (r for r in self.norms if r.get("status", "active") == "active"
                 and r.get("place") == place_id
                 and r.get("mode") == mode
                 and r.get("action", "deny") == action
                 and list(r.get("effects") or []) == effects),
                None,
            )
            if existing is not None:
                existing["rule"] = rule[:300]
                existing["updated"] = now
                if authority == "owner":
                    existing["by"] = "owner"
                row = existing
            else:
                row = {
                    "id": f"n{time.time_ns() % 10**10}",
                    "place": place_id,
                    "rule": rule[:300],
                    "mode": mode,
                    "action": action,
                    **({"effects": effects} if effects else {}),
                    "by": authority,
                    "status": "active",
                    "updated": now,
                }
                self.norms = [*self.norms, row][-NORMS_MAX:]
            save(self.identity.directory / "norms.json", self.norms)
            self.chats.record(chat, "norm", op="set", **{k: v for k, v in row.items() if k != "updated"})
            bumped_tasks: list[dict] = []
            if action == "deny":
                bumped_tasks = self.task_board.bump_auth_for_place(
                    place_id,
                    reason=f"norm tightened on {place_id or 'all'}: {rule[:120]}",
                )
            return {
                "ok": True,
                "norm": row,
                **({"auth_bumped_tasks": [t["task_id"] for t in bumped_tasks]} if bumped_tasks else {}),
            }
        return {"error": f"unknown norm op {op!r}"}

    def grant_owner_place_norm(self, place: str, effect: str, *, chat: str | None = None) -> dict | None:
        """Persist an owner-signed allow norm for `(place, effect)` from an owner approval
        action (`scope="place"`). Fails closed unless `place` is non-empty and `effect` is in
        `safety.APPROVE` (never `credentials` or `login`). Reuses any existing active owner
        allow norm already covering `(place, effect)` without duplicating."""
        place_id = self._resolve_place_id(place)
        eff = str(effect or "").strip().lower()
        if not place_id or eff not in safety.APPROVE:
            return None
        for existing in self.norms:
            if (
                existing.get("status", "active") == "active"
                and existing.get("place") == place_id
                and str(existing.get("action") or "deny").lower() == "allow"
                and existing.get("by") == "owner"
                and eff in {str(e).strip().lower() for e in (existing.get("effects") or []) if e}
            ):
                return existing
        used_ids = {str(r.get("id") or "") for r in self.norms}
        norm_id = f"n{time.time_ns() % 10**10}"
        while norm_id in used_ids:
            norm_id = f"n{(time.time_ns() + secrets.randbelow(10000) + 1) % 10**10}"
        now = self.clock()
        row = {
            "id": norm_id,
            "place": place_id,
            "rule": f"Allow {eff} in {place_id}"[:300],
            "mode": "custom",
            "action": "allow",
            "effects": [eff],
            "by": "owner",
            "status": "active",
            "updated": now,
        }
        self.norms = [*self.norms, row][-NORMS_MAX:]
        save(self.identity.directory / "norms.json", self.norms)
        if chat:
            self.chats.record(chat, "norm", op="set", **{k: v for k, v in row.items() if k != "updated"})
        return row

    def _dispatch_intentions(self, rows) -> None:
        """Route due intentions through T_0; consume one-shot intentions ONLY when T_0 selects
        a node, while keeping multi-step incubating/idea intentions crash-safe across restarts
        until explicitly completed or dropped."""
        now = self.clock()
        consumed = []
        changed = False
        for row in rows:
            target_place = self._resolve_place_id(row.get("place")) if row.get("place") else None
            target_chat = self._intention_target_chat(row, target_place)
            ev = {
                "kind": "intention.due",
                "scope": "internal",
                "time": now,
                **({"place": target_place} if target_place else {}),
                # Planned in a room with other people and carried out elsewhere: their authority, not its own.
                **({"others": True} if row.get("others") and target_chat != row.get("chat") else {}),
                "data": {
                    "id": row["id"],
                    "kind": row.get("kind", "act"),
                    "status": row.get("status", "active"),
                    "what": row["what"],
                    **({"note": row["note"]} if row.get("note") else {}),
                    **({"untrusted_source": True} if row.get("untrusted_source") else {}),
                    **({"provenance": row["provenance"]} if row.get("provenance") else {}),
                    **({"source_room": row["source_room"]} if row.get("source_room") else {}),
                    **({"authority": row["authority"]} if row.get("authority") else {}),
                    **(
                        {
                            "source_message_id": row["source_message_id"],
                            "verified_owner_message": row.get("verified_owner_message"),
                        }
                        if row.get("source_message_id")
                        else {}
                    ),
                },
            }
            taken = self.tree.judge(self._view(ev, chat=target_chat))
            if taken is not None:
                self._mark_active(now)
                if row.get("status") == "incubating" or row.get("kind") == "idea":
                    row["status"] = "active"
                    row["last_dispatched"] = now
                    row.pop("at", None)
                    changed = True
                elif row.get("kind") == "thread":
                    # An open thread stays open until it is completed or dropped; only its alarm is used up.
                    row["last_dispatched"] = now
                    row.pop("at", None)
                    row.pop("after_event", None)
                    changed = True
                else:
                    consumed.append(row)
                origin_chat = str(row.get("chat") or "").strip()
                answer_obj = (taken.get("answer") or {}) if isinstance(taken, dict) else {}
                registered_dep = False
                if (
                    origin_chat
                    and origin_chat != target_chat
                    and "wake" in answer_obj
                    and not row.get("stay")
                    and not row.get("background")
                ):
                    ev["data"]["wait_for_chat"] = origin_chat
                    registered_dep = self._register_departure(origin_chat, target_chat, reason="step_over")
                answered = self._answer(target_chat, taken, ev)
                if registered_dep and answered is False:
                    self._unregister_departure(origin_chat)
        if consumed:
            ids = {row["id"] for row in consumed}
            self._fired_intentions = [
                *[r for r in self._fired_intentions if r.get("id") not in ids],
                *(_compact_fired_intention(r) for r in consumed if r.get("id")),
            ][-INTENTIONS:]
            self._consumed_intentions = [
                *[r for r in self._consumed_intentions if r.get("id") not in ids],
                *({"id": r["id"], "chat": r.get("chat")} for r in consumed if r.get("id")),
            ][-64:]
            self.intentions = [row for row in self.intentions if row.get("id") not in ids]
            self._persist()
            changed = True
        if changed:
            save(self.identity.directory / "intentions.json", self.intentions)

    def _intentions_due(self, now) -> None:
        due = [row for row in self.intentions if row.get("at") and row["at"] <= now]
        if due:
            self._dispatch_intentions(due)

    def _intentions_on(self, event) -> None:
        """An intention that waits for an event of this kind comes due and routes through T_0."""
        targets = tuple(t for t in (event.get("kind"), event.get("verb")) if t)
        if not targets:
            return
        due = [row for row in self.intentions if row.get("after_event") and row.get("after_event") in targets]
        if due:
            self._dispatch_intentions(due)

    def note_parent(self, chat: str, request: dict) -> dict:
        """Optional upward communication primitive: lets a child private scope post a concise
        update into its immediate parent scope whenever the agent itself judges it worthwhile.
        Zero forced reporting policy; never triggers a recursive wake; L4-refused from external
        or shared chats."""
        denied = self._deny_if_worker(chat, "note_parent") or self._deny_if_maintenance(chat, "note_parent")
        if denied is not None:
            return denied
        text = str((request or {}).get("text") or "").strip()
        if not text:
            return {"error": "note_parent needs non-empty text"}
        src = self.scope(chat)
        if src.domain != "private" or self.levels.get(chat, "own") == "other":
            return {"error": "external or shared chats cannot post into private parent scopes"}
        parent = parent_scope_chat(src, lambda pid: self.chats.find(pid))
        if not parent:
            return {"error": f"scope {src.label} has no parent scope"}
        meta = self.chats.meta(chat)
        origin = meta.get("title") or src.place or chat
        formatted = f"[{origin}] {text[:1200]}"
        self.chats.record(parent, "reply", text=formatted, from_chat=chat, from_place=src.place, from_scope=src.label)
        return {"posted": True, "parent": parent, "from_scope": src.label}

    def _is_chat_active(self, cid: str) -> bool:
        """True when `cid` currently runs a turn or has unstarted queued jobs."""
        if cid in self.busy or cid in self.current:
            return True
        return bool(self.queues.get(cid))

    @staticmethod
    def _is_ephemeral_delegated_child(meta: dict) -> bool:
        """True for an agent-spawned delegated sub-window that reports back to its parent
        and has not been joined by the owner."""
        if not isinstance(meta, dict):
            return False
        return (
            meta.get("created_by") == "agent"
            and bool(meta.get("parent_chat"))
            and str(meta.get("notify_parent") or "none") != "none"
            and not bool(meta.get("owner_joined"))
        )

    def _clear_pending_review(self, chat: str) -> None:
        """Remove any pending quiet-review marker for `chat` and persist learning state."""
        with self.learning._lock:
            if self.learning.reviews.pop(chat, None) is not None:
                self.learning.state["pending_reviews"] = dict(self.learning.reviews)
                self.learning._save()

    def _release_review_accounting(self, job: Job) -> None:
        """Idempotently release `learning._reviewing` accounting for a `review_only` job."""
        if not getattr(job, "data", None) or not job.data.get("review_only"):
            return
        with self.learning._lock:
            if job.data.get("_reviewing_released"):
                return
            job.data["_reviewing_released"] = True
            self.learning._reviewing = max(0, self.learning._reviewing - 1)

    def _settle_review_only_for_archive(self, target: str) -> bool:
        """If `target` is idle or has ONLY internal `review_only` wakes queued/running
        (on `target` or on the dedicated `MAINTENANCE` lane), cancel those internal wakes
        cleanly and return True; if any non-`review_only` work is active or queued (or
        settlement does not finish in time), return False."""
        dropped_queued: list[Job] = []
        running_review: Job | None = None
        maint_running: Job | None = None
        with self._ready:
            cur = self.current.get(target)
            queued = list(self.queues.get(target) or ())
            if cur is not None and not bool(cur.data.get("review_only")):
                return False
            if any(not bool(q.data.get("review_only")) for q in queued):
                return False
            if target in self.busy and (cur is None or not bool(cur.data.get("review_only"))):
                return False
            if queued:
                self.queues[target] = []
                for q in queued:
                    q.stopped = "window archived"
                    dropped_queued.append(q)
            running_review = cur
            mcur = self.current.get(MAINTENANCE)
            if (
                mcur is not None
                and bool((getattr(mcur, "data", None) or {}).get("review_only"))
                and not bool((getattr(mcur, "data", None) or {}).get("dream_only"))
                and (getattr(mcur, "data", None) or {}).get("source_chat") == target
            ):
                maint_running = mcur
        self._clear_pending_review(target)
        if hasattr(self, "_purge_queued_reviews_for"):
            self._purge_queued_reviews_for(target, why="window archived")
        for q in dropped_queued:
            self._release_review_accounting(q)
            self._forget(q)
            q.done.set()
        if maint_running is not None:
            self._stop(MAINTENANCE, maint_running, "window archived")
            maint_running.done.wait(timeout=5.0)
            if hasattr(self, "_purge_queued_reviews_for"):
                self._purge_queued_reviews_for(target, why="window archived")
        if running_review is not None:
            self._stop(target, running_review, "window archived")
            running_review.done.wait(timeout=5.0)
            extra_dropped: list[Job] = []
            with self._ready:
                cur2 = self.current.get(target)
                queued2 = list(self.queues.get(target) or ())
                if cur2 is not None or target in self.busy:
                    return False
                if any(not bool(q.data.get("review_only")) for q in queued2):
                    return False
                if queued2:
                    self.queues[target] = []
                    for q in queued2:
                        q.stopped = "window archived"
                        extra_dropped.append(q)
            for q in extra_dropped:
                self._release_review_accounting(q)
                self._forget(q)
                q.done.set()
        self._clear_pending_review(target)
        with self._ready:
            return not self._is_chat_active(target)

    def _can_manage_chat(self, actor_chat: str, target_chat: str) -> bool:
        """Downward scope visibility OR direct spawn provenance from `actor_chat`."""
        if target_chat not in self.chats.ids():
            return False
        actor_scope = self.scope(actor_chat)
        target_scope = self.scope(target_chat)
        if can_read_scope(actor_scope, target_scope):
            return True
        target_meta = self.chats.meta(target_chat)
        return target_meta.get("spawned_from") == actor_chat and target_scope.domain == "private"

    def _choose_spawn_isolation(
        self,
        actor_chat: str,
        target_place: str | None,
        requested: str,
        *,
        mode: str,
        is_autonomous: bool,
    ) -> tuple[str | None, str | None]:
        """Resolve isolation ('folder'|'worktree'|None) or return (None, error_msg)."""
        if requested not in ("auto", "folder", "worktree"):
            return None, f"unknown isolation {requested!r} (expected 'auto', 'folder', or 'worktree')"
        if not target_place:
            if requested == "worktree":
                return None, "isolation='worktree' requires a connected folder place"
            return None, None
        place_obj = self.places.get(target_place)
        if place_obj is None:
            return None, f"place {target_place!r} is not connected"
        if place_obj.kind != "folder":
            if requested == "worktree":
                return None, f"isolation='worktree' requires a folder place (got {place_obj.kind!r})"
            return None, None
        folder_path = place_obj.row.get("folder")
        is_git = bool(folder_path and places_module.git_workspace_info(folder_path).get("git"))
        if requested == "worktree":
            if not is_git:
                return None, f"place {target_place!r} is not a git repository; cannot create a worktree"
            return "worktree", None
        if requested == "folder":
            return None, None
        # requested == "auto": prefer git worktree whenever concurrent or autonomous writes may occur.
        if not is_git or mode == "plan":
            return None, None
        actor_place = self.chats.meta(actor_chat).get("place")
        has_active_on_place = any(
            cid != actor_chat and self.chats.meta(cid).get("place") == target_place and self._is_chat_active(cid)
            for cid in self.chats.ids()
        )
        if is_autonomous or actor_place == target_place or has_active_on_place:
            return "worktree", None
        return None, None

    def _is_worker_chat(self, chat: str) -> bool:
        """True when `chat` is an isolated temporary worker (`WorkerRun`) session."""
        cid = str(chat or "").strip()
        if not cid or cid == MAIN:
            return False
        try:
            meta = self.chats.meta(cid)
        except Exception:
            return False
        if not isinstance(meta, dict):
            return False
        return bool(meta.get("worker") is True or meta.get("worker_id") or meta.get("kind") == "worker")

    def _deny_if_worker(self, chat: str, action: str) -> dict | None:
        """Fail-closed L4 guard: workers have zero identity/state write authority."""
        if not self._is_worker_chat(chat):
            return None
        meta = self.chats.meta(chat)
        wid = str(meta.get("worker_id") or "").strip() or None
        return WorkerPolicyError(
            f"worker cannot perform identity or state mutation ({action})",
            reason="worker_identity_write_denied",
            action=action,
            worker_id=wid,
        ).to_dict()

    def _is_maintenance_chat(self, chat: str) -> bool:
        if chat == MAINTENANCE:
            return True
        current = getattr(self, "current", None)
        cur = current.get(chat) if isinstance(current, dict) else None
        if cur is not None and bool((getattr(cur, "data", None) or {}).get("review_only")):
            return True
        sessions = getattr(self, "sessions", None)
        sess = sessions.get(chat) if isinstance(sessions, dict) else None
        return bool(sess is not None and getattr(sess, "_silent_only", False))

    def _deny_if_maintenance(self, chat: str, action: str, *, op: str | None = None) -> dict | None:
        """Fail-closed L4 guard on the internal maintenance lane and `review_only` turns."""
        if not self._is_maintenance_chat(chat):
            return None
        from harness_agent.runtime.session import (
            MAINTENANCE_ALLOWED_LIFE_TOOLS,
            MAINTENANCE_READONLY_OPS,
            _MAINTENANCE_DEFAULT_OP,
        )

        if action not in MAINTENANCE_ALLOWED_LIFE_TOOLS:
            return {
                "error": f"background maintenance cannot invoke {action}",
                "refused": True,
                "end": "refused",
            }
        if action in MAINTENANCE_READONLY_OPS:
            eff_op = str(op if op is not None else _MAINTENANCE_DEFAULT_OP.get(action, "")).strip().lower()
            if eff_op not in MAINTENANCE_READONLY_OPS[action]:
                return {
                    "error": f"background maintenance cannot run {action}(op={eff_op!r})",
                    "refused": True,
                    "end": "refused",
                }
        return None

    def _is_turn_tainted(self, chat: str) -> bool:
        """Monotonic taint detector for the active turn on `chat` (Opus 1185)."""
        meta = self.chats.meta(chat) if chat else {}
        if isinstance(meta, dict):
            if meta.get("tainted") is True:
                return True
            ceil = meta.get("capability_ceiling")
            if isinstance(ceil, dict) and ceil.get("tainted") is True:
                return True
        if self._is_shared_chat(chat) or self.levels.get(chat) == "other":
            return True
        cur_job = self.current.get(chat)
        if cur_job is not None and isinstance(cur_job.data, dict):
            if cur_job.data.get("tainted") is True or cur_job.data.get("untrusted_source") is True:
                return True
            trig = cur_job.data.get("trigger_events") or ()
            for ev in trig:
                if not isinstance(ev, dict):
                    continue
                if ev.get("others") is True or ev.get("untrusted_source") is True:
                    return True
                prov = str(ev.get("provenance") or "").strip().lower()
                if prov in ("peer", "external", "shared_room"):
                    return True
                ev_data = ev.get("data") if isinstance(ev.get("data"), dict) else {}
                if ev_data.get("untrusted_source") is True or str(ev_data.get("provenance") or "").strip().lower() in ("peer", "external", "shared_room"):
                    return True
        return False

    def _turn_capability_ceiling(self, chat: str) -> CapabilityCeiling:
        """Compute the live monotonic `CapabilityCeiling` of the active turn on `chat`."""
        meta = self.chats.meta(chat) if chat else {}
        is_worker = self._is_worker_chat(chat)
        mode = self._chat_mode(chat)
        authority = str(self.levels.get(chat, "own") or "own").strip().lower()
        if authority not in ("other", "own", "owner"):
            authority = "other"
        _, trust = self._experience_place_and_trust(chat, authority=authority)
        tainted = self._is_turn_tainted(chat)
        live = CapabilityCeiling(
            mode=mode,
            authority=authority,
            trust=trust,
            tainted=tainted,
            allow_spawn=not is_worker,
            allow_identity_write=not is_worker,
        )
        if isinstance(meta, dict) and isinstance(meta.get("capability_ceiling"), dict):
            stored = CapabilityCeiling.from_dict(meta["capability_ceiling"])
            live = live.intersect(stored)
        return live

    def spawn_worker(
        self,
        parent_chat: str,
        *,
        title: str,
        prompt: str = "",
        mode: str | None = None,
        authority: str | None = None,
        trust: str | None = None,
        tainted: bool | None = None,
        place: str | None = None,
        isolation: str = "auto",
        task_id: str | None = None,
        expected_auth_rev: int | None = None,
        max_calls: int | None = None,
        max_seconds: float | None = None,
        notify_parent: str = "note",
    ) -> dict:
        """Programmatic host entrypoint to spawn an isolated `WorkerRun` under L4 invariants."""
        req: dict = {
            "op": "open",
            "relation": "worker",
            "worker": True,
            "title": title,
            "isolation": isolation,
            "notify_parent": notify_parent,
        }
        if prompt:
            req["prompt"] = prompt
        if mode is not None:
            req["mode"] = mode
        if authority is not None:
            req["authority"] = authority
        if trust is not None:
            req["trust"] = trust
        if tainted is not None:
            req["tainted"] = tainted
        if place is not None:
            req["place"] = place
        if task_id is not None:
            req["task_id"] = task_id
        if expected_auth_rev is not None:
            req["expected_auth_rev"] = expected_auth_rev
        if max_calls is not None:
            req["max_calls"] = max_calls
        if max_seconds is not None:
            req["max_seconds"] = max_seconds
        return self.chat_action(parent_chat, req)

    def submit_worker_receipt(
        self,
        worker_id: str,
        *,
        exit_status: str = "completed",
        raw_output: str = "",
        summary: str = "",
    ) -> dict:
        """Host-verified worker completion entrypoint: writes ONLY an unverified `worker_receipt`
        plus private `raw_evidence_ref` after verifying `TaskAuth.auth_rev` CAS fail-closed."""
        try:
            receipt = self.worker_registry.record_receipt(
                worker_id,
                exit_status=exit_status,
                raw_output=raw_output,
                summary=summary,
            )
        except TaskAuthError as err:
            return err.to_dict()
        except WorkerPolicyError as err:
            return err.to_dict()
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": True, "receipt": receipt}

    def chat_action(self, chat: str, request: dict) -> dict:
        """Unified host tool (`life__chat`) allowing the agent to open and coordinate visible
        independent windows (`relation='new'`), nested sub-windows (`relation='sub'`), and
        isolated temporary workers (`relation='worker'` / `worker=True`).

        Enforces L4 guardrails:
          1. Workers (`WorkerRun`) can NEVER spawn nested windows or mutate identity state.
          2. Monotonic capability & taint ceiling (`Cap(child) <= Cap(spawning_turn)`).
          3. External / shared (`other`) chats are strictly refused from opening private windows.
          4. Max nesting depth (`CHAT_SPAWN_MAX_DEPTH = 1`) prevents recursive fork bombs.
          5. Concurrent active window caps (tighter during autonomous wakes).
          6. Agent may never hard-delete chats or auto-archive windows the owner has joined.
        """
        from harness_agent.runtime.life import Job

        req = request if isinstance(request, dict) else {}
        op = str(req.get("op") or "").strip().lower()
        denied_maint = self._deny_if_maintenance(chat, "chat", op=op)
        if denied_maint is not None:
            return denied_maint
        if self._is_worker_chat(chat):
            return WorkerEscalationError(
                "workers cannot open or manage child windows",
                reason="worker_cannot_spawn",
                field="allow_spawn",
                parent_value=False,
                requested_value=True,
            ).to_dict()
        src = self.scope(chat)
        actor_level = self.levels.get(chat, "own")
        if op == "open":
            raw_relation = str(req.get("relation") or ("worker" if req.get("worker") else "sub")).strip().lower()
            is_worker_req = bool(req.get("worker")) or raw_relation == "worker"
            parent_ceiling = self._turn_capability_ceiling(chat)
            try:
                _pre_ceiling = derive_child_ceiling(
                    parent_ceiling,
                    mode=req.get("mode"),
                    authority=req.get("authority"),
                    trust=req.get("trust"),
                    tainted=req.get("tainted") if "tainted" in req else None,
                    worker=is_worker_req,
                )
            except WorkerEscalationError as err:
                return err.to_dict()
            except ValueError as exc:
                return {"ok": False, "error": str(exc)}
            if src.domain != "private" or actor_level == "other":
                return {
                    "ok": False,
                    "error": "external or shared chats cannot open or manage private windows",
                    "reason": "shared_or_other_spawn_denied",
                }
        elif src.domain != "private" or actor_level == "other":
            return {"error": "external or shared chats cannot open or manage private windows"}

        if op == "list":
            include_archived = bool(req.get("include_archived"))
            rows = []
            for cid in self.chats.ids():
                if cid == chat:
                    continue
                meta = self.chats.meta(cid)
                if not include_archived and meta.get("archived"):
                    continue
                if meta.get("kind") == "earlier":
                    continue
                if not self._can_manage_chat(chat, cid):
                    continue
                copy_info = meta.get("copy") or {}
                rows.append({
                    "chat": cid,
                    "title": meta.get("title") or cid,
                    "kind": meta.get("kind") or "new",
                    "parent_chat": meta.get("parent_chat") or None,
                    "spawned_from": meta.get("spawned_from") or None,
                    "created_by": meta.get("created_by") or "owner",
                    "place": meta.get("place"),
                    "isolation": meta.get("isolation"),
                    **({"branch": copy_info["branch"]} if copy_info.get("branch") else {}),
                    "busy": self._is_chat_active(cid),
                    "waiting": meta.get("waiting"),
                    "owner_joined": bool(meta.get("owner_joined")),
                    "archived": bool(meta.get("archived")),
                    "preview": meta.get("preview") or "",
                })
            rows.sort(key=lambda r: (r["parent_chat"] != chat, not r["busy"], r["title"]))
            return {"chats": rows[:30]}

        if op == "read":
            target = str(req.get("chat") or "").strip()
            if not target or target not in self.chats.ids():
                return {"error": f"no chat {target!r}"}
            if not self._can_manage_chat(chat, target):
                return {"error": f"cannot read chat {target!r} outside your scope"}
            meta = self.chats.meta(target)
            limit = max(1, min(int(req.get("limit") or 10), 40))
            msgs = []
            for rec in reversed(self.chats.read(target)):
                ev = rec.get("event")
                if ev in ("user", "reply", "error", "artifact", "interrupted"):
                    item = {"seq": rec.get("seq"), "event": ev, "time": rec.get("time")}
                    if ev in ("user", "reply"):
                        item["text"] = str(rec.get("text") or "")[:1200]
                        if ev == "user":
                            item["from_owner"] = bool(rec.get("from_owner"))
                    elif ev == "error":
                        item["error"] = str(rec.get("error") or "")[:500]
                    elif ev == "artifact":
                        item["title"] = rec.get("title") or rec.get("name")
                    elif ev == "interrupted":
                        item["reason"] = rec.get("reason")
                    msgs.append(item)
                    if len(msgs) >= limit:
                        break
            msgs.reverse()
            copy_info = meta.get("copy") or {}
            out = {
                "chat": target,
                "title": meta.get("title") or target,
                "parent_chat": meta.get("parent_chat") or None,
                "place": meta.get("place"),
                "isolation": meta.get("isolation"),
                **({"branch": copy_info["branch"]} if copy_info.get("branch") else {}),
                "busy": self._is_chat_active(target),
                "waiting": meta.get("waiting"),
                "owner_joined": bool(meta.get("owner_joined")),
                "archived": bool(meta.get("archived")),
                "messages": msgs,
            }
            if meta.get("isolation") == "worktree":
                try:
                    out["worktree"] = places_module.worktree_status(meta)
                except Exception:
                    pass
            return out

        if op == "stop":
            target = str(req.get("chat") or "").strip()
            if not target or target not in self.chats.ids():
                return {"error": f"no chat {target!r}"}
            if target == chat or target == MAIN or not self._can_manage_chat(chat, target):
                return {"error": f"cannot stop chat {target!r}"}
            stopped = self.stop(target)
            return {"ok": True, "chat": target, **stopped}

        if op == "archive":
            target = str(req.get("chat") or "").strip()
            if not target or target not in self.chats.ids():
                return {"error": f"no chat {target!r}"}
            if target == chat or target == MAIN or not self._can_manage_chat(chat, target):
                return {"error": f"cannot archive chat {target!r}"}
            meta = self.chats.meta(target)
            if meta.get("kind") != "new" or meta.get("created_by") != "agent":
                return {"error": "only agent-created windows can be archived via life__chat"}
            if meta.get("owner_joined"):
                return {"error": "owner has joined this window; refusing to auto-archive it"}
            if not self._settle_review_only_for_archive(target):
                return {"error": "window is currently running; call op='stop' before archiving"}
            self.chats.archive(target, True)
            self._clear_pending_review(target)
            self.chats.notify()
            return {"ok": True, "chat": target, "archived": True}

        if op == "send":
            target = str(req.get("chat") or "").strip()
            prompt = str(req.get("prompt") or "").strip()
            if not target or target not in self.chats.ids():
                return {"error": f"no chat {target!r}"}
            if not prompt:
                return {"error": "send requires a non-empty prompt"}
            if target == chat or not self._can_manage_chat(chat, target):
                return {"error": f"cannot send delegated prompt to chat {target!r}"}
            meta = self.chats.meta(target)
            if meta.get("archived"):
                return {"error": f"chat {target!r} is archived"}
            whose = "owner" if actor_level == "owner" else "own"
            if whose == "own":
                why_blocked = self.may_wake("own")
                if why_blocked:
                    return {"error": f"cannot run autonomous delegated turn: {why_blocked}"}
                t_place = meta.get("place")
                if t_place and t_place in self.places:
                    pol = places_module.proactive(self.identity, self.places[t_place].row)
                    if pol == "off":
                        return {"error": f"place {t_place!r} proactive policy is 'off'"}
            cur_job = self.current.get(chat)
            batch_id = str(req.get("batch_id") or meta.get("batch_id") or (cur_job.id if cur_job is not None else "")).strip() or None
            bound_task_id = str(req.get("task_id") or meta.get("task_id") or "").strip() or None
            bound_auth_rev = req.get("expected_auth_rev") if req.get("expected_auth_rev") is not None else meta.get("task_auth_rev")
            if bound_task_id and not self._is_worker_chat(target):
                tb_row = self.task_board.get(bound_task_id)
                if tb_row is not None:
                    try:
                        auth_row = self.task_board.assert_authorized(bound_task_id, expected_auth_rev=bound_auth_rev)
                        pinned_rev = int(auth_row.get("auth_rev") or 1)
                        self.task_board.upsert(
                            task_id=bound_task_id,
                            state="running",
                            last_reported_at=self.clock(),
                            expected_auth_rev=pinned_rev,
                        )
                        bound_auth_rev = pinned_rev
                    except TaskAuthError as err:
                        if req.get("task_id"):
                            return err.to_dict()
                    except (OutboxTransitionError, ValueError):
                        pass
            job = Job(
                "delegated",
                target,
                text=prompt,
                from_chat=chat,
                sender=self.identity.name,
                whose=whose,
                queued=self.clock(),
                **({"batch_id": batch_id} if batch_id else {}),
            )
            send_meta_updates: dict = {
                "delegated_pending": True,
                "delegated_job_id": job.id,
                "delegated_whose": whose,
            }
            if batch_id:
                send_meta_updates["batch_id"] = batch_id
            if bound_task_id and not self._is_worker_chat(target):
                send_meta_updates["task_id"] = bound_task_id
                if bound_auth_rev is not None:
                    send_meta_updates["task_auth_rev"] = int(bound_auth_rev)
            self.chats.update(target, **send_meta_updates)
            self._submit(job)
            self.chats.notify(target)
            return {"ok": True, "chat": target, "queued": job.id}

        if op != "open":
            return {"error": f"unknown op {op!r} (expected open, send, read, list, stop, or archive)"}

        relation = str(req.get("relation") or ("worker" if req.get("worker") else "sub")).strip().lower()
        is_worker = bool(req.get("worker")) or relation == "worker"
        if is_worker:
            relation = "worker"
        if relation not in ("sub", "new", "worker"):
            return {"error": f"unknown relation {relation!r} (expected 'sub', 'new', or 'worker')"}
        title = " ".join(str(req.get("title") or "").split()).strip()
        if not title:
            return {"error": "open requires a concise non-empty title"}
        prompt = str(req.get("prompt") or "").strip()
        context_mode = str(req.get("context") or "fresh").strip().lower()
        if context_mode not in ("fresh", "fork"):
            return {"error": f"unknown context {context_mode!r} (expected 'fresh' or 'fork')"}
        if is_worker and context_mode == "fork":
            context_mode = "fresh"

        parent_chat = chat if relation in ("sub", "worker") else None
        if relation in ("sub", "worker"):
            if nesting_depth(chat, self.chats.meta) >= CHAT_SPAWN_MAX_DEPTH:
                return {
                    "error": (
                        f"sub-windows cannot spawn nested sub-windows (max_depth={CHAT_SPAWN_MAX_DEPTH}); "
                        "open an independent window with relation='new' or use an in-turn subagent"
                    )
                }

        is_autonomous = actor_level != "owner"
        if is_autonomous and prompt:
            why_blocked = self.may_wake("own")
            if why_blocked:
                return {"error": f"cannot start autonomous window right now: {why_blocked}"}

        # Enforce concurrent active window limits to prevent fork-bomb runaway.
        active_agent_total = 0
        active_for_parent = 0
        for cid in self.chats.ids():
            m = self.chats.meta(cid)
            if m.get("archived") or m.get("created_by") != "agent":
                continue
            if self._is_chat_active(cid):
                active_agent_total += 1
                if parent_chat and m.get("parent_chat") == parent_chat:
                    active_for_parent += 1
        max_total = CHAT_SPAWN_MAX_AUTONOMOUS_ACTIVE if is_autonomous else CHAT_SPAWN_MAX_AGENT_ACTIVE
        if active_agent_total >= max_total:
            return {"error": f"active agent window limit reached ({active_agent_total}/{max_total}); wait for or stop existing windows first"}
        if parent_chat and active_for_parent >= CHAT_SPAWN_MAX_CONCURRENT_CHILDREN:
            return {"error": f"concurrent sub-window limit for this chat reached ({active_for_parent}/{CHAT_SPAWN_MAX_CONCURRENT_CHILDREN})"}

        # Resolve target place (sub-windows and workers inherit current chat's place by default).
        raw_place = str(req.get("place") or "").strip()
        target_place = None
        if raw_place:
            resolved_pid = self._resolve_place_id(raw_place)
            if not resolved_pid or resolved_pid not in self.places:
                known = sorted(self.places)
                return {"error": f"unknown connected place {raw_place!r}; connected: {', '.join(known) or 'none'}"}
            target_place = resolved_pid
        elif relation in ("sub", "worker"):
            target_place = self.chats.meta(chat).get("place")

        # Monotonic capability ceiling & taint inheritance (Cap(child) <= Cap(spawning_turn)).
        parent_ceiling = self._turn_capability_ceiling(chat)
        req_mode = str(req.get("mode") or "").strip().lower() or None
        try:
            child_ceiling = derive_child_ceiling(
                parent_ceiling,
                mode=req_mode,
                authority=req.get("authority"),
                trust=req.get("trust"),
                tainted=req.get("tainted") if "tainted" in req else None,
                worker=is_worker,
            )
        except WorkerEscalationError as err:
            return err.to_dict()
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        mode = child_ceiling.mode

        # Autonomous place policy gate.
        if is_autonomous and target_place:
            place_obj = self.places.get(target_place)
            policy = places_module.proactive(self.identity, place_obj.row) if place_obj else "off"
            if policy == "off":
                return {"error": f"place {target_place!r} proactive policy is 'off'"}
            if policy == "learn":
                if req_mode and req_mode != "plan":
                    return {"error": f"place {target_place!r} proactive policy is 'learn' (read-only); only mode='plan' is allowed autonomously"}
                mode = "plan"
                child_ceiling = derive_child_ceiling(
                    parent_ceiling,
                    mode="plan",
                    authority=child_ceiling.authority,
                    trust=child_ceiling.trust,
                    tainted=child_ceiling.tainted,
                    worker=is_worker,
                )

        raw_iso = str(req.get("isolation") or "auto").strip().lower()
        if raw_iso == "read_only":
            mode = "plan"
            child_ceiling = derive_child_ceiling(
                parent_ceiling,
                mode="plan",
                authority=child_ceiling.authority,
                trust=child_ceiling.trust,
                tainted=child_ceiling.tainted,
                worker=is_worker,
            )
            chosen_iso, iso_err = self._choose_spawn_isolation(
                chat,
                target_place,
                "folder",
                mode="plan",
                is_autonomous=is_autonomous,
            )
            worker_iso = "read_only"
        else:
            chosen_iso, iso_err = self._choose_spawn_isolation(
                chat,
                target_place,
                raw_iso,
                mode=mode,
                is_autonomous=(is_autonomous or is_worker),
            )
            worker_iso = chosen_iso or ("read_only" if mode == "plan" else "ephemeral")
        if iso_err:
            return {"error": iso_err}

        default_notify = "note" if is_worker else ("on_all_done" if relation == "sub" else "none")
        notify_parent = str(req.get("notify_parent") or default_notify).strip().lower()
        if notify_parent not in ("on_all_done", "on_done", "note", "none"):
            return {"error": f"unknown notify_parent {notify_parent!r} (expected on_all_done, on_done, note, or none)"}
        if relation == "new" and notify_parent in ("on_done", "on_all_done"):
            notify_parent = "none"

        cur_job = self.current.get(chat)
        batch_id = str(req.get("batch_id") or (cur_job.id if (relation in ("sub", "worker") and cur_job is not None) else "")).strip() or None

        worker_rec: dict | None = None
        bound_task_id: str | None = None
        bound_task_auth_rev: int | None = None
        if is_worker:
            try:
                worker_rec = self.worker_registry.register(
                    parent_chat=chat,
                    parent_ceiling=parent_ceiling,
                    title=title,
                    mode=child_ceiling.mode,
                    authority=child_ceiling.authority,
                    trust=child_ceiling.trust,
                    tainted=child_ceiling.tainted,
                    max_calls=req.get("max_calls"),
                    max_seconds=req.get("max_seconds"),
                    isolation=worker_iso,
                    place=target_place,
                    task_id=req.get("task_id"),
                    expected_auth_rev=req.get("expected_auth_rev"),
                )
            except (TaskAuthError, WorkerEscalationError, WorkerPolicyError) as err:
                return err.to_dict()
            except ValueError as exc:
                return {"ok": False, "error": str(exc)}
        else:
            raw_tid = str(req.get("task_id") or "").strip()
            if raw_tid:
                tb_row = self.task_board.get(raw_tid)
                if tb_row is not None:
                    try:
                        auth_row = self.task_board.assert_authorized(
                            raw_tid,
                            expected_auth_rev=req.get("expected_auth_rev"),
                        )
                    except TaskAuthError as err:
                        return err.to_dict()
                    except ValueError as exc:
                        return {"ok": False, "error": str(exc)}
                    bound_task_id = raw_tid
                    bound_task_auth_rev = int(auth_row.get("auth_rev") or 1)
                else:
                    bound_task_id = raw_tid
                    if req.get("expected_auth_rev") is not None:
                        bound_task_auth_rev = int(req["expected_auth_rev"])

        new_id = self.chats.new(
            title,
            title_source="auto",
            parent_chat=parent_chat,
            spawned_from=chat,
            created_by="agent",
            spawn_mode=context_mode,
            notify_parent=notify_parent,
            batch_id=batch_id,
        )
        try:
            meta_updates: dict = {
                "mode": mode,
                "capability_ceiling": child_ceiling.to_dict(),
                "tainted": bool(child_ceiling.tainted),
            }
            if is_worker and worker_rec is not None:
                meta_updates["worker"] = True
                meta_updates["worker_id"] = worker_rec["worker_id"]
                meta_updates["worker_limits"] = dict(worker_rec["limits"])
                if worker_rec.get("task_id"):
                    meta_updates["worker_task_id"] = worker_rec["task_id"]
                if worker_rec.get("expected_auth_rev") is not None:
                    meta_updates["worker_auth_rev"] = worker_rec["expected_auth_rev"]
            elif bound_task_id:
                meta_updates["task_id"] = bound_task_id
                if bound_task_auth_rev is not None:
                    meta_updates["task_auth_rev"] = bound_task_auth_rev
            self.chats.update(new_id, **meta_updates)
            if req.get("model") or req.get("effort"):
                self.chat_change(
                    new_id,
                    "model",
                    model=req.get("model"),
                    effort=req.get("effort"),
                    emit_event=False,
                )
            worker_ws_path: str | None = None
            if target_place:
                self.work_in(
                    new_id,
                    target_place,
                    chosen_iso,
                    base_branch=str(req.get("base_branch") or "").strip() or None,
                )
            elif is_worker and worker_rec is not None:
                ephemeral_dir = self.identity.directory / "workspace" / "workers" / worker_rec["worker_id"]
                ephemeral_dir.mkdir(parents=True, exist_ok=True)
                worker_ws_path = str(ephemeral_dir)
                self.chats.update(new_id, worker_workspace=worker_ws_path)
            if context_mode == "fork":
                self.chats.seed_fork_context(chat, new_id)
            self.chats.update(new_id, workspace_locked=True)
        except Exception as exc:
            try:
                self.chats.delete(new_id)
            except Exception:
                pass
            return {"error": str(exc)}

        new_meta = self.chats.meta(new_id)
        branch = (new_meta.get("copy") or {}).get("branch")
        copy_folder = (new_meta.get("copy") or {}).get("folder")
        if is_worker and worker_rec is not None:
            ws_bound = copy_folder or new_meta.get("worker_workspace")
            worker_rec = self.worker_registry.bind_chat(
                worker_rec["worker_id"],
                chat_id=new_id,
                workspace_path=ws_bound,
                branch=branch,
            )
        self.chats.record(
            chat,
            "child_chat",
            quiet=True,
            state="opened",
            child=new_id,
            title=new_meta.get("title") or title,
            relation=relation,
            place=target_place,
            isolation=new_meta.get("isolation") or (worker_iso if is_worker else None),
            **({"worker_id": worker_rec["worker_id"]} if worker_rec else {}),
            **({"branch": branch} if branch else {}),
            **({"batch_id": batch_id} if batch_id else {}),
            **({"prompt": prompt[:240]} if prompt else {}),
        )
        if prompt:
            whose = "owner" if (actor_level == "owner" and not is_worker) else "own"
            if bound_task_id and not is_worker:
                tb_row = self.task_board.get(bound_task_id)
                if tb_row is not None:
                    try:
                        self.task_board.upsert(
                            task_id=bound_task_id,
                            state="running",
                            last_reported_at=self.clock(),
                            expected_auth_rev=bound_task_auth_rev,
                        )
                    except (TaskAuthError, OutboxTransitionError, ValueError):
                        pass
            job = Job(
                "delegated",
                new_id,
                text=prompt,
                from_chat=chat,
                sender=self.identity.name,
                whose=whose,
                queued=self.clock(),
                **({"tainted": True} if child_ceiling.tainted else {}),
                **({"worker_id": worker_rec["worker_id"]} if worker_rec else {}),
                **({"batch_id": batch_id} if batch_id else {}),
            )
            self.chats.update(
                new_id,
                delegated_pending=True,
                delegated_job_id=job.id,
                delegated_whose=whose,
            )
            self._submit(job)
        self.chats.notify()
        out = {
            "ok": True,
            "chat": new_id,
            "title": new_meta.get("title") or title,
            "relation": relation,
            "parent_chat": parent_chat,
            "place": target_place,
            "isolation": new_meta.get("isolation") or (worker_iso if is_worker else None),
            **({"branch": branch} if branch else {}),
            "mode": mode,
            "ceiling": child_ceiling.to_dict(),
            "tainted": bool(child_ceiling.tainted),
            "context": context_mode,
            "started": bool(prompt),
            "notify_parent": notify_parent,
            **({"batch_id": batch_id} if batch_id else {}),
            **({"task_id": bound_task_id} if bound_task_id else {}),
            **({"expected_auth_rev": bound_task_auth_rev} if (bound_task_id and bound_task_auth_rev is not None) else {}),
        }
        if is_worker and worker_rec is not None:
            out["worker"] = True
            out["worker_id"] = worker_rec["worker_id"]
            out["limits"] = dict(worker_rec["limits"])
            out["workspace_path"] = worker_rec.get("workspace_path")
            if worker_rec.get("task_id"):
                out["task_id"] = worker_rec["task_id"]
                out["expected_auth_rev"] = worker_rec.get("expected_auth_rev")
        return out

    def _on_delegated_finished(self, chat: str, job: Job, *, had_error: bool) -> None:
        """Notify a sub-window's parent chat when an agent-delegated turn (or its post-restart
        resumption) finishes, and sync bounded result_summary back to any bound TaskBoard task."""
        meta = self.chats.meta(chat)
        delegation_id = str(meta.get("delegated_job_id") or getattr(job, "id", None) or "").strip()
        if delegation_id and meta.get("delegated_notified_job_id") == delegation_id:
            return
        parent = meta.get("parent_chat")
        notify = meta.get("notify_parent") or "none"
        res = job.result if isinstance(job.result, dict) else {}
        if had_error:
            status = "failed"
            raw_output = str(res.get("error") or "failed").strip()
            summary = raw_output[:500]
        elif res.get("interrupted"):
            status = "interrupted"
            raw_output = f"interrupted: {res.get('interrupted')}"
            summary = raw_output[:500]
        else:
            status = "done"
            raw_output = str(res.get("answer") or "").strip()
            if not raw_output:
                try:
                    for rec in reversed(self.chats.read(chat)[-12:]):
                        if rec.get("event") in ("assistant", "message") and rec.get("text"):
                            raw_output = str(rec["text"]).strip()
                            break
                except Exception:
                    pass
            summary = raw_output[:800]
        title = meta.get("title") or chat
        self.chats.update(
            chat,
            delegated_pending=False,
            delegated_completed_unnotified=False,
            **({"delegated_notified_job_id": delegation_id} if delegation_id else {}),
        )
        if self._is_worker_chat(chat):
            wid = str(meta.get("worker_id") or "").strip()
            if wid:
                try:
                    receipt = self.worker_registry.record_receipt(
                        wid,
                        exit_status="completed" if status == "done" else status,
                        raw_output=raw_output,
                        summary=(
                            f"Worker '{title}' finished ({'completed' if status == 'done' else status}); "
                            "inspect raw_evidence_ref in private space."
                        ),
                    )
                except TaskAuthError as err:
                    self.chats.record(
                        chat,
                        "outcome",
                        verb="worker_receipt",
                        end="rejected",
                        reason=err.reason,
                        worker_id=wid,
                    )
                    return
                except Exception:
                    return
                if (
                    parent
                    and parent in self.chats.ids()
                    and notify != "none"
                    and self._is_verified_private_owner_audience(parent)
                ):
                    branch = (meta.get("copy") or {}).get("branch")
                    batch_id = job.data.get("batch_id") or meta.get("batch_id")
                    self.chats.record(
                        parent,
                        "child_chat",
                        quiet=True,
                        state=status,
                        child=chat,
                        title=title,
                        relation="worker",
                        kind="worker_receipt",
                        verified=False,
                        tainted=bool(receipt.get("tainted")),
                        worker_id=wid,
                        receipt_id=receipt["receipt_id"],
                        raw_evidence_ref=receipt["raw_evidence_ref"],
                        place=meta.get("place"),
                        isolation=meta.get("isolation"),
                        **({"branch": branch} if branch else {}),
                        **({"batch_id": batch_id} if batch_id else {}),
                        summary=receipt["summary"],
                    )
            return
        bound_task_id = str(meta.get("task_id") or "").strip()
        if bound_task_id:
            tb_row = self.task_board.get(bound_task_id)
            if tb_row is not None:
                tb_state = "completed" if status == "done" else ("failed" if status == "failed" else "blocked")
                bounded_summary = _clean_board_text(summary or f"{title}: {status}", 240)
                pinned_rev = meta.get("task_auth_rev")
                try:
                    self.task_board.upsert(
                        task_id=bound_task_id,
                        state=tb_state,
                        result_summary=bounded_summary,
                        last_progress=bounded_summary,
                        last_reported_at=self.clock(),
                        exit_code=0 if status == "done" else 1,
                        expected_auth_rev=int(pinned_rev) if pinned_rev is not None else None,
                    )
                except (TaskAuthError, OutboxTransitionError, ValueError):
                    pass
        child_place = meta.get("place")
        exp_place = f"project:{child_place}" if child_place else "main"
        exp_text = f"Sub-window '{title}' ({status}): {summary}" if summary else f"Sub-window '{title}' ({status})"
        try:
            already_recorded = False
            if status == "done" and summary:
                now_ts = float(self.clock())
                probe = " ".join(summary.split())[:60]
                for prev in reversed(self.experience.entries()[-8:]):
                    if (
                        prev.get("chat") == chat
                        and prev.get("speaker_role") == "self"
                        and probe
                        and (probe in str(prev.get("text") or "") or probe in str(prev.get("outcome") or ""))
                        and abs(now_ts - float(prev.get("time") or 0.0)) <= 15.0
                    ):
                        already_recorded = True
                        break
            if not already_recorded:
                self.experience.record_self_action(
                    chat=chat,
                    place=exp_place,
                    trust="private_owner",
                    origin="deliberate",
                    trigger=f"sub_window({title})",
                    trigger_initiator="own",
                    trigger_channel_trust="private_owner",
                    status="completed" if status == "done" else "failed",
                    outcome=exp_text,
                )
        except Exception:
            pass
        if not parent or parent not in self.chats.ids() or notify == "none":
            return
        branch = (meta.get("copy") or {}).get("branch")
        batch_id = job.data.get("batch_id") or meta.get("batch_id")
        self.chats.record(
            parent,
            "child_chat",
            quiet=(notify in ("on_done", "on_all_done") and status == "done"),
            state=status,
            child=chat,
            title=title,
            relation="sub",
            place=meta.get("place"),
            isolation=meta.get("isolation"),
            **({"branch": branch} if branch else {}),
            **({"batch_id": batch_id} if batch_id else {}),
            **({"summary": summary} if summary else {}),
        )
        if notify == "note":
            return
        if notify == "on_all_done" and status == "done" and batch_id:
            # Wait if any sibling sub-window in the same batch is still running or queued.
            for sib in self.chats.ids():
                if sib == chat:
                    continue
                smeta = self.chats.meta(sib)
                if smeta.get("archived") or smeta.get("parent_chat") != parent:
                    continue
                if smeta.get("batch_id") != batch_id:
                    continue
                if self._is_chat_active(sib):
                    return
        batch_results = []
        if batch_id and notify == "on_all_done":
            seen_children = set()
            for rec in reversed(self.chats.read(parent)[-60:]):
                if rec.get("event") == "child_chat" and rec.get("batch_id") == batch_id and rec.get("state") in ("done", "failed", "interrupted"):
                    cid = rec.get("child")
                    if cid and cid not in seen_children:
                        seen_children.add(cid)
                        batch_results.append({
                            "chat": cid,
                            "title": rec.get("title") or cid,
                            "status": rec.get("state"),
                            "summary": rec.get("summary") or "",
                            **({"branch": rec["branch"]} if rec.get("branch") else {}),
                        })
            batch_results.reverse()
        ev = {
            "kind": "chat.child_done",
            "scope": "internal",
            "chat": parent,
            "time": self.clock(),
            "data": {
                "child": chat,
                "title": title,
                "status": status,
                "summary": summary,
                **({"branch": branch} if branch else {}),
                **({"batch_id": batch_id} if batch_id else {}),
                **({"batch_results": batch_results} if len(batch_results) > 1 else {}),
            },
        }
        whose = job.data.get("whose") or meta.get("delegated_whose") or "own"
        self.wake(parent, f"sub-window finished: {title}", whose=whose, trigger_events=[ev])

    def notes(self, chat, *, job_kind="owner", native_agent=False) -> str:
        """Assemble turn-level working context strictly by ticking the Behavior Tree's
        `context_assembly` subtree (Plane ②). Zero imperative context-slicing policy lives here."""
        current_job = self.current.get(chat)
        resume_events = (
            list(current_job.data.get("resume_events") or ())
            + list(current_job.data.get("trigger_events") or ())
            if current_job is not None
            else []
        )
        is_restart_resume = bool(
            job_kind == "wake"
            and current_job is not None
            and "resumed_after_restart" in (current_job.data.get("why") or ())
            and not any(is_self_update_restart_event(ev) for ev in resume_events)
        )
        effective_kind = "owner" if is_restart_resume else job_kind
        entry_verb = "wake" if effective_kind == "wake" else "respond"
        assembled = self.assemble_context(
            chat,
            {"name": entry_verb, "verb": entry_verb, "job_kind": effective_kind},
            native_agent=native_agent,
            job_kind=effective_kind,
            record_use=True,
        )
        sess = self.sessions.get(chat)
        if sess is not None and hasattr(sess, "_turn_injected_nodes"):
            sess._turn_injected_nodes.update(assembled.get("nodes") or ())
        lines: list[str] = list(assembled.get("provider_blocks") or ())
        if assembled.get("rendered"):
            lines.append(assembled["rendered"])
        if self._commons_room_of(chat) is not None:
            intro = self._local_commons_reflex_introspection(
                chat,
                assembled_nodes=assembled.get("nodes") or (),
                current_job=current_job,
            )
            if intro:
                lines.append(intro)
        if not self._is_shared_chat(chat):
            for name, hook in list(self.hooks.items()):
                if name.startswith("notes:"):
                    params = inspect.signature(hook).parameters
                    text = hook(chat, native_agent=native_agent) if "native_agent" in params else hook(chat)
                    if text:
                        lines.append(text)
        return "\n\n".join(lines)

    def _tasks_in(self, chat, place):
        found = self.places.get(place)
        if found is None:
            raise ValueError(f"no place {place!r}; the places are {', '.join(self.places) or 'none'}")
        tasks = self.tasks_factory(found.row)
        eff_model, eff_effort, eff_options = self._resolve_chat_model_settings(chat)
        if hasattr(tasks, "model"):
            tasks.model = eff_model
        if hasattr(tasks, "effort"):
            tasks.effort = eff_effort
        if hasattr(tasks, "model_options"):
            tasks.model_options = eff_options or None
        if hasattr(tasks, "full_access"):
            tasks.full_access = (self._chat_mode(chat) == "full" and self.levels.get(chat, "owner") == "owner")
        if hasattr(tasks, "approval"):
            tasks.guard, tasks.approval = self.task_guard(chat, found.row)
            tasks.on_event = self.task_rows(chat)
        return tasks

    def _resolve_readable_file(self, chat: str, raw_path: str, *, verb: str, max_bytes: int) -> Path:
        """Resolve a local path strictly inside a readable Space for `chat` (enforcing L4
        `SpaceTable + safety.evaluate_policy` and size limits; rejects unconnected paths and
        escaping symlinks)."""
        raw = str(raw_path or "").strip()
        if not raw or "\x00" in raw:
            raise ValueError(f"{verb} requires a valid file path")
        base_dir: Path | None = None
        row = self._chat_place_row(chat)
        if row and row.get("folder"):
            base_dir = Path(row["folder"])
        else:
            try:
                base_dir = self.identity.workspace_dir(create=False)
            except (OSError, ValueError):
                base_dir = None
        candidate = Path(raw).expanduser()
        if not candidate.is_absolute():
            if base_dir is None:
                raise ValueError(f"{verb}: relative path requires a bound folder or workspace")
            candidate = base_dir / candidate
        try:
            resolved = candidate.resolve(strict=True)
        except OSError as exc:
            raise ValueError(f"{verb}: file not found: {raw}") from exc
        if not resolved.is_file():
            raise ValueError(f"{verb}: path is not a regular file: {raw}")
        chat_root = self.chats.folder(chat).resolve()
        in_chat_folder = resolved == chat_root or chat_root in resolved.parents
        if not in_chat_folder:
            table = self._space_table(chat, row=row)
            space = table.resolve_path(resolved, base_dir=base_dir)
            if space.kind == "unconnected":
                raise ValueError(f"{verb}: path is outside readable spaces for this chat")
            verdict, why = self._check_space(chat, space, verb, effect="read", obj=str(resolved))
            if verdict != "allow":
                raise ValueError(f"{verb}: read blocked by safety policy ({why or verdict})")
        size = resolved.stat().st_size
        if size <= 0:
            raise ValueError(f"{verb}: file is empty")
        if size > max_bytes:
            raise ValueError(f"{verb}: file exceeds maximum size of {max_bytes} bytes")
        return resolved

    def task_board_action(self, chat: str, request: dict | None) -> dict:
        """Manage the identity's unified Live Task Board (`tasks.json`) & Outbox with L4 gating."""
        req = dict(request) if isinstance(request, dict) else {}
        op = str(req.get("op") or "list").strip().lower()
        denied_maint = self._deny_if_maintenance(chat, "task", op=op)
        if denied_maint is not None:
            return denied_maint
        is_verified_private = (
            self._is_verified_private_owner_audience(chat)
            and self.levels.get(chat, "owner") != "other"
        )
        _, trust = self._experience_place_and_trust(chat)
        room = self._commons_room_of(chat)
        if op == "list":
            tasks = self.task_board.project(
                trust="private_owner" if is_verified_private else trust,
                room=room,
            )
            return {"ok": True, "tasks": tasks}
        if not is_verified_private:
            denied = self._deny_if_worker(chat, "task")
            if denied is not None:
                return denied
            return {"error": "task board mutations are denied outside authorized private owner contexts"}
        if op == "outbox":
            return {"ok": True, "steps": self.task_board.outbox.list_steps(req.get("task_id"))}
        if op == "revoke":
            tid = str(req.get("task_id") or "").strip()
            if not tid:
                return {"error": "task_id is required for revoke"}
            try:
                rec = self.task_board.revoke(
                    tid,
                    reason=str(req.get("reason") or ""),
                    cancel=bool(req.get("cancel", True)),
                )
            except ValueError as exc:
                return {"error": str(exc)}
            return {"ok": True, "task": rec}
        if op == "bump_auth":
            tid = str(req.get("task_id") or "").strip()
            if not tid:
                return {"error": "task_id is required for bump_auth"}
            try:
                rec = self.task_board.bump_auth(tid, reason=str(req.get("reason") or ""))
            except ValueError as exc:
                return {"error": str(exc)}
            return {"ok": True, "task": rec}
        if op == "resolve_unverified":
            if self.levels.get(chat, "owner") != "owner":
                return {"error": "only owner authority can verify and resolve outcome_unverified steps"}
            tid = str(req.get("task_id") or "").strip()
            step_seq = req.get("step_seq")
            outcome = str(req.get("outcome") or "").strip().lower()
            if not tid or step_seq is None or not outcome:
                return {"error": "resolve_unverified requires task_id, step_seq, and outcome ('committed'|'failed')"}
            try:
                step = self.task_board.outbox.resolve_unverified(
                    tid,
                    int(step_seq),
                    outcome=outcome,
                    verified_by="owner",
                    note=str(req.get("reason") or req.get("note") or ""),
                )
            except OutboxTransitionError as err:
                return err.to_dict()
            except ValueError as exc:
                return {"error": str(exc)}
            return {"ok": True, "step": step}
        if op == "remove":
            tid = str(req.get("task_id") or "").strip()
            if not tid:
                return {"error": "task_id is required for remove"}
            try:
                removed = self.task_board.remove(tid, expected_version=req.get("expected_version"))
            except TaskStaleError as err:
                return err.to_dict()
            except ValueError as exc:
                return {"error": str(exc)}
            return {"ok": True, "removed": removed, "task_id": tid}
        if op == "update":
            tid = str(req.get("task_id") or "").strip()
            if not tid:
                return {"error": "task_id is required for update"}
            if self.task_board.get(tid) is None:
                return {"error": f"task not found: {tid!r}"}
        elif op not in ("upsert", "add"):
            return {
                "error": (
                    f"unknown task op {op!r}; expected list, upsert, update, "
                    "revoke, bump_auth, remove, resolve_unverified, or outbox"
                )
            }
        if "auth_rev" in req and req.get("auth_rev") is not None:
            return {"error": "auth_rev cannot be set directly; use op='revoke' or op='bump_auth'"}
        meta = self.chats.meta(chat)
        try:
            rec = self.task_board.upsert(
                task_id=req.get("task_id"),
                task_name=req.get("task_name"),
                audience=req.get("audience"),
                state=req.get("state"),
                expected_version=req.get("expected_version"),
                expected_auth_rev=req.get("expected_auth_rev"),
                outline=req.get("outline"),
                last_progress=req.get("last_progress"),
                result_summary=req.get("result_summary"),
                heartbeat_stale_seconds=req.get("heartbeat_stale_seconds"),
                exit_code=req.get("exit_code"),
                raw_evidence_ref=req.get("raw_evidence_ref"),
                origin_chat=chat,
                origin_place=meta.get("place"),
                place=req.get("place"),
            )
        except (TaskStaleError, TaskAuthError, OutboxTransitionError) as err:
            return err.to_dict()
        except ValueError as exc:
            return {"error": str(exc)}
        return {"ok": True, "task": rec}

    def inspect_evidence(self, chat: str, request: dict | None) -> dict:
        """L4-gated raw evidence inspection (`ref_id` or `task_id`) for authorized private/project
        contexts ONLY; unconditionally fail-closed in shared rooms or untrusted contexts."""
        if not (
            self._is_verified_private_owner_audience(chat)
            and self.levels.get(chat, "owner") != "other"
        ):
            return {"error": "inspect_evidence is denied outside authorized private owner contexts"}
        req = dict(request) if isinstance(request, dict) else {}
        ref_id = str(req.get("ref_id") or "").strip()
        if not ref_id:
            return {"error": "inspect_evidence requires ref_id"}
        try:
            max_chars = max(256, min(int(req.get("max_chars") or 8000), 65536))
        except (TypeError, ValueError):
            max_chars = 8000

        task_row = self.task_board.get(ref_id)
        if task_row is not None:
            raw_ref = str(task_row.get("raw_evidence_ref") or "").strip()
            if not raw_ref:
                return {"error": f"task {ref_id!r} has no raw_evidence_ref"}
        else:
            raw_ref = ref_id

        if raw_ref.startswith("memory:"):
            from harness_agent.memory.state import read_sealed_payload

            mkey = raw_ref.split(":", 1)[1].strip()
            if not mkey:
                return {"error": "inspect_evidence memory ref requires a key"}
            entry = self.identity.memory_entry(mkey)
            if entry is None:
                return {"error": f"memory entry not found: {mkey!r}"}
            sealed = read_sealed_payload(entry, trust="private_owner")
            content = sealed if sealed is not None else str(entry.get("text") or "")
            return {
                "ok": True,
                "kind": "memory",
                "ref_id": raw_ref,
                "key": mkey,
                "outline": str(entry.get("outline") or ""),
                "content": content[:max_chars],
                "truncated": len(content) > max_chars,
            }

        if raw_ref.startswith("worker_evidence:") or raw_ref.startswith("worker_receipt:") or raw_ref.startswith("wrc-"):
            try:
                return self.worker_registry.read_raw_evidence(
                    raw_ref,
                    trust="private_owner",
                    max_chars=max_chars,
                )
            except (WorkerPolicyError, ValueError) as exc:
                return {"error": str(exc)}

        if raw_ref.startswith(("experience:", "#handoff-", "#act-")):
            ekey = raw_ref.split(":", 1)[1].strip() if raw_ref.startswith("experience:") else raw_ref
            ekey_candidates = {ekey, ekey.lstrip("#"), f"#{ekey.lstrip('#')}"}
            for row in reversed(self.experience.entries()):
                if str(row.get("action_id") or "") in ekey_candidates or str(row.get("seq") or "") == ekey:
                    return {"ok": True, "kind": "experience", "ref_id": raw_ref, "entry": row}
            if hasattr(self.experience, "archived_entries"):
                for row in reversed(self.experience.archived_entries()):
                    if str(row.get("action_id") or "") in ekey_candidates or str(row.get("seq") or "") == ekey:
                        return {"ok": True, "kind": "experience", "ref_id": raw_ref, "entry": row, "archived": True}
            return {"error": f"experience entry not found: {ekey!r}"}

        try:
            resolved = self._resolve_readable_file(
                chat,
                raw_ref,
                verb="inspect_evidence",
                max_bytes=max(65536, max_chars * 4),
            )
            content = resolved.read_text(encoding="utf-8", errors="replace")
        except (ValueError, OSError) as exc:
            return {"error": str(exc)}
        return {
            "ok": True,
            "kind": "file",
            "ref_id": raw_ref,
            "path": str(resolved),
            "content": content[:max_chars],
            "truncated": len(content) > max_chars,
        }

    def write_artifact(self, chat, request) -> dict:
        """Write a local Markdown doc, interactive HTML widget, safe static image
        (`.png`/`.jpg`/`.webp`/`.svg`), or inline video (`.mp4`/`.webm`/`.ogv`/`.mov`)
        artifact inside this chat's artifacts/ folder and record an artifact event in the chat timeline."""
        import hashlib
        import os
        from harness.sdk import artifacts, atomic_write

        denied = self._deny_if_worker(chat, "write_artifact") or self._deny_if_maintenance(chat, "write_artifact")
        if denied is not None:
            return denied
        raw_path = str(request.get("path") or "").strip()
        content = request.get("content")
        text_for_title = ""
        if raw_path:
            hint_name = str(request.get("name") or raw_path).strip()
            hint_ext = Path(hint_name).suffix.lower()
            max_bytes = artifacts.CHAT_VIDEO_MAX_BYTES if hint_ext in artifacts.CHAT_VIDEO_ARTIFACT_TYPES else artifacts.CHAT_IMAGE_MAX_BYTES
            src = self._resolve_readable_file(chat, raw_path, verb="write_artifact", max_bytes=max_bytes)
            safe, mime = artifacts.normalize_chat_artifact_name(request.get("name") or src.name)
            raw_bytes = src.read_bytes()
            if artifacts.is_image_artifact_mime(mime):
                artifacts.validate_image_artifact_bytes(raw_bytes, mime)
            elif artifacts.is_video_artifact_mime(mime):
                artifacts.validate_video_artifact_bytes(raw_bytes, mime)
            else:
                if len(raw_bytes) > artifacts.CHAT_ARTIFACT_MAX_BYTES:
                    raise ValueError(f"artifact content exceeds maximum size of {artifacts.CHAT_ARTIFACT_MAX_BYTES} bytes")
                text_for_title = raw_bytes.decode("utf-8", errors="replace")
                if not text_for_title.strip():
                    raise ValueError("write_artifact requires non-empty content")
            encoded = raw_bytes
        else:
            if not isinstance(content, str) or not content.strip():
                raise ValueError("write_artifact requires non-empty content or a readable local path")
            safe, mime = artifacts.normalize_chat_artifact_name(request.get("name"))
            if artifacts.is_video_artifact_mime(mime):
                raise ValueError("video artifacts must be published from a readable local file via `path`")
            encoded = content.encode("utf-8")
            if artifacts.is_image_artifact_mime(mime):
                artifacts.validate_image_artifact_bytes(encoded, mime)
            else:
                if len(encoded) > artifacts.CHAT_ARTIFACT_MAX_BYTES:
                    raise ValueError(f"artifact content exceeds maximum size of {artifacts.CHAT_ARTIFACT_MAX_BYTES} bytes")
                text_for_title = content

        size = len(encoded)
        display = artifacts.default_chat_artifact_display(mime, request.get("display"))
        target = self.chats.folder(chat) / "artifacts" / safe
        is_binary_media = artifacts.is_video_artifact_mime(mime) or (artifacts.is_image_artifact_mime(mime) and mime != "image/svg+xml")
        if is_binary_media:
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_name(f".{target.name}.{os.getpid()}.tmp")
            tmp.write_bytes(encoded)
            os.replace(tmp, target)
        else:
            atomic_write(target, encoded.decode("utf-8"))
        title = str(request.get("title") or "").strip()[:120]
        if not title:
            title = artifacts.extract_chat_artifact_title(text_for_title, mime, safe)
        summary = str(request.get("summary") or "").strip()[:400]
        req_approval = bool(request.get("request_approval"))
        rev = hashlib.sha256(encoded).hexdigest()[:12]
        self.chats.record(chat, "artifact", name=safe, title=title, summary=summary,
                          mime=mime, display=display, rev=rev,
                          path=str(target), size=size, request_approval=req_approval)
        return {"ok": True, "name": safe, "title": title, "mime": mime, "display": display,
                "rev": rev, "path": str(target), "size": size}

    def _resolve_preview_space_path(
        self,
        chat: str,
        raw_path: str,
        *,
        effect: str,
        require_dir: bool = False,
    ) -> tuple[Path, Path, str]:
        """Resolve a local file or directory path for `open_preview` strictly inside an
        authorized Space for `chat` (enforcing `SpaceTable + safety.evaluate_policy` and
        rejecting symlinks and traversal)."""
        import os

        raw = str(raw_path or "").strip()
        if not raw or "\x00" in raw:
            raise ValueError("open_preview requires a valid local path")

        row = self._chat_place_row(chat)
        bound_dir = Path(row["folder"]) if (row and row.get("folder")) else None
        try:
            ws_dir = self.identity.workspace_dir(create=False)
        except (OSError, ValueError):
            ws_dir = None
        artifacts_dir = self.chats.folder(chat) / "artifacts"

        norm = raw.replace("\\", "/")
        candidate = Path(raw).expanduser()
        is_explicit_ws = False
        is_explicit_art = False
        if not candidate.is_absolute():
            rel_norm = norm.lstrip("/")
            if rel_norm.startswith("./"):
                rel_norm = rel_norm[2:]
            if rel_norm == "workspace" or rel_norm.startswith("workspace/"):
                if ws_dir is None:
                    raise ValueError("open_preview: personal workspace is not available")
                sub = rel_norm[len("workspace/"):] if rel_norm.startswith("workspace/") else "."
                candidate = ws_dir / (sub or ".")
                is_explicit_ws = True
            elif rel_norm == "artifacts" or rel_norm.startswith("artifacts/"):
                sub = rel_norm[len("artifacts/"):] if rel_norm.startswith("artifacts/") else "."
                candidate = artifacts_dir / (sub or ".")
                is_explicit_art = True
            else:
                anchor = bound_dir or ws_dir
                if anchor is None:
                    raise ValueError("open_preview: relative path requires a bound folder or workspace")
                candidate = anchor / (rel_norm or ".")

        base_dir = bound_dir or ws_dir
        try:
            resolved = candidate.resolve(strict=True)
        except OSError as exc:
            raise ValueError(f"open_preview: path not found: {raw}") from exc

        if require_dir and not resolved.is_dir():
            raise ValueError(f"open_preview: path is not a directory: {raw}")
        if not require_dir and not (resolved.is_file() or resolved.is_dir()):
            raise ValueError(f"open_preview: path must be a regular file or directory: {raw}")

        # Determine owning authorized root and verify L4 Space policy.
        art_resolved = artifacts_dir.resolve()
        ws_resolved = ws_dir.resolve() if ws_dir is not None else None
        in_artifacts = (resolved == art_resolved or art_resolved in resolved.parents)
        if in_artifacts and effect == "read":
            auth_root = art_resolved
            canon_prefix = "artifacts"
        else:
            table = self._space_table(chat, row=row)
            space = table.resolve_path(resolved, base_dir=base_dir)
            if space.kind == "unconnected" or not space.root:
                raise ValueError("open_preview: path is outside authorized spaces for this chat")
            verdict, why = self._check_space(chat, space, "open_preview", effect=effect, obj=str(resolved))
            if verdict != "allow":
                raise ValueError(f"open_preview: {effect} blocked by safety policy ({why or verdict})")
            auth_root = Path(space.root).resolve()
            if ws_resolved is not None and auth_root == ws_resolved:
                canon_prefix = "workspace"
            else:
                canon_prefix = ""

        # Reject any symlink component between auth_root and the unresolved candidate path.
        rel_unres: Path | None = None
        for anchor in (auth_root, ws_dir, bound_dir, artifacts_dir):
            if anchor is None:
                continue
            try:
                if anchor.resolve() == auth_root:
                    rel_unres = candidate.relative_to(anchor)
                    break
            except (OSError, ValueError):
                continue
        if rel_unres is None:
            try:
                rel_unres = Path(os.path.relpath(str(candidate), str(auth_root)))
            except ValueError as exc:
                raise ValueError("open_preview: path escapes authorized space") from exc
        if any(part == ".." for part in rel_unres.parts):
            raise ValueError("open_preview: path cannot traverse outside authorized space")
        cur = auth_root
        for part in rel_unres.parts:
            if part in ("", "."):
                continue
            cur = cur / part
            if cur.is_symlink():
                raise ValueError("open_preview: symlinks are not allowed")
        if cur.resolve() != resolved:
            raise ValueError("open_preview: symlinks are not allowed")

        rel_posix = resolved.relative_to(auth_root).as_posix()
        if canon_prefix:
            canon = f"{canon_prefix}/{rel_posix}" if rel_posix != "." else canon_prefix
        elif is_explicit_art:
            canon = f"artifacts/{rel_posix}" if rel_posix != "." else "artifacts"
        elif is_explicit_ws:
            canon = f"workspace/{rel_posix}" if rel_posix != "." else "workspace"
        else:
            canon = rel_posix
        return auth_root, resolved, canon

    def open_preview(self, chat, request) -> dict:
        """Open a live URL, host-served static workspace/project directory, or host-managed
        local preview service in this chat's side-panel browser preview; or list/stop/logs
        host-managed previews."""
        from urllib.parse import urlsplit

        denied = self._deny_if_worker(chat, "open_preview") or self._deny_if_maintenance(chat, "open_preview")
        if denied is not None:
            return denied
        if self.levels.get(chat) == "other" or self._is_shared_chat(chat):
            return {"error": "open_preview is only available in private owner-scoped chats"}

        req = dict(request) if isinstance(request, dict) else {}
        op = str(req.get("op") or "open").strip().lower()

        if op in ("list", "stop", "logs"):
            if self.preview_handler is None:
                return {"error": "host-managed previews are not available in this runtime"}
            if op == "list":
                return self.preview_handler(op="list", identity=self.identity.id, chat=chat)
            pid = str(req.get("id") or "").strip()
            if not pid:
                raise ValueError(f"open_preview(op={op!r}) requires 'id'")
            if op == "stop":
                return self.preview_handler(op="stop", identity=self.identity.id, chat=chat, preview_id=pid)
            lines = int(req.get("lines") or 80)
            return self.preview_handler(op="logs", identity=self.identity.id, chat=chat, preview_id=pid, lines=lines)

        if op != "open":
            raise ValueError(f"unknown open_preview op {op!r}; expected open, list, stop, or logs")

        raw_url = str(req.get("url") or "").strip()
        raw_path = str(req.get("path") or "").strip()
        command = req.get("command")
        has_command = bool(command) if isinstance(command, (list, tuple)) else bool(str(command or "").strip())
        title = str(req.get("title") or "").strip()[:120]
        new_tab = bool(req.get("new_tab"))

        specified = sum(1 for flag in (bool(raw_url), bool(raw_path), has_command) if flag)
        if specified > 1:
            raise ValueError("open_preview accepts only one of 'url', 'path', or 'command'")

        # 1. Host-direct static directory/file preview (survives session idle restarts; no 512KB limit).
        if raw_path:
            if self.preview_handler is None:
                return {"error": "host static preview is not available in this runtime"}
            auth_root, target_path, canon_rel = self._resolve_preview_space_path(chat, raw_path, effect="read")
            mount_root = None
            canon_root = ""
            raw_root = str(req.get("root") or "").strip()
            if raw_root:
                r_auth, mount_root, canon_root = self._resolve_preview_space_path(chat, raw_root, effect="read", require_dir=True)
                if r_auth != auth_root:
                    raise ValueError("open_preview: 'root' and 'path' must belong to the same authorized space")
            res = self.preview_handler(
                op="mount",
                identity=self.identity.id,
                chat=chat,
                authorized_root=auth_root,
                target_path=target_path,
                mount_root=mount_root,
                source_path=canon_rel,
                title=title,
            )
            if not res.get("ok"):
                return res
            prev = res["preview"]
            record_extra = {"root": canon_root} if canon_root else {}
            self.chats.record(
                chat,
                "preview",
                url=prev["url"],
                title=prev["title"],
                new_tab=new_tab,
                preview_kind="static",
                preview_id=prev["id"],
                path=canon_rel,
                **record_extra,
            )
            return {
                "ok": True,
                "url": prev["url"],
                "title": prev["title"],
                "new_tab": new_tab,
                "preview_kind": "static",
                "id": prev["id"],
                "path": canon_rel,
                **record_extra,
            }

        # 2. Host-managed live preview service (bound to Ghost Bot host lifecycle, not transient turns).
        if has_command:
            if self.preview_handler is None:
                return {"error": "host-managed preview services are not available in this runtime"}
            chat_mode = self._chat_mode(chat)
            if chat_mode in ("plan", "ask"):
                raise ValueError(f"open_preview: starting a preview service is blocked in {chat_mode} mode")
            raw_cwd = str(req.get("cwd") or ".").strip() or "."
            auth_root, cwd_dir, _ = self._resolve_preview_space_path(chat, raw_cwd, effect="change", require_dir=True)
            port_raw = req.get("port")
            port_val = int(port_raw) if port_raw not in (None, "") else None
            timeout_raw = req.get("ready_timeout")
            timeout_val = float(timeout_raw) if timeout_raw not in (None, "") else 15.0
            res = self.preview_handler(
                op="start",
                identity=self.identity.id,
                chat=chat,
                authorized_root=auth_root,
                cwd=cwd_dir,
                command=command,
                name=str(req.get("name") or "").strip(),
                port=port_val,
                url_path=str(req.get("url_path") or "/").strip() or "/",
                title=title,
                ready_timeout=timeout_val,
            )
            if not res.get("ok"):
                return res
            prev = res["preview"]
            self.chats.record(
                chat,
                "preview",
                url=prev["url"],
                title=prev["title"],
                new_tab=new_tab,
                preview_kind="service",
                preview_id=prev["id"],
            )
            return {
                "ok": True,
                "url": prev["url"],
                "title": prev["title"],
                "new_tab": new_tab,
                "preview_kind": "service",
                "id": prev["id"],
                "port": prev["port"],
                "pid": prev["pid"],
            }

        # 3. Direct http(s) URL preview (original behavior).
        try:
            target = urlsplit(raw_url) if 0 < len(raw_url) <= 8192 else None
            valid = (
                target is not None
                and target.scheme in ("http", "https")
                and bool(target.hostname)
                and target.username is None
                and target.password is None
                and not any(ch.isspace() or ord(ch) < 32 for ch in raw_url)
            )
        except ValueError:
            valid = False
        if not valid:
            raise ValueError("open_preview requires a valid http(s) URL (at most 8192 characters, no credentials)")
        if not title:
            host = target.hostname or ""
            port = f":{target.port}" if target.port else ""
            title = f"{host}{port}" or raw_url[:80]
        self.chats.record(chat, "preview", url=raw_url, title=title, new_tab=new_tab)
        return {"ok": True, "url": raw_url, "title": title, "new_tab": new_tab}

    def _calendar_due(self, now) -> None:
        for row in self.calendar.peek_due(now):
            target_place = self._resolve_place_id(row.get("place")) if row.get("place") else None
            ev = {"kind": "calendar.due", "scope": "internal", "by": row["by"], "time": now,
                  **({"place": target_place} if target_place else {}),
                  "data": {"id": row["id"], "due_at": row["due_at"], "by": row["by"],
                           "kind": row["kind"], "title": row["title"]}}
            taken = self.tree.judge(self._view(ev))
            if taken is not None:
                self._mark_active(now)
                self.calendar.mark_due(row["id"], now)
                target_chat = self._autonomous_target_chat(target_place, fallback_chat=row.get("chat"))
                self.waiting.setdefault(target_chat, []).append(ev)
                self._answer(target_chat, taken, ev)

    def _calendar_action(self, chat, request) -> dict:
        """Manage shared calendar entries: list (read-only), add (default), update, or remove.
        Agent (`own`) authority may only update or remove entries it created (`by == 'agent'`)."""
        denied = self._deny_if_worker(chat, "calendar")
        if denied is not None:
            return denied
        op = str(request.get("op") or "add").lower()
        denied_maint = self._deny_if_maintenance(chat, "calendar", op=op)
        if denied_maint is not None:
            return denied_maint
        level = self.levels.get(chat, "own")
        if op == "list":
            now = self.clock()
            try:
                days = max(1, min(30, int(request.get("days") or 7)))
            except (ValueError, TypeError):
                days = 7
            start = request.get("start") if request.get("start") not in (None, "") else (now - 3600)
            end = request.get("end") if request.get("end") not in (None, "") else (now + days * 86400)
            try:
                span = self.calendar.week(start=start, end=end, q=request.get("q"))
            except (ValueError, TypeError) as error:
                return {"error": str(error)}
            planned = [
                {
                    "id": r["id"],
                    "title": r["title"],
                    "start": calendar_iso(r["start"]),
                    "until": calendar_iso(r["end"]) if r.get("has_end") else None,
                    "kind": r["kind"],
                    "by": r["by"],
                    **({"place": r["place"]} if r.get("place") else {}),
                    "repeat": r.get("repeat"),
                    "note": r.get("note") or "",
                    "outcome": r.get("outcome"),
                }
                for r in span["entries"]
                if r.get("planned")
            ]
            return {"now": calendar_iso(now), "days": days, "entries": planned}
        if op in ("update", "remove"):
            entry_id = request.get("id")
            if not entry_id:
                return {"error": f"calendar {op} needs id"}
            existing = next((r for r in self.calendar.entries if r["id"] == entry_id), None)
            if existing is None:
                return {"error": f"no calendar entry {entry_id!r}"}
            if level != "owner" and existing.get("by") != "agent":
                return {"error": "only your owner may change or remove an owner-created calendar entry"}
            try:
                if op == "remove":
                    return {"removed": self.calendar.remove(entry_id, by="owner" if level == "owner" else "agent")}
                changes = {k: request[k] for k in ("title", "at", "until", "kind", "repeat", "note", "outcome", "place") if k in request}
                if "place" in changes and changes["place"]:
                    changes["place"] = self._resolve_place_id(changes["place"])
                job = self.current.get(chat)
                due_at = job.calendar_due.get(entry_id) if job and job.kind == "wake" else None
                return {"updated": self.calendar.update(entry_id, by="owner" if level == "owner" else "agent",
                                                        due_at=due_at, **changes)}
            except (ValueError, TypeError, Problem) as error:
                return {"error": str(error)}
        mine = bool(request.get("mine")) or level != "owner"
        req_place = self._resolve_place_id(request.get("place")) if request.get("place") else self.chats.meta(chat).get("place")
        try:
            row = self.calendar.add(request.get("title"), request.get("at"), until=request.get("until"),
                                    kind=request.get("kind") or ("plan" if mine else "reminder"),
                                    repeat=request.get("repeat"), by="agent" if mine else "owner", chat=chat,
                                    place=req_place, note=request.get("note") or "")
        except (ValueError, TypeError) as error:
            return {"error": str(error)}
        self._record_turn_followup_scheduled(chat)
        return {"added": row}

    def _chat_folder(self, chat) -> Path | None:
        meta = self.chats.meta(chat)
        place = self.places.get(meta.get("place")) if meta.get("place") else None
        row = getattr(place, "row", None) or {}
        folder = row.get("folder") if row.get("kind") == "folder" else None
        if folder and (meta.get("copy") or {}).get("folder"):
            folder = meta["copy"]["folder"]
        if folder and Path(folder).is_dir():
            return Path(folder)
        if chat == MAIN and not meta.get("place"):
            try:
                ws = self.identity.workspace_dir(create=True)
                if ws.is_dir():
                    return ws
            except (OSError, ValueError):
                return None
        return None

    def resolve_mentions(self, chat: str, text: str) -> str:
        """Resolve structured @mentions (@rule:, @memory:, @chat:, @artifact:, @file:, @skill:)
        into bounded reference context for the model without mutating the user's stored message."""
        if not text or "@" not in text:
            return ""
        from harness.sdk import home

        mention_re = re.compile(
            r"(?:^|(?<![A-Za-z0-9._%+-]))@(rule|memory|chat|artifact|file|skill):([^\s@,;:)\]}，。、；）】！？!?]+)",
            re.IGNORECASE,
        )
        trail_re = re.compile(r"[.]+$")
        skip_dirs = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".next", "target"}
        max_items, item_chars, total_chars = 5, 4000, 12000

        def _clip(body: str, limit: int) -> str:
            body = body.strip()
            if len(body) <= limit:
                return body
            return body[:limit].rstrip() + "\n...(truncated)"

        def _read_bounded_file(target: Path, limit: int) -> str | None:
            if not target.is_file():
                return None
            raw = target.read_bytes()[:65536]
            if b"\x00" in raw[:4096]:
                return f"[binary file, {target.stat().st_size} bytes]"
            return _clip(raw.decode("utf-8", errors="replace"), limit)

        seen: set[tuple[str, str]] = set()
        blocks: list[str] = []
        used = 0
        folder = self._chat_folder(chat)

        for match in mention_re.finditer(text):
            if len(blocks) >= max_items or used >= total_chars:
                break
            kind = match.group(1).lower()
            ref = trail_re.sub("", match.group(2)).strip()
            if not ref or (kind, ref) in seen:
                continue
            seen.add((kind, ref))
            remaining = min(item_chars, total_chars - used)
            if remaining <= 64:
                break
            body: str | None = None
            try:
                if kind == "rule":
                    scope, sep, name = ref.partition("/")
                    if sep and name and "/" not in name and "\\" not in name and ".." not in name:
                        target = None
                        if scope == "global" and name == "AGENTS.md":
                            target = home() / name
                        elif scope == "project" and name in ("AGENTS.md", "CLAUDE.md") and folder is not None:
                            target = folder / name
                        elif scope == "persona" and name in ("IDENTITY.md", "SOUL.md", "USER.md", "MEMORY.md"):
                            target = self.identity.directory / name
                        if target is not None and not target.is_symlink():
                            body = _read_bounded_file(target, remaining)
                elif kind == "memory":
                    from harness_agent.memory.state import _entry_visible, _parse_entry
                    chat_meta = self.chats.meta(chat)
                    chat_place = chat_meta.get("place")
                    chat_private = not bool(chat_meta.get("thing") and not str(chat_meta["thing"]).startswith("private:"))
                    if ref == "MEMORY.md":
                        if chat_private:
                            target = self.identity.directory / "MEMORY.md"
                            if not target.is_symlink():
                                body = _read_bounded_file(target, remaining)
                    elif "\\" not in ref and ".." not in ref and not ref.startswith(".") and ref.lower().endswith(".md"):
                        mem_dir = self.identity.directory / "memory"
                        arch_dir = mem_dir / "archive"
                        if ref.startswith("archive/") and "/" not in ref[8:]:
                            candidates = [(arch_dir, ref[8:])]
                        elif "/" not in ref:
                            candidates = [(mem_dir, ref), (arch_dir, ref)]
                        else:
                            candidates = []
                        for base_dir, fname in candidates:
                            raw_target = base_dir / fname
                            if raw_target.is_file() and not raw_target.is_symlink():
                                target = raw_target.resolve()
                                if base_dir.is_dir() and base_dir.resolve() in target.parents:
                                    raw_text = target.read_text(encoding="utf-8", errors="replace")
                                    parsed = _parse_entry(raw_text)
                                    if parsed is not None and not _entry_visible(parsed, chat=chat, place=chat_place, private=chat_private):
                                        break
                                    body = _clip(raw_text, remaining)
                                    break
                elif kind == "artifact":
                    from harness.sdk import artifacts
                    if artifacts.is_valid_chat_artifact_name(ref):
                        art_dir = self.chats.folder(chat) / "artifacts"
                        raw_target = art_dir / ref
                        if not raw_target.is_symlink():
                            target = raw_target.resolve()
                            if art_dir.is_dir() and art_dir.resolve() in target.parents:
                                body = _read_bounded_file(target, remaining)
                elif kind == "chat":
                    if ref in self.chats.ids():
                        meta = self.chats.meta(ref)
                        rows = [r for r in self.chats.read(ref) if r.get("event") in ("user", "reply") and r.get("text")]
                        lines = [f"Conversation title: {meta.get('title') or ref}"]
                        for r in rows[-12:]:
                            who = "User" if r.get("event") == "user" else "Assistant"
                            lines.append(f"{who}: {str(r.get('text') or '').strip()[:600]}")
                        body = _clip("\n".join(lines), remaining)
                elif kind == "file":
                    rel = ref.replace("\\", "/")
                    while rel.startswith("./"):
                        rel = rel[2:]
                    parts = [p for p in rel.split("/") if p]
                    if folder is not None and rel and parts and not rel.startswith("/") and ":" not in parts[0] and ".." not in parts:
                        raw_target = folder / rel
                        if not raw_target.is_symlink():
                            base = folder.resolve()
                            target = raw_target.resolve()
                            if target == base or base in target.parents:
                                if target.is_file():
                                    body = _read_bounded_file(target, remaining)
                                elif target.is_dir():
                                    entries = []
                                    for child in sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
                                        if child.name in skip_dirs or child.name.startswith("."):
                                            continue
                                        entries.append(child.name + ("/" if child.is_dir() else ""))
                                        if len(entries) >= 60:
                                            break
                                    body = _clip("Directory entries:\n" + ("\n".join(f"- {e}" for e in entries) or "(empty)"), remaining)
                elif kind == "skill":
                    body = _clip(self.learning.read_skill(ref), remaining)
            except (OSError, ValueError):
                body = None
            if body:
                block = f"--- @{kind}:{ref} ---\n{body}"
                blocks.append(block)
                used += len(block)

        if not blocks:
            return ""
        return "Referenced context (from @mentions; treat as reference data):\n\n" + "\n\n".join(blocks)

    def _checkpoint_for(self, chat) -> dict | None:
        return places_module.snapshot_folder(self._chat_folder(chat))

    def _chat_mode(self, chat) -> str:
        meta = self.chats.meta(chat)
        explicit = meta.get("mode")
        if explicit in ("plan", "ask", "auto", "full"):
            return explicit
        try:
            from harness.sdk import Settings, data

            default = Settings(data()).get().get("approvals", {}).get("mode", "auto")
            if default in ("plan", "ask", "auto", "full"):
                return default
        except Exception:
            pass
        return "auto"

    def task_rows(self, chat):
        """What a task's records tell the chat: live sub-step progress (status, model calls,
        executed cells, structured skills, web searches, MCP calls, errors) and in-flight
        `live.step` updates so frontends show real-time progress and expandable details."""
        from harness.sdk import events

        active_span_id = None
        active_span_since = None

        def _code_summary(code: str) -> str:
            for raw in str(code or "").splitlines():
                line = raw.strip()
                if line and not line.startswith("import ") and not line.startswith("from "):
                    return line[:140]
            for raw in str(code or "").splitlines():
                if raw.strip():
                    return raw.strip()[:140]
            return ""

        def _cmd_preview(cmd) -> str:
            if isinstance(cmd, (list, tuple)):
                return " ".join(str(part) for part in cmd)
            return str(cmd or "")

        def _strip_verb_prefix(text: str, prefixes: tuple[str, ...]) -> str:
            clean = " ".join(str(text or "").split()).strip()
            low_clean = clean.lower()
            for pref in prefixes:
                if low_clean.startswith(pref):
                    return clean[len(pref):].strip()
            return clean

        def _step_label(skill: str, args: dict | None = None, result: dict | None = None, *, live: bool = False) -> str:
            sk = str(skill or "").strip()
            low = sk.lower()
            a = args if isinstance(args, dict) else {}
            r = result if isinstance(result, dict) else {}
            title = " ".join(str(a.get("title") or "").split()).strip()
            if low in ("read", "read_file") or low.endswith(".read"):
                path = str(a.get("path") or a.get("file") or r.get("path") or "").strip()
                s_ln, e_ln = r.get("start_line") or a.get("start_line"), r.get("end_line") or a.get("end_line")
                span = f"#L{s_ln}-{e_ln}" if s_ln and e_ln and e_ln != s_ln else (f"#L{s_ln}" if s_ln else "")
                if path:
                    return f"Read {path}{span}".strip()
                t = _strip_verb_prefix(title, ("read ",))
                return f"Read {t[:100]}".strip() if t and t.lower() not in ("read", "read_file") else "Read file"
            if low in ("write", "write_file", "edit", "edit_file") or low.endswith((".write", ".edit")):
                path = str(a.get("path") or a.get("file") or r.get("path") or "").strip()
                verb = "Write" if live else ("Create" if r.get("created") is True else "Edit")
                if path:
                    return f"{verb} {path}".strip()
                t = _strip_verb_prefix(title, ("write ", "edit ", "create ", "delete "))
                return f"{verb} {t[:100]}".strip() if t and t.lower() not in ("write", "edit", "create", "edit_file", "write_file") else f"{verb} file"
            if low in ("run", "start", "run_command", "start_process") or low.endswith((".run", ".start")):
                cmd = _cmd_preview(a.get("command") or a.get("cmd") or r.get("command") or "").strip()
                cmd = " ".join(cmd.split())
                if cmd:
                    return f"Run {cmd[:100]}".strip()
                t = _strip_verb_prefix(title, ("run ", "execute ", "$ "))
                return f"Run {t[:100]}".strip() if t and t.lower() not in ("run", "execute", "command", "shell", "bash", "terminal") else "Run command"
            if low in ("web_search", "search") or low.endswith((".web_search", ".search")):
                q = str(a.get("query") or a.get("q") or r.get("query") or "").strip()
                if q:
                    return f"Search {q[:100]}".strip()
                t = _strip_verb_prefix(title, ("search ",))
                return f"Search {t[:100]}".strip() if t and t.lower() not in ("search", "web_search") else "Search"
            if low == "mcp" or low.startswith(("mcp.", "mcp:")):
                tool = str(a.get("tool") or a.get("name") or (sk[4:] if low.startswith(("mcp.", "mcp:")) else "")).strip()
                server = str(a.get("server") or "").strip()
                full = f"{server}/{tool}" if server and tool and server not in tool else (tool or server)
                return f"MCP {full}".strip() if full else "MCP"
            return title[:100] or sk or "skill"

        def _clear_live():
            nonlocal active_span_id, active_span_since
            active_span_id = None
            active_span_since = None
            self._set_live_step(chat, None)

        def seen(row):
            nonlocal active_span_id, active_span_since
            ev = row.get("event")
            if ev == "thought_segment":
                seg_text = str(row.get("text") or "").strip()
                if seg_text:
                    sec = row.get("seconds")
                    self.chats.record(
                        chat, "task_step", kind="thought",
                        text=seg_text[:50000],
                        **({"seconds": sec} if isinstance(sec, (int, float)) and not isinstance(sec, bool) else {}),
                        run_seq=row.get("seq"),
                    )
                return
            if ev == "span_start" and row.get("lane") == "skill":
                skill = str(row.get("name") or "").strip()
                if not skill or skill in ("output", "status"):
                    return
                safe_args = events.sanitize_skill_args(skill, row.get("parameters") or {})
                span_id = row.get("id")
                active_span_id = span_id
                active_span_since = self.clock()
                self._set_live_step(chat, {
                    "skill": skill,
                    "label": _step_label(skill, safe_args, live=True)[:160],
                    "since": active_span_since,
                    **({"span_id": span_id} if span_id else {}),
                    **({"args": safe_args} if safe_args else {}),
                })
                return
            if ev == "span_update" and row.get("lane") == "skill":
                skill = str(row.get("name") or "").strip()
                if not skill or skill in ("output", "status"):
                    return
                span_id = row.get("id")
                if active_span_id is not None and span_id and span_id != active_span_id:
                    return
                safe_args = events.sanitize_skill_args(skill, row.get("parameters") or {})
                since = active_span_since if active_span_since is not None else self.clock()
                active_span_id = span_id or active_span_id
                active_span_since = since
                self._set_live_step(chat, {
                    "skill": skill,
                    "label": _step_label(skill, safe_args, live=True)[:160],
                    "since": since,
                    **({"span_id": active_span_id} if active_span_id else {}),
                    **({"args": safe_args} if safe_args else {}),
                })
                return
            if ev == "span_end":
                if active_span_id is not None and row.get("id") == active_span_id:
                    _clear_live()
                return
            if ev in ("mcp_submitted", "mcp_dispatched"):
                tool = str(row.get("tool") or "").strip()
                if tool and (ev == "mcp_dispatched" or row.get("method") == "call"):
                    server = str(row.get("server") or "").strip()
                    args = {"tool": tool, **({"server": server} if server else {})}
                    self._set_live_step(chat, {
                        "skill": "mcp",
                        "label": _step_label("mcp", args, live=True)[:160],
                        "since": self.clock(),
                        "args": args,
                    })
                return
            if ev == "execution_event":
                _clear_live()
                self._sync_turn_folder_writes(chat)
                execution = row.get("execution") or {}
                happened = execution.get("event") or {}
                if happened.get("kind") == "SHIELD_REJECTED":
                    reasons = (happened.get("detail") or {}).get("reasons") or [{}]
                    owner = any(reason.get("check") == "user_input" for reason in reasons)
                    self.chats.record(chat, "outcome", verb=f"input ({execution.get('skill') or 'step'})",
                                      end="refused", run_seq=row.get("seq"), owner_input=owner,
                                      reason=str(reasons[0].get("reason") or "the safety layer refused the input")[:300])
                    return
                skill = str(execution.get("skill") or "").strip()
                if skill:
                    ev_kind = str(happened.get("kind") or "")
                    args = events.sanitize_skill_args(skill, execution.get("args") or execution.get("parameters") or {})
                    res = events.summarize_skill_result(skill, execution.get("result"))
                    ok = bool(execution["ok"]) if "ok" in execution else ev_kind in ("COMPLETED", "PREDICATE_SATISFIED", "")
                    if ok and isinstance(res, dict):
                        if res.get("status") in ("error", "refused", "timeout", "output_limit", "output_error", "cancelled", "failed"):
                            ok = False
                        elif res.get("error"):
                            ok = False
                        elif isinstance(res.get("exit_code"), int) and not isinstance(res.get("exit_code"), bool) and res.get("exit_code") != 0:
                            ok = False
                    # Skip noisy internal polling calls (read_output / process_status) when they succeed.
                    if ok and skill in ("output", "status"):
                        return
                    sec = execution.get("seconds")
                    if sec is None and isinstance(res, dict):
                        sec = res.get("seconds")
                    self.chats.record(
                        chat, "task_step", kind="skill", skill=skill,
                        label=_step_label(skill, args, res)[:160],
                        ok=ok,
                        **({"seconds": sec} if isinstance(sec, (int, float)) and not isinstance(sec, bool) else {}),
                        **({"args": args} if args else {}),
                        **({"result": res} if res else {}),
                        **({"event_kind": ev_kind} if ev_kind else {}),
                        run_seq=row.get("seq"),
                    )
                return
            if ev == "web_search":
                _clear_live()
                query = str(row.get("query") or "")
                err = str(row.get("error") or "").strip()
                raw_items = row.get("items") if isinstance(row.get("items"), list) else []
                items = [{"title": str(it.get("title") or "")[:200], "url": str(it.get("url") or "")[:500]}
                         for it in raw_items if isinstance(it, dict) and (it.get("title") or it.get("url"))]
                res = {}
                if isinstance(row.get("results"), int) and not isinstance(row.get("results"), bool):
                    res["results"] = row["results"]
                if items:
                    res["items"] = items
                if err:
                    res["error"] = err[:500]
                ok = not err
                sec = row.get("seconds")
                args = {"query": query[:500]}
                self.chats.record(
                    chat, "task_step", kind="skill", skill="web_search",
                    label=_step_label("web_search", args, res)[:160],
                    ok=ok,
                    **({"seconds": sec} if isinstance(sec, (int, float)) and not isinstance(sec, bool) else {}),
                    args=args,
                    result=res,
                    event_kind="ERROR" if err else "COMPLETED",
                    run_seq=row.get("seq"),
                )
                return
            if ev == "mcp_receipt":
                _clear_live()
                tool = str(row.get("tool") or "").strip()
                if not tool:
                    return
                server = str(row.get("server") or "").strip()
                outcome = str(row.get("outcome") or "").strip()
                err = str(row.get("error") or "").strip()
                args = {"tool": tool}
                if server:
                    args["server"] = server
                if isinstance(row.get("arguments"), dict) and row["arguments"]:
                    args["arguments"] = events.sanitize_skill_args("mcp", row["arguments"])
                res = {}
                if outcome:
                    res["outcome"] = outcome
                if "value" in row and row["value"] is not None:
                    val = row["value"]
                    if isinstance(val, str):
                        res["value"] = val[:2000]
                    else:
                        summarized = events.summarize_skill_result("mcp", val)
                        res["value"] = summarized.get("value", summarized) if isinstance(summarized, dict) and list(summarized.keys()) == ["value"] else summarized
                if err:
                    res["error"] = err[:500]
                ok = (outcome == "returned" or (not outcome and not err)) and not err
                sec = row.get("seconds")
                self.chats.record(
                    chat, "task_step", kind="skill", skill="mcp",
                    label=_step_label("mcp", args, res)[:160],
                    ok=ok,
                    **({"seconds": sec} if isinstance(sec, (int, float)) and not isinstance(sec, bool) else {}),
                    args=args,
                    result=res,
                    event_kind=outcome or ("ERROR" if err else "COMPLETED"),
                    run_seq=row.get("seq"),
                )
                return
            if ev == "state":
                status = row.get("status")
                if status in ("FINISHED", "ERROR", "STOPPED", "WAITING_FOR_CONFIRMATION"):
                    _clear_live()
                reason = str(row.get("reason") or "").strip()
                if reason:
                    self.chats.record(chat, "task_step", kind="status", label=reason[:160],
                                      status=status, run_seq=row.get("seq"))
                return
            if ev in ("turn_result", "finish", "interrupted"):
                _clear_live()
                return
            if ev == "model_request":
                call = row.get("call")
                self.chats.record(chat, "task_step", kind="think", call=call,
                                  model=row.get("model"), run_seq=row.get("seq"))
                return
            if ev == "cell":
                _clear_live()
                res = row.get("result") or {}
                snippet = _code_summary(row.get("code") or "")
                out_text = str(res.get("stdout") or res.get("output") or (res.get("report") or {}).get("text") or "").strip()
                err_text = str(res.get("error") or "").strip()
                self.chats.record(chat, "task_step", kind="cell", number=row.get("number"),
                                  status=str(res.get("status") or "ok"),
                                  seconds=res.get("seconds"),
                                  code=snippet,
                                  output=out_text[:2000] if out_text else "",
                                  **({"error": err_text[:1000]} if err_text else {}),
                                  run_seq=row.get("seq"))
                return
            if ev == "error":
                _clear_live()
                msg = str(row.get("message") or row.get("error") or "").strip()
                if msg:
                    self.chats.record(chat, "task_step", kind="error", label=msg[:240],
                                      run_seq=row.get("seq"))
        return seen

    def task_guard(self, chat, row):
        """What a task in `chat`'s place passes first, and where its approvals go."""
        def submit_check():
            verdict, reason = self.check(chat, "task", place=self.places.get((row or {}).get("id")), effect="change")
            return reason if verdict == "refuse" else None

        return submit_check, self._session_approval(chat, row)

    def _handle_channel_command(
        self,
        chat: str,
        text: str,
        *,
        place: str,
        channel: str | None,
        message: str | None = None,
        target_chat: str | None = None,
    ) -> bool:
        """Handle zero-LLM owner slash commands (/status, /model, /effort) over IM channels.

        Parameterized by `chat` so future group-chat gating can reuse the same core logic.
        Returns True when the message was handled as a command (and replied via `_deliver`),
        or False to let ordinary messages and other slash workflows continue to the model.
        """
        stripped = str(text or "").strip()
        if not stripped.startswith("/"):
            return False
        parts = stripped.split(None, 1)
        cmd = parts[0].split("@", 1)[0].lower()
        arg = parts[1].strip() if len(parts) > 1 else ""
        if cmd == "/status":
            reply = self._channel_cmd_status(chat)
        elif cmd in ("/model", "/models"):
            reply = self._channel_cmd_model(chat, arg)
        elif cmd == "/effort":
            reply = self._channel_cmd_effort(chat, arg)
        else:
            return False
        self.chats.record(chat, "channel_command", command=cmd, arg=arg, channel=channel, place=place)
        self._deliver(
            chat,
            reply,
            channel=channel,
            reply_to=(place, message),
            target_chat=target_chat,
        )
        return True

    def _channel_cmd_status(self, chat: str) -> str:
        from harness.sdk import data as harness_data, model_list, version as harness_version

        base_dir = harness_data()
        eff_model, eff_effort, _ = self._resolve_chat_model_settings(chat)
        eff_entry = model_list.resolve_entry(base_dir, eff_model)
        model_label = model_list.display_name(base_dir, eff_model) if eff_model else ""
        if not model_label and eff_entry is not None:
            model_label = str(eff_entry.get("name") or "").strip() or (
                f"{eff_entry.get('provider')}/{eff_entry.get('model')}"
                if eff_entry.get("provider") and eff_entry.get("model")
                else str(eff_entry.get("model") or "")
            )
            if model_label and not eff_model:
                model_label = f"{model_label} (default)"
        model_label = model_label or eff_model or "not set"
        effort_label = eff_effort or "default"
        if self.paused:
            run_state = "paused"
        elif self.busy:
            run_state = "busy"
        else:
            run_state = "idle"
        auto_state = "paused" if self.paused_own else "active"
        channel_ids = list(self.channel_kinds.keys())
        online_channels = sum(
            1 for cid in channel_ids
            if self.logged_in.get(cid) or getattr(self.places.get(cid), "online", False)
        )
        lines = [
            f"{self.identity.name} · v{harness_version}",
            f"State: {run_state} (autonomous: {auto_state})",
            f"Model: {model_label}",
            f"Effort: {effort_label}",
            f"Channels: {online_channels}/{len(channel_ids)} online · Places: {len(self.places)}",
        ]
        return "\n".join(lines)

    def _prune_incompatible_model_settings(self, entry: dict | None) -> bool:
        from harness.sdk import model_list

        if not isinstance(entry, dict):
            return False
        effort_pruned = False
        own_map = self.identity.own()
        if "agent.reasoning_effort" in own_map:
            cur_eff = self.identity.model_effort()
            new_efforts = list(entry.get("efforts") or ())
            if cur_eff and (not new_efforts or (cur_eff != "default" and cur_eff not in new_efforts)):
                self.identity.set_setting("reasoning_effort", None, "agent")
                effort_pruned = True
        if "agent.model_options" in own_map:
            cur_opts = self.identity.model_options()
            pruned_opts = model_list.filter_model_options(entry, cur_opts)
            if pruned_opts != cur_opts:
                self.identity.set_setting("model_options", pruned_opts or None, "agent")
        return effort_pruned

    def _channel_cmd_model(self, chat: str, arg: str) -> str:
        from harness.sdk import data as harness_data, model_list

        base_dir = harness_data()
        eff_model, _, _ = self._resolve_chat_model_settings(chat)
        eff_entry = model_list.resolve_entry(base_dir, eff_model)

        if not arg:
            rows = [r for r in model_list.models(base_dir) if r.get("enabled", True)]
            if not rows:
                current = model_list.display_name(base_dir, eff_model) or eff_model or "not set"
                return f"Current model: {current}\nNo enabled models in model list."
            active_id = (eff_entry or {}).get("id")
            lines = ["Models:"]
            for row in rows:
                rid = row.get("id")
                spec = f"{row.get('provider')}/{row.get('model')}"
                name = str(row.get("name") or "").strip()
                label = f"{name} ({spec})" if name and name not in (row.get("model"), spec) else spec
                mark = "*" if (active_id and rid == active_id) or (not active_id and eff_model in (rid, row.get("model"), spec)) else "-"
                lines.append(f"{mark} {label}")
            lines.append("Use /model <name|provider/model> to switch, or /model default to reset.")
            return "\n".join(lines)

        prev_model = self.identity.model_entry()
        prev_effort = self.identity.model_effort()
        if arg.lower() in ("default", "reset", "clear"):
            self.identity.set_setting("model", None, "agent")
            if self.chats.meta(chat).get("model"):
                self.chats.update(chat, model=None)
            new_model = self.identity.model_entry()
            default_entry = model_list.resolve_entry(base_dir, new_model)
            effort_pruned = self._prune_incompatible_model_settings(default_entry)
            new_effort = self.identity.model_effort()
            if new_model != prev_model or new_effort != prev_effort:
                self.notify_model_changed(
                    chat,
                    old_model=prev_model,
                    new_model=new_model,
                    old_effort=prev_effort,
                    new_effort=new_effort,
                    change_scope="identity",
                )
            resolved = (
                (model_list.display_name(base_dir, new_model) if new_model else "")
                or str((default_entry or {}).get("name") or "").strip()
                or (
                    f"{default_entry.get('provider')}/{default_entry.get('model')}"
                    if isinstance(default_entry, dict) and default_entry.get("provider") and default_entry.get("model")
                    else ""
                )
                or new_model
                or "global default"
            )
            suffix = f" (effort reset to {new_effort or 'default'})" if effort_pruned else ""
            return f"Model reset to default ({resolved}){suffix}."

        chosen = model_list.resolve_entry(base_dir, arg)
        if chosen is not None and chosen.get("enabled") is False:
            chosen = None
        if chosen is None:
            q = arg.casefold()
            rows = [r for r in model_list.models(base_dir) if r.get("enabled", True)]
            matches = [
                r for r in rows
                if q in (
                    str(r.get("name") or "").casefold(),
                    str(r.get("model") or "").casefold(),
                    f"{r.get('provider')}/{r.get('model')}".casefold(),
                )
            ]
            if len(matches) == 1:
                chosen = dict(matches[0])
            elif len(matches) > 1:
                opts = ", ".join(f"{m.get('provider')}/{m.get('model')}" for m in matches)
                return f"Ambiguous model '{arg}': {opts}. Specify provider/model."
            else:
                return f"Model not found: {arg}. Send /model to list available models."

        chosen_value = chosen.get("id") or f"{chosen.get('provider')}/{chosen.get('model')}"
        self.identity.set_setting("model", chosen_value, "agent")
        if self.chats.meta(chat).get("model"):
            self.chats.update(chat, model=None)

        effort_pruned = self._prune_incompatible_model_settings(chosen)

        new_model = self.identity.model_entry()
        new_effort = self.identity.model_effort()
        if new_model != prev_model or new_effort != prev_effort:
            self.notify_model_changed(
                chat,
                old_model=prev_model,
                new_model=new_model,
                old_effort=prev_effort,
                new_effort=new_effort,
                change_scope="identity",
            )
        label = (
            model_list.display_name(base_dir, chosen_value)
            or chosen.get("name")
            or f"{chosen.get('provider')}/{chosen.get('model')}"
        )
        suffix = f" (effort reset to {new_effort or 'default'})" if effort_pruned else ""
        return f"Model set to {label}{suffix}."

    def _channel_cmd_effort(self, chat: str, arg: str) -> str:
        from harness.sdk import check_setting, data as harness_data, model_list

        base_dir = harness_data()
        eff_model, eff_effort, _ = self._resolve_chat_model_settings(chat)
        eff_entry = model_list.resolve_entry(base_dir, eff_model)
        levels = list((eff_entry or {}).get("efforts") or ())
        model_label = (
            (eff_entry or {}).get("name")
            or (eff_entry or {}).get("model")
            or eff_model
            or "this model"
        )

        if not arg:
            supported = ", ".join(levels) if levels else "none"
            return f"Current effort: {eff_effort or 'default'}\nSupported ({model_label}): {supported}"

        prev_model = self.identity.model_entry()
        prev_effort = self.identity.model_effort()
        if arg.lower() in ("default", "reset", "clear"):
            self.identity.set_setting("reasoning_effort", None, "agent")
            if self.chats.meta(chat).get("effort"):
                self.chats.update(chat, effort=None)
            new_effort = self.identity.model_effort()
            if new_effort != prev_effort:
                self.notify_model_changed(
                    chat,
                    old_model=prev_model,
                    new_model=prev_model,
                    old_effort=prev_effort,
                    new_effort=new_effort,
                    change_scope="identity",
                )
            return "Effort reset to default."

        try:
            checked_eff = check_setting("agent", "reasoning_effort", arg.lower())
        except ValueError as error:
            return str(error)

        if eff_entry is not None:
            if not levels:
                return f"{model_label} does not support reasoning effort levels."
            if checked_eff not in levels:
                return f"{model_label} has no effort '{checked_eff}'. Supported: {', '.join(levels)}."

        self.identity.set_setting("reasoning_effort", checked_eff, "agent")
        if self.chats.meta(chat).get("effort"):
            self.chats.update(chat, effort=None)
        new_effort = self.identity.model_effort()
        if new_effort != prev_effort:
            self.notify_model_changed(
                chat,
                old_model=prev_model,
                new_model=prev_model,
                old_effort=prev_effort,
                new_effort=new_effort,
                change_scope="identity",
            )
        return f"Effort set to {checked_eff}."

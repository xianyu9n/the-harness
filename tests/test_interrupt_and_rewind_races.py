"""Regression tests for immediate interrupt message loss and immediate rewind races."""

import os
from pathlib import Path
import shutil
import tempfile
import threading
import time
import unittest
from unittest import mock

import helpers  # noqa: F401  (source paths)
import harness  # noqa: F401  (a checkout's packages on the import path)
from harness.sdk import Problem
from harness_agent.memory.state import Identity
from harness_agent.runtime.life import Job, Life


class ImmediateInterruptMessagePreservationTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.env = mock.patch.dict(
            os.environ,
            {"HARNESS_HOME": self.folder.name, "HARNESS_DATA": self.folder.name},
        )
        self.env.start()
        self.life = Life(
            Identity("test-interrupt-msg", root=Path(self.folder.name)),
            model=lambda *a, **k: None,
            orient_on_start=False,
        )
        self.life.chats.ensure("c", kind="new", title="c")

    def tearDown(self):
        self.life.close()
        self.env.stop()
        self.folder.cleanup()

    def test_interrupt_before_session_turn_preserves_owner_user_record(self):
        entered_session = threading.Event()
        release_session = threading.Event()
        orig_session = self.life._session

        def slow_session(chat):
            entered_session.set()
            release_session.wait(timeout=3.0)
            return orig_session(chat)

        with mock.patch.object(self.life, "_session", side_effect=slow_session):
            queued = self.life.say("c", "Keep this prompt", client_id="cid-1")
            job_id = queued["queued"]
            self.assertTrue(entered_session.wait(timeout=3.0), "worker did not reach _session")
            self.life.stop("c")
            release_session.set()
            self.assertTrue(self.life._wait_chat_idle("c", timeout=3.0), "chat did not settle after stop")

        rows = self.life.chats.read("c")
        user_rows = [r for r in rows if r.get("event") == "user" and r.get("job") == job_id]
        intr_rows = [r for r in rows if r.get("event") == "interrupted" and r.get("job") == job_id]
        self.assertEqual(len(user_rows), 1, f"expected owner user record to be preserved, got rows={rows}")
        self.assertEqual(user_rows[0].get("text"), "Keep this prompt")
        self.assertEqual(user_rows[0].get("client_id"), "cid-1")
        self.assertTrue(user_rows[0].get("from_owner"))
        self.assertEqual(len(intr_rows), 1)
        self.assertLess(user_rows[0]["seq"], intr_rows[0]["seq"])

    def test_interrupt_after_user_already_recorded_does_not_duplicate_user(self):
        job = Job("owner", "c", text="Already written", client_id="cid-dup")
        self.life.chats.record("c", "user", text="Already written", from_owner=True, job=job.id, client_id="cid-dup")
        self.life._record_interrupted("c", job, "the owner stopped it")

        rows = self.life.chats.read("c")
        user_rows = [r for r in rows if r.get("event") == "user" and r.get("job") == job.id]
        intr_rows = [r for r in rows if r.get("event") == "interrupted" and r.get("job") == job.id]
        self.assertEqual(len(user_rows), 1)
        self.assertEqual(len(intr_rows), 1)

    def test_interrupt_preserves_files_only_and_ignores_non_dict_files(self):
        files_job = Job("owner", "c", text="", files=[{"id": "f1", "name": "a.txt", "size": 3, "type": "text/plain"}])
        self.life._record_interrupted("c", files_job, "the owner stopped it")

        bad_job = Job("owner", "c", text="", files=["not-a-dict"])
        self.life._record_interrupted("c", bad_job, "the owner stopped it")

        rows = self.life.chats.read("c")
        files_users = [r for r in rows if r.get("event") == "user" and r.get("job") == files_job.id]
        bad_users = [r for r in rows if r.get("event") == "user" and r.get("job") == bad_job.id]
        self.assertEqual(len(files_users), 1)
        self.assertEqual(len(files_users[0].get("files") or []), 1)
        self.assertEqual(files_users[0]["files"][0].get("id"), "f1")
        self.assertEqual(files_users[0]["files"][0].get("name"), "a.txt")
        self.assertEqual(bad_users, [])

    def test_read_failure_does_not_blind_append_or_mask_interrupted(self):
        job = Job("owner", "c", text="Transient read failure", client_id="cid-read-err")
        with mock.patch.object(self.life.chats, "read", side_effect=OSError("db busy")):
            self.life._record_interrupted("c", job, "the owner stopped it")

        rows = self.life.chats.read("c")
        user_rows = [r for r in rows if r.get("event") == "user" and r.get("job") == job.id]
        intr_rows = [r for r in rows if r.get("event") == "interrupted" and r.get("job") == job.id]
        self.assertEqual(user_rows, [])
        self.assertEqual(len(intr_rows), 1)

    def test_error_before_session_turn_preserves_owner_user_record(self):
        model_called = threading.Event()

        def failing_model(*args, **kwargs):
            model_called.set()
            raise RuntimeError("model boot failed")

        with mock.patch.object(self.life, "_model", side_effect=failing_model):
            queued = self.life.say("c", "Do not drop on boot error", client_id="cid-err")
            job_id = queued["queued"]
            self.assertTrue(model_called.wait(timeout=3.0), "worker did not invoke _model")
            self.assertTrue(self.life._wait_chat_idle("c", timeout=3.0), "chat did not settle after error")

        rows = self.life.chats.read("c")
        user_rows = [r for r in rows if r.get("event") == "user" and r.get("job") == job_id]
        err_rows = [r for r in rows if r.get("event") == "error" and r.get("job") == job_id]
        self.assertEqual(len(user_rows), 1, f"expected owner user record before error, got rows={rows}")
        self.assertEqual(user_rows[0].get("text"), "Do not drop on boot error")
        self.assertEqual(len(err_rows), 1)
        self.assertLess(user_rows[0]["seq"], err_rows[0]["seq"])


class ImmediateRewindRaceTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.env = mock.patch.dict(
            os.environ,
            {"HARNESS_HOME": self.folder.name, "HARNESS_DATA": self.folder.name},
        )
        self.env.start()
        self.life = Life(
            Identity("test-rewind-race", root=Path(self.folder.name)),
            model=lambda *a, **k: None,
            orient_on_start=False,
        )
        self.life.chats.ensure("c", kind="new", title="c")
        self.first = self.life.chats.record("c", "user", text="First prompt", msg_index=0)["seq"]
        self.life.chats.record("c", "reply", text="First reply")
        self.second = self.life.chats.record("c", "user", text="Second prompt", msg_index=2)["seq"]

    def tearDown(self):
        self.life.close()
        self.env.stop()
        self.folder.cleanup()

    def test_rewind_waits_for_active_turn_before_removing_run_dir(self):
        run_dir = self.life.chats.folder("c") / "run"
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "events.jsonl").write_text("{}\n", encoding="utf-8")

        turn_started = threading.Event()
        turn_exited = threading.Event()
        real_rmtree = shutil.rmtree

        def guarded_rmtree(path, *args, **kwargs):
            # Simulate Windows refusing to delete `run/` while the active turn thread still holds handles.
            if Path(path) == run_dir and not turn_exited.is_set():
                return
            return real_rmtree(path, *args, **kwargs)

        def fake_run(chat, job):
            turn_started.set()
            # Wait briefly until stop() marks the job, then simulate teardown releasing file handles.
            deadline = time.monotonic() + 2.0
            while not job.stopped and time.monotonic() < deadline:
                time.sleep(0.01)
            time.sleep(0.12)
            turn_exited.set()
            return self.life._record_interrupted(chat, job, job.stopped or "stopped")

        with mock.patch.object(self.life, "_run", side_effect=fake_run), \
             mock.patch("shutil.rmtree", side_effect=guarded_rmtree):
            self.life.say("c", "Third prompt")
            self.assertTrue(turn_started.wait(timeout=3.0), "active turn did not start")
            res = self.life.chat_change("c", "rewind", seq=self.second)

        self.assertTrue(turn_exited.is_set(), "rewind did not wait for active turn to exit")
        self.assertFalse(run_dir.exists(), "run/ directory should be cleanly removed after turn exits")
        self.assertEqual(res["text"], "Second prompt")

    def test_rewind_retries_transient_run_dir_removal_failure(self):
        run_dir = self.life.chats.folder("c") / "run"
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "kernel.log").write_text("", encoding="utf-8")

        calls = {"n": 0}
        real_rmtree = shutil.rmtree

        def flaky_rmtree(path, *args, **kwargs):
            if Path(path) == run_dir:
                calls["n"] += 1
                if calls["n"] < 3:
                    return
            return real_rmtree(path, *args, **kwargs)

        with mock.patch("shutil.rmtree", side_effect=flaky_rmtree):
            res = self.life.chat_change("c", "rewind", seq=self.second)

        self.assertGreaterEqual(calls["n"], 3)
        self.assertFalse(run_dir.exists())
        self.assertEqual(res["text"], "Second prompt")

    def test_rewind_still_raises_rewind_incomplete_when_run_dir_cannot_be_removed(self):
        run_dir = self.life.chats.folder("c") / "run"
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "locked.log").write_text("busy", encoding="utf-8")

        with mock.patch("shutil.rmtree", side_effect=lambda *a, **k: None):
            with self.assertRaises(Problem) as ctx:
                self.life.chat_change("c", "rewind", seq=self.second)

        self.assertEqual(ctx.exception.code, "rewind_incomplete")
        # Transcript must remain untouched when rewind fails.
        seqs = [r["seq"] for r in self.life.chats.read("c")]
        self.assertIn(self.second, seqs)

    def test_rewind_rejects_without_closing_session_when_wait_times_out(self):
        fake_session = mock.MagicMock()
        self.life.sessions["c"] = fake_session
        with mock.patch.object(self.life, "_wait_chat_idle", return_value=False):
            with self.assertRaises(Problem) as ctx:
                self.life.chat_change("c", "rewind", seq=self.second)

        self.assertEqual(ctx.exception.code, "rewind_incomplete")
        fake_session.close.assert_not_called()
        self.assertIs(self.life.sessions.get("c"), fake_session)
        seqs = [r["seq"] for r in self.life.chats.read("c")]
        self.assertIn(self.second, seqs)

    def test_wait_chat_idle_escalates_to_force_stop_at_half_timeout(self):
        self.life.busy.add("c")
        stop_calls = []

        def fake_stop(chat, *, hold=False, force=False):
            stop_calls.append((chat, hold, force))
            if force:
                with self.life._ready:
                    self.life.busy.discard(chat)
                    self.life._ready.notify_all()
            return {"stopped": True}

        with mock.patch.object(self.life, "stop", side_effect=fake_stop):
            settled = self.life._wait_chat_idle("c", timeout=0.12)

        self.assertTrue(settled)
        self.assertEqual(stop_calls, [("c", True, True)])


if __name__ == "__main__":
    unittest.main()

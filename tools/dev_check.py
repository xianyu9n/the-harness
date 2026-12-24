"""Unified local and CI verification entrypoint for The Harness & Ghost Bot.

Single source of truth for offline check groups so local contributors and
`.github/workflows/checks.yml` run the exact same commands across Windows,
macOS, and Linux.

Examples:
    python tools/dev_check.py                         # default pre-PR suite
    python tools/dev_check.py --only lint core        # fast targeted subset
    python tools/dev_check.py --only agent packages   # agent + package boundary checks
    python tools/dev_check.py --list                  # list available check groups
"""

from __future__ import annotations

import argparse
import glob
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent

# Packages that currently satisfy `python tools/check.py` (strict harness.sdk boundary).
# Kept here as a ratchet so none of these packages regress while remaining legacy
# direct imports in `agent` and `app` are migrated to `harness.sdk`.
CLEAN_PACKAGES: tuple[str, ...] = (
    "acp",
    "avatar",
    "browser",
    "computer",
    "dingtalk",
    "discord",
    "email",
    "eval",
    "external-agents",
    "feishu",
    "github",
    "local-models",
    "matrix",
    "mcp-example",
    "mcp-server",
    "perception",
    "qq",
    "slack",
    "telegram",
    "watch",
    "workspace",
)

CORE_TESTS: tuple[str, ...] = (
    "test_frontend_recovery",
    "test_packages",
    "test_cli",
    "test_model_attribution",
    "test_configuration_recovery",
    "test_package_recovery",
    "test_package_dependency_recovery",
    "test_package_source_recovery",
    "test_environment_recovery",
    "test_session_recovery",
    "test_provider_feedback",
    "test_cli_prepare",
    "test_release_notes",
    "test_channel",
    "test_dev_check",
    "test_readme_packages_sync",
    "test_starter_examples",
    "test_host_path",
    "test_user_env",
    "test_repo_package_ranges",
    "test_community_locales",
    "test_sse_dataless_events_and_annotations",
    "test_model_transient_retry",
    "test_openai_responses",
    "test_taskrun_out_program_guard_and_verify_cancel",
    "test_kernel_crash_recovery",
    "test_kernel_process_cleanup",
    "test_host_tool_validation",
    "test_registry_sync",
    "test_output_token_defaults_and_truncation",
    "test_catalog_reasoning_effort",
    "test_ui_plugin_hooks",
    "test_error_traceback_and_none_content",
    "test_avatar_package",
    "test_v2_m2_integration",
    "test_v2_m3_integration",
    "test_maintainer_digest",
)

AGENT_CONTRACT_TESTS: tuple[str, ...] = (
    "test_agent_package_layout",
    "test_agent_self_healing",
    "test_atomic_stop_and_interruption",
    "test_background_maintenance_lane",
    "test_approval_place_scope",
    "test_initial_orientation_isolation",
    "test_commons_ergonomics_and_safety",
    "test_commons_reaction_state",
    "test_commons_member_cleanup",
    "test_memory_usage_stats",
    "test_memory_full_consolidation_deadlock",
    "test_memory_blackboard_phase1a",
    "test_memory_blackboard_phase1b",
    "test_memory_blackboard_phase2",
    "test_bt_behavior_skill_guard",
    "test_bt_dynamics_and_modulated_selection",
    "test_world_novelty_coalescing_and_contagion",
    "test_oneshot_solidify_and_blank_maintenance",
    "test_unified_world_embodiment_and_tree_upgrade",
    "test_world_engine_and_space_emergence",
    "test_runtime_wakeup_closure_and_auto_upgrade",
    "test_agent_world_closed_loop",
    "test_world_engine_theorem1",
    "test_dynamics_theorem2_equilibrium",
    "test_modulated_tree_dispatcher",
    "test_modulated_autonomous_dispatch",
    "test_skill_direct_dispatch_authority",
    "test_evolution_settlement",
    "test_evolution_operators",
    "test_evolution_closure_invariants",
    "test_milestone5_event_settlement",
    "test_milestone5_zero_polling_loop",
    "test_milestone5_contract_migration",
    "test_solidify_reflex_guards",
    "test_cooldown_scope_and_waiting_release",
    "test_departure_suspension",
    "test_tree_evolve_target_alias",
    "test_bt_default_growth_protocol",
    "test_cdl_phase1_mvp",
    "test_cdl_phase2_receipt_and_holes",
    "test_cdl_phase3_growth_and_audit",
    "test_cdl_codec",
    "test_cdl_soundness_hardening",
    "test_cdl_declarative_self_awareness",
    "test_before_stop_bt_hook",
    "test_agent_automaton_tier1",
    "test_agent_automaton_providers_and_caps",
    "test_agent_automaton_acp_tier2",
    "test_acp_hook_idle_settled_and_bridge",
    "test_acp_error_teardown_recovery",
    "test_cli_thinking",
    "test_folder_watcher_windows_parity",
    "test_agent_window_spawning",
    "test_commons_room_read_position",
    "test_commons_reaction_bursts",
    "test_handoff_silent_delivery_receipt",
    "test_context_lightening_experience_and_taskboard",
    "test_feeds_html_cleanup_and_discovery",
    "test_feeds_article_reader",
    "test_unified_self_last_mile_live_visibility",
    "test_unified_self_continuity",
    "test_commons_unicode_room_creation",
    "test_commons_room_and_message_mgmt",
    "test_calendar_summary_pending_and_spend",
    "test_calendar_repeat_local_time",
    "test_tree_restore_stats_and_match_value",
    "test_maintenance_scoped_eviction_readback_and_preview",
    "test_scope_readonly_shell_hardening",
    "test_l4_approval_spoof_and_shell_classification",
    "test_app_host_path_and_symlink_safety",
    "test_app_terminal_shell",
    "test_host_persistent_preview",
    "test_tree_git_option_injection",
    "test_skill_tree_share_import",
    "test_windows_isolation_and_codex_mcp_approval",
    "test_acp_codex_binary_and_update",
    "test_auto_title_fixes",
    "test_bt_skill_waiting_protocol",
    "test_affinity_reservoir_example",
    "test_identity_model_defaults_ssot",
    "test_identity_optimize_ssot",
    "test_digest_skill_example",
    "test_chats_sqlite_lock_resilience",
    "test_github_bt_repo_responder",
    "test_antigravity_acp_host_bridge",
    "test_consolidation_anti_bloat",
    "test_multi_project_rules",
    "test_per_bot_access_policy",
    "test_persist_tool_commentary",
    "test_channel_owner_commands",
    "test_space_processtree_lifecycle",
    "test_external_agent_processtree",
    "test_remaining_processtree_callsites",
    "test_global_skill_catalog",
    "test_world_kernel",
    "test_open_objects",
    "test_v2_m1_integration",
    "test_v2_seed_objects",
    "test_v2_tree_first_world_loop",
    "test_v2_runtime_world_wiring",
    "test_v2_m4_integration",
    "test_v2_world_substrate",
    "test_v2_event_topology",
    "test_v2_objective_broadcast",
    "test_v2_kernel_dag_gate",
    "test_v2_wave1_integration",
    "test_interrupt_and_rewind_races",
)

WINDOWS_CORE_TESTS: tuple[str, ...] = (
    "test_packages",
    "test_cli",
    "test_package_source_recovery",
    "test_cli_prepare",
    "test_release_notes",
    "test_channel",
    "test_dev_check",
    "test_readme_packages_sync",
    "test_starter_examples",
    "test_atomic_io",
    "test_host_path",
    "test_user_env",
    "test_repo_package_ranges",
    "test_sse_dataless_events_and_annotations",
    "test_model_transient_retry",
    "test_openai_responses",
    "test_taskrun_out_program_guard_and_verify_cancel",
    "test_kernel_crash_recovery",
    "test_kernel_process_cleanup",
    "test_folder_watcher_windows_parity",
    "test_windows_hidden_subprocesses",
    "test_windows_isolation_and_codex_mcp_approval",
    "test_acp_codex_binary_and_update",
    "test_app_host_path_and_symlink_safety",
    "test_app_terminal_shell",
    "test_host_persistent_preview",
    "test_l4_approval_spoof_and_shell_classification",
    "test_tree_git_option_injection",
    "test_maintenance_scoped_eviction_readback_and_preview",
    "test_host_tool_validation",
    "test_registry_sync",
    "test_bt_skill_waiting_protocol",
    "test_affinity_reservoir_example",
    "test_output_token_defaults_and_truncation",
    "test_chats_sqlite_lock_resilience",
    "test_ui_plugin_hooks",
    "test_error_traceback_and_none_content",
    "test_antigravity_acp_host_bridge",
    "test_avatar_package",
    "test_space_processtree_lifecycle",
    "test_maintainer_digest",
    "test_interrupt_and_rewind_races",
)

AGENT_PYTHONPATH_PARTS: tuple[str, ...] = (
    "src",
    "packages/agent",
    "packages/app",
    "packages/avatar",
    "packages/external-agents",
    "packages/workspace",
    "tests",
)

DEFAULT_GROUPS: tuple[str, ...] = ("lint", "core", "js", "agent", "packages", "pr")
ALL_GROUPS: tuple[str, ...] = ("lint", "core", "js", "agent", "packages", "windows-core", "pr")


def build_pythonpath(root: Path = ROOT, existing: str | None = None, sep: str = os.pathsep) -> str:
    """Return a cross-platform PYTHONPATH for worktree-local imports."""
    parts = [str(root / rel) for rel in AGENT_PYTHONPATH_PARTS]
    if existing:
        parts.extend(p for p in existing.split(sep) if p and p not in parts)
    return sep.join(parts)


def js_test_files(root: Path = ROOT) -> list[str]:
    """Return sorted relative JS test file paths for `node --test`."""
    found = sorted(glob.glob(str(root / "packages/app/ui/static/js/*.test.mjs")))
    found.extend(sorted(glob.glob(str(root / "packages/avatar/tests/*.test.mjs"))))
    found.extend(sorted(glob.glob(str(root / "plugins/*/tests/*.test.mjs"))))
    md_test = root / "tests/markdown.test.mjs"
    if md_test.is_file():
        found.append(str(md_test))
    return [os.path.relpath(p, root) for p in found]


def _run(cmd: list[str], *, env: dict[str, str] | None = None, cwd: Path = ROOT) -> int:
    print(f"+ {' '.join(cmd)}", flush=True)
    proc = subprocess.run(cmd, cwd=cwd, env=env)
    return proc.returncode


def run_group(group: str, *, base: str = "origin/main", root: Path = ROOT, verbose: bool = False) -> int:
    py = sys.executable
    base_env = dict(os.environ)
    base_env.pop("OPENROUTER_API_KEY", None)

    if group == "lint":
        return _run([py, "-m", "ruff", "check", "--isolated", "--select", "E9,F63,F7", "src", "tests", "tools"],
                    env=base_env, cwd=root)

    if group == "core":
        env = {**base_env, "PYTHONPATH": build_pythonpath(root, base_env.get("PYTHONPATH"))}
        cmd = [py, "-m", "unittest"]
        if verbose:
            cmd.append("-v")
        cmd.extend(CORE_TESTS)
        return _run(cmd, env=env, cwd=root)

    if group == "agent":
        env = {**base_env, "PYTHONPATH": build_pythonpath(root, base_env.get("PYTHONPATH"))}
        cmd = [py, "-m", "unittest"]
        if verbose:
            cmd.append("-v")
        cmd.extend(AGENT_CONTRACT_TESTS)
        return _run(cmd, env=env, cwd=root)

    if group == "windows-core":
        env = {**base_env, "PYTHONPATH": build_pythonpath(root, base_env.get("PYTHONPATH"))}
        cmd = [py, "-m", "unittest"]
        if verbose:
            cmd.append("-v")
        cmd.extend(WINDOWS_CORE_TESTS)
        return _run(cmd, env=env, cwd=root)

    if group == "js":
        files = js_test_files(root)
        if not files:
            print("No JS test files found.", file=sys.stderr)
            return 1
        node = os.environ.get("HARNESS_TEST_NODE") or "node"
        env = {**base_env, "HARNESS_TEST_PYTHON": base_env.get("HARNESS_TEST_PYTHON") or py}
        return _run([node, "--test", *files], env=env, cwd=root)

    if group == "packages":
        env = {**base_env, "PYTHONPATH": build_pythonpath(root, base_env.get("PYTHONPATH"))}
        return _run([py, "tools/check.py", *CLEAN_PACKAGES], env=env, cwd=root)

    if group == "pr":
        return _run([py, "tools/release.py", "check-pr", "--base", base], env=base_env, cwd=root)

    print(f"Unknown check group: {group!r}. Available: {', '.join(ALL_GROUPS)}", file=sys.stderr)
    return 2


def describe_groups(root: Path = ROOT) -> dict[str, object]:
    return {
        "default_groups": list(DEFAULT_GROUPS),
        "all_groups": list(ALL_GROUPS),
        "clean_packages": list(CLEAN_PACKAGES),
        "core_tests": list(CORE_TESTS),
        "agent_contract_tests": list(AGENT_CONTRACT_TESTS),
        "windows_core_tests": list(WINDOWS_CORE_TESTS),
        "js_tests": js_test_files(root),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run local or CI verification groups for The Harness.")
    parser.add_argument(
        "--only",
        nargs="+",
        choices=ALL_GROUPS,
        help="Run only the named check groups (default: lint core js agent packages pr).",
    )
    parser.add_argument("--base", default="origin/main", help="Git base ref for `pr` change-note check.")
    parser.add_argument("--no-pr", action="store_true", help="Skip the `pr` group when running defaults.")
    parser.add_argument("-v", "--verbose", action="store_true", help="Verbose unittest output.")
    parser.add_argument("--list", action="store_true", help="List available check groups and exit.")
    parser.add_argument("--json", action="store_true", help="Output JSON (with --list).")
    args = parser.parse_args(argv)

    if args.list:
        info = describe_groups(ROOT)
        if args.json:
            print(json.dumps(info, indent=2))
        else:
            print("Default groups:", ", ".join(DEFAULT_GROUPS))
            print(f"  lint:         ruff E9,F63,F7 on src, tests, tools")
            print(f"  core:         {len(CORE_TESTS)} core/recovery/contract test modules")
            print(f"  js:           {len(info['js_tests'])} Node.js frontend test files")
            print(f"  agent:        {len(AGENT_CONTRACT_TESTS)} Ghost Bot/agent contract test modules")
            print(f"  packages:     {len(CLEAN_PACKAGES)} clean packages via tools/check.py")
            print(f"  windows-core: {len(WINDOWS_CORE_TESTS)} Windows-safe core & isolation test modules")
            print(f"  pr:           tools/release.py check-pr --base {args.base}")
        return 0

    groups = list(args.only) if args.only else [g for g in DEFAULT_GROUPS if not (args.no_pr and g == "pr")]
    for group in groups:
        print(f"\n=== [{group}] ===", flush=True)
        rc = run_group(group, base=args.base, root=ROOT, verbose=args.verbose)
        if rc != 0:
            print(f"\nCheck group '{group}' failed (exit {rc}).", file=sys.stderr)
            return rc
    print(f"\nAll check groups passed: {', '.join(groups)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

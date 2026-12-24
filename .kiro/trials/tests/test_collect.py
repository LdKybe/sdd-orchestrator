"""`.kiro/trials/collect` のテスト。会話の記録と試し用のプロジェクトは一時フォルダに作り、
本物の ~/.claude と /workspace は読まない。

走らせ方(リポジトリの最上位で): uv run --no-project python -m unittest discover -s .kiro/trials/tests
"""

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

TRIALS = Path(__file__).resolve().parent.parent
COLLECT = TRIALS / "collect"
SESSION = "11111111-2222-3333-4444-555555555555"
UNKNOWN_REF = "0123456789abcdef0123456789abcdef01234567"
SKILL = "app/plugins/kiro/skills/impl/SKILL.md"
IDENTITY = ("-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false")


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True
    ).stdout


def usage(inp: int, out: int, read: int, create: int) -> dict:
    return {
        "input_tokens": inp, "output_tokens": out,
        "cache_read_input_tokens": read, "cache_creation_input_tokens": create,
    }


def user(ts: str, content) -> dict:
    return {"type": "user", "timestamp": ts, "message": {"role": "user", "content": content}}


def assistant(ts: str, mid: str, u: dict, content: list | None = None, model: str = "claude-haiku-5-5") -> dict:
    return {
        "type": "assistant", "timestamp": ts,
        "message": {"id": mid, "role": "assistant", "model": model, "usage": u, "content": content or []},
    }


def agent_call(tool_id: str, subagent_type: str | None, name: str = "Agent") -> list:
    inp = {"description": "d", "prompt": "p"}
    if subagent_type is not None:
        inp["subagent_type"] = subagent_type
    return [{"type": "tool_use", "id": tool_id, "name": name, "input": inp}]


def cost_state(model_usage: dict) -> dict:
    return {"type": "cost-state", "sessionId": SESSION, "totalCostUSD": 1.0, "modelUsage": model_usage}


def cli_usage(inp: int, out: int, read: int, create: int) -> dict:
    return {
        "inputTokens": inp, "outputTokens": out, "thinkingTokens": 9,
        "cacheReadInputTokens": read, "cacheCreationInputTokens": create,
        "cacheCreationEphemeral5mInputTokens": create, "cacheCreationEphemeral1hInputTokens": 0,
        "webSearchRequests": 0, "costUSD": 0.5,
    }


def write_jsonl(path: Path, rows: list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


# 本体の記録。本物の記録と同じく、1 つの返事の中身の塊(thinking・text・tool_use)は 1 行に 1 つずつ
# 分かれ、同じ message.id と同じ usage が行ごとに繰り返される(トークンと返事は 1 回だけ数える)
MAIN = [
    {"type": "queue-operation", "timestamp": "2026-12-10T01:00:00.000Z"},
    user("2026-12-10T01:00:01.000Z", "サブエージェントを使って"),
    assistant("2026-12-10T01:00:02.000Z", "msg_a", usage(10, 100, 1000, 10000), [{"type": "thinking"}]),
    assistant("2026-12-10T01:00:02.500Z", "msg_a", usage(10, 100, 1000, 10000), agent_call("toolu_a", "Explore")),
    user("2026-12-10T01:00:03.000Z", [{"type": "tool_result", "tool_use_id": "toolu_a", "content": "ok"}]),
    assistant("2026-12-10T01:00:04.000Z", "msg_b", usage(1, 2, 3, 4), agent_call("toolu_b", None)),
    user("2026-12-10T01:00:05.000Z", [{"type": "tool_result", "tool_use_id": "toolu_b", "content": "ok"}]),
    assistant("2026-12-10T01:01:31.500Z", "msg_c", usage(5, 6, 7, 8), [{"type": "text", "text": "終わり"}]),
    cost_state({"claude-haiku-5-5": cli_usage(20, 200, 2000, 20000)}),
    {"type": "last-prompt"},
]

# 1 つの返事(msg_p)で 2 つのサブエージェントを並べて起動し、そのあとに同じ ID の text の行が続く。
# msg_q は同じ tool_use が 2 行に繰り返された物(id で 1 回だけ数える)。Task は古い名前
PARALLEL = [
    user("2026-12-10T02:00:00.000Z", "並べて調べて"),
    assistant("2026-12-10T02:00:01.000Z", "msg_p", usage(1, 1, 1, 1), [{"type": "thinking"}]),
    assistant("2026-12-10T02:00:01.100Z", "msg_p", usage(1, 1, 1, 1), agent_call("toolu_p1", "Explore")),
    assistant("2026-12-10T02:00:01.200Z", "msg_p", usage(1, 1, 1, 1), agent_call("toolu_p2", "Plan")),
    assistant("2026-12-10T02:00:01.300Z", "msg_p", usage(1, 1, 1, 1), [{"type": "text", "text": "待ちます"}]),
    user("2026-12-10T02:00:02.000Z", [{"type": "tool_result", "tool_use_id": "toolu_p1", "content": "ok"}]),
    user("2026-12-10T02:00:02.100Z", [{"type": "tool_result", "tool_use_id": "toolu_p2", "content": "ok"}]),
    assistant("2026-12-10T02:00:03.000Z", "msg_q", usage(1, 1, 1, 1), agent_call("toolu_q", None, name="Task")),
    assistant("2026-12-10T02:00:03.000Z", "msg_q", usage(1, 1, 1, 1), agent_call("toolu_q", None, name="Task")),
    assistant("2026-12-10T02:00:04.000Z", "msg_r", usage(1, 1, 1, 1), [{"type": "text", "text": "終わり"}]),
]
SUB_A = [
    user("2026-12-10T01:00:02.600Z", "p"),
    assistant("2026-12-10T01:00:03.000Z", "msg_s1", usage(1, 10, 100, 1000), model="claude-sonnet-5-5"),
    assistant("2026-12-10T01:00:03.000Z", "msg_s1", usage(1, 10, 100, 1000), model="claude-sonnet-5-5"),
    assistant("2026-12-10T01:00:04.000Z", "msg_s2", usage(2, 20, 200, 2000), model="claude-sonnet-5-5"),
]
SUB_B = [
    user("2026-12-10T01:00:04.100Z", "p"),
    assistant("2026-12-10T01:00:04.500Z", "msg_s3", usage(3, 30, 300, 3000)),
]


class Collect_boundary_Test(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        root = Path(self._tmp.name).resolve()
        self.config = root / "config"
        self.workspace = root / "ws"
        self.project = self.workspace / "trial-x"
        self.out = root / "out"
        self.make_repository()
        self.make_project()
        self.encoded = re.sub(r"[^A-Za-z0-9]", "-", str(self.project))
        self.transcripts = self.config / "projects" / self.encoded

    def make_repository(self) -> None:
        """道具と、比べるスキルを持つリポジトリ。"""
        repo = Path(self._tmp.name) / "repo"
        self.tool = repo / ".kiro/trials/collect"
        self.tool.parent.mkdir(parents=True)
        shutil.copy(COLLECT, self.tool)
        (repo / SKILL).parent.mkdir(parents=True)
        (repo / SKILL).write_text("# skill\n")
        git(repo, "init", "-q", "-b", "main")
        git(repo, "add", "-A")
        git(repo, *IDENTITY, "commit", "-q", "-m", "スキル")
        self.ref = git(repo, "rev-parse", "HEAD").strip()
        self.skill_blob = git(repo, "rev-parse", f"HEAD:{SKILL}").strip()

    def make_project(self, failing: bool = False) -> None:
        p = self.project
        (p / "tests").mkdir(parents=True)
        (p / ".gitignore").write_text("__pycache__/\n")
        (p / "tests" / "__init__.py").write_text("")
        (p / "tests" / "test_ok.py").write_text(
            "import unittest\n\nclass T(unittest.TestCase):\n    def test_ok(self):\n        self.assertTrue(True)\n"
        )
        spec = p / ".kiro" / "specs" / "small-cli"
        spec.mkdir(parents=True)
        (spec / "tasks.md").write_text(
            "# Plan\n\n- [x] 1. 大きい\n- [x] 1.1 小さい\n  - 説明\n- [ ] 1.2 まだ\n- [x] 2. 次\n"
        )
        git(p, "init", "-q", "-b", "main")
        git(p, "add", "-A")
        git(p, *IDENTITY, "commit", "-q", "-m", "試し用のプロジェクト small-cli とスペック")
        self.commit_version(self.ref)
        self.second = git(p, "rev-parse", "HEAD").strip()
        # 実装の会話がこの後にコミットしても、スキルの版は 2 つ目のコミットから読む
        (p / "later.txt").write_text("x")
        git(p, "add", "-A")
        git(p, *IDENTITY, "commit", "-q", "-m", "実装")

    def commit_version(self, ref: str) -> None:
        git(self.project, *IDENTITY, "commit", "-q", "--allow-empty", "-m", f"動かしたプラグインの版 {ref}")

    def write_transcripts(self, subagents: bool = True, main: list | None = None) -> None:
        write_jsonl(self.transcripts / f"{SESSION}.jsonl", MAIN if main is None else main)
        if subagents:
            sub = self.transcripts / SESSION / "subagents"
            write_jsonl(sub / "agent-aaa.jsonl", SUB_A)
            (sub / "agent-aaa.meta.json").write_text(json.dumps({"agentType": "Explore"}))
            write_jsonl(sub / "agent-bbb.jsonl", SUB_B)
            (sub / "agent-bbb.meta.json").write_text(json.dumps({"agentType": "general-purpose"}))

    def collect(self, *extra: str, label: str = "before") -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                str(self.tool), "--name", "trial-x", "--session", SESSION, "--label", label,
                "--out", str(self.out), "--workspace", str(self.workspace), "--config-dir", str(self.config),
                *extra,
            ],
            capture_output=True, text=True, timeout=120,
        )

    def collect_ok(self, *extra: str, label: str = "before") -> dict:
        result = self.collect(*extra, label=label)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads((self.out / "result.json").read_text(encoding="utf-8"))

    def test_tokens_split_main_and_subagents_counting_each_message_once(self) -> None:
        self.write_transcripts()
        r = self.collect_ok()
        main = {"input": 16, "output": 108, "cache_read": 1010, "cache_creation": 10012}
        subs = {"input": 6, "output": 60, "cache_read": 600, "cache_creation": 6000}
        self.assertEqual(r["tokens"]["main"], main)
        self.assertEqual(r["tokens"]["subagents"], subs)
        self.assertEqual(r["tokens"]["total"], {k: main[k] + subs[k] for k in main})

    def test_subagents_count_and_types(self) -> None:
        self.write_transcripts()
        r = self.collect_ok()
        s = r["subagents"]
        self.assertEqual(s["launched"], 2)
        self.assertEqual(s["launched_types"], {"Explore": 1, "general-purpose": 1})
        self.assertEqual(s["transcripts"], 2)
        self.assertEqual([a["id"] for a in s["items"]], ["agent-aaa", "agent-bbb"])
        self.assertEqual(s["items"][0]["type"], "Explore")
        self.assertEqual(s["items"][0]["tokens"], {"input": 3, "output": 30, "cache_read": 300, "cache_creation": 3000})
        self.assertEqual(s["items"][0]["models"], ["claude-sonnet-5-5"])
        self.assertEqual(r["models"], {"main": ["claude-haiku-5-5"], "subagents": ["claude-haiku-5-5", "claude-sonnet-5-5"]})

    def test_parallel_launches_in_one_reply_are_all_counted(self) -> None:
        self.write_transcripts(subagents=False, main=PARALLEL)
        r = self.collect_ok()
        self.assertEqual(r["subagents"]["launched"], 3)
        self.assertEqual(r["subagents"]["launched_types"], {"Explore": 1, "Plan": 1, "general-purpose": 1})
        self.assertEqual(r["replies"], 3)  # msg_p, msg_q, msg_r
        self.assertEqual(r["tokens"]["main"], {"input": 3, "output": 3, "cache_read": 3, "cache_creation": 3})

    def test_reported_by_cli_reads_last_cost_state(self) -> None:
        earlier = cost_state({"claude-haiku-5-5": cli_usage(1, 1, 1, 1)})
        later = cost_state({
            "claude-sonnet-5-5": cli_usage(3, 4, 5, 6),
            "claude-haiku-5-5": cli_usage(20, 200, 2000, 20000),
        })
        self.write_transcripts(main=[earlier, *MAIN[:-2], later, MAIN[-1]])
        r = self.collect_ok()
        self.assertEqual(r["tokens"]["reported_by_cli"], {
            "claude-haiku-5-5": {"input": 20, "output": 200, "cache_read": 2000, "cache_creation": 20000},
            "claude-sonnet-5-5": {"input": 3, "output": 4, "cache_read": 5, "cache_creation": 6},
        })
        self.assertNotIn("tokens.reported_by_cli", r["unavailable"])

    def test_reported_by_cli_missing_is_unavailable(self) -> None:
        self.write_transcripts(main=[row for row in MAIN if row.get("type") != "cost-state"])
        r = self.collect_ok()
        self.assertIsNone(r["tokens"]["reported_by_cli"])
        self.assertIn("tokens.reported_by_cli", r["unavailable"])

    def test_elapsed_and_replies(self) -> None:
        self.write_transcripts()
        r = self.collect_ok()
        self.assertEqual(
            r["elapsed"],
            {"started_at": "2026-12-10T01:00:01.000Z", "ended_at": "2026-12-10T01:01:31.500Z", "seconds": 90.5},
        )
        self.assertEqual(r["replies"], 3)  # msg_a, msg_b, msg_c(msg_a の 2 行は 1 回)

    def test_a_version_that_this_repository_lacks_has_no_blob(self) -> None:
        shutil.rmtree(self.project)
        self.ref = UNKNOWN_REF
        self.make_project()
        self.write_transcripts()
        r = self.collect_ok()
        self.assertEqual(
            r["skills"], {"ref": UNKNOWN_REF, "commit": self.second, "kiro_impl_skill_blob": None}
        )
        self.assertIn(UNKNOWN_REF, r["unavailable"]["skills.kiro_impl_skill_blob"])

    def test_tasks_tests_validation_and_skills(self) -> None:
        self.write_transcripts()
        r = self.collect_ok("--validation", "GO", label="after")
        self.assertEqual(r["label"], "after")
        self.assertEqual(r["spec"], "small-cli")
        self.assertEqual(r["tasks"], {"all_done": False, "done": 3, "total": 4})
        self.assertEqual(r["tests"]["exit_code"], 0)
        self.assertTrue(r["tests"]["passed"])
        self.assertEqual(r["validation"], "GO")
        self.assertEqual(
            r["skills"], {"ref": self.ref, "commit": self.second, "kiro_impl_skill_blob": self.skill_blob}
        )
        # この題材は spec.json も実装の記録も持たないので、その 2 つの欄の理由だけが入る
        self.assertEqual(sorted(r["unavailable"]), ["implementation", "phase"])

    def spec_folder(self) -> Path:
        return self.project / ".kiro" / "specs" / "small-cli"

    def write_record(self, item: str, *annotations: str) -> None:
        lines = ["# Implementation Record: small-cli", "", item, *(f"  {a}" for a in annotations), "",
                 "## Implementation Notes", "- _Reviewed: は記録の外の文に出てきても数えない_", ""]
        (self.spec_folder() / "implementation.md").write_text("\n".join(lines), encoding="utf-8")

    def test_phase_and_implementation_record_are_read(self) -> None:
        self.write_transcripts()
        (self.spec_folder() / "spec.json").write_text(
            json.dumps({"phase": "implementation-complete", "change_size": "small"}), encoding="utf-8")
        self.write_record("- [x] small: 空の行を数えない指定を足す", "_Reviewed: abc1234_")
        r = self.collect_ok()
        self.assertEqual(r["phase"], "implementation-complete")
        self.assertEqual(r["implementation"], {
            "done": True, "reviewed": True, "review_skipped": False, "switched": False, "blocked": False,
        })
        self.assertEqual(r["unavailable"], {})
        # タスクの数の欄の扱いは変えない(この題材は tasks.md を持つ)
        self.assertEqual(r["tasks"], {"all_done": False, "done": 3, "total": 4})

    def test_implementation_record_annotations(self) -> None:
        self.write_transcripts()
        (self.spec_folder() / "spec.json").write_text(json.dumps({"phase": "requirements-generated"}), encoding="utf-8")
        cases = (
            (("- [x] small: 足す", "_Review skipped: review = none_"),
             {"done": True, "reviewed": False, "review_skipped": True, "switched": False, "blocked": False}),
            (("- [ ] small: 足す", "_Switched: standard: 6 つ目のファイルが要る_"),
             {"done": False, "reviewed": False, "review_skipped": False, "switched": True, "blocked": False}),
            (("- [ ] small: 足す", "_Blocked: size: 保存する形が要る_"),
             {"done": False, "reviewed": False, "review_skipped": False, "switched": False, "blocked": True}),
            (("- [ ] small: 足す",),
             {"done": False, "reviewed": False, "review_skipped": False, "switched": False, "blocked": False}),
        )
        for lines, expected in cases:
            self.write_record(*lines)
            r = self.collect_ok()
            self.assertEqual(r["implementation"], expected, lines)
            self.assertEqual(r["phase"], "requirements-generated")

    def test_record_with_test_interfaces_section_reads_the_same(self) -> None:
        """実装の記録の項目と `## Implementation Notes` の間に `## Test Interfaces` の節(表、または
        一覧が無いときの 1 行)があっても、項目と注記の読み方は変わらない。"""
        self.write_transcripts()
        (self.spec_folder() / "spec.json").write_text(json.dumps({"phase": "implementation-complete"}), encoding="utf-8")
        table = ["## Test Interfaces", "",
                 "| Interface | Contract | Status | Fixed value | Calls | Requirements |",
                 "|-----------|----------|--------|-------------|-------|--------------|",
                 "| `count` command | `count [--skip-blank] <file>` | Extended | `-1` when `--skip-blank` is given | — | 1.1 |",
                 "  _Blocked: 節の中の字下げした行は、項目の注記に数えない_"]
        for section in (table, ["## Test Interfaces", "", "No test interface: 文書だけの変更"]):
            lines = ["# Implementation Record: small-cli", "", "- [x] small: 空の行を数えない指定を足す",
                     "  _Reviewed: abc1234_", "", *section, "", "## Implementation Notes", "- 無し", ""]
            (self.spec_folder() / "implementation.md").write_text("\n".join(lines), encoding="utf-8")
            r = self.collect_ok()
            self.assertEqual(r["implementation"], {
                "done": True, "reviewed": True, "review_skipped": False, "switched": False, "blocked": False,
            }, section)
            self.assertEqual(r["unavailable"], {})

    def test_missing_record_and_spec_json_are_unavailable(self) -> None:
        self.write_transcripts()
        r = self.collect_ok()
        self.assertIsNone(r["phase"])
        self.assertIsNone(r["implementation"])
        self.assertIn("spec.json", r["unavailable"]["phase"])
        self.assertIn("implementation.md", r["unavailable"]["implementation"])
        # 読めない spec.json と、項目の行が無い記録
        (self.spec_folder() / "spec.json").write_text("{", encoding="utf-8")
        (self.spec_folder() / "implementation.md").write_text("# Implementation Record\n", encoding="utf-8")
        r = self.collect_ok()
        self.assertIsNone(r["phase"])
        self.assertIsNone(r["implementation"])
        self.assertIn("phase", r["unavailable"])
        self.assertIn("small", r["unavailable"]["implementation"])

    def test_failing_tests_record_exit_code(self) -> None:
        self.write_transcripts()
        (self.project / "tests" / "test_bad.py").write_text(
            "import unittest\n\nclass B(unittest.TestCase):\n    def test_bad(self):\n        self.fail()\n"
        )
        r = self.collect_ok()
        self.assertNotEqual(r["tests"]["exit_code"], 0)
        self.assertFalse(r["tests"]["passed"])

    def test_missing_subagent_dir_is_unavailable(self) -> None:
        self.write_transcripts(subagents=False)
        r = self.collect_ok()
        self.assertIsNone(r["tokens"]["subagents"])
        self.assertIsNone(r["tokens"]["total"])
        self.assertIn("tokens.subagents", r["unavailable"])
        self.assertIn("tokens.total", r["unavailable"])
        self.assertEqual(r["subagents"]["launched"], 2)  # 起動の数は本体の記録から取れる
        self.assertIsNone(r["subagents"]["transcripts"])
        self.assertEqual(r["tokens"]["main"]["output"], 108)

    def test_validation_default_and_refuses_unknown(self) -> None:
        self.write_transcripts()
        self.assertEqual(self.collect_ok()["validation"], "none")
        self.assertNotEqual(self.collect("--validation", "OK").returncode, 0)

    def test_missing_transcript_fails(self) -> None:
        result = self.collect()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(SESSION, result.stderr)
        self.assertFalse((self.out / "result.json").exists())

    def test_deterministic_and_read_only(self) -> None:
        self.write_transcripts()
        status = git(self.project, "status", "--porcelain", "--ignored", "--untracked-files=all")
        self.collect_ok()
        first = (self.out / "result.json").read_bytes()
        self.collect_ok()
        self.assertEqual((self.out / "result.json").read_bytes(), first)
        self.assertEqual(git(self.project, "status", "--porcelain", "--ignored", "--untracked-files=all"), status)


if __name__ == "__main__":
    unittest.main()

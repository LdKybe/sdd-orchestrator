"""Hook(PostToolUse の Write・Edit・MultiEdit)の入力から、返すものを決める。

返すものは、スペック spec-japanese-check の design.md の「Hook が返すもの」の表。
- 対象のスペックの直下の Markdown と質問のファイル: 一覧の言葉があれば、実装に入る前は 2、入った
  あとは 0 と知らせ。読み直しを受けていない対象の書類と未決の質問は、実装に入る前に 0 と知らせ
  (言葉もあれば 2 で両方)。
- spec.json: 書く前の中身で実装に入る前なら、読み直しを受けていないファイルを並べて 2。
- それ以外: 何も出さずに 0。

知らせは、追加の文脈(hookSpecificOutput.additionalContext)として標準出力に JSON で書く。
"""

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from kiro_spec import files
from kiro_spec.wording import documents, record
from kiro_spec.wording.record import RecordStore
from kiro_spec.wording.settings import Settings, read_settings
from kiro_spec.wording.words import find_words

WORDS_HEADER = (
    "言葉の一覧(.kiro/settings/wording.yaml)の言葉があります。言い換えて直してください"
    "(書いた内容は保存されています)。"
)
# {rule}: 読み直しの決まりのファイル(_rule)
NOT_REVIEWED = (
    "まだ読み直しを受けていません。利用者に知らせる前に、{rule} の読み直しを受けてください。"
)
SPEC_BLOCKED = (
    "まだ読み直しを受けていないファイルがあります。{rule} の"
    "読み直しを受けるまで、この段階を仕上げないでください(書いた内容は保存されています)。"
)
WORDS_NOTICE = (
    "言葉の一覧(.kiro/settings/wording.yaml)の言葉があります(実装中なので知らせだけです)。"
)
# 読み直しの決まり。プロジェクトに前の版の写しが残っていても、いつもプラグインの物を示す
PLUGIN_RULE = Path(__file__).resolve().parents[3] / "rules" / "wording-review.md"


@dataclass
class HookResult:
    code: int = 0
    stdout: str = ""
    stderr: str = ""


def run_hook(text: str, environ: Mapping[str, str], store: RecordStore) -> HookResult:
    """Hook の入力の文字列から、出す物と終了コードを決める(記録は書かない)。"""
    data = _json(text)
    tool_input = data.get("tool_input") if isinstance(data, dict) else None
    file_path = tool_input.get("file_path") if isinstance(tool_input, dict) else None
    if not isinstance(file_path, str) or not file_path:
        return HookResult()
    project = _project(data, environ)
    path = Path(file_path)
    relative = relative_to(project / path, project)  # 絶対パスなら、つないでもそのまま
    if relative is None:
        return HookResult()
    spec_json = _spec_json(relative)
    if spec_json is not None:
        return _spec_json_written(project, spec_json, data.get("tool_response"), store)
    found = documents.locate(relative)
    if found is None:
        return HookResult()
    return _document_written(project, *found, store)


def _spec_json_written(
    project: Path, name: str, response: object, store: RecordStore
) -> HookResult:
    folder = project / documents.SPECS_DIR / name
    spec = documents.read_spec_json(folder)
    if not documents.is_target(spec):
        return HookResult()
    if _in_implementation(_before(response, spec)):
        return HookResult()
    settings = read_settings(project)
    data = store.read(folder)
    missing = [
        key
        for key in documents.review_targets(folder, settings.documents)
        if not record.is_settled(data, key, documents.content_hash(folder / key))
    ]
    if not missing:
        return HookResult()
    blocked = SPEC_BLOCKED.format(rule=PLUGIN_RULE)
    lines = [blocked, *(f"- {documents.SPECS_DIR}/{name}/{key}" for key in missing)]
    return HookResult(code=2, stderr="\n".join(lines) + "\n")


def _document_written(project: Path, name: str, key: str, store: RecordStore) -> HookResult:
    folder = project / documents.SPECS_DIR / name
    spec = documents.read_spec_json(folder)
    if not documents.is_target(spec):
        return HookResult()
    settings = read_settings(project)
    file = f"{documents.SPECS_DIR}/{name}/{key}"
    words = _words(folder / key, file, settings)
    if _in_implementation(spec):
        return _notice([WORDS_NOTICE, *words]) if words else HookResult()
    not_reviewed = _not_reviewed(folder, key, settings, store)
    needed = NOT_REVIEWED.format(rule=PLUGIN_RULE)
    reviewed_line = [f"{file}: {needed}"] if not_reviewed else []
    if words:
        lines = [WORDS_HEADER, *words, *reviewed_line]
        return HookResult(code=2, stderr="\n".join(lines) + "\n")
    return _notice(reviewed_line) if reviewed_line else HookResult()


def _words(path: Path, file: str, settings: Settings) -> list[str]:
    lines = []
    for passage in documents.passages(path):
        where = f"{file}: {passage.field}" if passage.field else file
        for hit in find_words(passage.text, settings.words):
            word = hit.word
            lines.append(f"{where}:{hit.line}: 「{word.word}」→ {word.instead}({word.why})")
    return lines


def _not_reviewed(folder: Path, key: str, settings: Settings, store: RecordStore) -> bool:
    if key not in documents.review_targets(folder, settings.documents):
        return False
    digest = documents.content_hash(folder / key)
    return not record.is_settled(store.read(folder), key, digest)


def _notice(lines: list[str]) -> HookResult:
    output = {
        "hookSpecificOutput": {
            "hookEventName": "PostToolUse",
            "additionalContext": "\n".join(lines),
        }
    }
    text = json.dumps(
        output,
        ensure_ascii=False,  # pragma: no mutate: None も偽で、False と同じ結果になる
    )
    return HookResult(stdout=text + "\n")


def _in_implementation(spec: dict | None) -> bool:
    """タスクの承認か ready_for_implementation のどちらかが true なら、実装に入っている。"""
    if not isinstance(spec, dict):
        return False
    approvals = spec.get("approvals")
    tasks = approvals.get("tasks") if isinstance(approvals, dict) else None
    approved = isinstance(tasks, dict) and tasks.get("approved") is True
    return approved or spec.get("ready_for_implementation") is True


def _before(response: object, current: dict | None) -> dict | None:
    """書く前の spec.json。Hook の入力の originalFile(新しく書いたときは null)から読む。

    入力に書く前の中身が無いとき(読めないときも)は、今の中身で判定する。
    """
    if not isinstance(response, dict) or "originalFile" not in response:
        return current
    original = response["originalFile"]
    if original is None:
        return None
    parsed = _json(original) if isinstance(original, str) else None
    return parsed if isinstance(parsed, dict) else current


def _spec_json(relative: str) -> str | None:
    prefix = documents.SPECS_DIR + "/"
    if not relative.startswith(prefix):
        return None
    parts = relative[len(prefix) :].split("/")
    if len(parts) == 2 and parts[1] == documents.SPEC_FILE and documents.is_spec_name(parts[0]):
        return parts[0]
    return None


def _project(data: dict, environ: Mapping[str, str]) -> Path:
    cwd = data.get("cwd")
    return Path(
        environ.get("CLAUDE_PROJECT_DIR")
        or (cwd if isinstance(cwd, str) and cwd else None)
        or files.cwd()
    )


def _json(text: str) -> object:
    try:
        return json.loads(text)
    except ValueError:
        return None


def relative_to(path: Path, project: Path) -> str | None:
    """ファイルの、プロジェクトからの相対パス(`/` 区切り)。プロジェクトの外なら None。

    まず字面で比べ、合わなければシンボリックリンクを解いて比べる。
    """
    candidates = [
        (Path(os.path.normpath(path)), Path(os.path.normpath(project))),
        (files.real_path(path.parent) / path.name, files.real_path(project)),
    ]
    for candidate, root in candidates:
        try:
            return candidate.relative_to(root).as_posix()
        except ValueError:
            continue
    return None

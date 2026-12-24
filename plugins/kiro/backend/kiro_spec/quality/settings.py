"""品質の確かめの設定(`.kiro/settings/quality.yaml`)を読み、検査し、既定で埋める。書かない。

ファイルが無い・キーが無いときは既定の値で埋める(問題にしない)。値が決まった形でないときは、
既定の値に置き換えたうえで、問題の文(日本語)を返す。問題があるかどうかで合否を変えるのは、
呼ぶ側(runner)の役目。知らないキーは無視する(あとの版が足すキーで落ちないため)。
"""

from pathlib import Path, PurePosixPath

from kiro_spec import files, qa_yaml
from kiro_spec.quality import model
from kiro_spec.quality.model import (
    Loaded,
    Measure,
    Narrowing,
    Settings,
    Target,
    Tool,
)

VERSION = 1
# 読む上限。これを超えるのは別の物
MAX_BYTES = 256 * 1024
_SCOPES = "・".join(model.SCOPES)


def read(directory: Path) -> Loaded:
    """今のファイルを読む。例外は送出しない。"""
    path = directory / model.RELATIVE
    if not files.exists(path) and not files.is_symlink(path):
        return parse(None)
    if files.is_dir(path):
        return _unreadable("ファイルではありません。")
    try:
        if files.stat(path).size > MAX_BYTES:
            return _unreadable("ファイルが大きすぎます。")
        text = files.read_text(path)
    except UnicodeDecodeError:
        return _unreadable("文字コードが UTF-8 ではありません。")
    except OSError:
        return _unreadable("ファイルを開けません。")
    return parse(text)


def parse(text: str | None) -> Loaded:
    """渡された中身を読む(None は「ファイルが無い」)。例外は送出しない。"""
    loaded = _empty()
    if text is None or not _has_content(text):
        return loaded
    try:
        data = qa_yaml.load(text)
    except qa_yaml.YamlProblem as problem:
        return _unreadable(f"YAML として読み込めません。{problem.message}")
    problems = loaded["problems"]
    if "version" in data and not _is_int(data["version"], VERSION, VERSION):
        shown = _shown(data["version"])
        problems.append(f"version の値{shown}は知らないバージョンです(使える値: 1)。")
    _read_settings(data, loaded)
    if "targets" in data:
        loaded["targets"] = _targets(data["targets"], problems)
    return loaded


def narrowed(old: Loaded, new: Loaded) -> list[Narrowing]:
    """対象を狭めた変更。対象を消した、計測の設定を消した、include を消した、exclude を追加した。

    基準の値を変えずに、はかる範囲を減らせる変更なので、基準を緩めた変更と並べて結果に載せる。
    """
    now = {target["name"]: target for target in new["targets"]}
    found: list[Narrowing] = []
    for before in old["targets"]:
        at = f"targets.{before['name']}"
        after = now.get(before["name"])
        if after is None:
            found.append({"key": f"{at}.target", "old": before["root"], "new": None})
            continue
        for measure in model.MEASURES:
            tool = before[measure]
            if tool is not None and after[measure] is None:
                found.append({"key": f"{at}.{measure}", "old": tool["tool"], "new": None})
        if set(before["include"]) - set(after["include"]):
            found.append(_listed(f"{at}.include", before["include"], after["include"]))
        if set(after["exclude"]) - set(before["exclude"]):
            found.append(_listed(f"{at}.exclude", before["exclude"], after["exclude"]))
    return found


def _listed(key: str, old: list[str], new: list[str]) -> Narrowing:
    return {"key": key, "old": list(old), "new": list(new)}


def _empty() -> Loaded:
    return {"settings": model.defaults(), "targets": [], "problems": []}


def _unreadable(detail: str) -> Loaded:
    loaded = _empty()
    loaded["problems"].append(f"{model.RELATIVE} を読み込めません。{detail}")
    return loaded


def _has_content(text: str) -> bool:
    """コメントと空行のほかに、何か書いてあるか。"""
    return any(line.strip() and not line.strip().startswith("#") for line in text.splitlines())


# --- 範囲・基準・上限・決まり ----------


def _read_settings(data: dict[str, object], loaded: Loaded) -> None:
    settings: Settings = loaded["settings"]
    checks = {
        "coverage": {"task": _scope, "final": _scope, "threshold": _threshold},
        "mutation": {"task": _scope, "final": _scope},
        "function_size": dict.fromkeys(settings["function_size"], _limit),
        "rules": dict.fromkeys(settings["rules"], _rule),
    }
    for block, keys in checks.items():
        if block not in data:
            continue
        raw = data[block]
        if not isinstance(raw, dict):
            loaded["problems"].append(f"{block} は、「キー: 値」の並びで書いてください。")
            continue
        for key, check in keys.items():
            if key not in raw:
                continue
            problem = check(raw[key])
            if problem is None:
                settings[block][key] = raw[key]  # type: ignore[literal-required]
            else:
                loaded["problems"].append(f"{block}.{key} の値{_shown(raw[key])}は{problem}")


def _scope(value: object) -> str | None:
    if isinstance(value, str) and value in model.SCOPES:
        return None
    return f"使えません(選べる値: {_SCOPES})。"


def _threshold(value: object) -> str | None:
    return None if _is_int(value, 0, 100) else "使えません(0 から 100 の整数)。"


def _limit(value: object) -> str | None:
    return None if _is_int(value, 1, None) else "使えません(1 以上の整数)。"


def _rule(value: object) -> str | None:
    return None if isinstance(value, bool) else "使えません(true か false)。"


def _is_int(value: object, low: int, high: int | None) -> bool:
    if isinstance(value, bool) or not isinstance(value, int):
        return False
    return value >= low and (high is None or value <= high)


def _shown(value: object) -> str:
    if value is None:
        return "(空)"
    if isinstance(value, bool):
        return f"「{str(value).lower()}」"
    if isinstance(value, str | int | float):
        return f"「{value}」"
    return ""


# --- 対象 ----------


def _targets(raw: object, problems: list[str]) -> list[Target]:
    if not isinstance(raw, list):
        problems.append("targets は、対象の並び(`- name: …`)で書いてください。")
        return []
    targets: list[Target] = []
    for number, entry in enumerate(raw, start=1):
        if not isinstance(entry, dict):
            problems.append(f"targets の {number} 番目は、「キー: 値」の並びで書いてください。")
            continue
        name = entry.get("name")
        if not isinstance(name, str) or not name.strip():
            problems.append(f"targets の {number} 番目に、対象の名前(name)がありません。")
            continue
        if any(target["name"] == name for target in targets):
            problems.append(
                f"targets の name「{name}」が重なっています。名前は対象ごとに別にします。"
            )
            continue
        targets.append(_target(name, entry, problems))
    return targets


def _target(name: str, entry: dict[str, object], problems: list[str]) -> Target:
    at = f"targets.{name}"
    root = _path(entry, "root", ".", f"{at}.root", problems)
    target: Target = {
        "name": name,
        "root": root,
        "include": _strings(entry, "include", ["**"], f"{at}.include", problems),
        "exclude": _strings(entry, "exclude", [], f"{at}.exclude", problems),
        "coverage": None,
        "mutation": None,
        "function_size": None,
    }
    for measure in model.MEASURES:
        if measure in entry:
            target[measure] = _tool(measure, entry[measure], root, f"{at}.{measure}", problems)
    return target


def _tool(measure: Measure, raw: object, root: str, at: str, problems: list[str]) -> Tool | None:
    """1 つの計測の設定。どこかに問題があれば、問題を足して None を返す。"""
    if not isinstance(raw, dict):
        problems.append(f"{at} は、「キー: 値」の並びで書いてください。")
        return None
    found: list[str] = []
    names = model.ADAPTERS[measure]
    name = raw.get("tool")
    if not isinstance(name, str) or name not in names:
        choices = "・".join(names)
        found.append(f"{at}.tool の値{_shown(name)}は使えません(選べる値: {choices})。")
    command = _strings(raw, "command", [], f"{at}.command", found)
    if "command" not in raw:
        found.append(f"{at}.command(ツールを起動する引数の並び)がありません。")
    probe = _strings(raw, "probe", [], f"{at}.probe", found) or None
    if "probe" not in raw and name in model.PROBE_REQUIRED:
        found.append(
            f"{at}.probe がありません。{name} は、ツールがあるかを確認するコマンドを必ず書きます。"
        )
    tool: Tool = {
        "tool": str(name),
        "command": command,
        "cwd": _path(raw, "cwd", root, f"{at}.cwd", found),
        "env": _env(raw, f"{at}.env", found),
        "report": _report(raw, f"{at}.report", found),
        "probe": probe,
        "timeout_seconds": _timeout(raw, f"{at}.timeout_seconds", found),
    }
    problems.extend(found)
    return None if found else tool


def _strings(
    entry: dict[str, object], key: str, default: list[str], at: str, problems: list[str]
) -> list[str]:
    """文字の並び。書かれていなければ既定。書くなら、空でない文字が 1 つ以上。"""
    if key not in entry:
        return list(default)
    value = entry[key]
    if isinstance(value, list) and value and all(isinstance(v, str) and v for v in value):
        return [str(v) for v in value]
    problems.append(f"{at} は、文字の並び(`[a, b]`)で、1 つ以上書いてください。")
    return list(default)


def _path(entry: dict[str, object], key: str, default: str, at: str, problems: list[str]) -> str:
    """プロジェクトの中の相対パス。"""
    if key not in entry:
        return default
    value = entry[key]
    if isinstance(value, str) and value:
        path = PurePosixPath(value)
        if not path.is_absolute() and ".." not in path.parts:
            return value
    problems.append(f"{at} の値{_shown(value)}は使えません(プロジェクトの中の相対パス)。")
    return default


def _env(entry: dict[str, object], at: str, problems: list[str]) -> dict[str, str]:
    value = entry.get("env", {})
    if isinstance(value, dict) and all(
        isinstance(k, str) and isinstance(v, str) for k, v in value.items()
    ):
        return {str(k): str(v) for k, v in value.items()}
    problems.append(f"{at} は、「名前: 文字」の並びで書いてください(数は引用符で囲みます)。")
    return {}


def _report(entry: dict[str, object], at: str, problems: list[str]) -> str | None:
    if "report" not in entry:
        return None
    value = entry["report"]
    if isinstance(value, str) and value:
        return value
    problems.append(f"{at} の値{_shown(value)}は使えません(結果のファイルのパス)。")
    return None


def _timeout(entry: dict[str, object], at: str, problems: list[str]) -> int:
    if "timeout_seconds" not in entry:
        return model.DEFAULT_TIMEOUT_SECONDS
    value = entry["timeout_seconds"]
    if _is_int(value, 1, None):
        return int(value)  # type: ignore[call-overload]
    problems.append(f"{at} の値{_shown(value)}は使えません(1 以上の整数の秒数)。")
    return model.DEFAULT_TIMEOUT_SECONDS

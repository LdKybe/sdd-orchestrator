"""YAML を読み書きするパッケージ(ruamel.yaml と、C で書かれた読み取り ruamel.yaml.clib)を用意する。

qa_yaml が、初めて YAML を読み書きするときに `ensure` を呼ぶ。サーバーのコードを読み込むときには呼ばない。
kiro がインストールする物の置き場 `tools_dir` は、Lean と bubblewrap を入れる lean_install も使う。
"""

import importlib
import os
import subprocess
from collections.abc import Callable
from pathlib import Path

Run = Callable[..., subprocess.CompletedProcess[str]]


class PackagesUnavailable(Exception):
    """パッケージを用意できない理由。用意できなかった物の名前を含む、利用者に見せる日本語の文。"""


def tools_dir() -> Path:
    """kiro だけが使う物のインストール先。コンテナを作り直しても残る。"""
    config = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(config) if config else Path.home() / ".claude") / "kiro" / "tools"


def ensure(*, run: Run = subprocess.run) -> None:
    """ruamel.yaml を読み込めるようにする。用意できなければ PackagesUnavailable。"""
    try:
        importlib.import_module("ruamel.yaml")
    except ImportError:
        raise PackagesUnavailable("SKELETON") from None

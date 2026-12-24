"""Lean と bubblewrap を探し、無ければインストールする(`kiro-lean install` と `kiro-lean run`)。

インストール先は yaml_packages.tools_dir()。
"""

import subprocess

from kiro_spec.yaml_packages import Run


class InstallError(Exception):
    """インストールできなかった物の名前と、その理由。利用者に見せる日本語の文。"""


def ensure(toolchain: str, *, run: Run = subprocess.run) -> dict[str, str]:
    """Lean と bubblewrap を使えるようにし、使うための環境変数(PATH と ELAN_HOME)を返す。"""
    return {}

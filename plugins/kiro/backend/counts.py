"""サイドバーの項目の件数を、本体に渡す関数。

`backend/__init__.py` が `router` と並べて公開し、件数を受け取る仕組みのある本体が、名前で見つけて
イベントループの外のスレッドから呼ぶ。数え方は kiro_spec.screens の ScreenService が持つ。
"""

from . import routes


def sidebar_counts(project: str) -> dict[str, int] | None:
    """プロジェクトの、サイドバーの項目ごとの件数。"""
    return {**routes.screen_service.counts(project)}

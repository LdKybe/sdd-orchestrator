"""kiro の指示の文(prompt.md): 文の中身と、有効・無効で会話の指示に出るか(4.3)。

本体の指示の文(agent.SYSTEM_PROMPT_APPEND)には kiro の語を残さない。
"""

from pathlib import Path

import pytest
from kiro_places import PLUGINS
from kiro_spec import files

from app import main, plugin_host, plugin_settings
from tests import fake_sdk
from tests.test_conversations import close_hosts, install_sdk
from tests.waits import wait_for_event

KIRO = Path(__file__).resolve().parents[2]
PROMPT = files.read_text(KIRO / "prompt.md") if files.exists(KIRO / "prompt.md") else ""


@pytest.fixture
def workspace(isolated_workspace, monkeypatch):
    """実物の置き場のプラグインを読み込む(isolated_workspace が試験の後に登録を戻す)。"""
    monkeypatch.delenv("PLUGINS_DIR", raising=False)
    files.make_dir(isolated_workspace / "alpha")
    plugin_host.set_current(plugin_host.load(PLUGINS))
    return isolated_workspace


def test_prompt_is_declared_in_the_manifest(monkeypatch):
    monkeypatch.delenv("PLUGINS_DIR", raising=False)
    [kiro] = [p for p in plugin_host.load(PLUGINS)["plugins"] if p["manifest"].name == "kiro"]
    assert kiro["manifest"].prompt == PROMPT
    assert PROMPT


def test_enabled_project_gets_the_prompt_once(workspace):
    text = plugin_host.prompt_text("alpha")
    assert text.count(PROMPT.strip()) == 1


def test_disabled_project_gets_no_kiro_prompt(workspace):
    registered = plugin_host.registered(plugin_host.current())
    plugin_settings.choose(registered, "alpha", "kiro", False)
    text = plugin_host.prompt_text("alpha")
    assert PROMPT.strip() not in text
    assert "QA の記録" not in text and ".kiro/" not in text


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
@pytest.mark.usefixtures("fake_git", "fake_file_sync")
@pytest.mark.parametrize("enabled", [True, False])
async def test_a_chat_gets_the_kiro_words_only_while_kiro_is_enabled(
    workspace, monkeypatch, fake_sdks, enabled
):
    plugin_settings.choose(plugin_host.registered(plugin_host.current()), "alpha", "kiro", enabled)
    sdk = install_sdk(monkeypatch, fake_sdks)
    sdk.reply = fake_sdk.turn
    body = main.ChatRequest(message="始めて", project="alpha")
    sid = (await main.create_turn(body))["session_id"]
    await wait_for_event(sid, lambda events: any(e["type"] == "turn_end" for e in events))
    text = sdk.last.options.system_prompt["append"]
    await close_hosts(fake_sdks)
    assert text
    assert any(word in text for word in (".kiro", "QA の記録", "kiro-")) is enabled

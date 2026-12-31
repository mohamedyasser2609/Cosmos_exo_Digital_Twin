"""Verify the local launcher distinguishes a real model response from fallback."""
import httpx
import pytest

from scripts import qwen_local
from src.context import investigation


def test_missing_tag(monkeypatch):
    monkeypatch.setattr(qwen_local, "installed", lambda: {"other"})
    with pytest.raises(RuntimeError, match="missing"):
        with qwen_local.runtime():
            pytest.fail("Wrong model accepted")


def test_launcher_requires_both_roles(monkeypatch):
    monkeypatch.setenv("COSMOS_LOCAL_MODEL", qwen_local.MODEL)
    calls = []

    def local_choice(self, url, **kwargs):
        body = kwargs["json"]
        assert url == "http://127.0.0.1:11434/api/generate"
        assert body["model"] == "qwen2.5:7b"
        assert "SIM_P016" not in body["prompt"]
        calls.append(body["prompt"][:6])
        return httpx.Response(200, request=httpx.Request("POST", url),
                              json={"response": '{"choice":0}'})

    monkeypatch.setattr(httpx.Client, "post", local_choice)
    qwen_local.check()
    assert calls == ["Role 1", "Role 2"]
    monkeypatch.setattr(investigation, "choose", lambda *args: (0, "rules"))
    with pytest.raises(RuntimeError, match="Role 1"):
        qwen_local.check()

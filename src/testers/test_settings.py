import json
from unittest.mock import Mock

from src.config.settings import Settings


def test_first_read_applies_environment_cookies(tmp_path, monkeypatch):
    monkeypatch.setenv("DOUYIN_COOKIE", "sessionid=synthetic-douyin-cookie")
    monkeypatch.setenv("TIKTOK_COOKIE", "sessionid=synthetic-tiktok-cookie")
    root = tmp_path / "Volume"
    root.mkdir()
    settings = Settings(root, Mock())

    first = settings.read()
    second = settings.read()

    assert (
        first["cookie"] == second["cookie"] == "sessionid=synthetic-douyin-cookie"
    )
    assert (
        first["cookie_tiktok"]
        == second["cookie_tiktok"]
        == "sessionid=synthetic-tiktok-cookie"
    )
    assert first["_cookie_status"]["success"] is True
    assert Settings.default["cookie"] == ""
    assert "_cookie_status" not in Settings.default
    saved = json.loads(settings.path.read_text(encoding=settings.encode))
    assert saved["cookie"] == ""
    assert "_cookie_status" not in saved

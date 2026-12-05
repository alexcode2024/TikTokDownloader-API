import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, Mock

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from src.application.main_server import APIServer
from src.extract import Extractor
from src.interface.hot import Hot
from src.interface.template import API
from src.storage import RecordManager


@pytest.fixture
def service(monkeypatch):
    monkeypatch.setenv("API_TOKEN", "hot-api-test-token")
    params = SimpleNamespace(
        headers={},
        logger=Mock(),
        ab=None,
        console=Mock(),
        max_retry=0,
        timeout=5,
        client=None,
        date_format="%Y-%m-%d %H:%M:%S",
        CLEANER=Mock(),
    )
    recorder = SimpleNamespace(field_keys=RecordManager.hot_keys, save=AsyncMock())
    context = MagicMock()
    context.__aenter__ = AsyncMock(return_value=recorder)
    context.__aexit__ = AsyncMock(return_value=False)
    logger_factory = Mock(return_value=context)
    instance = object.__new__(APIServer)
    instance.parameter = params
    instance.logger = params.logger
    instance.console = params.console
    instance.record = Mock()
    instance.record.run.return_value = (".", {}, logger_factory)
    instance.extractor = Extractor(params)
    instance.server = FastAPI()
    instance.setup_routes()
    instance.test_recorder = recorder
    return instance


def request(service, payload, token="hot-api-test-token"):
    async def run():
        async with AsyncClient(
            transport=ASGITransport(app=service.server), base_url="http://test"
        ) as client:
            return await client.post(
                "/douyin/hot",
                json=payload,
                headers={"token": token} if token else {},
            )

    return asyncio.run(run())


def raw_word():
    return {
        "position": 1,
        "sentence_id": "1234567890123456789",
        "word": "测试热点",
        "video_count": 20,
        "event_time": 1764892800,
        "view_count": 3000,
        "hot_value": 10000,
        "word_cover": {"url_list": ["https://example.com/cover.jpg"]},
        "extra_field": "preserved in source mode",
    }


@pytest.mark.parametrize(
    "board,expected",
    [
        ("hot", [(0, "")]),
        ("entertainment", [(2, 2)]),
        ("society", [(2, 4)]),
        ("challenge", [(2, "hotspot_challenge")]),
        ("all", [(0, ""), (2, 2), (2, 4), (2, "hotspot_challenge")]),
    ],
)
def test_api_fetches_only_selected_boards(monkeypatch, service, board, expected):
    network = AsyncMock(return_value={"data": {"word_list": [raw_word()]}})
    monkeypatch.setattr(API, "request_data", network)

    response = request(service, {"board": board})

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["collection_time"]
    assert [
        (call.kwargs["params"]["board_type"], call.kwargs["params"]["board_sub_type"])
        for call in network.await_args_list
    ] == expected
    assert [item["board"] for item in data["boards"]] == (
        [space.key for space in Hot.board_params] if board == "all" else [board]
    )
    item = data["boards"][0]["items"][0]
    assert item["word"] == "测试热点"
    assert item["position"] == "1"
    assert item["hot_value"] == "10000"
    assert item["sentence_id"] == "1234567890123456789"
    assert "extra_field" not in item
    assert service.test_recorder.save.await_count == len(expected)


def test_default_board_and_source_skip_export(monkeypatch, service):
    network = AsyncMock(return_value={"data": {"word_list": [raw_word()]}})
    monkeypatch.setattr(API, "request_data", network)

    response = request(service, {"source": True, "proxy": "http://proxy:8080"})

    assert response.status_code == 200
    assert response.json()["params"]["board"] == "hot"
    assert response.json()["data"]["boards"][0]["items"] == [raw_word()]
    assert network.await_count == 1
    service.record.run.assert_not_called()


@pytest.mark.parametrize("token", [None, "wrong-token"])
def test_api_requires_valid_token(monkeypatch, service, token):
    network = AsyncMock()
    monkeypatch.setattr(API, "request_data", network)

    assert request(service, {}, token).status_code == 403
    network.assert_not_awaited()


@pytest.mark.parametrize(
    "payload", [{"board": "unknown"}, {"board": 0}, {"board": None}]
)
def test_invalid_board_is_rejected(monkeypatch, service, payload):
    network = AsyncMock()
    monkeypatch.setattr(API, "request_data", network)

    assert request(service, payload).status_code == 422
    network.assert_not_awaited()


@pytest.mark.parametrize("upstream", [None, {"data": {"word_list": []}}, {}])
def test_empty_or_failed_upstream_returns_null(monkeypatch, service, upstream):
    monkeypatch.setattr(API, "request_data", AsyncMock(return_value=upstream))

    response = request(service, {})

    assert response.status_code == 200
    assert response.json()["data"] is None
    service.record.run.assert_not_called()


def test_all_boards_can_return_partial_results(monkeypatch, service):
    network = AsyncMock(
        side_effect=[
            None,
            {"data": {"word_list": [raw_word()]}},
            {"data": {"word_list": []}},
            {"data": {"word_list": [raw_word()]}},
        ]
    )
    monkeypatch.setattr(API, "request_data", network)

    response = request(service, {"board": "all", "source": True})

    assert response.status_code == 200
    assert [board["board"] for board in response.json()["data"]["boards"]] == [
        "entertainment",
        "challenge",
    ]
    assert network.await_count == 4


def test_terminal_default_still_fetches_all_boards(monkeypatch, service):
    network = AsyncMock(return_value={"data": {"word_list": [raw_word()]}})
    monkeypatch.setattr(API, "request_data", network)

    collection_time, boards = asyncio.run(service._deal_hot_data(source=True))

    assert collection_time
    assert len(boards) == 4
    assert network.await_count == 4

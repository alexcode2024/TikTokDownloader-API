import asyncio
from collections import defaultdict
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

from src.application.main_server import APIServer, token_dependency
from src.interface.comment import Comment, Reply
from src.interface.template import API
from src.models.comment import Comment as CommentModel
from src.tools import FakeProgress


@pytest.fixture
def params(monkeypatch):
    monkeypatch.setattr(API, "progress_object", FakeProgress, raising=False)
    return SimpleNamespace(
        headers={},
        logger=Mock(),
        ab=None,
        console=Mock(),
        max_retry=0,
        timeout=5,
        client=None,
        max_pages=99999,
    )


@pytest.mark.parametrize("pages,reply_pages", [(1, 1), (1, 2), (2, 1), (2, 2)])
def test_comment_and_reply_pagination_are_independent(
    monkeypatch, params, pages, reply_pages
):
    calls = defaultdict(list)

    async def request(self, url, **kwargs):
        if isinstance(self, Reply):
            calls[self.comment_id].append(kwargs["params"]["cursor"])
            page = len(calls[self.comment_id])
            return {
                "comments": [{"cid": f"{self.comment_id}-reply-{page}"}],
                "cursor": page * self.count,
                "has_more": True,
            }
        calls["top"].append(kwargs["params"]["cursor"])
        page = len(calls["top"])
        assert page <= pages
        return {
            "comments": [
                {"cid": f"parent-{page}-{index}", "reply_comment_total": 10}
                for index in range(2)
            ],
            "cursor": page * self.count,
            "has_more": True,
        }

    monkeypatch.setattr(API, "request_data", request)
    collector = Comment(
        params, detail_id="123", pages=pages, reply=True, reply_pages=reply_pages
    )
    results = asyncio.run(collector.run())

    assert calls["top"] == [page * 20 for page in range(pages)]
    assert len(calls) == 1 + pages * 2
    for parent_id, cursors in calls.items():
        if parent_id != "top":
            assert cursors == [page * 3 for page in range(reply_pages)]
    assert len(results) == pages * 2 * (1 + reply_pages)
    assert collector.pages == 0


def test_finished_reply_thread_does_not_skip_other_parents(monkeypatch, params):
    calls = defaultdict(int)

    async def request(self, url, **kwargs):
        if isinstance(self, Reply):
            calls[self.comment_id] += 1
            return {
                "comments": [
                    {"cid": f"{self.comment_id}-reply-{calls[self.comment_id]}"}
                ],
                "cursor": calls[self.comment_id] * self.count,
                "has_more": self.comment_id != "first",
            }
        return {
            "comments": [
                {"cid": "first", "reply_comment_total": 1},
                {"cid": "second", "reply_comment_total": 10},
            ],
            "cursor": 20,
            "has_more": False,
        }

    monkeypatch.setattr(API, "request_data", request)
    collector = Comment(params, detail_id="123", pages=1, reply=True, reply_pages=2)
    asyncio.run(collector.run())

    assert dict(calls) == {"first": 1, "second": 2}


@pytest.mark.parametrize(
    "last_page", [None, {"comments": [], "cursor": 20, "has_more": False}]
)
def test_empty_or_failed_page_does_not_repeat_previous_replies(
    monkeypatch, params, last_page
):
    reply_calls = []
    top_calls = []

    async def request(self, url, **kwargs):
        if isinstance(self, Reply):
            reply_calls.append(self.comment_id)
            return {
                "comments": [{"cid": "reply"}],
                "cursor": 1,
                "has_more": False,
            }
        top_calls.append(kwargs["params"]["cursor"])
        if len(top_calls) == 2:
            self.finished = True
            return last_page
        return {
            "comments": [{"cid": "parent", "reply_comment_total": 1}],
            "cursor": 20,
            "has_more": True,
        }

    monkeypatch.setattr(API, "request_data", request)
    collector = Comment(params, detail_id="123", pages=2, reply=True)
    asyncio.run(collector.run())

    assert top_calls == [0, 20]
    assert reply_calls == ["parent"]


@pytest.mark.parametrize("collector_class", [Comment, Reply])
def test_zero_pages_does_not_fall_back_to_global_limit(monkeypatch, params, collector_class):
    request = AsyncMock()
    monkeypatch.setattr(API, "request_data", request)
    collector = collector_class(params, detail_id="123", pages=0)

    assert asyncio.run(collector.run()) == []
    request.assert_not_awaited()


def test_reply_disabled_does_not_fetch_threads(monkeypatch, params):
    async def request(self, url, **kwargs):
        assert not isinstance(self, Reply)
        return {
            "comments": [{"cid": "parent", "reply_comment_total": 1}],
            "cursor": 20,
            "has_more": False,
        }

    monkeypatch.setattr(API, "request_data", request)
    results = asyncio.run(Comment(params, detail_id="123", pages=1, reply=False).run())

    assert [comment["cid"] for comment in results] == ["parent"]


def test_api_validates_and_forwards_reply_pages():
    with pytest.raises(ValidationError):
        CommentModel(detail_id="123", reply_pages=0)

    service = object.__new__(APIServer)
    service.server = FastAPI()
    service.server.dependency_overrides[token_dependency] = lambda: None
    service.comment_handle_single = AsyncMock(return_value=[{"cid": "parent"}])
    service.setup_routes()

    async def request():
        async with AsyncClient(
            transport=ASGITransport(app=service.server), base_url="http://test"
        ) as client:
            return await client.post(
                "/douyin/comment",
                json={"detail_id": "123", "pages": 1, "reply": True, "reply_pages": 2},
            )

    response = asyncio.run(request())

    assert response.status_code == 200
    assert response.json()["params"]["reply_pages"] == 2
    assert service.comment_handle_single.await_args.kwargs["reply_pages"] == 2

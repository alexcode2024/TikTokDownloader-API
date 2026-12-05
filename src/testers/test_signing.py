import asyncio
from random import Random
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from urllib.parse import quote, urlencode

import pytest
from httpx import AsyncClient, MockTransport, Response

from src.encrypt.aBogus import ABogus, sm3_to_array
from src.interface import template
from src.interface.template import API


USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
)
QUERY = "aid=6383&keyword=%E6%96%B0%E8%83%BD%E6%BA%90%E6%B1%BD%E8%BD%A6&count=5"
NOW_MS = 1796443200000
EMPTY_BODY_SIGNATURE = (
    "QJ0RhtyjEoRcPVFG8Kx394PlJCnANFSj3lT/RS1PHxu6LZ0aFRPGmPGbGxKX4H5w"
    "FSBswe3H1fBAbVncptU0pHHkomkvSOhWst/CI8XLhqw6GlG/LrmTe0hFuwBC0QvNe"
    "5ClEAD5WsMNIVxRVr5plBQaS5zqQbjgWNpcp2b9GDS83ByTn9/LSRb="
)
FORM_BODY_SIGNATURE = (
    "QJ0RhtyjEoRcPVFG8Kx394PlJCnANFSj3lT/RS1PHxu6LZ0aFRPGmF4bGPOX4H5w"
    "FSBswe3H1fBVbVnPptAUkHHkomkvSOhWst/CI8XLhqw6GlG/LrmTe0hFuwBC0QvNe"
    "5ClEAD5WsMNIVxRVr5plBQaS5zqQbjgWNpcp2b9GDS83ByTn9/LS4m="
)


@pytest.mark.parametrize(
    "body,expected",
    [("", EMPTY_BODY_SIGNATURE), ("count=3&cursor=0", FORM_BODY_SIGNATURE)],
)
def test_signature_matches_upstream_reference_vectors(body, expected):
    signer = ABogus(USER_AGENT, "Win32", rng=Random(42))

    assert signer.get_value(QUERY, body=body, now_ms=NOW_MS) == expected


def test_dictionary_query_and_legacy_method_argument_remain_supported():
    query = {"aid": 6383, "keyword": "新能源汽车", "count": 5}
    assert urlencode(query, quote_via=quote) == QUERY
    signer = ABogus(USER_AGENT, "Win32", rng=Random(42))

    assert signer.get_value(query, "GET", now_ms=NOW_MS) == EMPTY_BODY_SIGNATURE


def test_multipart_body_is_excluded_from_signature():
    signer = ABogus(USER_AGENT, "Win32", rng=Random(42))

    assert (
        signer.get_value(
            QUERY,
            body="multipart content",
            content_type="multipart/form-data; boundary=test",
            now_ms=NOW_MS,
        )
        == EMPTY_BODY_SIGNATURE
    )


def test_signature_binds_user_agent():
    signer = ABogus(USER_AGENT.replace("158.0.0.0", "139.0.0.0"), rng=Random(42))

    assert signer.get_value(QUERY, now_ms=NOW_MS) != EMPTY_BODY_SIGNATURE


def test_signer_rejects_seconds_instead_of_milliseconds():
    with pytest.raises(ValueError, match="before the a_bogus epoch"):
        ABogus(USER_AGENT).get_value(QUERY, now_ms=1796443200)


def test_sm3_matches_published_abc_vector():
    assert bytes(sm3_to_array("abc")).hex() == (
        "66c7f0f462eeedd9d1f2d46bdc10e4e24167c4875cf2f7a2297da02b8f4ba8e0"
    )


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_request_signs_the_query_and_form_body_actually_sent(monkeypatch, method):
    monkeypatch.setattr(template, "wait", AsyncMock())
    signer = Mock()
    signer.get_value.return_value = "a/b=="
    requests = []

    def handler(request):
        requests.append(request)
        return Response(200, json={"status_code": 0})

    async def run():
        async with AsyncClient(transport=MockTransport(handler)) as client:
            params = SimpleNamespace(
                headers={"User-Agent": USER_AGENT},
                logger=Mock(),
                ab=signer,
                console=Mock(),
                max_retry=0,
                timeout=5,
                client=client,
            )
            api = API(params)
            return await api.request_data(
                "https://www.douyin.com/test/",
                params={"keyword": "新能源 & x", "count": 3},
                data={"key": ["space & =", "中文"], "enabled": True, "empty": None},
                method=method,
            )

    assert asyncio.run(run()) == {"status_code": 0}
    request = requests[0]
    assert request.url.params["a_bogus"] == "a/b=="
    signed_query = request.url.query.split(b"&a_bogus=", 1)[0].decode()
    signer.get_value.assert_called_once_with(
        signed_query, body=request.content.decode(), content_type=""
    )
    if method == "POST":
        assert request.content == (
            b"key=space+%26+%3D&key=%E4%B8%AD%E6%96%87&enabled=true&empty="
        )
    else:
        assert request.content == b""

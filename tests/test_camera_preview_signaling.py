import httpx
import pytest
from fastapi import FastAPI
from starlette.testclient import TestClient

from so101.services.routers import preview

OFFER = (
    "v=0\r\n"
    "o=- 1 1 IN IP4 127.0.0.1\r\n"
    "s=-\r\n"
    "t=0 0\r\n"
    "m=video 9 UDP/TLS/RTP/SAVPF 96\r\n"
    "c=IN IP4 0.0.0.0\r\n"
    "a=recvonly\r\n"
    "a=candidate:1 1 UDP 2130706431 192.168.0.1 63002 typ host\r\n"
)
ANSWER = b"v=0\r\na=sendonly\r\n"
URL = "/api/preview/webrtc/d405"
HEADERS = {"Content-Type": "application/sdp", "Origin": "http://127.0.0.1:18000"}


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(preview.router)
    return TestClient(app, base_url=HEADERS["Origin"], client=("127.0.0.1", 62000))


def test_proxies_named_receive_only_offer_without_client_candidates(client, monkeypatch):
    async def answer(name, offer):
        assert name == "d405"
        assert "a=recvonly" in offer
        assert "candidate:" not in offer
        return ANSWER

    monkeypatch.setattr(preview, "_answer_offer", answer)
    response = client.post(URL + "?src=ignored", headers=HEADERS, content=OFFER)
    assert response.status_code == 201
    assert response.content == ANSWER
    assert response.headers["content-type"] == "application/sdp"
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    ("path", "headers", "offer", "status"),
    [
        ("/api/preview/webrtc/unknown", HEADERS, OFFER, 404),
        (URL, {**HEADERS, "Origin": "https://other.invalid"}, OFFER, 403),
        (URL, {"Content-Type": "application/sdp"}, OFFER, 403),
        (URL, {**HEADERS, "Content-Type": "text/plain"}, OFFER, 415),
        (URL, HEADERS, OFFER.replace("a=recvonly", "a=sendonly"), 400),
        (URL, HEADERS, OFFER + "a=sendonly:unexpected\r\n", 400),
        (URL, HEADERS, OFFER + "m=audio 9 UDP/TLS/RTP/SAVPF 111\r\na=recvonly\r\n", 400),
        (URL, HEADERS, OFFER + "x" * 32768, 413),
    ],
)
def test_invalid_offer_cannot_access_relay(client, monkeypatch, path, headers, offer, status):
    async def fail(*args):
        pytest.fail("invalid offer reached relay")

    monkeypatch.setattr(preview, "_answer_offer", fail)
    assert client.post(path, headers=headers, content=offer).status_code == status


def test_missing_local_relay_is_a_soft_preview_failure(client, monkeypatch):
    async def disconnected(*args):
        raise httpx.ConnectError("relay is offline")

    monkeypatch.setattr(preview, "_answer_offer", disconnected)
    assert client.post(URL, headers=HEADERS, content=OFFER).status_code == 503

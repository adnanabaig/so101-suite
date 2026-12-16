"""Receive-only WebRTC signaling to the optional loopback go2rtc service."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterable

import httpx
from fastapi import APIRouter, HTTPException, Request, Response
from starlette.requests import ClientDisconnect

from ...hardware.camanalyze import CAMERA_PORTS
from ..guard import DEFAULT_ALLOWED_HOSTS, GuardPolicy

router = APIRouter(prefix="/api/preview", tags=["preview"])

_SDP = "application/sdp"
_LIMIT = 32_768
_SIGNAL_ORIGIN = GuardPolicy(frozenset(DEFAULT_ALLOWED_HOSTS), frozenset(), frozenset())
_RELAY_URL = "http://127.0.0.1:1984/api/webrtc"


async def _read_sdp(parts: AsyncIterable[bytes]) -> bytes:
    data = bytearray()
    async for part in parts:
        if len(data) + len(part) > _LIMIT:
            raise ValueError("SDP exceeds size limit")
        data.extend(part)
    return bytes(data)


def _viewer_offer(data: bytes) -> str:
    lines = [line.strip() for line in data.decode("ascii").splitlines()]
    media = [line.split() for line in lines if line.startswith("m=")]
    directions = [
        line
        for line in lines
        if line.partition(":")[0].rstrip()
        in {"a=sendrecv", "a=recvonly", "a=sendonly", "a=inactive"}
    ]
    if (
        not lines
        or lines[0] != "v=0"
        or len(media) != 1
        or media[0][:3] != ["m=video", "9", "UDP/TLS/RTP/SAVPF"]
        or len(media[0]) < 4
        or directions != ["a=recvonly"]
    ):
        raise ValueError("Expected one receive-only WebRTC video track")

    # The browser initiates ICE to the fixed passive candidate over SSH. No
    # caller-controlled address is sent upstream for relay-side connectivity checks.
    omit = ("a=candidate:", "a=remote-candidates:", "a=rtcp:")
    safe = [
        "c=IN IP4 0.0.0.0" if line.startswith("c=") else line
        for line in lines
        if not line.startswith(omit)
    ]
    return "\r\n".join(safe) + "\r\n"


async def _answer_offer(name: str, offer: str) -> bytes:
    async with (
        asyncio.timeout(4),
        httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=3) as relay,
    ):
        async with relay.stream(
            "POST",
            _RELAY_URL,
            params={"src": name},
            headers={"Content-Type": _SDP, "Accept-Encoding": "identity"},
            content=offer.encode("ascii"),
        ) as response:
            response.raise_for_status()
            answer = await _read_sdp(response.aiter_bytes())
    if not answer.startswith(b"v=0"):
        raise ValueError("Invalid SDP answer")
    return answer


@router.post("/webrtc/{name}", response_class=Response)
async def preview_offer(name: str, request: Request) -> Response:
    """Only the local browser (including the SSH dashboard) can request media."""
    if name not in CAMERA_PORTS:
        raise HTTPException(404, "Unknown preview camera")
    if (
        request.client is None
        or request.client.host not in DEFAULT_ALLOWED_HOSTS
        or "origin" not in request.headers
        or _SIGNAL_ORIGIN.check(request.headers.raw, scheme=request.url.scheme, check_origin=True)
    ):
        raise HTTPException(403, "Preview signaling requires the local dashboard origin")
    if request.headers.get("content-type", "").partition(";")[0].strip().lower() != _SDP:
        raise HTTPException(415, "Expected an SDP offer")
    try:
        async with asyncio.timeout(2):
            body = await _read_sdp(request.stream())
    except ValueError as exc:
        raise HTTPException(413, "SDP exceeds size limit") from exc
    except (ClientDisconnect, TimeoutError) as exc:
        raise HTTPException(408, "SDP offer did not arrive") from exc
    try:
        offer = _viewer_offer(body)
    except ValueError as exc:
        raise HTTPException(400, "Expected one receive-only WebRTC video track") from exc
    try:
        answer = await _answer_offer(name, offer)
    except (httpx.HTTPError, TimeoutError, ValueError) as exc:
        raise HTTPException(503, "WebRTC preview unavailable") from exc
    return Response(answer, status_code=201, media_type=_SDP, headers={"Cache-Control": "no-store"})

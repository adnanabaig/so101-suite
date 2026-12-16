import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import WebRtcPreview from "./WebRtcPreview";

class Peer {
  static last: Peer;
  connectionState = "new";
  onconnectionstatechange: (() => void) | null = null;
  addTransceiver = vi.fn();
  close = vi.fn();
  createOffer = vi.fn(async () => ({ type: "offer", sdp: "v=0\r\n" }));
  setLocalDescription = vi.fn(async () => {});
  setRemoteDescription = vi.fn(async () => {});

  constructor() {
    Peer.last = this;
  }
}

afterEach(() => vi.unstubAllGlobals());

test("keeps MJPEG until a WebRTC frame arrives and restores it on disconnect", async () => {
  vi.stubGlobal("RTCPeerConnection", Peer);
  const fetch = vi.fn(async () => new Response("v=0\r\n", { status: 201 }));
  vi.stubGlobal("fetch", fetch);
  render(<WebRtcPreview name="d405" enabled fallback={<img alt="MJPEG camera" />} />);
  expect(screen.getByAltText("MJPEG camera")).toBeInTheDocument();
  await waitFor(() => expect(Peer.last.setRemoteDescription).toHaveBeenCalled());
  expect(Peer.last.addTransceiver).toHaveBeenCalledWith("video", { direction: "recvonly" });
  expect(fetch).toHaveBeenCalledWith("/api/preview/webrtc/d405", expect.objectContaining({
    method: "POST", body: "v=0\r\n",
  }));
  fireEvent.loadedData(screen.getByTestId("webrtc-preview"));
  expect(screen.getByLabelText("d405 arm camera")).toHaveAttribute("data-transport", "webrtc");
  expect(screen.queryByAltText("MJPEG camera")).not.toBeInTheDocument();
  act(() => {
    Peer.last.connectionState = "failed";
    Peer.last.onconnectionstatechange?.();
  });
  expect(screen.getByAltText("MJPEG camera")).toBeInTheDocument();
  expect(Peer.last.close).toHaveBeenCalledOnce();
});

test("a failed signaling request closes its peer and leaves MJPEG visible", async () => {
  vi.stubGlobal("RTCPeerConnection", Peer);
  vi.stubGlobal("fetch", vi.fn(async () => new Response(null, { status: 503 })));
  render(<WebRtcPreview name="realsense" enabled fallback={<img alt="MJPEG camera" />} />);
  await waitFor(() => expect(Peer.last.close).toHaveBeenCalledOnce());
  expect(screen.getByAltText("MJPEG camera")).toBeInTheDocument();
  expect(screen.queryByLabelText("realsense arm camera")).not.toBeInTheDocument();
});

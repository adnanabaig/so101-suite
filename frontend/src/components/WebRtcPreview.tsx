import { useEffect, useRef, useState, type ReactNode } from "react";
import { useOnScreen } from "../hooks/useVisibility";

const FIRST_FRAME_TIMEOUT_MS = 4500;
const FRAME_STALL_MS = 2000;

interface WebRtcPreviewProps {
  name: string;
  enabled: boolean;
  className?: string;
  fallback: ReactNode;
}

export default function WebRtcPreview({
  name, enabled, className = "", fallback,
}: WebRtcPreviewProps) {
  const tileRef = useRef<HTMLDivElement>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const onScreen = useOnScreen(tileRef);
  const [playing, setPlaying] = useState<string | null>(null);
  const showVideo = enabled && onScreen && playing === name;

  useEffect(() => {
    const video = videoRef.current;
    if (!video || !enabled || !onScreen || typeof RTCPeerConnection !== "function") return;

    const abort = new AbortController();
    let connection: RTCPeerConnection | undefined;
    let lastFrameAt: number | null = null;

    const close = () => {
      if (abort.signal.aborted) return;
      abort.abort();
      window.clearTimeout(startupTimer);
      window.clearInterval(checkFrames);
      if (connection) {
        connection.ontrack = null;
        connection.onconnectionstatechange = null;
        connection.close();
      }
      video.srcObject = null;
      setPlaying(null);
    };
    const frameAvailable = () => {
      if (abort.signal.aborted) return;
      lastFrameAt = performance.now();
      setPlaying(name);
    };
    const startupTimer = window.setTimeout(() => {
      if (lastFrameAt === null) close();
    }, FIRST_FRAME_TIMEOUT_MS);
    const checkFrames = window.setInterval(() => {
      if (lastFrameAt !== null && performance.now() - lastFrameAt > FRAME_STALL_MS) close();
    }, 1000);

    video.addEventListener("loadeddata", frameAvailable);
    video.addEventListener("timeupdate", frameAvailable);
    video.addEventListener("error", close);
    const connect = async () => {
      const peer = new RTCPeerConnection({ iceServers: [] });
      connection = peer;
      peer.addTransceiver("video", { direction: "recvonly" });
      peer.ontrack = ({ streams, track }) => {
        if (!abort.signal.aborted) video.srcObject = streams[0] ?? new MediaStream([track]);
      };
      peer.onconnectionstatechange = () => {
        if (peer.connectionState === "failed" || peer.connectionState === "closed") close();
      };
      const offer = await peer.createOffer();
      await peer.setLocalDescription(offer);
      const response = await fetch(`/api/preview/webrtc/${encodeURIComponent(name)}`, {
        method: "POST", headers: { "Content-Type": "application/sdp" },
        body: offer.sdp, signal: abort.signal,
      });
      if (!response.ok) throw new Error("WebRTC preview unavailable");
      const sdp = await response.text();
      if (!abort.signal.aborted) await peer.setRemoteDescription({ type: "answer", sdp });
    };
    void connect().catch(close);
    return () => {
      video.removeEventListener("loadeddata", frameAvailable);
      video.removeEventListener("timeupdate", frameAvailable);
      video.removeEventListener("error", close);
      close();
    };
  }, [enabled, name, onScreen]);

  return <div ref={tileRef} className="relative flex min-h-0 flex-1 flex-col">
    <video
      ref={videoRef}
      data-testid="webrtc-preview"
      data-transport="webrtc"
      aria-label={showVideo ? `${name} arm camera` : undefined}
      aria-hidden={!showVideo}
      role="img"
      autoPlay
      muted
      playsInline
      className={showVideo ? className : "pointer-events-none absolute inset-0 h-full w-full opacity-0"}
    />
    {!showVideo && fallback}
  </div>;
}

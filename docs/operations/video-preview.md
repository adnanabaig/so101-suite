# Live camera preview on Thor

SoTeleop prefers a receive-only WebRTC video track for visible camera tiles. It shows
the existing MJPEG feed while connecting and returns to it if signaling or playback
fails. The front and wrist MCAP streams retain their recording formats, timestamps,
and camera roles.

## Enable the optional preview service

Install the Linux ARM64 go2rtc **v1.10.0** binary at `~/.local/bin/go2rtc` on Thor.
Verify the download against the release's SHA-256 digest. FFmpeg 5 or newer
with `libx264` must be available on the service's path. The stock Ubuntu 22.04
FFmpeg 4.4 on the G15 is too old for this relay. [go2rtc release](https://github.com/AlexxIT/go2rtc/releases/tag/v1.10.0) · [FFmpeg integration](https://github.com/AlexxIT/go2rtc/blob/v1.10.0/internal/ffmpeg/README.md)

From the Suite checkout on Thor:

```bash
install -D -m 0644 config/services/go2rtc-preview.yaml ~/.config/so101/go2rtc-preview.yaml
install -D -m 0644 config/services/so101-video-preview.service ~/.config/systemd/user/so101-video-preview.service
systemctl --user daemon-reload
systemctl --user enable --now so101-video-preview.service
systemctl --user status so101-video-preview.service
```

Add this media forward to the **G15-to-Thor** SSH dashboard connection:

```text
-L 127.0.0.1:8555:127.0.0.1:8555
```

The browser posts its offer to the dashboard origin. The Suite accepts offers
only from the local dashboard for named camera relays. go2rtc starts FFmpeg on
demand and reads each source's loopback MJPEG relay. The table preview is
scaled to 960 pixels wide to limit encoding load. WebRTC media uses the local
TCP forward. The signaling API and FFmpeg's internal RTSP listener stay on
Thor's loopback, and the configuration uses no public ICE servers.
[go2rtc WebRTC configuration](https://github.com/AlexxIT/go2rtc/blob/v1.10.0/internal/webrtc/README.md)

## Verify on the workstation

1. Open SoTeleop through the SSH dashboard tunnel and check that its live table
   and wrist tiles switch from an image to a video element. Chrome's
   `chrome://webrtc-internals` reports the selected transport and decoded frames.
2. Measure preview delay against a clock or flashing target in the camera view.
   Confirm both feeds remain responsive while the recorder is active and compare
   the saved camera cadence and control timing with the MJPEG baseline.
3. Stop only `so101-video-preview.service` and confirm the tiles recover to MJPEG.
   Start the service and reopen SoTeleop to negotiate again.

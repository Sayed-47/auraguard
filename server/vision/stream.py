"""Frame sources for the vision pipeline.

- :class:`WebcamSource` — local USB/built-in camera via OpenCV.
- :class:`MjpegSource` — ESP32-CAM-style MJPEG-over-HTTP stream, parsed with
  the standard library (no OpenCV needed on the gateway if it only serves a
  remote camera).
- :class:`ReplaySource` — deterministic frames for tests and demos.

All sources yield downscaled grayscale ``numpy`` frames plus a timestamp, and
raise :class:`SourceLost` when the feed is unavailable so the monitor can
report camera loss distinctly from "scene is still".
"""

from __future__ import annotations

import io
import sys
import time
import urllib.request

import numpy as np

GRAY_WIDTH = 96
GRAY_HEIGHT = 54


class SourceLost(IOError):
    """The camera/stream is not delivering frames right now."""


class FrameSource:
    name = "generic"

    def read(self) -> tuple[np.ndarray, float]:
        """Return (grayscale_frame, unix_timestamp) or raise SourceLost."""
        raise NotImplementedError

    def close(self) -> None:
        pass


def _downscale_gray(bgr: np.ndarray) -> np.ndarray:
    import cv2

    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    return cv2.resize(gray, (GRAY_WIDTH, GRAY_HEIGHT), interpolation=cv2.INTER_AREA)


class WebcamSource(FrameSource):
    def __init__(self, index: int = 0):
        self.name = f"webcam:{index}"
        self.index = index
        self._cap = None

    def _ensure(self):
        if self._cap is None or not self._cap.isOpened():
            import cv2

            backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
            self._cap = cv2.VideoCapture(self.index, backend)
            if not self._cap.isOpened():
                self._cap = None
                raise SourceLost(f"cannot open webcam {self.index}")

    def read(self):
        import cv2  # noqa: F401  (import checked in _ensure)

        self._ensure()
        ok, frame = self._cap.read()
        if not ok or frame is None:
            self.close()
            raise SourceLost("webcam frame grab failed")
        return _downscale_gray(frame), time.time()

    def close(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None


class MjpegSource(FrameSource):
    """Pull an MJPEG-over-HTTP stream (ESP32-CAM ``/stream`` endpoint)."""

    def __init__(self, url: str, timeout: float = 5.0):
        self.name = f"mjpeg:{url}"
        self.url = url
        self.timeout = timeout
        self._resp = None
        self._buffer = bytearray()

    def _ensure(self):
        if self._resp is None:
            request = urllib.request.Request(self.url, headers={"User-Agent": "auraguard-vision/1.0"})
            self._resp = urllib.request.urlopen(request, timeout=self.timeout)
            self._buffer = bytearray()

    def read(self):
        from PIL import Image

        self._ensure()
        try:
            while True:
                if self._resp is None:
                    raise SourceLost("MJPEG stream closed")
                chunk = self._resp.read(4096)
                if not chunk:
                    self.close()
                    raise SourceLost("MJPEG stream ended")
                self._buffer.extend(chunk)
                start = self._buffer.find(b"\xff\xd8")
                if start == -1:
                    if len(self._buffer) > 65536:
                        del self._buffer[:-1]
                    continue
                if start > 0:
                    del self._buffer[:start]
                end = self._buffer.find(b"\xff\xd9", 2)
                if end == -1:
                    if len(self._buffer) > 2_000_000:
                        self.close()
                        raise SourceLost("MJPEG frame exceeded 2 MB without an end marker")
                    continue
                jpeg = bytes(self._buffer[: end + 2])
                del self._buffer[: end + 2]
                image = Image.open(io.BytesIO(jpeg)).convert("L").resize((GRAY_WIDTH, GRAY_HEIGHT))
                return np.asarray(image, dtype=np.uint8), time.time()
        except (urllib.error.URLError, TimeoutError, ConnectionError, AttributeError) as exc:
            self.close()
            raise SourceLost(f"MJPEG stream error: {exc}") from exc

    def close(self) -> None:
        if self._resp is not None:
            try:
                self._resp.close()
            except Exception:
                pass
            self._resp = None


class ReplaySource(FrameSource):
    """Deterministic frames for tests: a callable (frame_index) -> ndarray."""

    def __init__(self, frames, fps: float = 5.0):
        self.name = "replay"
        self._frames = list(frames)
        self._fps = fps
        self._pos = 0

    def read(self):
        if self._pos >= len(self._frames):
            raise SourceLost("replay exhausted")
        frame = self._frames[self._pos]
        self._pos += 1
        return frame, time.time()

    @property
    def dt(self) -> float:
        return 1.0 / self._fps


def open_source(spec: str) -> FrameSource:
    """Open a camera spec: an integer webcam index or an http(s) MJPEG URL."""
    if spec is None:
        raise ValueError("camera spec required")
    text = str(spec).strip()
    if text.isdigit():
        return WebcamSource(int(text))
    if text.startswith("http://") or text.startswith("https://"):
        return MjpegSource(text)
    raise ValueError("camera must be a webcam index (0, 1, ...) or an http(s) MJPEG URL")

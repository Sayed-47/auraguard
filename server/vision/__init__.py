"""Camera-based baby-activity vision for AuraGuard.

Adds a third sensing modality next to sound and motion: a video feed (USB
webcam or an ESP32-CAM MJPEG stream) analyzed on the gateway for activity
level and movement absence. Deliberately classical (background-differencing,
not a cloud vision API) so frames never leave the nursery — same privacy
rule as the rest of the project. See ``docs/VISION.md``.
"""

try:
    from .analyze import ACTIVITY_LEVELS, MotionAnalyzer
    from .stream import (
        FrameSource,
        MjpegSource,
        ReplaySource,
        WebcamSource,
        open_source,
    )
except ImportError:  # direct run with server/ on sys.path
    from vision.analyze import ACTIVITY_LEVELS, MotionAnalyzer
    from vision.stream import (
        FrameSource,
        MjpegSource,
        ReplaySource,
        WebcamSource,
        open_source,
    )

__all__ = [
    "ACTIVITY_LEVELS",
    "FrameSource",
    "MjpegSource",
    "MotionAnalyzer",
    "ReplaySource",
    "WebcamSource",
    "open_source",
]

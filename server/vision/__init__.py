"""Camera-based baby-activity vision for AuraGuard.

Adds a third sensing modality next to sound and motion: a video feed (USB
webcam or an ESP32-CAM MJPEG stream) analyzed on the gateway for activity
level and movement absence. Deliberately classical (background-differencing,
not a cloud vision API) so frames never leave the nursery — same privacy
rule as the rest of the project. See ``docs/VISION.md``.
"""

def _load():
    try:
        from .analyze import ACTIVITY_LEVELS, MotionAnalyzer
        from .stream import FrameSource, MjpegSource, ReplaySource, WebcamSource, open_source
    except ImportError:
        try:
            from vision.analyze import ACTIVITY_LEVELS, MotionAnalyzer
            from vision.stream import FrameSource, MjpegSource, ReplaySource, WebcamSource, open_source
        except ImportError:
            # numpy/OpenCV are optional. The gateway still boots; camera mode
            # raises when something actually constructs a source.
            return (), None, None, None, None, None, None
    return ACTIVITY_LEVELS, MotionAnalyzer, FrameSource, MjpegSource, ReplaySource, WebcamSource, open_source


ACTIVITY_LEVELS, MotionAnalyzer, FrameSource, MjpegSource, ReplaySource, WebcamSource, open_source = _load()

__all__ = [
    "ACTIVITY_LEVELS",
    "FrameSource",
    "MjpegSource",
    "MotionAnalyzer",
    "ReplaySource",
    "WebcamSource",
    "open_source",
]

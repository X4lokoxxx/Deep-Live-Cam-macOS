from typing import Any
import cv2
import modules.globals  # Import the globals to check the color correction toggle


def get_video_frame(video_path: str, frame_number: int = 0) -> Any:
    # BUG-002 FIX: Use try-finally to ensure capture is always released
    capture = None
    try:
        capture = cv2.VideoCapture(video_path)
        if not capture.isOpened():
            return None

        # Set MJPEG format to ensure correct color space handling
        capture.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*'MJPG'))
        
        # Only force RGB conversion if color correction is enabled
        if modules.globals.color_correction:
            capture.set(cv2.CAP_PROP_CONVERT_RGB, 1)
        
        frame_total = capture.get(cv2.CAP_PROP_FRAME_COUNT)
        # BUG-010 FIX: Prevent negative frame index when frame_number is 0
        frame_index = max(0, min(int(frame_total) - 1, frame_number - 1)) if frame_number > 0 else 0
        capture.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
        has_frame, frame = capture.read()

        if has_frame and modules.globals.color_correction:
            # Convert the frame color if necessary
            frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

        return frame if has_frame else None
    finally:
        # BUG-002 FIX: Always release capture, even on error
        if capture is not None:
            capture.release()


def get_video_frame_total(video_path: str) -> int:
    # BUG-002 FIX: Use try-finally to ensure capture is always released
    capture = None
    try:
        capture = cv2.VideoCapture(video_path)
        if not capture.isOpened():
            return 0
        video_frame_total = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        return video_frame_total
    finally:
        if capture is not None:
            capture.release()

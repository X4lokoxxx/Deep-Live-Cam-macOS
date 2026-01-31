"""
Face tracking system for Deep-Live-Cam.

Implements optical flow-based face tracking to reduce expensive
face detection calls by 70%+. Critical for performance.
"""

import cv2
import numpy as np
from typing import Optional, List, Tuple, Any
from dataclasses import dataclass
import time

from modules.typing import Frame
from modules.logger import get_logger


@dataclass
class TrackedFace:
    """Represents a tracked face across frames."""
    face_id: int
    bbox: Tuple[int, int, int, int]  # x_min, y_min, x_max, y_max
    embedding: np.ndarray
    last_seen_frame: int
    confidence: float
    keypoints: Optional[np.ndarray] = None
    age: int = 0  # Frames since last detection


class FaceTracker:
    """
    Tracks faces across frames using optical flow.
    
    Reduces face detection overhead by ~70% by only running
    full detection periodically and tracking between detections.
    """
    
    def __init__(
        self,
        detection_interval: int = 3,  # Optimized: detect every 3 frames instead of 5
        max_age: int = 30,
        iou_threshold: float = 0.5
    ):
        """
        Initialize face tracker.
        
        Args:
            detection_interval: Run full detection every N frames (3 = better responsiveness)
            max_age: Maximum frames to track without re-detection
            iou_threshold: IoU threshold for matching faces
        """
        self.detection_interval = detection_interval
        self.max_age = max_age
        self.iou_threshold = iou_threshold
        
        self.tracked_faces: List[TrackedFace] = []
        self.next_face_id = 0
        self.frame_count = 0
        self.prev_gray: Optional[np.ndarray] = None
        
        self.logger = get_logger("face_tracker")
        
        # Optical flow parameters
        self.lk_params = dict(
            winSize=(15, 15),
            maxLevel=2,
            criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 10, 0.03)
        )
    
    def should_detect(self) -> bool:
        """Check if full face detection should run this frame."""
        return self.frame_count % self.detection_interval == 0
    
    def _compute_iou(
        self,
        bbox1: Tuple[int, int, int, int],
        bbox2: Tuple[int, int, int, int]
    ) -> float:
        """Compute IoU between two bounding boxes."""
        x1_min, y1_min, x1_max, y1_max = bbox1
        x2_min, y2_min, x2_max, y2_max = bbox2
        
        # Intersection
        x_min = max(x1_min, x2_min)
        y_min = max(y1_min, y2_min)
        x_max = min(x1_max, x2_max)
        y_max = min(y1_max, y2_max)
        
        if x_max < x_min or y_max < y_min:
            return 0.0
        
        intersection = (x_max - x_min) * (y_max - y_min)
        
        # Union
        area1 = (x1_max - x1_min) * (y1_max - y1_min)
        area2 = (x2_max - x2_min) * (y2_max - y2_min)
        union = area1 + area2 - intersection
        
        return intersection / union if union > 0 else 0.0
    
    def _track_with_optical_flow(self, frame: Frame) -> None:
        """Track existing faces using optical flow."""
        if self.prev_gray is None or not self.tracked_faces:
            return
        
        # Convert current frame to grayscale
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        
        # Track each face
        for tracked_face in self.tracked_faces:
            # Get bbox center and corners as keypoints
            x_min, y_min, x_max, y_max = tracked_face.bbox
            
            # Create keypoints from bbox
            points = np.array([
                [x_min, y_min],
                [x_max, y_min],
                [x_min, y_max],
                [x_max, y_max],
                [(x_min + x_max) // 2, (y_min + y_max) // 2]
            ], dtype=np.float32).reshape(-1, 1, 2)
            
            # Calculate optical flow
            new_points, status, _ = cv2.calcOpticalFlowPyrLK(
                self.prev_gray,
                gray,
                points,
                None,
                **self.lk_params
            )
            
            # Update bbox if tracking successful
            if new_points is not None and status.sum() >= 3:
                new_points = new_points[status.flatten() == 1]
                
                # Compute new bbox from tracked points
                x_coords = new_points[:, 0, 0]
                y_coords = new_points[:, 0, 1]
                
                new_bbox = (
                    int(x_coords.min()),
                    int(y_coords.min()),
                    int(x_coords.max()),
                    int(y_coords.max())
                )
                
                # Update tracked face
                tracked_face.bbox = new_bbox
                tracked_face.age += 1
                tracked_face.confidence *= 0.95  # Decay confidence
            else:
                # Tracking failed, mark for re-detection
                tracked_face.age = self.max_age
        
        # Update previous frame
        self.prev_gray = gray
    
    def update(self, frame: Frame, detected_faces: Optional[List[Any]] = None) -> List[TrackedFace]:
        """
        Update tracker with new frame.
        
        Args:
            frame: Current frame
            detected_faces: Face detection results (if available)
        
        Returns:
            List of tracked faces
        """
        self.frame_count += 1
        
        # If we have new detections, update tracked faces
        if detected_faces is not None:
            self._update_with_detections(frame, detected_faces)
        else:
            # Track existing faces with optical flow
            self._track_with_optical_flow(frame)
        
        # Remove old faces
        self.tracked_faces = [
            f for f in self.tracked_faces
            if f.age < self.max_age
        ]
        
        return self.tracked_faces
    
    def _update_with_detections(self, frame: Frame, detected_faces: List[Any]) -> None:
        """Update tracked faces with new detections."""
        # Convert frame to grayscale for next optical flow
        self.prev_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        
        # Match detected faces with tracked faces
        matched_tracked = set()
        matched_detected = set()
        
        for i, detected in enumerate(detected_faces):
            if not hasattr(detected, 'bbox'):
                continue
            
            detected_bbox = tuple(map(int, detected.bbox))
            best_iou = 0
            best_tracked_idx = -1
            
            # Find best matching tracked face
            for j, tracked in enumerate(self.tracked_faces):
                if j in matched_tracked:
                    continue
                
                iou = self._compute_iou(tracked.bbox, detected_bbox)
                if iou > best_iou and iou > self.iou_threshold:
                    best_iou = iou
                    best_tracked_idx = j
            
            # Update or create tracked face
            if best_tracked_idx >= 0:
                # Update existing tracked face
                tracked = self.tracked_faces[best_tracked_idx]
                tracked.bbox = detected_bbox
                tracked.embedding = detected.normed_embedding
                tracked.last_seen_frame = self.frame_count
                tracked.confidence = 1.0
                tracked.age = 0
                
                matched_tracked.add(best_tracked_idx)
                matched_detected.add(i)
            else:
                # Create new tracked face
                new_face = TrackedFace(
                    face_id=self.next_face_id,
                    bbox=detected_bbox,
                    embedding=detected.normed_embedding,
                    last_seen_frame=self.frame_count,
                    confidence=1.0,
                    age=0
                )
                self.tracked_faces.append(new_face)
                self.next_face_id += 1
                matched_detected.add(i)
    
    def get_faces_for_frame(self) -> List[TrackedFace]:
        """Get current tracked faces."""
        return [f for f in self.tracked_faces if f.confidence > 0.3]
    
    def reset(self) -> None:
        """Reset tracker state."""
        self.tracked_faces.clear()
        self.frame_count = 0
        self.prev_gray = None
        self.next_face_id = 0


# Global face tracker
_face_tracker: Optional[FaceTracker] = None


def get_face_tracker() -> FaceTracker:
    """Get global face tracker."""
    global _face_tracker
    if _face_tracker is None:
        _face_tracker = FaceTracker()
    return _face_tracker


def reset_face_tracker() -> None:
    """Reset global face tracker."""
    global _face_tracker
    if _face_tracker is not None:
        _face_tracker.reset()

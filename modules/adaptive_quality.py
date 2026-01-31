"""
Adaptive quality manager for Deep-Live-Cam.

Automatically adjusts processing quality based on system resources
to maintain smooth performance on constrained hardware (e.g., 8GB RAM).
"""

from typing import Optional
from dataclasses import dataclass
from enum import Enum

from modules.logger import get_logger
from modules.memory_manager import MemoryPressure, get_memory_manager
import modules.globals


class QualityLevel(Enum):
    """Processing quality levels."""
    ULTRA = "ultra"      # Maximum quality, all features enabled
    HIGH = "high"        # High quality, most features enabled
    MEDIUM = "medium"    # Balanced quality/performance
    LOW = "low"          # Performance priority, reduced quality
    MINIMAL = "minimal"  # Minimum quality for maximum performance


@dataclass
class QualitySettings:
    """Quality-specific settings."""
    level: QualityLevel
    detection_interval: int  # Frames between full face detections
    use_face_enhancer: bool
    use_mouth_mask: bool
    sharpness: float
    resolution_scale: float  # Scale factor for processing resolution


class AdaptiveQualityManager:
    """
    Manages adaptive quality scaling based on system resources.
    
    Automatically reduces quality when memory pressure is high
    to prevent crashes and maintain smooth performance.
    """
    
    # Quality presets
    QUALITY_PRESETS = {
        QualityLevel.ULTRA: QualitySettings(
            level=QualityLevel.ULTRA,
            detection_interval=1,  # Detect every frame
            use_face_enhancer=True,
            use_mouth_mask=True,
            sharpness=0.5,
            resolution_scale=1.0
        ),
        QualityLevel.HIGH: QualitySettings(
            level=QualityLevel.HIGH,
            detection_interval=3,
            use_face_enhancer=True,
            use_mouth_mask=True,
            sharpness=0.3,
            resolution_scale=1.0
        ),
        QualityLevel.MEDIUM: QualitySettings(
            level=QualityLevel.MEDIUM,
            detection_interval=5,
            use_face_enhancer=False,
            use_mouth_mask=True,
            sharpness=0.2,
            resolution_scale=0.9
        ),
        QualityLevel.LOW: QualitySettings(
            level=QualityLevel.LOW,
            detection_interval=10,
            use_face_enhancer=False,
            use_mouth_mask=False,
            sharpness=0.0,
            resolution_scale=0.75
        ),
        QualityLevel.MINIMAL: QualitySettings(
            level=QualityLevel.MINIMAL,
            detection_interval=15,
            use_face_enhancer=False,
            use_mouth_mask=False,
            sharpness=0.0,
            resolution_scale=0.5
        )
    }
    
    def __init__(self, initial_quality: QualityLevel = QualityLevel.HIGH):
        """
        Initialize adaptive quality manager.
        
        Args:
            initial_quality: Starting quality level
        """
        self.logger = get_logger("adaptive_quality")
        self.current_quality = initial_quality
        self.manual_override = False
        
        # Register memory pressure callbacks
        self._register_callbacks()
        
        # Apply initial settings
        self.apply_quality(self.current_quality)
        
        self.logger.info(f"Adaptive quality initialized at {initial_quality.value}")
    
    def _register_callbacks(self) -> None:
        """Register callbacks for memory pressure events."""
        mem_mgr = get_memory_manager()
        
        # Low pressure: can increase quality
        mem_mgr.register_callback(
            MemoryPressure.LOW,
            lambda: self._on_memory_pressure(MemoryPressure.LOW)
        )
        
        # Medium pressure: maintain current quality
        mem_mgr.register_callback(
            MemoryPressure.MEDIUM,
            lambda: self._on_memory_pressure(MemoryPressure.MEDIUM)
        )
        
        # High pressure: reduce quality
        mem_mgr.register_callback(
            MemoryPressure.HIGH,
            lambda: self._on_memory_pressure(MemoryPressure.HIGH)
        )
        
        # Critical pressure: minimize quality
        mem_mgr.register_callback(
            MemoryPressure.CRITICAL,
            lambda: self._on_memory_pressure(MemoryPressure.CRITICAL)
        )
    
    def _on_memory_pressure(self, pressure: MemoryPressure) -> None:
        """Handle memory pressure changes."""
        if self.manual_override:
            return
        
        # Map pressure to quality level
        pressure_to_quality = {
            MemoryPressure.LOW: QualityLevel.HIGH,
            MemoryPressure.MEDIUM: QualityLevel.MEDIUM,
            MemoryPressure.HIGH: QualityLevel.LOW,
            MemoryPressure.CRITICAL: QualityLevel.MINIMAL
        }
        
        target_quality = pressure_to_quality.get(pressure, QualityLevel.MEDIUM)
        
        if target_quality != self.current_quality:
            self.logger.info(
                f"Memory pressure {pressure.value} - "
                f"adjusting quality: {self.current_quality.value} -> {target_quality.value}"
            )
            self.apply_quality(target_quality)
    
    def apply_quality(self, quality: QualityLevel) -> None:
        """
        Apply quality settings to global configuration.
        
        Args:
            quality: Quality level to apply
        """
        settings = self.QUALITY_PRESETS[quality]
        
        # Update globals
        if hasattr(modules.globals, 'face_enhancer_enabled'):
            modules.globals.face_enhancer_enabled = settings.use_face_enhancer
        
        if hasattr(modules.globals, 'mouth_mask'):
            modules.globals.mouth_mask = settings.use_mouth_mask
        
        if hasattr(modules.globals, 'sharpness'):
            modules.globals.sharpness = settings.sharpness
        
        # Update face tracker detection interval
        try:
            from modules.face_tracker import get_face_tracker
            tracker = get_face_tracker()
            tracker.detection_interval = settings.detection_interval
        except (ImportError, AttributeError) as e:
            self.logger.debug(f"Could not update face tracker: {e}")
        
        self.current_quality = quality
        
        self.logger.debug(
            f"Applied {quality.value} quality: "
            f"detection_interval={settings.detection_interval}, "
            f"enhancer={settings.use_face_enhancer}, "
            f"sharpness={settings.sharpness}"
        )
    
    def set_quality(self, quality: QualityLevel, manual: bool = False) -> None:
        """
        Manually set quality level.
        
        Args:
            quality: Quality level to set
            manual: If True, prevents automatic adjustments
        """
        self.manual_override = manual
        self.apply_quality(quality)
        
        if manual:
            self.logger.info(f"Manual quality override: {quality.value}")
    
    def enable_auto_quality(self) -> None:
        """Re-enable automatic quality adjustments."""
        self.manual_override = False
        self.logger.info("Automatic quality adjustment enabled")
    
    def get_current_quality(self) -> QualityLevel:
        """Get current quality level."""
        return self.current_quality
    
    def get_current_settings(self) -> QualitySettings:
        """Get current quality settings."""
        return self.QUALITY_PRESETS[self.current_quality]


# Global adaptive quality manager
_quality_manager: Optional[AdaptiveQualityManager] = None


def init_adaptive_quality(initial_quality: QualityLevel = QualityLevel.HIGH) -> AdaptiveQualityManager:
    """
    Initialize global adaptive quality manager.
    
    Args:
        initial_quality: Starting quality level
    
    Returns:
        AdaptiveQualityManager instance
    """
    global _quality_manager
    _quality_manager = AdaptiveQualityManager(initial_quality)
    return _quality_manager


def get_quality_manager() -> AdaptiveQualityManager:
    """Get global adaptive quality manager."""
    global _quality_manager
    if _quality_manager is None:
        _quality_manager = init_adaptive_quality()
    return _quality_manager

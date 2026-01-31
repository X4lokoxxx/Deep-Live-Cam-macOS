"""
Custom exception hierarchy for Deep-Live-Cam.

This module defines all custom exceptions used throughout the application,
providing better error handling, debugging, and user feedback.
"""

from typing import Optional


class DeepLiveCamException(Exception):
    """Base exception for all Deep-Live-Cam errors."""
    
    def __init__(self, message: str, details: Optional[dict] = None):
        self.message = message
        self.details = details or {}
        super().__init__(self.message)
    
    def __str__(self) -> str:
        if self.details:
            details_str = ", ".join(f"{k}={v}" for k, v in self.details.items())
            return f"{self.message} ({details_str})"
        return self.message


# Configuration Errors
class ConfigurationError(DeepLiveCamException):
    """Raised when configuration is invalid or missing."""
    pass


class InvalidConfigError(ConfigurationError):
    """Raised when configuration values are invalid."""
    pass


# Model Errors
class ModelError(DeepLiveCamException):
    """Base exception for model-related errors."""
    pass


class ModelLoadError(ModelError):
    """Raised when a model fails to load."""
    pass


class ModelNotFoundError(ModelError):
    """Raised when a required model file is not found."""
    pass


class ModelInferenceError(ModelError):
    """Raised when model inference fails."""
    pass


# Face Processing Errors
class FaceProcessingError(DeepLiveCamException):
    """Base exception for face processing errors."""
    pass


class FaceDetectionError(FaceProcessingError):
    """Raised when face detection fails."""
    pass


class NoFaceDetectedError(FaceDetectionError):
    """Raised when no faces are detected in the image/frame."""
    pass


class MultipleFacesDetectedError(FaceDetectionError):
    """Raised when multiple faces are detected but only one is expected."""
    pass


class FaceSwapError(FaceProcessingError):
    """Raised when face swapping fails."""
    pass


class FaceEnhancementError(FaceProcessingError):
    """Raised when face enhancement fails."""
    pass


# Resource Errors
class ResourceError(DeepLiveCamException):
    """Base exception for resource-related errors."""
    pass


class ResourceExhaustedError(ResourceError):
    """Raised when system resources are exhausted (memory, GPU, etc)."""
    pass


class ResourceNotAvailableError(ResourceError):
    """Raised when a required resource is not available."""
    pass


# File I/O Errors
class FileError(DeepLiveCamException):
    """Base exception for file-related errors."""
    pass


class InvalidFileError(FileError):
    """Raised when a file is invalid or corrupted."""
    pass


class UnsupportedFormatError(FileError):
    """Raised when a file format is not supported."""
    pass


class FileNotFoundError(FileError):
    """Raised when a required file is not found."""
    pass


# Video Processing Errors
class VideoProcessingError(DeepLiveCamException):
    """Base exception for video processing errors."""
    pass


class VideoReadError(VideoProcessingError):
    """Raised when video reading fails."""
    pass


class VideoWriteError(VideoProcessingError):
    """Raised when video writing fails."""
    pass


class FrameExtractionError(VideoProcessingError):
    """Raised when frame extraction fails."""
    pass


# Camera Errors
class CameraError(DeepLiveCamException):
    """Base exception for camera-related errors."""
    pass


class CameraNotFoundError(CameraError):
    """Raised when the requested camera is not found."""
    pass


class CameraAccessError(CameraError):
    """Raised when camera access is denied."""
    pass


class CameraInitializationError(CameraError):
    """Raised when camera initialization fails."""
    pass


# Processing Pipeline Errors
class ProcessingError(DeepLiveCamException):
    """Base exception for processing pipeline errors."""
    pass


class ProcessingInterruptedError(ProcessingError):
    """Raised when processing is interrupted by user or system."""
    pass


class ProcessingTimeoutError(ProcessingError):
    """Raised when processing exceeds timeout."""
    pass


# UI Errors
class UIError(DeepLiveCamException):
    """Base exception for UI-related errors."""
    pass


class UIInitializationError(UIError):
    """Raised when UI initialization fails."""
    pass


# Security Errors
class SecurityError(DeepLiveCamException):
    """Base exception for security-related errors."""
    pass


class NSFWContentError(SecurityError):
    """Raised when NSFW content is detected and filtering is enabled."""
    pass


class PathTraversalError(SecurityError):
    """Raised when path traversal attempt is detected."""
    pass

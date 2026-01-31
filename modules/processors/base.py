"""
Base classes for processors in Deep-Live-Cam.

This module defines abstract base classes that all processors should inherit from,
providing a consistent interface and lifecycle management.
"""

from abc import ABC, abstractmethod
from typing import Any, Optional, Dict, List
from pathlib import Path
import numpy as np

from modules.typing import Frame
from modules.logger import get_logger
from modules.exceptions import ProcessingError, ModelLoadError


class BaseProcessor(ABC):
    """
    Abstract base class for all processors.
    
    Processors are responsible for specific tasks like face swapping,
    face enhancement, etc. They follow a consistent lifecycle:
    
    1. initialize() - Load models and allocate resources
    2. process() - Process data (called multiple times)
    3. cleanup() - Release resources
    """
    
    def __init__(self, name: str):
        """
        Initialize processor.
        
        Args:
            name: Processor name for logging
        """
        self.name = name
        self.logger = get_logger(f"processor.{name}")
        self._initialized = False
        self._resources: List[Any] = []
    
    @abstractmethod
    def initialize(self) -> None:
        """
        Initialize the processor.
        
        This method should:
        - Load ML models
        - Allocate GPU/CPU resources
        - Perform any one-time setup
        
        Raises:
            ModelLoadError: If model loading fails
            ResourceError: If resource allocation fails
        """
        pass
    
    @abstractmethod
    def cleanup(self) -> None:
        """
        Clean up processor resources.
        
        This method should:
        - Unload models
        - Release GPU/CPU resources
        - Close file handles
        """
        pass
    
    def __enter__(self):
        """Context manager entry."""
        if not self._initialized:
            self.initialize()
            self._initialized = True
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.cleanup()
        self._initialized = False
        return False
    
    def _register_resource(self, resource: Any) -> None:
        """
        Register a resource for automatic cleanup.
        
        Args:
            resource: Resource to track (should have a close() or release() method)
        """
        self._resources.append(resource)
    
    def _cleanup_resources(self) -> None:
        """Clean up all registered resources."""
        for resource in self._resources:
            try:
                if hasattr(resource, 'close'):
                    resource.close()
                elif hasattr(resource, 'release'):
                    resource.release()
            except Exception as e:
                self.logger.warning(f"Error cleaning up resource: {e}")
        
        self._resources.clear()


class BaseFrameProcessor(BaseProcessor):
    """
    Base class for processors that work on individual frames.
    
    Frame processors take a frame (numpy array) as input and return
    a processed frame as output.
    """
    
    @abstractmethod
    def process_frame(self, frame: Frame, **kwargs) -> Frame:
        """
        Process a single frame.
        
        Args:
            frame: Input frame (numpy array)
            **kwargs: Additional processor-specific parameters
        
        Returns:
            Processed frame (numpy array)
        
        Raises:
            ProcessingError: If processing fails
        """
        pass
    
    def pre_check(self) -> bool:
        """
        Pre-flight check before processing.
        
        Returns:
            True if processor is ready, False otherwise
        """
        return True
    
    def validate_frame(self, frame: Frame) -> None:
        """
        Validate input frame.
        
        Args:
            frame: Frame to validate
        
        Raises:
            ProcessingError: If frame is invalid
        """
        if frame is None:
            raise ProcessingError("Frame is None")
        
        if not isinstance(frame, np.ndarray):
            raise ProcessingError(f"Frame must be numpy array, got {type(frame)}")
        
        if frame.size == 0:
            raise ProcessingError("Frame is empty")
        
        if len(frame.shape) != 3:
            raise ProcessingError(f"Frame must be 3D array (H, W, C), got shape {frame.shape}")


class BaseBatchProcessor(BaseProcessor):
    """
    Base class for processors that work on batches of frames.
    
    Batch processors can optimize processing by handling multiple
    frames at once, which is more efficient for GPU operations.
    """
    
    def __init__(self, name: str, batch_size: int = 1):
        """
        Initialize batch processor.
        
        Args:
            name: Processor name
            batch_size: Number of frames to process in each batch
        """
        super().__init__(name)
        self.batch_size = batch_size
    
    @abstractmethod
    def process_batch(self, frames: List[Frame], **kwargs) -> List[Frame]:
        """
        Process a batch of frames.
        
        Args:
            frames: List of input frames
            **kwargs: Additional processor-specific parameters
        
        Returns:
            List of processed frames
        
        Raises:
            ProcessingError: If processing fails
        """
        pass
    
    def process_frame(self, frame: Frame, **kwargs) -> Frame:
        """
        Process a single frame by creating a batch of size 1.
        
        Args:
            frame: Input frame
            **kwargs: Additional parameters
        
        Returns:
            Processed frame
        """
        result = self.process_batch([frame], **kwargs)
        return result[0] if result else frame


class ModelFactory:
    """
    Factory for loading and managing ML models.
    
    This class provides a centralized way to load models with
    caching and resource management.
    """
    
    def __init__(self):
        self._models: Dict[str, Any] = {}
        self.logger = get_logger("model_factory")
    
    def load_model(
        self,
        model_name: str,
        model_path: Path,
        loader_func: callable,
        **loader_kwargs
    ) -> Any:
        """
        Load a model with caching.
        
        Args:
            model_name: Unique name for the model
            model_path: Path to model file
            loader_func: Function to load the model
            **loader_kwargs: Additional arguments for loader function
        
        Returns:
            Loaded model
        
        Raises:
            ModelLoadError: If model loading fails
        """
        # Check cache
        if model_name in self._models:
            self.logger.debug(f"Using cached model: {model_name}")
            return self._models[model_name]
        
        # Validate model file exists
        if not model_path.exists():
            raise ModelLoadError(
                f"Model file not found: {model_path}",
                details={"model_name": model_name, "path": str(model_path)}
            )
        
        # Load model
        try:
            self.logger.info(f"Loading model: {model_name} from {model_path}")
            model = loader_func(str(model_path), **loader_kwargs)
            self._models[model_name] = model
            return model
        except Exception as e:
            raise ModelLoadError(
                f"Failed to load model: {model_name}",
                details={"error": str(e), "path": str(model_path)}
            ) from e
    
    def unload_model(self, model_name: str) -> None:
        """
        Unload a model from cache.
        
        Args:
            model_name: Name of model to unload
        """
        if model_name in self._models:
            self.logger.info(f"Unloading model: {model_name}")
            del self._models[model_name]
    
    def unload_all(self) -> None:
        """Unload all cached models."""
        self.logger.info("Unloading all models")
        self._models.clear()
    
    def get_loaded_models(self) -> List[str]:
        """Get list of currently loaded model names."""
        return list(self._models.keys())


# Global model factory instance
_model_factory: Optional[ModelFactory] = None


def get_model_factory() -> ModelFactory:
    """Get global model factory instance."""
    global _model_factory
    if _model_factory is None:
        _model_factory = ModelFactory()
    return _model_factory

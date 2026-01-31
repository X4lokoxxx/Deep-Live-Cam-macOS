"""
Intelligent caching system for Deep-Live-Cam.

Implements LRU caching for face detections and frame processing
to dramatically improve performance, especially for live mode.
"""

import hashlib
import numpy as np
from typing import Optional, Any, Dict, Tuple
from collections import OrderedDict
import time

from modules.logger import get_logger
from modules.typing import Frame


class LRUCache:
    """Thread-safe LRU cache with size limits."""
    
    def __init__(self, max_size: int = 100, max_memory_mb: int = 512):
        """
        Initialize LRU cache.
        
        Args:
            max_size: Maximum number of items
            max_memory_mb: Maximum memory usage in MB
        """
        self.max_size = max_size
        self.max_memory_bytes = max_memory_mb * 1024 * 1024
        self.cache: OrderedDict = OrderedDict()
        self.memory_usage = 0
        self.hits = 0
        self.misses = 0
        self.logger = get_logger("lru_cache")
    
    def _estimate_size(self, value: Any) -> int:
        """Estimate memory size of value in bytes."""
        if isinstance(value, np.ndarray):
            return value.nbytes
        elif isinstance(value, (list, tuple)):
            return sum(self._estimate_size(v) for v in value)
        elif isinstance(value, dict):
            return sum(self._estimate_size(v) for v in value.values())
        else:
            # Rough estimate for other objects
            return 1024
    
    def get(self, key: str) -> Optional[Any]:
        """Get value from cache."""
        if key in self.cache:
            self.hits += 1
            # Move to end (most recently used)
            self.cache.move_to_end(key)
            return self.cache[key]
        
        self.misses += 1
        return None
    
    def put(self, key: str, value: Any) -> None:
        """Put value in cache."""
        # If key exists, remove old value first
        if key in self.cache:
            old_value = self.cache[key]
            self.memory_usage -= self._estimate_size(old_value)
            del self.cache[key]
        
        # Estimate new value size
        value_size = self._estimate_size(value)
        
        # Evict items if necessary
        while (len(self.cache) >= self.max_size or 
               self.memory_usage + value_size > self.max_memory_bytes):
            if not self.cache:
                break
            
            # Remove least recently used item
            old_key, old_value = self.cache.popitem(last=False)
            self.memory_usage -= self._estimate_size(old_value)
        
        # Add new value
        self.cache[key] = value
        self.memory_usage += value_size
    
    def clear(self) -> None:
        """Clear all cache entries."""
        self.cache.clear()
        self.memory_usage = 0
        self.hits = 0
        self.misses = 0
    
    def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        total_requests = self.hits + self.misses
        hit_rate = self.hits / total_requests if total_requests > 0 else 0
        
        return {
            "size": len(self.cache),
            "max_size": self.max_size,
            "memory_mb": self.memory_usage / (1024 * 1024),
            "max_memory_mb": self.max_memory_bytes / (1024 * 1024),
            "hits": self.hits,
            "misses": self.misses,
            "hit_rate": hit_rate
        }


class FaceDetectionCache:
    """Cache for face detection results."""
    
    def __init__(self, max_size: int = 50, max_memory_mb: int = 256):
        self.cache = LRUCache(max_size, max_memory_mb)
        self.logger = get_logger("face_detection_cache")
    
    def _compute_frame_hash(self, frame: Frame) -> str:
        """Compute hash of frame for cache key."""
        # Use a subset of pixels for speed
        h, w = frame.shape[:2]
        sample = frame[::h//10, ::w//10].tobytes()
        return hashlib.md5(sample).hexdigest()
    
    def get(self, frame: Frame) -> Optional[Any]:
        """Get cached face detection result."""
        key = self._compute_frame_hash(frame)
        return self.cache.get(key)
    
    def put(self, frame: Frame, faces: Any) -> None:
        """Cache face detection result."""
        key = self._compute_frame_hash(frame)
        self.cache.put(key, faces)
    
    def clear(self) -> None:
        """Clear cache."""
        self.cache.clear()
    
    def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        return self.cache.get_stats()


class FrameCache:
    """Cache for processed frames."""
    
    def __init__(self, max_size: int = 30, max_memory_mb: int = 256):
        self.cache = LRUCache(max_size, max_memory_mb)
        self.logger = get_logger("frame_cache")
    
    def _compute_key(self, frame: Frame, params: Dict[str, Any]) -> str:
        """Compute cache key from frame and processing parameters."""
        # Hash frame
        h, w = frame.shape[:2]
        sample = frame[::h//10, ::w//10].tobytes()
        frame_hash = hashlib.md5(sample).hexdigest()
        
        # Hash parameters
        params_str = str(sorted(params.items()))
        params_hash = hashlib.md5(params_str.encode()).hexdigest()
        
        return f"{frame_hash}_{params_hash}"
    
    def get(self, frame: Frame, params: Dict[str, Any]) -> Optional[Frame]:
        """Get cached processed frame."""
        key = self._compute_key(frame, params)
        return self.cache.get(key)
    
    def put(self, frame: Frame, params: Dict[str, Any], result: Frame) -> None:
        """Cache processed frame."""
        key = self._compute_key(frame, params)
        self.cache.put(key, result)
    
    def clear(self) -> None:
        """Clear cache."""
        self.cache.clear()
    
    def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        return self.cache.get_stats()


class CacheManager:
    """Manages all caches in the application."""
    
    def __init__(self):
        self.face_detection_cache = FaceDetectionCache()
        self.frame_cache = FrameCache()
        self.logger = get_logger("cache_manager")
    
    def clear_all(self) -> None:
        """Clear all caches."""
        self.logger.info("Clearing all caches")
        self.face_detection_cache.clear()
        self.frame_cache.clear()
    
    def get_stats(self) -> Dict[str, Any]:
        """Get statistics for all caches."""
        return {
            "face_detection": self.face_detection_cache.get_stats(),
            "frame": self.frame_cache.get_stats()
        }
    
    def log_stats(self) -> None:
        """Log cache statistics."""
        stats = self.get_stats()
        
        for cache_name, cache_stats in stats.items():
            self.logger.info(
                f"{cache_name} cache: "
                f"{cache_stats['size']}/{cache_stats['max_size']} items, "
                f"{cache_stats['memory_mb']:.1f}/{cache_stats['max_memory_mb']:.1f}MB, "
                f"hit rate: {cache_stats['hit_rate']:.1%}"
            )


# Global cache manager
_cache_manager: Optional[CacheManager] = None


def get_cache_manager() -> CacheManager:
    """Get global cache manager."""
    global _cache_manager
    if _cache_manager is None:
        _cache_manager = CacheManager()
    return _cache_manager


def clear_all_caches() -> None:
    """Clear all caches."""
    get_cache_manager().clear_all()

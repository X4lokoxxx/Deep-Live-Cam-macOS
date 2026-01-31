"""
Memory management system for Deep-Live-Cam.

This module provides intelligent memory management to handle the constraints
of systems with limited RAM (e.g., 8GB MacBook Pro M2).
"""

import psutil
import gc
from typing import Optional, Callable, Dict, Any
from dataclasses import dataclass
from enum import Enum
import threading
import time

from modules.logger import get_logger
from modules.exceptions import ResourceExhaustedError


class MemoryPressure(Enum):
    """Memory pressure levels."""
    LOW = "low"          # < 60% used
    MEDIUM = "medium"    # 60-75% used
    HIGH = "high"        # 75-85% used
    CRITICAL = "critical"  # > 85% used


@dataclass
class MemoryStats:
    """Memory usage statistics."""
    total_gb: float
    available_gb: float
    used_gb: float
    percent_used: float
    pressure: MemoryPressure
    
    def __str__(self) -> str:
        return (f"Memory: {self.used_gb:.2f}GB / {self.total_gb:.2f}GB "
                f"({self.percent_used:.1f}%) - {self.pressure.value}")


class MemoryManager:
    """
    Manages system memory usage and implements adaptive strategies.
    
    Features:
    - Real-time memory monitoring
    - Automatic garbage collection
    - Memory pressure callbacks
    - Adaptive quality scaling
    """
    
    def __init__(
        self,
        max_memory_gb: Optional[float] = None,
        check_interval: float = 1.0,
        enable_monitoring: bool = True
    ):
        """
        Initialize memory manager.
        
        Args:
            max_memory_gb: Maximum memory to use (None = auto-detect)
            check_interval: Interval for memory checks in seconds
            enable_monitoring: Enable background monitoring
        """
        self.logger = get_logger("memory_manager")
        
        # Get system memory info
        mem = psutil.virtual_memory()
        self.total_memory_gb = mem.total / (1024**3)
        
        # Set max memory (default to 75% of total)
        if max_memory_gb is None:
            self.max_memory_gb = self.total_memory_gb * 0.75
        else:
            self.max_memory_gb = min(max_memory_gb, self.total_memory_gb)
        
        self.check_interval = check_interval
        self.enable_monitoring = enable_monitoring
        
        # Callbacks for different pressure levels
        self._callbacks: Dict[MemoryPressure, list] = {
            MemoryPressure.LOW: [],
            MemoryPressure.MEDIUM: [],
            MemoryPressure.HIGH: [],
            MemoryPressure.CRITICAL: []
        }
        
        # Monitoring thread
        self._monitor_thread: Optional[threading.Thread] = None
        self._stop_monitoring = threading.Event()
        self._current_pressure = MemoryPressure.LOW
        
        self.logger.info(
            f"Memory manager initialized: "
            f"Total={self.total_memory_gb:.2f}GB, "
            f"Max={self.max_memory_gb:.2f}GB"
        )
    
    def get_stats(self) -> MemoryStats:
        """Get current memory statistics."""
        mem = psutil.virtual_memory()
        
        total_gb = mem.total / (1024**3)
        available_gb = mem.available / (1024**3)
        used_gb = mem.used / (1024**3)
        percent_used = mem.percent
        
        # Determine pressure level
        if percent_used < 60:
            pressure = MemoryPressure.LOW
        elif percent_used < 75:
            pressure = MemoryPressure.MEDIUM
        elif percent_used < 85:
            pressure = MemoryPressure.HIGH
        else:
            pressure = MemoryPressure.CRITICAL
        
        return MemoryStats(
            total_gb=total_gb,
            available_gb=available_gb,
            used_gb=used_gb,
            percent_used=percent_used,
            pressure=pressure
        )
    
    def check_available(self, required_gb: float) -> bool:
        """
        Check if required memory is available.
        
        Args:
            required_gb: Required memory in GB
        
        Returns:
            True if memory is available
        """
        stats = self.get_stats()
        return stats.available_gb >= required_gb
    
    def ensure_available(self, required_gb: float) -> None:
        """
        Ensure required memory is available, trigger cleanup if needed.
        
        Args:
            required_gb: Required memory in GB
        
        Raises:
            ResourceExhaustedError: If memory cannot be freed
        """
        if not self.check_available(required_gb):
            self.logger.warning(
                f"Insufficient memory, attempting cleanup "
                f"(need {required_gb:.2f}GB)"
            )
            
            # Force garbage collection
            self.force_gc()
            
            # Check again
            if not self.check_available(required_gb):
                stats = self.get_stats()
                raise ResourceExhaustedError(
                    f"Insufficient memory: need {required_gb:.2f}GB, "
                    f"available {stats.available_gb:.2f}GB",
                    details={"required_gb": required_gb, "available_gb": stats.available_gb}
                )
    
    def force_gc(self) -> None:
        """Force garbage collection to free memory."""
        self.logger.debug("Forcing garbage collection")
        gc.collect()
    
    def register_callback(
        self,
        pressure: MemoryPressure,
        callback: Callable[[], None]
    ) -> None:
        """
        Register callback for memory pressure level.
        
        Args:
            pressure: Pressure level to trigger on
            callback: Function to call when pressure is reached
        """
        self._callbacks[pressure].append(callback)
        self.logger.debug(f"Registered callback for {pressure.value} pressure")
    
    def _trigger_callbacks(self, pressure: MemoryPressure) -> None:
        """Trigger callbacks for given pressure level."""
        for callback in self._callbacks[pressure]:
            try:
                callback()
            except Exception as e:
                self.logger.error(f"Error in memory pressure callback: {e}")
    
    def _monitor_loop(self) -> None:
        """Background monitoring loop."""
        self.logger.info("Starting memory monitoring")
        
        while not self._stop_monitoring.is_set():
            try:
                stats = self.get_stats()
                
                # Check if pressure level changed
                if stats.pressure != self._current_pressure:
                    self.logger.info(
                        f"Memory pressure changed: "
                        f"{self._current_pressure.value} -> {stats.pressure.value}"
                    )
                    
                    # Trigger callbacks for new pressure level
                    self._trigger_callbacks(stats.pressure)
                    
                    # Update current pressure
                    self._current_pressure = stats.pressure
                
                # Log stats at high/critical pressure
                if stats.pressure in [MemoryPressure.HIGH, MemoryPressure.CRITICAL]:
                    self.logger.warning(str(stats))
                
                # Force GC at critical pressure
                if stats.pressure == MemoryPressure.CRITICAL:
                    self.force_gc()
                
            except Exception as e:
                self.logger.error(f"Error in memory monitoring: {e}")
            
            # Wait for next check
            self._stop_monitoring.wait(self.check_interval)
        
        self.logger.info("Memory monitoring stopped")
    
    def start_monitoring(self) -> None:
        """Start background memory monitoring."""
        if not self.enable_monitoring:
            return
        
        if self._monitor_thread is not None and self._monitor_thread.is_alive():
            self.logger.warning("Monitoring already running")
            return
        
        self._stop_monitoring.clear()
        self._monitor_thread = threading.Thread(
            target=self._monitor_loop,
            daemon=True,
            name="MemoryMonitor"
        )
        self._monitor_thread.start()
    
    def stop_monitoring(self) -> None:
        """Stop background memory monitoring."""
        if self._monitor_thread is None:
            return
        
        self.logger.info("Stopping memory monitoring")
        self._stop_monitoring.set()
        
        if self._monitor_thread.is_alive():
            self._monitor_thread.join(timeout=5.0)
    
    def __enter__(self):
        """Context manager entry."""
        self.start_monitoring()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.stop_monitoring()
        return False


# Global memory manager instance
_memory_manager: Optional[MemoryManager] = None


def init_memory_manager(
    max_memory_gb: Optional[float] = None,
    enable_monitoring: bool = True
) -> MemoryManager:
    """
    Initialize global memory manager.
    
    Args:
        max_memory_gb: Maximum memory to use
        enable_monitoring: Enable background monitoring
    
    Returns:
        MemoryManager instance
    """
    global _memory_manager
    _memory_manager = MemoryManager(
        max_memory_gb=max_memory_gb,
        enable_monitoring=enable_monitoring
    )
    return _memory_manager


def get_memory_manager() -> MemoryManager:
    """Get global memory manager instance."""
    global _memory_manager
    if _memory_manager is None:
        _memory_manager = init_memory_manager()
    return _memory_manager


def get_memory_stats() -> MemoryStats:
    """Get current memory statistics."""
    return get_memory_manager().get_stats()

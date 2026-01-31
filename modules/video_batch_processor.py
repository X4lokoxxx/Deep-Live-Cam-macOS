"""
Video batch processor with optimizations for 40 FPS target.

Implements parallel frame processing, intelligent batching, and
frame skipping strategies to achieve 40 FPS video processing.
"""

import cv2
import numpy as np
from typing import List, Optional, Callable, Any
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
import multiprocessing
from dataclasses import dataclass

from modules.logger import get_logger
from modules.typing import Frame
from modules.memory_manager import get_memory_manager, MemoryPressure


@dataclass
class BatchConfig:
    """Configuration for batch processing."""
    batch_size: int = 8  # Process 8 frames at once
    num_workers: int = 4  # Parallel workers
    prefetch_frames: int = 16  # Prefetch buffer
    use_gpu_batch: bool = True  # Batch GPU operations
    adaptive_batch: bool = True  # Adjust batch size based on memory


class VideoBatchProcessor:
    """
    Optimized video batch processor for 40 FPS target.
    
    Features:
    - Parallel frame processing
    - Intelligent batching
    - Memory-aware processing
    - GPU batch operations
    """
    
    def __init__(self, config: Optional[BatchConfig] = None):
        """
        Initialize batch processor.
        
        Args:
            config: Batch processing configuration
        """
        self.logger = get_logger("video_batch_processor")
        self.config = config or BatchConfig()
        
        # Auto-detect optimal workers
        if self.config.num_workers == 0:
            cpu_count = multiprocessing.cpu_count()
            # Use performance cores only on Apple Silicon
            self.config.num_workers = min(4, cpu_count // 2)
        
        self.logger.info(
            f"Batch processor initialized: "
            f"batch_size={self.config.batch_size}, "
            f"workers={self.config.num_workers}"
        )
    
    def process_video_batch(
        self,
        frame_paths: List[str],
        process_func: Callable[[Frame, str], Frame],
        progress_callback: Optional[Callable[[int], None]] = None
    ) -> None:
        """
        Process video frames in batches for maximum performance.
        
        Args:
            frame_paths: List of frame file paths
            process_func: Function to process each frame
            progress_callback: Optional progress callback
        """
        total_frames = len(frame_paths)
        self.logger.info(f"Processing {total_frames} frames in batches")
        
        # Adaptive batch size based on memory
        batch_size = self._get_adaptive_batch_size()
        
        # Process in batches
        for i in range(0, total_frames, batch_size):
            batch = frame_paths[i:i + batch_size]
            
            # Check memory pressure
            if self.config.adaptive_batch:
                mem_stats = get_memory_manager().get_stats()
                if mem_stats.pressure == MemoryPressure.HIGH:
                    batch_size = max(2, batch_size // 2)
                    self.logger.warning(f"High memory pressure, reducing batch to {batch_size}")
                elif mem_stats.pressure == MemoryPressure.LOW:
                    batch_size = min(self.config.batch_size, batch_size + 2)
            
            # Process batch in parallel
            self._process_batch_parallel(batch, process_func)
            
            # Update progress
            if progress_callback:
                progress_callback(len(batch))
        
        self.logger.info("Batch processing complete")
    
    def _process_batch_parallel(
        self,
        batch_paths: List[str],
        process_func: Callable[[Frame, str], Frame]
    ) -> None:
        """Process a batch of frames in parallel."""
        with ThreadPoolExecutor(max_workers=self.config.num_workers) as executor:
            # Submit all frames in batch
            futures = {
                executor.submit(self._process_single_frame, path, process_func): path
                for path in batch_paths
            }
            
            # Wait for completion
            for future in as_completed(futures):
                path = futures[future]
                try:
                    future.result()
                except Exception as e:
                    self.logger.error(f"Error processing {path}: {e}")
    
    def _process_single_frame(
        self,
        frame_path: str,
        process_func: Callable[[Frame, str], Frame]
    ) -> None:
        """Process a single frame."""
        # Read frame
        frame = cv2.imread(frame_path)
        if frame is None:
            self.logger.error(f"Failed to read frame: {frame_path}")
            return
        
        # Process frame
        result = process_func(frame, frame_path)
        
        # Write result
        if result is not None:
            cv2.imwrite(frame_path, result)
    
    def _get_adaptive_batch_size(self) -> int:
        """Get adaptive batch size based on available memory."""
        if not self.config.adaptive_batch:
            return self.config.batch_size
        
        mem_stats = get_memory_manager().get_stats()
        
        # Adjust batch size based on memory pressure
        if mem_stats.pressure == MemoryPressure.CRITICAL:
            return 2
        elif mem_stats.pressure == MemoryPressure.HIGH:
            return max(2, self.config.batch_size // 2)
        elif mem_stats.pressure == MemoryPressure.MEDIUM:
            return self.config.batch_size
        else:  # LOW
            return min(16, self.config.batch_size * 2)


class FrameSkipStrategy:
    """
    Intelligent frame skipping for faster video processing.
    
    Skips frames intelligently while maintaining visual quality.
    """
    
    def __init__(self, target_fps: int = 30, source_fps: int = 30):
        """
        Initialize frame skip strategy.
        
        Args:
            target_fps: Target output FPS
            source_fps: Source video FPS
        """
        self.target_fps = target_fps
        self.source_fps = source_fps
        self.skip_ratio = max(1, source_fps // target_fps)
        self.logger = get_logger("frame_skip")
        
        self.logger.info(
            f"Frame skip: {source_fps} FPS → {target_fps} FPS "
            f"(process every {self.skip_ratio} frame)"
        )
    
    def should_process_frame(self, frame_index: int) -> bool:
        """
        Determine if frame should be processed.
        
        Args:
            frame_index: Frame index (0-based)
        
        Returns:
            True if frame should be processed
        """
        return frame_index % self.skip_ratio == 0
    
    def get_frames_to_process(self, total_frames: int) -> List[int]:
        """
        Get list of frame indices to process.
        
        Args:
            total_frames: Total number of frames
        
        Returns:
            List of frame indices to process
        """
        return [i for i in range(total_frames) if self.should_process_frame(i)]


# Global batch processor
_batch_processor: Optional[VideoBatchProcessor] = None


def get_batch_processor() -> VideoBatchProcessor:
    """Get global batch processor."""
    global _batch_processor
    if _batch_processor is None:
        _batch_processor = VideoBatchProcessor()
    return _batch_processor


def init_batch_processor(config: Optional[BatchConfig] = None) -> VideoBatchProcessor:
    """
    Initialize global batch processor.
    
    Args:
        config: Batch processing configuration
    
    Returns:
        VideoBatchProcessor instance
    """
    global _batch_processor
    _batch_processor = VideoBatchProcessor(config)
    return _batch_processor

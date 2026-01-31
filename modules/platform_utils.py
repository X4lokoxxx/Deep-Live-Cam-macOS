"""
Platform-specific utilities and optimizations for Deep-Live-Cam.

This module provides platform detection and optimization utilities for
different hardware configurations (Apple Silicon, NVIDIA, AMD, Intel).
"""

import platform
import subprocess
from typing import List, Optional, Tuple, Dict
from dataclasses import dataclass
from enum import Enum

from modules.logger import get_logger


class Platform(Enum):
    """Supported platforms."""
    MACOS_APPLE_SILICON = "macos_apple_silicon"
    MACOS_INTEL = "macos_intel"
    LINUX_NVIDIA = "linux_nvidia"
    LINUX_AMD = "linux_amd"
    LINUX_INTEL = "linux_intel"
    WINDOWS_NVIDIA = "windows_nvidia"
    WINDOWS_AMD = "windows_amd"
    WINDOWS_INTEL = "windows_intel"
    UNKNOWN = "unknown"


@dataclass
class PlatformInfo:
    """Platform information."""
    system: str  # darwin, linux, windows
    machine: str  # arm64, x86_64, etc.
    platform: Platform
    cpu_cores: int
    performance_cores: int
    efficiency_cores: int
    has_gpu: bool
    gpu_type: Optional[str]
    recommended_providers: List[str]
    max_memory_gb: float


class PlatformDetector:
    """Detects platform and hardware capabilities."""
    
    def __init__(self):
        self.logger = get_logger("platform_detector")
        self._info: Optional[PlatformInfo] = None
    
    def detect(self) -> PlatformInfo:
        """Detect platform and hardware information."""
        if self._info is not None:
            return self._info
        
        system = platform.system().lower()
        machine = platform.machine().lower()
        
        # Detect CPU cores
        cpu_cores = self._get_cpu_count()
        perf_cores, eff_cores = self._get_core_types()
        
        # Detect GPU
        has_gpu, gpu_type = self._detect_gpu()
        
        # Determine platform
        plat = self._determine_platform(system, machine, gpu_type)
        
        # Get recommended execution providers
        providers = self._get_recommended_providers(plat, gpu_type)
        
        # Get available memory
        max_memory = self._get_available_memory()
        
        self._info = PlatformInfo(
            system=system,
            machine=machine,
            platform=plat,
            cpu_cores=cpu_cores,
            performance_cores=perf_cores,
            efficiency_cores=eff_cores,
            has_gpu=has_gpu,
            gpu_type=gpu_type,
            recommended_providers=providers,
            max_memory_gb=max_memory
        )
        
        self.logger.info(f"Detected platform: {plat.value}")
        self.logger.info(f"CPU: {cpu_cores} cores ({perf_cores}P + {eff_cores}E)")
        self.logger.info(f"GPU: {gpu_type if has_gpu else 'None'}")
        self.logger.info(f"Memory: {max_memory:.2f}GB")
        self.logger.info(f"Recommended providers: {providers}")
        
        return self._info
    
    def _get_cpu_count(self) -> int:
        """Get number of CPU cores."""
        import multiprocessing
        return multiprocessing.cpu_count()
    
    def _get_core_types(self) -> Tuple[int, int]:
        """
        Get performance and efficiency core counts.
        
        Returns:
            Tuple of (performance_cores, efficiency_cores)
        """
        system = platform.system().lower()
        machine = platform.machine().lower()
        
        # Apple Silicon has hybrid architecture
        if system == "darwin" and machine == "arm64":
            # M1/M2/M3 have different configurations
            # M1: 4P + 4E, M1 Pro/Max: 8P + 2E, M2: 4P + 4E, etc.
            # For now, assume M2 (4P + 4E)
            return (4, 4)
        
        # Other platforms: all cores are performance cores
        total = self._get_cpu_count()
        return (total, 0)
    
    def _detect_gpu(self) -> Tuple[bool, Optional[str]]:
        """
        Detect GPU type.
        
        Returns:
            Tuple of (has_gpu, gpu_type)
        """
        system = platform.system().lower()
        
        # Apple Silicon
        if system == "darwin" and platform.machine().lower() == "arm64":
            return (True, "Apple GPU")
        
        # NVIDIA GPU
        try:
            import torch
            if torch.cuda.is_available():
                gpu_name = torch.cuda.get_device_name(0)
                return (True, f"NVIDIA {gpu_name}")
        except (ImportError, RuntimeError) as e:
            self.logger.debug(f"CUDA check failed: {e}")
        
        # AMD GPU (ROCm)
        try:
            result = subprocess.run(
                ["rocm-smi", "--showproductname"],
                capture_output=True,
                text=True,
                timeout=2
            )
            if result.returncode == 0:
                return (True, "AMD GPU")
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError) as e:
            self.logger.debug(f"ROCm check failed: {e}")
        
        return (False, None)
    
    def _determine_platform(
        self,
        system: str,
        machine: str,
        gpu_type: Optional[str]
    ) -> Platform:
        """Determine specific platform."""
        if system == "darwin":
            if machine == "arm64":
                return Platform.MACOS_APPLE_SILICON
            else:
                return Platform.MACOS_INTEL
        
        elif system == "linux":
            if gpu_type and "NVIDIA" in gpu_type:
                return Platform.LINUX_NVIDIA
            elif gpu_type and "AMD" in gpu_type:
                return Platform.LINUX_AMD
            else:
                return Platform.LINUX_INTEL
        
        elif system == "windows":
            if gpu_type and "NVIDIA" in gpu_type:
                return Platform.WINDOWS_NVIDIA
            elif gpu_type and "AMD" in gpu_type:
                return Platform.WINDOWS_AMD
            else:
                return Platform.WINDOWS_INTEL
        
        return Platform.UNKNOWN
    
    def _get_recommended_providers(
        self,
        plat: Platform,
        gpu_type: Optional[str]
    ) -> List[str]:
        """Get recommended ONNX execution providers for platform."""
        if plat == Platform.MACOS_APPLE_SILICON:
            return ["coreml", "cpu"]
        
        elif plat in [Platform.LINUX_NVIDIA, Platform.WINDOWS_NVIDIA]:
            return ["cuda", "cpu"]
        
        elif plat in [Platform.LINUX_AMD, Platform.WINDOWS_AMD]:
            if plat == Platform.WINDOWS_AMD:
                return ["directml", "cpu"]
            else:
                return ["rocm", "cpu"]
        
        elif plat == Platform.WINDOWS_INTEL:
            return ["directml", "cpu"]
        
        elif plat in [Platform.LINUX_INTEL, Platform.MACOS_INTEL]:
            return ["openvino", "cpu"]
        
        return ["cpu"]
    
    def _get_available_memory(self) -> float:
        """Get available system memory in GB."""
        import psutil
        mem = psutil.virtual_memory()
        return mem.total / (1024**3)
    
    def get_optimal_thread_count(self) -> int:
        """Get optimal thread count for CPU processing."""
        if self._info is None:
            self.detect()
        
        # Use performance cores if available
        if self._info.performance_cores > 0:
            return self._info.performance_cores
        
        # Otherwise use all cores
        return self._info.cpu_cores
    
    def get_memory_limit_gb(self) -> float:
        """Get recommended memory limit in GB."""
        if self._info is None:
            self.detect()
        
        # Use 75% of available memory
        return self._info.max_memory_gb * 0.75
    
    def supports_fp16(self) -> bool:
        """Check if platform supports FP16 acceleration."""
        if self._info is None:
            self.detect()
        
        # Apple Silicon and modern NVIDIA GPUs support FP16
        return self._info.platform in [
            Platform.MACOS_APPLE_SILICON,
            Platform.LINUX_NVIDIA,
            Platform.WINDOWS_NVIDIA
        ]
    
    def get_optimization_flags(self) -> Dict[str, any]:
        """Get platform-specific optimization flags."""
        if self._info is None:
            self.detect()
        
        flags = {}
        
        # Apple Silicon optimizations
        if self._info.platform == Platform.MACOS_APPLE_SILICON:
            flags["use_metal"] = True
            flags["use_coreml"] = True
            flags["use_fp16"] = True
            flags["batch_size"] = 1  # Better for unified memory
        
        # NVIDIA optimizations
        elif self._info.platform in [Platform.LINUX_NVIDIA, Platform.WINDOWS_NVIDIA]:
            flags["use_cuda"] = True
            flags["use_fp16"] = True
            flags["batch_size"] = 4  # Can handle larger batches
        
        # CPU-only optimizations
        else:
            flags["use_mkl"] = True  # Intel MKL
            flags["batch_size"] = 1
        
        return flags


# Global platform detector instance
_platform_detector: Optional[PlatformDetector] = None


def get_platform_info() -> PlatformInfo:
    """Get platform information."""
    global _platform_detector
    if _platform_detector is None:
        _platform_detector = PlatformDetector()
    return _platform_detector.detect()


def get_recommended_providers() -> List[str]:
    """Get recommended execution providers for current platform."""
    return get_platform_info().recommended_providers


def get_optimal_thread_count() -> int:
    """Get optimal thread count for current platform."""
    global _platform_detector
    if _platform_detector is None:
        _platform_detector = PlatformDetector()
    return _platform_detector.get_optimal_thread_count()


def get_memory_limit_gb() -> float:
    """Get recommended memory limit for current platform."""
    global _platform_detector
    if _platform_detector is None:
        _platform_detector = PlatformDetector()
    return _platform_detector.get_memory_limit_gb()

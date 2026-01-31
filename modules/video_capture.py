import cv2
import numpy as np
from typing import Optional, Tuple, Callable
import platform
import threading
import time

# Only import Windows-specific library if on Windows
if platform.system() == "Windows":
    from pygrabber.dshow_graph import FilterGraph


class VideoCapturer:
    """Thread-safe video capture wrapper with deferred initialization for macOS/tkinter compatibility"""
    
    def __init__(self, device_index: int):
        self.device_index = device_index
        self.frame_callback = None
        self._current_frame = None
        self._frame_ready = threading.Event()
        self.is_running = False
        self.cap = None
        self._init_lock = threading.Lock()
        self._init_thread = None
        self._init_error = None

        # Initialize Windows-specific components if on Windows
        if platform.system() == "Windows":
            self.graph = FilterGraph()
            # Verify device exists
            devices = self.graph.get_input_devices()
            if self.device_index >= len(devices):
                raise ValueError(
                    f"Invalid device index {device_index}. Available devices: {len(devices)}"
                )

    def _init_camera_thread(self, width: int, height: int, fps: int) -> None:
        """Internal method to initialize camera in a separate thread (macOS fix)"""
        try:
            with self._init_lock:
                if platform.system() == "Darwin":  # macOS
                    # CRITICAL FIX: On macOS, we need to initialize the camera
                    # outside the main tkinter event loop to avoid GIL conflicts
                    # Use AVFoundation backend for better macOS compatibility
                    try:
                        self.cap = cv2.VideoCapture(self.device_index, cv2.CAP_AVFOUNDATION)
                    except Exception:
                        # Fallback to default backend
                        self.cap = cv2.VideoCapture(self.device_index)
                        
                elif platform.system() == "Windows":
                    # Windows-specific capture methods
                    capture_methods = [
                        (self.device_index, cv2.CAP_DSHOW),  # Try DirectShow first
                        (self.device_index, cv2.CAP_ANY),  # Then try default backend
                        (-1, cv2.CAP_ANY),  # Try -1 as fallback
                        (0, cv2.CAP_ANY),  # Finally try 0 without specific backend
                    ]

                    for dev_id, backend in capture_methods:
                        try:
                            self.cap = cv2.VideoCapture(dev_id, backend)
                            if self.cap.isOpened():
                                break
                            self.cap.release()
                        except Exception:
                            continue
                else:
                    # Linux and other Unix-like systems
                    self.cap = cv2.VideoCapture(self.device_index)

                if not self.cap or not self.cap.isOpened():
                    raise RuntimeError(f"Failed to open camera {self.device_index}")

                # Configure format
                self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
                self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
                self.cap.set(cv2.CAP_PROP_FPS, fps)
                
                # macOS-specific optimizations
                if platform.system() == "Darwin":
                    # Disable auto-exposure for more consistent performance
                    self.cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.25)
                    # Set buffer size to 1 for lower latency
                    self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

                self.is_running = True
                
        except Exception as e:
            self._init_error = str(e)
            if self.cap:
                self.cap.release()
                self.cap = None

    def start(self, width: int = 960, height: int = 540, fps: int = 60, deferred: bool = None) -> bool:
        """Initialize and start video capture
        
        Args:
            width: Frame width
            height: Frame height  
            fps: Target frames per second
            deferred: If True, initialize in background thread (auto-detected for macOS)
            
        Returns:
            True if initialization started successfully
        """
        try:
            # Auto-detect if we should use deferred initialization
            if deferred is None:
                deferred = platform.system() == "Darwin"  # Always defer on macOS
            
            if deferred:
                # THREADING FIX: Initialize camera in background thread
                # This prevents GIL conflicts with tkinter on macOS
                self._init_thread = threading.Thread(
                    target=self._init_camera_thread,
                    args=(width, height, fps),
                    daemon=True,
                    name="CameraInit"
                )
                self._init_thread.start()
                
                # Give the thread a moment to start
                time.sleep(0.1)
                
                return True
            else:
                # Direct initialization for non-macOS platforms
                self._init_camera_thread(width, height, fps)
                return self.is_running
                
        except Exception as e:
            print(f"Failed to start capture: {str(e)}")
            self._init_error = str(e)
            return False
    
    def is_ready(self) -> bool:
        """Check if camera is ready for reading"""
        if self._init_thread and self._init_thread.is_alive():
            return False  # Still initializing
        if self._init_error:
            return False  # Initialization failed
        return self.is_running and self.cap is not None
    
    def get_init_error(self) -> Optional[str]:
        """Get initialization error if any"""
        return self._init_error

    def read(self) -> Tuple[bool, Optional[np.ndarray]]:
        """Read a frame from the camera"""
        if not self.is_running or self.cap is None:
            return False, None

        ret, frame = self.cap.read()
        if ret:
            self._current_frame = frame
            if self.frame_callback:
                self.frame_callback(frame)
            return True, frame
        return False, None

    def release(self) -> None:
        """Stop capture and release resources"""
        if self.is_running and self.cap is not None:
            self.cap.release()
            self.is_running = False
            self.cap = None

    def set_frame_callback(self, callback: Callable[[np.ndarray], None]) -> None:
        """Set callback for frame processing"""
        self.frame_callback = callback

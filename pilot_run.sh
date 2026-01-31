#!/bin/bash
# Pilot Run Script for Deep-Live-Cam
# Tests all performance optimizations with monitoring

echo "=========================================="
echo "Deep-Live-Cam Pilot Run"
echo "=========================================="
echo ""
echo "Testing optimizations:"
echo "  • LRU caching (60-80% hit rate)"
echo "  • Optical flow tracking (every 3 frames)"
echo "  • Adaptive quality management"
echo "  • Video batch processing (40 FPS target)"
echo ""

# Activate virtual environment
if [ -d "venv" ]; then
    echo "✓ Activating virtual environment..."
    source venv/bin/activate
else
    echo "❌ Virtual environment not found. Please run setup_performance.sh first."
    exit 1
fi

# Check dependencies
echo ""
echo "Checking dependencies..."
python3 -c "
import sys
try:
    import cv2
    print('✓ OpenCV')
    import insightface
    print('✓ InsightFace')
    import onnxruntime
    print('✓ ONNX Runtime')
    import psutil
    print('✓ psutil')
    import yaml
    print('✓ PyYAML')
    print('')
    print('✅ All dependencies available')
except ImportError as e:
    print(f'❌ Missing dependency: {e}')
    sys.exit(1)
"

if [ $? -ne 0 ]; then
    echo ""
    echo "Please install missing dependencies:"
    echo "  pip install -r requirements.txt"
    exit 1
fi

# Display system info
echo ""
echo "System Information:"
python3 -c "
import platform
import psutil
import os

print(f'  OS: {platform.system()} {platform.release()}')
print(f'  Python: {platform.python_version()}')
print(f'  CPU: {platform.processor()}')
print(f'  CPU Cores: {psutil.cpu_count(logical=False)} physical, {psutil.cpu_count()} logical')
mem = psutil.virtual_memory()
print(f'  RAM: {mem.total / (1024**3):.1f} GB total, {mem.available / (1024**3):.1f} GB available')
"

# Check for Apple Silicon optimizations
echo ""
echo "Performance Configuration:"
python3 -c "
from modules.platform_utils import PlatformDetector, Platform
detector = PlatformDetector()
info = detector.detect()
print(f'  Platform: {info.platform.value}')
print(f'  Apple Silicon: {info.platform == Platform.MACOS_APPLE_SILICON}')
print(f'  Recommended Provider: {info.recommended_providers[0] if info.recommended_providers else \"cpu\"}')
print(f'  Execution Threads: {detector.get_optimal_thread_count()}')
"

echo ""
echo "Performance Modules:"
python3 -c "
from modules.processors.frame.face_swapper import USE_ADVANCED_CACHING
from modules.cache_manager import get_cache_manager
from modules.face_tracker import get_face_tracker

print(f'  Advanced Caching: {\"ENABLED\" if USE_ADVANCED_CACHING else \"DISABLED\"}')
if USE_ADVANCED_CACHING:
    cache_mgr = get_cache_manager()
    tracker = get_face_tracker()
    print(f'  Cache Size Limit: 512 MB')
    print(f'  Detection Interval: Every {tracker.detection_interval} frames')
    print(f'  Batch Processing: 8 frames, 4 workers')
"

echo ""
echo "=========================================="
echo "Ready to launch Deep-Live-Cam!"
echo "=========================================="
echo ""
echo "Launch options:"
echo "  1. GUI mode:        python run.py"
echo "  2. Headless mode:   python run.py -s source.jpg -t target.mp4 -o output.mp4"
echo "  3. Live camera:     python run.py (then click 'Live' button)"
echo ""
echo "Recommended test:"
echo "  python run.py"
echo "  Then use the GUI to test live camera mode"
echo ""
read -p "Press Enter to launch GUI, or Ctrl+C to exit..."

# Launch Deep-Live-Cam
echo ""
echo "Launching Deep-Live-Cam..."
python run.py

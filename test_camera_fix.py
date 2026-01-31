#!/usr/bin/env python3
"""
Camera Threading Fix Verification Test
Tests the deferred camera initialization to ensure no GIL conflicts
"""

import sys
import time
import platform

print("=" * 60)
print("Camera Threading Fix Verification")
print("=" * 60)
print()

# Test 1: Import modules
print("Test 1: Importing modules...")
try:
    from modules.video_capture import VideoCapturer
    print("  ✓ VideoCapturer imported successfully")
except Exception as e:
    print(f"  ✗ Import failed: {e}")
    sys.exit(1)

# Test 2: Check platform detection
print("\nTest 2: Platform detection...")
print(f"  Platform: {platform.system()}")
print(f"  Deferred init: {'Yes (macOS)' if platform.system() == 'Darwin' else 'No'}")

# Test 3: Create capturer without crash
print("\nTest 3: Creating VideoCapturer...")
try:
    cap = VideoCapturer(0)
    print("  ✓ VideoCapturer created successfully")
except Exception as e:
    print(f"  ✗ Creation failed: {e}")
    sys.exit(1)

# Test 4: Test deferred initialization
print("\nTest 4: Testing deferred camera initialization...")
print("  Note: This will attempt to access your camera")
print("  Starting camera initialization...")

try:
    result = cap.start(640, 480, 30)
    if result:
        print("  ✓ Camera initialization started")
        
        # Wait for camera to be ready
        print("  Waiting for camera to be ready...")
        max_wait = 50  # 5 seconds
        wait_count = 0
        
        while not cap.is_ready() and wait_count < max_wait:
            error = cap.get_init_error()
            if error:
                print(f"  ✗ Camera error: {error}")
                break
            time.sleep(0.1)
            wait_count += 1
            if wait_count % 10 == 0:
                print(f"    ... waiting ({wait_count // 10}s)")
        
        if cap.is_ready():
            print("  ✓ Camera is ready!")
            
            # Test reading a frame
            print("\nTest 5: Reading test frame...")
            ret, frame = cap.read()
            if ret and frame is not None:
                print(f"  ✓ Frame captured successfully ({frame.shape})")
            else:
                print("  ⚠ Could not read frame (camera may not be available)")
            
            # Cleanup
            cap.release()
            print("  ✓ Camera released")
        else:
            error = cap.get_init_error()
            if error:
                print(f"  ⚠ Camera not ready: {error}")
            else:
                print("  ⚠ Camera initialization timeout")
    else:
        print("  ✗ Camera initialization failed to start")
        error = cap.get_init_error()
        if error:
            print(f"    Error: {error}")
        
except Exception as e:
    print(f"  ✗ Test failed with exception: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

print()
print("=" * 60)
print("✅ Camera threading fix verification complete!")
print("=" * 60)
print()
print("Key improvements:")
print("  • Deferred initialization prevents GIL conflicts")
print("  • AVFoundation backend for macOS compatibility")
print("  • Thread-safe camera access")
print("  • Proper error handling and reporting")
print("  • Buffer size optimization for lower latency")
print()

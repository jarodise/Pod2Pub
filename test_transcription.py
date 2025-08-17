#!/usr/bin/env python3
"""Test script to verify parakeet-mlx is working."""

import sys
from pathlib import Path

try:
    from parakeet_mlx import from_pretrained
    print("✓ parakeet_mlx import successful")
except ImportError as e:
    print(f"✗ Failed to import parakeet_mlx: {e}")
    sys.exit(1)

try:
    print("Loading model: mlx-community/parakeet-tdt-0.6b-v2")
    model = from_pretrained("mlx-community/parakeet-tdt-0.6b-v2")
    print("✓ Model loaded successfully")
    print(f"Model type: {type(model)}")
    
    # Check if model has transcribe method
    if hasattr(model, 'transcribe'):
        print("✓ Model has transcribe method")
    else:
        print("✗ Model missing transcribe method")
        
except Exception as e:
    print(f"✗ Failed to load model: {e}")
    sys.exit(1)

print("\n✓ Transcription engine test passed!")
#!/usr/bin/env python3

import sys
import traceback

sys.path.insert(0, '/mnt/c/Users/formi/Desktop/descontoja')

print("Starting import test...", flush=True)

try:
    print("Importing actions router...", flush=True)
    from app.api.routes.actions import router
    print('Actions router imported successfully', flush=True)
except Exception as e:
    print(f'Actions router import failed: {e}', flush=True)
    traceback.print_exc()
    sys.exit(1)

print("Test completed successfully", flush=True)
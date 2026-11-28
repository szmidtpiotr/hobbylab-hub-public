"""Windows launcher: pythonw (no console window) starts the program from here.
Used by the Start menu shortcut and the sign-in Run key (step 9.4)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.chdir(HERE)

from hobbylab_bench.__main__ import main  # noqa: E402

sys.exit(main(sys.argv[1:] or ["desktop"]))

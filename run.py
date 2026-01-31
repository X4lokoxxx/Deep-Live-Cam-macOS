#!/usr/bin/env python3

# Import the tkinter fix to patch the ScreenChanged error
# BUG-005 FIX: Use the module from modules directory instead of root
from modules import tkinter_fix

from modules import core

if __name__ == '__main__':
    core.run()

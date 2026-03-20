#!/usr/bin/env python3
"""
Entry point for Swagging Gift Monorepo 
Run: python run.py
"""
import sys
from backend.main import main

if __name__ == "__main__":
    if "workflow" in sys.argv:
        from workflows_app.tasks import wf_app
        wf_app.start()
    else:
        main()

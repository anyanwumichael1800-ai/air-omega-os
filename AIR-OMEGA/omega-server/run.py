#!/usr/bin/env python3
"""Local development server:  python run.py"""
from dotenv import load_dotenv

load_dotenv()

import os  # noqa: E402

os.environ.setdefault("OMEGA_ENV", "development")

from omega import create_app  # noqa: E402

if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=int(os.getenv("PORT", "5000")), debug=False, threaded=True)

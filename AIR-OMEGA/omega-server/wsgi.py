"""Production entry point:  gunicorn wsgi:app -c gunicorn.conf.py"""
from dotenv import load_dotenv

load_dotenv()

from omega import create_app  # noqa: E402

app = create_app()

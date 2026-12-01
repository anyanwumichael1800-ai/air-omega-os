import multiprocessing
import os

bind = f"0.0.0.0:{os.getenv('PORT', '8080')}"
# gthread = many concurrent streaming chats per worker without blocking.
worker_class = "gthread"
workers = int(os.getenv("WEB_CONCURRENCY", min(4, multiprocessing.cpu_count() * 2 + 1)))
threads = int(os.getenv("WEB_THREADS", "8"))
timeout = 180            # long answers, image generation and TTS can take a while
graceful_timeout = 30
keepalive = 5
accesslog = "-"
errorlog = "-"

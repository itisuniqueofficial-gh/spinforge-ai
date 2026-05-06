import os


bind = f"0.0.0.0:{os.environ.get('PORT', '8000')}"
workers = 1
threads = 2
timeout = 300
graceful_timeout = 300
worker_class = "gthread"
accesslog = "-"
errorlog = "-"

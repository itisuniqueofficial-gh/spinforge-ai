import time
from pathlib import Path


def cleanup_old_files(directories, max_age_seconds):
    cutoff = time.time() - max_age_seconds
    for directory in directories:
        root = Path(directory)
        if not root.exists():
            continue
        for path in root.iterdir():
            if not path.is_file():
                continue
            try:
                if path.stat().st_mtime < cutoff:
                    path.unlink(missing_ok=True)
            except OSError:
                continue

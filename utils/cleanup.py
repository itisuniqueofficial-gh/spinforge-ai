import shutil
import time
from pathlib import Path


def cleanup_old_files(paths, max_age_seconds):
    cutoff = time.time() - max_age_seconds
    for item in paths:
        root = Path(item)
        if not root.exists():
            continue
        for path in root.iterdir():
            try:
                if path.name == ".gitkeep" or path.stat().st_mtime >= cutoff:
                    continue
                if path.is_dir():
                    shutil.rmtree(path, ignore_errors=True)
                elif path.is_file():
                    path.unlink(missing_ok=True)
            except OSError:
                continue

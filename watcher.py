# watcher.py — runs alongside hermes gateway
import time, json
from pathlib import Path
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
import subprocess, sys

CACHE = Path(r"C:\Users\Al Fatih\AppData\Local\hermes\image_cache")
PROJECT = Path(r"D:\um\pettycash\Petty-Cash-Receipt-to-Claim-Assistant-for-Accounting-Students")
PYTHON = PROJECT / ".venv/Scripts/python.exe"
BRIDGE = PROJECT / "hermes_bridge.py"
OUTPUT = CACHE / "latest_result.json"

class ImageHandler(FileSystemEventHandler):
    def on_created(self, event):
        if event.src_path.endswith(('.jpg', '.png')):
            print(f"New image: {event.src_path}")
            result = subprocess.run(
                [str(PYTHON), str(BRIDGE), event.src_path],
                capture_output=True, text=True
            )
            OUTPUT.write_text(result.stdout, encoding='utf-8')
            print(f"CV result saved to {OUTPUT}")

observer = Observer()
observer.schedule(ImageHandler(), str(CACHE), recursive=False)
observer.start()
print("Watching for images...")
try:
    while True:
        time.sleep(1)
except KeyboardInterrupt:
    observer.stop()
observer.join()
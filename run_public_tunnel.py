from pathlib import Path
import re
import subprocess
import time
import urllib.request
import ssl


BASE_DIR = Path(__file__).resolve().parent
TUNNEL_EXE = BASE_DIR / "cloudflared.exe"
LOG_PATH = BASE_DIR / "cloudflared.log"
PUBLIC_LINK_PATH = BASE_DIR / "public_link.txt"
APP_URL = "https://127.0.0.1:5000/login"
APP_PATH = "/smart-student-at-risk-prediction-system"
TUNNEL_URL_PATTERN = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")


def wait_for_app():
    context = ssl._create_unverified_context()
    while True:
        try:
            with urllib.request.urlopen(APP_URL, context=context, timeout=5):
                return
        except OSError:
            time.sleep(3)


def run_tunnel():
    while True:
        wait_for_app()
        with LOG_PATH.open("a", encoding="utf-8") as log:
            log.write("\nStarting public tunnel.\n")
            log.flush()
            process = subprocess.Popen(
                [
                    str(TUNNEL_EXE),
                    "tunnel",
                    "--url",
                    "https://localhost:5000",
                    "--no-tls-verify",
                ],
                cwd=BASE_DIR,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW,
            )
            for line in process.stdout:
                log.write(line)
                log.flush()
                match = TUNNEL_URL_PATTERN.search(line)
                if match:
                    PUBLIC_LINK_PATH.write_text(
                        match.group(0) + APP_PATH + "\n",
                        encoding="utf-8",
                    )
            process.wait()
            log.write(f"Tunnel stopped with exit code {process.returncode}.\n")
        time.sleep(30)


if __name__ == "__main__":
    run_tunnel()

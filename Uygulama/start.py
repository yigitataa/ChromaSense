"""Local starter for the ChromaSense V2.1 pilot. Uses an isolated Python environment."""
import hashlib
import json
import os
from pathlib import Path
import platform
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser

BASE = Path(__file__).resolve().parent
WIN = os.name == "nt"
ENV = BASE / ".venv"
PY = ENV / ("Scripts/python.exe" if WIN else "bin/python")
REQ = BASE / "requirements.txt"
HOST = "127.0.0.1"
PORT = 8792
URL = f"http://{HOST}:{PORT}"
os.chdir(BASE)
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
os.environ["PYTHONNOUSERSITE"] = "1"
os.environ["PYTHONUTF8"] = "1"


def ready():
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with client.open(URL + "/api/info", timeout=1) as r:
            return json.load(r).get("app") == "chromasense-v2"
    except (OSError, ValueError, AttributeError):
        return False


def setup():
    if sys.version_info[:2] not in [(3,11),(3,12),(3,13)]:
        raise SystemExit("Python 3.12 (64 bit) kurun ve tekrar deneyin.")
    if sys.platform == "darwin" and platform.machine() != "arm64":
        raise SystemExit("Bu paket Apple Silicon ve ARM64 Python gerektirir.")
    stamp = ENV / ".installed"
    digest = hashlib.sha256(REQ.read_bytes()).hexdigest()
    if not PY.is_file():
        print("Yalıtılmış Python ortamı hazırlanıyor…", flush=True)
        subprocess.run([sys.executable, "-m", "venv", str(ENV)], check=True)
    if not stamp.is_file() or stamp.read_text() != digest:
        print("İlk kurulum için paketler indiriliyor. Bu pencereyi açık bırakın.", flush=True)
        subprocess.run([str(PY), "-m", "pip", "install", "--disable-pip-version-check",
                        "--only-binary=:all:", "-r", str(REQ)], check=True)
        stamp.write_text(digest)


def show():
    print("ChromaSense hazır · " + URL, flush=True)
    if "--no-browser" not in sys.argv:
        webbrowser.open(URL, new=2)


def main():
    if ready():
        show()
        return
    with socket.socket() as sock:
        if sock.connect_ex((HOST, PORT)) == 0:
            raise SystemExit("8792 bağlantı noktası meşgul. Açık uygulamaları kontrol edin.")
    setup()
    print("Modeller açılıyor. Uygulamayı kapatmak için bu pencerede Ctrl+C kullanın.", flush=True)
    proc = subprocess.Popen([str(PY), "-m", "uvicorn", "backend.main:app",
                             "--host", HOST, "--port", str(PORT), "--no-access-log"])
    try:
        while proc.poll() is None:
            if ready():
                show()
                proc.wait()
                break
            time.sleep(.5)
        return proc.returncode
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("Durduruldu.")
    except (subprocess.CalledProcessError, OSError) as error:
        print(error)
        sys.exit("Kurulum tamamlanamadı. İnternet bağlantısını ve Python sürümünü kontrol edin.")

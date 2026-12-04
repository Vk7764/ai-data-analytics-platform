import atexit
import os
import subprocess
import tarfile
import urllib.request

# 1. Auto-parse multi-line .env secret if pasted as a single block in HF Secrets
for _k, _v in list(os.environ.items()):
    if "\n" in _v and "=" in _v:
        for _line in _v.splitlines():
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _ek, _ev = _line.split("=", 1)
                os.environ[_ek.strip()] = _ev.strip().strip('"').strip("'")

# 2. Restore SQLite database from Backblaze B2 and start Litestream replication
_litestream_proc = None

def _setup_litestream():
    global _litestream_proc
    if not os.environ.get("LITESTREAM_BUCKET"):
        print("LITESTREAM_BUCKET not set; skipping Litestream.")
        return

    db_path = "/app/backend/database/app_data.db"
    cfg_path = "/app/litestream.yml"
    bin_path = "/tmp/litestream"
    os.makedirs(os.path.dirname(db_path), exist_ok=True)

    try:
        if not os.path.exists(bin_path):
            url = "https://github.com/benbjohnson/litestream/releases/download/v0.3.13/litestream-v0.3.13-linux-amd64.tar.gz"
            tgz_path = "/tmp/litestream.tar.gz"
            print("Downloading Litestream v0.3.13...")
            urllib.request.urlretrieve(url, tgz_path)
            with tarfile.open(tgz_path, "r:gz") as tar:
                tar.extract("litestream", path="/tmp")
            os.chmod(bin_path, 0o755)
            os.remove(tgz_path)

        print("Restoring database from Backblaze B2 if backup exists...")
        subprocess.run(
            [bin_path, "restore", "-if-db-not-exists", "-if-replica-exists", "-config", cfg_path, db_path],
            check=False,
        )

        print("Starting Litestream continuous replication...")
        _litestream_proc = subprocess.Popen([bin_path, "replicate", "-config", cfg_path])

        def _cleanup():
            if _litestream_proc and _litestream_proc.poll() is None:
                _litestream_proc.terminate()
                try:
                    _litestream_proc.wait(timeout=10)
                except Exception:
                    _litestream_proc.kill()

        atexit.register(_cleanup)
    except Exception as exc:
        print(f"Litestream setup warning (continuing startup): {exc}")

_setup_litestream()

import huggingface_hub
if not hasattr(huggingface_hub, "HfFolder"):
    class _DummyHfFolder:
        @classmethod
        def get_token(cls): return None
        @classmethod
        def save_token(cls, token): pass
    huggingface_hub.HfFolder = _DummyHfFolder

import spaces
import gradio as gr
from backend.main import app as fastapi_app

@spaces.GPU
def zero_gpu_check():
    return "ZeroGPU Active and Running!"

with gr.Blocks() as demo:
    gr.Markdown("## AI Data Analytics Backend Server is Live")
    btn = gr.Button("Verify ZeroGPU Status")
    out = gr.Textbox(label="Status")
    btn.click(fn=zero_gpu_check, outputs=out)

if __name__ == "__main__":
    _, local_url, _ = demo.launch(
        server_name="0.0.0.0",
        server_port=7860,
        prevent_thread_lock=True
    )

    for route in fastapi_app.routes:
        demo.server_app.routes.insert(0, route)

    demo.server_app.user_middleware = fastapi_app.user_middleware
    demo.server_app.middleware_stack = demo.server_app.build_middleware_stack()

    print("FastAPI routes successfully mounted onto Gradio ZeroGPU server on port 7860!")
    demo.block_thread()
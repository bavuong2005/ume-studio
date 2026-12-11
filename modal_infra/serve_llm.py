"""Authenticated llama-server CUDA endpoint backed by a read-only Modal Volume."""
import os
import shutil
import subprocess
from pathlib import Path

import modal

APP_NAME = "gemma4-crack-chatbot"
VOLUME_NAME = "gemma4-31b-crack-weights"
MOUNT_DIR = "/models"
GPU_TYPE = "L4"
MODEL_FILENAME = "gemma-4-31b-jang-crack-Q4_K_M.gguf"
CTX_SIZE = "8192"
MODEL_ALIAS = "gemma-4-31b-crack"
PORT = 8000

app = modal.App(APP_NAME)
vol = modal.Volume.from_name(VOLUME_NAME, create_if_missing=False)
llama_image = modal.Image.from_registry(
    "ghcr.io/ggml-org/llama.cpp:server-cuda", add_python="3.12",
).entrypoint([])


@app.function(
    image=llama_image,
    gpu=GPU_TYPE,
    volumes={MOUNT_DIR: vol.read_only()},
    secrets=[modal.Secret.from_name("chatbot-secrets")],
    min_containers=0,
    max_containers=1,
    scaledown_window=120,
    timeout=600,
)
@modal.concurrent(max_inputs=8)
@modal.web_server(port=PORT, startup_timeout=180)
def serve():
    api_key = os.environ.get("CHATBOT_API_KEY")
    if not api_key:
        raise RuntimeError("Missing CHATBOT_API_KEY in Modal Secret chatbot-secrets")
    model_path = Path(MOUNT_DIR) / MODEL_FILENAME
    if not model_path.is_file():
        raise FileNotFoundError(f"Model missing: {model_path}; complete Phase 2 first")
    binary = "/app/llama-server" if Path("/app/llama-server").is_file() else shutil.which("llama-server")
    if not binary:
        raise FileNotFoundError("llama-server binary missing from CUDA image")
    cmd = [
        binary, "-m", str(model_path),
        "--host", "0.0.0.0", "--port", str(PORT),
        "-ngl", "999", "--flash-attn", "on", "--ctx-size", CTX_SIZE,
        "--alias", MODEL_ALIAS, "--api-key", api_key, "--metrics", "-lv", "4",
    ]
    print(f"[BOOT] {GPU_TYPE}; {MODEL_FILENAME}; ctx={CTX_SIZE}", flush=True)
    subprocess.Popen(cmd)


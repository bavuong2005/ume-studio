"""CPU-only Hugging Face -> Modal Volume downloader; never download locally."""
import os
from pathlib import Path, PurePosixPath

import modal

VOLUME_NAME = "gemma4-31b-crack-weights"
MOUNT_DIR = "/models"
DEFAULT_REPO_ID = "douyamv/Gemma-4-31B-JANG_4M-CRACK-GGUF"
DEFAULT_FILENAME = "gemma-4-31b-jang-crack-Q4_K_M.gguf"

app = modal.App("gemma4-crack-downloader")
vol = modal.Volume.from_name(VOLUME_NAME, create_if_missing=False)
download_image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install("huggingface_hub[hf_transfer]>=0.26.0,<1.0")
    .env({"HF_HUB_ENABLE_HF_TRANSFER": "1"})
)


@app.function(
    image=download_image,
    volumes={MOUNT_DIR: vol},
    secrets=[modal.Secret.from_name("chatbot-secrets")],
    timeout=3600,
    cpu=4.0,
    memory=8192,
)
def fetch_gguf(repo_id: str, filename: str, list_only: bool = False) -> None:
    from huggingface_hub import HfApi, hf_hub_download

    token = os.environ.get("HF_TOKEN") or None
    api = HfApi(token=token)
    if list_only:
        for name in sorted(api.list_repo_files(repo_id=repo_id)):
            if name.endswith(".gguf"):
                print(name)
        return

    relative = PurePosixPath(filename)
    if relative.is_absolute() or ".." in relative.parts or "\\" in filename or not filename.endswith(".gguf"):
        raise ValueError("filename must be a relative GGUF path inside /models")

    info = api.model_info(repo_id, files_metadata=True)
    entry = next((item for item in info.siblings if item.rfilename == filename), None)
    if entry is None or entry.size is None:
        raise ValueError(f"Missing GGUF file or size metadata: {filename}")
    target = Path(MOUNT_DIR) / filename
    if target.exists() and target.stat().st_size == entry.size:
        print(f"[SKIP] {target}: {entry.size} bytes (matches Hugging Face)")
        return

    print(f"[START] {repo_id}@{info.sha}: {filename} ({entry.size} bytes) -> {MOUNT_DIR}")
    downloaded = hf_hub_download(
        repo_id=repo_id, filename=filename, revision=info.sha,
        local_dir=MOUNT_DIR, token=token,
    )
    vol.commit()
    actual = Path(downloaded).stat().st_size
    if actual != entry.size:
        raise RuntimeError(f"Size mismatch: {actual} != {entry.size}")
    print(f"[DONE] Saved & committed: {downloaded}; {actual} bytes ({actual / 1024**3:.2f} GiB)")


@app.local_entrypoint()
def main(repo_id: str = DEFAULT_REPO_ID, filename: str = DEFAULT_FILENAME, list_only: bool = False):
    fetch_gguf.remote(repo_id=repo_id, filename=filename, list_only=list_only)

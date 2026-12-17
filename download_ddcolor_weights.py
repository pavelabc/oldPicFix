"""Download the DDColor Tiny checkpoint using parallel HTTP byte ranges."""

from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import hashlib
import time

import requests


URL = "https://hf-mirror.com/piddnad/ddcolor_paper_tiny/resolve/main/pytorch_model.bin"
SIZE = 220_372_845
SHA256 = "8a1277bc90a1bfbb6d2d83933a9a6bc821931879ca93e26e4fcec12165d41fce"
CHUNK_SIZE = 10 * 1024 * 1024
ROOT = Path(__file__).resolve().parent
MODEL_PATH = ROOT / "models" / "ddcolor_paper_tiny.pth"
CHUNK_DIR = ROOT / "models" / "ddcolor-download-chunks"


def download_range(start: int, end: int) -> tuple[int, Path]:
    path = CHUNK_DIR / f"ddcolor-{start:09d}.part"
    expected = end - start + 1
    for attempt in range(6):
        written = path.stat().st_size if path.exists() else 0
        if written == expected:
            return start, path
        if written > expected:
            path.unlink()
            written = 0
        offset = start + written
        try:
            with requests.get(
                URL + f"?range_start={offset}",
                headers={"Range": f"bytes={offset}-{end}"},
                stream=True,
                timeout=(30, 40),
            ) as response:
                response.raise_for_status()
                content_range = response.headers.get("Content-Range", "")
                if response.status_code != 206 or not content_range.startswith(f"bytes {offset}-{end}/"):
                    raise RuntimeError(f"Invalid range response: {response.status_code} {content_range}")
                with path.open("ab") as output:
                    for block in response.iter_content(chunk_size=64 * 1024):
                        if block:
                            output.write(block)
            if path.stat().st_size == expected:
                return start, path
        except requests.RequestException:
            if attempt == 5:
                raise
            time.sleep(1)
    raise RuntimeError(f"Range {start}-{end} is incomplete after retries")


def main() -> None:
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    CHUNK_DIR.mkdir(parents=True, exist_ok=True)
    ranges = [
        (start, min(start + CHUNK_SIZE, SIZE) - 1)
        for start in range(0, SIZE, CHUNK_SIZE)
    ]

    results = {}
    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = [executor.submit(download_range, start, end) for start, end in ranges]
        for future in as_completed(futures):
            start, path = future.result()
            results[start] = path
            print(f"Downloaded {min(start + CHUNK_SIZE, SIZE)} / {SIZE} bytes", flush=True)

    temporary_path = MODEL_PATH.with_suffix(MODEL_PATH.suffix + ".part")
    with temporary_path.open("wb") as output:
        for start, _ in ranges:
            with results[start].open("rb") as block:
                while data := block.read(1024 * 1024):
                    output.write(data)

    if temporary_path.stat().st_size != SIZE:
        temporary_path.unlink(missing_ok=True)
        raise RuntimeError("Assembled DDColor checkpoint has an unexpected size")
    digest = hashlib.sha256()
    with temporary_path.open("rb") as checkpoint:
        while block := checkpoint.read(1024 * 1024):
            digest.update(block)
    if digest.hexdigest() != SHA256:
        temporary_path.unlink(missing_ok=True)
        raise RuntimeError("DDColor checkpoint checksum does not match the official model")
    temporary_path.replace(MODEL_PATH)
    for path in results.values():
        path.unlink(missing_ok=True)
    CHUNK_DIR.rmdir()
    print(f"Checkpoint saved to {MODEL_PATH}")


if __name__ == "__main__":
    main()

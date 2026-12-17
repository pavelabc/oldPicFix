"""Local CPU DDColor inference service for black-and-white photo colorization."""

import os
import hashlib
import sys
import threading
import uuid
from pathlib import Path

import cv2
import torch
from flask import Flask, jsonify, request

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "ddcolor_upstream"))
from ddcolor import ColorizationPipeline, DDColor, build_ddcolor_model

MODEL_PATH = Path(os.environ.get("DDCOLOR_MODEL_PATH", ROOT / "models" / "ddcolor_paper_tiny.pth"))
OUTPUT_DIR = Path(os.environ.get("DDCOLOR_OUTPUT_DIR", ROOT / "colorize_results"))
INPUT_SIZE = int(os.environ.get("DDCOLOR_INPUT_SIZE", "512"))
CPU_THREADS = max(1, int(os.environ.get("DDCOLOR_CPU_THREADS", "4")))
MODEL_SIZE_BYTES = 220_372_845
MODEL_SHA256 = "8a1277bc90a1bfbb6d2d83933a9a6bc821931879ca93e26e4fcec12165d41fce"

app = Flask(__name__)
pipeline = None
inference_lock = threading.Lock()


def _load_model():
    global pipeline
    if pipeline is not None:
        return

    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not MODEL_PATH.is_file():
        app.logger.info("Downloading DDColor Tiny weights to %s", MODEL_PATH)
        from download_ddcolor_weights import main as download_weights

        download_weights()

    if MODEL_PATH.stat().st_size != MODEL_SIZE_BYTES:
        raise RuntimeError(
            f"DDColor checkpoint is incomplete: expected {MODEL_SIZE_BYTES} bytes, "
            f"found {MODEL_PATH.stat().st_size}; remove it and restart the service."
        )
    digest = hashlib.sha256()
    with MODEL_PATH.open("rb") as checkpoint:
        while block := checkpoint.read(1024 * 1024):
            digest.update(block)
    if digest.hexdigest() != MODEL_SHA256:
        raise RuntimeError("DDColor checkpoint checksum does not match the official Tiny model")

    torch.set_num_threads(CPU_THREADS)
    model = build_ddcolor_model(
        DDColor,
        model_path=str(MODEL_PATH),
        input_size=INPUT_SIZE,
        model_size="tiny",
        device=torch.device("cpu"),
    )
    pipeline = ColorizationPipeline(model, input_size=INPUT_SIZE, device=torch.device("cpu"))
    app.logger.info("DDColor Tiny ready on CPU (threads=%d)", CPU_THREADS)


@app.get("/health")
def health():
    return jsonify({"status": "success", "model": "ddcolor_paper_tiny", "loaded": pipeline is not None})


@app.post("/colorize")
def colorize():
    data = request.get_json(silent=True) or {}
    image_path = Path(str(data.get("image_path", ""))).expanduser()
    if not image_path.is_file():
        return jsonify({"status": "error", "message": "The uploaded source image could not be found."}), 400

    try:
        image = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
        if image is None:
            return jsonify({"status": "error", "message": "The source image format is not supported."}), 400

        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        output_path = OUTPUT_DIR / f"{image_path.stem}_{uuid.uuid4().hex[:12]}.jpg"
        with inference_lock:
            _load_model()
            result = pipeline.process(image)
        if not cv2.imwrite(str(output_path), result, [cv2.IMWRITE_JPEG_QUALITY, 95]):
            raise RuntimeError("Could not save the colorized image")

        return jsonify({"status": "success", "result_path": str(output_path.resolve())})
    except Exception as exc:
        app.logger.exception("DDColor inference failed")
        return jsonify({"status": "error", "message": str(exc)}), 500


if __name__ == "__main__":
    _load_model()
    app.run(
        host=os.environ.get("DDCOLOR_HOST", "127.0.0.1"),
        port=int(os.environ.get("DDCOLOR_PORT", "5003")),
        threaded=True,
    )

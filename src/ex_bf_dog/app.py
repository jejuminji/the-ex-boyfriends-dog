from __future__ import annotations

import base64
import json
import mimetypes
import os
import re
import tempfile
import threading
import time
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from urllib.parse import unquote, urlparse

from openai import OpenAI
from PIL import Image, UnidentifiedImageError

from .config import config_dir, image_model, load_api_key, save_api_key


ROOT_DIR = Path(__file__).resolve().parents[2]
STATIC_DIR = Path(__file__).resolve().parent / "static"
DEFAULT_PORT = 8787
APP_VERSION = "0.3-sprite-sheet-prompt"
MAX_REQUEST_BYTES = 16 * 1024 * 1024
MAX_IMAGE_BYTES = 3 * 1024 * 1024
REQUIRED_IMAGE_COUNT = 3
TARGET_IMAGE_EDGE = 500
SUPPORTED_MIME_TYPES = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
}

SPRITE_SHEET_SYSTEM_PROMPT = """You are a professional 2D sprite artist creating assets for a desktop pet app.

Use the provided reference images as the identity source for the same dog. Preserve the dog's exact breed impression, fur color, ear shape, face shape, eye expression, markings, body proportions, and overall personality. Do not create a generic dog.

Generate a single 4x2 sprite sheet containing exactly 8 separate action poses of this same dog. Each pose must be centered in its own equal-sized cell with consistent scale, consistent camera angle, and enough empty margin around the body for cropping.

The style should match the reference output: rough hand-drawn pencil sketch, loose scribbly lines, soft light watercolor coloring, charming imperfect doodle quality, warm emotional tone. It should look like a quick notebook drawing of a remembered dog, not a polished mascot or photorealistic image.

Actions, in this exact order from left to right, top row then bottom row:

1. Idle standing, relaxed and looking forward
2. Walking to the right, one front paw lifted
3. Running to the right, playful motion
4. Jumping upward, happy expression
5. Sitting and looking up
6. Sleeping curled up
7. Tail-wagging happy pose, excited face
8. Play bow, front legs low and rear up

Important layout rules:
- Exactly 8 poses
- One dog per cell
- No duplicated poses
- No text, labels, numbers, UI, watermark, collar tag text, or speech bubbles
- No extra animals or people
- No complex background scene
- Use a plain solid light background that is easy to remove later
- Keep the full body visible in every pose
- Keep the dog visually consistent across all 8 poses
- Avoid cropped ears, paws, or tail
- Avoid shadows that stick to the ground
- Avoid changing the dog's color or breed between poses

Output should be a clean sprite sheet suitable for cutting into 8 desktop pet animation frames."""


class UserError(Exception):
    pass


class ReusableHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def main() -> None:
    load_env_file(ROOT_DIR / ".env")
    preferred_port = int(os.getenv("EX_BF_DOG_PORT", str(DEFAULT_PORT)))
    server = make_server(preferred_port)
    host, port = server.server_address[:2]
    url = f"http://{host}:{port}"

    print("전남친의 강아지 프론트가 켜졌어요.")
    print(f"앱 버전: {APP_VERSION}")
    print(f"브라우저 주소: {url}")
    print("종료하려면 이 창에서 Ctrl+C를 누르세요.")

    if os.getenv("EX_BF_DOG_NO_BROWSER", "").strip() != "1":
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n닫을게요.")
    finally:
        server.server_close()


def load_env_file(path: Path) -> None:
    if not path.exists():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def make_server(preferred_port: int) -> ReusableHTTPServer:
    try:
        return ReusableHTTPServer(("127.0.0.1", preferred_port), RequestHandler)
    except OSError:
        return ReusableHTTPServer(("127.0.0.1", 0), RequestHandler)


class RequestHandler(BaseHTTPRequestHandler):
    server_version = "ExBfDog/0.1"

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/config":
            self.send_json(
                {
                    "hasApiKey": bool(load_api_key()),
                    "imageModel": image_model(),
                    "version": APP_VERSION,
                    "requiredCount": REQUIRED_IMAGE_COUNT,
                    "targetEdge": TARGET_IMAGE_EDGE,
                    "maxImageBytes": MAX_IMAGE_BYTES,
                }
            )
            return

        if path == "/":
            self.serve_file(STATIC_DIR / "index.html")
            return

        if path.startswith("/static/"):
            relative = unquote(path.removeprefix("/static/"))
            file_path = (STATIC_DIR / relative).resolve()
            try:
                file_path.relative_to(STATIC_DIR.resolve())
            except ValueError:
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            self.serve_file(file_path)
            return

        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        try:
            if path == "/api/generate":
                payload = self.read_json_body()
                self.send_json(generate_scribble(payload))
                return
            self.send_error(HTTPStatus.NOT_FOUND)
        except UserError as exc:
            self.send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
        except Exception as exc:
            self.send_json(
                {"error": f"생성 중 문제가 생겼어요: {exc}"},
                status=HTTPStatus.INTERNAL_SERVER_ERROR,
            )

    def read_json_body(self) -> dict:
        length = int(self.headers.get("Content-Length") or "0")
        if length <= 0:
            raise UserError("요청 내용이 비어 있어요.")
        if length > MAX_REQUEST_BYTES:
            raise UserError("업로드 요청이 너무 커요. 이미지 3장을 각각 3MB 이하로 줄여주세요.")

        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise UserError("요청 형식이 올바르지 않아요.") from exc
        if not isinstance(data, dict):
            raise UserError("요청 형식이 올바르지 않아요.")
        return data

    def serve_file(self, path: Path) -> None:
        if not path.exists() or not path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        mime_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        body = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{mime_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, payload: dict, status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        return


def generate_scribble(payload: dict) -> dict:
    api_key = (payload.get("apiKey") or load_api_key()).strip()
    if not api_key:
        raise UserError(".env 또는 화면 입력란에 OPENAI_API_KEY가 필요해요.")

    if payload.get("rememberKey") and payload.get("apiKey"):
        save_api_key(api_key)

    images = payload.get("images")
    if not isinstance(images, list) or len(images) != REQUIRED_IMAGE_COUNT:
        raise UserError("이미지는 정확히 3장이어야 해요.")

    notes = normalize_notes(payload.get("notes", ""))
    prompt = build_prompt(notes)
    output_size = os.getenv("EX_BF_DOG_OUTPUT_SIZE", "1536x1024").strip() or "1536x1024"
    quality = os.getenv("EX_BF_DOG_IMAGE_QUALITY", "low").strip() or "low"

    with tempfile.TemporaryDirectory(prefix="ex-bf-dog-") as tmp:
        temp_dir = Path(tmp)
        reference_paths = [
            decode_and_validate_image(item, index, temp_dir)
            for index, item in enumerate(images, start=1)
        ]

        files = [path.open("rb") for path in reference_paths]
        try:
            result = OpenAI(api_key=api_key).images.edit(
                model=image_model(),
                image=files,
                prompt=prompt,
                size=output_size,
                quality=quality,
                output_format="png",
                timeout=180,
            )
        finally:
            for file in files:
                file.close()

    if not result.data or not result.data[0].b64_json:
        raise UserError("OpenAI 응답에 이미지 데이터가 없어요.")

    image_base64 = result.data[0].b64_json
    saved_path = save_output_image(image_base64)
    return {
        "image": f"data:image/png;base64,{image_base64}",
        "filename": saved_path.name,
        "savedTo": str(saved_path),
        "model": image_model(),
    }


def decode_and_validate_image(item: object, index: int, temp_dir: Path) -> Path:
    if not isinstance(item, dict):
        raise UserError(f"{index}번 이미지 데이터가 올바르지 않아요.")

    data_url = str(item.get("dataUrl") or "")
    match = re.match(r"^data:(image/[a-zA-Z0-9.+-]+);base64,(.+)$", data_url, re.DOTALL)
    if not match:
        raise UserError(f"{index}번 이미지가 브라우저에서 제대로 읽히지 않았어요.")

    mime_type = match.group(1).lower()
    if mime_type not in SUPPORTED_MIME_TYPES:
        raise UserError(f"{index}번 이미지는 PNG, JPG, WebP 중 하나여야 해요.")

    try:
        raw = base64.b64decode(match.group(2), validate=True)
    except ValueError as exc:
        raise UserError(f"{index}번 이미지 인코딩이 올바르지 않아요.") from exc

    try:
        with Image.open(BytesIO(raw)) as image:
            image.load()
            normalized = normalize_reference_image(image)
    except (OSError, UnidentifiedImageError) as exc:
        raise UserError(f"{index}번 이미지를 열 수 없어요.") from exc

    if len(normalized) > MAX_IMAGE_BYTES:
        raise UserError(f"{index}번 이미지를 3MB 이하로 압축하지 못했어요.")

    out_path = temp_dir / f"reference-{index}.jpg"
    out_path.write_bytes(normalized)
    return out_path


def normalize_reference_image(image: Image.Image) -> bytes:
    width, height = image.size
    if width <= 0 or height <= 0:
        raise UserError("이미지 크기가 올바르지 않아요.")

    scale = TARGET_IMAGE_EDGE / max(width, height)
    target_size = (
        max(1, round(width * scale)),
        max(1, round(height * scale)),
    )

    if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        background = Image.new("RGBA", rgba.size, (255, 250, 242, 255))
        background.alpha_composite(rgba)
        prepared = background.convert("RGB")
    else:
        prepared = image.convert("RGB")

    resampling = getattr(Image.Resampling, "LANCZOS", Image.LANCZOS)
    resized = prepared.resize(target_size, resampling)

    for quality in (88, 78, 68, 58):
        buffer = BytesIO()
        resized.save(buffer, format="JPEG", quality=quality, optimize=True)
        if buffer.tell() <= MAX_IMAGE_BYTES:
            return buffer.getvalue()

    return buffer.getvalue()


def normalize_notes(value: object) -> str:
    text = str(value or "").strip()
    text = re.sub(r"\s+", " ", text)
    return text[:500]


def build_prompt(notes: str) -> str:
    prompt = SPRITE_SHEET_SYSTEM_PROMPT
    if notes:
        prompt += f"\n\nAdditional user notes to respect: {notes}."
    return prompt


def save_output_image(image_base64: str) -> Path:
    output_dir = config_dir() / "outputs"
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    path = output_dir / f"ex-bf-dog-sprite-sheet-{stamp}.png"
    path.write_bytes(base64.b64decode(image_base64))
    return path

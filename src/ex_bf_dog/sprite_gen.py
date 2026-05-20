"""Generate an 8-pose sprite set of the user's dog using gpt-image-2.

Each pose is one Images.edit call that takes the user's reference photos as
multi-image input plus a pose-specific text prompt. The model is asked for a
transparent background; we additionally re-threshold the alpha at load time
(see sprites._harden_edges) to avoid color-key fringe.

Poses are parallelized with a thread pool to cut wall time roughly 8x.
"""
from __future__ import annotations

import base64
import concurrent.futures
from pathlib import Path
from typing import Callable, Iterable

from openai import OpenAI

from .config import image_model, sprite_size


# Filenames mirror sub-cat / sprites.POSE_FILES so the loader is symmetrical.
POSES: list[tuple[str, str]] = [
    ("pose_1.png", "sitting calmly, body facing the camera, alert eyes, mouth closed, side-light, full-body visible"),
    ("pose_2.png", "viewed from BEHIND, walking away from the camera, tail visible, back legs mid-stride, full body"),
    ("pose_3.png", "curled up sleeping on its side, eyes closed, relaxed posture, full body"),
    ("pose_4.png", "standing on all four legs, ears perked up, head tilted slightly, attentive expression, full body"),
    ("pose_5.png", "SIDE PROFILE walking pose, mid-stride, front-left leg lifted, tail level, full body"),
    ("pose_6.png", "compact sitting pose, smaller appearance, paws together, looking slightly down, full body"),
    ("pose_7.png", "mouth open slightly with tongue showing as if happily talking or panting, ears relaxed, full body"),
    ("pose_8.png", "playful bounce pose, front paws lifted off the ground, tail up, joyful expression, full body"),
]


SHARED_PROMPT = (
    "Generate a transparent-background PNG sprite of the SAME individual dog "
    "shown in the reference images. Match the breed, fur color and pattern, "
    "ear shape, eye color, and size exactly — this must look like the same "
    "specific dog, not a generic lookalike. "
    "Soft cute illustrated style, clean outlines, even lighting, no shadow on "
    "the ground, no background scenery, no text, no props. The dog is the only "
    "subject and must fill most of the frame."
)


def _client(api_key: str | None = None) -> OpenAI:
    return OpenAI(api_key=api_key) if api_key else OpenAI()


def _generate_one(
    client: OpenAI,
    reference_paths: list[Path],
    pose_filename: str,
    pose_desc: str,
    out_dir: Path,
) -> Path:
    files = [open(p, "rb") for p in reference_paths]
    try:
        result = client.images.edit(
            model=image_model(),
            image=files,
            prompt=f"{SHARED_PROMPT} Pose: {pose_desc}.",
            size=sprite_size(),
            background="transparent",
        )
    finally:
        for f in files:
            f.close()

    if not result.data or not result.data[0].b64_json:
        raise RuntimeError(f"No image data for {pose_filename}")
    out_path = out_dir / pose_filename
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(base64.b64decode(result.data[0].b64_json))
    return out_path


def generate_sprite_set(
    reference_paths: Iterable[Path],
    out_dir: Path,
    *,
    api_key: str | None = None,
    on_progress: Callable[[str, int, int], None] | None = None,
    max_workers: int = 4,
) -> list[Path]:
    """Generate all 8 pose PNGs into out_dir.

    on_progress(filename, done, total) is called from the worker threads as
    each pose finishes — keep it thread-safe.
    """
    refs = list(reference_paths)
    if not refs:
        raise ValueError("At least one reference photo is required")

    client = _client(api_key)
    total = len(POSES)
    done = 0
    results: list[Path] = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {
            pool.submit(_generate_one, client, refs, fn, desc, out_dir): fn
            for fn, desc in POSES
        }
        for fut in concurrent.futures.as_completed(futures):
            fn = futures[fut]
            try:
                path = fut.result()
                results.append(path)
            except Exception as e:
                if on_progress:
                    on_progress(f"{fn} 실패: {e}", done, total)
                raise
            done += 1
            if on_progress:
                on_progress(fn, done, total)

    return results

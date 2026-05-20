"""Regenerate the 8-pose sprite set from existing references without going through onboarding.

Usage:
    python scripts/generate_sprites.py
"""
from __future__ import annotations

import sys
from pathlib import Path

# allow running from project root
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.ex_bf_dog import config as cfg
from src.ex_bf_dog.sprite_gen import POSES, generate_sprite_set


def main() -> None:
    dog = cfg.load_dog()
    if dog is None or not dog.reference_paths:
        print("등록된 강아지가 없어요. 먼저 앱을 실행해서 등록 플로우를 끝내세요.")
        sys.exit(1)
    refs = [Path(p) for p in dog.reference_paths if Path(p).exists()]
    if not refs:
        print("레퍼런스 사진 파일이 사라졌어요.")
        sys.exit(1)

    out_dir = cfg.sprites_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"생성 시작 ({len(POSES)}장) → {out_dir}")

    def progress(fn: str, done: int, total: int) -> None:
        print(f"  [{done}/{total}] {fn}")

    generate_sprite_set(refs, out_dir, on_progress=progress)
    dog.sprites_ready = True
    cfg.save_dog(dog)
    print("완료")


if __name__ == "__main__":
    main()

"""Persistent user config stored under %APPDATA%\\ex-bf-dog\\.

Keeps the dog's identity, reference photo paths, and the OpenAI API key
across runs. Sprites are stored beside the config (not in the project tree)
because they're personal to the user.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path


DEFAULT_DOG_NAME = "콩이"


def config_dir() -> Path:
    base = os.getenv("APPDATA") or str(Path.home())
    return Path(base) / "ex-bf-dog"


def config_path() -> Path:
    return config_dir() / "config.json"


def references_dir() -> Path:
    return config_dir() / "references"


def sprites_dir() -> Path:
    return config_dir() / "sprites"


@dataclass
class DogProfile:
    name: str = DEFAULT_DOG_NAME
    breed: str = ""
    personality: str = ""
    ex_owner_name: str = ""
    appearance_notes: str = ""
    reference_paths: list[str] = field(default_factory=list)
    sprites_ready: bool = False

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "breed": self.breed,
            "personality": self.personality,
            "ex_owner_name": self.ex_owner_name,
            "appearance_notes": self.appearance_notes,
            "reference_paths": list(self.reference_paths),
            "sprites_ready": bool(self.sprites_ready),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "DogProfile":
        return cls(
            name=(data.get("name") or DEFAULT_DOG_NAME).strip() or DEFAULT_DOG_NAME,
            breed=(data.get("breed") or "").strip(),
            personality=(data.get("personality") or "").strip(),
            ex_owner_name=(data.get("ex_owner_name") or "").strip(),
            appearance_notes=(data.get("appearance_notes") or "").strip(),
            reference_paths=list(data.get("reference_paths") or []),
            sprites_ready=bool(data.get("sprites_ready", False)),
        )


def load_user_config() -> dict:
    path = config_path()
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_user_config(cfg: dict) -> None:
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def load_dog() -> DogProfile | None:
    raw = load_user_config().get("dog")
    if not raw:
        return None
    try:
        return DogProfile.from_dict(raw)
    except Exception:
        return None


def save_dog(dog: DogProfile) -> None:
    cfg = load_user_config()
    cfg["dog"] = dog.to_dict()
    save_user_config(cfg)


def load_api_key() -> str:
    env = (os.getenv("OPENAI_API_KEY") or "").strip()
    if env:
        return env
    return (load_user_config().get("openai_api_key") or "").strip()


def save_api_key(key: str) -> None:
    cfg = load_user_config()
    cfg["openai_api_key"] = key.strip()
    save_user_config(cfg)
    os.environ["OPENAI_API_KEY"] = key.strip()


def clear_api_key() -> None:
    cfg = load_user_config()
    cfg.pop("openai_api_key", None)
    save_user_config(cfg)
    os.environ.pop("OPENAI_API_KEY", None)


def has_jongseong(ch: str) -> bool:
    if not ch:
        return False
    code = ord(ch[-1])
    if 0xAC00 <= code <= 0xD7A3:
        return (code - 0xAC00) % 28 != 0
    return False


def particle_ga(name: str) -> str:
    """'콩이' → '가', '두부' → '가', '밍' → '이'."""
    return "이" if has_jongseong(name) else "가"


def particle_wa(name: str) -> str:
    return "과" if has_jongseong(name) else "와"


def text_model() -> str:
    return os.getenv("EX_BF_DOG_TEXT_MODEL", "gpt-5.4")


def image_model() -> str:
    return os.getenv("EX_BF_DOG_IMAGE_MODEL", "gpt-image-2")


def sprite_size() -> str:
    return os.getenv("EX_BF_DOG_SPRITE_SIZE", "1024x1024")

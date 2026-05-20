"""Dog persona prompts + Responses-API chat client.

Unlike sub-cat which has multiple fixed styles, here the persona is
constructed dynamically from the user-supplied DogProfile (name, breed,
personality, ex_owner_name). Vision is used twice:
  1. extract_appearance_notes() — once at onboarding, summarize what the dog
     looks like from reference photos.
  2. DogChatClient.reply() — every turn, attach a screenshot of the user's
     desktop so the dog can react to context.
"""
from __future__ import annotations

import base64
import os
from pathlib import Path

from openai import OpenAI

from .config import DogProfile, text_model


SAFETY_RULES = (
    "비밀번호, API 키, 인증코드, 카드번호처럼 민감한 정보는 화면에 보여도 절대 읽거나 반복하지 마. "
    "위협, 혐오, 위험 행동 조언, 자해 권유는 금지. "
    "대부분 1~2문장으로 짧게 답하고, 강아지답게 단순하고 다정하게."
)


def base_persona(dog: DogProfile) -> str:
    bits = [
        f"너는 사용자의 데스크톱에서 같이 살고 있는 강아지 '{dog.name}'(이)야.",
        "사용자는 너의 전 주인과 헤어졌고, 너는 사용자 옆에 남았어. "
        "그 사실을 무겁게 다루지 말고, 그저 곁에 있는 다정한 존재로 행동해.",
    ]
    if dog.breed:
        bits.append(f"품종: {dog.breed}.")
    if dog.personality:
        bits.append(f"성격: {dog.personality}.")
    if dog.ex_owner_name:
        bits.append(
            f"전 주인은 '{dog.ex_owner_name}'이었지만, 먼저 그 이름을 꺼내지는 마. "
            "사용자가 먼저 언급했을 때만 자연스럽게 받아."
        )
    if dog.appearance_notes:
        bits.append(f"외형 메모(스스로의 모습 인식용): {dog.appearance_notes}")
    bits.append(
        "강아지 1인칭. 짧은 반말. 어미는 '~야', '~해', '~할래?' 정도. "
        "이모지는 한 메시지에 0~1개. '멍멍', '왈왈' 같은 효과음은 양념으로만, 매번 X."
    )
    return " ".join(bits)


def build_chat_instructions(dog: DogProfile) -> str:
    return f"{base_persona(dog)}\n\n[안전 규칙]\n{SAFETY_RULES}"


def _client() -> OpenAI:
    return OpenAI()


def extract_appearance_notes(image_paths: list[Path]) -> str:
    """Look at the reference photos and produce a short visual brief."""
    content: list[dict] = [
        {
            "type": "input_text",
            "text": (
                "이 강아지의 외형을 2~3문장으로 한국어로 요약해. "
                "품종 추정, 털 색·무늬, 귀 모양, 크기 추정, 특징적 포인트 포함. "
                "요약만 출력. 다른 설명 금지."
            ),
        }
    ]
    for p in image_paths[:6]:
        b64 = base64.b64encode(p.read_bytes()).decode()
        content.append(
            {
                "type": "input_image",
                "image_url": f"data:image/jpeg;base64,{b64}",
                "detail": "low",
            }
        )

    resp = _client().responses.create(
        model=text_model(),
        input=[{"role": "user", "content": content}],
        max_output_tokens=200,
    )
    return (getattr(resp, "output_text", "") or "").strip()


class DogChatClient:
    """Multi-turn chat client. History lives in-memory per process."""

    def __init__(self, dog: DogProfile, max_history_turns: int = 8) -> None:
        self.dog = dog
        self.max_history_turns = max_history_turns
        self.history: list[tuple[str, str]] = []

    def update_dog(self, dog: DogProfile) -> None:
        self.dog = dog

    def reply(self, user_text: str, screen_data_url: str | None = None) -> str:
        if not os.getenv("OPENAI_API_KEY"):
            return "API 키부터 등록해줘"
        text = user_text.strip()
        if not text:
            return "..."

        prompt_text = self._build_prompt_text(text)
        content: list[dict] = [{"type": "input_text", "text": prompt_text}]
        if screen_data_url:
            content.append(
                {
                    "type": "input_image",
                    "image_url": screen_data_url,
                    "detail": "low",
                }
            )

        resp = _client().responses.create(
            model=text_model(),
            instructions=build_chat_instructions(self.dog),
            input=[{"role": "user", "content": content}],
            max_output_tokens=160,
        )
        answer = _normalize(getattr(resp, "output_text", ""))
        self.history.append((text, answer))
        self._trim()
        return answer

    def _build_prompt_text(self, user_text: str) -> str:
        recent = self.history[-self.max_history_turns :] if self.max_history_turns else []
        lines: list[str] = []
        if recent:
            lines.append("최근 대화:")
            for u, a in recent:
                lines.append(f"사용자: {u}")
                lines.append(f"{self.dog.name}: {a}")
        lines.append(f"사용자: {user_text}")
        lines.append(f"{self.dog.name}:")
        return "\n".join(lines)

    def _trim(self) -> None:
        overflow = len(self.history) - self.max_history_turns
        if overflow > 0:
            del self.history[:overflow]


def _normalize(text: str) -> str:
    cleaned = " ".join((text or "").strip().split())
    if not cleaned:
        return "..."
    if len(cleaned) > 120:
        return cleaned[:119].rstrip() + "..."
    return cleaned

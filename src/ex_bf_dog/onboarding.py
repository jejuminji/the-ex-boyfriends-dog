"""First-run onboarding: ask for API key, dog profile, photos, then generate sprites.

Implemented as a single modal Tk window so it can run before the main agent
window appears. After this finishes, config has a complete DogProfile and
sprites are on disk.
"""
from __future__ import annotations

import shutil
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

from .config import (
    DogProfile,
    load_api_key,
    references_dir,
    save_api_key,
    save_dog,
    sprites_dir,
)
from .persona import extract_appearance_notes
from .sprite_gen import POSES, generate_sprite_set


class OnboardingWindow:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("강아지 등록 — 전 남자친구의 강아지")
        self.root.geometry("440x560")
        self.root.resizable(False, False)
        self.root.configure(bg="#fff7f0")

        self.result: DogProfile | None = None
        self.selected_files: list[Path] = []

        self._build_ui()

    def _build_ui(self) -> None:
        outer = tk.Frame(self.root, bg="#fff7f0", padx=20, pady=18)
        outer.pack(fill="both", expand=True)

        tk.Label(
            outer,
            text="🐾 강아지를 처음 만나는 자리",
            font=("Segoe UI", 14, "bold"),
            bg="#fff7f0",
            fg="#3a2a1a",
        ).pack(anchor="w")

        tk.Label(
            outer,
            text=(
                "사진 5~10장과 짧은 정보로 강아지를 만들어 줄게요.\n"
                "사진은 이 컴퓨터에만 저장되고, OpenAI에 한 번 보내져 스프라이트로 만들어져요."
            ),
            font=("Segoe UI", 9),
            bg="#fff7f0",
            fg="#6a5a4a",
            justify="left",
        ).pack(anchor="w", pady=(2, 14))

        # API key
        existing_key = load_api_key()
        masked = (
            existing_key[:4] + "…" + existing_key[-4:]
            if len(existing_key) >= 10
            else ("(없음)" if not existing_key else "(짧음)")
        )
        self._label(outer, f"OpenAI API 키 (현재: {masked})")
        self.entry_key = tk.Entry(outer, show="*")
        self.entry_key.pack(fill="x")
        if existing_key:
            self.entry_key.insert(0, existing_key)

        # Dog fields
        self._label(outer, "이름")
        self.entry_name = self._entry(outer, "콩이")
        self._label(outer, "품종")
        self.entry_breed = self._entry(outer, "포메라니안")
        self._label(outer, "성격 / 말투 (선택)")
        self.entry_personality = self._entry(outer, "호기심 많고 살짝 새침함")
        self._label(outer, "전 주인 이름 (선택)")
        self.entry_ex = self._entry(outer, "민준")

        # File picker
        self._label(outer, "강아지 사진 (5~10장 권장)")
        pick_row = tk.Frame(outer, bg="#fff7f0")
        pick_row.pack(fill="x")
        tk.Button(
            pick_row, text="파일 선택...", command=self._pick_files, relief="flat",
            bg="#ffb56b", fg="white", activebackground="#ff944a",
        ).pack(side="left")
        self.lbl_files = tk.Label(pick_row, text="아직 선택된 파일 없음", bg="#fff7f0", fg="#6a5a4a")
        self.lbl_files.pack(side="left", padx=8)

        # Status
        self.lbl_status = tk.Label(outer, text="", bg="#fff7f0", fg="#3a2a1a", justify="left", wraplength=400)
        self.lbl_status.pack(fill="x", pady=(12, 4))

        self.progress_canvas = tk.Canvas(outer, height=8, bg="#f3e7d8", highlightthickness=0)
        self.progress_canvas.pack(fill="x")
        self.progress_bar = self.progress_canvas.create_rectangle(0, 0, 0, 8, fill="#ff944a", outline="")

        # Submit
        self.btn_submit = tk.Button(
            outer, text="강아지 만들기", command=self._submit,
            relief="flat", bg="#ff7043", fg="white",
            activebackground="#e3522e", font=("Segoe UI", 11, "bold"), pady=8,
        )
        self.btn_submit.pack(fill="x", pady=(10, 0))

    def _label(self, parent: tk.Frame, text: str) -> None:
        tk.Label(parent, text=text, bg="#fff7f0", fg="#3a2a1a", font=("Segoe UI", 9, "bold")).pack(
            anchor="w", pady=(10, 2)
        )

    def _entry(self, parent: tk.Frame, placeholder: str = "") -> tk.Entry:
        e = tk.Entry(parent)
        e.pack(fill="x")
        if placeholder:
            e.insert(0, "")
            e.configure(fg="black")
            self._placeholder(e, placeholder)
        return e

    def _placeholder(self, entry: tk.Entry, text: str) -> None:
        entry.insert(0, text)
        entry.configure(fg="#aaa")

        def on_focus_in(_e: tk.Event) -> None:
            if entry.get() == text:
                entry.delete(0, "end")
                entry.configure(fg="black")

        def on_focus_out(_e: tk.Event) -> None:
            if not entry.get():
                entry.insert(0, text)
                entry.configure(fg="#aaa")

        entry.bind("<FocusIn>", on_focus_in)
        entry.bind("<FocusOut>", on_focus_out)

    def _pick_files(self) -> None:
        paths = filedialog.askopenfilenames(
            title="강아지 사진 선택 (여러 장)",
            filetypes=[("이미지", "*.jpg *.jpeg *.png *.webp"), ("모든 파일", "*.*")],
            parent=self.root,
        )
        if not paths:
            return
        self.selected_files = [Path(p) for p in paths[:10]]
        self.lbl_files.configure(text=f"{len(self.selected_files)}장 선택됨")

    def _read_field(self, entry: tk.Entry, placeholder: str) -> str:
        val = entry.get().strip()
        if val == placeholder:
            return ""
        return val

    def _submit(self) -> None:
        key = self.entry_key.get().strip()
        if not key:
            messagebox.showerror("필요해요", "OpenAI API 키를 입력해주세요.", parent=self.root)
            return
        name = self._read_field(self.entry_name, "콩이") or "콩이"
        breed = self._read_field(self.entry_breed, "포메라니안")
        personality = self._read_field(self.entry_personality, "호기심 많고 살짝 새침함")
        ex_owner = self._read_field(self.entry_ex, "민준")

        if not self.selected_files:
            messagebox.showerror("필요해요", "강아지 사진을 1장 이상 선택해주세요.", parent=self.root)
            return

        save_api_key(key)
        self._set_busy(True)
        thread = threading.Thread(
            target=self._worker,
            args=(name, breed, personality, ex_owner),
            daemon=True,
        )
        thread.start()

    def _worker(self, name: str, breed: str, personality: str, ex_owner: str) -> None:
        try:
            self._update_status("📁 사진을 안전한 곳으로 복사 중...")
            ref_dir = references_dir()
            ref_dir.mkdir(parents=True, exist_ok=True)
            copied: list[Path] = []
            for i, src in enumerate(self.selected_files):
                ext = src.suffix.lower() or ".jpg"
                dst = ref_dir / f"ref_{i:02d}{ext}"
                shutil.copyfile(src, dst)
                copied.append(dst)

            self._update_status("👀 외형을 살펴보는 중...")
            try:
                appearance = extract_appearance_notes(copied)
            except Exception as e:
                appearance = ""
                self._update_status(f"(외형 분석 건너뜀: {e})")

            self._update_status(f"🎨 스프라이트 생성 시작 (0/{len(POSES)})...")
            out_dir = sprites_dir()
            out_dir.mkdir(parents=True, exist_ok=True)

            def progress(fn: str, done: int, total: int) -> None:
                self._update_status(f"🎨 {done}/{total} — {fn}")
                self._update_progress(done / total)

            generate_sprite_set(
                reference_paths=copied,
                out_dir=out_dir,
                on_progress=progress,
            )

            dog = DogProfile(
                name=name,
                breed=breed,
                personality=personality,
                ex_owner_name=ex_owner,
                appearance_notes=appearance,
                reference_paths=[str(p) for p in copied],
                sprites_ready=True,
            )
            save_dog(dog)
            self.result = dog
            self._update_status("✅ 완료! 잠시 후 강아지가 바탕화면에 나타나요.")
            self.root.after(800, self.root.destroy)
        except Exception as e:
            self._update_status(f"❌ 실패: {e}")
            self._set_busy(False)

    def _set_busy(self, busy: bool) -> None:
        state = "disabled" if busy else "normal"
        self.btn_submit.configure(
            state=state,
            text="만드는 중... (1~2분 소요)" if busy else "강아지 만들기",
        )

    def _update_status(self, text: str) -> None:
        self.root.after(0, lambda: self.lbl_status.configure(text=text))

    def _update_progress(self, ratio: float) -> None:
        def apply() -> None:
            width = max(1, int(self.progress_canvas.winfo_width() * max(0.0, min(1.0, ratio))))
            self.progress_canvas.coords(self.progress_bar, 0, 0, width, 8)

        self.root.after(0, apply)


def run_onboarding() -> DogProfile | None:
    root = tk.Tk()
    window = OnboardingWindow(root)
    root.mainloop()
    return window.result

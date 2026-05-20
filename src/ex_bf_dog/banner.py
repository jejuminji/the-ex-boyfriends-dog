from __future__ import annotations

import ctypes
import os
import sys

from .app import APP_VERSION


RESET = "\033[0m"
DIM = "\033[2m"
BOLD = "\033[1m"
ORANGE = "\033[38;5;209m"
GREEN = "\033[38;5;114m"
CYAN = "\033[38;5;81m"
GRAY = "\033[38;5;245m"
WHITE = "\033[38;5;252m"


def main() -> None:
    enable_ansi()
    clear_screen()

    print(f"{ORANGE}{BOLD}Welcome to Ex-BF Dog{RESET} {GRAY}{APP_VERSION}{RESET}")
    print(f"{GRAY}{'.' * 78}{RESET}")
    print()
    print(f"{GRAY}        *                                      *{RESET}")
    print(f"{GRAY}                    .-''''-.{RESET}")
    print(f"{GRAY}      .--.        .'  .--.  '.              .--.{RESET}")
    print(f"{GRAY}   .-(    )-.    /   (    )   \\          .-(    )-.{RESET}")
    print(f"{GRAY}  (___.__)__)    |    '--'    |         (___.__)__){RESET}")
    print(f"{GRAY}                 '.        .'                    *{RESET}")
    print(f"{GRAY}                   '-....-'        *{RESET}")
    print()
    print(f"{ORANGE}          / \\__{RESET}")
    print(f"{ORANGE}         (    @\\___{RESET}")
    print(f"{ORANGE}         /         O{RESET}       {WHITE}desktop pet sprite sheet launcher{RESET}")
    print(f"{ORANGE}        /   (_____/ {RESET}       {GRAY}3 refs -> gpt-image-2 -> 8 actions{RESET}")
    print(f"{ORANGE}       /_____/   U{RESET}")
    print()
    print(f"{GRAY}{'.' * 78}{RESET}")
    print(f"{WHITE}Let's get started.{RESET}")
    print()
    print(f"{CYAN}1{RESET}  Load three reference images")
    print(f"{CYAN}2{RESET}  Resize each image to long edge 500px")
    print(f"{CYAN}3{RESET}  Generate one 4x2 sprite sheet")
    print(f"{GREEN}> Ready. The browser will open in a moment.{RESET}")
    print()


def enable_ansi() -> None:
    if os.name != "nt":
        return

    kernel32 = ctypes.windll.kernel32
    handle = kernel32.GetStdHandle(-11)
    if handle == -1:
        return

    mode = ctypes.c_uint32()
    if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
        return

    kernel32.SetConsoleMode(handle, mode.value | 0x0004)


def clear_screen() -> None:
    if sys.stdout.isatty():
        print("\033[2J\033[H", end="")


if __name__ == "__main__":
    main()

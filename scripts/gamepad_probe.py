"""Interactive gamepad probe: press buttons and move sticks to see raw indices.

Usage:
    uv run python scripts/gamepad_probe.py --seconds 20
"""

from __future__ import annotations

import argparse
import os
import time

from joyflow.inputs.gamepad import joystick_backend


def main() -> None:
    parser = argparse.ArgumentParser(description="Joyflow gamepad diagnostic")
    parser.add_argument("--seconds", type=float, default=15.0)
    parser.add_argument("--index", type=int, default=0)
    args = parser.parse_args()

    os.environ.setdefault("SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS", "1")
    os.environ.setdefault("SDL_JOYSTICK_THREAD", "1")
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

    import pygame

    pygame.display.init()
    pygame.joystick.init()
    if pygame.joystick.get_count() == 0:
        print("Aucune manette detectee.")
        return

    joystick = pygame.joystick.Joystick(args.index)
    joystick.init()
    print(f"Manette : {joystick.get_name()} (backend {joystick_backend(joystick)})")
    print(f"Boutons : {joystick.get_numbuttons()} | Axes : {joystick.get_numaxes()} | Hats : {joystick.get_numhats()}")
    print(f"Ecoute pendant {args.seconds:.0f}s. Appuie sur les boutons, bouge les sticks.")
    print("Ctrl+C pour arreter.\n")

    started = time.monotonic()
    previous: list[int] | None = None
    try:
        while time.monotonic() - started < args.seconds:
            pygame.event.pump()
            pressed = [index for index in range(joystick.get_numbuttons()) if joystick.get_button(index)]
            axes = [round(joystick.get_axis(index), 2) for index in range(joystick.get_numaxes())]
            hat = joystick.get_hat(0) if joystick.get_numhats() else (0, 0)
            if pressed != previous:
                if previous is not None:
                    print(f"\r  -> boutons={pressed} axes={axes} hat={hat}")
                previous = pressed
            line = f"boutons={pressed} axes={axes} hat={hat}"
            print("\r" + line.ljust(110), end="", flush=True)
            time.sleep(0.05)
    except KeyboardInterrupt:
        pass
    print("\nFin.")


if __name__ == "__main__":
    main()

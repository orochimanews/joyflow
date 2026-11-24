"""Focus diagnostic: does the pad still report input when another window is focused?

Usage:
    uv run python scripts/gamepad_focus_probe.py --seconds 30

During the run:
  1. keep the terminal focused, move the left stick and press A for a few seconds;
  2. click another window (Joyflow, browser, desktop...) and do it again.

The cursor follows the left stick unless ``--no-move`` is passed, so the test
gives feedback even when the terminal is not focused. Every detected change is
printed with the foreground window title.
"""

from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes
import time

from joyflow.domain.profile import GamepadMapping
from joyflow.inputs.desktop import PynputDesktop
from joyflow.inputs.gamepad import PyGameGamepad, joystick_backend

USER32 = ctypes.windll.user32


def foreground_window() -> str:
    hwnd = USER32.GetForegroundWindow()
    length = USER32.GetWindowTextLengthW(hwnd)
    buffer = ctypes.create_unicode_buffer(length + 1)
    USER32.GetWindowTextW(hwnd, buffer, length + 1)
    pid = ctypes.wintypes.DWORD()
    USER32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    title = buffer.value.strip() or "(sans titre)"
    return f"{title} [pid {pid.value}]"


def describe_pad(reader: PyGameGamepad) -> str:
    info = reader.info
    joystick = getattr(reader, "_joystick", None)
    backend = joystick_backend(joystick) if joystick is not None else "inconnu"
    return (
        f"{info.name} | backend={backend} | "
        f"boutons={info.button_count} axes={info.axis_count}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Joyflow gamepad focus diagnostic")
    parser.add_argument("--seconds", type=float, default=30.0)
    parser.add_argument("--hz", type=float, default=60.0)
    parser.add_argument("--no-move", action="store_true", help="do not move the cursor")
    parser.add_argument("--gain", type=float, default=12.0, help="cursor pixels per stick unit")
    args = parser.parse_args()

    reader = PyGameGamepad(GamepadMapping())
    mouse = None if args.no_move else PynputDesktop()

    state = reader.poll()
    if state is None:
        print("Aucune manette detectee (branche-la puis relance).")
        return
    print(describe_pad(reader))
    print(f"Ecoute pendant {args.seconds:.0f}s : terminal au premier plan, puis autre fenetre.")
    if mouse is not None:
        print("Le curseur suit le stick gauche (feedback).")
    print("Ctrl+C pour arreter.\n")

    started = time.monotonic()
    last_snapshot: tuple | None = None
    last_print = 0.0
    total = 0
    windows: dict[str, int] = {}
    amplitude = 0.0
    period = 1.0 / max(10.0, args.hz)

    try:
        while time.monotonic() - started < args.seconds:
            state = reader.poll()
            if state is not None:
                left_x, left_y = state.vector("left_stick")
                snapshot = (
                    round(left_x, 2),
                    round(left_y, 2),
                    tuple(sorted(state.buttons)),
                )
                amplitude = max(amplitude, abs(left_x), abs(left_y))
                if snapshot != last_snapshot:
                    last_snapshot = snapshot
                    total += 1
                    now = time.monotonic()
                    if now - last_print >= 0.15:
                        last_print = now
                        window = foreground_window()
                        windows[window] = windows.get(window, 0) + 1
                        buttons = ",".join(sorted(state.buttons)) or "-"
                        print(
                            f"[{now - started:5.1f}s] {window} | "
                            f"stick=({left_x:+.2f},{left_y:+.2f}) | boutons={buttons}",
                            flush=True,
                        )
                if mouse is not None and (abs(left_x) > 0.2 or abs(left_y) > 0.2):
                    mouse.move_relative(
                        int(left_x * args.gain),
                        int(left_y * args.gain),
                    )
            time.sleep(period)
    except KeyboardInterrupt:
        pass

    print("\nResume")
    print(f"  changements lus : {total} (amplitude stick max {amplitude:.2f})")
    for window, count in sorted(windows.items(), key=lambda item: -item[1])[:8]:
        print(f"  {count:4d} x {window}")
    if total == 0:
        print("  Aucune entree lue : la manette n'est pas vue par SDL dans ce processus.")
    elif mouse is not None:
        print("  Des changements sont affiches : si le curseur n'a pas bouge, l'injection est bloquee.")
    else:
        print("  Des changements sont affiches : la lecture fonctionne (mode --no-move).")


if __name__ == "__main__":
    main()

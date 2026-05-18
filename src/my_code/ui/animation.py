"""
Animation - Processing animations and spinners.
Background thread animations for long-running operations.
"""

import sys
import threading
import time
from typing import Optional
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TimeElapsedColumn


class Animation:
    """Handles terminal animations."""

    # Animation frames
    SPINNER_FRAMES = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
    DOTS_FRAMES = ["", ".", "..", "..."]
    ARROW_FRAMES = ["→", "↔", "←"]

    def __init__(self, console: Console):
        """Initialize with console instance."""
        self.console = console
        self._animation_thread: Optional[threading.Thread] = None
        self._animation_running = False
        self._current_frame = 0

    # ==================== Simple Spinner ====================

    def start_spinner(
        self,
        message: str = "Processing",
        frame_type: str = "spinner",
    ) -> None:
        """Start simple spinner animation."""
        if self._animation_running:
            return

        self._animation_running = True

        frames = getattr(self, f"{frame_type.upper()}_FRAMES", self.SPINNER_FRAMES)

        def animate():
            while self._animation_running:
                frame = frames[self._current_frame % len(frames)]
                # Write directly to stdout to avoid Rich conflicts
                sys.stdout.write(f"\r{frame} {message}...")
                sys.stdout.flush()
                time.sleep(0.1)
                self._current_frame += 1

            # Clear line
            sys.stdout.write("\r" + " " * 50 + "\r")
            sys.stdout.flush()

        self._animation_thread = threading.Thread(target=animate, daemon=True)
        self._animation_thread.start()

    def stop_spinner(self) -> None:
        """Stop spinner animation."""
        self._animation_running = False
        if self._animation_thread:
            self._animation_thread.join(timeout=1)

    # ==================== Progress Bar ====================

    def progress_bar(
        self,
        description: str = "Processing",
        total: int = 100,
    ) -> "ProgressContext":
        """Create progress bar context."""
        return ProgressContext(self.console, description, total)


class ProgressContext:
    """Context manager for progress bar."""

    def __init__(
        self,
        console: Console,
        description: str,
        total: int,
    ):
        """Initialize progress context."""
        self.console = console
        self.description = description
        self.total = total
        self._progress: Optional[Progress] = None
        self._task_id: Optional[int] = None

    def __enter__(self):
        """Start progress bar."""
        self._progress = Progress(
            SpinnerColumn(),
            TextColumn("[bold]{task.description}"),
            BarColumn(),
            TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
            TimeElapsedColumn(),
            console=self.console,
        )
        self._progress.start()
        self._task_id = self._progress.add_task(self.description, total=self.total)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Stop progress bar."""
        if self._progress:
            self._progress.stop()

    def update(self, advance: int = 1) -> None:
        """Update progress."""
        if self._progress and self._task_id is not None:
            self._progress.update(self._task_id, advance=advance)

    def set_description(self, description: str) -> None:
        """Update description."""
        if self._progress and self._task_id is not None:
            self._progress.update(self._task_id, description=description)


# ==================== Typewriter Effect ====================

class Typewriter:
    """Typewriter effect for text output."""

    def __init__(self, console: Console, speed: float = 0.02):
        """Initialize typewriter."""
        self.console = console
        self.speed = speed

    def write(self, text: str, end: str = "\n") -> None:
        """Write text with typewriter effect."""
        for char in text:
            self.console.print(char, end="", flush=True)
            time.sleep(self.speed)
        self.console.print(end, end="", flush=True)


# ==================== Pulse Animation ====================

class PulseAnimation:
    """Pulse animation for status indicators."""

    def __init__(self, console: Console):
        """Initialize pulse animation."""
        self.console = console
        self._running = False
        self._thread: Optional[threading.Thread] = None

    def start(self, message: str = "Working") -> None:
        """Start pulse animation."""
        if self._running:
            return

        self._running = True

        def animate():
            i = 0
            while self._running:
                dots = "." * (i % 4)
                sys.stdout.write(f"\r{message}{dots}   ")
                sys.stdout.flush()
                time.sleep(0.5)
                i += 1
            sys.stdout.write("\r" + " " * 50 + "\r")
            sys.stdout.flush()

        self._thread = threading.Thread(target=animate, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Stop pulse animation."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=1)


def create_animation(console: Console) -> Animation:
    """Factory function to create Animation."""
    return Animation(console)
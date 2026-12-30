"""Run and monitor ffmpeg conversion processes."""

import os
import subprocess
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path


@dataclass
class ConversionResult:
    success: bool
    output_path: Path
    stderr: str
    progress: float = 0.0


class ConversionRunner:
    """Run one ffmpeg process without freezing the caller."""

    def __init__(self) -> None:
        self._process: subprocess.Popen[str] | None = None
        self._cancel_requested = threading.Event()

    def cancel(self) -> None:
        self._cancel_requested.set()
        if self._process and self._process.poll() is None:
            self._process.terminate()

    def run(
        self,
        command: list[str],
        temporary_output: str | Path,
        final_output: str | Path,
        duration_s: float,
        progress_callback: Callable[[float], None] | None = None,
    ) -> ConversionResult:
        """Run ffmpeg, report progress, and atomically publish the output."""
        temporary = Path(temporary_output)
        final = Path(final_output)
        self._cancel_requested.clear()

        try:
            self._process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
            )

            assert self._process.stdout is not None
            assert self._process.stderr is not None

            stderr_lines: list[str] = []
            latest_progress = 0.0

            def read_stderr() -> None:
                for line in self._process.stderr:
                    stderr_lines.append(line)

            stderr_thread = threading.Thread(target=read_stderr, daemon=True)
            stderr_thread.start()

            for line in self._process.stdout:
                line = line.strip()
                if line.startswith("out_time_ms="):
                    try:
                        elapsed_ms = int(line.split("=", 1)[1])
                        if duration_s > 0:
                            latest_progress = min(elapsed_ms / 1000 / duration_s, 1.0)
                            if progress_callback:
                                progress_callback(latest_progress)
                    except (TypeError, ValueError):
                        pass

                if line == "progress=end":
                    latest_progress = 1.0
                    if progress_callback:
                        progress_callback(latest_progress)

            return_code = self._process.wait()
            stderr_thread.join()
            stderr = "".join(stderr_lines).strip()

            if self._cancel_requested.is_set() or return_code != 0:
                temporary.unlink(missing_ok=True)
                return ConversionResult(False, final, stderr, latest_progress)

            final.parent.mkdir(parents=True, exist_ok=True)
            os.replace(temporary, final)
            return ConversionResult(True, final, stderr, 1.0)
        except OSError as error:
            temporary.unlink(missing_ok=True)
            return ConversionResult(False, final, str(error))

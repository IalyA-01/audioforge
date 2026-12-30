"""Application entry point."""


def main() -> int:
    """Start the AudioForge application."""
    from audioforge.gui.main_window import run_app

    return run_app()


if __name__ == "__main__":
    raise SystemExit(main())

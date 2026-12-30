"""Main application window and Qt application bootstrap."""


def run_app() -> int:
    """Create the Qt application and enter its event loop."""
    from PySide6.QtWidgets import QApplication

    app = QApplication([])
    app.setApplicationName("AudioForge")

    # The main window will be implemented in M6.
    return app.exec()

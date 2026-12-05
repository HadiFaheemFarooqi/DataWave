"""Application bootstrap for CSV Inspector."""

import sys

from PyQt6.QtWidgets import QApplication, QStyleFactory

from .window import MainWindow


def create_application(argv: list[str] | None = None) -> QApplication:
    """Create and configure the QApplication instance.

    Uses the Fusion style for a neutral, traditional desktop appearance
    that avoids modern web-like conventions.
    """
    if argv is None:
        argv = sys.argv

    app = QApplication(argv)
    app.setApplicationName("CSV Inspector")
    app.setApplicationDisplayName("CSV Inspector")
    app.setOrganizationName("CSV Inspector")

    fusion_style = QStyleFactory.create("Fusion")
    if fusion_style is not None:
        app.setStyle(fusion_style)

    return app


def run() -> int:
    """Run the CSV Inspector application.

    Returns the application exit code.
    """
    app = create_application()

    window = MainWindow()
    window.show()

    return app.exec()
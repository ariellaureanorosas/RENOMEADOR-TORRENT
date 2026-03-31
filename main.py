#!/usr/bin/env python3
import sys
from PyQt6.QtWidgets import QApplication
from ui.main_window import MainWindow
from utils.logger import setup_logger

def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Renomeador Inteligente de Mídia")
    app.setOrganizationName("MediaRenamer")

    # Configura logging
    setup_logger()

    window = MainWindow()
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
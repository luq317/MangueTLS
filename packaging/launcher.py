"""Ponto de entrada do executavel empacotado (PyInstaller)."""
import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()
    from mangue_app.__main__ import main
    sys.exit(main())

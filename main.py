"""Launcher used by PyInstaller."""

if __name__ == "__main__":
    from multiprocessing import freeze_support
    freeze_support()
    from signallab_pc.__main__ import main
    raise SystemExit(main())

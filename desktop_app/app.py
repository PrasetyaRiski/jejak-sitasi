#!/usr/bin/env python3
"""Jejak Sitasi — desktop control center (Linux + Windows).

Usage
  python3 app.py                     # open the control center
  python3 app.py --server-only       # headless server (used by autostart)
  python3 app.py --smoke-test        # construct the UI and exit (CI/validation)
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import platform_paths as paths  # noqa: E402

paths.ensure_import_paths()


def parse_args(argv=None):
    parser = argparse.ArgumentParser(prog="jejak-sitasi")
    parser.add_argument("--server-only", action="store_true", help="Run only the HTTP server")
    parser.add_argument("--smoke-test", action="store_true", help="Build the UI, then exit")
    parser.add_argument("--port", type=int, default=None, help="Override server port")
    parser.add_argument(
        "--no-embedded-viewer",
        action="store_true",
        help="Disable the in-app QtWebEngine viewer",
    )
    parser.add_argument("--data-dir", default=None, help="Override data directory")
    parser.add_argument("--idle-timeout", type=int, default=None, help="Server idle timeout")
    parser.add_argument("--no-splash", action="store_true", help="Do not display the startup splash screen")
    return parser.parse_args(argv)


# --------------------------------------------------------------------------- #
# headless server mode (used by autostart entries)
# --------------------------------------------------------------------------- #
def run_server_only(args) -> int:
    try:
        import server as module  # noqa: PLC0415 - resolved from core-viewer/
    except ImportError:
        import importlib.util

        script = paths.server_script()
        if script is None:
            print("ERROR: core-viewer/server.py tidak ditemukan.", file=sys.stderr)
            return 2

        spec = importlib.util.spec_from_file_location("ac_server", str(script))
        module = importlib.util.module_from_spec(spec)
        sys.modules["ac_server"] = module
        spec.loader.exec_module(module)

    port = args.port or 8989
    data_dir = args.data_dir or str(paths.data_dir())
    return module.main(
        [
            "--port", str(port),
            "--data-dir", data_dir,
            "--static-dir", str(paths.static_dir()),
            "--word-dir", str(paths.word_dir()),
            "--idle-timeout", str(args.idle_timeout or 0),
        ]
    )


# --------------------------------------------------------------------------- #
# GUI mode
# --------------------------------------------------------------------------- #
def run_gui(args) -> int:
    # Chromium memory & CPU optimization flags
    optim_flags = [
        "--disable-background-networking",
        "--disable-speech-api",
        "--disable-features=Translate,MediaRouter",
        "--disable-client-side-phishing-detection",
        "--disable-component-update",
        "--disk-cache-size=52428800",
    ]
    existing = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
    if existing:
        optim_flags.append(existing)
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = " ".join(optim_flags)

    # QtWebEngine requires this before the QApplication instance is created.
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    try:
        QApplication.setAttribute(Qt.AA_ShareOpenGLContexts, True)
    except Exception:  # noqa: BLE001
        pass

    from settings import Settings
    import server_manager as sm
    from ui.fonts import register_fonts
    from ui.theme import apply_palette
    from ui.main_window import MainWindow

    settings = Settings.load()
    if args.port:
        settings.port = args.port
    if args.idle_timeout is not None:
        settings.idle_timeout = args.idle_timeout

    app = QApplication(sys.argv[:1])
    app.setApplicationName(paths.APP_DISPLAY_NAME)
    app.setApplicationDisplayName(paths.APP_DISPLAY_NAME)
    app.setDesktopFileName("jejak-sitasi")
    app.setOrganizationName("Prasetya Riski Wa'afan")
    app.setOrganizationDomain("prasetyarizki.my.id")
    app.setApplicationVersion(paths.APP_VERSION)

    splash = None
    if not args.smoke_test and not args.no_splash:
        from PySide6.QtGui import QColor, QPixmap
        from PySide6.QtWidgets import QSplashScreen

        splash_file = paths.resource_root() / "desktop_app" / "assets" / "splash.png"
        if not splash_file.is_file():
            splash_file = paths.resource_root() / "assets" / "splash.png"
        if splash_file.is_file():
            pix = QPixmap(str(splash_file))
            splash = QSplashScreen(pix, Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint)
            splash.show()
            splash.showMessage(
                "Memuat tipografi & tema…",
                int(Qt.AlignBottom | Qt.AlignRight),
                QColor("#6e6a60"),
            )
            app.processEvents()

    # Bundled Source Serif/Sans must be registered before the stylesheet is set.
    register_fonts(app)
    apply_palette(app, settings.theme)

    if splash:
        splash.showMessage(
            "Menyiapkan server verifikasi…",
            int(Qt.AlignBottom | Qt.AlignRight),
            QColor("#6e6a60"),
        )
        app.processEvents()

    from PySide6.QtGui import QIcon

    app_icon = QIcon()
    assets_dir = paths.resource_root() / "desktop_app" / "assets"
    if not assets_dir.is_dir():
        assets_dir = paths.resource_root() / "assets"

    for size in (16, 24, 32, 48, 64, 128, 256):
        png = assets_dir / f"icon-{size}.png"
        if png.is_file():
            app_icon.addFile(str(png))
    svg = assets_dir / "icon.svg"
    if svg.is_file():
        app_icon.addFile(str(svg))

    if not app_icon.isNull():
        app.setWindowIcon(app_icon)

    manager = sm.ServerManager(
        host=settings.host, port=settings.port, idle_timeout=settings.idle_timeout
    )

    if splash:
        splash.showMessage(
            "Membuka antarmuka…",
            int(Qt.AlignBottom | Qt.AlignRight),
            QColor("#6e6a60"),
        )
        app.processEvents()

    window = MainWindow(
        manager,
        settings,
        embedded_viewer=not args.no_embedded_viewer,
    )

    if args.smoke_test:
        window.show()
        app.processEvents()
        print("SMOKE OK")
        manager.shutdown()
        return 0

    from PySide6.QtCore import QTimer

    if splash:
        QTimer.singleShot(1100, lambda: (window.show(), splash.finish(window)))
    else:
        window.show()

    # auto-start unless another instance already serves the port
    if settings.start_server_on_launch:
        manager.start()
        if manager.state in (sm.STATE_RUNNING, sm.STATE_EXTERNAL):
            window.home._tick()
            # Note: viewer is lazily loaded when the user opens the Viewer tab
            # or receives a focus request, saving ~250MB RAM at startup!

    app.aboutToQuit.connect(manager.shutdown)
    return app.exec()


def main(argv=None) -> int:
    args = parse_args(argv)
    if args.server_only:
        return run_server_only(args)
    return run_gui(args)


if __name__ == "__main__":
    raise SystemExit(main())

"""Command-line entry point. Diagnostics never read saved account tokens."""
import argparse
import importlib.util
import os
from pathlib import Path
import shutil
import sys

from . import __version__


def main():
    parser = argparse.ArgumentParser(description='Launch RuneLite characters across multiple Jagex accounts on Linux.')
    parser.add_argument('--version', action='version', version='RuneLite Multi ' + __version__)
    commands = parser.add_mutually_exclusive_group()
    commands.add_argument('--doctor', action='store_true', help='Check dependencies and default paths without reading credentials')
    commands.add_argument('--install-desktop', action='store_true', help='Add this installation to your application menu')
    commands.add_argument('--uninstall-desktop', action='store_true', help='Remove the application-menu entry and icon')
    args = parser.parse_args()
    if sys.platform != 'linux':
        parser.error('This release supports Linux only.')
    from .core import AppError, Store, data_directory, instance_lock
    try:
        if args.install_desktop or args.uninstall_desktop:
            from .desktop import install, uninstall
            if args.install_desktop:
                print('Installed application-menu entry:', install())
            else:
                uninstall()
                print('Removed application-menu entry. Saved sessions were retained.')
            return 0
        if args.doctor:
            from .capture import credential_paths, executable_candidates
            checks = {'PySide6': importlib.util.find_spec('PySide6') is not None,
                      'secret-tool': shutil.which('secret-tool') is not None,
                      'Desktop session bus': bool(os.environ.get('DBUS_SESSION_BUS_ADDRESS')),
                      '/proc': Path('/proc').is_dir()}
            for name, available in checks.items():
                print(f'{name}: {"found" if available else "missing"}')
            print('Application data:', data_directory())
            for path in executable_candidates(Path.home(), os.environ):
                print(f'RuneLite candidate: {path} ({"found" if path.is_file() else "absent"})')
            for path in credential_paths(Path.home(), os.environ, []):
                print(f'Credential file: {path} ({"found" if path.is_file() else "absent"})')
            print('Wallet unlock and a live authenticated launch are not checked by --doctor.')
            return 0 if all(checks.values()) else 1
        if not os.environ.get('DISPLAY') and not os.environ.get('WAYLAND_DISPLAY') and os.environ.get('QT_QPA_PLATFORM') != 'offscreen':
            raise AppError('Start RuneLite Multi from your Linux desktop session.')
        with instance_lock(data_directory()):
            try:
                from .gui import run
            except ImportError:
                raise AppError('Install the package dependencies, including PySide6, in this Python environment.') from None
            return run(Store())
    except (AppError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 1
    except OSError:
        print('Could not access application files. Check directory permissions and disk space.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())

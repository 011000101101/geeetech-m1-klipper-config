#!/usr/bin/env python3
"""Exercise the setup helper's systemd checks without installing anything."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/setup-with-kiauh.sh'


class SystemdPreflightTests(unittest.TestCase):
    def run_setup(self, unit_files='', loaded='', query_fails=False):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bin_dir = root / 'bin'
            bin_dir.mkdir()
            systemctl = bin_dir / 'systemctl'
            systemctl.write_text('''#!/bin/sh
case "$1" in
  list-unit-files)
    if [ "$TEST_QUERY_FAILS" = 1 ]; then echo 'systemd unavailable' >&2; exit 1; fi
    printf '%s' "$TEST_UNIT_FILES" ;;
  list-units) printf '%s' "$TEST_LOADED" ;;
  *) exit 2 ;;
esac
''')
            systemctl.chmod(0o755)
            env = dict(os.environ, HOME=str(root), PATH=f"{bin_dir}:{os.environ['PATH']}",
                       TEST_UNIT_FILES=unit_files, TEST_LOADED=loaded,
                       TEST_QUERY_FAILS='1' if query_fails else '0')
            return subprocess.run(['bash', str(SCRIPT), 'lcd', str(root / 'klipper'),
                                   '/dev/serial/by-id/not-connected'], env=env,
                                  text=True, capture_output=True)

    def test_no_matching_service_reaches_serial_check(self):
        result = self.run_setup(unit_files='klipperscreen.service enabled\nother.service disabled\n')
        self.assertIn('Pass the connected printer device', result.stderr)
        self.assertNotIn('Cannot query systemd', result.stderr)

    def test_installed_service_blocks_setup(self):
        result = self.run_setup(unit_files='klipper-printer.service enabled\n')
        self.assertIn('A Klipper service already exists: klipper-printer.service', result.stderr)

    def test_loaded_service_blocks_setup(self):
        result = self.run_setup(loaded='klipper@printer.service loaded active running Klipper\n')
        self.assertIn('A Klipper service is already loaded', result.stderr)

    def test_systemd_failure_blocks_setup(self):
        result = self.run_setup(query_fails=True)
        self.assertIn('systemd unavailable', result.stderr)
        self.assertIn('Cannot query systemd unit files', result.stderr)


if __name__ == '__main__':
    unittest.main()

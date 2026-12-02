import subprocess
import sys
import unittest


class BootstrapTests(unittest.TestCase):
    def test_config_import_has_no_filesystem_or_stdout_side_effects(self):
        code = """from unittest.mock import patch
with patch('os.makedirs', side_effect=AssertionError('import created directory')):
 import usta.config
"""
        result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")

    def test_main_does_not_quit_when_last_counted_window_closes(self):
        # The macOS control panel is a Qt.Tool window, which Qt ignores when
        # deciding the last window; closing a colour dialog must not quit USTA.
        from unittest import mock

        import usta.main as entry

        with (
            mock.patch.object(entry, "configure_logging"),
            mock.patch.object(entry, "prepare_paths"),
            mock.patch.object(entry, "resolve_paths"),
            mock.patch.object(entry, "init_i18n"),
            mock.patch.object(entry, "ControlPanel"),
            mock.patch.object(entry, "QApplication") as app_cls,
            mock.patch.object(entry, "QIcon"),
            mock.patch.dict(entry.os.environ),
            mock.patch.object(entry.sys, "exit"),
        ):
            entry.main()
        app_cls.return_value.setQuitOnLastWindowClosed.assert_called_once_with(False)

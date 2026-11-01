import logging
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QElapsedTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from csu_auto_connect import portal, ui, workers
from csu_auto_connect.config import Config


class StartupUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def wait_for(self, condition):
        timer = QElapsedTimer()
        timer.start()
        while not condition() and timer.elapsed() < 5000:
            QTest.qWait(5)
        self.assertTrue(condition(), "Qt worker did not finish within five seconds")

    def test_failed_start_can_be_corrected_and_restarted(self):
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            stack.enter_context(patch.object(ui, "config_path", return_value=Path(directory) / "config.ini"))
            stack.enter_context(patch.object(ui, "log_path", return_value=Path(directory) / "app.log"))
            stack.enter_context(patch.object(ui, "setup_logging", return_value=logging.getLogger("ui-test")))
            stack.enter_context(patch.object(ui, "is_autostart_enabled", return_value=False))
            stack.enter_context(patch.object(workers, "probe_ipconfig_ipv4", return_value="100.64.1.2"))
            stack.enter_context(patch.object(workers, "probe_ipconfig_wlan_mac", return_value="001122334455"))
            stack.enter_context(patch.object(workers, "test_internet", return_value=True))
            stack.enter_context(patch.object(workers, "login_once", side_effect=[
                portal.LoginResult(ok=False, msg="Password is error!"), portal.LoginResult(ok=True),
            ]))
            window = ui.MainWindow(Config(
                portal_type="telecom", user_account="test-account", user_password="wrong",
                connect_on_launch=False,
            ), start_minimized=False)
            try:
                self.assertEqual(window._infer_status_kind("外网未连通：请检查网络类型"), "error")
                self.assertEqual(window._infer_status_kind("已在线（密码未验证）"), "error")
                window.on_start()
                self.assertTrue(window._starting)
                self.assertFalse(window._running)
                self.assertEqual(window.btn_toggle.text(), "取消启动")
                window.on_start()  # A second click must not create another worker.
                self.wait_for(lambda: window._thread is None)
                self.assertFalse(window._running)
                self.assertIn("账号或密码错误", window.lbl_status.text())
                self.assertTrue(window.btn_toggle.isEnabled())
                self.assertEqual(window.btn_toggle.text(), "启动服务")
                window.ed_pass.setText("correct")
                window.on_start()
                self.wait_for(lambda: window._running)
                self.assertEqual(window.btn_toggle.text(), "停止服务")
                window.on_stop()
                self.wait_for(lambda: window._thread is None)
                self.assertFalse(window._running)
                self.assertEqual(window.btn_toggle.text(), "启动服务")
            finally:
                if window._worker:
                    window._worker.stop()
                    self.wait_for(lambda: window._thread is None)
                window.tray.hide()
                window.deleteLater()
                self.app.processEvents()


if __name__ == "__main__":
    unittest.main()

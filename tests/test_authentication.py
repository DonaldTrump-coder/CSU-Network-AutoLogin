import unittest
from contextlib import ExitStack
from unittest.mock import Mock, patch

import requests

from csu_auto_connect import portal, workers
from csu_auto_connect.config import Config
from test_reconnect import SimulatedClock, response


class PortalStatusTests(unittest.TestCase):
    def test_jsonp_trailing_semicolon_preserves_reason(self):
        session = Mock(spec=requests.Session)
        session.get.return_value = response(
            "https://portal.csu.edu.cn:802/eportal/portal/login",
            b'dr123({"result":0,"ret_code":2,"msg":"already online"});',
        )
        with patch.object(portal, "_should_verify_tls", return_value=True):
            result = portal.login_once(session, session.get.return_value.url)
        self.assertEqual(result.ret_code, 2)
        self.assertEqual(result.msg, "already online")
        self.assertTrue(portal.login_already_online(result))

    def test_code_two_alone_does_not_prove_online(self):
        self.assertFalse(portal.login_already_online(portal.LoginResult(ok=False, ret_code=2)))


class StartupValidationTests(unittest.TestCase):
    def execute(self, results, iterations=1, online=True, cancel=False, cfg=None):
        worker = workers.AutoConnectWorker(cfg or Config(
            portal_type="telecom", user_account="test-account", user_password="test-secret",
        ))
        worker._stop = SimulatedClock(worker, iterations)
        states, logs, statuses, events = [], [], [], []
        worker.running.connect(states.append)
        worker.log.connect(logs.append)
        worker.status.connect(statuses.append)
        worker.finished.connect(lambda: events.append("finished"))
        def login(*args, **kwargs):
            events.append("login")
            if events.count("login") == 1:
                self.assertNotIn(True, states)
            if cancel:
                worker.stop()
            return next(results_iter)
        results_iter = iter(results)
        with ExitStack() as stack:
            stack.enter_context(patch.object(workers, "probe_ipconfig_ipv4", return_value="100.64.1.2"))
            stack.enter_context(patch.object(workers, "probe_ipconfig_wlan_mac", return_value="001122334455"))
            stack.enter_context(patch.object(workers, "test_internet", return_value=online))
            login_mock = stack.enter_context(patch.object(workers, "login_once", side_effect=login))
            worker.run()
        return states, logs, statuses, login_mock.call_count, events

    def test_wrong_password_cannot_start_even_if_internet_works(self):
        states, logs, statuses, count, events = self.execute([
            portal.LoginResult(ok=False, ret_code=1, msg="Password is error!"),
        ])
        self.assertNotIn(True, states)
        self.assertIn("账号或密码错误", statuses[-1])
        self.assertEqual(count, 1)
        self.assertEqual(events[-1], "finished")

    def test_success_starts_only_after_authentication(self):
        states, logs, statuses, count, events = self.execute([portal.LoginResult(ok=True)])
        self.assertEqual(states, [True, False])
        self.assertIn("已认证", statuses)
        self.assertTrue(any("启动成功" in message for message in logs))
        self.assertEqual(events[0], "login")

    def test_already_online_does_not_validate_new_password(self):
        states, logs, statuses, count, _ = self.execute([
            portal.LoginResult(ok=False, ret_code=2, msg="already online"),
        ])
        self.assertNotIn(True, states)
        self.assertEqual(statuses[-1], "未启动：密码尚未验证")
        self.assertEqual(count, 1)

    def test_network_failure_is_not_reported_as_wrong_password(self):
        states, logs, statuses, count, _ = self.execute([portal.LoginResult(ok=False)])
        self.assertNotIn(True, states)
        self.assertEqual(statuses[-1], "启动失败：认证未通过")
        self.assertNotIn("账号或密码错误", "".join(logs))

    def test_empty_credentials_do_not_make_login_request(self):
        states, _, statuses, count, _ = self.execute([], cfg=Config(portal_type="telecom"))
        self.assertNotIn(True, states)
        self.assertEqual(count, 0)
        self.assertIn("账号密码为空", statuses[-1])

    def test_cancel_during_start_does_not_emit_running(self):
        states, _, _, _, _ = self.execute([portal.LoginResult(ok=True)], cancel=True)
        self.assertNotIn(True, states)

    def test_repeated_login_online_reply_is_not_authentication_failure(self):
        states, logs, statuses, count, _ = self.execute([
            portal.LoginResult(ok=True),
            portal.LoginResult(ok=False, ret_code=2, msg="already online"),
        ], iterations=2, online=False)
        self.assertEqual(count, 2)
        self.assertEqual(statuses[-1], "外网未连通：请检查网络类型")
        self.assertFalse(any("认证失败" in message for message in logs))

    def test_online_reply_without_internet_does_not_suppress_future_login(self):
        states, logs, statuses, count, _ = self.execute([
            portal.LoginResult(ok=True),
            portal.LoginResult(ok=False, ret_code=2, msg="already online"),
            portal.LoginResult(ok=True),
        ], iterations=3, online=False)
        self.assertEqual(count, 3)
        self.assertIn("外网未连通：请检查网络类型", statuses)
        self.assertEqual(statuses[-1], "已认证")

    def test_unknown_code_two_is_not_silently_accepted(self):
        states, _, statuses, _, _ = self.execute([
            portal.LoginResult(ok=True), portal.LoginResult(ok=False, ret_code=2),
        ], iterations=2, online=False)
        self.assertEqual(statuses[-1], "认证失败")

    def test_failure_messages_redact_credentials(self):
        states, logs, _, _, _ = self.execute([
            portal.LoginResult(ok=False, msg="invalid test-account test-secret"),
        ])
        self.assertNotIn("test-secret", "".join(logs))
        self.assertNotIn("test-account", "".join(logs))


if __name__ == "__main__":
    unittest.main()

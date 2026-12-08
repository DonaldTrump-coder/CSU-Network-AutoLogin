import unittest
from urllib.parse import parse_qs, urlparse
from unittest.mock import Mock, patch

import requests

from csu_auto_connect import portal, workers
from csu_auto_connect.config import Config


def response(url, body=b"", status=200):
    result = requests.Response()
    result.url = url
    result.status_code = status
    result._content = body
    result.headers["Content-Type"] = "text/html; charset=utf-8"
    return result


class InternetDetectionTests(unittest.TestCase):
    def session_with(self, body, status=200):
        session = Mock(spec=requests.Session)
        session.get.side_effect = lambda url, **kw: response(url, body, status)
        return session

    def test_unknown_captive_page_is_offline(self):
        session = self.session_with(b'<script>location.href="http://10.20.30.40/"</script>')
        self.assertFalse(portal.test_internet(session))

    def test_utf8_login_page_is_offline(self):
        self.assertFalse(portal.test_internet(self.session_with("请登录校园网".encode())))

    def test_unexpected_204_is_offline(self):
        self.assertFalse(portal.test_internet(self.session_with(b"", 204)))

    def test_marker_embedded_in_html_is_offline(self):
        self.assertFalse(portal.test_internet(self.session_with(b"<html>Microsoft Connect Test</html>")))

    def test_redirect_is_offline_even_with_expected_body(self):
        session = self.session_with(b"Microsoft Connect Test", 302)
        self.assertFalse(portal.test_internet(session))
        for call in session.get.call_args_list:
            self.assertFalse(call.kwargs["allow_redirects"])

    def test_changed_destination_is_offline(self):
        session = Mock(spec=requests.Session)
        session.get.return_value = response("http://10.20.30.40/", b"Microsoft Connect Test")
        self.assertFalse(portal.test_internet(session))

    def test_exact_expected_content_is_online(self):
        session = self.session_with(b"Microsoft Connect Test\r\n")
        self.assertTrue(portal.test_internet(session))
        self.assertEqual(session.get.call_count, 1)

    def test_timeout_tries_second_probe(self):
        session = Mock(spec=requests.Session)
        def get(url, **kwargs):
            if "msftconnecttest" in url:
                raise requests.Timeout("first probe unavailable")
            return response(url, b"Microsoft NCSI")
        session.get.side_effect = get
        self.assertTrue(portal.test_internet(session))
        self.assertEqual(session.get.call_count, 2)


class SimulatedClock:
    def __init__(self, worker, iterations):
        self.worker = worker
        self.iterations = iterations
        self.ticks = 0
        self.seconds = 0
        self.stopped = False

    def is_set(self):
        return self.stopped

    def set(self):
        self.stopped = True

    def wait(self, seconds):
        self.seconds += seconds
        self.ticks += 1
        if self.ticks >= self.iterations:
            self.set()
        return self.stopped


class ReconnectTests(unittest.TestCase):
    def test_week_online_then_drop_retry_new_ip_and_recover(self):
        worker = workers.AutoConnectWorker(Config(
            portal_type="telecom", user_account="test-account", user_password="test-password",
            interval_sec=3600,
        ))
        clock = SimulatedClock(worker, 172)
        worker._stop = clock
        statuses, running, finished = [], [], []
        worker.status.connect(statuses.append)
        worker.running.connect(running.append)
        worker.finished.connect(lambda: finished.append(True))
        # Advance 168 hourly checks (one week), then simulate captive pages.
        def get(url, **kwargs):
            if clock.ticks < 168 or clock.ticks >= 171:
                body = b"Microsoft Connect Test" if "msftconnecttest" in url else b"Microsoft NCSI"
            else:
                body = b'<script>location.href="http://10.20.30.40/"</script>'
            return response(url, body)
        with patch.object(worker._session, "get", side_effect=get), \
             patch.object(workers, "probe_ipconfig_ipv4", side_effect=["100.64.1.1", None, "100.64.1.2", "100.64.1.3"]), \
             patch.object(workers, "probe_ipconfig_wlan_mac", return_value="001122334455"), \
             patch.object(workers, "login_once", side_effect=[
                 portal.LoginResult(ok=True), portal.LoginResult(ok=False, ret_code=1), portal.LoginResult(ok=True),
             ]) as login:
            worker.run()
        self.assertGreaterEqual(clock.seconds, 7 * 24 * 3600)
        self.assertIn("未探测到 IP", statuses)
        self.assertIn("认证失败", statuses)
        self.assertIn("已认证", statuses)
        self.assertEqual(statuses[-1], "在线")
        self.assertEqual(login.call_count, 3)
        queries = [parse_qs(urlparse(call.args[1]).query) for call in login.call_args_list[1:]]
        self.assertEqual([q["wlan_user_ip"][0] for q in queries], ["100.64.1.2", "100.64.1.3"])
        self.assertEqual(queries[-1]["user_account"], [",0,test-account@telecomn"])
        self.assertEqual(running, [True, False])
        self.assertEqual(finished, [True])

    def test_unexpected_error_does_not_stop_future_retries(self):
        worker = workers.AutoConnectWorker(Config(portal_type="telecom", user_account="test", user_password="test"))
        worker._stop = SimulatedClock(worker, 3)
        with patch.object(workers, "test_internet", side_effect=[RuntimeError("temporary"), False]), \
             patch.object(workers, "probe_ipconfig_ipv4", return_value="100.64.1.2"), \
             patch.object(workers, "probe_ipconfig_wlan_mac", return_value="001122334455"), \
             patch.object(workers, "login_once", return_value=portal.LoginResult(ok=True)) as login:
            worker.run()
        self.assertEqual(login.call_count, 2)


if __name__ == "__main__":
    unittest.main()

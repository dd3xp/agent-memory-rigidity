import ssl
from unittest import TestCase
from unittest.mock import Mock
from urllib.parse import urlunsplit

from rigidity_benchmark.durable_native import InfrastructurePause
from rigidity_benchmark.prepared_https import PreparedHTTPS

ORIGIN = urlunsplit(("https", "offline.invalid", "", "", ""))


class PreparedChannelTests(TestCase):
    def setUp(self):
        self.connection = Mock()
        self.factory = Mock(return_value=self.connection)
        self.delays = []
        self.link = PreparedHTTPS(ORIGIN, self.delays.append, self.factory)

    def send(self):
        return self.link(ORIGIN + "/new", b"wire", "unused", "google")

    def test_only_handshake_can_repeat(self):
        c = self.connection
        c.connect.side_effect = [TimeoutError(), ConnectionRefusedError(), None]
        self.link.connect()
        c.request.assert_not_called()
        self.assertEqual(self.delays, [2, 5])
        self.assertEqual(self.link.failed_connects, 2)
        self.assertTrue(self.factory.call_args.kwargs["context"].check_hostname)
        c.getresponse.side_effect = ConnectionResetError()
        self.assertEqual(self.send(), (None, {}, b"", "ConnectionResetError"))
        self.assertRaises(InfrastructurePause, self.send)
        c.request.assert_called_once()
        self.assertEqual(c.request.call_args.kwargs["body"], b"wire")
        self.assertFalse(c.auto_open)

    def test_fail_closed(self):
        self.connection.connect.side_effect = ssl.SSLCertVerificationError()
        self.assertRaises(ssl.SSLCertVerificationError, self.link.connect)
        self.assertFalse(self.delays)
        self.connection.connect.side_effect = TimeoutError()
        self.assertRaises(InfrastructurePause, self.link.connect)
        self.assertRaises(InfrastructurePause, self.send)
        self.connection.request.assert_not_called()

    def test_no_redirect_or_origin_change(self):
        self.link.connect()
        self.assertRaises(ValueError, self.link, ORIGIN + ".other/new", b"wire", "unused", "google")
        self.connection.request.assert_not_called()
        self.link.connect()
        stream = Mock(status=302, headers={}, length=0)
        stream.readline.side_effect = [b"response", b""]
        from unittest.mock import MagicMock
        response = MagicMock()
        response.__enter__.return_value = stream
        self.connection.getresponse.return_value = response
        self.assertEqual(self.send(), (302, {}, b"response", None))
        self.connection.request.assert_called_once()

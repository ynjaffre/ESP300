import socket
import struct
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from esp300_gui import App


class UdpFeedbackTests(unittest.TestCase):
    def test_feedback_packet_and_socket_lifecycle(self):
        listener = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        listener.bind(("127.0.0.1", 0))
        listener.settimeout(1)
        self.addCleanup(listener.close)

        axes = [
            SimpleNamespace(axis=1, enabled=Mock(get=Mock(return_value=True)), pos=Mock()),
            SimpleNamespace(axis=2, enabled=Mock(get=Mock(return_value=False)), pos=Mock()),
            SimpleNamespace(axis=3, enabled=Mock(get=Mock(return_value=True)), pos=Mock()),
        ]
        dev = Mock()
        dev.position.side_effect = lambda axis: axis + 0.25
        dev.target_position.side_effect = lambda axis: axis + 0.5
        app = SimpleNamespace(
            server=None,
            host=Mock(get=Mock(return_value="127.0.0.1")),
            udp_port=Mock(get=Mock(return_value=str(listener.getsockname()[1]))),
            period=Mock(get=Mock(return_value="100")),
            btn_udp=Mock(),
            udp_status=Mock(),
            axes=axes,
            dev=dev,
            after=Mock(),
            poll=Mock(),
        )

        App.toggle_udp(app)
        self.addCleanup(lambda: app.server and app.server.close())
        app.host.get.return_value = "192.0.2.1"
        App.poll(app)
        data, _ = listener.recvfrom(1024)
        self.assertEqual(struct.unpack("<4f", data), (1.25, 1.5, 3.25, 3.5))
        self.assertEqual(dev.position.call_count, 2)
        axes[0].pos.set.assert_called_once_with("1.2500")
        app.after.assert_called_once_with(100, app.poll)

        sender = app.server
        App.toggle_udp(app)
        self.assertIsNone(app.server)
        self.assertEqual(sender.fileno(), -1)


if __name__ == "__main__":
    unittest.main()

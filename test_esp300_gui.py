import socket
import struct
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from esp300 import ESP300
from esp300_gui import App, AxisFrame


class UnitSafetyTests(unittest.TestCase):
    def test_timeout_blocks_later_queries_until_reconnection_but_stop_works(self):
        dev = ESP300.__new__(ESP300)
        dev.lock = threading.Lock()
        dev.synchronized = True
        dev.ser = Mock()
        dev.ser.readline.side_effect = [b"", b"2\r"]
        with self.assertRaises(ValueError):
            dev.require_mm(1)
        with self.assertRaises(ValueError):
            dev.require_mm(2)
        dev.stop(2)
        self.assertEqual(dev.ser.write.call_args_list, [
            unittest.mock.call(b"1SN?\r"), unittest.mock.call(b"2ST\r"),
        ])

    def test_require_mm_checks_reply(self):
        dev = ESP300.__new__(ESP300)
        dev.query = Mock()
        for response, accepted in (("2", True), ("3", False), ("", False), ("bad", False)):
            with self.subTest(response=response):
                dev.query.return_value = response
                if accepted:
                    dev.require_mm(1)
                else:
                    with self.assertRaises(ValueError):
                        dev.require_mm(1)
                dev.query.assert_called_with("1SN?")

    def test_motion_is_blocked_but_stop_and_motor_off_remain_available(self):
        dev = Mock()
        dev.require_mm.side_effect = ValueError("mm required")
        frame = SimpleNamespace(app=SimpleNamespace(dev=dev), axis=1)
        value = Mock(get=Mock(return_value="1"))
        with patch("esp300_gui.messagebox.showerror"):
            for method in ("move_abs", "move_rel", "set_velocity"):
                AxisFrame.cmd(frame, method, value)
                getattr(dev, method).assert_not_called()
            for method in ("motor_on", "home"):
                AxisFrame.cmd(frame, method)
                getattr(dev, method).assert_not_called()
        AxisFrame.cmd(frame, "stop")
        AxisFrame.cmd(frame, "motor_off")
        dev.stop.assert_called_once_with(1)
        dev.motor_off.assert_called_once_with(1)

    def test_motion_on_mm_axis_uses_values_unchanged(self):
        dev = Mock()
        frame = SimpleNamespace(app=SimpleNamespace(dev=dev), axis=2)
        value = Mock(get=Mock(return_value="1.25"))
        for method in ("move_abs", "move_rel", "set_velocity"):
            AxisFrame.cmd(frame, method, value)
            getattr(dev, method).assert_called_once_with(2, 1.25)
        self.assertEqual(dev.require_mm.call_count, 3)

    def test_poll_sends_no_partial_packet_if_axis_unit_is_invalid(self):
        axes = [
            SimpleNamespace(axis=i, enabled=Mock(get=Mock(return_value=True)), pos=Mock())
            for i in (1, 2)
        ]
        dev = Mock()
        def require_mm(axis):
            if axis == 2:
                raise ValueError("mm required")
        dev.require_mm.side_effect = require_mm
        dev.position.return_value = 1
        dev.target_position.return_value = 2
        app = SimpleNamespace(
            server=Mock(), udp_addr=("127.0.0.1", 5000), axes=axes, dev=dev,
            period=Mock(get=Mock(return_value="100")), after=Mock(), poll=Mock(),
        )
        App.poll(app)
        app.server.sendto.assert_not_called()
        axes[1].pos.set.assert_called_once_with("error")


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

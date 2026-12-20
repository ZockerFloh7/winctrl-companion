import json
import socket
import unittest

import discovery
import version


def free_udp_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]
    finally:
        s.close()


def probe(port, data, timeout=2):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(timeout)
    try:
        s.sendto(data, ("127.0.0.1", port))
        return s.recvfrom(4096)[0]
    finally:
        s.close()


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        discovery.stop()
        self.port = free_udp_port()

    def tearDown(self):
        discovery.stop()

    def test_request_gets_answer_without_token(self):
        discovery.bind({"port": 18085}, self.port)
        data = probe(self.port, json.dumps({"service": "winctrl", "discover": 1}).encode())
        answer = json.loads(data.decode("utf-8"))
        self.assertEqual(answer["service"], "winctrl")
        self.assertEqual(answer["discover"], 1)
        self.assertEqual(answer["port"], 18085)
        self.assertEqual(answer["app_version"], version.__version__)
        self.assertTrue(answer["name"])
        self.assertNotIn("token", answer)

    def test_other_datagrams_are_ignored(self):
        discovery.bind({"port": 18085}, self.port)
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.4)
        try:
            for bad in (b"hello", b"{}", b'{"service":"other","discover":1}', b'{"service":"winctrl","discover":2}'):
                s.sendto(bad, ("127.0.0.1", self.port))
            with self.assertRaises(socket.timeout):
                s.recvfrom(2048)
        finally:
            s.close()
        # The responder still works after bad input.
        data = probe(self.port, json.dumps({"service": "winctrl", "discover": 1}).encode())
        self.assertEqual(json.loads(data.decode("utf-8"))["port"], 18085)

    def test_response_is_not_taken_for_a_request(self):
        self.assertFalse(discovery.is_request(json.dumps(discovery.response_payload(8085, "PC")).encode()))
        self.assertTrue(discovery.is_request(json.dumps({"service": "winctrl", "discover": 1}).encode()))

    def test_apply_runs_only_for_lan_binding(self):
        discovery.apply({"host": "0.0.0.0", "port": 18085}, self.port)
        data = probe(self.port, json.dumps({"service": "winctrl", "discover": 1}).encode())
        self.assertEqual(json.loads(data.decode("utf-8"))["port"], 18085)
        discovery.apply({"host": "127.0.0.1", "port": 18085}, self.port)
        with self.assertRaises((socket.timeout, ConnectionRefusedError, ConnectionResetError)):
            probe(self.port, json.dumps({"service": "winctrl", "discover": 1}).encode(), timeout=0.5)

    def test_apply_follows_changed_port(self):
        discovery.apply({"host": "0.0.0.0", "port": 18085}, self.port)
        discovery.apply({"host": "0.0.0.0", "port": 18086}, self.port)
        data = probe(self.port, json.dumps({"service": "winctrl", "discover": 1}).encode())
        self.assertEqual(json.loads(data.decode("utf-8"))["port"], 18086)


if __name__ == "__main__":
    unittest.main()

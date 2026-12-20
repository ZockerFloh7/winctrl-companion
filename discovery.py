"""UDP discovery responder so LAN clients such as the ioBroker adapter can find this PC."""
import json
import logging
import socket
import threading

import version

DISCOVERY_PORT = 8085
SERVICE = "winctrl"
PROTOCOL = 1
MAX_DATAGRAM = 2048

sock = None
thread = None
stop_event = None
config_port = None
lock = threading.RLock()


def response_payload(tcp_port, hostname=None):
    """Answer for a discovery request. It never contains the token or action data."""
    name = hostname if hostname is not None else socket.gethostname()
    return {
        "service": SERVICE,
        "discover": PROTOCOL,
        "name": str(name or "WinCtrl-PC"),
        "port": int(tcp_port),
        "app_version": version.__version__,
    }


def is_request(data):
    """True only for a valid discovery probe; all other datagrams are ignored."""
    try:
        msg = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return False
    return (
        isinstance(msg, dict)
        and msg.get("service") == SERVICE
        and msg.get("discover") == PROTOCOL
        and "port" not in msg
        and "name" not in msg
    )


def bind(config, port=None):
    """Start the responder. Bound to all interfaces so UDP broadcasts arrive."""
    global sock, thread, stop_event, config_port
    port = DISCOVERY_PORT if port is None else port
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.bind(("0.0.0.0", port))
        s.settimeout(0.5)
    except OSError:
        s.close()
        raise
    event = threading.Event()
    tcp_port = int(config["port"])

    def serve():
        while not event.is_set():
            try:
                data, addr = s.recvfrom(MAX_DATAGRAM)
            except socket.timeout:
                continue
            except OSError:
                break
            if not is_request(data):
                continue
            try:
                reply = json.dumps(response_payload(tcp_port), ensure_ascii=False).encode("utf-8")
                s.sendto(reply, addr)
            except OSError:
                pass

    t = threading.Thread(target=serve, name="winctrl-discovery", daemon=True)
    t.start()
    sock = s
    thread = t
    stop_event = event
    config_port = tcp_port


def stop():
    global sock, thread, stop_event, config_port
    with lock:
        s, t, event = sock, thread, stop_event
        sock = thread = stop_event = config_port = None
    if event:
        event.set()
    if s:
        try:
            s.close()
        except OSError:
            pass
    if t and t is not threading.current_thread():
        t.join(timeout=2)


def apply(config, port=None):
    """Run the responder only while the command server is reachable from the LAN."""
    wanted = config.get("host") == "0.0.0.0"
    with lock:
        if not wanted:
            stop()
            return
        if sock is not None and config_port == int(config["port"]):
            return
        stop()
        try:
            bind(config, port)
            logging.info("PC-Erkennung aktiv: UDP-Port %s", DISCOVERY_PORT if port is None else port)
        except OSError as e:
            logging.warning("PC-Erkennung nicht gestartet (UDP-Port %s): %s", DISCOVERY_PORT if port is None else port, e)

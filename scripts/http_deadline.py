"""A total deadline for one read-only HTTP operation, including headers/DNS.

Socket timeouts alone do not bound a peer that slowly sends HTTP headers.
The caller waits only until the absolute deadline. Cancellation shuts down
known sockets; connect/send guards prevent a delayed resolver from issuing a
new HTTP request after cancellation. A daemon worker cannot keep the command
alive if the operating system resolver itself is stuck.
"""
from contextvars import copy_context
import http.client
import queue
import socket
import threading
import time
from urllib.request import HTTPSHandler


class DeadlineExceeded(TimeoutError):
    pass


class Deadline:
    def __init__(self, timeout):
        self.until = time.monotonic() + timeout
        self.cancelled = threading.Event()
        self.lock = threading.Lock()
        self.connections = []

    def remaining(self):
        value = self.until - time.monotonic()
        if self.cancelled.is_set() or value <= 0:
            raise DeadlineExceeded("request_deadline_exceeded")
        return value

    def connection(self, *args, **kwargs):
        self.remaining()
        kwargs["timeout"] = min(kwargs.get("timeout", 15), self.remaining())
        connection = http.client.HTTPSConnection(*args, **kwargs)
        with self.lock:
            self.connections.append(connection)
        original_connect, original_send = connection.connect, connection.send

        def connect():
            self.remaining()
            connection.timeout = min(connection.timeout, self.remaining())
            original_connect()
            # HTTPResponse may take ownership of the socket for Connection:
            # close; retain it so a blocked header read can still be aborted.
            connection._deadline_socket = connection.sock
            try:
                connection.sock.settimeout(self.remaining())
            except BaseException:
                connection.close()
                raise

        def send(*send_args, **send_kwargs):
            self.remaining()
            original_send(*send_args, **send_kwargs)
            self.remaining()

        connection.connect, connection.send = connect, send
        try:
            self.remaining()
        except DeadlineExceeded:
            connection.close()
            raise
        return connection

    def abort(self):
        self.cancelled.set()
        with self.lock:
            connections = tuple(self.connections)
        for connection in connections:
            for sock in (connection.sock, getattr(connection, "_deadline_socket", None)):
                if sock is not None:
                    try:
                        sock.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
            try:
                connection.close()
            except OSError:
                pass


class DeadlineHTTPSHandler(HTTPSHandler):
    def __init__(self, deadline, **kwargs):
        super().__init__(**kwargs)
        self.deadline = deadline

    def https_open(self, request):
        options = {"context": self._context}
        # Python 3.12 removed this HTTPSConnection argument and handler field;
        # the supplied SSLContext continues to enforce hostname verification.
        if hasattr(self, "_check_hostname"):
            options["check_hostname"] = self._check_hostname
        return self.do_open(self.deadline.connection, request, **options)


def within_deadline(action, timeout):
    if timeout <= 0:
        raise DeadlineExceeded("request_deadline_exceeded")
    deadline = Deadline(timeout)
    outcomes = queue.Queue(maxsize=1)
    context = copy_context()

    def run():
        try:
            result = context.run(action, deadline)
            outcomes.put_nowait((True, result))
        except BaseException as error:
            outcomes.put_nowait((False, error))

    threading.Thread(target=run, name="fotomag-static-request", daemon=True).start()
    try:
        successful, value = outcomes.get(timeout=deadline.remaining())
        deadline.remaining()
    except (queue.Empty, DeadlineExceeded):
        deadline.abort()
        raise DeadlineExceeded("request_deadline_exceeded") from None
    except BaseException:
        deadline.abort()
        raise
    if not successful:
        raise value
    return value

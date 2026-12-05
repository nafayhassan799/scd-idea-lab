"""HTTPS requests to fixed provider origins with DNS and TLS checks."""

import http.client
import ipaddress
import socket
import ssl
import time
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from threading import BoundedSemaphore, Lock, Timer
from urllib.parse import SplitResult, urlsplit

from services.source_api import SourceFailure

MAX_BODY = 2 * 1024 * 1024


@dataclass(frozen=True)
class Reply:
    status: int
    headers: dict[str, str]
    body: bytes


def check_target(url: str, allowed_host: str) -> SplitResult:
    try:
        target = urlsplit(url)
        if (
            target.scheme == "https" and target.hostname == allowed_host
            and target.netloc.lower() in {allowed_host, f"{allowed_host}:443"}
            and target.port in (None, 443) and not target.fragment
        ):
            return target
    except ValueError:
        pass
    raise SourceFailure("destination_denied")


def public_address(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    if isinstance(ip, ipaddress.IPv6Address) and (
        ip.ipv4_mapped or ip.sixtofour or ip.teredo
        or ip in ipaddress.ip_network("64:ff9b::/96")
        or ip in ipaddress.ip_network("64:ff9b:1::/48")
    ):
        return False
    return ip.is_global and not (
        ip.is_multicast or ip.is_reserved or ip.is_loopback or ip.is_link_local
        or ip.is_unspecified or (isinstance(ip, ipaddress.IPv6Address) and ip.is_site_local)
    )


def resolve_public(host: str) -> tuple:
    answers = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP)
    if not answers or any(not public_address(str(answer[4][0])) for answer in answers):
        raise SourceFailure("destination_denied")
    # Pin the connection to a checked numeric sockaddr. TLS still checks the provider hostname.
    return next((answer for answer in answers if answer[0] == socket.AF_INET), answers[0])


class PinnedConnection(http.client.HTTPSConnection):
    def __init__(self, host: str, address: tuple, timeout: float, context: ssl.SSLContext):
        super().__init__(host, port=443, timeout=timeout, context=context)
        self.address = address
        self.tls = context
        self.socket_timeout = timeout
        self.guard = Lock()
        self.active: socket.socket | None = None
        self.expired = False

    def abort(self) -> None:
        with self.guard:
            self.expired = True
            if self.active is not None:
                try:
                    self.active.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                self.active.close()

    def connect(self) -> None:
        family, socktype, proto, _, sockaddr = self.address
        with self.guard:
            if self.expired:
                raise TimeoutError
            raw = socket.socket(family, socktype, proto)
            self.active = raw
        try:
            raw.settimeout(self.socket_timeout)
            raw.connect(sockaddr)
            with self.guard:
                if self.expired:
                    raise TimeoutError
                tls = self.tls.wrap_socket(raw, server_hostname=self.host, do_handshake_on_connect=False)
                self.active = tls
                self.sock = tls
            tls.do_handshake()
        except BaseException:
            raw.close()
            raise


class PublicTransport:
    def __init__(self) -> None:
        self.context = ssl.create_default_context()
        self.executor = ThreadPoolExecutor(max_workers=8, thread_name_prefix="m5-https")
        self.capacity = BoundedSemaphore(8)

    def get(self, url: str, host: str, headers: dict[str, str], timeout: float) -> Reply:
        return self._submit("GET", url, host, headers, timeout)

    def post_json(self, url: str, host: str, headers: dict[str, str], timeout: float, body: bytes) -> Reply:
        if len(body) > 24_576:
            raise SourceFailure("invalid_request")
        return self._submit("POST", url, host, headers, timeout, body)

    def _submit(self, method: str, url: str, host: str, headers: dict[str, str], timeout: float,
                body: bytes | None = None) -> Reply:
        target = check_target(url, host)
        if not self.capacity.acquire(blocking=False):
            raise SourceFailure("source_unavailable")
        future = self.executor.submit(self._request, method, target, host, headers, time.monotonic() + timeout, body)
        future.add_done_callback(self._release)
        try:
            return future.result(timeout=timeout)
        except TimeoutError as exc:
            future.cancel()
            raise SourceFailure("source_timeout") from exc
        except (OSError, http.client.HTTPException) as exc:
            raise SourceFailure("source_unavailable") from exc

    def _release(self, _: Future[Reply]) -> None:
        self.capacity.release()

    def _request(self, method: str, target: SplitResult, host: str, headers: dict[str, str], deadline: float,
                 body: bytes | None) -> Reply:
        address = resolve_public(host)
        timeout = deadline - time.monotonic()
        if timeout <= 0:
            raise TimeoutError
        connection = PinnedConnection(host, address, timeout, self.context)
        timer = Timer(timeout, connection.abort)
        timer.daemon = True
        timer.start()
        path = target.path + ("?" + target.query if target.query else "")
        try:
            connection.request(method, path, body=body, headers=headers)
            reply = connection.getresponse()
            fields = {key.lower(): value for key, value in reply.getheaders()}
            if reply.status != 200:
                return Reply(reply.status, fields, b"")
            if fields.get("content-encoding", "identity").lower() != "identity":
                raise SourceFailure("invalid_upstream")
            maximum = 65_536 if method == "POST" else MAX_BODY
            data = reply.read(maximum + 1)
            if len(data) > maximum:
                raise SourceFailure("invalid_upstream")
            return Reply(reply.status, fields, data)
        finally:
            timer.cancel()
            connection.close()

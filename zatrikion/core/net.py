"""Small HTTP helpers on the standard library, with cancellable NDJSON streams."""

import http.client
import json
import socket
import threading
import urllib.error
import urllib.parse
import urllib.request

from .. import VERSION
from ..i18n import _

USER_AGENT = f"Zatrikion/{VERSION}"


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def _error_message(status, body):
    if status == 429:
        return _("Too many requests. Wait a minute, then try again.")
    if status == 401:
        return _("Your sign-in expired. Sign in again.")
    try:
        error = json.loads(body).get("error")
    except (ValueError, AttributeError):
        error = None
    if isinstance(error, str):
        return error
    if error:
        return json.dumps(error)
    return _("The server answered with error {status}.").format(status=status)


def _headers(token, accept, extra=None):
    headers = {"User-Agent": USER_AGENT, "Accept": accept}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    headers.update(extra or {})
    return headers


def request(url, method="GET", form=None, body=None, token=None,
            accept="application/json", timeout=30):
    data, extra = None, {}
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
        extra["Content-Type"] = "application/x-www-form-urlencoded"
    elif body is not None:
        data = json.dumps(body).encode()
        extra["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method,
                                 headers=_headers(token, accept, extra))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        raise ApiError(error.code, _error_message(error.code, error.read())) from None
    except (urllib.error.URLError, OSError, http.client.HTTPException) as error:
        reason = getattr(error, "reason", error)
        raise ApiError(0, _("No connection. Check your network. ({reason})").format(
            reason=reason)) from None


def request_json(url, **kwargs):
    return json.loads(request(url, **kwargs) or b"{}")


class Stream:
    """A newline-delimited JSON response that another thread can close."""

    def __init__(self, url, method="GET", form=None, token=None, timeout=30):
        self._url = url
        self._method = method
        self._form = form
        self._token = token
        self._timeout = timeout
        self._sock = None
        self._lock = threading.Lock()
        self.closed = False

    def __iter__(self):
        parts = urllib.parse.urlsplit(self._url)
        connection_class = (http.client.HTTPSConnection if parts.scheme == "https"
                            else http.client.HTTPConnection)
        connection = connection_class(parts.netloc, timeout=self._timeout)
        path = parts.path + (f"?{parts.query}" if parts.query else "")
        body, extra = None, {}
        if self._form is not None:
            body = urllib.parse.urlencode(self._form)
            extra["Content-Type"] = "application/x-www-form-urlencoded"
        try:
            connection.request(self._method, path, body=body,
                               headers=_headers(self._token, "application/x-ndjson", extra))
            with self._lock:
                self._sock = connection.sock
                if self.closed:
                    return
            response = connection.getresponse()
            if response.status >= 400:
                raise ApiError(response.status,
                               _error_message(response.status, response.read()))
            while not self.closed:
                line = response.readline()
                if not line:
                    return
                line = line.strip()
                if line:
                    yield json.loads(line)
        except (OSError, http.client.HTTPException, ValueError) as error:
            if not self.closed:
                raise ApiError(0, _("The connection dropped. ({error})").format(
                    error=error)) from None
        finally:
            connection.close()

    def close(self):
        with self._lock:
            self.closed = True
            if self._sock is not None:
                try:
                    self._sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

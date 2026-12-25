"""Sign in to Lichess with OAuth2 PKCE and a one-shot loopback server."""

import base64
import hashlib
import http.server
import secrets
import time
import urllib.parse

from .. import APP_ID, APP_NAME
from ..i18n import _
from .lichess import HOST, SCOPES
from .net import ApiError, request_json


def authorize(open_url, cancelled, timeout=300):
    """Blocks until the browser comes back. Returns an access token or None."""
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(16)
    result = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            url = urllib.parse.urlsplit(self.path)
            query = dict(urllib.parse.parse_qsl(url.query))
            if url.path != "/callback" or query.get("state") != state:
                self.send_error(404)
                return
            result.update(query)
            text = (_("Signed in. You can close this tab.") if "code" in query
                    else _("Sign-in was cancelled. You can close this tab."))
            body = f"<!doctype html><title>{APP_NAME}</title><p>{text}</p>".encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass  # the request line holds the one-time code

    with http.server.HTTPServer(("127.0.0.1", 0), Handler) as server:
        server.timeout = 0.5
        redirect = f"http://127.0.0.1:{server.server_port}/callback"
        open_url(f"{HOST}/oauth?" + urllib.parse.urlencode({
            "response_type": "code", "client_id": APP_ID, "redirect_uri": redirect,
            "code_challenge_method": "S256", "code_challenge": challenge,
            "scope": SCOPES, "state": state}))
        deadline = time.monotonic() + timeout
        while not result and not cancelled.is_set() and time.monotonic() < deadline:
            server.handle_request()
    if "code" not in result:
        if "error" in result:
            raise ApiError(0, _("Lichess did not allow the sign-in."))
        return None
    return request_json(f"{HOST}/api/token", method="POST", form={
        "grant_type": "authorization_code", "code": result["code"],
        "code_verifier": verifier, "redirect_uri": redirect,
        "client_id": APP_ID})["access_token"]

"""Regression tests for OpenList file-path header encoding.

OpenList (AList) expects the ``File-Path`` header to be URL-encoded. A raw
non-ASCII path (for example a Chinese filename) cannot even be put into an
HTTP header by ``requests``: it raises ``UnicodeEncodeError: 'latin-1' codec
can't encode characters ...``. Because that happens per upload task and is
retried, the dashboard showed the same error many times.

Run with: ``python3 -m unittest discover -s tests -v``
"""

import os
import sys
import tempfile
import time
import unittest
from urllib.parse import quote, unquote

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sync_app.openlist_client import OpenListClient  # noqa: E402


class FakeResponse:
    def __init__(self, status_code=200, json_data=None):
        self.status_code = status_code
        self._json = json_data
        self.text = ""
        self.headers = {}

    def json(self):
        if self._json is None:
            raise ValueError("no json body")
        return self._json


class StrictHeaderSession:
    """Session stub that enforces requests' latin-1 header restriction."""

    def __init__(self, put_statuses, login_token="new-token"):
        self._put_statuses = list(put_statuses)
        self._login_token = login_token
        self.put_calls = []
        self.post_calls = []
        self.headers = {}

    @staticmethod
    def _check_headers(headers):
        for key, value in (headers or {}).items():
            if isinstance(value, str):
                # This is exactly what requests/urllib3 does when preparing a
                # request; a raw Chinese path fails here.
                value.encode("latin-1")

    def put(self, url, headers=None, data=None, files=None, timeout=None):
        self._check_headers(headers)
        self.put_calls.append({
            "url": url,
            "headers": dict(headers or {}),
            "has_data": data is not None,
            "has_files": files is not None,
        })
        return FakeResponse(self._put_statuses.pop(0))

    def post(self, url, json=None, timeout=None):
        self.post_calls.append({"url": url, "json": json})
        return FakeResponse(200, {"code": 200, "data": {"token": self._login_token}})


class TestFilePathVariableEncoding(unittest.TestCase):
    def setUp(self):
        fd, self.local_path = tempfile.mkstemp(suffix=".txt")
        os.write(fd, b"hello")
        os.close(fd)
        self.remote_path = "/github-sync/TGBUG/repo/src/中文 文件名#1 100%+.txt"

    def tearDown(self):
        os.remove(self.local_path)

    def _client(self, session):
        client = OpenListClient("http://openlist.example", "user", "pass")
        client.session = session
        client._token = "jwt-token"
        client._token_expiry = time.time() + 3600
        return client

    def assertFileHeaderRoundTrips(self, headers):
        value = headers["File-Path"]
        self.assertTrue(value.isascii(), f"File-Path must be ASCII, got {value!r}")
        value.encode("latin-1")  # would raise for the old raw path
        self.assertEqual(unquote(value), self.remote_path)
        self.assertEqual(value, quote(self.remote_path, safe="/"))

    def test_stream_upload_sends_encoded_file_path(self):
        session = StrictHeaderSession([200])
        client = self._client(session)

        self.assertTrue(client.upload_file(self.local_path, self.remote_path))

        self.assertEqual(len(session.put_calls), 1)
        call = session.put_calls[0]
        self.assertEqual(call["url"], "http://openlist.example/api/fs/put")
        self.assertFileHeaderRoundTrips(call["headers"])

    def test_stream_upload_401_retry_keeps_encoded_file_path(self):
        session = StrictHeaderSession([401, 200], login_token="renewed")
        client = self._client(session)

        self.assertTrue(client.upload_file(self.local_path, self.remote_path))

        self.assertEqual(len(session.put_calls), 2)
        for call in session.put_calls:
            self.assertFileHeaderRoundTrips(call["headers"])
        self.assertEqual(session.put_calls[1]["headers"]["Authorization"], "renewed")
        self.assertEqual(len(session.post_calls), 1)

    def test_form_fallback_sends_encoded_file_path(self):
        session = StrictHeaderSession([500, 200])
        client = self._client(session)

        self.assertTrue(client.upload_file(self.local_path, self.remote_path))

        self.assertEqual(len(session.put_calls), 2)
        stream_call, form_call = session.put_calls
        self.assertTrue(stream_call["has_data"])
        self.assertTrue(form_call["has_files"])
        self.assertEqual(form_call["url"], "http://openlist.example/api/fs/form")
        self.assertFileHeaderRoundTrips(form_call["headers"])

    def test_form_upload_401_retry_keeps_encoded_file_path(self):
        session = StrictHeaderSession([500, 401, 200], login_token="renewed")
        client = self._client(session)

        self.assertTrue(client.upload_file(self.local_path, self.remote_path))

        self.assertEqual(len(session.put_calls), 3)
        for call in session.put_calls:
            self.assertFileHeaderRoundTrips(call["headers"])
        self.assertEqual(session.put_calls[2]["headers"]["Authorization"], "renewed")

    def test_ascii_paths_are_not_changed(self):
        path = "/github-sync/TGBUG/repo/README.md"
        self.assertEqual(OpenListClient._encode_file_path(path), path)


if __name__ == "__main__":
    unittest.main()

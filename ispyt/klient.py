"""Найменший HTTP-клієнт без залежностей: повертає (код, відповідь) і ніколи не кидає винятку за відмови сервера."""

import http.cookiejar
import json
import urllib.error
import urllib.parse
import urllib.request


class Klient:
    def __init__(self, base, token=None):
        self.base, self.token = base, token
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
        )

    def __call__(self, method, path, data=None):
        headers = {'content-type': 'application/json', 'accept': 'application/json'}
        if self.token:
            headers['authorization'] = 'token ' + self.token
        request = urllib.request.Request(
            self.base + urllib.parse.quote(path, safe='/?=&%'),
            method=method,
            data=None if data is None else json.dumps(data).encode(),
            headers=headers,
        )
        try:
            with self.opener.open(request, timeout=170) as r:
                return r.status, json.loads(r.read() or b'{}')
        except urllib.error.HTTPError as e:
            text = e.read().decode(errors='replace')
            try:
                body = json.loads(text)
                text = body.get('exception') or body.get('_server_messages') or body.get('message') or text
            except ValueError:
                pass
            return e.code, str(text)[:300]

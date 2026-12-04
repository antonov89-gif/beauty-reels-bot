"""Synthetic Gateway tests; no GitHub, user credentials, sessions or inference."""
import unittest
import opencode_gateway_stability as fixtures


class OriginTests(fixtures.GatewayTests):
    def cookie(self):
        code, headers, _ = self.request('GET', '/__oc_browser_login', headers={'Authorization': fixtures.AUTH})
        self.assertEqual(code, 303)
        return headers['Set-Cookie'].split(';', 1)[0]

    def post(self, headers):
        self.upstream.finish.set()
        return self.request('POST', '/__oc_readonly_diagnostic_nonexistent_20261202', '{}',
                            {'Content-Type': 'application/json', **headers})

    def test_native_basic_does_not_need_browser_cookies(self):
        self.assertEqual(self.post({'Authorization': fixtures.AUTH})[0], 204)
        self.assertEqual(self.post({'Authorization': fixtures.AUTH, 'Origin': 'https://gateway.test'})[0], 204)
        self.assertEqual(self.post({'Authorization': fixtures.AUTH, 'Origin': 'https://foreign.invalid'})[0], 403)
        self.assertEqual(self.post({})[0], 401)

    def test_cookie_origin_and_tunnel_rewrite(self):
        cookie = self.cookie()
        self.assertEqual(self.post({'Cookie': cookie, 'Origin': 'https://gateway.test', 'Sec-Fetch-Site': 'same-origin'})[0], 204)
        self.assertEqual(self.post({'Cookie': cookie, 'Origin': 'http://localhost:4097', 'Sec-Fetch-Site': 'same-origin'})[0], 204)
        self.assertEqual(self.post({'Cookie': cookie, 'Origin': 'https://foreign.invalid', 'Sec-Fetch-Site': 'cross-site'})[0], 403)
        self.assertEqual(self.post({'Cookie': cookie})[0], 403)

    def test_401_without_upstream_marker_does_not_identify_tunnel(self):
        # Same signature as the failed public probe can be produced by Gateway
        # if an intermediary removes the cookie. It is not proof of that removal.
        headers = {'Origin': 'https://gateway.test', 'Sec-Fetch-Site': 'same-origin'}
        self.assertEqual(self.post({'Cookie': self.cookie(), **headers})[0], 204)
        code, response_headers, _ = self.post(headers)
        self.assertEqual(code, 401)
        self.assertNotIn('X-Oc-Upstream-Response', response_headers)


if __name__ == '__main__':
    unittest.main()

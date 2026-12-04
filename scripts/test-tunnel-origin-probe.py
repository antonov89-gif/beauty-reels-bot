import contextlib
import importlib.util
import io
import json
from email.message import Message
from pathlib import Path
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('probe', Path(__file__).with_name('diagnose-tunnel-origin.py'))
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


class PrivateProbeTests(unittest.TestCase):
    def test_state_block_has_no_connection_or_start(self):
        with patch.object(probe, 'gh', return_value={'state': 'Shutdown'}) as api:
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(probe.main(), 1)
            self.assertEqual(api.call_count, 1)
            self.assertFalse(json.loads(output.getvalue())['host_started'])

    def test_credentials_never_in_report_and_no_visibility_mutation(self):
        ports = [{'sourcePort': 4097, 'visibility': 'private'}]
        def api(*args):
            if args[0] == 'codespace':
                self.assertEqual(args[1], 'ports')
                self.assertNotIn('visibility', args)
                return ports
            self.assertEqual(args[0], 'api')
            if 'refresh=true' in args[1]:
                return {'state': 'Available', 'connection': {'tunnelProperties': {'connectAccessToken': 'private-token-fixture'}}}
            return {'state': 'Available'}
        with patch.object(probe, 'gh', side_effect=api), patch.object(probe, 'probe', return_value={'status': 401}):
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(probe.main(), 0)
            self.assertNotIn('private-token-fixture', output.getvalue())
            self.assertEqual(len(json.loads(output.getvalue())['rows']), 20)

    def test_header_values_and_cookies_are_redacted(self):
        headers = Message()
        headers['Set-Cookie'] = 'tunnel_cookie=private-value; Secure; HttpOnly'
        headers['Location'] = 'https://github.com/login?token=private-value'
        headers['WWW-Authenticate'] = 'tunnel private-value'
        row = probe.evidence(401, headers, b'private body')
        self.assertNotIn('private-value', repr(row))
        self.assertNotIn('private body', repr(row))
        self.assertEqual(row['set_cookie_names'], ['tunnel_cookie'])


if __name__ == '__main__':
    unittest.main()

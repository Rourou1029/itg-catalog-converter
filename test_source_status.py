import os
import unittest
from pathlib import Path
from urllib.parse import urlsplit

import app


class SourceStatusTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv('ITG_TEST_CHROMIUM'), 'set ITG_TEST_CHROMIUM')
    def test_source_transitions(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ['ITG_TEST_CHROMIUM'],
                                         args=['--no-sandbox'])
            page = browser.new_page()
            def route(req):
                if urlsplit(req.request.url).path == '/':
                    req.fulfill(body=Path(app.__file__).with_name('index.html').read_text(),
                                content_type='text/html; charset=utf-8')
                elif req.request.url.endswith('/api/config'):
                    req.fulfill(body=b''.join(app.application({'PATH_INFO': '/api/config'}, lambda *_: None)), content_type='application/json')
                else:
                    req.fulfill(json={})
            page.route('**/*', route)
            page.goto('http://test.invalid')
            page.wait_for_function("document.querySelector('#lang') !== null")
            for state, flag, errors, expected, blocked in [
                ('ready', False, [], '請確認後送出', False),
                ('review_only', False, [], '僅供核對', True),
                ('ready', True, [], '僅供核對', True),
                ('unsupported_pdf', True, [], '尚未支援', True),
                ('unsupported_pdf', True, ['specific source error'], 'specific source error', True),
                ('ready', False, [], '請確認後送出', False),
            ]:
                page.evaluate('loadExtracted', dict(cfg=dict(source_status=state, review_only=flag),
                                                    errors=errors))
                self.assertIn(expected, page.locator('#status').inner_text())
                self.assertEqual(page.locator('#review').is_disabled(), blocked)
                self.assertEqual(page.locator('#submitHint').is_hidden(), blocked)
                if blocked:
                    page.evaluate('submitReview()')
                    self.assertIn(expected, page.locator('#rowcount').inner_text())
            browser.close()

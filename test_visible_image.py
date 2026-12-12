import base64
import io
import os
import unittest
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image
import app


def png(image):
    buffer=io.BytesIO()
    image.save(buffer,'PNG')
    return buffer.getvalue()


class VisibleImageTests(unittest.TestCase):
    def test_replacement_and_zip_require_nonzero_alpha(self):
        image=Image.new('RGBA',(400,300),(255,12,35,0))
        encoded=base64.b64encode(png(image)).decode()
        with self.assertRaisesRegex(ValueError,'No visible'):
            app.dispatch('/api/image',{'image':encoded})
        with self.assertRaisesRegex(ValueError,'No visible'):
            app.dispatch('/api/zipimages',{'items':[{'filename':'TEST.png','data':encoded}]})
        image.putpixel((31,72),(0,0,0,1))
        self.assertEqual(app._remove_bg(image).getpixel((0,0)),(0,0,0,1))

    @unittest.skipUnless(os.getenv('ITG_TEST_CHROMIUM') and os.getenv('ITG_VISIBLE_PDF'),
                         'set ITG_TEST_CHROMIUM and ITG_VISIBLE_PDF (FB13A fixture)')
    def test_failed_replacement_revokes_existing_review(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ['ITG_TEST_CHROMIUM'],args=['--no-sandbox'])
            page=browser.new_page()
            def route(request):
                req=request.request
                body=req.post_data_buffer or b''
                headers=[]
                response=app.application(dict(PATH_INFO=urlsplit(req.url).path,REQUEST_METHOD=req.method,
                    CONTENT_LENGTH=str(len(body)),CONTENT_TYPE='application/json',**{'wsgi.input':io.BytesIO(body)}),
                    lambda status,h:headers.extend([int(status[:3]),dict(h)]))
                request.fulfill(status=headers[0],headers=headers[1],body=b''.join(response))
            page.route('**/*',route)
            page.goto('http://test.invalid')
            page.locator('#pdfs').set_input_files(Path(os.environ['ITG_VISIBLE_PDF']))
            page.locator('#convert').click()
            page.wait_for_function("document.querySelector('#rows').value.length>0")
            page.locator('#spanMm').fill('8')
            page.locator('#review').click()
            page.wait_for_selector('#add:enabled')
            blank=png(Image.new('RGBA',(60,60),(255,255,255,0)))
            page.locator('#replaceImage').set_input_files(dict(name='empty.png',mimeType='image/png',buffer=blank))
            page.wait_for_function("document.querySelector('#imgwarn').textContent.includes('No visible')")
            self.assertTrue(page.locator('#add').is_disabled())
            page.locator('#spanMm').fill('8')
            page.locator('#review').click()
            self.assertTrue(page.locator('#add').is_disabled())
            self.assertTrue(page.locator('#exportZip').is_disabled())
            page.evaluate("url=>{sourceImage=url}",'data:image/png;base64,'+base64.b64encode(blank).decode())
            self.assertEqual(page.evaluate('renderCanvas()'),'')
            page.locator('#clearImage').click()
            page.locator('#spanMm').fill('8')
            page.locator('#review').click()
            page.wait_for_selector('#add:enabled')
            browser.close()

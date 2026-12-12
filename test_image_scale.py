import base64
import io
import os
import unittest
from zipfile import ZipFile

from PIL import Image, ImageDraw
import app


@unittest.skipUnless(os.environ.get('ITG_TEST_CHROMIUM'), 'set ITG_TEST_CHROMIUM for canvas measurements')
class ImageScaleTests(unittest.TestCase):
    def test_shared_canvas_scale_and_zip(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as playwright:
            browser=playwright.chromium.launch(executable_path=os.environ['ITG_TEST_CHROMIUM'],args=['--no-sandbox'])
            page=browser.new_page()
            def route(request):
                if request.request.url.endswith('/api/config'):
                    request.fulfill(json={'langs':app.c.LANGS,'cats':app.c.CATS,'fields':app.c.FIELDS,'headers':app.c.HEAD})
                else:
                    request.fulfill(content_type='text/html',body=(app.ROOT/'index.html').read_text())
            page.route('**/*',route)
            page.goto('http://test.invalid/')
            page.wait_for_selector('#height')
            items=[]
            for series,dims in [('SL1616',(4,4,4)),('PFC433835D',(43,35,38))]:
                length,width,height=dims
                span=length+.55*width
                # Synthetic orthographic silhouette with terminal and marking. No product photo.
                image=Image.new('RGBA',(round(span*20)+10,round((height+.45*width)*20)+10))
                draw=ImageDraw.Draw(image)
                draw.rectangle((9,5,image.width-10,image.height-6),fill='navy')
                draw.rectangle((5,image.height//2,image.width-6,image.height//2+6),fill='silver')
                draw.rectangle((image.width//2,10,image.width//2+6,17),fill='white')
                buffer=io.BytesIO()
                image.save(buffer,'PNG')
                uploaded=app.dispatch('/api/image',{'image':base64.b64encode(buffer.getvalue()).decode()})['image']
                for key,value in zip(('length','width','height'),dims):
                    page.locator('#'+key).fill(str(value))
                page.evaluate('src => {sourceImage=src}',uploaded)
                self.assertEqual(page.evaluate('renderCanvas()'),'')
                page.locator('#spanMm').fill(str(span))
                encoded=page.evaluate('renderCanvas()')
                self.assertTrue(encoded.startswith('data:image/png'))
                items.append(dict(filename=series+'.png',data=encoded))
            archive=app.dispatch('/api/zipimages',{'items':items})
            with ZipFile(io.BytesIO(base64.b64decode(archive['zip_b64']))) as files:
                for item,expected in zip(items,[(24.8,23.2),(249,215)]):
                    data=files.read(item['filename'])
                    self.assertEqual(data,base64.b64decode(item['data'].split(',')[1]))
                    im=Image.open(io.BytesIO(data))
                    self.assertEqual(im.size,(400,300))
                    left,top,right,bottom=im.getchannel('A').getbbox()
                    self.assertAlmostEqual(right-left,expected[0],delta=2)
                    self.assertAlmostEqual(bottom-top,expected[1],delta=2)
            page.locator('#scale').fill('16')
            self.assertEqual(page.evaluate('renderCanvas()'),'')
            self.assertIn('380',page.locator('#scaleHint').inner_text())
            browser.close()

"""Check a generated family gate, bookmark and offline copy using local fixtures only."""
import argparse
import base64
import json
from pathlib import Path
import re
import shutil
import sys
from tempfile import TemporaryDirectory
import zipfile

from playwright.sync_api import sync_playwright


def check(site, out, pin, secret, proof):
    worker=(site/'worker/index.js').read_text()
    page_html=json.loads(re.search(r'^const gate=(.*);$',worker,re.M)[1])
    encrypted=base64.b64decode(json.loads(re.search(r'^const encrypted=(.*);$',worker,re.M)[1]))
    assert secret not in worker and proof not in worker
    assert 'catalogData" type=' not in page_html and 'FAMILY_PROOF' not in page_html
    origin='http://localhost:3000/'
    bad=('0' if pin[0]!='0' else '1')+pin[1:]
    with sync_playwright() as pw,TemporaryDirectory() as folder:
        browser=pw.chromium.launch(executable_path=shutil.which('chromium'),headless=True)
        try:
            tab=browser.new_page(viewport={'width':390,'height':844})
            errors=[]
            tab.on('pageerror',lambda e:errors.append(e.name))
            tab.set_default_timeout(35000)
            offline=None
            attempts=[]
            def handle(route):
                req=route.request
                if req.url==origin and req.method=='GET':
                    return route.fulfill(body=offline.read_text() if offline else page_html, content_type='text/html;charset=utf-8')
                if req.url==origin+'catalog' and req.method=='POST' and not offline:
                    success=req.post_data==proof
                    attempts.append(success)
                    return route.fulfill(status=200 if success else 403,body=encrypted if success else b'')
                errors.append('unexpected request')
                route.abort()
            tab.route('**/*',handle)
            def unlock(value,fail=False):
                tab.fill('#pin',value)
                tab.click('#enter')
                if fail:tab.wait_for_function("document.querySelector('#feedback').textContent.includes('不匹配')")
                else:tab.wait_for_selector('#plannerOverview strong')
            tab.goto(origin)
            assert tab.is_visible('#link')
            tab.fill('#pin',pin)
            tab.click('#enter')
            assert not attempts and '专用链接' in tab.inner_text('#feedback')
            tab.fill('#link',origin+'#planner&family='+secret)
            unlock(bad,True)
            unlock(pin)
            assert attempts==[False, True]
            tab.click('[data-page=pictures]')
            tab.wait_for_selector('#pictureFields')
            tab.wait_for_function("location.hash.startsWith('#pictures&family=')")
            assert tab.url.endswith(secret)
            tab.reload()
            assert not tab.is_visible('#link')
            unlock(pin)
            tab.wait_for_selector('#pictureFields')
            assert tab.evaluate('document.documentElement.scrollWidth<=innerWidth')
            assert not errors
            print('Family link, keypad and bookmark verified')
            tab.click('#offline')
            with tab.expect_download() as d:tab.click('#offlineDownload')
            backup=Path(folder)/'backup.html'
            d.value.save_as(backup)
            assert secret not in backup.read_text()
            attempts.clear()
            for offline in [backup,out/'书单工坊-家庭离线版.html']:
                tab.goto(origin)
                assert not tab.is_visible('#link')
                unlock(bad,True)
                unlock(pin)
                tab.click('[data-page=pictures]')
                tab.wait_for_selector('#pictureFields')
                with tab.expect_download() as d:tab.click('#export')
                dest=Path(folder)/'pictures.xlsx'
                d.value.save_as(dest)
                with zipfile.ZipFile(dest) as f:assert not f.testzip()
                assert not attempts and not errors
            print('Offline app and backup verified without network dependencies')
        finally:
            browser.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('site',type=Path)
    parser.add_argument('out',type=Path)
    args=parser.parse_args()
    values=[sys.stdin.readline().strip() for _ in range(3)]
    try:
        check(args.site,args.out,*values)
    except Exception as exc:
        # Browser diagnostics can contain a private URL. Keep the output free of credentials.
        import traceback
        print(type(exc).__name__,[f.lineno for f in traceback.extract_tb(exc.__traceback__) if f.filename==__file__])
        sys.exit(1)

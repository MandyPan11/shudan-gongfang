"""Exercise the shipping HTML and shared batches in headless Chromium, entirely offline."""
import argparse
import csv
import getpass
import os
from pathlib import Path
import shutil
import sys
import tempfile
from urllib.parse import urlsplit

from openpyxl import load_workbook
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
ORIGIN='http://localhost:3000/'
BATCHES={f.name:f for f in (ROOT/'imports').glob('*.sdb')}


def serve(route):
    url=route.request.url
    path=urlsplit(url).path
    if not url.startswith(ORIGIN):
        raise AssertionError('Unexpected network request')
    if path=='/':
        return route.fulfill(path=ROOT/'index.html',content_type='text/html;charset=utf-8')
    if path=='/shared-index.json':
        return route.fulfill(json={'version':1,'files':sorted(BATCHES)})
    if path.startswith('/imports/') and path[9:] in BATCHES:
        return route.fulfill(path=BATCHES[path[9:]])
    return route.fulfill(status=404)


def download(page,selector,target):
    with page.expect_download(timeout=45000) as event:
        page.locator(selector).click()
    event.value.save_as(target)


def check(page,secret,out):
    errors=[]
    page.on('pageerror',lambda e: errors.append(e.name))
    page.route('**/*',serve)
    page.goto(ORIGIN)
    page.fill('#access','A'*22)
    page.click('#enter')
    page.wait_for_function("document.querySelector('#feedback').textContent.includes('不匹配')")
    page.fill('#access',secret)
    page.click('#enter')
    page.wait_for_selector('#plannerOverview strong',timeout=30000)
    page.wait_for_function("document.getElementById('dbState').textContent.includes('已读取共享书库')")
    print('Planner',page.inner_text('#plannerOverview'))
    download(page,'#export',out/'plan.xlsx')
    workbook=load_workbook(out/'plan.xlsx',read_only=True,data_only=True)
    sheet=list(workbook.active.values)
    workbook.close()
    assert sheet[-1][7]<=sheet[1][1]
    assert sheet[-1][7]==round(sum(row[5]*row[6] for row in sheet[6:-1]),2)
    assert len(set(row[2] for row in sheet[6:-1]))==len(sheet)-7
    assert all(row[4]>=2023 and row[6]==1 for row in sheet[6:-1])
    print('Order export',len(sheet)-7,sheet[-1][7])
    page.click('#browseAll')
    page.wait_for_selector('#catalogList tbody')
    totals=page.locator('#catalogOverview strong').all_text_contents()
    counts=[int(s.replace(',','')) for s in totals]
    print('All, stock, zero, unknown, held',counts)
    assert sum(counts[1:])==counts[0]
    assert page.get_attribute('[data-av=all]','aria-pressed')=='true'
    assert totals[0] in page.inner_text('#catCount')
    download(page,'#downloadCatalog',out/'catalog.csv')
    with (out/'catalog.csv').open(encoding='utf-8-sig',newline='') as f:
        rows=csv.DictReader(f)
        n=series=matches=0
        audit_counts=dict.fromkeys(['topicBatch','topicContent','topicTitle','topicLocal','unknownTopic'],0)
        levels={'AI · 书目内容佐证':'topicContent','AI · ISBN 题名相符':'topicTitle','AI · 本地推断':'topicLocal'}
        repeated=example=None
        for row in rows:
            assert None not in row and row['书目编号']
            n+=1
            if row.get('分类批次'):
                audit_counts['topicBatch']+=1
                assert row['本批分类说明'] and row['原采购主题'] and row['检索状态']
                if row['分类依据'] in levels:
                    audit_counts[levels[row['分类依据']]]+=1
                    assert row['本批建议主题'] in row['采购主题'].split('、')
                    assert bool(row['书目链接'])==(levels[row['分类依据']]!='topicLocal')
            if '其他待细分' in row['采购主题'].split('、'):
                audit_counts['unknownTopic']+=1
            if row['专题系列']:
                series+=1
                assert not row['书号'] and not row['总库存']
                matches+=bool(row['候选 ISBN（待核实）'])
                if '｜' in row['清单册数（非库存）']:
                    repeated=row['书名']
                elif row['候选 ISBN（待核实）'] and not example:
                    example=row['书名']
    assert n==counts[0] and series and matches
    if audit_counts['topicBatch']:
        for issue,count in audit_counts.items():
            page.select_option('#catalogIssue',issue)
            assert f'找到 {count:,} 条'==page.inner_text('#catCount')
        page.select_option('#catalogIssue','topicContent')
        page.locator('#catalogList [data-book]').first.click()
        assert page.locator('#dialogBody [data-topic-source]').get_attribute('href').startswith('https://')
        page.click('#editTopics')
        page.locator('#manualTopics input:not(:checked)').first.check()
        page.click('#saveTopics')
        assert '本机人工核对' in page.inner_text('#dialogBody')
        page.click('#editTopics')
        page.click('#autoTopics')
        assert 'AI · 书目内容佐证' in page.inner_text('#dialogBody')
        page.click('#close')
        page.select_option('#catalogIssue','')
        print('Topic audit',audit_counts)
    page.select_option('#catalogCollection','series')
    assert f'{series:,}' in page.inner_text('#catCount')
    assert page.is_visible('#seriesInfo')
    page.locator('#catalogList [data-book]').first.click()
    assert '专题清单' in page.inner_text('#dialogBody')
    assert not page.locator('#addHere').count()
    page.click('#editTopics')
    page.click('#cancelTopics')
    assert '图书详情' in page.inner_text('#dialogTitle')
    page.click('#close')
    assert example and repeated
    page.fill('#catalogSearch',example)
    page.wait_for_function("document.querySelector('#catCount').textContent==='找到 1 条'")
    page.locator('#catalogList [data-book]').first.click()
    page.locator('#dialogBody .reference-note [data-book]').click()
    assert 'ISBN' in page.inner_text('#dialogBody')
    page.click('#close')
    page.fill('#catalogSearch',repeated)
    page.wait_for_function("term=>document.querySelector('#catalogList tbody .booklink')?.textContent===term",arg=repeated)
    page.wait_for_function("document.querySelector('#catCount').textContent==='找到 1 条'")
    page.locator('#catalogList [data-book]').first.click()
    assert page.inner_text('#dialogBody').count('不计库存')==2
    page.click('#close')
    page.click('#resetCatalog')
    for name,total in zip(['ready','out','unknown','blocked','all'],totals[1:]+totals[:1]):
        page.click('[data-av='+name+']')
        assert total in page.inner_text('#catCount')
    page.click('#toTrace')
    page.wait_for_selector('#traceTable tbody')
    assert page.locator('#auditMerge .source-records code').count()==6
    print('Trace',page.inner_text('#traceTotal'))
    download(page,'#traceExport',out/'trace.csv')
    with (out/'trace.csv').open(encoding='utf-8-sig',newline='') as f:
        trace=csv.DictReader(f)
        seen=set()
        for row in trace:
            k=row['来源'],row['原表行号']
            assert k not in seen and row['书目编号']
            seen.add(k)
            if row['专题系列']:
                assert not row['原表库存'] and not row['匹配 ISBN']
    assert f'{len(seen):,}' in page.inner_text('#traceTotal')
    page.select_option('#traceSource','series')
    page.fill('#traceSearch','#3')
    page.wait_for_function("document.querySelectorAll('#traceTable tbody tr').length===1")
    page.click('#showSeries')
    page.set_viewport_size({'width':390,'height':844})
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    page.click('#catalog [data-import]')
    page.set_input_files('#catalogFile',dict(name='series.csv',mimeType='text/csv',buffer=(
        '序号,图书所属专题系列,书目,定价（元）,册数,出版社\n1,测试系列,测试用例,12.50,2,测试出版社').encode()))
    page.wait_for_selector('#importApply:enabled')
    page.click('#importApply')
    page.wait_for_function("document.getElementById('dialogTitle').textContent==='已追加到本机书库'")
    page.reload()
    page.wait_for_selector('#catalogList tbody')
    page.fill('#catalogSearch','测试用例')
    page.wait_for_function("document.querySelector('#catCount').textContent==='找到 1 条'")
    assert not errors,errors
    print('Verified CSV exports, mobile search, local import, review, persistence')


if __name__=='__main__':
    os.umask(0o077)
    parser=argparse.ArgumentParser()
    parser.add_argument('--exports',type=Path)
    args=parser.parse_args()
    if args.exports and args.exports.resolve().is_relative_to(ROOT):
        parser.error('Choose a directory outside the repo for private exports')
    code=getpass.getpass('访问码 ') if sys.stdin.isatty() else sys.stdin.readline().strip()
    with tempfile.TemporaryDirectory() as tmp,sync_playwright() as pw:
        destination=args.exports or Path(tmp)
        destination.mkdir(exist_ok=True,parents=True)
        browser=pw.chromium.launch(executable_path=shutil.which('chromium'),headless=True)
        try:
            check(browser.new_page(),code,destination)
        except Exception as exc:
            raise SystemExit(f'{type(exc).__name__} at line {exc.__traceback__.tb_next.tb_lineno} '+str(exc).replace(code,'[hidden]')) from None
        finally:
            browser.close()

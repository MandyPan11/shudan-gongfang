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


def check_workflow(page,out):
    def paste(text):
        page.click('#paste')
        page.fill('#requestText',text)
        page.wait_for_function("document.querySelector('#requestPreview .keepFields')!==null")
    def numbers():
        return [int(t.replace(',','')) for t in page.locator('#filterPath b').all_text_contents()]
    def lines(locator):
        return [x for x in locator.all_text_contents()]
    title=page.inner_text('#listcaption')
    original_budget=page.input_value('#budget')
    assert len(numbers())==6 and numbers()==sorted(numbers(),reverse=True)
    page.click('#logicLabel')
    assert page.is_visible('#logicBody') and '余额' in page.inner_text('#logicBody')
    page.locator('#resultList .booklink').first.click()
    assert '配书说明' in page.inner_text('#dialogBody')
    page.click('#close')
    paste('不要教辅，预算5000，2023年以后，家庭教育，每种2本')
    assert page.is_disabled('#applyRequest') and '排除' in page.inner_text('#requestPreview')
    assert '5,000.00' in page.inner_text('#requestPreview') and '2024' in page.inner_text('#requestPreview')
    page.click('#close')
    assert page.inner_text('#listcaption')==title and not page.is_disabled('#export')
    # Exercise the packaged classifier regardless of the browser's installed models.
    page.evaluate("""() => Object.defineProperty(window,'LanguageModel',{value:undefined,configurable:true}) && true""")
    page.click('#paste')
    page.click('#useExample')
    page.wait_for_selector('#suggestions',state='hidden')
    page.click('#askAI')
    page.wait_for_selector('#suggestions input')
    for key in ('family','psych'):
        page.check('#suggestions input[value='+key+']')
    page.wait_for_selector('#applyRequest:enabled')
    prediction=page.inner_text('#requestPreview')
    page.click('#fillOnly')
    assert page.is_disabled('#export') and page.inner_text('#listcaption')==title
    assert page.input_value('#budget')=='800'
    page.wait_for_selector('#logicBody')
    assert '尚未生成' in page.inner_text('#planState')
    page.click('#generate')
    assert page.is_enabled('#export') and page.inner_text('#listcaption')!=title
    assert page.locator('#logicBody .themeCounts').count()==1
    amounts=lines(page.locator('.metricvalue'))
    assert amounts[0].replace(' ','') in prediction
    any_count=numbers()[3]
    page.select_option('#planMode','all')
    page.wait_for_selector('#filterPath')
    page.click('#generate')
    assert numbers()[3]<any_count
    assert '∩' in page.inner_text('#listcaption')
    page.select_option('#planMode','any')
    page.fill('#budget','0.01')
    page.wait_for_function("document.getElementById('planPreview').innerText.includes('最低单价')")
    assert numbers()[-2:]==[0,0] and page.is_disabled('#export')
    page.fill('#budget','800')
    page.click('#generate')
    assert lines(page.locator('.metricvalue'))==amounts
    download(page,'#export',out/'from-form.xlsx')
    paste('家庭教育与亲子和心理健康与融合教育，任一主题，2023年起，预算800元，每种1册。')
    page.click('#applyRequest')
    download(page,'#export',out/'from-text.xlsx')
    def read_order(file):
        wb=load_workbook(file,read_only=True,data_only=True)
        data=list(wb.active.values)
        wb.close()
        assert data[-1][7]==round(sum(x[5]*x[6] for x in data[6:-1]),2)<=800
        return [(x[2],x[6],x[5]) for x in data[6:-1]]
    assert read_order(out/'from-form.xlsx')==read_order(out/'from-text.xlsx')
    page.locator('#moreopts summary').click()
    page.fill('#maxYear','2024')
    page.click('[data-y=""]')
    assert not page.input_value('#maxYear') and not page.input_value('#minYear')
    page.set_viewport_size({'width':390,'height':844})
    paste('预算50元，心理健康')
    assert page.evaluate("document.querySelector('dialog').scrollWidth<=document.querySelector('dialog').clientWidth")
    page.click('#close')
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    page.set_viewport_size({'width':1280,'height':850})
    page.click('#paste')
    page.fill('#requestText','小班科普绘本，预算500元')
    page.wait_for_selector('#toPictures')
    assert page.is_disabled('#applyRequest')
    page.click('#close')
    # Simulate an available browser API returning extra keys and an invented category.
    page.evaluate("""() => {
      Object.defineProperty(window,'LanguageModel',{configurable:true,value:{
        availability:async()=> 'available',
        create:async()=>({
          prompt:async()=>JSON.stringify([{key:'unlisted',clue:'情绪'}, {key:'family',clue:'无此原文'},
            {key:'psych',clue:'情绪',budget:1,cap:200}]),
          destroy(){}
        })
      }});
    }""")
    paste('情绪，预算700元')
    page.click('#askAI')
    page.wait_for_selector('#suggestions input')
    assert page.locator('#suggestions input').count()==1 and '浏览器本机' in page.inner_text('#suggestions')
    page.check('#suggestions input[value=psych]')
    assert '700.00' in page.inner_text('#requestPreview')
    page.click('#close')
    page.evaluate("delete window.LanguageModel")
    paste(f'幼儿园教师发展，预算{original_budget}元，2023年起，每种1册')
    page.click('#applyRequest')
    assert page.inner_text('#listcaption')==title
    print('Verified request review, device suggestions, draft preview, topic modes and equal spreadsheet orders')


def check(page,secret,out,recommendations=None,pages=False):
    errors=[]
    page.on('pageerror',lambda e: errors.append(e.name))
    if pages:
        source=(ROOT/'docs/workshop.html').read_text()
        html=source.split('{% raw %}',1)[1].rsplit('{% endraw %}',1)[0]
        def serve_pages(route):
            if route.request.url!=ORIGIN or route.request.method!='GET':
                errors.append('Unexpected network request')
                return route.abort()
            route.fulfill(body=html,content_type='text/html;charset=utf-8')
        page.route('**/*',serve_pages)
        page.goto(ORIGIN+'#planner&k=retired')
        page.wait_for_selector('#pin')
        assert page.url==ORIGIN+'#planner'
        assert page.locator('input').count()==1
        assert page.get_attribute('#pin','inputmode')=='numeric'
        page.fill('#pin',('0' if secret[0]!='0' else '1')+secret[1:])
    else:
        page.route('**/*',serve)
        page.goto(ORIGIN)
        page.fill('#access','A'*22)
    page.click('#enter')
    page.wait_for_function("document.querySelector('#feedback').textContent.includes('不匹配')")
    assert not page.locator('#catalogData').count()
    def unlock():
        page.fill('#pin' if pages else '#access',secret)
        page.click('#enter')
        page.wait_for_selector('#plannerOverview strong',state='attached',timeout=45000)
        if pages:assert '&' not in page.url and secret not in page.url
    def reload():
        page.reload()
        if pages:unlock()
    unlock()
    if pages:
        page.wait_for_function("document.getElementById('dbState').textContent.includes('家庭书库已就绪')")
        assert page.locator('#importHistory li').count()==len(BATCHES)
    else:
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
    check_workflow(page,out)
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
        n=series=matches=picture_count=held=0
        selectable={}
        picture_codes=set()
        audit_counts=dict.fromkeys(['topicBatch','topicContent','topicTitle','topicLocal','unknownTopic'],0)
        levels={'AI · 书目内容佐证':'topicContent','AI · ISBN 题名相符':'topicTitle','AI · 本地推断':'topicLocal'}
        repeated=example=None
        for row in rows:
            assert None not in row and row['书目编号']
            n+=1
            if row.get('绘本行号'):
                picture_count+=1
                assert row['生成入口']=='幼儿园绘本'
                if row['书号']:
                    picture_codes.add(row['书号'])
                if row['绘本核对']:
                    held+=1
                    assert row['参考书单可选']=='否'
                if row['参考书单可选']=='是':
                    assert row['书号'] and row['书号'] not in selectable
                    selectable[row['书号']]=row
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
    if picture_count:
        assert not picture_codes.intersection(row[2] for row in sheet[6:-1])
        assert len(selectable)+held==picture_count
        page.click('[data-page=pictures]')
        page.wait_for_selector('#pictureRoom')
        assert page.input_value('#scope')=='reference' and not page.is_visible('#planPicker')
        assert f'{len(selectable):,}' in page.inner_text('#listcaption')
        page.select_option('#pictureRoom','小班')
        page.select_option('#pictureTheme','科普')
        page.select_option('#pictureBinding','精装')
        page.fill('#budget','1000')
        assert page.is_disabled('#export')
        page.click('#generate')
        label=page.inner_text('#listcaption')
        download(page,'#export',out/'pictures.xlsx')
        workbook=load_workbook(out/'pictures.xlsx',read_only=True,data_only=True)
        assert workbook.active.title=='幼儿园绘本参考书单'
        pictures=list(workbook.active.values)
        workbook.close()
        chosen=pictures[6:-1]
        assert chosen and len(chosen)==len({r[2] for r in chosen})
        assert pictures[-1][7]==round(sum(r[5]*r[6] for r in chosen),2)<=1000
        for r in chosen:
            b=selectable[r[2]]
            assert r[0] and '小班' in b['绘本班级'] and '科普' in b['绘本主题'].split('、')
            if '计价单位' in b:
                assert r[23]==b['计价单位']
                if r[23]=='套':assert r[24]==int(b['每套册数']) and r[25]==b['核价链接']
            assert r[6]==1 and r[5]==float(b['定价']) and '精装' in r[21] and r[22]==b['绘本行号']
        page.click('[data-page=planner]')
        page.wait_for_selector('#planPicker')
        assert page.input_value('#scope')=='stock' and page.input_value('#budget')==str(sheet[1][1])
        page.fill('#budget','1200')
        page.click('[data-page=pictures]')
        page.wait_for_selector('#pictureRoom')
        assert page.inner_text('#listcaption')==label and page.input_value('#budget')=='1000'
        page.click('[data-page=planner]')
        page.wait_for_selector('#planPicker')
        assert page.input_value('#budget')=='1200' and page.is_disabled('#export')
        page.click('[data-page=pictures]')
        page.wait_for_selector('#pictureRoom')
        reload()
        page.wait_for_selector('#pictureRoom')
        assert page.inner_text('#listcaption')==label
        page.set_viewport_size({'width':390,'height':844})
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        page.set_viewport_size({'width':1280,'height':850})
        if page.locator('#verifiedSets').count():
            page.click('#verifiedSets')
            page.wait_for_selector('#catalogList tbody')
            set_entries=[b for b in selectable.values() if b.get('计价单位')=='套']
            assert set_entries and f'找到 {len(set_entries):,} 条'==page.inner_text('#catCount')
            page.locator('#catalogList [data-book]').first.click()
            assert '已核整套' in page.inner_text('#dialogBody')
            assert page.locator('#dialogBody a[href^="https://item.xhsd.com/items/"]').count()
            page.click('#close')
            page.click('[data-page=pictures]')
            page.wait_for_selector('#pictureRoom')
        page.click('#whyCount')
        page.wait_for_selector('#catalogList tbody')
        assert f'找到 {held:,} 条'==page.inner_text('#catCount')
        page.locator('#catalogList [data-book]').first.click()
        assert '幼儿园绘本原表' in page.inner_text('#dialogBody') and not page.locator('#addHere').count()
        page.click('#close')
        page.select_option('#catalogIssue','')
        assert f'找到 {picture_count:,} 条'==page.inner_text('#catCount')
        page.click('#resetCatalog')
        if recommendations:
            page.click('#catalog [data-import]')
            page.set_input_files('#catalogFile',recommendations)
            page.wait_for_function("document.getElementById('importPreview').textContent.includes('已合并的出版社汇总表')")
            assert page.is_disabled('#importApply')
            page.click('#close')
        print('Picture records, selectable, held, export lines',picture_count,len(selectable),held,len(chosen))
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
    assert page.locator('#auditMerge .source-records code').count()==(8 if picture_count else 6)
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
    reload()
    page.wait_for_selector('#catalogList tbody')
    page.fill('#catalogSearch','测试用例')
    page.wait_for_function("document.querySelector('#catCount').textContent==='找到 1 条'")
    assert not errors,errors
    print('Verified CSV exports, mobile search, local import, review, persistence')


if __name__=='__main__':
    os.umask(0o077)
    parser=argparse.ArgumentParser()
    parser.add_argument('--recommendations',type=Path)
    parser.add_argument('--exports',type=Path)
    parser.add_argument('--pages',action='store_true',help='Use the static GitHub Pages build and a PIN on stdin')
    args=parser.parse_args()
    if args.exports and args.exports.resolve().is_relative_to(ROOT):
        parser.error('Choose a directory outside the repo for private exports')
    code=getpass.getpass('邀请码 ' if args.pages else '访问码 ') if sys.stdin.isatty() else sys.stdin.readline().strip()
    with tempfile.TemporaryDirectory() as tmp,sync_playwright() as pw:
        destination=args.exports or Path(tmp)
        destination.mkdir(exist_ok=True,parents=True)
        browser=pw.chromium.launch(executable_path=shutil.which('chromium'),headless=True)
        try:
            check(browser.new_page(),code,destination,args.recommendations,args.pages)
        except Exception as exc:
            raise SystemExit(f'{type(exc).__name__} at line {exc.__traceback__.tb_next.tb_lineno} '+str(exc).replace(code,'[hidden]')) from None
        finally:
            browser.close()

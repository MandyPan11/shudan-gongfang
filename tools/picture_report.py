"""Generate the private row-by-row picture book review from the unpacked release."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re

import xlsxwriter

LABELS = {
    'single': '已核单册', 'set': '已核整套', 'price': '价格待核',
    'edition': '版本待核', 'candidate': '仅有线索', 'missing': '缺少依据'
}
SOURCES = {
    '新华书店': 'https://item.xhsd.com/items/{}',
    '豆瓣读书': 'https://book.douban.com/subject/{}/',
    'Google 图书': 'https://books.google.com/books?vid=ISBN{}',
    '香港大书城': 'https://search.megbook.com.hk/mall/detail.jsp?proID={}',
    'Open Library': 'https://openlibrary.org/works/{}',
}


def url(name, ref):
    if name in SOURCES and re.fullmatch(r'[0-9]+|OL[0-9]+W', str(ref)):
        return SOURCES[name].format(ref)
    return ''


def evidence(a):
    old = a['original']
    accepted = a['status'] in ('single', 'set')
    def money(key):
        return a[key] / 100 if a.get(key) else ''
    action = ('保留待核' if not accepted else '合并同书号' if a.get('merge')
              else '补入书号' if not old['书号'] else '采用核价')
    return [
        old['书名'], LABELS[a['status']], action,
        money('price') if accepted else '', ('套' if a['volumes'] > 1 else '册') if accepted else '',
        a.get('volumes') if accepted and a['volumes'] > 1 else '', a['note'],
        old['书号'], old['绘本目录定价'], old['出版社'], old['绘本装帧'], old['作者'],
        a.get('site'), a.get('isbn'), a.get('title'), money('price'), a.get('publisher'),
        a.get('binding'), a.get('date'), a.get('edition'), a.get('print'), a.get('printed'),
        a.get('author'), money('altprice'), money('dbprice'), old['绘本核对'], a['rows']
    ]


def generate(folder, output):
    audit = json.loads((folder / 'catalog.json').read_text())['pictureAudit']
    items = list(audit['records'].values())
    done = [a for a in items if a['status'] in ('set', 'single')]
    pending = [a for a in items if a['status'] not in ('set', 'single')]
    counts = Counter(a['status'] for a in items)
    merged = sum(bool(a.get('merge')) for a in done)
    book = xlsxwriter.Workbook(output, {'strings_to_formulas': False, 'strings_to_urls': False})
    navy, teal, amber, text = '#143357', '#126653', '#8D500B', '#213B58'
    def style(**params):
        return book.add_format(dict(font_name='Microsoft YaHei', font_size=10, valign='vcenter',
                                    font_color=text) | params)
    title = style(bold=True, bg_color=navy, font_color='white', font_size=17, indent=1)
    head = style(bold=True, bg_color=navy, font_color='white', indent=1)
    band = style(bold=True, bg_color=teal, font_color='white', indent=1)
    num = style(bg_color='#ECF6F3', font_color=teal, bold=True, font_size=13, align='center', num_format='#,##0')
    note = style(text_wrap=True, indent=1)
    link = style(font_color='#1165A3', bold=True, underline=True, indent=1)
    ws = book.add_worksheet('核对概览')
    ws.set_tab_color(navy)
    ws.hide_gridlines(2)
    ws.set_column(0, 0, 24)
    ws.set_column(1, 1, 15)
    ws.set_column(2, 2, 84)
    ws.set_row(0, 46)
    ws.merge_range('A1:C1', '书单工坊    /    幼儿园绘本版本与定价核对', title)
    ws.set_row(1, 33)
    ws.merge_range('A2:C2', '核对日期  '+audit['version']+'    ·    金额单位为人民币元    ·    点击下方蓝色标题查看明细', note)
    def row(ix, label, value, message, dest=None):
        ws.set_row(ix, 39)
        if dest:
            ws.write_url(ix, 0, "internal:'"+dest+"'!A1", link, label)
        else:
            ws.write(ix, 0, label, note)
        ws.write_number(ix, 1, value, num)
        ws.write(ix, 2, message, note)
    ws.merge_range('A3:C3', '01    复核结果    /    按上一次书库中的待核记录统计', band)
    row(3, '全部记录', len(items), '有有效书号的记录按 ISBN 检索，其余按题名查找。原始行号保留在明细末列。', '全部记录')
    row(4, '已核价', len(done), f"其中单册 {counts['single']:,} 条，整套 {counts['set']:,} 条。按书店原价核对，未使用促销价。", '已核价')
    row(5, '合并同书号', merged, f'已计入核价结果。合并重复来源后，参考书单新增 {len(done)-merged:,} 种可选绘本。')
    row(6, '仍待核对', len(pending), '候选书号与标价仅供复核。保留原始记录，暂停自动选用。', '仍待核对')
    ws.merge_range('A8:C8', '02    核对优先顺序    /    可在「仍待核对」中按状态筛选', band)
    for n, (code, why) in enumerate([
            ('price', '对照实物封底定价、版权页印次及供应方报价，区分单册和套价。'),
            ('edition', '核对辑次、装帧、作者、分册数及出版方，排除同名书与不同版本。'),
            ('candidate', '检索线索不足以同时确认版本和定价。请补充对应版本的书号或出版社记录。'),
            ('missing', '未找到充分书目信息。可补拍版权页和背封底条码，整套书请附外包装。')], 8):
        row(n, LABELS[code], counts[code], why)
    ws.merge_range('A13:C13', '03    如何查看依据', band)
    for n, line in enumerate([
            '点明细里的蓝色来源名查看书目。第四列为采用价，检索定价只表示网站当时列出的价格。空白表示未取得可靠值。',
            '中文语义模型辅助比较书名和系列。核价还需书号、出版方和价格等特征相符。网站版次与印次仅指所列商品，无法据此确定手中实物的印次。',
            '每套以整套定价计入预算。书库不累加重复库存。参考书单可选未必有现货，下单前仍需确认供货。'], 13):
        ws.set_row(n, 35)
        ws.merge_range(n, 0, n, 2, line, note)
    headers = ['原书名','核对状态','处理结果','采用价（元）','单位','每套册数','判断依据','原 ISBN','原目录价（元）',
               '原出版社','原装帧','原署名','检索来源 ↗','检索 ISBN','检索题名','检索定价（元）','检索出版方',
               '检索装帧','出版日期','版次','印次','印刷日期','检索署名','书店另一标价 ↗','豆瓣定价 ↗','原待核原因','绘本原表行号']
    widths = [40,15,15,17,9,13,46,20,22,26,16,24,19,20,44,18,28,14,16,10,10,16,26,20,17,38,39]
    styles = {}
    for name, rows, color in [('全部记录',items,navy),('已核价',done,teal),('仍待核对',pending,amber)]:
        sheet = book.add_worksheet(name)
        sheet.set_tab_color(color)
        sheet.freeze_panes(1,2)
        sheet.hide_gridlines(2)
        sheet.set_zoom(85)
        sheet.set_row(0,32)
        for col, (label, width) in enumerate(zip(headers, widths)):
            sheet.set_column(col, col, width)
            sheet.write(0, col, label, head)
        for n, a in enumerate(rows,1):
            sheet.set_row(n, 44)
            values = evidence(a)
            assert len(values) == len(headers)
            urls = {12:url(a.get('site'),a.get('ref')),23:url('新华书店',a.get('altref')),24:url('豆瓣读书',a.get('dbref'))}
            for col, value in enumerate(values):
                if value is None or value=='':continue
                is_link = bool(urls.get(col))
                key = n%2,col,is_link,a['status']
                if key not in styles:
                    attrs = dict(bg_color='#F1F6FB' if n%2 else '#FFFFFF', text_wrap=True)
                    if col in (3,15,23,24):attrs.update(num_format='0.00',align='right')
                    if col==1:attrs.update(font_color=teal if a['status'] in ('single','set') else amber,bold=True)
                    if is_link:attrs.update(underline=True, font_color='#1165A3')
                    styles[key]=style(**attrs)
                if is_link:
                    sheet.write_url(n,col,urls[col],styles[key],str(value))
                    if isinstance(value,(float,int)):sheet.write_number(n,col,value,styles[key])
                else:
                    sheet.write(n,col,value,styles[key])
        sheet.autofilter(0,0,len(rows),len(headers)-1)
    book.close()


if __name__ == '__main__':
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.output.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        parser.error('Keep the review outside the repository')
    generate(args.folder,args.output)

"""Create the private topic review workbook from the unfiltered browser catalog CSV."""
import argparse
from collections import Counter
import csv
import os
from pathlib import Path
import re

import xlsxwriter


def build(csv_file, target):
    with csv_file.open(encoding='utf-8-sig', newline='') as source:
        rows = [row for row in csv.DictReader(source) if row.get('分类批次')]
    if not rows or len(rows) != len({row['书目编号'] for row in rows}):
        raise ValueError('Expected an unfiltered catalog export with a unique topic batch')
    pending = [r for r in rows if '其他待细分' in r['采购主题'].split('、')]
    assigned = [r for r in rows if '其他待细分' not in r['采购主题'].split('、')]
    basis = Counter(row['分类依据'] for row in assigned)
    topics = Counter(row['本批建议主题'] for row in rows)
    ready = [r for r in rows if r['库存状态']=='现货可配']
    remaining = sum(r['库存状态']=='现货可配' for r in pending)
    matched = sum(bool(r['书目链接']) for r in rows)
    valid = sum(r['ISBN 校验位']=='通过' for r in rows)

    workbook = xlsxwriter.Workbook(target, {'constant_memory':True, 'strings_to_urls':False,
                                            'strings_to_formulas':False})
    workbook.set_properties({'title':'书单工坊 · 采购主题复核', 'author':'书单工坊'})
    navy, teal, rust = '#15304B', '#006D64', '#9B5008'
    def style(color=navy, background='#FFFFFF', **options):
        return workbook.add_format(dict(font_name='Microsoft YaHei', font_size=10,
            font_color=color, bg_color=background, valign='vcenter', indent=1, **options))
    h1 = style('white', navy, bold=True)
    h2 = style('white', teal, bold=True)
    body = [style(background=bg,text_wrap=True) for bg in ('#FFFFFF','#EFF4F7')]
    link = style('#145F9F','#ECF4FA',underline=True,bold=True)
    count = style(teal,'#E9F6F2',num_format='#,##0',bold=True,align='center')
    alert = style(rust,'#FFF0D7',bold=True,text_wrap=True)
    intro = workbook.add_worksheet('本批概览')
    intro.hide_gridlines(2)
    intro.set_tab_color(teal)
    intro.set_zoom(90)
    for col,width in enumerate([27,15,86]):
        intro.set_column(col,col,width)
    def banner(i,title,fmt=h2):
        intro.set_row(i,29)
        intro.merge_range(i,0,i,2,title,fmt)
    def item(i,title,n,desc,to=None):
        intro.set_row(i,34)
        if to:
            intro.write_url(i,0,"internal:'"+to+"'!A1",link,title)
        else:
            intro.write(i,0,title,body[1])
        intro.write_number(i,1,n,count)
        intro.write(i,2,desc,body[0])
    banner(0,'书单工坊    /    采购主题复核                                 内部使用    ·    蓝色链接可打开明细与参考书目',h1)
    banner(1,'01    本批处理结果    /    '+', '.join(sorted({r['分类批次'] for r in rows})))
    item(2,'本批全部',len(rows),'按书目编号保留原采购主题、更新结果、分类说明和检索依据。','本批全部')
    item(3,'已有具体主题',len(assigned),'本批已分配具体采购主题的书目。所有建议均可在图书详情中手动调整。')
    item(4,'仍待细分',len(pending),f'其中 {remaining:,} 条为现货可配。请优先核对书名、版权页、版本或目录。','仍待细分')
    item(5,'现货可配',len(ready),f'现货中已有 {len(ready)-remaining:,} 条获得具体主题。此更新不调整价格和库存。','现货可配')
    banner(6,'02    书号与题名核对    /    含待细分记录')
    item(7,'ISBN 校验位通过',valid,'检索使用通过校验的书号。其他记录不发送到书目网站。')
    item(8,'书目匹配',matched,'书号和题名相符，含规范化或拼音题名。打开明细表的「书目网站」可查看原始出处。')
    item(9,'缺少可靠匹配',len(rows)-matched,'包含书号缺失、未通过校验、疑似共用、未收录及题名未能核实等情况。')
    banner(10,'03    已分配具体主题的分类依据    /    各类互斥，按当前导出时的状态统计')
    why = {'AI · 书目内容佐证':'参考匹配书目的内容简介或馆藏主题，结合原书名判断。在线来源提供线索，采购主题由系统建议。',
           'AI · ISBN 题名相符':'引用来源用于核对题名。分类主要来自题名、系列和同类书目，内容仍可复核。',
           'AI · 本地推断':'缺少可靠线上匹配，按原题名、系列或相近书目的语义推断。建议采购前复核。',
           '本机人工核对':'本机手动调整优先，原系统建议仍可查看。'}
    i=11
    for label,explanation in why.items():
        if basis[label]:
            item(i,label,basis[label],explanation)
            i+=1
    banner(i,'04    本批系统建议主题分布    /    每条仅列一项主建议')
    for i,(name,n) in enumerate(topics.most_common(),i+1):
        item(i,name,n,f'占本批 {n/len(rows):.1%}')
    intro.freeze_panes(2,0)
    columns = [('书名',42),('书号',19),('库存状态',17),('采购主题',32),('分类依据',24),('分类说明',54),
               ('书目网站',21),('检索题名',41),('检索状态',28),('ISBN 校验位',17),('出版社',24),
               ('原采购主题',28),('本批建议主题',26),('书目编号',26),('库存原表行号',19),('分类批次',18),('书目链接',53)]
    def table(name,records,color):
        sheet = workbook.add_worksheet(name)
        sheet.hide_gridlines(2)
        sheet.set_tab_color(color)
        sheet.set_zoom(85)
        sheet.freeze_panes(1,2)
        sheet.set_row(0,29)
        for j,(field,width) in enumerate(columns):
            sheet.set_column(j,j,width)
            sheet.write(0,j,field,h1)
        for n,row in enumerate(sorted(records,key=lambda r:r['库存状态']!='现货可配'),1):
            sheet.set_row(n,48)
            for j,(field,_) in enumerate(columns):
                text = row[field]
                if field=='书目网站' and text:
                    url = row['书目链接']
                    if not re.fullmatch(r'https://(?:books\.google\.com/books\?vid=ISBN\d{13}|book\.douban\.com/subject/\d+/?|openlibrary\.org/works/OL\d+W)',url):
                        raise ValueError('Unrecognized source URL')
                    sheet.write_url(n,j,url,link,text)
                else:
                    sheet.write_string(n,j,text,alert if field=='采购主题' and '其他待细分' in text else body[n%2])
        sheet.autofilter(0,0,max(1,len(records)),len(columns)-1)
    table('本批全部',rows,teal)
    table('仍待细分',pending,rust)
    table('现货可配',ready,navy)
    workbook.close()

if __name__=='__main__':
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv_file',type=Path)
    parser.add_argument('target',type=Path)
    args=parser.parse_args()
    if args.target.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        parser.error('Keep the report outside the public repository')
    build(args.csv_file,args.target)

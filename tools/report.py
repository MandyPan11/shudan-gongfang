"""Turn the two unfiltered application CSV exports into a private review workbook."""
import argparse
from collections import Counter
import csv
import os
from pathlib import Path
import xlsxwriter


def records(path):
    with path.open(encoding='utf-8-sig',newline='') as stream:
        yield from csv.DictReader(stream)


def generate(folder,target):
    catalog,trace=folder/'catalog.csv',folder/'trace.csv'
    inventory=Counter()
    numbers=Counter()
    lookup={}
    for row in records(catalog):
        inventory[row['库存状态']]+=1
        numbers['series']+=bool(row['专题系列'])
        numbers['suggestions']+=bool(row['候选 ISBN（待核实）'])
        numbers['conflicts']+=unresolved(row)
        numbers['valid']+=row['ISBN 校验位']=='通过'
        numbers['years']+=bool(row['出版年'])
        numbers['authors']+=bool(row['作者'])
        if row['ISBN 校验位']=='通过':
            lookup[row['书号']]=row
    sources=Counter(row['来源'] for row in records(trace))
    book=xlsxwriter.Workbook(target,{'constant_memory':True,'strings_to_formulas':False,
                                      'strings_to_urls':False})
    book.set_properties({'title':'书单工坊 · 书目核对表'})
    def fmt(**opts):
        return book.add_format(dict(font_name='Microsoft YaHei',font_size=10,valign='vcenter',**opts))
    navy,teal,amber='#183254','#146F6A','#985306'
    title=fmt(bold=True,font_color='white',bg_color=navy,indent=1)
    group=fmt(bold=True,font_color='white',bg_color=teal,indent=1)
    head=fmt(bold=True,font_color='white',bg_color=navy,indent=1)
    value=fmt(bold=True,font_color=teal,bg_color='#E6F3F3',num_format='#,##0',align='center')
    note=fmt(font_color=navy,indent=1,text_wrap=True,bottom=1,bottom_color='#DDE6F1')
    label=fmt(font_color=navy,bold=True,bg_color='#F1F5FA',indent=1)
    link=fmt(font_color='#15529C',bold=True,underline=True,bg_color='#F1F5FA',indent=1)
    cells={}
    for odd,bg in enumerate(['#FFFFFF','#F1F5FA']):
        for name,pattern in [('text','General'),('price','#,##0.00'),('stock','#,##0'),('code','@')]:
            cells[odd,name]=fmt(font_color=navy,bg_color=bg,num_format=pattern)
    statuses={k:fmt(font_color=fg,bg_color=bg,bold=True,align='center') for k,fg,bg in [
        ('现货可配',teal,'#E0F3EC'),('有库存待核验',amber,'#FFF0D9'),
        ('库存未知',amber,'#FFF7E9'),('零库存','#506078','#E9EDF4')]}
    summary=book.add_worksheet('概览')
    summary.hide_gridlines(2)
    summary.set_column(0,0,22)
    summary.set_column(1,1,15)
    summary.set_column(2,2,83)
    summary.set_zoom(90)
    summary.freeze_panes(2,0)
    summary.set_tab_color(teal)
    def band(n,text,style=group):
        summary.set_row(n,27)
        summary.merge_range(n,0,n,2,text,style)
    def item(n,name,count,desc,dest=None):
        summary.set_row(n,33)
        if dest:
            summary.write_url(n,0,"internal:'"+dest+"'!A1",link,name)
        else:
            summary.write(n,0,name,label)
        summary.write(n,1,count,value)
        summary.write(n,2,desc,note)
    band(0,'书单工坊    /    书目核对表                                     内部使用    ·    点击蓝色名称跳转',title)
    band(1,'01    数据来源与覆盖范围')
    item(2,'原表对照',sum(sources.values()),'保留逐行来源和对应书目编号，包含同一书号的多条原始记录。请勿直接累加库存。','原表对照')
    item(3,'全部书目',sum(inventory.values()),'同一有效 ISBN 合并。缺号、错号和专题清单保留待核，书目条数不代表去重后的作品数。','全部书目')
    item(4,'有效 ISBN',numbers['valid'],'书号校验位通过。部分 ISBN 可能被不同分册共用，仍须核对版本。')
    item(5,'有署名',numbers['authors'],'优先采用书目资料和表内署名。其他编者、译者线索可在全部书目中查阅。')
    item(6,'有出版年份',numbers['years'],'表内日期或已有书目依据。书名中的年份不用于推算出版年。')
    band(7,'02    库存状态    /    以下四项合计为全部书目条数')
    item(8,'现货可配',inventory['现货可配'],'正库存、有效书号与价格、无阻断问题。请在下单前确认最新库存。')
    item(9,'零库存',inventory['零库存'],'库存表明确记录为零。保留在全部书目中。')
    item(10,'库存未知',inventory['库存未知'],'无库存数据。专题清单里的册数是清单数量。')
    item(11,'有库存待核验',inventory['有库存待核验'],'核对价格、书号、书名、出版社或分册后再采购。','有库存待核验')
    band(12,'03    需要人工判断的资料    /    以下记录已包含在全部书目中')
    item(13,'专题核对',numbers['series'],f"共有 {numbers['suggestions']:,} 条书目能按书名、出版社和定价找到唯一候选版本。候选书号仅供核对。",'专题核对')
    item(14,'年份待核验',numbers['conflicts'],'来源年份不同且没有可优先采用的依据。按出版年筛选时排除。','年份待核验')
    band(15,'04    各原表中的明细行    /    不含表头、章节标题、汇总行及空行')
    for i,(source,count) in enumerate(sources.items(),16):
        item(i,source,count,'在「原表对照」按来源筛选，可查看行号和原始字段。','原表对照')

    def table(name,rows,columns,freeze=2,tab=navy):
        sheet=book.add_worksheet(name)
        sheet.hide_gridlines(2)
        sheet.set_tab_color(tab)
        sheet.freeze_panes(1,freeze)
        sheet.set_zoom(85)
        sheet.set_row(0,28)
        for j,col in enumerate(columns):
            width=55 if any(s in col for s in ['书名','依据','简介','事项','来源明细','说明','附文']) else max(17,2*len(col)+6)
            if col in ['出版社','作者','采购主题','专题系列','原表署名','书目来源','原表出版社','候选出版社']:width=30
            sheet.set_column(j,j,width)
            sheet.write(0,j,col,head)
        n=0
        for n,row in enumerate(rows,1):
            sheet.set_row(n,20)
            for j,col in enumerate(columns):
                v=row.get(col,'')
                if v in (None,''):continue
                if col in ('原表定价','定价','候选定价'):
                    v,kind=float(v),'price'
                elif col in ('总库存','原表行号','原表库存','原库存行数'):
                    v,kind=int(v),'stock'
                elif col in ('原表书号','书号','候选 ISBN（待核实）','匹配 ISBN'):
                    kind='code'
                else:
                    kind='text'
                sheet.write(n,j,v,statuses.get(v,cells[n%2,kind]))
        sheet.autofilter(0,0,max(1,n),len(columns)-1)
    columns=['书名','书号','库存状态','定价','总库存','作者','出版年','出版社','采购主题','学科','学段','书目来源','需核对事项']
    columns.extend(k for k in next(records(catalog)) if k not in columns)
    table('全部书目',records(catalog),columns)
    table('原表对照',records(trace),list(next(records(trace))),3)
    table('有库存待核验',(r for r in records(catalog) if r['库存状态']=='有库存待核验'),
          ['书名','书号','需核对事项','出版社','定价','总库存','库存原表行号','来源明细'],tab=amber)
    def candidates():
        for r in records(catalog):
            if r['专题系列']:
                candidate=lookup.get(r['候选 ISBN（待核实）'],{})
                yield dict(r,候选书名=candidate.get('书名'),候选出版社=candidate.get('出版社'),
                           候选定价=candidate.get('定价'))
    table('专题核对',candidates(),['书名','专题系列','出版社','定价','专题清单行号','清单册数（非库存）',
                                 '候选 ISBN（待核实）','候选书名','候选出版社','候选定价'],1,amber)
    table('年份待核验',(r for r in records(catalog) if unresolved(r)),
          ['书名','书号','目录原出版日期','需核对事项','出版社','库存状态','市场目录行号'],tab=amber)
    book.close()


def unresolved(r):
    return '出版年记录不一致' in r['需核对事项'] and not r['出版年']


if __name__=='__main__':
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('target',type=Path)
    args=parser.parse_args()
    if args.target.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        parser.error('Keep the report outside the public repository')
    generate(args.folder,args.target)

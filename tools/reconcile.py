"""Check the inventory and supplement an unlocked release from the six source files."""
import argparse
import csv
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re
import unicodedata


def normal(s):
    return unicodedata.normalize('NFKC', str(s)).strip().replace('\r\n','\n').replace('\r','\n')


def verify_inventory(data, rows):
    lines = sorted(line for item in data['items'] for line in item[9])
    if rows[0]!=['书名','书号','定价','总库存','出版社'] or len(rows)!=len(lines)+2:
        raise ValueError('Inventory headers or row count changed')
    if rows[-1][:2] != ['',''] or rows[-1][4] or not all(rows[-1][2:4]):
        raise ValueError('Missing summary line')
    for i, (n,title,isbn,price,stock,pub) in enumerate(lines,2):
        t,code,p,q,publisher = rows[i-1]
        if (i!=n or [normal(v) for v in [title,isbn,data['publishers'][pub]]] !=
                    [normal(v) for v in [t,code,publisher]] or
                Decimal(p)*100!=price or Decimal(q)!=stock):
            raise ValueError(f'Existing inventory differs on row {i}. Reconcile before updating.')
    return len(lines)


def reconcile(data, paths):
    sheets=data['companySheets']
    inputs={}
    for path in paths:
        with path.open(encoding='utf-8-sig',newline='') as f:
            rows=list(csv.reader(f,strict=True))
        role=next((k for prefix,k in [('导出数据','inventory'),('自己出版','own'),
                    ('一般图书市场细分目录','market'),('Sheet1-','series'),
                    ('Sheet2-','empty2'),('Sheet3-','empty3')] if path.name.startswith(prefix)),None)
        if role is None or role in inputs:
            raise ValueError('Unknown or duplicate input '+path.name)
        inputs[role]={'name':path.name,'sha256':sha256(path.read_bytes()).hexdigest()}
        if role=='inventory':
            count=verify_inventory(data,rows)
        elif role.startswith('empty'):
            if any(cell.strip() for row in rows for cell in row):
                raise ValueError(f'{role} now contains data. Review its schema.')
            count=0
        else:
            if role=='series':
                if [re.sub(r'\s','',normal(x)) for x in rows[1]] != ['序号','图书所属专题系列','书目','定价(元)','册数','出版社']:
                    raise ValueError('Unexpected series header')
                count=sum(1 for row in rows if row and row[0].strip().isdigit())
                if not count:
                    raise ValueError('Empty series list')
            else:
                count=len(rows)-(2 if role=='market' else 1)
            # This operation can replay exact sources or append rows. Never truncate an old sheet.
            old=sheets.get(role,{}).get('rows',[])
            canon=lambda values: [[normal(v) for v in row] for row in values]
            if canon(old)!=canon(rows[:len(old)]):
                raise ValueError(f'{role} differs from the saved rows. Use the import preview to review changes.')
            sheets[role]={'name':path.name,'rows':rows,'catalogYear':2026}
        inputs[role]['details']=count
    if len(inputs)!=6:
        raise ValueError('Expected the inventory, market, own and Sheet1/2/3 files')
    data['sourceFiles']=dict(sorted(inputs.items()))
    return {k:v['details'] for k,v in data['sourceFiles'].items()}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('csv',type=Path,nargs=6)
    args=parser.parse_args()
    file=args.folder/'catalog.json'
    data=json.loads(file.read_text())
    print(reconcile(data,args.csv))
    file.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c'))

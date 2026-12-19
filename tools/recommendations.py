"""Reconcile the final publisher workbook with the private release and retain its source rows."""
import argparse
from datetime import date, datetime
from decimal import Decimal
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import unicodedata

from openpyxl import load_workbook


def text(v):
    if isinstance(v, datetime):
        v = v.date()
    if isinstance(v, date):
        return v.isoformat()
    return '' if v is None else str(v).strip()


def compact(value):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', text(value)))


def year(value):
    v = text(value)
    match = re.match(r'^((?:19|20)\d\d)(?:[./年-]|$)', v)
    if match:
        return int(match[1])
    if re.fullmatch(r'\d{1,2}/\d{1,2}/\d\d', v):
        return datetime.strptime(v, '%m/%d/%y').year
    return v


def rows(sheet, first):
    # Preserve actual worksheet row numbers. Never evaluate formulas or follow external links.
    result = []
    for n, cells in enumerate(sheet.iter_rows(min_row=first, values_only=True), first):
        if not any(text(cell) for cell in cells):
            continue
        if any(text(cell) for cell in cells[12:]):
            raise ValueError(f'{sheet.title} row {n} has unexpected extra fields')
        fields = [text(v) for v in cells[:12]]
        if len(fields) != 12 or not fields[1]:
            raise ValueError(f'{sheet.title} row {n} has no title')
        result.append([n, *fields])
    return result


def reconcile(folder, workbook):
    if folder.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError('Keep the unpack outside the repository')
    out = folder / 'catalog.json'
    data = json.loads(out.read_text())
    fingerprint = sha256(workbook.read_bytes()).hexdigest()
    if data.get('recommendations', {}).get('sha256') == fingerprint:
        print('Workbook already included')
        return
    if 'recommendations' in data:
        raise ValueError('A different recommendation workbook is already included')
    book = load_workbook(workbook, read_only=False, data_only=True, keep_links=False)
    try:
        market, own, picture = (book[s] for s in ('一般图书市场细分目录', '自己出版', '幼儿园绘本'))
        for ws, first in [(market, 2), (own, 1), (picture, 1)]:
            header = next(ws.iter_rows(min_row=first, max_row=first, max_col=12, values_only=True))
            if header[0] not in ('ISBN','书号') or header[1] != '书名' or header[2] not in ('定价','单价') or header[3] != '作者' or header[10] != '出版社':
                raise ValueError(f'Unexpected columns in {ws.title}')
        previous = data['companySheets']['market']['rows'][2:]
        # Old market titles, prices and identifiers must still match, even when date formats change.
        descriptions = {}
        for n, cells in enumerate(market.iter_rows(min_row=3, max_row=len(previous)+2,
                                                  max_col=13, values_only=True), 3):
            old = previous[n-3]
            if any(compact(old[j]) != compact(cells[j]) for j in [0,1,3,5,6,7,8,9,10,12]) or (
                    Decimal(text(old[2])) != Decimal(text(cells[2])) or year(old[4]) != year(cells[4])):
                raise ValueError(f'Prior market data changed at row {n}')
            desc = text(cells[11])
            if desc and not desc.startswith('#') and compact(desc)!=compact(old[11]):
                descriptions[str(n)] = desc
        owned = rows(own, 2)
        prior_own = data['companySheets']['own']['rows'][1:]
        if len(owned) != len(prior_own) or any(
                compact(r[1])!=compact(o[1]) or compact(r[2])!=compact(o[0]) or
                Decimal(r[3])!=Decimal(o[2]) or compact(r[11])!=compact(o[4]) or
                any(r[4:11]+r[12:]) for r,o in zip(owned,prior_own)):
            raise ValueError('Review self-published rows against the original inventory')
        delta = rows(market, len(previous)+3)
        pictures = rows(picture, 2)
        # Preserve blank cells in the raw rows. Record the bounds separately, including
        # the first row of each merged price so it cannot be quoted as a unit price.
        merged = []
        for region in sorted(picture.merged_cells.ranges, key=lambda r: r.bounds):
            if region.min_col != region.max_col or region.min_col not in (1,3,11):
                raise ValueError(f'Unexpected merged fields {region}')
            merged.append([region.min_col,region.min_row,region.max_row])
    finally:
        book.close()
    swaps = []
    for n,code,title,price,author,*_ in delta:
        # A publisher block has price and credit exchanged, including two blank credits.
        if re.fullmatch(r'\d+(?:\.\d{1,2})?',author) and not re.fullmatch(r'\d+(?:\.\d{1,2})?',price):
            swaps.append(n)
    if swaps and swaps!=list(range(min(swaps),max(swaps)+1)):
        raise ValueError('Price and credit layout needs another review')
    data['recommendations'] = dict(sha256=fingerprint, name=workbook.name, year=2026,
        previous=len(previous), own=len(owned), publisher=delta, picture=pictures, swaps=swaps,
        descriptions=descriptions, merged=merged)
    for key, label, entries in [('publisher','一般图书市场细分目录 · 增量',delta),('picture','幼儿园绘本',pictures)]:
        data['sourceFiles'][key] = dict(name=workbook.name+' · '+label,sha256=fingerprint,details=len(entries))
    temp = out.with_suffix('.tmp')
    temp.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')))
    temp.replace(out)
    print('Compared previous market and own rows',len(previous),len(owned))
    print('Additional market rows, swapped fields, picture rows, revised descriptions',
          len(delta),len(swaps),len(pictures),len(descriptions))


if __name__=='__main__':
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('workbook',type=Path)
    args=parser.parse_args()
    reconcile(args.folder,args.workbook)

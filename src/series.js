// Lists without ISBNs are evidence, never stock. Keep them outside the ISBN map.
const BookSeries = (() => {
  const clean = value => String(value ?? '').normalize('NFKC').trim();
  const compact = value => clean(value).replace(/\s+/g, '').toLowerCase();
  const fields = ['序号', '图书所属专题系列', '书目', '定价元', '册数', '出版社'];

  function columns(values) {
    const names = Array.from(values, v => compact(v).replace(/[()]/g, ''));
    if (names.some(v => /isbn|书号|库存|条形码/.test(v))) return null;
    const indices = fields.map(name => names.indexOf(name));
    return indices.includes(-1) ? null : indices;
  }

  function parse(values, indices) {
    const [number, series, title, price, copies, publisher] = indices.map(i => clean(values[i]));
    if (!number && !series && !price && !copies && !publisher) return null; // section heading
    if (!/^\d+$/.test(number) || !title || !series || !publisher ||
        [series,title,publisher].some(v => v.length > 700)) throw Error('专题书目缺少序号、专题、书名或出版社，或字段过长');
    if (price && (!/^\d{1,7}(\.\d{1,2})?$/.test(price) || Number(price) <= 0)) throw Error('专题定价无效');
    if (copies && !/^\d{1,7}$/.test(copies)) throw Error('专题册数无效');
    return {
      sourceKind:'series', title, publisher, series, number, copies,
      price:price ? Math.round(Number(price)*100) : null, isbn:'', stock:null
    };
  }

  function valid(r) {
    return r?.sourceKind === 'series' && r.isbn === '' && r.stock === null &&
      (r.price === null || (Number.isSafeInteger(r.price) && r.price > 0 && r.price < 1e9)) &&
      [r.title,r.series,r.publisher,r.number,r.at].every(v => typeof v === 'string' && v.trim() && v.length <= 1200) &&
      /^\d+$/.test(r.number) && typeof r.copies === 'string' && /^\d{0,7}$/.test(r.copies);
  }

  const key = r => JSON.stringify([compact(r.title),compact(r.publisher),r.price]);
  const evidenceKey = r => JSON.stringify([key(r),compact(r.series),r.copies]);

  // Only suggest a single unambiguous match. Never copy its ISBN, price or stock.
  function suggest(ctx) {
    const publishers = new Map(Object.entries(ctx.data.pubAliases || {}));
    publishers.set('中国轻工','中国轻工业出版社');
    publishers.set('首都师大','首都师范大学出版社');
    const matchKey = r => {
      const pub = compact(r.publisher);
      return key({...r,publisher:(publishers.get(pub)||pub).replace(/出版社$/, '')});
    };
    const candidates = new Map();
    for (const b of ctx.books) {
      if (b.seriesRows || !b.price || !b.publisher) continue;
      const id = matchKey(b);
      candidates.set(id, candidates.has(id) || b.flags ? null : b);
    }
    for (const b of ctx.series.values()) b.candidate = candidates.get(matchKey(b)) || null;
  }

  function add(ctx, row, batchName) {
    if (!valid(row)) throw Error('专题记录格式错误');
    const k = key(row);
    let b = ctx.series.get(k);
    if (!b) {
      const {mask,sub} = BookImport.classify(row.title,ctx.rules,'',ctx);
      b = {
        id:ctx.books.length, title:row.title, publisher:row.publisher, price:row.price,
        isbn:'', flags:1 | (row.price ? 0 : 2), stock:null, rank:0, lines:[], seriesRows:[],
        mask, sub, extraTopics:[], meta:{}, author:'', authorProof:null, proof:null
      };
      ctx.books.push(b);
      ctx.series.set(k,b);
    }
    if (batchName) {
      if (b.seriesRows.some(r => evidenceKey(r) === evidenceKey(row))) return;
      const origin = batchName+' · '+row.at;
      (b.importSources ??= []).push(origin);
      row = {...row,origin};
    }
    b.seriesRows.push(row);
    const series = [...new Set(b.seriesRows.map(r => r.series))];
    b.meta.purpose = series.join('、');
    b.extraTopics = [...new Set([...b.extraTopics,...series.map(v => 'custom:'+v)])];
    BookSources.enrich(ctx,b,[{purpose:b.meta.purpose,stage:row.stage || ''}]);
  }

  function preview(ctx, rows) {
    const seen = new Set(), groups = new Set(), accepted = [];
    let added=0, filled=0;
    for (const row of rows) {
      const k=key(row), e=evidenceKey(row), b=ctx.series.get(k);
      if (seen.has(e) || b?.seriesRows.some(r => evidenceKey(r)===e)) continue;
      seen.add(e);
      if (!groups.has(k)) {
        groups.add(k);
        if (b) filled++; else added++;
      }
      accepted.push(row);
    }
    return {accepted,added,filled,duplicate:rows.length-accepted.length};
  }

  return {columns,parse,valid,key,add,preview,suggest};
})();
if (typeof module !== 'undefined' && module.exports) module.exports = BookSeries;

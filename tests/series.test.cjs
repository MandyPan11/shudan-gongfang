const {test} = require('node:test');
const assert = require('node:assert/strict');
const series = require('../src/series.js');
const header=['序号','图书所属专题系列','书      目','定价（元）','册数','出版社'];
const indices=series.columns(header);
const values=['1','A','示例','12.50','8','示例出版社'];
const row={...series.parse(values,indices),at:'CSV 第 3 行'};

test('only the explicit series layout can bypass the ISBN requirement',()=>{
  assert.deepEqual(indices,[0,1,2,3,4,5]);
  assert.equal(series.columns(header.concat('ISBN')),null);
  assert.equal(series.columns(header.concat('总库存')),null);
  assert.equal(series.columns(header.slice(1)),null);
  assert.equal(series.parse(['','','分组名'],indices),null);
  assert.throws(()=>series.parse(['1','专题','','45','1','出版社'],indices));
  assert.throws(()=>series.parse(['1','专题','书名','1.234','1','出版社'],indices));
});

test('missing price and list quantities never become a price of zero or stock',()=>{
  assert.equal(row.price,1250);
  assert.equal(row.copies,'8');
  assert.equal(row.stock,null);
  assert.equal(series.parse(['2','B','书名','','1','出版社'],indices).price,null);
  assert(series.valid(row));
  assert(!series.valid({...row,stock:8}));
  assert(!series.valid({...row,isbn:'1234567890'}));
});

test('same book in different topics retains both sources, replays add no copies',()=>{
  const ctx={series:new Map()};
  const another={...row,series:'B'};
  const first=series.preview(ctx,[row,another,row]);
  assert.equal(first.added,1);
  assert.equal(first.duplicate,1);
  assert.equal(first.accepted.length,2);
  ctx.series.set(series.key(row),{seriesRows:first.accepted});
  assert.equal(series.preview(ctx,[row,another]).accepted.length,0);
  assert.notEqual(series.key({...row,price:1000}),series.key(row));
  assert.notEqual(series.key({...row,publisher:'甲'}),series.key(row));
});

test('only suggest one unflagged candidate and preserve original evidence',()=>{
  const ref={...row,seriesRows:[row]};
  const other={title:'示例',publisher:'示例',price:1250,flags:0,isbn:'test'};
  const ctx={data:{},series:new Map([[series.key(row),ref]]),books:[ref,other]};
  series.suggest(ctx);
  assert.equal(ref.candidate,other);
  assert.equal(ref.isbn,'');
  other.flags=1;
  series.suggest(ctx);
  assert.equal(ref.candidate,null);
  other.flags=0;
  ctx.books.push({...other});
  series.suggest(ctx);
  assert.equal(ref.candidate,null);
});

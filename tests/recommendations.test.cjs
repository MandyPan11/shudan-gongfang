const {test}=require('node:test');
const assert=require('node:assert/strict');
const R=require('../src/recommendations.js');

test('a picture record is exclusive to its own planner, even if previously stocked',()=>{
  const b={stock:10,picture:{rooms:['小班'],themes:['科普'],bindings:['精装']}};
  const filters={collection:'picture',room:'小班',theme:'科普',binding:'精装'};
  assert(R.fits(b,filters));
  for(const change of [{room:'大班'},{room:'unknown'},{theme:'小说'},{binding:'平装'},{collection:'market'},{collection:''}]){
    assert(!R.fits(b,{...filters,...change}));
  }
  assert(!R.fits({title:'示例绘本'},filters));
  assert(R.fits({title:'示例绘本'},{}));
  b.picture.hold='待确认';
  assert(!R.fits(b,filters));
});

test('extract only stated class levels, normalize labels, and retain multiple tags',()=>{
  const fields=R.labels([{stage:'中班（科普绘本）',binding:'精装版'},
                         {purpose:'小班',binding:'平装'},{stage:'图书馆（室）推荐书目',purpose:'I 文学'}]);
  assert.deepEqual(fields,{rooms:['中班','小班'],themes:['科普','文学'],bindings:['精装','平装']});
  assert.deepEqual(R.labels([{stage:'低幼'}]).rooms,[]);
});

test('match a missing code only on a full publisher, price and title key',()=>{
  const r={title:'LZ（精装绘本） 示例',publisher:'示例出版社',price:3300};
  const identity=x=>R.identity(x,{简称:'示例出版社'});
  assert.equal(identity(r),identity({title:'示例',publisher:'简称',price:3300}));
  for(const change of [{title:'示例2'},{price:2900},{publisher:'其他'}]){
    assert.notEqual(identity(r),identity({...r,...change}));
  }
  for(const k of ['title','publisher','price'])assert(!identity({...r,[k]:null}));
});

test('merged ISBN boundaries link volumes without duplicating set price or changing raw cells',()=>{
  const rows=[{rowNumber:3,rawCode:'code',isbn:'code',publisher:'出版社',price:5600},
              {rowNumber:4,rawCode:'',isbn:'',publisher:'',price:null},{rowNumber:5,price:2300}];
  R.applyMergedCells(rows,[[1,3,4],[3,3,4],[11,3,4]]);
  assert.equal(rows[1].isbn,'code');
  assert.equal(rows[1].rawCode,'');
  assert.equal(rows[1].rawPublisher,'');
  assert.equal(rows[1].publisher,'出版社');
  assert.equal(rows[1].price,null);
  assert(rows[0].setPrice&&rows[1].setPrice&&!rows[2].setPrice);
  assert.match(R.holdReason(rows.slice(0,2),{price:5600}),/套价/);
  assert.throws(()=>R.applyMergedCells(rows,[[3,4,6]]));
});

test('repeated evidence alone does not block an edition, while a different volume or price does',()=>{
  const r={title:'示例',price:2600,isbn:'code'};
  assert(!R.holdReason([r,r],r));
  for(const change of [{title:'示例·第二册'},{price:3000},{title:'不单发'}])assert(R.holdReason([r,{...r,...change}],r));
  assert(R.holdReason([{...r,isbn:''}],r));
  assert(R.holdReason([r],{...r,flags:1}));
});

test('picture prices require an edition, a positive price and a compatible unit',()=>{
  const entry={site:'新华书店',ref:'123456',status:'set',isbn:'9780000000002',
    title:'示例绘本',publisher:'示例出版社',price:6000,volumes:3};
  global.BookImport={isbn13:i=>i===entry.isbn?i:''};
  try {
    assert(R.approved(entry));
    assert(R.approved({...entry,status:'single',volumes:1}));
    for(const change of [{status:'price'},{site:'Google 图书'},{isbn:'bad'},{ref:'5?x'},
                         {publisher:''},{volumes:1},{price:0},{price:1.25},{status:'single'}]){
      assert(!R.approved({...entry,...change}));
    }
    assert.equal(R.sourceURL({...entry,ref:'javascript:alert(1)'}),'');
    assert.equal(R.sourceURL({...entry,site:'unknown'}),'');
    assert.equal(R.sourceURL(entry),'https://item.xhsd.com/items/123456');
  } finally {delete global.BookImport;}
});

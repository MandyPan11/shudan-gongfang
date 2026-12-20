// Run against a trusted local unpack. Source tables are parsed as JSON, never as JavaScript.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const folder = process.argv[2];
const read = name => fs.readFileSync(path.join(folder,name),'utf8');
const data = JSON.parse(read('catalog.json'));
for (const name of ['tags','series','recommendations','sources','engine','import','excel','trace']) {
  const script = ['series','recommendations'].includes(name) ? fs.readFileSync(path.join(__dirname,'../src/'+name+'.js'),'utf8') : read(name+'.js');
  vm.runInThisContext(script,{filename:name+'.js'});
}
for(const name of ['database','app'])new vm.Script(read(name+'.js'),{filename:name+'.js'});

const ctx=BookEngine.init(data,data.proofs);
const {books,coverage:stats}=ctx;
const counts={ready:0,out:0,unknown:0,blocked:0};
const valid = books.filter(b=>!(b.flags&1));
const traces=BookTrace.all(ctx);
const keys=new Set(books.map(BookSources.recordKey));
assert.equal(keys.size,books.length);
assert.equal(new Set(valid.map(b=>b.isbn)).size,valid.length);
assert(valid.every(b=>BookImport.isbn13(b.isbn)===b.isbn));
assert.equal(stats.combined,stats.base+stats.ownNew+stats.marketNew+stats.seriesUnique+(stats.publisherNew||0)+(stats.pictureNew||0));
assert.equal(stats.raw,traces.length);
assert.equal(stats.raw,Object.values(data.sourceFiles).reduce((n,x)=>n+x.details,0));
for (const source of Object.keys(BookTrace.labels)){
  const rows=traces.filter(r=>r.kind===source);
  assert.equal(rows.length,data.sourceFiles[source]?.details||0,source);
  assert.equal(rows.length,new Set(rows.map(r=>r.n)).size,source);
}
for(const b of books) {
  counts[BookSources.kind(b)]++;
  assert(b.topicKeys.length>0);
  if (b.seriesRows) {
    assert.equal(b.stock,null);
    assert.equal(b.isbn,'');
    assert(b.tags.stages.includes('学前'));
    assert(!BookEngine.inScope(b,{scope:'reference'}));
    assert(!b.candidate || (b.candidate.isbn && b.candidate.price===b.price && !b.candidate.flags));
  }
  if (b.id<stats.base) {
    const orig=data.items[b.id];
    assert.equal(b.stock,orig[3]);
    assert.equal(b.price,orig[2]);
  }
}
console.log(JSON.stringify({stats,counts,valid:valid.length,
  withYear:books.filter(b=>b.proof).length,withAuthor:books.filter(b=>b.author).length,
  earlierEligible:data.items.filter(b=>b[3]>0 && !b[8]).length,
  unresolvedYears:books.filter(b=>BookSources.yearConflict(b)&&!b.proof).length,
  priceDifferences:books.filter(b=>b.priceDifference).length,
  yearReady:books.filter(b=>BookEngine.eligible(b)&&b.proof).length,
  flagged:books.filter(b=>b.flags).length,
  others:books.filter(b=>b.topicKeys.includes('other')).length,
  references:books.filter(b=>BookEngine.inScope(b,{scope:'reference'})).length,
},null,2));

for(const [kind,sheet] of Object.entries(data.companySheets)){
  const rows=sheet.rows.map((values,i)=>({values,n:i+1}));
  const input=BookImport.parseSheets([{name:'CSV',rows}],sheet.name,kind==='own'?'own':'');
  assert.equal(input.bad.length,0);
  assert.equal(input.records.length,data.sourceFiles[kind].details);
  const p=BookImport.preview(ctx,input);
  console.log(kind,{added:p.added,filled:p.filled,duplicates:p.duplicate,conflicts:p.conflicts});
  assert.equal(p.accepted.length,0);
  assert.equal(p.conflicts,0);
  assert.equal(p.duplicate,input.records.length);
}
if(data.recommendations){
  const before=BookEngine.init({...data,recommendations:null},data.proofs);
  for(const b of before.books){
    const current=books[b.id];
    for(const field of ['isbn','title','stock','price','lines','topicAudit'])assert.deepEqual(current[field],b[field],field);
  }
  assert.equal(stats.pictureGroups,books.filter(b=>b.picture).length);
  for(const b of books){
    const general=BookEngine.inScope(b,{scope:'reference'});
    const picture=BookEngine.inScope(b,{scope:'reference',collection:'picture'});
    assert(!general||!b.picture);
    assert(!picture||(b.picture&&!b.picture.hold&&b.isbn&&b.price));
    if(b.picture)assert(b.picture.rows.every(r=>!r.isbn||r.isbn===b.isbn));
    if(b.id>=before.books.length)assert.equal(b.stock,null);
  }
  for(const scope of ['reference','stock']){
    const f={scope,collection:'picture',minYear:null,maxYear:null,topics:[],budget:100000,cap:1};
    const plan=BookEngine.make(ctx,f);
    assert(plan.selected.size>0);
    for(const [id] of plan.selected)assert(books[id].picture&&!books[id].picture.hold);
    assert(BookEngine.totals(ctx,plan.selected).cost<=f.budget);
  }
}
if(data.topicAudit) {
  const books=BookEngine.init({...data,recommendations:null},data.proofs).books;
  // Compare against the same release with only the topic supplement disabled.
  const prior=BookEngine.init({...data,recommendations:null,topicAudit:null},data.proofs);
  const entries=data.topicAudit.records;
  assert.equal(books.length,prior.books.length);
  assert.equal(books.filter(b=>b.topicAudit).length,Object.keys(entries).length);
  const filters={content:'topicContent',title:'topicTitle',local:'topicLocal',pending:'unknownTopic'};
  for(const b of books){
    const old=prior.books[b.id], a=entries[BookSources.recordKey(b)];
    for(const field of ['title','isbn','stock','price','publisher','author','flags','proof','tags','lines']){
      assert.deepEqual(b[field],old[field],field);
    }
    if(!a){
      assert.deepEqual(b.topicKeys,old.topicKeys);
      continue;
    }
    assert.equal(b.topicAudit,a);
    assert.equal(a.title,b.title);
    assert(a.reason && a.search && old.topicKeys.includes('other'));
    assert.equal(a.prior,old.topicKeys.filter(k=>!k.startsWith('subject:')).map(k=>BookEngine.label(prior,k)).join('、'));
    for(const key of old.topicKeys)if(key!=='other')assert(b.topicKeys.includes(key));
    assert(BookSources.issue(b,'topicBatch') && BookSources.issue(b,filters[a.level]));
    assert.equal(b.topicKeys.includes('other'),a.level==='pending');
    assert.equal(Boolean(a.key),a.level!=='pending');
    if(a.key)assert(b.topicKeys.includes(a.key));
    if(a.key==='early')assert(data.subs[b.sub] && b.topicKeys.includes('early:'+b.sub));
    if(a.url){
      assert(a.site && a.online && !b.variants && !(b.flags&1));
      assert.equal(BookSources.auditURL(b),a.url);
      assert.equal(BookSources.auditURL({...b,topicAudit:{...a,url:'https://example.org/'}}),'');
    }
    if(a.level!=='pending')assert.equal(Boolean(a.url),a.level!=='local');
    const manual={...b,reviewTopics:['teacher']};
    assert.equal(BookSources.classification(manual),'本机人工核对');
    assert(BookEngine.topicKeys(ctx,manual).includes('teacher'));
    assert.deepEqual(BookEngine.topicKeys(ctx,{...manual,reviewTopics:null}),b.topicKeys);
  }
  console.log('Topic evidence, review priority and inventory invariants verified');
}
const form={scope:'stock',collection:'',topics:['early'],matchMode:'any',budget:500000,minYear:2023,maxYear:null,cap:1};
const plan=BookEngine.make(ctx,form);
assert(plan.selected.size>0);
assert(BookEngine.totals(ctx,plan.selected).cost<=form.budget);
for(const [id,qty] of plan.selected) {
  const b=books[id];
  assert(BookEngine.eligible(b)&&b.proof[0]>=form.minYear&&qty<=b.stock&&qty<=form.cap);
}
console.log('Example plan',BookEngine.totals(ctx,plan.selected));

if(data.pictureAudit){
  const prior=BookEngine.init({...data,pictureAudit:null},data.proofs);
  const entries=Object.values(data.pictureAudit.records);
  const approved=entries.filter(a=>['set','single'].includes(a.status));
  assert.equal(stats.reviewedPictures,prior.coverage.pictureHeld);
  assert.equal(stats.reviewedPictures,entries.length);
  assert.equal(stats.pictureCleared,approved.length);
  assert.equal(stats.pictureHeld,stats.reviewedPictures-approved.length);
  assert.equal(stats.pictureMerged,approved.filter(a=>a.merge).length);
  assert.equal(stats.pictureGroups+stats.pictureMerged,prior.coverage.pictureGroups);
  const byISBN=new Map(valid.map(b=>[b.isbn,b]));
  const byRow=new Map();
  for(const b of books)for(const r of b.picture?.rows||[])byRow.set(r.rowNumber,b);
  assert.equal(byRow.size,stats.pictureRows);
  for(const before of prior.books){
    if(before.lines.length){
      for(const f of ['stock','price','isbn','lines','title'])assert.deepEqual(books[before.id][f],before[f]);
    }
    if(!before.picture?.hold)continue;
    const a=data.pictureAudit.records[BookSources.recordKey(before)];
    assert(a.note && a.status);
    if(a.site)assert(BookRecommendations.sourceURL(a));
    const b=byRow.get(before.picture.rows[0].rowNumber);
    assert(before.picture.rows.every(r=>byRow.get(r.rowNumber)===b));
    const ref={scope:'reference',collection:'picture',cap:1};
    if(!['set','single'].includes(a.status)){
      assert(b.picture.hold && !BookEngine.inScope(b,ref));
      assert.equal(b.price,before.price);
      assert.equal(b.isbn,before.isbn);
      continue;
    }
    assert(BookRecommendations.approved(a));
    assert.equal(byISBN.get(a.isbn),b);
    assert(!b.picture.hold && BookEngine.inScope(b,ref));
    assert(BookSources.issue(b,'pictureVerified'));
    assert.equal(b.price,a.price);
    assert.equal(b.picture.volumes,a.volumes);
    assert.equal(BookEngine.quantityLimit(b,ref),1);
    assert.equal(BookEngine.totals(ctx,new Map([[b.id,1]])).cost,a.price);
    assert.equal(!!BookSources.issue(b,'pictureSet'),a.status==='set');
  }
  console.log('Verified picture editions, amounts, hold decisions and source links');
}

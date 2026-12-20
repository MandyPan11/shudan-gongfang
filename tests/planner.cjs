// Run on a trusted unpack. All books and requests below are synthetic.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
for(const name of ['tags','recommendations','engine','import']){
  vm.runInThisContext(fs.readFileSync(path.join(process.argv[2],name+'.js'),'utf8'),{filename:name+'.js'});
}
const E=BookEngine;
const form={scope:'stock',collection:'',topic:'psych',topics:['psych','family'],matchMode:'any',budget:10000,
  cap:1,minYear:2023,maxYear:null,author:'',keywords:'',subject:'',stage:'',grade:'',age:null,audience:'',domesticOnly:false};
const tags={subjects:['数学'],stages:['小学'],grades:['三年级'],audiences:['学生'],ages:[8,10]};
function fixture(id,price,topicKeys,fields={}){
  return {id,price,topicKeys,title:'测试书'+id,author:'测试作者',publisher:'测试社',rank:6-id,stock:3,flags:0,
    proof:[2024,'测试'],search:'测试出版社数学',sub:-1,tags,...fields};
}
const books=[
  fixture(0,9600,['psych']), fixture(1,3000,['psych']), fixture(2,5000,['family']),
  fixture(3,12000,['psych','family']), fixture(4,3100,['psych'],{proof:null}),
  fixture(5,1000,['family'],{proof:[2017]}),fixture(6,900,['family'],{stock:0}),
  fixture(7,3000,['other']),fixture(8,500,['psych'],{flags:2}),fixture(9,500,['family'],{picture:{hold:true}}),
];
const ctx={books,data:{topics:[['psych','甲'],['family','乙'],['other','丙']]}};
const result=E.make(ctx,form),r=result.found;
assert.deepEqual([r.scopeCount,r.fieldCount,r.yearCount,r.pool.length,r.affordable,result.selected.size],[7,7,5,4,3,2]);
assert.equal(r.union,4);assert.equal(r.intersection,1);assert.equal(r.missing,1);
assert.equal(r.counts.get('psych'),3);assert.equal(r.counts.get('family'),2);
assert.deepEqual([...result.selected.keys()].sort(),[1,2]);
assert.equal(E.totals(ctx,result.selected).cost,8000);
assert.equal(E.allowed(ctx,result,books[0]),0);
const both=E.make(ctx,{...form,matchMode:'all'});
assert.equal(both.found.minPrice,12000);assert.equal(both.selected.size,0);
assert.match(E.explain(books[3],form),/单价/);
assert.match(E.explain(books[4],form),/年份|出版年/);
assert.equal(E.inspect(ctx,{...form,author:'不存在'}).pool.length,0);
assert.equal(E.inspect(ctx,{...form,keywords:'数学 测试'}).pool.length,4);
assert.equal(E.inspect(ctx,{...form,keywords:'数学 英语'}).pool.length,0);
assert.equal(E.inspect(ctx,{...form,stage:'中小学',grade:'三年级',age:9}).pool.length,4);
assert.equal(E.inspect(ctx,{...form,age:11}).pool.length,0);
assert.equal(E.inspect(ctx,{...form,minYear:null}).pool.length,6);
assert.equal(E.inspect(ctx,{...form,scope:'reference'}).pool.length,5);
assert.equal(E.quantityLimit(books[6],{...form,scope:'reference',cap:3}),1);
assert.equal(E.quantityLimit(books[9],{...form,scope:'reference',collection:'picture'}),0);
assert.throws(()=>E.make(ctx,{...form,minYear:2024,maxYear:2020}));
assert.throws(()=>E.make(ctx,{...form,budget:-50}));
for(const budget of [1,2999,3000,5000,8000,9600,12000,12500,21000,1000000]){
  for(const matchMode of ['all','any'])for(const scope of ['stock','reference'])for(const cap of [1,2,5]){
    const f={...form,budget,scope,cap,matchMode},p=E.make(ctx,f);
    assert(E.totals(ctx,p.selected).cost<=budget);
    for(const [id,qty] of p.selected){
      assert(p.found.pool.includes(books[id]));
      assert(qty>0&&qty<=E.quantityLimit(books[id],f));
      assert(!E.explain(books[id],f));
    }
    assert.deepEqual(p.selected,E.make(ctx,f).selected);
  }
}
// A less expensive shared title can meet both directions when no pair fits.
const shared={...ctx,books:[fixture(0,9000,['psych']),fixture(1,4500,['family']),fixture(2,3500,['psych']),fixture(3,5000,['psych','family'])]};
assert.deepEqual([...E.make(shared,{...form,budget:5000}).selected.keys()],[3]);
const original={...form,author:'甲',collection:'own',keywords:'课堂',cap:3,stage:'小学',age:9};
const parse=t=>E.parseRequest(t,original);
assert.deepEqual(parse('预算500元').form,{...original,budget:50000});
const parsed=parse('预算5000，2023年以后，数学和语文，每种2本').form;
assert.equal(parsed.budget,500000);assert.equal(parsed.minYear,2024);assert.equal(parsed.cap,2);
assert.equal(parsed.author,original.author);assert.equal(parsed.keywords,original.keywords);
assert.equal(parsed.collection,original.collection);assert.deepEqual(parsed.topics,['subject:语文','subject:数学']);
assert.equal(parse('预算 5,000.50 元，2023年起').form.budget,500050);
assert.equal(parse('预算两千元，不要早于2023年出版').form.minYear,2023);
assert.equal(parse('预算两千元，不要早于2023年出版').form.budget,200000);
assert.equal(parse('预算1.5万元').form.budget,1500000);
assert.equal(parse('每种1册预算2000元').form.cap,1);
assert.equal(parse('每种1册预算2000元').form.budget,200000);
assert.equal(parse('不限年份').form.minYear,null);
assert.equal(parse('中小学数学教学').form.stage,'中小学');
assert.equal(parse('预算500元，心理健康和家庭教育，同时满足').form.matchMode,'all');
assert.equal(parse('小班科普绘本，预算800元').pictures,true);
assert.deepEqual(parse('不要教辅，家庭教育，预算800元').form.topics,['family']);
for(const t of ['不要教辅','家庭教育，预算500元，每本不超过30元','数学教学，最近三年','预算500元，语文300元、数学200元','家庭教育，心理健康，各占50%']){
  assert(parse(t).warning,t);
}
assert.deepEqual(E.suggestTopics(parse('不要教辅，预算1000元').signal),[]);
assert.deepEqual(E.suggestTopics('2023年起，每种2册'),[]);
const sample='帮助学生缓解考前压力，家长也要学会和孩子沟通';
const picks=E.suggestTopics(sample);
assert.deepEqual(picks.map(p=>p.key).sort(),['family','psych']);
assert(picks.every(p=>sample.includes(p.clue)));
console.log('Verified filter counts, topic coverage, constraints, request parsing and local suggestions.');

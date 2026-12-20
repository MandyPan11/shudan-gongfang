const {test}=require('node:test');
const {readFileSync}=require('node:fs');
const {createHash}=require('node:crypto');
const {join}=require('node:path');
const assert=require('node:assert/strict');
const read=path=>readFileSync(join(__dirname,'..',path),'utf8');
const hash=text=>createHash('sha256').update(text).digest('hex');

test('public page contains only the encrypted payload and matches the release',()=>{
  const page=read('index.html');
  const manifest=JSON.parse(read('release.json'));
  assert.equal(hash(page),manifest.indexSha256);
  for(const name of ['series.js','recommendations.js']){
    assert.equal(hash(read('src/'+name)),manifest.modulesSha256[name]);
  }
  assert.equal(page.match(/id="bookPackage">[A-Za-z0-9+/]+=*<\/script>/g)?.length,1);
  assert(!page.includes('"recommendations":') && !page.includes('"companySheets":') && !page.includes('"sourceFiles":'));
});

test('legacy Pages excludes the maintenance release and never forwards old bookmarks',()=>{
  const excluded=read('_config.yml').split('\n').map(s=>s.trim());
  for(const path of ['index.html','imports','shared-index.json','src','release.json']){
    assert(excluded.includes('- '+path));
  }
  const notice=read('docs/moved.html');
  assert.match(notice,/^permalink: \/index\.html$/m);
  assert.doesNotMatch(notice,/<script|<form|http-equiv=["']refresh|<a\s|bookPackage|family=/i);
});

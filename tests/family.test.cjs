const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const crypto=require('node:crypto');
const vm=require('node:vm');

test('only a valid same-site POST can fetch the encrypted catalog',async()=>{
  const source=fs.readFileSync(path.join(__dirname,'../src/family-worker.js'),'utf8')
    .replace('__WEB_GATE__','"gate"').replace('__CIPHERTEXT__','"YWJj"').replace('export default','worker=');
  const box={URL,Response,TextEncoder,atob,crypto:{subtle:{timingSafeEqual:crypto.timingSafeEqual}}};
  vm.runInNewContext(source,box);
  const secret=crypto.randomBytes(32).toString('hex');
  const post=(body,origin='https://example.invalid',env={FAMILY_PROOF:secret})=>
    box.worker.fetch(new Request('https://example.invalid/catalog',{method:'POST',headers:{Origin:origin},body}),env);
  const gate=await box.worker.fetch(new Request('https://example.invalid/'),{});
  assert.equal(await gate.text(),'gate');
  assert.equal((await box.worker.fetch(new Request('https://example.invalid/catalog'),{})).status,404);
  assert.equal((await post(secret,'https://else.invalid')).status,403);
  assert.equal((await post(secret,undefined,{})).status,403);
  assert.equal((await post('0'.repeat(64))).status,403);
  const valid=await post(secret);
  assert.match(valid.headers.get('Cache-Control'),/no-store/);
  assert.equal(await valid.text(),'abc');
  for(let n=0;n<8;n++)assert.equal((await post('bad')).status,403);
  assert.equal((await post('bad')).status,429);
});

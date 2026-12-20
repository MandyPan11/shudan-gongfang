// The server receives a proof. The link fragment, PIN and decryption key stay in the browser.
const gate=__WEB_GATE__;
const encrypted=__CIPHERTEXT__;
const attempts=new Map();
const reply=(data,status=200,type='text/plain; charset=utf-8')=>new Response(data,{status,headers:{
  'Content-Type':type,'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff',
  'X-Frame-Options':'DENY','Referrer-Policy':'no-referrer','X-Robots-Tag':'noindex, nofollow, noarchive',
  'Content-Security-Policy':"frame-ancestors 'none'; base-uri 'none'; object-src 'none'; form-action 'self'"
}});
export default {
  async fetch(request,env){
    const url=new URL(request.url);
    if(url.pathname==='/'&&['GET','HEAD'].includes(request.method))return reply(request.method==='GET'?gate:null,200,'text/html; charset=utf-8');
    if(url.pathname==='/robots.txt')return reply('User-agent: *\nDisallow: /');
    if(url.pathname!=='/catalog'||request.method!=='POST')return reply('',404);
    const origin=request.headers.get('Origin');
    if(origin&&origin!==url.origin)return reply('',403);
    if(Number(request.headers.get('content-length'))>128)return reply('',413);
    const ip=request.headers.get('CF-Connecting-IP')||'local';
    // Per-isolate throttling supplements a high-entropy family link.
    const time=Date.now();
    const prev=attempts.get(ip);
    const window=prev&&prev.until>time?prev:{count:0,until:time+60000};
    if(window.count>=8)return reply('',429);
    if(attempts.size>=4096)attempts.delete(attempts.keys().next().value);
    window.count++;attempts.set(ip,window);
    const proof=await request.text();
    if(!/^[a-f0-9]{64}$/.test(proof)||!env.FAMILY_PROOF)return reply('',403);
    const enc=new TextEncoder();
    const a=enc.encode(proof),b=enc.encode(env.FAMILY_PROOF);
    if(a.length!==b.length||!crypto.subtle.timingSafeEqual(a,b))return reply('',403);
    attempts.delete(ip);
    const bin=atob(encrypted),out=new Uint8Array(bin.length);
    for(let i=0;i<bin.length;i++)out[i]=bin.charCodeAt(i);
    return reply(out,200,'application/octet-stream');
  }
};

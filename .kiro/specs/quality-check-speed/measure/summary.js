// analyze.js の出力(JSON)から、仕事ごとの表と合計を出す。
// 使い方: node summary.js <analyze の出力> [この時刻より後に実装を始めた仕事(ISO)] [この時刻より前(ISO)]
// 名前に * の付く仕事(品質の確かめやテストの仕組みそのものを作った仕事など)は、合計に入れない。
const rs=JSON.parse(require('fs').readFileSync(process.argv[2]));
const t=(x)=>x?new Date(x).toISOString().slice(5,16):'     -     ';
const SELF=new Set(['quality-gate','mutation-by-function','mutation-by-function-2','mutation-scope-review','test-speed-quality','test-rework','frontend-test-rework','quality-settings-screen','test-time-gate','stalled-review-wait','rsn-cleanup','keep-existing-behavior','flaky-tests','test-standard']);
const from=Date.parse(process.argv[3]||'2026-12-18T02:05:00Z'), to=Date.parse(process.argv[4]||'2027-01-01');
const pct=(a,b)=>b?Math.round(100*a/b)+'%':'-';
let T={busy:0,q:0,t:0,r:0,F:0,Fq:0,wallF:0,n:0,done:0};
console.log('job'.padEnd(31),'impl-start   final-start  GO           | build busy |  q    |  t   |  r   | q%  | q+t+r% | final busy (q)   | final% | wall final | NO-GO | 完了');
for(const r of rs){ if(!r.implStart||r.implStart<from||r.implStart>=to)continue; const b=r.build; if(!b||b.busy<20)continue;
 const self=SELF.has(r.job); const F=r.final||{busy:0,quality:0,wall:0};
 const nogo=r.decisions.filter(d=>d==='NO-GO').length;
 console.log((r.job+(self?'*':'')).padEnd(31),t(r.implStart),' ',t(r.finalStart),' ',t(r.goAt),'|',String(b.busy).padStart(9),' |',String(b.quality).padStart(5),'|',String(b.tests).padStart(4),'|',String(b.reviewNoQuality).padStart(4),'|',pct(b.quality,b.busy).padStart(4),'|',pct(b.quality+b.tests+b.reviewNoQuality,b.busy).padStart(5),' |',String(F.busy).padStart(5),('('+F.quality+')').padStart(7),'   |',pct(F.busy,b.busy).padStart(5),' |',String(F.wall).padStart(8),'  |',String(nogo).padStart(4),' |',r.goAt?'GO':'未');
 if(self)continue; T.n++; T.busy+=b.busy;T.q+=b.quality;T.t+=b.tests;T.r+=b.reviewNoQuality;T.F+=F.busy;T.Fq+=F.quality;T.wallF+=F.wall; if(r.goAt)T.done++; }
console.log(`合計(* を除く ${T.n} 件): 開発の動いていた時間 ${T.busy} 分 / 品質の計測 ${T.q} 分 (${pct(T.q,T.busy)}) / テストの全件など ${T.t} 分 (${pct(T.t,T.busy)}) / 点検役 ${T.r} 分 (${pct(T.r,T.busy)}) / 最終検証の段階 ${T.F} 分 (${pct(T.F,T.busy)})、うち計測 ${T.Fq} 分 (${pct(T.Fq,T.F)})`);

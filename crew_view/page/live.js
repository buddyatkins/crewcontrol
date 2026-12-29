/* ================================================================ LIVE
   Ask the server what's happening, and show each change as it moved. */
const EVERY=2000, sleep=ms=>new Promise(r=>setTimeout(r,ms));
let version=-1, applying=false, waitingPicture=null, lastPicture=null;

async function poll(){
  try{
    const r=await fetch('state',{cache:'no-store',signal:AbortSignal.timeout(1e4)}), got=await r.json();
    if(!r.ok||!got.picture) throw 0;
    lost=0; showMac(got.mac||null); if(got.version!==version){version=got.version;take(got.picture)}
  }catch{ if(M&&++lost===3){version=-1;showMac(null);take({...lastPicture,down:[{source:'crew view',since:Date.now()-lost*EVERY,why:afar?'This page can’t reach your Mac. Is it on and awake, and is crew view running?':'The page lost its connection. Is crew view still running?'},...list(lastPicture.down)]},true)} else if(!M&&++lost===5) $('#waiting').textContent=afar?'Can’t reach your Mac':'Crew view isn’t running' }
  setTimeout(poll,EVERY);
}
let lost=0;
function take(p,offline){if(!offline)lastPicture=p;waitingPicture=p;if(!applying) apply()}

async function apply(){
  applying=true;
  while(waitingPicture){
    const p=waitingPicture; waitingPicture=null;
    try{await show(p)}catch(e){console.error(e);snap=true;M=read(p);render();snap=false}
  }
  applying=false;
}
/* the marks and robots keep their places from one picture to the next */
function carry(from,to){
  if(!from) return; const old=new Map(from.features.flatMap(f=>f.tickets).map(t=>[t.id,t])), hits=new Map(from.features.map(f=>[f.name,f.hit]));
  for(const f of to.features){f.hit=hits.get(f.name);for(const t of f.tickets){const o=old.get(t.id);if(o)for(const k of ['a','b','_g','flip','pulse'])if(o[k]!==undefined)t[k]=o[k]}}
}
function swap(m){carry(M,m);M=m;render()}
async function show(p){
  const m=read(p), first=!M;
  if(first){
    $('#waiting').remove(); M=m; snap=true; openAddress(); render(); snap=false; remember(); return;
  }
  const calm=reduce.matches||document.hidden||page!=='now', next=new Map(m.features.flatMap(f=>f.tickets).map(t=>[t.id,t]));
  if(calm){RUN.clear();swap(m);noticed();return}
  const jobs=[], before=new Set(M.live.map(t=>t.id)), R=M.release, Q=m.release, on=R&&Q&&R.feature===Q.feature;
  for(const t of M.live){
    const n=next.get(t.id); if(!n?.live&&!n?.done){jobs.push(rideDown(t));continue}
    if(n.done&&!t.done) jobs.push(merge(t).then(()=>{n.pulse=now()}));
    else if(n.live&&(n.back>t.back||n.stage!==t.stage||doing(n,m.decisions)[0]!==doing(t)[0])) jobs.push(handOver(t,n,m.decisions));
  }
  if(on&&(Q.step!==R.step||releaser(Q,m.decisions)[0]!==releaser(R)[0])) jobs.push(releaseOn(Q,m.decisions)); else if(R&&!on) jobs.push(releaseDown());
  const top=mainDecisions()[0]; if(top&&!m.decisions.some(d=>d.id===top.id)){to('dec:'+top.id+'.line',0,800);jobs.push(sleep(820))}   // answered: its line draws back
  await Promise.all(jobs); RUN.clear();
  const grew=m.today>M.today; bump=grew; swap(m); bump=false; noticed();
  const came=M.live.filter(t=>!before.has(t.id)).map(rideUp); if(Q&&!on) came.push(releaseUp()); await Promise.all(came);
}
/* the ticket goes to whoever has it next, at their step */
async function pass(t,stage,[kind,pose],o={}){
  const key='tok:'+t.id, a=t.relay?t.relay.b||t.relay.a:doing(t)[0], from=t.relay?t.relay.end:markOf(t);
  if(a===kind&&t.stage===stage) return;
  RUN.delete(t.relay); const r=t.relay=relay({id:t.id,a,b:kind===a?null:kind,s0:t.stage,s1:stage,pose,from,mark:o.mark,end:o.end,x:geo.sx,h:geo.robot,notes:a==='review'&&o.notes?.length?o.notes:null});
  const turns=!geo.phone&&(stage===3)!==(t.stage===3); if(turns) to(key+'.txt',0,300,val(key+'.txt',1));   // at Merge the words are on the other side
  render(); await sleep(r.go);
  if(o.lap){Object.assign(t,o.lap);to(key+'.r',1,r.walk,0);render()}             // the way back draws itself under the walker
  if(turns){set(key+'.f',stage===3?1:0);to(key+'.txt',1,400,0)}
  await sleep(r.len-r.go);
  Object.assign(t,{stage,holder:kind==='fresh'?'build':kind,health:null,why:null,odd:null},o.then); set(key+'.u',stage); set(key+'.r',0); r.done=true; render();
}
async function handOver(t,n,decisions){
  t.runs=n.runs;                                                   // whoever comes up now already has the right tool
  const next=doing(n,decisions), then={}; for(const k of ['stuck','held','note','fix','architect','fresh','back','cf','round','src','since','helper','holder','kind','health','healthSince','late','why','say','odd']) then[k]=n[k];
  if(n.back>t.back){
    const from=n.src===1?1:2;                                    // checks: the builder brings it back. Review: the Reviewer does
    if(t.stage!==from) await pass(t,from,[from===1?builderOf(t):'review','hold'],{end:''});
    const notes=from===2?list(t.readers).filter(r=>r.state==='problem').map(r=>r.subject):[];     // whoever found a problem brings it back
    if(n.stage===0) await pass(t,0,next,{notes,mark:'red',end:markOf(n),lap:{src:n.src,back:n.back,cf:n.cf},then});
    else {await pass(t,0,[builderOf(n),'work'],{notes,mark:'red',lap:{src:n.src,back:n.back,cf:n.cf}}); await pass(t,n.stage,next,{end:markOf(n),then})}
  }else await pass(t,n.stage,next,{mark:n.stage===3&&t.stage<3?'ok':undefined,end:markOf(n),then});
}
async function merge(t){
  t.stuck=t.held=t.note=t.health=t.why=t.odd=null; if(t.stage<3){if(t.stage<2&&t.kind!=='setup') await pass(t,2,['review','hold'],{end:''}); await pass(t,3,['manage','cheer'],{mark:'ok',then:{since:Date.now(),fix:false,architect:false}})}
  t.fix=t.architect=false; RUN.delete(t.relay); t.relay=null; t.glad=true; t.tag=['Passed','good']; render(); await sleep(900); t.tag=null; render(); t.rang=false;
  to('tok:'+t.id+'.p',1,2600,0); await sleep(2620); t.out=true; to('tok:'+t.id+'.gone',1,600,0); await sleep(620);
}
/* taken off the line without being finished */
async function rideDown(t){
  const key='tok:'+t.id, [a,pose]=doing(t), r=t.relay=relay({id:t.id,a,b:null,s0:t.stage,s1:t.stage,pose,from:markOf(t),x:geo.sx,h:geo.robot,leave:true}); to(key+'.txt',0,500,1); render(); await sleep(r.len);
  to(key+'.gone',1,500,0); await sleep(520);
}
async function rideUp(t){
  const [b,pose]=doing(t), r=t.relay=relay({id:t.id,a:null,b,s0:t.stage,s1:t.stage,pose,from:markOf(t),x:geo.sx,h:geo.robot}); render(); await sleep(r.len);
  RUN.delete(r); r.done=true; t.relay=null; render();
}
/* the finished feature moves on along the release line in the same way */
async function releaseOn(Q,decisions){
  const R=M.release, a=releaser(R)[0], [b,pose]=releaser(Q,decisions), r=M.relay=relay({id:R.feature,a,b:a===b?null:b,s0:R.step,s1:Q.step,pose,x:geo.rel.X,h:geo.relH});
  render(); await sleep(r.len); set('rel.u',Q.step);
}
async function releaseDown(){
  const R=M.release, [a,pose]=releaser(R), r=M.relay=relay({id:R.feature,a,b:null,s0:R.step,s1:R.step,pose,x:geo.rel.X,h:geo.relH,leave:true}); render(); await sleep(r.len);
}
async function releaseUp(){
  const {feature,step}=M.release, [b,pose]=releaser(M.release), r=M.relay=relay({id:feature,a:null,b,s0:step,s1:step,pose,x:geo.rel.X,h:geo.relH}); set('rel.u',step); render(); await sleep(r.len);
  RUN.delete(r); M.relay=null; render();
}

/* ================================================================ SINCE YOU LOOKED
   After ten minutes hidden, or with no one at the page: what changed, once. */
const AWAY=6e5; let lastSeen=Date.now(), seenThen=null;
const remember=()=>{seenThen={at:Date.now(),back:Object.fromEntries(M.live.map(t=>[t.id,t.back])),stuck:M.live.filter(t=>t.stuck).map(t=>t.id)};try{localStorage['crewSeen:'+M.project]=JSON.stringify(seenThen)}catch{}};
const absent=()=>document.hidden||Date.now()-lastSeen>AWAY;
function noticed(){if(!absent()&&!away) remember()}
function here(){
  const was=Math.min(lastSeen,seenThen?.at??lastSeen), gone=Date.now()-lastSeen>AWAY; lastSeen=Date.now();
  if(gone&&M&&seenThen) sum(seenThen,was);
}
function sum(then,was){
  fresh.clear();
  for(const t of M.live){if(t.stuck&&!then.stuck.includes(t.id)) fresh.set(t.id,'stuck'); else if(t.back>(then.back[t.id]||0)) fresh.set(t.id,'back')}
  const n=k=>[...fresh.values()].filter(x=>x===k).length, a={for:span(was),merged:M.merges.filter(x=>x>was).length,back:n('back'),stuck:n('stuck'),dec:M.decisions.filter(d=>d.since>was).length};
  if(a.merged||a.back||a.stuck||a.dec){away=a;render()}
}
function seenAll(){away=null;fresh.clear();remember();render()}
for(const e of ['pointermove','keydown','pointerdown']) addEventListener(e,here,{passive:true});
document.addEventListener('visibilitychange',()=>{if(document.hidden){if(!away)lastSeen=Date.now()}else{here();stir()}});

/* ================================================================ ADDRESS AND KEYS */
function keepAddress(push){const h='#'+page+(opened&&page==='project'?'/'+opened:'');if(location.hash!==h)history[push?'pushState':'replaceState'](null,'',h)}
function openAddress(){
  const [v,f]=location.hash.slice(1).split('/'), into=v==='project'&&innerWidth>=700&&innerHeight>=500;
  finish(); pop.hidden=true; page=into?'project':'now'; opened=into?f||null:null;
  set('seg',into?1:0); render(); hideNow(into); $('#dial').hidden=!into; if(into) drawDial(true);
}
reduce.addEventListener('change',()=>{if(M)render()});
addEventListener('popstate',()=>{if(M)openAddress()});
addEventListener('keydown',e=>{if(!M||e.metaKey||e.ctrlKey||e.altKey)return;const k=e.key.toLowerCase();if(k==='n')go('now');if(k==='p')go('project');if(k==='escape'){if(!pop.hidden)pop.hidden=true;else if(page==='project')dial.escape()}});
addEventListener('click',()=>pop.hidden=true);
let rz;addEventListener('resize',()=>{cancelAnimationFrame(rz);rz=requestAnimationFrame(()=>{if(!M)return;finish();snap=true;pop.hidden=true;render();if(geo.phone&&page==='project'){page='now';hideNow(false);$('#dial').hidden=true;render()}snap=false;if(page==='project')drawDial(true)})});

/* ================================================================ DETAILS AND TIPS */
function detail(ev,title,facts,btns,who){
  ev.stopPropagation(); if(afar) btns=btns.filter(([name,to])=>typeof to==='string'||name==='Close'||(name==='In project'&&!geo.phone));
  pop.innerHTML=`${who?'<span class="who"></span>':''}<h3>${esc(title)}</h3>${facts.map(f=>`<p>${esc(f)}</p>`).join('')}<div class="do">${btns.map(([name,to])=>typeof to==='string'&&/^https:\/\//.test(to)?`<a href="${esc(to)}" target="_blank" rel="noopener">${name}</a>`:`<button>${name}</button>`).join('')}</div>`;
  Robots.unmount(face); if(who){pop.firstChild.append(face);mount(face,{...who,h:64,flip:false,still:true})}
  pop.hidden=false; const r=ev.currentTarget.getBoundingClientRect(), b=pop.getBoundingClientRect();
  pop.style.left=clamp(r.left,12,innerWidth-b.width-12)+'px';
  pop.style.top=(r.bottom+b.height+40<innerHeight?r.bottom+10:Math.max(12,r.top-b.height-10))+'px';
  const act=btns.filter(([,to])=>typeof to==='function'); pop.querySelectorAll('button').forEach((x,i)=>x.onclick=e=>{e.stopPropagation();pop.hidden=true;act[i][1]()});
  pop.querySelector('button')?.focus({preventScroll:true});
}
const face=document.createElement('div'); face.className='robot';
const tip=$('#tip');
function stopUnder(ev){
  if(!M||page!=='now'||moving||geo.phone) return null;
  const b=stage.getBoundingClientRect(),x=ev.clientX-b.left,y=ev.clientY-b.top; let best=null,bd=14;
  for(const f of geo.on) for(const t of f.tickets){if(!t.b)continue;const g=stopAt(t),dx=Math.abs(g.nx-x),dy=Math.abs(g.ny-y);if(dy<13&&dx<bd){bd=dx;best=t}}
  return best;
}
function showTip(ev){
  const one=Inspectors.under(ev.target);
  if(one){tip.hidden=false;tip.innerHTML=`<b>${esc(one.name)}</b><span>${esc(one.says)}</span>`;const r=ev.target.closest('.mini').getBoundingClientRect();tip.style.left=clamp(r.left+r.width/2-tip.offsetWidth/2,8,innerWidth-tip.offsetWidth-8)+'px';tip.style.top=r.bottom+10+'px';return null}
  const t=ev.target.closest('.tok,.call,#pop')?null:stopUnder(ev); tip.hidden=!t; if(!t) return null;
  const w=t.after.filter(a=>!a.done), n=t.done?0:unlocks(t);
  tip.innerHTML=`<b>${esc(t.title)}</b><span>${t.codedBy?'Code by '+esc(t.codedBy)+' · ':''}${t.checkedBy?'Review by '+esc(t.checkedBy)+' · ':''}${t.done?'Finished':t.live?esc(t.health==='stale'?fare('stale',t.healthSince):t.stuck||M.stages[t.stage]+(FARE[t.health]?', '+fare(t.health,t.healthSince).toLowerCase():'')):t.wait?'Waiting for you':t.held?esc(t.held):w.length?'After '+esc(w[0].title):'Ready'}${n?', holds up '+n:''}</span>`;
  tip.style.left=clamp(ev.clientX-tip.offsetWidth/2,8,innerWidth-tip.offsetWidth-8)+'px'; tip.style.top=(ev.clientY-tip.offsetHeight-16)+'px'; return t;
}
stage.addEventListener('pointermove',e=>{if(e.pointerType!=='touch')showTip(e)}); stage.addEventListener('pointerleave',()=>tip.hidden=true);

/* two short tones for a new decision, when the bell is on */
let audio;
function chime(){try{audio??=new AudioContext();const t=audio.currentTime;[660,880].forEach((f,i)=>{const o=audio.createOscillator(),g=audio.createGain();o.frequency.value=f;g.gain.setValueAtTime(.001,t+i*.16);g.gain.exponentialRampToValueAtTime(.12,t+i*.16+.02);g.gain.exponentialRampToValueAtTime(.001,t+i*.16+.4);o.connect(g).connect(audio.destination);o.start(t+i*.16);o.stop(t+i*.16+.45)})}catch{}}
function ring(){if(callMe) chime()}

/* ================================================================ START */
const root=$('#dial').attachShadow({mode:'open'});
root.innerHTML='<link rel="stylesheet" href="dial.css"><div id="stage"><svg id="art"></svg><div id="page"></div><div id="pop" hidden></div></div><div id="tip" hidden></div>';
dial=makeDial(root,{open:x=>{opened=x;drawDial();keepAddress(true)},chat:id=>openStale({id})});
setInterval(()=>{if(M&&!busyTweens()) render()},3e4);      // the times keep counting
poll();

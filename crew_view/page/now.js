/* =============================================================== MODEL */
const $=q=>document.querySelector(q), stage=$('#stage'), pop=$('#pop');
const reduce=matchMedia('(prefers-reduced-motion:reduce)');
let M, snap=true, geo={};
const now=()=>performance.now();
const esc=t=>String(t).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const span=since=>{if(!since)return '';const m=Math.floor((Date.now()-since)/6e4);return m<1?'now':m<60?m+' min':Math.floor(m/60)+' h'+(m%60?' '+m%60+' min':'')};
const since=at=>{if(!at)return '';const m=(Date.now()-at)/6e4,d=Math.floor(m/1440);return m<1?'just now':d<1?span(at).replace(/ \d+ min$/,m<60?'$&':'')+' ago':d===1?'yesterday':d+' days ago'};
const BOTS=['owner','design','plan','manage','build','review','release','watch'], list=v=>Array.isArray(v)?v:[], text=v=>typeof v==='string'&&v.trim()?v.trim():null, cap=x=>x?x[0].toUpperCase()+x.slice(1):'';
/* steps the page has its own words and places for. Any other is told in the words that came with it */
const KNOWN=new Set(['not_started','building','waiting_review','in_review','fixing','with_architect','rebuilding','passed','designing','planning','plan_waiting','ready_for_staging','on_staging','approved','released','announcing','undone','next_milestone','live','finished','dropped','merged','cancelled','cancelling']);
/* how a piece of work is doing. `why` = what it waits for */
const fares=(o,shut)=>({health:['working','quiet','stale','waiting','paused'].includes(o.health)?o.health:null,healthSince:o.healthSince||null,late:!!o.late,why:shut&&o.health!=='paused'?null:text(o.wait),say:text(o.say),odd:o.step&&!KNOWN.has(o.step)?cap(text(o.say)||'In a step this page doesn’t know'):null});
/* "Working, 24 min", "Quiet for 12 min", "Stale for 40 min", "Paused for 40 min" */
const FARE={working:['Working',', '],quiet:['Quiet',' for '],stale:['Stale',' for '],paused:['Paused',' for ']};
const fare=(h,at)=>{const [w,join]=FARE[h], s=span(at);return !s||s==='now'?w:w+join+s};
/* held on purpose: why, and for how long. Never red, and it asks nothing of anybody */
const paused=x=>'Paused'+(x.why?': '+x.why:''), pausedFor=(at,late)=>[span(at).replace('now','just now'),late===true?'longer than planned':late].filter(Boolean).join(', '), pausedAll=x=>[paused(x),pausedFor(x.healthSince,x.late)].join(', ');
/* the server's picture, with each ticket joined to its feature and its place on the line. What's missing gets a calm default */
function read(p){
  const shut=p.state==='stopped'||p.state==='wrapping_up';                          // the header gives that reason, once
  const m={...p,state:p.state||'unknown',hosted:p.hosted!==false,bots:p.bots||{},decisions:list(p.decisions).map(d=>({...d,holds:list(d.holds),n:d.n||0,by:BOTS.includes(d.by)?d.by:'owner'})),queue:list(p.queue),latest:list(p.latest),merges:list(p.merges),down:list(p.down),upkeep:p.upkeep||{done:0,open:0},
    crews:Object.fromEntries(BOTS.map(k=>[k,p.crews?.[k]||'on'])),features:list(p.features).map(f=>{const F={...f,...fares(f,shut)};F.tickets=list(f.tickets).map(t=>({...t,after:list(t.after),f:F}));return F}),live:[]};
  const all=new Map(m.features.flatMap(f=>f.tickets).map(t=>[t.id,t])), wait=new Set(m.decisions.flatMap(d=>d.holds));
  m.stale=shut?[]:list(p.stale).filter(x=>x&&x.id);
  for(const t of all.values()){t.after=t.after.map(k=>all.get(k)).filter(Boolean);t.wait=wait.has(t.id)}
  for(const l of list(p.live)){const t=all.get(l.id);if(t){
    Object.assign(t,l,fares(l,shut),{live:true,wait:wait.has(t.id),stage:Number.isInteger(l.stage)?clamp(l.stage,0,3):0,back:l.back||0,cf:l.cf||0,readers:list(l.readers).filter(r=>r&&Inspectors.WHO[r.subject]).map(r=>({...r,state:Inspectors.SAYS[r.state]?r.state:'working',says:text(r.says)}))});m.live.push(t);
    if(t.health==='stale'){t.stuck=t.stuck||t.odd||(CHAT[t.holder]?'With the '+CHAT[t.holder]:'Nothing has moved');t.helper=null;t.since=t.healthSince||t.since}}}      // stale stands on the red plate, as stuck does
  if(p.release){const f=m.features.find(f=>f.name===p.release.feature)||{}, k=p.release.step;
    m.release={...p.release,step:Number.isInteger(k)?clamp(k,0,m.hosted?3:2):0,health:f.health||null,healthSince:f.healthSince,late:f.late,why:f.why,id:f.slug&&m.stale.find(s=>isThis(s,f))?.id,say:Number.isInteger(k)?null:cap(text(p.release.say)||f.odd)}}
  else m.release=null;
  m.stages=['Build','Check','Review','Merge']; return m;
}
/* the entry in the list of stale things that belongs to a ticket or a feature. The server opens the chat of whoever has it */
const isThis=(s,x)=>s.id===(x.slug??x.id)||!x.slug&&String(s.id).endsWith('/'+x.id);
const staleOf=x=>x&&M.stale.find(s=>isThis(s,x)), resting=()=>M.state==='stopped';
const openStale=s=>open_('stale',s.id);
const failed=t=>t.back-(t.cf||0);                                // failed reviews. A failed check isn't a round
const roundOf=t=>{const r=t.round||failed(t)+1;return r>M.rounds?'last try':'round '+r+' of '+M.rounds};
const mainDecisions=()=>[...M.decisions].sort((a,b)=>(b.kind==='Incident')-(a.kind==='Incident')||b.n-a.n||a.since-b.since);
const isHeld=f=>M.decisions.some(d=>d.feature===f.name&&!d.at);
const blocked=t=>!t.done&&!t.live&&(!!t.held||t.wait||t.after.some(a=>!a.done));
/* everything that can't finish until this one does */
const unlocks=t=>{const s=new Set(),go=x=>{for(const f of M.features)for(const o of f.tickets)if(!o.done&&!s.has(o)&&o.after.includes(x)){s.add(o);go(o)}};go(t);return s.size};
/* what starts when a place opens, and why the rest can't */
function upNext(){const out=[];for(const f of M.features)for(const t of f.tickets){if(t.done||t.live||t.wait)continue;const w=t.after.filter(a=>!a.done);
  if(!w.length) out.push({t,why:t.held?t.held:M.crews.build!=='on'||shut()?'Waits for crew':t.f.name+', ready',go:!t.held,rank:t.held?1:0}); else if(w.length===1&&w[0].live) out.push({t,why:'After '+w[0].title,rank:2})}
  out.sort((a,b)=>a.rank-b.rank);const seenF=new Set();return out.filter(x=>{if(x.rank===2&&seenF.has(x.t.f.name))return false;if(x.rank===2)seenF.add(x.t.f.name);return true})}
const shut=()=>M.state==='stopped'||M.state==='wrapping_up';      // nothing new starts
const doneIn=f=>f.tickets.filter(t=>t.done).length;
const lanes=()=>[...M.live].sort((a,b)=>M.features.indexOf(a.f)-M.features.indexOf(b.f)||a.f.tickets.indexOf(a)-b.f.tickets.indexOf(b));
/* a source that can't be read: which steps it feeds, and how old its news is */
const FEEDS={Orca:i=>i===0,GitHub:i=>i>0,'the ledger':()=>true,'the plans':()=>false,Linear:()=>false,Codeburn:()=>false};
const gone=src=>M.down.find(d=>d.source===src), staleAt=i=>M.down.find(d=>(FEEDS[d.source]||(()=>true))(i));
const old=d=>d.since?span(d.since).replace('now','1 min')+' old':'not read yet';

/* ============================================================== TWEENS */
const V=new Map(), ease=t=>t<.5?4*t*t*t:1-Math.pow(-2*t+2,3)/2, lerp=(a,b,t)=>a+(b-a)*t, clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
function val(k,or=0){const a=V.get(k);if(!a)return or;const t=a.d?Math.min(1,(now()-a.t0)/a.d):1;return lerp(a.a,a.b,ease(t))}
function to(k,b,d=900,from){
  const a=V.get(k); if(a&&a.b===b&&from===undefined) return;
  if(snap||reduce.matches) d=0;
  V.set(k,{a:from??(a?val(k):b),b,t0:now(),d:a||from!==undefined?d:0}); stir();
}
const set=(k,b)=>V.set(k,{a:b,b,t0:0,d:0});
let dirty=true, stopT0=0, stopD=0;
const busyTweens=()=>{const n=now();if(n-stopT0<stopD+60)return true;for(const a of V.values())if(n-a.t0<a.d+60)return true;for(const r of RUN)if(n-r.t0<r.len+60)return true;return false};

const asking=t=>M.decisions.some(d=>d.ticket===t.id);
const builderOf=t=>t.kind==='setup'?'release':t.fresh?'fresh':'build';      // Release does the set-up tickets
/* who has the ticket, and what they're doing */
function doing(t,decisions=M.decisions){
  const b=builderOf(t);
  const d=decisions.find(d=>d.ticket===t.id); if(d) return [d.by,resting()?'rest':'work'];   // whoever asks. The Product Owner has the ? sign up
  const who=t.architect?'plan':t.holder==='build'?b:BOTS.includes(t.holder)?t.holder:[b,b,'review','manage'][t.stage];   // the Project Manager merges
  if(t.held||resting()||t.health==='paused') return [who,'rest'];
  if(t.stuck) return [who,'stuck'];
  if(t.health==='quiet') return [who,'stand'];                      // no sign of life: it puts its work down
  if(M.state==='wrapping_up'&&t.health!=='working') return [who,'rest'];
  if(t.architect) return [who,'work'];
  if(t.stage===1||t.stage===3||t.note||t.health==='waiting') return [who,'hold'];   // the checks run by themselves; the builder waits with them
  return [who,'work'];
}
const markOf=t=>t.fix?'red':t.stage===3?'ok':'';
/* what a robot runs on: level 0 1 2 = how strong (it holds a better tool), ai = whose mark is on its shoulder, says = in words.
   A ticket's own builder and Reviewer go by the ticket, everyone else by their job */
const runsOn=(id,kind)=>{const k=kind==='fresh'?'build':kind,t=M.live.find(t=>t.id===id);return t?.runs?.[k]||M.runs?.[k]||{}};
const runOf=(id,kind)=>{const {level=0,ai=''}=runsOn(id,kind);return {level,ai}};
/* there are three robots for each job, and a rare fourth (D-069). A ticket keeps the ones it met, and tickets on screen together get different ones */
const met=new Map();
function sibling(id,kind){
  const key=kind+'|'+id; let v=met.get(key);
  if(v===undefined){const taken=M.live.filter(t=>t.id!==id&&doing(t)[0]===kind).map(t=>met.get(kind+'|'+t.id)).filter(v=>v!==undefined);v=Robots.pick(id,kind,taken);met.set(key,v)}
  return v;
}

/* ============================================================== RELAY
   Work is handed over. The one who has it walks along the line to the next step. The next one rides up through a hatch in the track,
   turns, and takes the clipboard hand to hand. Then the first rides down. On the same step the first only makes room.
   A relay is a set of times. Where everyone is follows from them on every frame. */
const RUN=new Set(), LIFT=900, HATCH=220;
function relay({id,a,b,s0,s1,pose,from='',mark=from,end=mark,x,h,leave,notes}){
  const u=h/200, same=s0===s1, gap=a&&b?((notes?Inspectors.hand.x:Math.abs(Robots.hand(a,sibling(id,a),'hold').x))+Math.abs(Robots.hand(b,sibling(id,b),'take').x)+22)*u:0;
  const X=x(s1), x0=x(s0), dir=same?-1:Math.sign(X-x0), xe=X-dir*gap, D=Math.abs(xe-x0);
  const r={leave,notes,seats:notes?.map(k=>N.get('ins:'+id)?._minis?.get(k)?._x||0),id,a,b,s0,s1,pose,from,mark,end,h,X,x0,xe,D,dir,same,t0:now()};
  r.go=!a?0:mark!==from?900:380;                                      // stops working, takes up the clipboard; a new mark is shown first
  r.walk=!a||D<1?0:clamp(D/(h*2.5)*1000,650,4200); r.there=r.go+r.walk;
  r.rise=!b?0:!a?80+HATCH:Math.max(HATCH,r.there-(same?60:LIFT*.55)); r.up=b?r.rise+LIFT:r.there;
  r.give=a&&b?Math.max(r.there,r.up)+260:r.up; r.took=a&&b?r.give+520:r.give;
  r.sink=leave?HATCH:r.took+420; r.len=a&&(b||leave)?r.sink+LIFT+HATCH:r.took+(b?HATCH:260); RUN.add(r); return r;
}
/* an even walk with a soft start and stop */
const stroll=(q,d)=>{if(d<=0||q>=d)return 1;if(q<=0)return 0;const r=Math.min(d/2,420),v=1/(d-r),e=q=>v*(q*q/(2*r));return q<r?e(q):q<d-r?v*(q-r/2):1-e(d-q)};
const soft=t=>{t=clamp(t,0,1);return t*t*t*(t*(6*t-15)+10)};
function drawRelay(r,y,deep){
  const q=now()-r.t0, {a,b,X,x0,xe,dir,h}=r, u=h/200, g=stroll(q-r.go,r.walk), ax=lerp(x0,xe,g), left=xe<x0, face=X<xe, give=soft((q-r.give)/(r.took-r.give));
  const ea=a&&N.get('bot:'+r.id+':'+a), eb=b&&N.get('bot:'+r.id+':'+b), c=N.get('clip:'+r.id), mark=q<r.go*.45?r.from:r.mark;
  if(r.notes){                                                         // the red inspectors run it over; the Reviewer stays behind and goes down
    const go=soft((q-r.sink)/LIFT), was=soft((q-r.go-250)/LIFT), n=r.notes.length;
    r.notes.forEach((k,i)=>{const e=N.get('run:'+r.id+':'+k);if(!e)return;const behind=i*Math.min(.3,.75/n)*h;Inspectors.courier(e,k,{h,running:q<r.there,flip:left});
      place(e,ax-(left?-behind:behind)+(r.seats[i]-(left?behind:-behind))*(1-soft(q/r.go)),y);e.style.clipPath=go>0?`inset(-200px -60px ${-deep}px -60px)`:'';e.firstChild.style.transform=`translateY(${(go*(h*.75+deep)).toFixed(1)}px)`;e.style.opacity=go>=1?0:1});
    hatch(xe+(n-1)*Math.min(.3,.75/n)*h/2,y,h*(.6+.25*(n-1)),deep,clamp(Math.min(q-r.sink+HATCH,r.sink+LIFT+HATCH-q)/HATCH,0,1));
    if(ea)stand(ea,{busy:true,x:x0,y,h,deep,sink:was,mark:r.from,flip:false,pose:q<r.go?ea._in._o?.pose||'stand':'stand'});
    hatch(x0,y,h,deep,clamp(Math.min(q-r.go-250+HATCH,r.go+250+LIFT+HATCH-q)/HATCH,0,1));
  }else if(ea){
    const walking=q>=r.go&&q<r.there, after=b?q>=r.give:q>=r.there, sink=b||r.leave?soft((q-r.sink)/LIFT):0;
    stand(ea,{busy:true,x:ax,y,h,deep,sink,mark:after&&!b?r.end:mark,flip:q<r.go?ea._flip&&!r.same:walking?left:!after||b?b?face:left:false,travel:g*r.D,pose:r.leave?r.pose:walking?'walk':after?b?'stand':r.pose:'hold'});
    if(b||r.leave) hatch(xe,y,h,deep,clamp(Math.min(q-r.sink+HATCH,r.sink+LIFT+HATCH-q)/HATCH,0,1));
  }
  if(eb){
    stand(eb,{busy:true,x:X,y,h,deep,sink:1-soft((q-r.rise)/LIFT),mark:r.end,flip:!!a&&q<r.took&&face,pose:q<r.up-200?'stand':a&&q<r.took?'take':q<r.took+(a?500:0)?'hold':r.pose});
    hatch(X,y,h,deep,clamp(Math.min(q-r.rise+HATCH,r.up+HATCH-q)/HATCH,0,1));
  }
  if(c){                                                               // between two hands it belongs to neither
    const on=ea&&eb&&q>=r.give&&q<r.took; c.style.visibility=on?'':'hidden';
    if(on){const p=r.notes?{x:Inspectors.hand.x*(face?1:-1),y:Inspectors.hand.y,r:8}:Robots.hand(a,sibling(r.id,a),'hold',face), s=Robots.hand(b,sibling(r.id,b),'take',face), k=r.mark+theme.bg, size_=100*u; if(c._m!==k){c.innerHTML=`<svg viewBox="-50 -50 100 100" width="100%" height="100%" overflow="visible" aria-hidden="true">${Robots.board(r.mark)}</svg>`;c._m=k}
      size(c,size_,size_); c.style.transform=`translate(${(lerp(ax+p.x*u,X+s.x*u,give)-size_/2).toFixed(2)}px,${(y+lerp(p.y,s.y,give)*u-size_/2).toFixed(2)}px) rotate(${lerp(p.r,s.r,give).toFixed(2)}deg)`}
  }
  /* how far the ticket has got, and where its words are: ahead of the walker going on, behind the walker coming back */
  const behind=r.s1===3&&dir>0&&!geo.phone&&r.id!==M.release?.feature;       // at Merge there is no room ahead
  const words=!a?X:behind?lerp(ax,X,b?soft((q-r.sink-LIFT*.55)/600):1):r.same||dir<0?lerp(Math.max(X,ax),X,soft((q-r.sink-LIFT*.55)/600)):lerp(x0,X,stroll(q-r.go,r.walk*.8));
  return {at:!a||r.same?X:b?lerp(ax,X,give):ax,words};
}
/* the trap in the track: open(0..1) wide */
const traps=[], hatch=(x,y,h,deep,open)=>{if(open>0)traps.push([x,y,h,deep,soft(open)])};
/* one robot, its feet on the line at x,y. sink 1 = down below, out of sight */
function stand(e,{x,y,h,pose,mark='',flip=false,travel,sink=0,deep=0,o=1,k=1,busy,fun=false}){
  const w=h*.9; if(!busy){const d=Math.min(2,devicePixelRatio||1);x=Math.round((x-w*k/2)*d)/d+w*k/2;y=Math.round((y-h*k)*d)/d+h*k}   // at rest on whole pixels, so it's sharp
  if(e._w!==w){e._w=w;size(e,w,h)} place(e,x-w*k/2,y-h*k,k);
  e.style.opacity=sink>=1?0:o; e.style.clipPath=sink>0?`inset(-80% -60% ${-deep/k}px -60%)`:'';
  e._in.style.transform=sink>0?`translateY(${(sink*(h*(e._run?.level?1.7:1.36)+deep/k)).toFixed(2)}px)`:''; e._flip=flip; e._x=x; e._y=y; e._sink=sink; e._k=k;
  mount(e._in,{kind:e._kind,v:e._v,...e._run,pose,h,mark,flip,travel,still:page!=='now'&&!moving,fun:fun&&page==='now'});
}
/* its place in the page. Kept as long as the job is this robot's, so it never starts over */
function robotNode(id,kind,title,click){
  const e=node('bot:'+id+':'+kind,'div','bot','',click); if(!e._in){e._in=document.createElement('div');e._in.className='robot';e.append(e._in);e._kind=kind;e._v=sibling(id,kind)}
  const runs=runsOn(id,kind).says; e._run=runOf(id,kind); e.title=[title,runs&&'Runs on '+runs].filter(Boolean).join('. '); return e;
}
const relayNodes=r=>{for(const w of [r.a,r.b]) if(w) robotNode(r.id,w).style.pointerEvents='none';for(const k of r.notes||[])node('run:'+r.id+':'+k,'div','ins');if(r.a&&r.b)node('clip:'+r.id,'div','clip','')};
/* a robot that sits in a piece of markup: the piece may be written again, the robot stays */
const seats=new Map();
function seat(key,slot,o){let e=seats.get(key);if(!e){e=document.createElement('div');e.className='robot';seats.set(key,e)}e._seen=seen;if(e.parentNode!==slot)slot.append(e);mount(e,o)}

/* how much room a robot takes, with everything it holds, through a whole loop: for every ten units of height from the feet up,
   how far it reaches to each side. Found once for each robot and pose, on a small picture */
const mount=(el,o)=>{el._o=o;Robots.mount(el,o)};
const outlines=new Map(), sheet=document.createElement('canvas'); sheet.width=100; sheet.height=112;
function outline(kind,v,pose,flip=false,level=0,PHASES=16){
  const key=kind+v+pose+level+'.'+PHASES; let b=outlines.get(key);
  if(!b){
    const z=.3, g=sheet.getContext('2d',{willReadFrequently:true}), mode=choice==='auto'?nightfall.matches?'dark':'light':choice; b=[];
    for(let i=0;i<PHASES;i++){CREW_UID=0;const a=Robots.sketch(CREW[kind][v].draw(pose,{...THEMES[mode],mode,small:true,mark:'',level,phase:(i+.3)/PHASES,ms:7000,run:0}),g,100,112,z);
      for(let y=0;y<112;y++)for(let x=0;x<100;x++)if(a[(y*100+x)*4+3]>50){const r=Math.max(0,Math.floor((106-y)/z/10)),q=b[r]??=[99,-99];q[0]=Math.min(q[0],(x-50)/z);q[1]=Math.max(q[1],(x-49)/z)}}
    outlines.set(key,b);
  }
  return flip?b.map(q=>[-q[1],-q[0]]):b;
}
/* how high it reaches (px above the feet) between two places, seen from where it stands */
function reachUp(b,h,x0,x1){const u=h/200;for(let r=b.length-1;r>=0;r--)if(b[r]&&b[r][1]*u>x0&&b[r][0]*u<x1)return (r+1)*10*u;return 0}
/* how far it reaches to the right (1) or left (-1), up to `top` px above the feet */
const reachOut=(b,h,side,top=1e9)=>{let m=0;b.forEach((q,r)=>{if(q&&r*10*h/200<top)m=Math.max(m,side>0?q[1]:-q[0])});return m*h/200};

/* ============================================================== ROWS
   Robots are as large as the room allows, and no robot covers a word. In turn: the words of a lap step aside, laps move closer to
   their line, the row that needs it gets more room, its feature's name (which also stands at the end of the line) goes, and only
   then do the robots get smaller. */
/* the Reviewer's inspectors stand beside it while it reviews. Not on the red plate of a stuck ticket */
const watched=t=>t.readers?.length&&!t.stuck&&!t.architect&&t.stage===2&&doing(t)[0]==='review'&&(!t.relay||t.relay.done)?t.readers:null;
const standing=t=>{const r=t.relay; return r&&!r.done&&!r.leave?[r.b||r.a,r.pose,r.s1]:[...doing(t),t.stage]};
/* all have read and somebody found something: the Reviewer checks it at its desk */
const poseOf=t=>{const does=doing(t)[1], crew=does==='work'&&!asking(t)&&watched(t);return crew&&Inspectors.checks(crew)?'check':does};
/* a ticket that is stuck keeps its place, so its words may have to be smaller */
function fit(t,X,bh,tx){const {s,fx}=geo,k=geo.k,w=t.tw+20*s,room=fx-24*s-X-tx,S=clamp(room/w,Math.min(1,k),k);return {S,dx:Math.max(0,w*S-room)}}
const lapWords=t=>{const {s,k,phone}=geo,fs=phone?15:Math.max(15,15.5*s*Math.min(1.14,k)),txt='Sent back '+t.back+'×',fr=t.fresh?'Fresh eyes':'';U.font=font(600,fs);const tw=U.measureText(txt).width;return {fs,txt,fr,tw,w:tw+(fr?U.measureText(fr).width+14*s:0)}};
function rows(fl,{room,h,floor,lh}){
  const {s,k,ta,tb,tg,sx,top,sh,lw,body}=geo, n=fl.length, rail=lw*Math.sqrt(k), gap=3*s, low=Math.max(tb+tg/2+4*s,15*s)*k, A=body-5*s-(top+27*s), cut=new Set(), deep=new Set();
  const high=Math.max(geo.ro,(tb+tg/2)*k+12*s*Math.min(1.14,k)), h0=h, busy=!snap&&geo.robot&&fl.some(t=>t.relay&&!t.relay.done);
  /* flat: with many tickets the facts stand beside the title, so that the robots keep their size */
  let flat=busy&&!!geo.flat, wide, roMin, ro0, q, D, U0, last; const levels=()=>{wide=flat?tg/2+14*s:high;roMin=flat?wide:low;ro0=wide}; levels();      // wide: the lap's words fit under the ticket's
  if(busy) h=floor=geo.robot;                       // no change of size while someone walks
  const beside=(t,tx)=>(standing(t)[2]===3?sx(3)-geo.pad:geo.fx-14*s-sx(standing(t)[2]))-tx;       // from its robot to the features
  const look=(t,i)=>{
    const [kind,does,st]=standing(t), lv=runOf(t.id,kind).level, b=outline(kind,sibling(t.id,kind),does,false,lv), left=st===3, side=left?-1:1, up=(ta+tg/2)*k;
    let X=sx(st), S=k; const tx0=Math.max(h*.56,reachOut(b,h,side,up)+2*s)+6*s*k, o={b,X0:X,boxes:[]};
    if(t.stuck&&!left){const f=fit(t,X,h,tx0);S=f.S;X-=f.dx}
    const crew=watched(t); let more=0;
    if(crew){const mh=Inspectors.tall(h), at=Inspectors.found(crew)?outline(kind,sibling(t.id,kind),'check',false,lv):b, l=Math.max(h*.42,reachOut(b,h,-1,mh)+2*s,reachOut(at,h,-1,mh)+2*s), r=Math.max(h*.42,reachOut(at,h,1,mh)+2*s), low=Math.max(mh+5*s,(ta+tg/2)*k+2*s); more=Math.max(0,r+Inspectors.room(crew.length,h)+8*s-tx0);
      o.ins={left:l,right:r,low}; o.boxes.push({x0:X-l-Inspectors.room(Math.max(3,crew.length),h),x1:X-h*.4,y0:-h*.98,y1:0});
      if(!flat&&crew.some(x=>x.state==='problem'))o.boxes.push({x0:X+r,x1:X+r+320*s,y0:-low-Math.max(22,24*s),y1:-low})}
    const tx=tx0+more; o.tx=tx;
    const span=w=>left?[X-tx-w,X-tx]:[X+tx,X+tx+w], T=(ta+tg/2)*S;
    if(t.stuck){const a=span((t.tw+13*s)*S), y=-T-7*s*S;o.top=y;o.boxes.push({x0:left?a[0]:X-h*.56-4*s,x1:left?X+h*.56+4*s:a[1],y0:y,y1:-T+(t.thh+8*s)*S})}
    else if(flat){const a=span(Math.min(beside(t,tx)/S,t.tt+14*s+t.mw)*S);o.top=-T;o.boxes.push({x0:a[0],x1:a[1],y0:-T,y1:-tg/2*S})}
    else{const a=span(t.tt*S),c=span((t.mw-(cut.has(t)?t.fw:0))*S);o.top=-T;o.boxes.push({x0:a[0],x1:a[1],y0:-T,y1:-tg/2*S},{x0:c[0],x1:c[1],y0:tg/2*S,y1:(tg/2+tb)*S,meta:t})}
    return o;
  };
  /* the words of the lap: where they always were, unless the next row's robot stands there */
  const lap=(t,o,z,nx)=>{
    const {w,fs}=lapWords(t), ro=deep.has(t)?wide:ro0, src=t.src??2, st=standing(t)[2], m=13*s, c=h*.42, near=nx&&standing(nx)[2];
    let x=src===1?sx(1)-w-26*s:st===1?(sx(0)+sx(1)-w)/2:clamp(sx(src-1)+(sx(src)-sx(src-1)-h*.5-w)/2,sx(src-1)+(near===src-1?c:m),Math.max(sx(src-1)+m,sx(src)-w-(near===src?c:m)));
    /* not under the ticket's own words when the lap is close to them, and not behind the next row's robot */
    const no=[], own=o.boxes.find(b=>b.meta); if(own&&ro-fs*.7<own.y1)no.push([own.x0-6*s,own.x1+6*s]);
    if(z){const bar=z.b.filter((q,r)=>q&&r*10>90),u=h/200; no.push([z.X0+Math.min(...bar.map(q=>q[0]))*u-7*s,z.X0+Math.max(...bar.map(q=>q[1]))*u+7*s]); if(nx.stuck)no.push([z.boxes[0].x0-7*s,z.boxes[0].x1+7*s])}
    const free=p=>no.every(([a,e])=>p>=e-.1||p+w<=a+.1);
    if(!free(x)){let best=null; for(const m of [13*s,5*s])if(best===null)for(let j=0;j<src;j++)for(const p of [...no.flatMap(([a,e])=>[e,a-w]),sx(j)+m,sx(j+1)-w-m]){if(p<sx(j)+m-.1||p+w>sx(j+1)-m+.1||!free(p))continue;if(best===null||Math.abs(p-x)<Math.abs(best-x))best=p} if(best!==null)x=best;else o.tight=true}
    o.lx=x; o.ro=ro; o.boxes.push({x0:x,x1:x+w,y0:ro-fs*.6,y1:ro+fs*.6});
  };
  for(;;){
    q=fl.map(look); fl.forEach((t,i)=>{if(t.back)lap(t,q[i],q[i+1],fl[i+1])}); D=[]; const why=[];
    for(let i=0;i<n-1;i++){const z=q[i+1]; let d=rail*1.7+h*1.15, w=null;   // clear of the line above, too
      for(const b of q[i].boxes){
        const up=reachUp(z.b,h,b.x0-5*s-z.X0,b.x1+5*s-z.X0); if(up&&b.y1+up+rail/2+gap>d){d=b.y1+up+rail/2+gap;w=b.meta}
        for(const a of z.boxes)if(a.x0<b.x1+4*s&&b.x0<a.x1+4*s&&a.y0<0&&b.y1-a.y0+1.5*s>d){d=b.y1-a.y0+1.5*s;w=null}}
      D.push(d);why.push(w)}
    U0=Math.max(q[0]?Math.max(q[0].b.length*10,232)*h/200+rail/2:0,q[0]?-q[0].top:0); last=n?Math.max(...q[n-1].boxes.map(b=>b.y1)):0;
    const full=U0+last+D.reduce((a,b)=>a+b,0)>A, i=q.findIndex((o,i)=>o.tight&&!deep.has(fl[i]));
    if(i>=0){deep.add(fl[i]);continue}                                                               // no place for its words: this lap hangs lower
    if(!full) break;
    if(ro0>roMin+.5){ro0=roMin;continue}
    const w=why.map((t,i)=>[D[i],t]).filter(x=>x[1]&&x[1].fw&&!cut.has(x[1])).sort((a,b)=>b[0]-a[0])[0]; if(w){cut.add(w[1]);continue}
    if(h>floor){h*=.96;if(h>46*s||flat||busy)continue}
    if(flat||busy||n<3) break;
    flat=true;h=Math.min(70*s,lh*.95);floor=34*s;cut.clear();deep.clear();levels();
  }
  geo.flat=flat;
  geo.robot=Math.round(h);
  fl.forEach((t,i)=>{const key='tok:'+t.id,e=t.node; t.ins=q[i].ins; to(key+'.tx',q[i].tx); to(key+'.ro',q[i].ro??ro0); if(q[i].lx!==undefined){const said=t.back+'|'+t.fresh;if(e._said===said)to(key+'.lx',q[i].lx);else set(key+'.lx',q[i].lx);e._said=said} if(cut.has(t)){e.classList.add('short');e._c+=' short'} if(flat&&!t.stuck){e.classList.add('flat');e._c+=' flat';const nm=e.querySelector('.nm'),more=t.tt-nm.offsetWidth;let left=beside(t,q[i].tx)/k-t.mw-16*s-more;if(left<nm.scrollWidth&&t.fw){e.classList.add('short');e._c+=' short';left+=t.fw}
    const rd=e.querySelector('.rd'),least=Math.min(nm.scrollWidth,150*s);if(left<least&&rd){left+=rd.offsetWidth+11*s;e.classList.add('brief');e._c+=' brief'}
    if(left<Math.min(least,110*s)){const mm=e.querySelector('.mm');left+=mm.offsetWidth+11*s;e.classList.add('bare');e._c+=' bare'}      // still no room: only the time stays
    const b=e._m.querySelector(':scope>b');if(left<60*s&&b)b.style.maxWidth=Math.floor(Math.max(34*s,b.offsetWidth-60*s+left))+'px';
    e.style.setProperty('--tw',Math.ceil(Math.max(60*s,left))+'px')} if(flat||cut.has(t))t.tw=e._t.offsetWidth});
  /* as even as possible */
  const free=A-U0-last; let a=0,b=lh; for(let j=0;j<30;j++){const m=(a+b)/2;if(D.reduce((x,d)=>x+Math.max(d,m),0)<=free)a=m;else b=m}
  const used=D.reduce((x,d)=>x+Math.max(d,a),0), squeeze=used>free?free/used:1; let y=top+27*s+U0+Math.max(0,free-used)/2;
  return fl.map((t,i)=>{const at=y;y+=Math.max(D[i]||0,a)*squeeze;return at});
}

/* every ticket's line bends towards its feature on the right. The words end before the first line that crosses them */
function clearOfLines(fl,ys){
  const {s,k,ta,tb,tg,lw,fx,sx}=geo, ways=fl.map((t,i)=>branch(ys[i],t.f.nyT)), air=lw*Math.sqrt(k)/2+7*s;
  const end=(y0,y1)=>{let x=fx-14*s; for(const w of ways)for(let i=1;i<w.length;i++){const [a,b]=[w[i-1],w[i]], lo=Math.max(y0,Math.min(a[1],b[1])), hi=Math.min(y1,Math.max(a[1],b[1])); if(lo>hi)continue;
    const at=y=>a[1]===b[1]?a[0]:lerp(a[0],b[0],(y-a[1])/(b[1]-a[1])); x=Math.min(x,Math.min(at(lo),at(hi))-air)} return x};
  fl.forEach((t,i)=>{
    const st=standing(t)[2], e=t.node; if(t.stuck||st===3) return;
    const y=ys[i], x=sx(st)+V.get('tok:'+t.id+'.tx').b, room=(y0,y1)=>Math.max(0,end(y+y0*k,y+y1*k)-x)/k, title=e.querySelector('.t'), nm=title.querySelector('.nm');
    const a=room(-ta-tg/2,-tg/2); if(title.offsetWidth>a) e.style.setProperty('--tw',Math.floor(Math.max(60*s,a-title.offsetWidth+nm.offsetWidth))+'px');
    const b=room(tg/2,tg/2+tb), over=()=>e._m.offsetWidth-10-b, drop=c=>{if(over()>0&&!e.classList.contains(c)){e.classList.add(c);e._c+=' '+c}};
    if(over()>0&&e.querySelector('.now')) drop('brief');
    if(over()>0&&e.querySelector('.rd')){const f=e.querySelector('.fnn');if(f)f.style.maxWidth=Math.floor(Math.max(30*s,f.offsetWidth-over()))+'px';drop('brief')}      // first a shorter name, then no round: never half a word
    if(over()>0){const cut=e.querySelector('.pause .cut')||e.querySelector('.mm'), left=cut.offsetWidth-over(); if(left<80*s&&cut.className==='mm')drop('bare'); else cut.style.maxWidth=Math.floor(Math.max(34*s,left))+'px'}
    t.tw=e._t.offsetWidth; t.tt=title.offsetWidth; t.mw=e._m.offsetWidth-10;
  });
}

/* =========================================================== DOM NODES */
const N=new Map(); let seen;
function node(key,tag,cls,html,click){
  let e=N.get(key);
  if(!e){e=document.createElement(tag);N.set(key,e);(/^(proj|views|crews|status|clear|dec:)/.test(key)?stage:$('#body')).append(e)}
  if(e._c!==cls){e.className='abs '+cls;e._c=cls}
  if(e._h!==html){e.innerHTML=html;e._h=html}
  e.onclick=click||null; seen.add(key); return e;
}
const place=(e,x,y,k=1)=>{e.style.transform=`translate(${x.toFixed(2)}px,${y.toFixed(2)}px)${k===1?'':` scale(${k.toFixed(4)})`}`};
const fade=(e,o)=>{o=clamp(o,0,1);e.style.opacity=o;e.style.visibility=o<.02?'hidden':'';e.style.pointerEvents=o<.6?'none':''};
const size=(e,w,h)=>{e.style.width=w+'px';e.style.height=h===undefined?'':h+'px'};
const DOOR=`<svg class="door" viewBox="0 0 16 16"><path d="M2 3.500h12v7.500H7.500L4.500 14v-3H2z" fill="none" stroke="currentColor" stroke-width="1.800" stroke-linejoin="round"/></svg>`;
const BELL=`<svg viewBox="0 0 20 20"><path d="M4 14V9a6 6 0 0 1 12 0v5l1.500 1.500h-15zM8 17.500h4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
const HELD=`<svg class="pz" viewBox="0 0 16 16"><path d="M5 2.500v11M11 2.500v11" stroke="currentColor" stroke-width="3.600" stroke-linecap="round"/></svg>`;
let callMe=false, bump=false, away=null; try{callMe=!!localStorage.crewBell}catch{}
const fresh=new Map();   // tickets that changed while nobody looked
const OK=`<svg viewBox="0 0 24 24"><g fill="none" stroke="var(--go)" stroke-width="2.800"><circle cx="12" cy="12" r="10"/><path d="M7.300 12.300l3.300 3.300 6-6.800"/></g></svg>`;
const REST=`<svg viewBox="0 0 24 24"><g fill="none" stroke="var(--ink2)" stroke-width="2.800" stroke-linecap="round"><circle cx="12" cy="12" r="10"/><path d="M9.300 8.300v7.400M14.700 8.300v7.400"/></g></svg>`;
const ALARM=`<svg viewBox="0 0 24 24"><path d="M12 1.500 22.500 12 12 22.500 1.500 12z" fill="var(--stop)"/><path d="M12 7v6M12 16.500v.1" stroke="var(--onStop)" stroke-width="2.800" stroke-linecap="round"/></svg>`;
/* follow the Mac, always light, always dark */
const LOOKS={auto:['Auto','M10 3.500a6.500 6.500 0 0 1 0 13z',1],light:['Light','M10 .8v2M10 17.200v2M.8 10h2M17.200 10h2M3.500 3.500l1.400 1.400M15.100 15.100l1.400 1.400M3.500 16.500l1.400-1.400M15.100 4.900l1.400-1.400',0],dark:['Dark','M14.500 12.800A6.300 6.300 0 0 1 7.200 5.500a6.300 6.300 0 1 0 7.300 7.300z',2]};
const lookIcon=([,d,k])=>`<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${k===2?'':`<circle cx="10" cy="10" r="${k?6.5:3.6}"/>`}<path d="${d}" ${k===1?'fill="currentColor" stroke="none"':''}/></svg>`;
/* one button for each kind of card. Each opens the card in Orca's Needs you list */
const ACT={Design:'See the design',Decide:'Answer',Approve:'See the plan','Try it':'Try it on staging','Quick fix':'See the fix','Set up':'See the steps',Incident:'What happened',Security:'See the alert'};
/* who has the feature at each step. The one who asks you to try it has its sign up only while the question is open */
const releaser=(R,decisions=M.decisions)=>{
  const [who,pose]=R.undoing?['release',R.undoing==='done'?'stand':'work']:R.step===2?['release',R.proven?'work':'hold']:R.step!==1?['watch','work']:(d=>[d?d.by:'owner',d?'work':'stand'])(decisions.find(d=>d.at==='rel'));
  return [who,resting()||R.health==='paused'?'rest':R.health==='stale'?'stuck':R.health==='quiet'?'stand':pose];
};
/* an app without a live version ends at Finished. "Going live" is only said once there's proof of it */
const releaseSteps=()=>M.hosted?['Staging','You try it',M.release?.step===2&&!M.release.proven?'Approved':'Going live','Watch','Live']:['Staging','You try it','Finished'];
const releaseWords=R=>{
  if(R.undoing) return [R.undoing==='done'?'Undone, working again':'Something broke',''];
  if(resting()&&R.step!==1) return ['Stopped','rest'];
  if(R.health==='stale') return [fare('stale',R.healthSince),'red'];
  if(R.health==='paused') return [pausedAll(R),'pause'];
  if(R.say) return [R.say,'']; if(R.why&&R.step!==1) return [cap(R.why),''];
  if(R.health==='quiet') return [fare('quiet',R.healthSince),''];
  if(R.step===3){const m=(M.watch||0)-Math.floor((Date.now()-R.since)/6e4);return [m>0?'Watching, '+m+' min left':'Watch time is over','']}
  const [a,b]=[['Monitor is trying it',''],['Ready for you','you'],[!M.hosted?'Finished':R.proven?'Release is putting it live':'Approved, not live yet','']][R.step], s=span(R.since); return [a+(s&&s!=='now'?', '+s:''),b];
};

/* ============================================================== LAYOUT */
const CHAT={owner:'Product Owner',design:'Designer',plan:'Architect',manage:'Project Manager',build:'Builder',review:'Reviewer',release:'Release',watch:'Monitor'};
/* all eight, in the order work passes through them. A crew with nothing to do is only its figure.
   Beside its name: how long it has been working. What it's on is under that, unless it has gone quiet or stale */
function crews(mute,drop=0){
  const go=t=>!t.stuck&&!t.held&&!t.architect&&!asking(t)&&(!t.health||t.health==='working'), b=M.live.filter(t=>t.stage===0&&t.kind!=='setup'&&go(t)).length, r=M.live.filter(t=>t.stage===2&&go(t)&&!t.note).length, su=M.live.filter(t=>t.kind==='setup'&&go(t)).length, ar=M.live.filter(t=>t.architect).length, R=M.release;
  const st=q=>{const n=M.live.filter(t=>t.stuck&&!t.helper&&t.health!=='stale'&&q(t)).length;return n?n+' stuck':''};
  const task={owner:M.decisions.some(d=>d.by==='owner')&&'Asks you',design:M.design&&'On '+M.design,plan:ar?'Unsticking '+ar:M.plan&&'On '+M.plan,build:b&&b+' of '+M.buildMax+' working',review:r&&r+' working',
    release:R&&!R.undoing&&R.step===2&&M.hosted?R.proven?'Going live':'Not live yet':su?'Setting up':'',watch:R?.undoing==='now'||M.incident&&!R?.undoing?'Raised it':R&&R.step===0?'On staging':R&&R.step===3?'Watching live':''};
  const all=BOTS.map(k=>{
    const c={k,name:CHAT[k],text:task[k]||'',time:'',bad:'',red:false,pose:'rest',fixed:true}, sw=M.crews[k], bot=M.bots[k]||{};
    if(resting()) return {...c,text:'',tip:'The crew has stopped'};
    if(k==='build') c.bad=st(t=>t.stage<2); if(k==='review') c.bad=st(t=>t.stage>1);
    if(k==='build'&&gone('Orca')) return {...c,text:old(gone('Orca')),bad:''};
    if(sw!=='on') return {...c,text:(sw==='paused'?'Paused':'Off')+(k==='build'&&b?', '+b+' finishing':''),paused:sw==='paused'};
    c.fixed=false; const h=FARE[bot.state]?fare(bot.state,bot.since):'';
    if(bot.state==='paused') Object.assign(c,{text:h,paused:true});
    else if(bot.state==='stale'||bot.state==='quiet') Object.assign(c,{text:h,red:bot.state==='stale',pose:bot.state==='stale'?'stuck':'stand',fixed:bot.state==='stale'});
    else{if(bot.state==='working'){if(c.text){const t=span(bot.since);c.time=t==='now'?'':t}else c.text=h} if(c.text||k==='manage'||k==='owner')c.pose='stand'}
    if(!c.text&&c.bad){c.text='Idle'}
    c.busy=bot.state==='working'&&!c.bad&&!M.decisions.some(d=>d.by===k); c.tip=h; return c});
  /* when the bar is full, these keep only their robot, in this order. What's stale always keeps its words */
  for(const k of ['manage','owner','design','plan','watch','release','review','build']){if(!mute)break;const c=all.find(c=>c.k===k);if(c.text&&!c.fixed){c.muted=true;mute--}}
  if(mute) for(const c of all) if(c.red) c.text='Stale';
  /* and in a very narrow window those with nothing to do step out, then the rest. What's stale stays */
  for(const idle of [true,false]) for(let i=all.length-1;i>=0&&drop>0;i--) if((all[i].pose==='rest')===idle&&!all[i].red){all.splice(i,1);drop--}
  return crews.now=all;
}
const say=(text)=>{const e=$('#toast');e.textContent=text;e.hidden=false;clearTimeout(say.t);say.t=setTimeout(()=>e.hidden=true,2200)};
/* a click asks the server to open one thing in Orca. The server knows which chat that is */
async function open_(what,name){
  if(afar){say('Chats open on your Mac');return}
  say('Opening Orca'); let error='Crew view isn’t running';
  try{error=(await (await fetch('open',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({what,name})})).json()).error}catch{}
  if(error) say(error);
}
const openCrew=k=>open_('crew',k), openCard=d=>open_('card',d.id), openBuilder=t=>open_('builder',t.id);
const openFor=t=>asking(t)?openCard(M.decisions.find(d=>d.ticket===t.id)):staleOf(t)?openStale(staleOf(t)):(k=>k==='build'||k==='fresh'?openBuilder(t):k==='review'?open_('reviewer',t.id):openCrew(k))(doing(t)[0]);
const CHIP={quick:'Quick fix',setup:'Set-up',bug:'Bug'};
/* a small button that lies over the words it belongs to, because those are a button themselves */
const chatButton=(key,click,about)=>{const e=node("chat:"+key,"button",key.startsWith("tok:")?"chat onred":"chat",DOOR+'Open chat',ev=>{ev.stopPropagation();click()});e.title='Open the chat about '+about+' in Orca';return e};
/* everything stale, oldest first, each with its chat */
function staleList(ev){const q=M.stale;if(q.length===1){openStale(q[0]);return}
  detail(ev,q.length+' stale',[],[]); pop.querySelector('.do').innerHTML=q.slice(0,6).map(x=>`<div class="late1"><span><b>${esc(text(x.what)||x.id)}</b><small>${esc([BOTS.includes(x.holder)?CHAT[x.holder]:'',fare('stale',x.since).toLowerCase()].filter(Boolean).join(', '))}</small></span><button>Open chat</button></div>`).join('');
  pop.querySelectorAll('button').forEach((b,i)=>b.onclick=e=>{e.stopPropagation();pop.hidden=true;openStale(q[i])}); pop.querySelector('button').focus({preventScroll:true})}
function render(){
  seen=new Set();
  const W=innerWidth, H=innerHeight, phone=W<700||H<500, s=phone?1:clamp(Math.min(W/1440,H/900),.8,1.6), pad=phone?18:30*s;
  document.body.classList.toggle('phone',phone); const root=document.documentElement.style; root.setProperty('--s',s);
  const fl=lanes(), n=fl.length, nd=M.decisions.length, stuck=fl.filter(t=>t.stuck).length, B=H, lw=phone?8:11*s;
  const f1=Math.max(16,19*s), f2=Math.max(15,15.5*s), ta=Math.round(f1*1.22), tb=Math.round(f2*1.22), tg=lw+(phone?5:5*s);
  root.setProperty('--a',ta+'px'); root.setProperty('--b',tb+'px'); root.setProperty('--g',tg+'px');
  geo={W,H,phone,s,pad,fl,lw,f1,f2,ta,tb,tg};

  /* top bar */
  const h1=node('proj','div','','<span id="project">'+esc(M.project)+'</span>');
  const pn=h1.firstChild; pn.style.fontSize=pn.style.maxWidth=''; let pw=140*s; if(!phone){h1.style.width='max-content'; const w=pn.offsetWidth; if(w>pw){pw=Math.min(w+14*s,236*s);if(w>pw-14*s)pn.style.fontSize=Math.max(17,28*s*(pw-14*s)/w)+'px'}pn.style.maxWidth=pw-14*s+'px'}
  const off=M.down[0], state={stopped:'Crew stopped',wrapping_up:'Wrapping up'}[M.state], broken=text(M.ledger_problem), money=n=>'$'+n.toLocaleString('en-US');
  const sta=node('status','div','',`<div id="status"><button class="bell" aria-pressed="${callMe}" title="Call me when something needs me" aria-label="Call me">${BELL}</button><button class="look" title="Colours: ${LOOKS[choice][0]}${choice==='auto'?', like this Mac':''}" aria-label="Colours: ${LOOKS[choice][0]}">${lookIcon(LOOKS[choice])}</button><span><b class="live${off?' off':state?' rest':''}" title="${esc(M.down.map(d=>d.why).join('. '))}">${!off?state||'Live':M.down.length>1?M.down.length+' sources off':off.source==='crew view'?'Not connected':'Can’t read '+esc(off.source)}</b>${broken?'<button class="gap" title="One line of the crew’s record can’t be read">Gap in the record</button>':`<span class="sub money">${M.spend==null?'Spend not known':money(M.spend)+' this month'}</span>`}</span></div>`);
  if(broken) sta.querySelector('.gap').onclick=ev=>detail(ev,'One line of the crew’s record can’t be read',[broken],[['Close',()=>{}]]);
  sta.querySelector('.bell').onclick=()=>{callMe=!callMe;try{localStorage.crewBell=callMe?1:''}catch{}if(callMe)chime();render()};
  sta.querySelector('.look').onclick=()=>recolour({auto:'light',light:'dark',dark:'auto'}[choice]);
  const vs=node('views','div','',`<div id="views"><div class="seg" role="group" aria-label="View"><button data-v="now" aria-pressed="${page==='now'}">Now</button><button data-v="project" aria-pressed="${page==='project'}">Project</button><i></i></div></div>`);
  vs.onclick=e=>{const v=e.target.dataset.v; if(v) go(v)};
  const dials=phone||W>=1000; if(dials) seatMac(phone?vs.firstChild:sta.firstChild,phone?null:sta.firstChild.lastChild); else macButton.remove();
  geo.seg=[...vs.querySelectorAll('.seg button')].map(b=>[b.offsetLeft,b.offsetWidth]); geo.segBar=vs.querySelector('.seg i');
  const stw=phone?230:(off?276:228)*s+(s<.95?20:0)+(dials?Math.max(94,90*s):0), crewW=phone?W-2*pad:W-2*pad-stw-6*s-pw-152*s-(s<.95?20:0); let cr;
  for(let mute=0;mute<17;mute++){cr=node('crews','div','','<div id="crews">'+crews(Math.min(mute,8),mute-8).map(c=>{const said=c.text&&!c.muted, on=c.pose!=='rest';
      return `<button class="crew${said?'':on?' idle on':' idle'}" data-k="${c.k}" title="${CHAT[c.k]}. ${esc(runsOn('',c.k).says?'Runs on '+runsOn('',c.k).says+'. ':'')}${esc(c.tip?c.tip+'. ':said||on?'':'Has nothing to do. ')}${c.red?'Open its chat about this':'Open '+CHAT[c.k]} in Orca"><span class="face"></span>${said||phone?`<span><b>${c.name}${c.time?`<i class="for">${c.time}</i>`:''}${DOOR}</b><span class="sub${c.red?' bad':''}">${c.paused?HELD:''}${esc(c.text||(resting()?'Resting':'Idle'))}${c.bad?`, <span class="bad">${c.bad}</span>`:''}</span></span>`:''}</button>`}).join('')+'</div>');
    size(cr,crewW,phone?180:42*s); const bar=cr.firstChild; if(phone||bar.lastChild.offsetLeft+bar.lastChild.offsetWidth-bar.firstChild.offsetLeft<=crewW) break}
  cr.querySelectorAll('.crew').forEach(b=>{const c=crews.now.find(c=>c.k===b.dataset.k);seat('crew:'+c.k,b.firstChild,{kind:c.k,v:Robots.bar(c.k),...runOf('',c.k),...(c.pose==='stuck'?{level:0}:{}),pose:c.pose,fun:c.busy,h:Math.round(phone?44:Math.max(32,39*s)),still:true})});
  cr.onclick=e=>{const b=e.target.closest('.crew'), k=b?.dataset.k, s=k&&crews.now.find(c=>c.k===k).red&&M.stale.find(s=>(s.holder||s.crew)===k);if(s)openStale(s);else if(k)openCrew(k)};
  size(h1,phone?110:pw,42*s); place(h1,pad,phone?10:12*s);
  size(vs,phone?W-2*pad:560*s); place(vs,phone?pad:pad+pw+2*s,phone?50:12*s);
  const head=phone?100:64*s;

  /* needs you */
  const decs=mainDecisions(), more=nd-1, cards=gone('the ledger')||gone('crew view'), news=cards||off;
  let bandH=nd?(phone?(decs[0].suggest?210:188):128*s):(phone?M.paused&&!M.stale.length?150:M.paused?190:84:64*s); const rowH=44;
  /* an incident nobody made a card for stands in the same place, in red */
  const alarm=M.incident&&!M.decisions.some(d=>d.kind==='Incident')&&M.incident, blind=cards&&!cards.since, late=M.stale.length;
  const alarmWords=alarm&&[cap(text(alarm.say))||'The crew is on it',span(alarm.since)].filter(Boolean).join(', ');
  if(!nd){
    const calm=state?{stopped:'The crew has stopped',wrapping_up:'The crew is wrapping up'}[M.state]:'Nothing needs you';
    const tags=(news?`<span class="tag old">${news.since?'As of '+span(news.since).replace('now','a moment')+' ago':esc(news.why)}</span>`:'')+(alarm?`<span class="tag red">${esc(alarmWords)}</span>`:state?'<span class="tag">Nothing needs you</span>':'')
      +(late?`<button class="tag bad" data-k="stale">${late===1?esc(text(M.stale[0].what)||'Something')+', '+fare('stale',M.stale[0].since).toLowerCase():late+' stale'}</button>`:'')+(stuck-fl.filter(t=>t.health==='stale').length>0?`<button class="tag bad" data-k="stuck">${stuck-fl.filter(t=>t.health==='stale').length} stuck</button>`:'');
    const c=node('clear','div','',`<div id="clear"${alarm?' class="alarm"':''}>${blind?'':alarm?ALARM:state?REST:OK}<span>${blind?'Can’t tell what needs you':alarm?esc(text(alarm.title)||'Something broke'):calm}</span>${tags||'<span class="tag">Nothing stuck</span>'}${M.paused&&!state?`<span class="tag pause">${HELD}${esc(pausedAll({why:text(M.paused.why),healthSince:M.paused.since,late:M.paused.late}))}</span>`:''}</div>`);
    c.querySelectorAll('button').forEach(b=>b.onclick=ev=>b.dataset.k==='stuck'?find(fl.find(t=>t.stuck&&t.health!=='stale')):staleList(ev)); size(c,W-2*pad,bandH); place(c,pad,head)}
  const dg=26*s, cs=Math.max(1,Math.ceil(more/3)), mw=phone||!more?W-2*pad:(W-2*pad)*(cs>1?.55:.69), rs=Math.ceil(more/cs), qw=(W-2*pad-mw-dg*cs)/cs, qh=Math.min(38*s,(bandH-6*s)/Math.max(1,rs)), q0=bandH-10*s-qh*rs;
  geo.decs=decs.map((d,i)=>{
    const key='dec:'+d.id, w=d.n, who=CHAT[d.by], small=i>0, last=small&&(phone?i===nd-1:(i-1)%rs===rs-1);
    const e=node(key,small?'button':'div',small?'call small'+(last?' last':''):'call'+(d.kind==='Incident'?' alarm'+(M.release?.undoing==='done'?' over':''):'')+(more?' multi':'')+(cs>1?' slimmer':''),small?`<h2>${esc(d.title)}</h2><span class="sub">${w?w+(cs>1&&!phone?'':' waiting'):esc(d.kind)}</span>${DOOR}`
      :`<button class="who" title="Open ${who} in Orca" aria-label="Open ${who} in Orca"></button><div class="main"><span class="kind"><em>${esc(d.kind)}</em><span class="by">${esc(d.note||who+' asks')}</span>${d.suggest?`<span>Recommends <b>${esc(d.suggest)}</b></span>`:''}</span><h2>${esc(d.title)}</h2></div>
      <div class="wait">${w?`<b>${w}</b>`:''}<span>${esc(d.what)}${d.what?'<br>':''} ${span(d.since)==='now'?'just now':span(d.since)}</span></div>${afar?'<span class="act">Answer on your Mac</span>':`<button class="act">${ACT[d.kind]||'Open'}</button>`}`);
    if(!small&&!phone){const h=e.querySelector('h2');h.style.fontSize='';const has=h.clientWidth,wants=h.scrollWidth;if(wants>has+1)h.style.fontSize=Math.max(.5,has/wants*.99)*parseFloat(getComputedStyle(h).fontSize)+'px'}      // a long question in smaller letters
    if(small) e.onclick=()=>openCard(d); else {seat(key,e.querySelector('.who'),{kind:d.by,...runOf(d.ticket,d.by),v:sibling(d.at==='rel'&&M.release?M.release.feature:d.ticket||d.id,d.by),pose:d.kind==='Incident'&&d.note?'stand':'work',h:Math.round(phone?82:(cs>1?74:92)*s)});e.querySelector('.who').onclick=()=>openCrew(d.by);e.querySelector('.act').onclick=()=>openCard(d)}
    const col=Math.floor((i-1)/rs), x=phone||!small?pad:pad+mw+dg+col*(qw+dg), y=phone?(small?head+bandH+6+(i-1)*rowH:head):small?head+q0+((i-1)%rs)*qh:head;
    if(!V.has(key+'.y')&&!snap){to(key+'.y',y,1100,y-(small?20:14*s));to(key+'.line',1,1900,0);ring()} else {to(key+'.y',y);if(!V.has(key+'.line'))set(key+'.line',1)}
    if(phone&&!small){size(e,mw);bandH=Math.max(bandH,e.offsetHeight)}   // a long question takes two rows
    size(e,small?(phone?W-2*pad:qw):mw,small?(phone?rowH:qh):bandH); to(key+'.x',x);
    return {d,key,small,bandH};
  });
  let top=head+(phone?bandH+(more>0?more*rowH+6:0)+18:bandH+(nd?26:18)*s);
  if(alarm&&nd){const h=phone?52:36*s, e=node('alarm','div','',`<div id="alarm">${ALARM}<b>${esc(text(alarm.title)||'Something broke')}</b><span>${esc(alarmWords)}</span></div>`); size(e,W-2*pad-(phone?0:26*s),h); place(e,pad,top-(phone?4:8*s)); top+=h+(phone?10:8*s)}
  /* back after a while: what changed, once */
  if(away){
    const a=away, item=(n,text,k)=>n?`<button data-k="${k}"><b>${n}</b> ${text}</button>`:'';
    const e=node('away','div','',`<div id="away"><b>Since you looked</b><span class="sub">${a.for}</span>${item(a.merged,'merged','merged')}${item(a.back,'sent back','back')}${item(a.stuck,'stuck','stuck')}${item(a.dec,'new for you','dec')}<button class="ok">Got it</button></div>`);
    e.onclick=ev=>{const b=ev.target.closest('button');if(!b)return;const k=b.dataset.k;if(!k){seenAll();return}
      if(k==='merged'){bump=true;render();bump=false}else if(k==='dec'){const c=N.get('dec:'+decs[0]?.id);if(c&&!reduce.matches)c.querySelector('h2').animate([{opacity:1},{opacity:.35},{opacity:1}],{duration:800,iterations:2})}else find(M.live.find(t=>fresh.get(t.id)===k))};
    const h=phone?116:36*s; size(e,phone?W-2*pad:undefined,h); if(!phone)e.style.width='max-content'; place(e,pad,top-(phone?4:8*s)); top+=h+(phone?10:8*s);
  }

  /* one frame for both views: the line runs from the first step to the end of the line, features sit there */
  const bottomH=phone?0:78*s, bottomY=B-bottomH-9*s, featW=phone?W-2*pad:Math.max(262,300*s), fx=phone?pad+8:W-pad-22*s-featW, right=phone?W-pad:fx+featW, NX=phone?0:23*s;
  const x0=pad, X0=phone?0:x0+34*s, X3=fx-Math.max(150,186*s), AT=[0,.355,.622,1], sx=v=>{if(phone)return x0+(W-2*pad)*(v+.5)/4;const i=clamp(Math.floor(v),0,2);return X0+(X3-X0)*lerp(AT[i],AT[i+1],v-i)}, sh=phone?24:36*s, relH=phone?176:122*s, body=bottomY-relH-(phone?0:26*s);
  Object.assign(geo,{top,x0,sx,sh,fx,featW,right,body,bottomY,relH,NX,TX:phone?pad:sx(0),TR:fx});

  /* ---- Now: one line per ticket */
  const l0=top+sh+(phone?12:2*s), room=body-l0, lh=phone?0:Math.min(room/Math.max(1,n),216*s), tightL=lh<74*s, k=phone?1:clamp(lh/(100*s),1,clamp(W/(1000*s),1,1.42));   // large words need a wide window, too
  const rh=phone?54:clamp(lh*.68,36,70*s), need=tb+tg/2;
  const ro=phone?26:Math.max(need+4*s,clamp(lh*.32/k,0,34*s))*k;
  Object.assign(geo,{lh,k,rh,ro}); let ys=[];
  to('top',top); M.stages.forEach((t,i)=>{
    const c=fl.filter(f=>f.stage===i&&!f.out).length, stale=staleAt(i);
    const e=node('st:'+i,'div','station'+(c||stale?'':' none')+(stale?' stale':''),`<span>${t}</span>${stale&&i===3?'':`<em>${stale?old(stale):c}</em>`}`); size(e,phone?(W-2*pad)/4:undefined,sh); e._x=phone?sx(i)-(W-2*pad)/8:sx(i)-9*s;
  });
  fl.forEach((t,i)=>{
    const key='tok:'+t.id, stale=staleAt(t.stage), helped=t.stuck&&t.health!=='stale'&&(t.helper||gone('Orca'));
    t.stale=stale; t.tone=t.stuck&&!helped?'stop':'line';
    const calm=t.health==='paused'&&!asking(t)&&!resting();
    const meta=calm?`<span class="fn">${esc(t.f.name)}</span>`:asking(t)?`<span class="fn">${esc(t.f.name)}</span><b class="lg">Needs your answer</b>`:t.architect?`<span class="fn">${esc(t.f.name)}</span><span class="arch">Architect deciding</span>`:t.odd?`<span class="fn">${esc(t.f.name)}</span><span class="fix cut">${esc(t.odd)}</span>`:t.fix?`<span class="fn">${esc(t.f.name)}</span><span class="fix">Fixing</span>`:`${fl.length<5&&watched(t)?`<span class="rd">${cap(roundOf(t))}</span><span class="now">${Inspectors.stand(t.readers)}</span>`:t.stage===2||failed(t)?`<span class="rd"><i class="fn"><i class="fnn">${esc(t.f.name)}</i>,&nbsp;</i>${roundOf(t)}</span>`:`<span class="fn">${esc(t.f.name)}</span>`}${t.cf&&t.stage<2?`<span>Checks ${Math.min(M.checks,t.cf+1)} of ${M.checks}</span>`:''}${t.note?`<span class="fix cut">${esc(t.note)}</span>`:''}`;
    const late=t.health==='stale', say2=t.odd||t.note, about=calm?`<b class="pause">${HELD}<span class="cut">${esc(paused(t))}</span></b>`:asking(t)?`<b>${span(t.since)}</b>`:resting()||shut()&&t.health==='waiting'?`<b class="hold">${HELD}Stopped</b>`:t.held?`<b class="hold cut">${HELD}${esc(t.held)}</b>`:t.why?`<span class="hold cut">${esc(cap(t.why))}</span><b>${span(t.since)}</b>`:t.health==='working'&&fl.length<5&&watched(t)?`<b class="working">${span(t.healthSince).replace('now','')}</b>`:t.health==='working'||t.health==='quiet'?`<b class="${t.health}">${fare(t.health,t.healthSince)}</b>`:`<b>${span(t.since)}</b>`;
    const e=node(key,'button','tok'+(t.stuck?' stuck':'')+(helped?' helped':'')+(t.held||calm?' held':'')+(calm?' calm':'')+(stale?' stale':'')+(!phone&&lh<66*s?' tight':'')+(found===t.id?' found':'')+(t.flip?' left':''),
      `<span class="plate"></span><span class="txt"><span class="t"><span class="nm">${esc(t.title)}</span>${CHIP[t.kind]?`<i class="chip">${CHIP[t.kind]}</i>`:''}${calm?`<span class="for">${pausedFor(t.healthSince,t.late&&'overdue')}</span>`:''}${!t.stuck&&fresh.get(t.id)?'<i class="new">New</i>':''}</span><span class="m"><span class="mm">${meta}</span>${t.stuck?'':about}${t.stuck&&fresh.get(t.id)?'<i class="new">New</i>':''}</span><span class="flag"><b>${late?fare('stale',t.healthSince):span(t.since)==='now'?'Just stuck':'Stuck '+span(t.since)}</b><small>${esc(t.stuck||'')}${late?'':', '+esc((gone('Orca')?'help unknown':t.helper||'no one on it').toLowerCase())}</small>${late&&!phone?'<span class="go chat">Open chat</span>':''}</span>${t.tag?`<span class="tag ${t.tag[1]||''}">${esc(t.tag[0])}</span>`:''}</span>`,
      ev=>{fresh.delete(t.id); detail(ev,t.title,[t.codedBy?'Code by '+t.codedBy:'',t.checkedBy?'Review by '+t.checkedBy:'',(CHIP[t.kind]?CHIP[t.kind]+' for ':'')+t.f.name+', '+(t.odd?t.odd.toLowerCase():t.fix?'fixing':t.architect?'the Architect is deciding':M.stages[t.stage]+(t.stage===2?', '+roundOf(t):'')),(t.back?'Sent back '+t.back+'×, ':'')+(late?fare('stale',t.healthSince).toLowerCase():(t.stuck?'stuck ':'here ')+span(t.since)),t.stuck?t.stuck+(late?'':', '+(gone('Orca')?'help unknown':t.helper||'no one on it').toLowerCase()):t.held||t.note||'',watched(t)&&t.readers.map(Inspectors.about).join('. ')||'',t.health==='paused'?pausedAll(t):cap(t.why)||(t.health==='working'||t.health==='quiet'?fare(t.health,t.healthSince):''),runsOn(t.id,doing(t)[0]).says?'Runs on '+runsOn(t.id,doing(t)[0]).says:''].filter(Boolean),[[asking(t)?'Open question':late?'Open chat':(k=>k==='build'||k==='fresh'?'Open builder':'Open '+CHAT[k])(doing(t)[0]),()=>openFor(t)],t.stage>1&&t.kind!=='setup'&&['Open builder',()=>openBuilder(t)],t.pr&&['Open PR',t.pr],t.url&&['Open ticket',t.url],!t.f.upkeep&&['In project',()=>go('project',t.f.name)]].filter(Boolean),{kind:doing(t)[0],v:sibling(t.id,doing(t)[0]),...runOf(t.id,doing(t)[0]),pose:doing(t)[1],mark:markOf(t)})});
    /* a very long title ends in dots before it reaches the features */
    t.space=phone?W-2*pad:((t.stage===3?sx(3)-pad:fx-24*s-sx(t.stage))-84*s-(watched(t)?Inspectors.room(t.readers.length+(Inspectors.found(t.readers)?1:0),rh*k)-50*s:0))/k; e.style.setProperty('--tw',Math.round(phone?t.space-14-(CHIP[t.kind]?84:0)-(calm?(t.late?180:90):0):t.stuck?Math.max(230*s,Math.min(t.space-330*s,400*s)):t.space-(CHIP[t.kind]?86*s:0)-(calm?(t.late?185:90)*s:0))+'px');
    e._t=e.querySelector('.txt'); e._p=e.querySelector('.plate'); e._m=e.querySelector('.m'); t.node=e;
    e.querySelectorAll('.mm,.fn,.fnn,.now,.cut,.m>b').forEach(x=>x.style.maxWidth='');      // what an earlier, narrower window cut off
    t.tw=e._t.offsetWidth; t.thh=e._t.offsetHeight; t.tt=e.querySelector('.t').offsetWidth; t.mw=e._m.offsetWidth-10;
    if(!phone&&!t.stuck&&t.mw>t.space+30*s){const f=e.querySelector('.fnn,.mm>.fn');if(f){f.style.maxWidth=Math.max(40,f.offsetWidth-t.mw+t.space+30*s)+'px';t.mw=e._m.offsetWidth-10}else if(e.querySelector('.now')){e.classList.add('brief');e._c+=' brief';t.mw=e._m.offsetWidth-10}}
    if(calm&&!phone){const room=t.stage===3?t.space:fx-24*s-sx(t.stage)-rh*k*.62-20*s, over=()=>e._m.offsetWidth*k-room; if(over()>0){e.classList.add('short');e._c+=' short'}   // the reason gives way before the feature does
      if(over()>0){const cut=e.querySelector('.pause .cut');cut.style.maxWidth=Math.max(90*s,cut.offsetWidth-over()/k)+'px'} t.tw=e._t.offsetWidth;t.mw=e._m.offsetWidth-10}
    t.fw=(e.querySelector('.fn')?.offsetWidth||0)+(e.querySelector('.mm>.fn')?11*s:0);
    if(late&&!phone&&!t.relay){const s=staleOf(t);if(s)chatButton('tok:'+t.id,()=>openStale(s),t.title)}
    if(t.relay) relayNodes(t.relay);
  });
  if(phone){let yy=l0; ys=fl.map(t=>{const y=yy+(t.stuck?2*ta+2*tb+22:t.health==='paused'?t.thh+tg-lw:ta+tb+tg-lw)+rh*1.33+4;yy=y+(t.back?ro+38:26);return y}); Object.assign(geo,{robot:rh,laneEnd:yy,bedBot:yy})}
  else{ys=rows(fl,{room,l0,body,h:rh*k,floor:34*s,lh}); geo.laneEnd=l0+lh*n; geo.bedBot=body}
  to('k',k); to('bh',geo.robot); if(phone)for(const t of fl)to('tok:'+t.id+'.ro',ro); geo.th=ta+tb+tg;
  fl.forEach((t,i)=>{
    const key='tok:'+t.id;
    if(!V.has(key+'.y')&&!snap){to(key+'.in',1,1000,0)}
    to(key+'.y',ys[i]); if(!t.relay||t.relay.done) to(key+'.u',t.stage,1500); if(!phone) to(key+'.f',t.stage===3?1:0,900);
    if(!t.relay||t.relay.done){const kind=doing(t)[0], r=robotNode(t.id,kind,(FARE[t.health]&&!t.stuck?fare(t.health,t.healthSince)+'. ':'')+'Open '+(asking(t)?'the question':CHAT[kind==='fresh'?'build':kind])+' in Orca',()=>openFor(t));r.style.pointerEvents='';t.bot=r}
    /* the inspectors. While the next one is on its way they take their leave */
    const on=watched(t), go=t.relay&&!t.relay.done&&t.relay.s0===2&&N.has('ins:'+t.id);
    if(on||go){
      const e=node('ins:'+t.id,'div','ins',''), h=geo.robot, mh=Inspectors.tall(h), I=t.ins||{left:h*.5,right:h*.55,low:mh+5*s}; e.onclick=ev=>{if(ev.target.closest('.mini'))openFor(t)};
      Inspectors.show(e,t.readers,{h,...I,wide:phone?W-pad-sx(2)-I.right:Math.min(320*s,fx-24*s-sx(2)-I.right),quiet:resting()||t.health==='quiet'||t.health==='paused'||!!t.stale,talk:!geo.flat&&!resting(),clock:()=>t.bot&&Robots.at(t.bot._in),still:snap||page!=='now',leave:go&&(t.relay.notes?'carry':'go')});
    }
  });
  /* ---- features, in both views, always at the end of the line */
  const on=geo.on=M.features.filter(f=>fl.some(t=>t.f===f)||isHeld(f)||!f.upkeep&&M.release?.feature!==f.name&&(f.cancelling||f.undone||!resting()&&(f.health==='stale'||f.health==='paused'&&!M.paused))), nx=upNext();
  {/* in Now each sits level with its own tickets */
    const lo=phone?0:top+sh+20*s, hi=phone?0:body-24*s, sep=phone?62:Math.min(74*s,(hi-lo)/Math.max(1,on.length-1)); let want=on.map(f=>{const y=fl.map((t,i)=>t.f===f?ys[i]:null).filter(v=>v!==null);return y.length?y.reduce((a,b)=>a+b,0)/y.length:null});
    if(phone){on.forEach((f,i)=>f.nyT=geo.bedBot+62+i*sep);geo.featEnd=geo.bedBot+62+on.length*sep-20}
    else{want=want.map((v,i)=>{if(v!==null)return v;const a=want.slice(0,i).filter(x=>x!==null).pop(),b=want.slice(i+1).find(x=>x!==null);return a===undefined&&b===undefined?(lo+hi)/2:a===undefined?b-sep:b===undefined?a+sep:(a+b)/2});
      for(let j=0;j<60;j++) for(let i=0;i<on.length;i++){want[i]=clamp(want[i],lo,hi);if(i&&want[i]-want[i-1]<sep){const d=(sep-want[i]+want[i-1])/2;want[i]+=d;want[i-1]-=d}}
      for(let i=1;i<on.length;i++) want[i]=Math.max(want[i],want[i-1]+Math.min(sep,46*s)); on.forEach((f,i)=>f.nyT=want[i])}
    if(!phone&&on.length&&on.length<4&&n<4&&!nd){const mid=(lo+hi)/2; if(on.length===1)on[0].nyT-=64*s; else on.forEach(f=>f.nyT=mid+(f.nyT-mid)*.46)}   // few tickets: let the lines sweep in together
  }
  if(!phone&&!geo.flat) clearOfLines(fl,ys);
  const cellW=(phone?W-2*pad-16:featW-NX), most=Math.max(1,...on.map(f=>f.tickets.length)), cell=Math.min(20*s,cellW/most); geo.cell=cell;
  const targets=new Map();
  on.forEach((f,i)=>{
    const key='feat:'+f.name, live=fl.filter(t=>t.f===f&&!t.out), dec=decs.filter(d=>d.feature===f.name), wait=dec.length?dec[0].n:0;
    const rest=f.tickets.filter(t=>!live.includes(t)), dn=rest.filter(t=>t.done), left=rest.filter(t=>!t.done).sort((a,b)=>blocked(a)-blocked(b));
    f.main=dec.length&&dec[0]===decs[0];
    /* under the end of its line, when there's room: what else is known about the feature */
    const late=!resting()&&f.health==='stale'&&!live.some(t=>t.health==='stale'), badge=f.cancelling?'Cancelling':f.undone?'Undone':f.kind==='bug'?'Bug':'', airy=phone?false:(on[i+1]?on[i+1].nyT-f.nyT:1e3)>=62*s;
    const told=late?fare('stale',f.healthSince):f.health==='paused'?live.some(t=>t.health==='paused')?'':pausedAll(f):f.odd||(f.undone&&!f.cancelling&&!live.length?'Needs a fix':!dec.length&&cap(f.why)||(f.more?'Another milestone follows':'')), note=airy&&(late||!f.open)?told:'';
    const e=node(key,'button','feat'+(f.open?' open':''),`<span class="row"><span class="n">${esc(f.name)}</span>${badge?`<i class="chip${f.undone&&!f.cancelling?' bad':''}">${badge}</i>`:''}`+(f.open?`<span class="sub st${late?' bad':''}">${note?'':late?fare('stale',f.healthSince):dec[0]?dec[0].kind==='Design'?'Design to see':'Plan to approve':''}</span>`:`<span class="w">${wait?wait+' waiting':''}</span>${f.tickets.length?`<span class="c">${doneIn(f)}<span> / ${f.tickets.length}</span></span>`:''}`)+'</span>'+(note?`<span class="note sub${late?' bad':''}${f.health==='paused'?' cut':''}">${esc(note)}</span>`:''),()=>f.upkeep||f.open?go('project'):go('project',f.name));
    e.title=told; e._row=e.children[0]; e._note=note?e.children[1]:null; f.chat=late&&!phone&&note&&staleOf(f)?chatButton(key,()=>openStale(staleOf(f)),f.name):null; f.nh=phone?56:Math.min(64*s,66*s); to(key+'.ny',f.nyT);
    [...dn,...live,...left].forEach((t,i)=>targets.set(t,{nx:fx+NX+(phone?4:0)+i*cell+cell/2,ny:f.nyT,nr:Math.min(4*s,cell*.33)}));
    f.beads=[dn.length,f.tickets.length];
  });
  {const first=fl.filter(t=>t.stage===0&&!t.pr).length, free=Math.max(0,Math.min(M.buildMax-first,M.prMax-fl.length)), st=M.crews.build, ready=nx.filter(x=>x.go).length;
    const why=gone('Linear')?old(gone('Linear')):shut()?resting()?'Crew stopped':'Nothing new starts':st!=='on'?(st==='paused'?'Paused':'Off'):!free?'All places busy':free+' free, '+(ready?ready+' ready':'none ready'), no=M.refused&&free&&ready&&st==='on'&&!shut();
    let mW=phone?W-2*pad:Math.max(376,418*s); const space=phone?W-2*pad:W-2*pad-mW-40*s, h=phone?0:bottomH;
    const put=(key,q,fill)=>{let e,c=q;for(;;c--){e=node(key,'div','',fill(c));if(phone||!c){break}const o=e.firstChild;o.style.width='max-content';const w=o.offsetWidth;o.style.width='';if(w<=space){mW+=space-w;break}}return e};      // what's left over is for what was merged
    const e=put('next',Math.min(3,nx.length),c=>`<div id="next"><div class="h"><b>Up next</b><span class="sub${st!=='on'||shut()?' off':''}">${(st!=='on'||shut())&&!gone('Linear')?HELD:''}${why}</span></div>${no?`<div class="no" title="${esc(M.refused)}"><b>Not starting yet</b><span class="sub">${esc(M.refused)}</span></div>`:c?`<div class="q">${nx.slice(0,c).map(x=>`<button title="${esc(x.t.title)}" class="n${x.go&&st==='on'&&!shut()?' go':''}"><b>${esc(x.t.title)}</b><span class="sub">${x.why.startsWith('Held')?HELD:''}${esc(x.why)}</span></button>`).join('')}</div>`:''}</div>`);
    e.querySelectorAll('.n').forEach((b,i)=>b.onclick=()=>go('project',nx[i].t.f.name));
    const nextY=phone?geo.featEnd+16+relH:bottomY, nextH=phone?60+Math.min(3,nx.length)*52:h;
    size(e,phone?space:W-2*pad-mW-40*s,h||undefined); place(e,pad,nextY); geo.nextEnd=nextY+nextH; geo.mW=mW}
  /* ---- the release line: one finished feature at a time, on its way to the people who use it */
  {
    const R=M.release, y0=phone?geo.featEnd+14:bottomY-relH-1*s, names=releaseSteps(), end4=names.length-1, X=i=>phone?pad+(W-2*pad)*(i+.5)/(end4+1):lerp(x0+196*s,W-pad-150*s,(end4===4?[0,.27,.52,.74,1]:[0,.5,1])[i]), ly=y0+(phone?124:87*s), bad=R?.undoing, u=R?R.step:-1;
    const h=node('relh','div','',`<div id="rel"><b>Release</b><span class="sub" title="${esc(M.queue.join(', '))}">${M.queue.length?'Next: '+esc(M.queue[0])+(M.queue.length>1?' +'+(M.queue.length-1):''):R?'None waiting':'Nothing finished'}</span></div>`); place(h,pad,y0+(phone?-10:40*s));
    names.forEach((n,i)=>{const e=node('rs:'+i,'div','station rs'+(i===u?' on':'')+(i===end4?' end':''),phone&&i!==u&&i!==end4?'':`<span>${n}</span>`);place(e,X(i)-(phone?16:9*s),y0+(phone?36:0))});
    if(R){
      const [said,tone]=releaseWords(R);
      const fh=Math.round((phone?48:48*s)*[1,.92,.8][M.runs?.release?.level||0]);     // a big flag stays below the names of the steps
      geo.relH=fh; if(M.relay) relayNodes(M.relay); if(!M.relay||M.relay.done){const [kind]=releaser(R);geo.relBot=robotNode(R.feature,kind,'Open '+CHAT[kind]+' in Orca',()=>openCrew(kind));geo.relBot.style.pointerEvents=''}
      const e=node('reltx','div',(bad?'bad':'')+(phone?' ph':''),`<div class="rt"${phone?'':` style="--w:${Math.round((u<end4?X(u+1)-X(u):150*s)-fh*.56-26*s)}px"`}><b title="${esc(R.feature)}">${esc(R.feature)}${R.quick?'<i class="chip">Quick fix</i>':''}</b><span class="sub ${tone}">${tone==='rest'||tone==='pause'?HELD:''}${esc(said)}${R.id&&tone==='red'?`<button class="chat">${DOOR}Open chat</button>`:''}</span></div>`); if(phone)place(e,pad,ly+16);
      const go2=e.querySelector('button'); if(go2)go2.onclick=()=>openStale({id:R.id}); e._w2=e.offsetWidth;
    }
    const end=node('rellast','div','',phone||!M.lastLive||u===end4?'':`<div class="rt"><b>${esc(M.lastLive.name)}</b><span class="sub">${since(M.lastLive.at)}</span></div>`); place(end,X(end4)+18*s,ly-29*s);
    geo.rel={X,ly,u,bad,end:end4}; to('rel.u',u<0?0:u,1500);
  }
  /* one shared move for every stop */
  let changed=false; const e0=stopE();
  for(const f of on) for(const t of f.tickets){
    const g=targets.get(t); if(!t.b){t.a=t.b=g;t._g=g;continue}
    if(['nx','ny','nr'].some(k=>Math.abs(t.b[k]-g[k])>.3)) changed=true;
    const cur={}; for(const k in g) cur[k]=lerp(t.a[k]??g[k],t.b[k]??g[k],e0); t._c=cur; t._g=g;
  }
  if(changed||snap){for(const f of on) for(const t of f.tickets) if(t._g){t.a=snap||!t._c?t._g:t._c;t.b=t._g} stopT0=now(); stopD=snap||reduce.matches?0:900}

  /* what arrived, and what was put aside */
  const mg=node('merged','div','',`<div id="merged"><div id="today" class="${bump?'bump':''}"><b>${M.today}</b><span class="sub">merged<br>today</span></div><div id="latest">`+
    M.latest.slice(0,3).map(l=>`<div class="late${bump&&l===M.latest[0]?' new':''}"><b title="${esc(l.title)}">${esc(l.title)}</b><span class="sub"><span class="ft">${esc(l.feature)}, </span>${span(l.since)==='now'?'just now':span(l.since)+' ago'}</span></div>`).join('')+'</div></div>');
  size(mg,geo.mW,phone?150:bottomH); mg.firstChild.classList.remove('terse');
  if([...mg.querySelectorAll('.late b')].some(b=>b.scrollWidth>b.clientWidth)) mg.firstChild.classList.add('terse');      // a title says more than its feature
  if(phone){
    const end=geo.nextEnd+16;
     place(mg,pad,end); size(sta,230,42); place(sta,W-pad-230,8); place(cr,pad,end+170); geo.docH=end+660;
  }else{
    place(mg,W-pad-geo.mW,bottomY);
    place(cr,W-pad-crewW-stw-6*s,12*s); size(sta,stw,42*s); place(sta,W-pad-stw,12*s); geo.docH=H;
  }
  stage.style.height=geo.docH+'px';
  for(const [key,e] of N) if(!seen.has(key)){if(e._in)Robots.unmount(e._in);e.remove();N.delete(key);for(const v of [...V.keys()]) if(v.startsWith(key+'.')) V.delete(v)}
  for(const [key,e] of seats) if(e._seen!==seen){Robots.unmount(e);e.remove();seats.delete(key)}
  const dpr=Math.min(2,devicePixelRatio||1);
  for(const c of [U,O,TOP]){const w=Math.round(W*dpr),h=Math.round(geo.docH*dpr);if(c.canvas.width!==w||c.canvas.height!==h){c.canvas.width=w;c.canvas.height=h;c.canvas.style.width=W+'px';c.canvas.style.height=geo.docH+'px'}c.dpr=dpr}
  tab(); stir(); paint();
  if(dial&&page==='project'&&!moving) drawDial();
}
let tabN=-1;
function tab(){
  const n=M.decisions.length; if(n===tabN) return; tabN=n; document.title=(n?'('+n+') ':'')+M.project;
  const c=document.createElement('canvas'); c.width=c.height=64; const g=c.getContext('2d'), {btn,btnText,track,bg}=theme;
  g.fillStyle=n?btn:track; g.beginPath(); g.roundRect(2,2,60,60,12); g.fill();
  if(n){g.fillStyle=btnText;g.font='800 46px system-ui';g.textAlign='center';g.textBaseline='middle';g.fillText(n,32,35)}
  else{g.fillStyle=bg;g.fillRect(2,27,60,10);dot(g,32,32,17,bg);dot(g,32,32,11,track);dot(g,32,32,5,bg)}
  $('#icon').href=c.toDataURL();
}
const stopE=()=>stopD?ease(Math.min(1,(now()-stopT0)/stopD)):1;

/* ================================================================ POSES */
function stopAt(t){const e=stopE(),a=t.a,b=t.b,r={};for(const k in b)r[k]=lerp(a[k]??b[k],b[k],e);return r}
/* from Merge to its feature: straight on, then straight across */
function branch(y,fy){const a=geo.sx(3), b=geo.fx, d=Math.abs(fy-y), run=b-a, over=Math.min(run*.62,Math.max(d,run*.3)); return d<.5?[[a,y],[b,fy]]:[[a,y],[b-geo.lw*2-over,y],[b-geo.lw*2,fy],[b,fy]]}
/* where a ticket is, and how large its words are. They hang off the same point */
function pose(t){
  const {phone}=geo, k=val('k',1), bh=val('bh'), key='tok:'+t.id, p=val(key+'.p'), y=val(key+'.y'); let S=k, X=t.relay?t.at?.words??geo.sx(t.stage):geo.sx(val(key+'.u'));
  if(t.stuck&&!phone&&t.stage<3&&!t.relay){const f=fit(t,X,bh,val(key+'.tx'));S=f.S;X-=f.dx}
  return {x:X,y,s:S,o:clamp(1-(p-.12)/.16,0,1)*val(key+'.in',1)};
}
const featY=f=>val('feat:'+f.name+'.ny');

/* while someone passes under a row, the words below that row's line make way. Returns how visible the lap's words are */
function makeWay(l,next){
  const {s,tg,tb}=geo, {t,key,e}=l; let hitM=false, hitL=false;
  if(next){
    const P=pose(t), w=t.back?lapWords(t):null, tx=val(key+'.tx'), mw=(e._m.offsetWidth-10)*P.s, mx=t.flip?P.x-tx-mw:P.x+tx, r=next.t.relay, on=r&&!r.done, shifts=k=>{const v=V.get(k);return v&&now()<v.t0+v.d}, near=on||t.relay&&!t.relay.done?30*s:[key+'.y',key+'.lx',next.key+'.y'].some(shifts)?22*s:0;
    const bots=on?[r.a,r.b].filter(Boolean).map(k=>N.get('bot:'+next.t.id+':'+k)):[next.t.bot];
    for(const o of bots){const m=o?._in._o; if(!m||o._sink>=1)continue; const h=m.h*o._k, b=outline(m.kind,m.v,m.pose,m.flip,m.level), hit=(x0,x1,y1)=>{const up=reachUp(b,h,x0-near-o._x,x1+near-o._x);return up>0&&o._y-up<y1+2*s};
      hitM||=!t.stuck&&!geo.flat&&hit(mx,mx+mw,l.y+(tg/2+tb)*P.s); if(w){const x=val(key+'.lx');hitL||=hit(x,x+w.w,l.y+val(key+'.ro')+w.fs*.6)}}
  }
  to(key+'.mm',hitM?0:1,hitM?140:260); to(key+'.ml',hitL?0:1,hitL?140:260); e._m.style.opacity=val(key+'.mm',1); return val(key+'.ml',1);
}

/* ================================================================ PAINT */
const U=$('#under').getContext('2d'), O=$('#over').getContext('2d'), TOP=$('#top').getContext('2d');
const font=(w,p)=>`${w} ${p}px "Avenir Next",Avenir,system-ui,sans-serif`;
function stroke(c,col,w,path){c.strokeStyle=col;c.lineWidth=w;path?c.stroke(path):c.stroke()}
function line(c,pts,col,w){c.beginPath();pts.forEach((p,i)=>i?c.lineTo(p[0],p[1]):c.moveTo(p[0],p[1]));stroke(c,col,w)}
function dot(c,x,y,r,fill,col,w){c.beginPath();c.arc(x,y,Math.max(0,r),0,7);if(fill){c.fillStyle=fill;c.fill()}if(col){c.strokeStyle=col;c.lineWidth=w;c.stroke()}}
/* done: a solid rail of plates, two rivets at each joint. The joints stay where they are while the rail grows */
function plates(c,xs,to,y,w,col){
  const a=xs[0], q=w/14; if(to<=a+.5) return; c.fillStyle=col; c.fillRect(a,y-w/2,to-a,w); c.fillStyle=theme.bg; c.beginPath();
  for(let i=1;i<xs.length&&xs[i-1]<to;i++){const d=xs[i]-xs[i-1],n=Math.max(1,Math.round(d/(w*4.3)));
    for(let j=1;j<n;j++){const x=xs[i-1]+d*j/n;if(x>to-w*.7)break;c.rect(x-q,y-w/2-.5,2*q,w+1);for(const e of [-7*q,7*q]){c.moveTo(x+e+1.8*q,y);c.arc(x+e,y,1.8*q,0,7)}}}
  c.fill();
}
/* a step: a target once the ticket got there, a ring until then */
function stop(c,x,y,w,on,col){if(on){dot(c,x,y,w*1.18,theme.bg);dot(c,x,y,w,col);dot(c,x,y,w*.57,theme.bg);dot(c,x,y,w*.27,col)}else dot(c,x,y,w*.72,theme.bg,col,w*.18)}
/* needs you: hazard stripes. `to` = how far it's drawn */
function hazard(c,way,w,col,to=way.len,striped=true){
  c.save(); c.setLineDash([to,way.len*2]); stroke(c,col,w,new Path2D(way.d)); c.restore();
  if(striped){c.fillStyle=theme.bg;c.fill(new Path2D(hazardCuts(way,w,{to})))}
}
function paint(){
  const {W,s,phone,fx,sx,fl,pad,ta,tg,lw}=geo, c=U, topY=val('top'), k=val('k',1), bh=val('bh'), lineW=geo.lineW=lw*Math.sqrt(k), rail=lineW*.18, STOPS=[0,1,2,3].map(sx);
  for(const g of [U,O,TOP]){g.setTransform(g.dpr,0,0,g.dpr,0,0);g.clearRect(0,0,W,geo.docH);g.globalAlpha=1}
  if(geo.segBar){const a=geo.seg[0],b=geo.seg[1],q=val('seg');geo.segBar.style.width=lerp(a[1],b[1],q)+'px';geo.segBar.style.transform=`translateX(${lerp(a[0],b[0],q)}px)`}
  /* the four steps */
  if(!phone) for(const x of STOPS) line(c,[[x,topY+geo.sh-2*s],[x,geo.body+2*s]],theme.rule,1.5*s);
  for(let i=0;i<4;i++){const e=N.get('st:'+i);if(e)place(e,e._x,topY)}

  /* features: the end of every line, with one place for each ticket */
  const ends=[];
  for(const f of geo.on){
    const e=N.get('feat:'+f.name), y=featY(f), h=f.nh, X=phone?pad-8:fx+8*s, H1=geo.f1*1.2, nx=(phone?pad:fx+geo.NX)-X;
    place(e,X,y-h/2); size(e,(phone?W-pad+8:geo.right+8*s)-X,h);
    e._row.style.width=(phone?W-2*pad:geo.right-fx-geo.NX)+'px'; e._row.style.transform=`translate(${nx}px,${f.open?e._note?h/2-H1 -9*s:h/2-H1/2:h/2-H1-lw/2-5*s}px)`;
    if(e._note) e._note.style.transform=`translate(${nx}px,${f.open?h/2-6*s:h/2+lw/2+4*s}px)`;
    if(f.chat) place(f.chat,geo.right-f.chat.offsetWidth,f.open?y-8*s:y+lw/2+4*s);
    if(f.open){if(!phone)stop(c,fx,y,lw,false,theme.trackTodo);continue}
    const x=phone?fx+4:fx+geo.NX; ends.push({f,y,a:phone?x:fx,x,b:x+f.beads[1]*geo.cell,done:f.beads[0]?x+f.beads[0]*geo.cell:0});
  }

  /* the lines */
  const lanesNow=[]; traps.length=0; geo.laps=[];
  for(const t of fl){
    const key='tok:'+t.id, e=N.get(key); if(!e) continue;
    const y=val(key+'.y'), l={t,key,e,y,p:val(key+'.p'),fy:phone?y:featY(t.f),a:(1-val(key+'.gone'))*val(key+'.in',1),r:val(key+'.r')};
    t.at=t.relay?drawRelay(t.relay,y-lineW/2,lineW):null; l.reach=t.at?t.at.at:sx(val(key+'.u')); lanesNow.push(l);
    l.pts=[[sx(0),y],...(phone?[[sx(3),y]]:branch(y,l.fy))]; l.way=new Path2D(route(l.pts,phone?0:5*s).d);
  }
  if(!phone) lanesNow.forEach((l,i)=>{l.ml=makeWay(l,lanesNow[i+1])}); else for(const l of lanesNow)l.ml=1;
  c.lineJoin='round';
  const tracks=(w,col,mine)=>{for(const l of lanesNow)if(l.a>.01){c.globalAlpha=l.a;stroke(c,col,w,l.way)}c.globalAlpha=1;for(const q of ends)line(c,[[q.a,q.y],[q.b+(w<lw?-rail:0),q.y]],mine&&q.f.main?theme.amberLine:col,Math.min(w,lw))};
  tracks(lineW,theme.trackTodo,true); for(const l of lanesNow)if(l.a>.01){c.globalAlpha=l.a;stroke(c,theme.bg,lineW-2*rail,l.way)} c.globalAlpha=1; for(const q of ends)line(c,[[q.a,q.y],[q.b-rail,q.y]],theme.bg,lw-2*lw*.18);
  for(const l of lanesNow){
    const {t,y,p,a,reach}=l; if(a<.01) continue;
    const col=t.tone==='stop'?theme.stop:t.held||t.health==='paused'?theme.trackTodo:theme.track;
    /* the way back: a dashed lap under the line, drawn along with the one who brings it */
    if(t.back){
      c.save(); c.globalAlpha=a; const src=t.src??2, busy=l.r>0, {fs,txt,fr,tw,w}=lapWords(t), ro=val(l.key+'.ro'), ym=y+ro+(phone?20:0), R=lineW*1.18, tip=y+R+2*s, ah=9*s, lx=phone?sx(0)+10:val(l.key+'.lx'), show=busy?clamp(l.r*8-7,0,1):1;
      const way=route([[sx(src),y+R+3*s],[sx(src),y+ro],[sx(0),y+ro],[sx(0),tip+ah]],8*s), path=new Path2D(way.d);
      const dashes=n=>{const u=[lineW*.78,lineW*.43],d=[];for(let q=0;q<n;q+=u[0]+u[1])d.push(Math.min(u[0],n-q),q+u[0]>=n?way.len*2:u[1]);d[d.length-1]=way.len*2;c.setLineDash(d);stroke(c,theme.back,lineW*.32,path);c.setLineDash([])};
      const head=()=>{c.fillStyle=theme.back;c.beginPath();c.moveTo(sx(0),tip);c.lineTo(sx(0)+6.5*s,tip+ah);c.lineTo(sx(0)-6.5*s,tip+ah);c.fill()};
      if(!phone&&show>0){c.beginPath();c.rect(0,y,lx-9*s,ro*2);c.rect(lx+w+9*s,y,W,ro*2);if(!busy||l.r>.88)c.clip()}
      if(busy&&t.back>1){c.globalAlpha=a*.35;dashes(way.len);head();c.globalAlpha=a}
      const end=busy?l.r:1; if(end>.01) dashes(way.len*end); if(end>.99) head();
      c.restore();
      if(show>0){geo.laps.push([txt+fr,lx,ym-fs*.6,lx+w,ym+fs*.6,a*show*l.ml]);c.globalAlpha=a*show*l.ml;c.textAlign='left';c.textBaseline='middle';c.font=font(600,fs);c.fillStyle=theme.ink;c.fillText(txt,lx,ym+1);if(fr){c.fillStyle=theme.freshInk;c.fillText(fr,lx+tw+14*s,ym+1)}}
    }
    c.globalAlpha=a;
    plates(c,STOPS,reach,y,lineW,col); if(t.stale&&reach>sx(0)+1) line(c,[[sx(0),y],[reach,y]],theme.bg,lineW*.4);           // old news: a hollow line
    STOPS.forEach((x,i)=>{const on=x<=reach+1;stop(c,x,y,lineW,on,on?col:theme.trackTodo)});
  }
  c.globalAlpha=1;
  /* the end of each line: a plate for each finished ticket, a ring for each on its way, a point for the rest */
  for(const {f,y,a,x,done} of ends){
    if(done){c.fillStyle=theme.track;c.fillRect(a,y-lw/2,done-a-1*s,lw);c.fillStyle=theme.bg;for(let i=phone?1:0;i<f.beads[0];i++)c.fillRect(x+i*geo.cell-.8*s,y-lw/2-.5,1.6*s,lw+1)}
    if(!phone){stop(c,fx,y,lw,true,f.main?theme.amberLine:theme.track);
      if(f.hit){const g=(now()-f.hit)/1300;if(g<1){c.globalAlpha=1-g;dot(c,fx,y,(13+16*ease(g))*s,null,theme.go,2.5*s);c.globalAlpha=1}}}
    for(const t of f.tickets){
      if(!t.b) continue; const {nx:x,ny:y,nr:R}=stopAt(t);
      if(t.done&&!t.live||t.out){const n=t.pulse?clamp((now()-t.pulse)/1300,0,1):1; dot(c,x,y,Math.min(R*.5,lw*.17),theme.bg);
        if(n<1){c.globalAlpha=1-n;dot(c,x,y,R+12*s*ease(n),null,theme.go,2.5*s);c.globalAlpha=1;dot(c,x,y,R*(1.7-.9*n),theme.go)}}
      else if(t.live){if(t.stuck){const q=R*1.6;c.fillStyle=theme.stop;c.beginPath();c.moveTo(x,y-q);c.lineTo(x+q,y);c.lineTo(x,y+q);c.lineTo(x-q,y);c.fill()}else dot(c,x,y,R*1.25,theme.bg,theme.go,Math.max(2,R*.7))}
      else if(blocked(t)) dot(c,x,y,Math.min(R*.5,lw*.17),t.wait?theme.amberLine:theme.trackTodo);
      else dot(c,x,y,R*.8,theme.bg,theme.ink2,Math.max(1.6,R*.44));
    }
  }

  /* robots and words */
  for(const l of lanesNow){
    const {t,key,e,y,p,a}=l, P=pose(t), f=val(key+'.f'), flip=f>.5;
    if(flip!==!!t.flip){t.flip=flip;e.classList.toggle('left',flip);e._c=e._c.replace(/ left$/,'')+(flip?' left':'')}
    place(e,P.x,P.y,P.s); fade(e,P.o);
    if(!t.relay&&t.bot){const [,does]=doing(t);stand(t.bot,{x:P.x,y:y-lineW/2,h:geo.robot,k:bh/geo.robot,busy:busyTweens(),pose:t.glad?'cheer':poseOf(t),fun:does==='work'&&!t.glad&&!t.stuck&&!t.stale&&!asking(t),mark:markOf(t),o:(t.stale?.45:1)*val(key+'.in',1),sink:soft((p-.1)/.34),deep:lineW});if(p)hatch(P.x,y-lineW/2,bh,lineW,clamp(Math.min(p/.1,(.54-p)/.1),0,1))}
    const ins=N.get('ins:'+t.id); if(ins){place(ins,sx(2),y-lineW/2,ins._tall?(t.relay?1:bh/ins._tall):1);ins.style.opacity=(t.stale?.45:1)*val(key+'.in',1)}
    const tx=val(key+'.tx',bh*.56+6*s*k)/P.s; let X=flip?-tx-t.tw:tx, Y=-(ta+tg/2);
    if(phone){X=pad-P.x+(t.stuck?10:0);Y=-(geo.rh*1.33+t.thh+4)}
    e._t.style.transform=`translate(${X.toFixed(2)}px,${Y.toFixed(2)}px)`; e._t.style.opacity=phone?1:clamp(Math.abs(1-2*f)*1.6-.3,0,1)*val(key+'.txt',1);
    if(t.stuck){const pd=phone?10:13*s, back=phone?0:(bh*.56+4*s)/P.s, tightP=!phone&&geo.lh<74*s, yT=Y-(phone?7:tightP?2*s:7*s), yB=Y+t.thh+(phone?8:tightP?4*s:8*s), xa=phone?X-10:flip?X-pd-4*s:-back, xb=phone?W-pad-P.x:flip?back:X+t.tw+pd+4*s; size(e._p,xb-xa,yB-yT); e._p.style.transform=`translate(${xa.toFixed(1)}px,${yT.toFixed(1)}px)`; e._p.style.opacity=e._t.style.opacity}
    const cb=N.get('chat:'+key), hole=cb&&e._t.querySelector('.go'); if(hole){place(cb,P.x+(X+hole.offsetLeft)*P.s,P.y+(Y+hole.offsetTop)*P.s,P.s);fade(cb,P.o*+e._t.style.opacity)}
    /* arriving: the ticket becomes a stop and runs on into its feature */
    if(p>.1){
      const g=clamp((p-.12)/.88,0,1), c2=stopAt(t), gone=1-val(key+'.gone'), way=route(phone?[[sx(3),y],[W-pad,y]]:branch(y,l.fy),phone?0:5*s), nw=phone?way.at(g*way.len):g<.72?way.at(g/.72*way.len):{x:lerp(fx,c2.nx,(g-.72)/.28),y:l.fy};
      if(!phone){c.globalAlpha=gone*clamp((p-.1)*7,0,1);plates(c,STOPS,sx(3),y,lineW,theme.go);c.save();c.setLineDash([Math.min(1,g/.72)*way.len,way.len*2]);stroke(c,theme.go,lineW,new Path2D(way.d));c.restore();for(const x of STOPS)stop(c,x,y,lineW,true,theme.go);c.globalAlpha=1;stop(c,fx,l.fy,lw,true,t.f.main?theme.amberLine:theme.track)}
      if(g>=.72&&!t.rang){t.rang=true;t.f.hit=now()}
      O.globalAlpha=clamp((p-.1)*8,0,1)*gone; const br=lerp(lineW*.95,5*s,clamp((g-.72)/.28,0,1)); dot(O,nw.x,nw.y,br,theme.bg,theme.go,br*.42);
    }
  }

  /* the release line: one place, one feature */
  c.globalAlpha=1;
  const {X,ly,end}=geo.rel, R=M.release, bad=R?.undoing, xs=Array.from({length:end+1},(_,i)=>X(i)), feet=ly-lw/2;
  const ra=M.relay?drawRelay(M.relay,feet,lw):{at:lerp(X(Math.floor(val('rel.u'))),X(Math.min(end,Math.floor(val('rel.u'))+1)),val('rel.u')%1)}; ra.words??=ra.at; geo.rel.at=ra.at;
  if(!phone) line(c,[[pad,ly-103*s],[W-pad-(M.decisions.some(d=>d.at)?26*s:0),ly-103*s]],theme.rule,1.5*s);
  line(c,[[xs[0],ly],[xs[end],ly]],theme.trackTodo,lw); line(c,[[xs[0],ly],[xs[end],ly]],theme.bg,lw*.64); if(R) plates(c,xs,ra.at,ly,lw,theme.track);

  /* the decision and what it holds up are one line */
  for(const {d,key,small,bandH} of geo.decs){
    const e=N.get(key); if(!e) continue; const y=val(key+'.y'); place(e,val(key+'.x'),y); if(small) continue;
    const f=geo.on.find(f=>f.name===d.feature), yb=y+bandH, vx=W-pad-lw/2, g=val(key+'.line',1); fade(e,g*3); const pts=[[pad,yb],[phone?W-pad:vx,yb]];
    if(!phone&&d.at==='rel'&&R) pts.push([vx,ly],[Math.max(ra.at,X(d.kind==='Incident'?Math.min(3,end):1)),ly]);   // over the steps still to come
    else if(!phone&&f) pts.push([vx,featY(f)],[f.open?geo.right+9*s:fx+geo.NX+f.beads[1]*geo.cell+2*s,featY(f)]); else if(!phone) pts[1][0]=W-pad;
    const calm=d.kind==='Incident', col=!calm?theme.amberLine:bad==='done'?theme.undone:theme.stop, way=route(pts,14*s), flat=pts[1][0]-pts[0][0]-(pts.length>2?14*s:0);
    hazard(TOP,route([pts[0],[pts[0][0]+flat,yb]]),lw,col,Math.min(flat,way.len*g),!calm);   // the part under the header stays put in both views
    if(pts.length>2) hazard(c,way,lw,col,way.len*g,!calm);
  }
  xs.forEach((x,j)=>{const on=!!R&&x<=ra.at+1;if(j===end)stop(c,x,ly,lw,true,theme.go);else stop(c,x,ly,lw,on,!on?theme.trackTodo:!bad&&R.step===1&&j===1?theme.amberLine:bad==='now'&&j===3?theme.stop:theme.track)});
  if(R&&!M.relay&&geo.relBot) stand(geo.relBot,{busy:busyTweens(),x:ra.at,y:feet,h:geo.relH,pose:releaser(R)[1],fun:releaser(R)[1]==='work'&&!M.decisions.some(d=>d.at==='rel')});
  const words=N.get('reltx'); if(words&&!phone){let x=ra.words+geo.relH*.56+6*s; if(!M.relay&&x+words._w2>xs[end]+8*s&&ra.words<xs[end])x=ra.words-geo.relH*.56-6*s-words._w2;place(words,x,ly-29*s)}   // no room before the end: to the left of its robot

  for(const [x,y,h,H,open] of traps){const w=h*.95*open;c.fillStyle=theme.bg;c.fillRect(x-w/2,y-.5,w,H+1);c.fillStyle=theme.track;c.fillRect(x-w/2-2*s,y,2*s,H);c.fillRect(x+w/2,y,2*s,H)}
}
/* a frame only when something moves; between the robots' own moves the page sleeps */
let nap=0, awake=false;
function stir(){dirty=true;clearTimeout(nap);if(!awake){awake=true;requestAnimationFrame(tick)}}
function tick(t){
  awake=false; if(!M) return;
  if(busyTweens()||dirty){dirty=false;paint()}
  Robots.tick(t); const w=dirty||busyTweens()?0:Robots.wait();
  if(w<34){if(!awake){awake=true;requestAnimationFrame(tick)}} else if(w<Infinity) nap=setTimeout(()=>{if(!awake){awake=true;requestAnimationFrame(tick)}},w-12);
}

/* ================================================================ VIEWS */
let page='now', opened=null, dial=null, sig='', moving=null;
const slugOf=x=>x.toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'');
/* the Dial counts tickets by number, so each key gets one, and keeps it */
const numbers=new Map(), num=t=>{if(!numbers.has(t.id))numbers.set(t.id,numbers.size+1);return numbers.get(t.id)};
/* the same day, told to the Dial */
function forDial(){
  const mins=x=>Math.max(0,Math.floor((Date.now()-x)/6e4)), R=M.release, top=M.decisions.length?206:146;
  /* [words, who, pose, state, since when, chat]. `for` joins words and time: "Quiet for 12 min" */
  const say=t=>{const [who,pose]=doing(t), slow=t.stage===0?t.fix?'Fixing':'Building':t.stage===1?'Checks running':t.stage===2?'In review':'Merging';
    if(asking(t)) return {tag:'Needs your answer',who,pose,state:'you',at:t.since}; if(t.health==='stale') return {tag:'Stale',for:1,who,pose,state:'stuck',at:t.healthSince,chat:staleOf(t)?.id};
    if(t.stuck) return {tag:t.stuck,who:t.helper?who:null,pose:t.helper?'work':pose,state:'stuck',at:t.since}; if(resting()||t.held) return {tag:t.held||'Stopped',who,pose,state:'hold',at:t.since};
    if(t.health==='paused') return {tag:paused(t),who,pose,state:'hold',at:t.healthSince}; if(t.health==='quiet') return {tag:'Quiet',for:1,who,pose,state:'live',at:t.healthSince}; if(t.why) return {tag:cap(t.why),who,pose,state:'hold',at:t.since};
    const tag=t.architect?'Architect deciding':t.odd||t.note||slow; return t.health==='working'?{tag:t.architect||t.odd||t.stage?tag:t.fix?'Fixing':'Working',who,pose,state:'live',at:t.healthSince||t.since}:{tag,who,pose,state:'live',at:t.since}};
  const rel=f=>{if(R&&R.feature===f.name){const [who,pose]=releaser(R), v=sibling(f.name,who), at=R.health==='stale'||R.health==='quiet'||R.health==='paused'?R.healthSince:R.since, o=(state,tag,title,x)=>({state,tag,who,pose,v,title,min:mins(at),...x});
      if(R.undoing) return R.undoing==='now'?o('stuck','Something broke','Something broke'):o('live','Undone','Taken back off live');
      if(R.health==='stale') return o('stuck','Stale','Its release stands still',{for:1,chat:R.id}); if(R.health==='paused') return o('hold',paused(R),'Held on purpose'); if(R.health==='quiet') return o('live','Quiet','On its way out',{for:1}); if(R.say) return o('live',R.say,R.say);
      return [()=>o('live','On staging'),()=>o('you','Ready for you'),()=>!M.hosted?o('live','Finished','Finished'):R.proven?o('live','Going live','Putting it live'):o('live','Approved','Approved, not live yet'),()=>o('live','Watching','Watching it live')][R.step]()}
    return M.queue.includes(f.name)?{state:'wait',tag:'Waits for staging'}:undefined};
  const noteOf=f=>f.cancelling?['Being cancelled']:f.undone&&!(R&&R.feature===f.name)?['Undone, needs a fix','bad']:!resting()&&f.health==='stale'&&!(R&&R.feature===f.name)&&!f.tickets.some(t=>t.live&&t.health==='stale')?[fare('stale',f.healthSince),'bad',staleOf(f)?.id]:f.health==='paused'&&!(R&&R.feature===f.name)&&!f.tickets.some(t=>t.live)?[pausedAll(f)]:f.odd?[f.odd]:null;
  const quarter=t=>{const d=new Date(t);return d.getFullYear()*4+Math.floor(d.getMonth()/3)}, qs=[...new Set(M.features.filter(f=>f.live&&f.at).map(f=>quarter(f.at)))].sort(), years=new Set(qs.map(q=>Math.floor(q/4))).size>1;
  const groups=qs.map(q=>['Jan to Mar','Apr to Jun','Jul to Sep','Oct to Dec'][q%4]+(years?' '+Math.floor(q/4):''));
  const feats=M.features.filter(f=>!f.open&&!f.upkeep).sort((a,b)=>(a.live&&b.live?a.at-b.at:0)), up=M.features.find(f=>f.upkeep), T=feats.flatMap(f=>f.tickets), main=mainDecisions()[0], ask=main&&T.find(t=>t.live&&t.id===main.ticket);
  const asks=!main?[]:ask?[{n:num(ask)}]:main.at==='rel'&&R&&feats.some(f=>f.name===R.feature)?[{f:R.feature,hue:main.kind==='Incident'?(R.undoing==='done'?theme.undone:theme.stop):undefined}]:[];
  const row=t=>[num(t),t.title,t.done?'d':'o',t.after.map(num),t.done?0:unlocks(t),/^#/.test(t.id)?t.id:t.id.split('-').pop(),t.codedBy,t.checkedBy];
  return {top,groups,live1:M.hosted?'live':'finished',shut:shut(),ideas:M.features.filter(f=>f.open).map(f=>({name:f.name,tickets:[]})),upkeep:{...M.upkeep,live:up?up.tickets.filter(t=>t.live).slice(0,2).map(row):[]},today:[M.today,M.added],asks,
    latest:M.lastLive&&[M.lastLive.name,span(M.lastLive.at)==='now'?'just now':since(M.lastLive.at)],
    features:feats.map(f=>({name:f.name,back:f.back,bug:f.kind==='bug',more:!!f.more,note:noteOf(f),rel:f.tickets.every(t=>t.done)?rel(f):undefined,q:f.at?qs.indexOf(quarter(f.at)):0,tickets:f.tickets.map(row)})),
    live:M.live.filter(t=>!t.done).map(t=>{const {at,...o}=say(t);return {...o,n:num(t),v:o.who&&sibling(t.id,o.who),min:at?mins(at):0}}),
    can:T.filter(t=>!t.done&&!t.live&&!blocked(t)).map(num)};
}
function drawDial(still){
  const s=geo.s, d=forDial(), k=JSON.stringify([d,opened,innerWidth,innerHeight]).replace(/"min":\d+/g,''), min=JSON.stringify(d.live.concat(d.features.map(f=>f.rel||0)).map(x=>x.min)); if(!still&&k===sig&&min===mins0) return; const fresh=!sig, same=k===sig; sig=k; mins0=min;
  dial.fit(innerWidth/s,innerHeight/s,s); dial.show(d,opened,still||fresh||same);
}
let mins0='';
/* light or dark: everything on the page changes at once */
function recolour(to){
  if(to){choice=to;try{localStorage.crewColours=to}catch{}}
  Robots.mode(dress()); tabN=-1; if(!M) return; render(); if(page==='project'){sig='';drawDial(true)}
}
nightfall.addEventListener('change',()=>{if(choice==='auto')recolour()}); Robots.mode(dress());
/* out of sight and out of reach, but still measured: the robots' own canvases don't follow `visibility` */
function hideNow(on){const b=$('#body');b.style.opacity=on?0:'';b.inert=on}
function finish(){if(moving){const m=moving;moving=null;m.end()}}
/* Slide: Now leaves to the left, Project comes in from the right. The top bar and the header stay. */
function go(v,feature){
  if(!M) return;
  if(geo.phone&&v==='project'){say('Project has no phone version yet');return}
  const want=v==='project'&&feature?slugOf(feature):null;
  if(v===page){if(v==='project'&&want!==opened){opened=want;drawDial();keepAddress(true)}return}
  finish(); pop.hidden=true; tip.hidden=true;
  const into=v==='project', B=$('#body'), H=$('#dial');
  page=v; if(into) opened=want; H.hidden=false; hideNow(false);
  to('seg',into?1:0,500); render(); if(into) drawDial(true); keepAddress(true);
  const anims=[], play=(e,frames,o)=>anims.push(e.animate(frames,{fill:'both',easing:'ease',...o}));
  const end=()=>{anims.forEach(a=>a.cancel());hideNow(page!=='now');H.hidden=page==='now';if(page==='now')opened=null};
  const me=moving={end}, still=reduce.matches, [a,b]=into?[B,H]:[H,B];
  if(still){play(a,[{opacity:1},{opacity:0}],{duration:230});play(b,[{opacity:0},{opacity:1}],{duration:280,delay:90})}
  else{const w=innerWidth,o={duration:620,easing:'cubic-bezier(.6,0,.2,1)'},here={transform:'none',opacity:1},left={transform:`translateX(${-w}px)`,opacity:.3},right={transform:`translateX(${w}px)`,opacity:.3};play(B,into?[here,left]:[left,here],o);play(H,into?[right,here]:[here,right],o)}
  setTimeout(()=>{if(moving===me)finish()},(still?380:620)+30);
}
/* point out one ticket on its line */
function find(t){if(!t)return;if(page!=='now'){go('now');setTimeout(()=>find(M.live.find(x=>x.id===t.id)),900);return}found=t.id;render();if(geo.phone)setTimeout(()=>scrollTo({top:val('tok:'+t.id+'.y')-260,behavior:'smooth'}),50);setTimeout(()=>{if(found===t.id){found=null;render()}},2700)}
let found=null;

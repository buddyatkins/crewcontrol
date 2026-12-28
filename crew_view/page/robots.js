/* ROBOTS: the one player for every robot on the page. Needs crew-lib.js and crew/<kind>.js before it.
   Each mounted robot has a small canvas that is drawn on the spot: at once when it appears, and through every change of pose
   (the robot itself moves from pose to pose, two pictures are never mixed). While a loop plays, its pictures are collected on
   ready-made sheets (a "reel"); once they are all there the reel only has to be shifted, which costs next to nothing.
   The clipboard: when a robot goes from walk or hold to stand, take or cheer it is taken to have handed it over (gone at once, so
   put your loose one at hand(kind,v,'hold')). From take to walk or hold it starts in the reaching hand, at hand(kind,v,'take').
   Between those and work, rest or stuck it goes behind the back. For the sharpest picture put `el` on whole pixels.
   Two extras: wait() = ms until something will move (0 now, Infinity never), so the page may sleep; stats() for measuring. */
const Robots=(()=>{
const BOX={x:-95,y:-265,w:200,h:285},FR={x:-180,y:-350,w:360,h:368};
let mode='light';
const RARE=3,asked=new URLSearchParams(location.search),every=asked.has('rare'),often=asked.has('antics');
const still=window.matchMedia?matchMedia('(prefers-reduced-motion: reduce)'):{matches:false};
const theme=(small,o)=>({...THEMES[mode],mode,small,...o});
const robot=(kind,v)=>(CREW[kind]||CREW.build)[v]||(CREW[kind]||CREW.build)[0];
const markup=(kind,v,pose,t)=>{const r=robot(kind,v);CREW_UID=0;return r.draw(r.rig?pose:pose==='hold'?'walk':pose,t)};

/* ---- the markup of the kit (path, circle, rect, g, clipPath) onto a canvas */
const paths=new Map(),path=d=>{let p=paths.get(d);if(!p){if(paths.size>6000)paths.clear();paths.set(d,p=new Path2D(d))}return p};
const TAG=/<(\/?)([a-zA-Z]+)([^>]*?)(\/?)>/g,ATT=/([a-zA-Z-]+)="([^"]*)"/g,MOVE=/(translate|rotate|scale)\(([^)]*)\)/g,nums=s=>s.trim().split(/[\s,]+/).map(Number);
const shape=(tag,a)=>{if(tag==='path')return path(a.d);const p=new Path2D();
 if(tag==='circle')p.arc(+a.cx||0,+a.cy||0,+a.r,0,7);else p.roundRect(+a.x||0,+a.y||0,Math.max(0,+a.width),Math.max(0,+a.height),+a.rx||0);return p};
/* most marks are the same from picture to picture, so each is read only once */
const read=new Map(),mark=(tag,rest)=>{const key=tag+rest;let r=read.get(key);if(r)return r;const a={};for(const [,k,v] of rest.matchAll(ATT))a[k]=v;
 if(tag==='clipPath')r={id:a.id};
 else if(tag==='g')r={moves:[...(a.transform||'').matchAll(MOVE)].map(([,w,n])=>[w,...nums(n)]),clip:a['clip-path']&&a['clip-path'].slice(5,-1)};
 else if(tag==='path'||tag==='circle'||tag==='rect')r={p:shape(tag,a),fill:a.fill==='none'?'':a.fill||'#000',line:a.stroke&&a.stroke!=='none'?a.stroke:'',w:+(a['stroke-width']||1),join:a['stroke-linejoin']||'miter',cap:a['stroke-linecap']||'butt',dash:a['stroke-dasharray']?nums(a['stroke-dasharray']):[],off:+a['stroke-dashoffset']||0,under:a['paint-order']==='stroke'};
 else r={};
 if(read.size>8000)read.clear();read.set(key,r);return r};
const paint=(g,s)=>{const clips={};let into='';
 for(const [,end,tag,rest] of s.matchAll(TAG)){
  if(end){if(tag==='g')g.restore();else if(tag==='clipPath')into='';continue}
  const r=mark(tag,rest);
  if(r.id){into=r.id;continue}
  if(r.moves){g.save();for(const [w,a,b,c] of r.moves){if(w==='translate')g.translate(a,b||0);else if(w==='scale')g.scale(a,b??a);else{g.translate(b||0,c||0);g.rotate(a*Math.PI/180);g.translate(-b||0,-c||0)}}if(r.clip)g.clip(clips[r.clip]);continue}
  if(!r.p)continue;if(into){clips[into]=r.p;continue}
  if(r.fill&&!r.under){g.fillStyle=r.fill;g.fill(r.p)}
  if(r.line){g.strokeStyle=r.line;g.lineWidth=r.w;g.lineJoin=r.join;g.lineCap=r.cap;g.setLineDash(r.dash);g.lineDashOffset=r.off;g.stroke(r.p)}
  if(r.fill&&r.under){g.fillStyle=r.fill;g.fill(r.p)}}};

/* ---- one robot at one size: sizes, the drawing, its loops */
const small=h=>h<110,dpr=()=>window.devicePixelRatio||1,hash=s=>{let h=2166136261;for(let i=0;i<s.length;i++)h=Math.imul(h^s.charCodeAt(i),16777619);return (h^h>>>13)>>>0};
/* the length of one walking loop in units: legs from their step, wheels and tracks a fixed length */
const lengths={},stride=(kind,v)=>lengths[kind+v]??=(w=>w?kit(theme(false),kind).gait(...w).len:ROLL)(robot(kind,v).walks);
/* a work loop gets some extra calm at its end */
const loopOf=o=>((robot(o.kind,o.v).loop||{})[o.pose]??LOOP[o.pose]??0)+(o.pose==='work'?PAUSE:0);
const RATE=60;
/* `r` = where wheels stopped, in 24ths of a loop */
const look=(o,x)=>theme(small(o.h),{pause:PAUSE,mark:o.mark,flip:o.flip,level:o.level,ai:o.ai,...x});
const draw=(g,s,o,ox,oy,z)=>{g.setTransform(o.flip?-z:z,0,0,z,ox,oy);paint(g,s)};
/* edges on whole CSS pixels, so a loop and a drawing made on the spot land on exactly the same dots */
const boxed=(x,y,x1,y1,d)=>{const l=Math.floor(x),t=Math.floor(y);return {l:l*d,t:t*d,w:Math.round((Math.ceil(x1)-l)*d),h:Math.round((Math.ceil(y1)-t)*d)}};
const size=o=>{const d=dpr(),z=o.h/200;return {d,z:z*d,...boxed(FR.x*z,FR.y*z,(FR.x+FR.w)*z,(FR.y+FR.h)*z,d)}};
/* ---- plans: which picture belongs to which moment of a loop. Made once, a little at a time, without keeping any picture.
   Moments that look the same share one: all stillness, all blinks, and steps too small to see. Slow movement gets 30 pictures a second, fast 60 */
const plans=new Map(),planKey=o=>[o.kind,o.v,o.level,o.pose,Math.ceil(o.h/20)*20,o.pose==='walk'?dpr():''].join(),TINY=.3;
/* how far apart two moments are, in units: joints as they are, angles by the length of what they turn */
const TURN={lean:2.5,head:1.2,la:.4,ra:.4,lid:18,tilt:.3,lb:12,rb:12,face:12},moved=({state,joints})=>{const q={};for(const k in state){const v=state[k];if(typeof v==='number')q[k]=[v*(TURN[k]||1)];else if(Array.isArray(v))q[k]=[v[0],v[1],(v[2]||0)*1.4]}for(const k in joints)q[k+'!']=[...joints[k]];return q},
 apart=(a,b)=>{let d=0;for(const k in a){const x=a[k],y=b[k];if(!y)return 99;for(let i=0;i<x.length;i++)d=Math.max(d,Math.abs(x[i]-(y[i]||0)))}return d};
const moment=(o,p)=>markup(o.kind,o.v,o.pose,look(o,{phase:p,ms:o.pose==='walk'?0:loopOf(o),run:o.pose==='walk'?undefined:o.r/24*ROLL}));
const planOf=o=>{const key=planKey(o);let q=plans.get(key);if(!q){if(plans.size>150)for(const k of plans.keys()){plans.delete(k);if(plans.size<100)break}
 const n=o.pose==='walk'?Math.round(Math.min(90,Math.max(40,stride(o.kind,o.v)*o.h/200*dpr()))):Math.round(loopOf(o)*RATE/1000);plans.set(key,q={key,o:{...o,mark:'',flip:false,r:0,h:Math.ceil(o.h/20)*20},n,at:0,ids:new Int16Array(n),rep:[],seen:new Map(),done:false})}return q};
/* only the part that ever changes is kept in pictures; the rest is drawn once and stays. Found by comparing tiny pictures */
const differs=(q,s)=>{const g=q.g,W=g.canvas.width,H=g.canvas.height;g.setTransform(1,0,0,1,0,0);g.clearRect(0,0,W,H);draw(g,s,q.o,-FR.x*TINY,-FR.y*TINY,TINY);const a=new Int32Array(g.getImageData(0,0,W,H).data.buffer),f=q.first;if(!f){q.first=a;q.span=[W,H,-1,-1];return}
 const b=q.span;for(let y=0,i=0;y<H;y++)for(let x=0;x<W;x++,i++)if(a[i]!==f[i]){if(x<b[0])b[0]=x;if(x>b[2])b[2]=x;if(y<b[1])b[1]=y;if(y>b[3])b[3]=y}};
const planOn=(q,end)=>{const {o,n}=q,walk=o.pose==='walk',css=o.h/200;
 if(!q.g){const c=document.createElement('canvas');c.width=FR.w*TINY;c.height=FR.h*TINY;q.g=c.getContext('2d',{willReadFrequently:true})}
 const calm=o.pose==='work'?Math.ceil(n*(1-PAUSE/loopOf(o))):n;
 for(;q.at<n;q.at++){if(performance.now()>end)return;const i=q.at;if(i>=calm){q.ids[i]=q.ids[0];continue}const s=moment(o,i/n),k=hash(s)+'.'+s.length;let id=walk?undefined:q.seen.get(k);
  if(id===undefined){const now=robot(o.kind,o.v).rig?moved(CREW_SEEN):null,d=now&&q.last?apart(now,q.last)*css:99;
   if(!walk&&(d<.6||d<1.7&&i-q.lastAt<2))id=q.lastId;
   else{id=q.rep.length;q.rep.push(i);q.seen.set(k,id);q.last=now;q.lastAt=i;q.lastId=id;differs(q,s)}}
  else if(id!==q.lastId){q.last=null;q.lastId=id}
  q.ids[i]=id}
 const [x0,y0,x1,y1]=q.span;q.box=x1<x0?[-6,-6,6,6]:[FR.x+x0/TINY -5,FR.y+y0/TINY -5,Math.min(FR.x+FR.w,FR.x+(x1+1)/TINY+5),Math.min(FR.y+FR.h,FR.y+(y1+1)/TINY+5)];q.g.canvas.width=0;q.g=q.seen=q.last=q.first=null;
 /* the calm picture, and what is left out when it is another's turn: the longer stretches away from it (the action), and every blink but one */
 const many=new Uint16Array(q.rep.length);for(const id of q.ids)many[id]++;q.calm=many.indexOf(Math.max(...many));q.acts=new Uint8Array(n);
 if(!walk&&many[q.calm]>n*.2){const from=q.ids.indexOf(q.calm);let blinks=0;for(let k=0;k<n;){let e=k;while(e<n&&q.ids[(from+e)%n]!==q.calm)e++;if(e-k>30||e>k&&++blinks>1)for(let u=k;u<e;u++)q.acts[(from+u)%n]=1;k=e+1}}
 q.done=true};

/* ---- reels: the pictures of a plan on sheets of eight. Begun only when all of it fits, so nothing is ever thrown away half made */
const parked=new Map();let bytes=0;const MOST=112e6,COLS=4,ROWS=2,PER=COLS*ROWS;
const reelKey=o=>[mode,o.mark,o.kind,o.v,o.level,o.ai,o.pose,o.h,o.flip,dpr(),o.pose==='walk'?0:o.r].join();
const rowsOf=(count,p)=>Math.min(ROWS,Math.ceil((count-p*PER)/COLS)),boxOf=(q,o)=>{const [x,y,X,Y]=q.box,z=o.h/200;return boxed((o.flip?-X:x)*z,y*z,(o.flip?-x:X)*z,Y*z,dpr())},need=(q,b)=>Math.ceil(q.rep.length/COLS)*COLS*b.w*b.h*4;
const newReel=(o,q,key)=>{const b=boxOf(q,o),{l,t,w,h}=b,d=dpr(),size=need(q,b);
 if(bytes+size>MOST){let sum=0;for(const x of parked.values())sum+=x.bytes;if(o.pose==='walk'||bytes-sum+size>MOST)return null;trim(Math.max(0,MOST-size-(bytes-sum)))}
 bytes+=size;const win=document.createElement('div');win.style.cssText=`position:absolute;overflow:hidden;visibility:hidden;pointer-events:none;width:${w/d}px;height:${h/d}px;left:calc(50% + ${l/d}px);bottom:${-(t+h)/d}px`;
 return {key,win,q,w,h,l,t,d,z:o.h/200*d,have:new Uint8Array(q.rep.length),left:q.rep.length,pages:[],bytes:size,shown:-1,o:{...o}}};
const fill=(R,id)=>{const o=R.o,p=Math.floor(id/PER),k=id%PER;let page=R.pages[p];
 if(!page){const cv=document.createElement('canvas'),rows=rowsOf(R.q.rep.length,p);cv.width=COLS*R.w;cv.height=rows*R.h;cv.style.cssText=`position:absolute;left:0;top:0;width:${cv.width/R.d}px;height:${cv.height/R.d}px;transform:translate(-9999px,0);will-change:transform`;page=R.pages[p]={cv,g:cv.getContext('2d'),todo:Math.min(PER,R.q.rep.length-p*PER)}}
 const x=k%COLS*R.w,y=Math.floor(k/COLS)*R.h,g=page.g;g.save();g.setTransform(1,0,0,1,0,0);g.beginPath();g.rect(x,y,R.w,R.h);g.clip();draw(g,moment(o,R.q.rep[id]/R.q.n),o,x-R.l,y-R.t,R.z);g.restore();drawn++;
 R.have[id]=1;R.left--;if(!--page.todo)R.win.append(page.cv)};
/* forget the loops kept longest, until no more than `max` bytes are kept */
const trim=max=>{let sum=0;for(const q of parked.values())sum+=q.bytes;for(const [k,q] of parked){if(sum<=max)break;sum-=q.bytes;parked.delete(k);drop(q)}};
const drop=R=>{for(const p of R.pages)if(p)p.cv.width=0;R.win.remove();bytes-=R.bytes;R.bytes=0;R.pages=[]};
const park=m=>{const R=m.reel;if(!R)return;m.reel=null;R.win.remove();R.win.style.visibility='hidden';R.shown=-1;if(R.left||parked.has(R.key))return drop(R);parked.set(R.key,R)}; /* kept until the room is needed: the same robot is soon at the same work again */
/* shows a picture of the reel; false when it is not ready */
const reelShow=(m,id)=>{const R=m.reel,p=Math.floor(id/PER),page=R.pages[p];if(!page||page.todo)return false;
 if(R.shown!==id){const k=id%PER,old=R.shown<0?null:R.pages[Math.floor(R.shown/PER)];if(old&&old!==page)old.cv.style.transform='translate(-9999px,0)';page.cv.style.transform=`translate(${-(k%COLS)*R.w/R.d}px,${-Math.floor(k/COLS)*R.h/R.d}px)`;R.shown=id}
 if(!m.onReel){const s=size(m.o),q=R.q;live(m,moment(m.o,q.rep[q.calm]/q.n),'base'+R.key);m.g.setTransform(1,0,0,1,0,0);m.g.clearRect(R.l-s.l,R.t-s.t,R.w,R.h);m.onReel=true;R.win.style.visibility='visible'}return true};

/* ---- mounted robots */
const all=new Map();let now=0,drawn=0,count=0;
const sleeping=()=>still.matches;
const live=(m,s,k)=>{const o=m.o,c=m.cv,q=size(o);
 if(m.at!==(k=k+o.h+q.d)){if(c.width!==q.w||c.height!==q.h||m.z!==q.z){c.width=q.w;c.height=q.h;m.z=q.z;c.style.width=q.w/q.d+'px';c.style.height=q.h/q.d+'px';c.style.left=`calc(50% + ${q.l/q.d}px)`;c.style.bottom=-(q.t+q.h)/q.d+'px'}
  m.g.setTransform(1,0,0,1,0,0);m.g.clearRect(0,0,q.w,q.h);draw(m.g,s,o,-q.l,-q.t,q.z);m.at=k;drawn++}
 if(m.onReel!==false){m.onReel=false;if(m.reel)m.reel.win.style.visibility='hidden'}};
/* where in its loop a robot is now */
const paced=m=>m.o.pose==='check'?1:m.pace;
const phase=m=>{const o=m.o;if(o.pose==='antic')return Math.min(.9999,m.age/loopOf(o));if(o.pose==='walk'){const d=m.far/(stride(o.kind,o.v)*o.h/200);return ((m.p0+d)%1+1)%1}const n=loopOf(o);return n?(m.p0+m.age/(n*paced(m)))%1:undefined};
const step=(m,ms)=>{if(m.o.pose==='antic'&&(sleeping()||m.age+ms>=loopOf(m.o)))to(m,m.home);
 const o=m.o;m.age+=ms;if(o.pose==='walk'&&o.travel===undefined)m.far+=ms*stride(o.kind,o.v)*o.h/200/1250;
 const quiet=calmed(m),p=quiet?undefined:phase(m),run=o.pose==='walk'?undefined:o.r/24*ROLL,len=o.pose==='walk'?0:loopOf(o);
 if(m.from&&!quiet){m.t+=ms;const w=Math.min(1,m.t/m.last);const s=markup(o.kind,o.v,o.pose,look(o,{phase:p,ms:len,run,from:m.from,blend:w}));m.state=CREW_SEEN.state;live(m,s,'b'+w+p);if(w>=1){m.from=null;m.slot=-1;if(o.pose!=='antic'){m.show=false;m.quiet=''}}return}
 m.from=null;
 if(p===undefined){if(m.quiet!==reelKey(o)+quiet){m.quiet=reelKey(o)+quiet;const s=markup(o.kind,o.v,o.pose,look(o,{run:quiet?undefined:run}));m.state=robot(o.kind,o.v).rig?CREW_SEEN.state:null;park(m);live(m,s,'q'+m.quiet)}return}
 m.quiet='';if(o.pose==='antic'){live(m,moment(o,p),'a'+p+reelKey(o));return}
 const key=reelKey(o);if(m.reel&&m.reel.key!==key)park(m);
 const q=planOf(o),n=q.n,x=p*n;let i;
 if(!q.done){m.slot=-1;i=Math.floor(p*n/2)*2%n;const k='l'+key+(o.pose==='walk'?p:i);if(m.at!==k+o.h+dpr())live(m,moment(o,o.pose==='walk'?p:i/n),k);return}
 if(!m.reel){m.reel=parked.get(key);if(m.reel)parked.delete(key);else m.reel=newReel(o,q,key);if(m.reel){m.onReel=undefined;m.el.append(m.reel.win)}}
 /* step on in whole pictures, and only when really half a picture off: no stutter from tiny differences in timing */
 if(m.slot<0||o.pose==='walk')i=Math.round(x)%n;else{let d=x-m.slot;d-=n*Math.round(d/n);const to=m.slot+Math.round(d);i=(to%n+n)%n;if(to>=n){m.round++;m.turn=turnOf(m)}}
 m.slot=i;const id=shown(m,q,i,m.turn);m.id=id;if(m.reel&&reelShow(m,id))return;
 if(o.pose==='walk'){live(m,moment(o,p),'w'+p+o.mark+mode);return}
 const k='l'+key+'.'+id;if(m.at!==k+o.h+dpr()||m.onReel)live(m,moment(o,q.rep[id]/n),k)};
/* with many at work they take turns: each acts every second or third round and is calm between. The first round after starting always counts */
const turnOf=m=>{if(m.o.pose==='check')return true;let n=0;for(const x of all.values())if(x.o.pose==='work'&&!x.o.still)n++;const every=n<3?1:n<5?2:3;return m.round===1||(m.round+m.no)%every===0};
const shown=(m,q,i,turn)=>q.acts[i]&&!turn?q.calm:q.ids[i];
/* the joints right now, to start a change of pose from. A loop is asked for the moment it really shows */
const state=m=>{const o=m.o;if(!robot(o.kind,o.v).rig)return null;if(m.from)return m.state;const quiet=calmed(m);let p=quiet?undefined:phase(m);const q=p!==undefined&&o.pose!=='walk'&&o.pose!=='antic'&&planOf(o);
 if(q&&q.done&&m.slot>=0)p=q.rep[shown(m,q,m.slot,m.turn)]/q.n;
 markup(o.kind,o.v,o.pose,look(o,{phase:p,ms:loopOf(o),run:o.pose==='walk'?undefined:o.r/24*ROLL}));return CREW_SEEN.state};
const BUSY=['work','stuck','antic','check'],HAS=['walk','hold'],lasts=(a,b)=>{const x=HAS.includes(a),y=HAS.includes(b);return x&&y?380:a==='take'&&y?760:BUSY.includes(a)!==BUSY.includes(b)||a==='cheer'||b==='cheer'?700:480};
/* ---- antics (D-070): once in a while one robot that is busy does a little scene, then carries on. Never two at once.
   Only where the page says `fun`, so never when it's stuck, quiet or asking something. The address with ?antics plays them one after another */
const calmed=m=>m.o.still&&!m.show||sleeping();
const broken=new Set(); /* a scene that failed is never played again */
let due=0,last=null;const gapTo=()=>often?1500:(4+5*Math.random())*60000;
const ready=m=>m.o.fun&&!m.bad&&!broken.has(m.o.kind+m.o.v)&&!!robot(m.o.kind,m.o.v).antic&&(m.o.pose==='work'||m.o.pose==='stand');
const to=(m,pose)=>{const from=safely(m,()=>{m.from=state(m)});m.o={...m.o,pose};m.age=0;m.t=0;m.last=480;m.slot=-1;m.round=0;m.p0=pose==='antic'?0:.56+.4*m.luck;if(!from||sleeping())m.from=null;if(sleeping())m.show=false};
const antics=ms=>{const who=[...all.values()];if(who.some(m=>m.o.pose==='antic')){due=ms+gapTo();return}
 if(!due||ms-due>30000){due=ms+gapTo();return} /* the page was hidden or empty: not at once when you look again */
 if(ms<due||sleeping())return;
 /* from a calm moment, never in the middle of a blow */
 let c=who.filter(m=>ready(m)&&!m.from&&(calmed(m)||m.reel&&m.id===m.reel.q.calm));if(!c.length){due=ms+400;return}
 if(c.length>1)c=c.filter(m=>m.el!==last);const m=c[Math.floor(Math.random()*c.length)];last=m.el;m.home=m.o.pose;m.show=true;to(m,'antic')};
const mount=(el,o)=>{let m=all.get(el);const fresh=!m;
 if(!m){const cv=document.createElement('canvas');cv.style.cssText='position:absolute;pointer-events:none';if(getComputedStyle(el).position==='static')el.style.position='relative';el.append(cv);
  const luck=(all.size*.382+Math.random()*.2)%1;all.set(el,m={el,cv,g:cv.getContext('2d'),o:{},age:0,far:0,p0:0,luck,pace:.94+.12*luck,slot:-1,quiet:'',from:null,no:count++,round:0,turn:true})}
 const was=m.o,n={kind:'build',v:0,level:0,ai:'',pose:'stand',h:100,mark:'',flip:false,still:false,r:0,travel:undefined,...was,...o};n.mark=n.mark||'';n.flip=!!n.flip;n.still=!!n.still;
 if(was.pose==='antic'&&o.pose===m.home&&n.fun&&n.kind===was.kind&&n.v===was.v)n.pose='antic'; /* told again what it was doing: the scene goes on */
 else if(was.pose==='antic'&&o.pose!==undefined)m.show=false;
 const other=fresh||n.kind!==was.kind||n.v!==was.v,turned=n.pose!==was.pose;m.bad=m.bad&&!other&&!turned;let changed=other||['h','mark','flip','still','level','ai'].some(k=>n[k]!==was[k]);
 if(o.travel!==undefined){if(was.travel!==undefined&&n.pose==='walk'&&was.pose==='walk')m.far+=Math.abs(o.travel-was.travel);if(o.travel!==was.travel&&n.pose==='walk')changed=true}
 if(turned||other){changed=true;if(!other&&!n.still&&!sleeping()){m.from=null;safely(m,()=>{m.from=state(m)});m.t=0;m.last=lasts(was.pose,n.pose)}else m.from=null;
  const at=other?0:was.pose==='walk'?phase(m):(was.r||0)/24;
  if(was.pose==='walk'&&!other)n.r=robot(n.kind,n.v).walks?0:Math.round(at*24)%24;if(m.from&&was.pose==='walk'&&m.from.run!==undefined)m.from.run=(at*24-n.r>12?at-1:at)*ROLL;
  m.o=n;m.age=0;m.far=0;m.slot=-1;m.round=0;m.turn=true;
  /* loops begin in their quiet part, each robot at its own moment; the walk begins where the wheels stand */
  m.p0=n.pose==='walk'?(robot(n.kind,n.v).walks?.12:n.r/24):n.pose==='cheer'||n.pose==='antic'||n.pose==='check'?0:.56+.4*m.luck;if(other)n.r=0}
 m.o=n;if(changed&&!document.hidden)safely(m,()=>step(m,0))};
const unmount=el=>{const m=all.get(el);if(m){all.delete(el);park(m);m.cv.remove();m.cv.width=0}};
const nextMove=m=>{const o=m.o;if(m.from||o.pose==='antic')return 0;if(calmed(m))return m.quiet?Infinity:0;if(o.pose==='walk')return o.travel===undefined?0:Infinity;const ms=loopOf(o);if(!ms)return Infinity;const q=planOf(o);if(!q.done||m.slot<0||m.reel&&m.reel.left)return 0;
 const one=ms*paced(m)/q.n,off=phase(m)*q.n;let late=off-m.slot;late-=q.n*Math.round(late/q.n);
 for(let i=1;i<q.n;i++){const at=m.slot+i;if(at>=q.n)return Math.max(0,(i-.5-late)*one);if(shown(m,q,at,m.turn)!==m.id)return Math.max(0,(i-.5-late)*one)}return Infinity};
const wait=()=>{if(document.hidden)return Infinity;let w=Infinity;for(const m of all.values())if(!m.bad)w=Math.min(w,nextMove(m));if(due&&!sleeping()&&[...all.values()].some(ready))w=Math.min(w,Math.max(0,due-performance.now()));return w};
/* only these have pictures to prepare: not on the way between two poses, and in a pose that has a loop (take and rest have none) */
const loops=m=>!m.bad&&!m.from&&!m.quiet&&m.o.pose!=='antic'&&!m.o.still&&!sleeping()&&(m.o.pose==='walk'||loopOf(m.o)>0);
/* an error in one robot never stops the others or the page: it is reported once and that robot stands still until it is told something new */
const safely=(m,f)=>{if(m.bad)return false;try{f();return true}catch(e){const scene=m.o.pose==='antic';if(scene){m.o={...m.o,pose:m.home};m.age=0;m.slot=-1;m.show=false}m.bad=!scene;m.from=null;m.z=0;m.at='';try{if(m.reel){drop(m.reel);m.reel=null}m.cv.width=m.cv.width;m.onReel=false;m.quiet=''}catch{}console.error('Robot '+[m.o.kind,m.o.v,scene?'antic':m.o.pose].join(' ')+': '+(e.stack||e));if(scene){broken.add(m.o.kind+m.o.v);safely(m,()=>step(m,0))}return false}};
const tick=ms=>{if(document.hidden||!all.size)return;ms=ms??performance.now();const gap=now?Math.min(1e4,Math.max(0,ms-now)):0;now=ms;
 for(const m of all.values())safely(m,()=>step(m,m.from||m.o.pose==='antic'?Math.min(gap,50):gap));
 antics(ms);
 /* draw ahead a few pictures at a time */
 const end=performance.now()+2.5;
 for(const m of all.values())if(loops(m)){const q=planOf(m.o);if(!q.done){safely(m,()=>planOn(q,end));if(performance.now()>end)return}}
 for(const m of [...all.values()].filter(m=>m.reel&&m.reel.left&&loops(m)).sort((a,b)=>a.reel.left-b.reel.left)){const R=m.reel,n=R.have.length;
  for(let k=0,at=m.id>=0?m.id-m.id%PER:0;k<n&&R.left;k++){const id=(at+k)%n;if(!R.have[id]){if(!safely(m,()=>fill(R,id)))break;if(performance.now()>end)return}}}};

/* ---- where the clipboard or the reaching hand is */
const hands={},hand=(kind,v,pose,flip)=>{const key=[kind,v,pose].join();let p=hands[key];if(!p){CREW_SEEN.board=CREW_SEEN.grab=null;markup(kind,v,pose,theme(false));p=hands[key]=CREW_SEEN.board||CREW_SEEN.grab||(pose==='take'?[-76,-100,0]:[80,-100,6])}const s=flip?-1:1;return {x:p[0]*s,y:p[1],r:p[2]*s}};
still.addEventListener?.('change',()=>{for(const m of all.values()){m.quiet='';safely(m,()=>step(m,0))}});
return {box:BOX,/* how far a robot is in its loop, 0..1; undefined when it stands still */
 at:el=>{const m=all.get(el);return m&&!m.bad&&!calmed(m)?phase(m):undefined},mount,unmount,hand,tick,wait,busy:()=>wait()<Infinity,stride,
 /* three robots take turns; the fourth is rare: about one ticket in a hundred meets it, and always the same ticket. With ?rare in the address every job on the page shows its fourth */
 pick:(id,kind,taken=[])=>{if(CREW[kind]?.[RARE]&&!taken.includes(RARE)&&(every||hash('rare '+kind+' '+id)%100===0))return RARE;const f=hash(String(id))%3;for(let i=0;i<3;i++)if(!taken.includes((f+i)%3))return (f+i)%3;return f},
 /* the top bar always shows the same robot of each job; with ?rare the fourth */
 bar:kind=>every&&CREW[kind]?.[RARE]?RARE:1,
 board:(mark='')=>{const seen=CREW_SEEN.board;CREW_UID=0;const s=kit(theme(false,{mark}),'build').board(0,0,0);CREW_SEEN.board=seen;return s},
 picture:(kind,v,pose,h)=>'data:image/svg+xml;charset=utf-8,'+encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" width="${BOX.w*h/200}" height="${BOX.h*h/200}" viewBox="${BOX.x} ${BOX.y} ${BOX.w} ${BOX.h}">${markup(kind,v,pose,theme(small(h),{plain:true}))}</svg>`),
 mode:m=>{if(m===mode||!THEMES[m])return;mode=m;read.clear();for(const [k,R] of parked){parked.delete(k);drop(R)}for(const x of all.values()){if(x.reel){drop(x.reel);x.reel=null}x.quiet='';x.at='';x.slot=-1;x.onReel=undefined;safely(x,()=>step(x,0))}},
 /* for the measuring script */
 lasts,sketch:(s,g,w,h,z)=>{g.setTransform(1,0,0,1,0,0);g.clearRect(0,0,w,h);draw(g,s,{},w/2,h-6,z);return g.getImageData(0,0,w,h).data},
 whole:on=>{for(const m of all.values())if(m.reel&&m.id>=0&&m.onReel||m.wasOn){const q=planOf(m.o);if(on){m.wasOn=true;live(m,moment(m.o,q.rep[m.id]/q.n),'whole')}else{m.wasOn=false;reelShow(m,m.id)}}},
 plans:()=>[...plans.values()].filter(q=>q.done).map(q=>({key:q.key,n:q.n,pictures:q.rep.length,box:(b=>[b.w,b.h])(boxOf(q,q.o)),MB:+(need(q,boxOf(q,q.o))/1e6).toFixed(1),act:+(q.acts.reduce((a,b)=>a+b,0)/q.n).toFixed(2)})),
 stats:()=>({robots:all.size,reels:[...all.values()].filter(m=>m.reel).length,ready:[...all.values()].filter(m=>m.reel&&!m.reel.left).length,pictures:[...all.values()].reduce((n,m)=>n+(m.reel?m.reel.have.length:0),0),parked:parked.size,MB:+(bytes/1e6).toFixed(1),drawn,marks:read.size,paths:paths.size})};
})();

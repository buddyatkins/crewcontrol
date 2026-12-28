function makeDial(R,host){

/* A ticket arrives as [number, title, d(one) or o(pen), blocked by, how many wait on it, its short name, coding providers]. */
/* =============================================================== MODEL */
const $=q=>R.querySelector(q), stage=$('#stage'), art=$('#art'), reduce=matchMedia('(prefers-reduced-motion:reduce)');
const C=theme;
const esc=t=>String(t).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
/* its words and how long: "In review  12 min", "Quiet for 12 min" */
const told=(l,join)=>l.tag+(l.for?' for ':join)+span(l.min);
const span=m=>m<1?'now':m<60?m+' min':Math.floor(m/60)+' h'+(m%60?' '+m%60+' min':'');
const slug=s=>s.toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'');
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v)), lerp=(a,b,t)=>a+(b-a)*t;
function model(d){
  const m={...d,by:new Map()}, mk=(t,f,where)=>{const o={n:t[0],title:t[1],done:t[2]==='d',b:t[3]||[],x:t[4]||0,label:t[5],codedBy:t[6],checkedBy:t[7],f,where};m.by.set(o.n,o);return o};
  m.feats=d.features.map(f=>{const o={name:f.name,back:f.back,q:f.q,bug:f.bug,more:f.more,note:f.note};o.tickets=f.tickets.map(t=>mk(t,o,'ring'));
    if(f.rel) o.rel={n:-1-m.by.size,title:f.rel.title||{live:'Being tried on staging',you:'Try it on staging',wait:'Waits for staging'}[f.rel.state]||f.rel.tag,f:o,b:[],w:[],x:0,rel:true,k:f.rel.state,live:f.rel.state==='wait'?null:f.rel,up:new Set(),down:new Set()};return o});
  for(const i of d.ideas) for(const t of i.tickets) mk(t,{name:i.name},'idea');
  m.upLive=d.upkeep.live.map(t=>mk(t,{name:'Upkeep'},'upkeep'));
  const T=[...m.by.values()];
  for(const t of T){t.w=t.b.map(n=>m.by.get(n)).filter(o=>o&&!o.done);t.k=t.done?'done':'wait'}
  for(const n of d.can){const t=m.by.get(n);if(t)t.k='ready'}
  for(const l of d.live){const t=m.by.get(l.n);t.live=l;t.k=l.state}
  const walk=(t,next)=>{const s=new Set(),go=x=>next(x).forEach(o=>{if(!s.has(o)){s.add(o);go(o)}});go(t);return s};
  for(const t of T){t.down=walk(t,x=>T.filter(o=>!o.done&&o.w.includes(x)));t.up=walk(t,x=>x.w)}
  for(const t of T) if(t.k==='wait'&&[...t.up].some(o=>o.k==='stuck')) t.k='behind';
  const depth=t=>t.w.reduce((v,o)=>Math.max(v,1+depth(o)),0), rank={done:0,stuck:1,you:2,live:3,hold:4,ready:5,wait:7,behind:8};
  for(const f of m.feats){f.D=f.tickets.filter(t=>t.done).length;f.N=f.tickets.length;f.left=f.N-f.D;
    f.seq=[...f.tickets,...(f.rel?[f.rel]:[])].sort((a,b)=>rank[a.k]-rank[b.k]||(a.live?b.x-a.x:depth(a)-depth(b)))}
  for(const f of m.feats) if(f.rel) m.by.set(f.rel.n,f.rel);
  m.play=m.feats.filter(f=>f.left||f.rel); m.segs=m.play.reduce((s,f)=>s+f.left+(f.rel?1:0),0);
  m.fin=[...m.feats.filter(f=>!f.left&&!f.rel)];
  m.left=m.play.reduce((s,f)=>s+f.left,0);
  const idea=T.filter(t=>t.where==='idea');
  m.ever=[T.filter(t=>t.done).length+d.upkeep.done,m.feats.reduce((s,f)=>s+f.N,0)+idea.length+d.upkeep.done+d.upkeep.open];
  m.can=d.can.map(n=>m.by.get(n)).sort((a,b)=>b.x-a.x);
  return m;
}
/* =============================================================== DRAWING */
const pen=document.createElement('canvas').getContext('2d');
const tw=(s,z,w=500)=>{pen.font=`${w} ${z}px "Avenir Next",Avenir,system-ui,sans-serif`;return pen.measureText(s).width};
const txt=(x,y,s,z=16,w=500,col=C.ink,a='start',x2='')=>`<text x="${x.toFixed(1)}" y="${y.toFixed(1)}" text-anchor="${a}" style="font-size:${z}px;font-weight:${w};fill:${col}" ${x2}>${esc(s)}</text>`;
function row(x,y,parts,a='start',gap=8){const ws=parts.map(p=>tw(p[0],p[1],p[2])),W=ws.reduce((q,v)=>q+v,0)+gap*(parts.length-1);let X=a==='end'?x-W:a==='middle'?x-W/2:x,o='';parts.forEach((p,i)=>{o+=txt(X,y,p[0],p[1],p[2],p[3]);X+=ws[i]+gap});return {o,W}}
function wrap(s,z,w,max){const q=s.split(' '),out=[];let l='';for(const p of q){const n=l?l+' '+p:p;if(l&&tw(n,z,w)>max){out.push(l);l=p}else l=n}out.push(l);return out}
/* a text that ends in dots where the room ends */
const dots=(s,z,w,max)=>{if(tw(s,z,w)<=max)return s;let n=s.length;while(n>3&&tw(s.slice(0,n)+'…',z,w)>max)n--;return s.slice(0,n).trimEnd()+'…'};
/* a robot, h tall, feet at x,y */
const man=(who,v,pose,x,y,h,tip='')=>{const k=h/200,b=Robots.box;return `<g ${tip?`data-tip="${tip}"`:''}><image data-bot="${who},${v},${pose}" href="${Robots.picture(who,v,pose,h*Z*Math.min(2,devicePixelRatio||1))}" x="${(x+b.x*k).toFixed(1)}" y="${(y+b.y*k).toFixed(1)}" width="${b.w*k}" height="${b.h*k}"/></g>`};
/* nobody is there: only the outline of a robot */
const nobody=(x,y,h)=>`<g transform="translate(${x} ${y}) scale(${h/200})" fill="${C.bg}" stroke="${C.stopInk}" stroke-width="8" stroke-dasharray="15 11"><path d="M-46-128H46L36-34H-36zM-30-34V-4H-6V-34M30-34V-4H6V-34"/><rect x="-31" y="-192" width="62" height="56" rx="8"/></g>`;
const pt=(g,a,r)=>{const q=(a-90)*Math.PI/180;return [g.cx+r*Math.cos(q),g.cy+r*Math.sin(q)]}, xy=p=>p[0].toFixed(1)+' '+p[1].toFixed(1);
const arc=g=>{const b=Math.min(g.b,g.a+359.9),l=b-g.a>180?1:0;return `M${xy(pt(g,g.a,g.r1))}A${g.r1} ${g.r1} 0 ${l} 1 ${xy(pt(g,b,g.r1))}L${xy(pt(g,b,g.r0))}A${g.r0} ${g.r0} 0 ${l} 0 ${xy(pt(g,g.a,g.r0))}Z`};
const LOOK=k=>({done:[C.track,C.track],stuck:[C.stop,C.stop],you:[C.amberLine,C.amberLine],live:[C.bg,C.track],hold:[C.bg,C.trackTodo],ready:[C.bg,C.go],behind:[C.stopSoft,C.stopSoft],wait:[C.ring,C.ring]})[k];
const stateText=t=>t.done?'Done':t.rel?(t.live?told(t.live,', '):'One feature at a time'):t.live?told(t.live,', '):t.k==='ready'?S?.m.shut?'Ready to start':'Can start now':t.w.length?'After '+t.w[0].title+(t.w.length>1?' and '+(t.w.length-1)+' more':''):'Not started';
const tipOf=t=>esc(t.title)+'|'+(t.codedBy?'Code by '+esc(t.codedBy)+' · ':'')+(t.checkedBy?'Review by '+esc(t.checkedBy)+' · ':'')+esc(stateText(t))+(t.x&&!t.done?', '+t.x+' wait on it':'');
/* a thread keeps to the lane between the ring and the middle */
function thread(g,a,b,r,inner,shift){let d=((b-a+540)%360)-180;const D=clamp(12+Math.abs(d)*1.15,14,r-inner)-shift;let o='';for(let i=0;i<=36;i++){const t=i/36,q=pt(g,a+d*t,r-D*Math.pow(Math.sin(Math.PI*t),.95));o+=(i?'L':'M')+xy(q)}return o}
/* from a place outside the ring round to angle a, as points; e keeps clear of the ticket's own edge */
const rim=(g,x,y,a,r,e=0)=>{const p=Math.atan2(y-g.cy,x-g.cx)*180/Math.PI+90;let d=((a-p+540)%360)-180;if(e<0&&Math.abs(d)<-e)return [pt(g,p,r-5)];d+=Math.sign(d)*e;const n=Math.max(1,Math.ceil(Math.abs(d)/1.5));return [...Array(n+1)].map((_,i)=>pt(g,p+d*i/n,r))};
const path=q=>'M'+q.map(xy).join('L');
/* the hazard line, from the end of the one under the header round to the ticket it waits for */
const wire=(pts,hue)=>{const way=route(pts,18);return `<path d="${way.d}" fill="none" stroke="${hue||C.amberLine}" stroke-width="11"/>`+(hue?'':`<path d="${hazardCuts(way,11)}" fill="${C.bg}"/>`)};
const PH=46, LINE=192;
let W=1440,H=900,Z=1,S=null;           // S is what's on screen: scene, open feature, shapes

function ringOf(m){const top=m.top,room=H-54-top-8,R=Math.min(300,room/2);return {top,cx:W/2,cy:top+8+room/2,R,r1:R,r0:R-46}}
/* small solid marks, one per finished feature, oldest first; the circle stays the same size however many there are */
function marks(m,g,r1,r0,full,put){
  const n=m.fin.length;if(!n)return [];const qs=[...new Set(m.fin.map(f=>f.q))],gapG=qs.length>1?(full?5:7):0,px=360/(2*Math.PI*r1),step=Math.min(full?360:15*px,(360-gapG*qs.length)/n),sp=Math.min(step*.24,(full?4:3)*px);
  let a=gapG/2,last=m.fin[0].q;const groups=[];let cur={q:last,a,n:0};
  for(const f of m.fin){if(f.q!==last){cur.b=a;groups.push(cur);a+=gapG;last=f.q;cur={q:f.q,a,n:0}}
    f.a=a+step/2;cur.n++;put('cap:'+f.name,{...g,a:a+sp/2,b:a+step-sp/2,r1,r0,fill:C.track,stroke:C.track,sw:0},`data-tip="${esc(f.name)}|${m.live1==='finished'?'Finished':'Live'}, ${f.N} tickets" data-mark="${esc(f.name)}"${f.tickets?` data-open="${slug(f.name)}"`:''}`);a+=step}
  cur.b=a;groups.push(cur);return groups}

function drawScene(m){
  const G=ringOf(m),g={cx:G.cx,cy:G.cy},{R,top}=G,RI=G.r0,CX=G.cx,CY=G.cy,shapes=new Map(),put=(k,s,at)=>shapes.set(k,{...s,at});
  let under='',thr='',over='';
  const px=180/(Math.PI*(R-23));
  /* ---- the ring: each open ticket is one segment, everything done in a feature is one solid block */
  const quiet=!m.play.length, CAP=36*px, MIN=14*px, nc=m.play.filter(f=>f.D).length;
  const U=Math.min(9,(360-MIN*m.play.length-CAP*nc)/m.segs), GAP=(360-CAP*nc-U*m.segs)/Math.max(1,m.play.length);
  let a=GAP/2;
  for(const f of m.play){f.a=a;f.b=a+(f.D?CAP:0)+(f.left+(f.rel?1:0))*U;f.m=(f.a+f.b)/2;a=f.b+GAP;f.side=f.m<180?1:-1;
    let p=f.side>0?f.a:f.b;const s=Math.min(.55*px*2,U*.12),step=(w,fn)=>{const q=p+w*f.side;fn(Math.min(p,q),Math.max(p,q));p=q};
    const at=`data-f="${esc(f.name)}" data-open="${slug(f.name)}"`;
    if(f.D){step(CAP,(x,y)=>{f.cap=(x+y)/2;put('cap:'+f.name,{...g,a:x+s,b:y-s*2,r1:R,r0:RI,fill:C.track,stroke:C.track,sw:0},at+` data-tip="${esc(f.name)}|${f.D} done"`)});
      over+=txt(...pt(g,f.cap,R-23).map((v,i)=>v+(i?5.5:0)),String(f.D),16,700,C.bg,'middle')}
    for(const t of f.seq) if(!t.done) step(U,(x,y)=>{t.a=(x+y)/2;t.e=(y-x)/2-s;const [fi,st]=LOOK(t.k),bold=fi!==st,up=t.live?6:0;
      put('t:'+t.n,{...g,a:x+s,b:y-s,r1:R+up-(bold?1.2:0),r0:RI+(bold?1.2:0),fill:fi,stroke:st,sw:bold?Math.min(2.6,U/px*.2):0,home:'cap:'+f.name},at+` data-id="${t.n}" data-tip="${tipOf(t)}"`)})}
  if(!quiet) under+=`<circle cx="${CX}" cy="${CY}" r="${RI -3}" fill="${C.panel}" />`;
  /* ---- finished features: small marks round the middle; when nothing is in play they are the ring */
  const mr=R*.4, groups=quiet?marks(m,g,R-6,R-38,true,put):marks(m,g,mr,mr-13,false,put);
  if(!quiet&&m.fin.length) under+=`<circle cx="${CX}" cy="${CY}" r="${mr-6.5}" fill="none" stroke="${C.ring}" stroke-width="2"/>`;
  /* ---- threads */
  const all=[...m.by.values()].filter(t=>!t.done);let i=0;
  if(!quiet) for(const q of all.filter(t=>t.where==='ring')){const to=all.filter(t=>t.where==='ring'&&t.w.includes(q));if(!to.length)continue;
    const loud=!!q.live,c={stuck:C.stop,you:C.amberLine}[q.k]||C.back,sh=loud?(i++%5)*6:9;
    for(const t of to) thr+=`<path class="th${loud?' def':''}" data-from="${q.n}" data-to="${t.n}" d="${thread(g,q.a,t.a,RI -6,mr+10,sh)}" fill="none" stroke="${c}" stroke-width="${q.k==='stuck'||q.k==='you'?2.2:1.8}" stroke-opacity=".85" stroke-linecap="round"/>`;
    if(loud) thr+=`<circle cx="${pt(g,q.a,RI -6)[0]}" cy="${pt(g,q.a,RI -6)[1]}" r="4.400" fill="${{stuck:C.stop,you:C.amberLine}[q.k]||C.track}"/>`}
  /* ---- names and people keep to the curve of the ring */
  const hug=(y0,y1,r)=>{const d=CY<y0?y0-CY:CY>y1?CY-y1:0;return Math.max(24,Math.sqrt(Math.max(0,r*r-d*d)))};
  for(const side of [1,-1]){
    const E=[];
    for(const f of (side>0?m.play:[...m.play].reverse()).filter(f=>f.side===side)){
      const live=f.seq.filter(t=>t.live).sort((p,q)=>pt(g,p.a,R)[1]-pt(g,q.a,R)[1]), rd=f.seq.filter(t=>t.k==='ready').length, queued=f.rel&&!f.rel.live, far=f.seq.filter(t=>!t.done).every(t=>t.up.size&&[...t.up].some(o=>o.f!==f)), src=far&&[...f.seq.find(t=>!t.done).up].find(o=>o.f!==f);
      const sub=f.note?[f.note[0],f.note[1]==='bad'?C.stopInk:C.ink2]:queued?['Next for staging',C.ink2]:live.length?f.back?['Came back',C.ink2]:null:rd?[rd+(m.shut?' ready':' can start'),m.shut?C.ink2:C.go]:src?['After '+src.f.name,C.ink2]:f.more?['Another milestone follows',C.ink2]:null;
      const aim=f.cap??(live[0]?live[0].a:f.m);
      E.push({f,sub,aim,h:26+(sub?20:0),gap:20,y:pt(g,live.length?aim:f.m,R)[1]-(live.length?16:12)});
      live.forEach(t=>E.push({t,gap:18,y:pt(g,t.a,R)[1]-20}))}
    /* rows: how tall depends on how the title wraps, and that on how far down the curve it is */
    const lim=side>0?W-52:52, lo=top+4, hi=H-(side>0?134:160);
    const size=e=>{if(!e.t)return;const x=CX+side*(hug(e.y,e.y+56,R+18)+50);e.w=Math.max(170,Math.min(330,Math.abs(lim-x)));e.lines=wrap(e.t.title,16,600,e.w);e.h=e.lines.length*19+25};
    for(let pass=0;pass<4;pass++){E.forEach(e=>{e.y0??=e.y;e.y=e.y0;size(e)});for(let k=0;k<400;k++)E.forEach((e,i)=>{e.y=clamp(e.y,lo,hi-e.h);if(i){const p=E[i-1],d=p.y+p.h+e.gap-e.y;if(d>0){e.y+=d/2;p.y-=d/2}}});E.forEach(size)}
    for(const e of E){
      const end=side>0?'start':'end';
      if(e.f){const f=e.f,x=CX+side*(hug(e.y,e.y+e.h,R+18)+16),parts=f.rel?[[f.name,21,700,C.ink],[f.N>1?'all '+f.N+' built':'built',16,500,C.ink2]]:[[f.name,21,700,C.ink],...(f.bug?[['Bug',16,600,C.ink2]]:[]),[f.left+' left',21,600,C.track],['of '+f.N,16,500,C.ink2]];
        parts[0][0]=dots(f.name,21,700,Math.abs((side>0?W-24:24)-x)-parts.slice(1).reduce((v,p)=>v+tw(p[0],p[1],p[2])+9,0));
        const r=row(x,e.y+20,parts,end,9);
        over+=`<g class="open t" tabindex="0" role="button" data-f="${esc(f.name)}" data-open="${slug(f.name)}" aria-label="Open ${esc(f.name)}"><rect x="${side>0?x-6:x-r.W-6}" y="${e.y-3}" width="${r.W+12}" height="${e.h+4}" fill="transparent"/>${r.o}${e.sub?txt(x,e.y+40,e.sub[0],15.5,600,e.sub[1],end):''}</g>`;
        const p=pt(g,e.aim,R+5);if(!e.f.seq.some(t=>t.live))under+=`<path d="M${x-side*7} ${e.y+13}L${xy(p)}" stroke="${C.trackTodo}" stroke-width="1.800" stroke-linecap="round"/>`;
      }else{const t=e.t,l=t.live,feet=e.y+e.h-3,h=hug(e.y,e.y+e.h+4,R+18),X=CX+side*(h+24),x=CX+side*(h+56);t.feet=feet;t.X=X;
        const loud={stuck:C.stop,you:C.amberLine}[t.k];
        if(!m.asks.some(q=>askT(m,q)===t&&q.side===side)) under+=`<path d="${path([[X-side*12,feet-14],...rim(g,X-side*14,feet-14,t.a,R+11,-t.e*.7)])}" fill="none" stroke="${loud||C.trackTodo}" stroke-width="${loud?2.6:1.8}" stroke-linecap="round" stroke-linejoin="round"/>`;
        e.lines.forEach((s,i)=>over+=txt(x,e.y+14+i*19,s,16,600,C.ink,end));
        const fy=e.y+14+e.lines.length*19+1,wait=t.x?[[t.x+' wait',15.5,700,t.k==='stuck'?C.stopInk:C.ink]]:[], tag=told({...l,tag:dots(l.tag,15.5,700,Math.abs((side>0?W-24:24)-x)-(t.x?tw(t.x+' wait',15.5,700)+10:0)-96)},'  ');
        if(t.k==='stuck'){const w=tw(tag,15.5,700)+18;over+=(l.chat?`<g class="open" tabindex="0" role="button" data-chat="${esc(l.chat)}" data-tip="${esc(t.title)}|Open its chat">`:'')+`<rect x="${side>0?x-2:x-w+2}" y="${fy-15}" width="${w}" height="20" rx="3" fill="${C.stop}"/>`+txt(x+side*7,fy,tag,15.5,700,C.onStop,end)+(l.chat?'</g>':'')+(wait.length?txt(x+side*(w+7),fy,wait[0][0],15.5,700,C.stopInk,end):'')}
        else over+=row(x,fy,side>0?[[tag,15.5,t.k==='you'?700:500,t.k==='you'?C.amber:C.ink2],...wait]:[...wait.reverse(),[tag,15.5,t.k==='you'?700:500,t.k==='you'?C.amber:C.ink2]],end,10).o;
        over+=`<g data-id="${t.n}" data-tip="${tipOf(t)}">${l.who?man(l.who,l.v,l.pose,X,feet,PH):nobody(X,feet,PH)}<rect x="${X-22}" y="${feet-PH}" width="44" height="${PH}" fill="transparent"/></g>`}
    }
  }
  /* ---- what waits on the owner hangs from the header's line */
  for(const q of m.asks){const t=askT(m,q);q.side=t.f.side;
    const sd=q.side,y=t.feet+5.5,ed=sd>0?W-35.5:35.5;
    under+=wire([...(sd>0?[[W-30-19.500,LINE]]:[]),[ed,LINE],[ed,y],[t.X-sd*14,y],...rim(g,t.X-sd*16,y,t.a,R+12,t.e)],q.hue)}
  /* ---- the middle */
  let mid;
  if(quiet){mid=txt(CX,CY -6,m.fin.length?'Nothing in play':'Nothing planned yet',34,700,C.ink,'middle','letter-spacing="-.6"')+(m.fin.length?txt(CX,CY+26,m.fin.length+(m.fin.length>1?' features ':' feature ')+m.live1,19,600,C.ink2,'middle'):'')+(m.latest?row(CX,CY+54,[[m.latest[0],16,700,C.track],[m.latest[1].toLowerCase(),16,500,C.ink2]],'middle',6).o:'');
    ['owner','design','plan','manage','build','review','release','watch'].forEach((w,i)=>{const an=(i-3.5)*8.5,p=pt(g,an,R-6);over+=man(w,1,'rest',p[0],p[1]+7,58)});
    for(const q of groups){const am=(q.a+q.b)/2,p=pt(g,am,R+16),r=p[0]>CX;over+=row(p[0]+(r?6:-6),p[1]-2,[[m.groups[q.q],19,700,C.ink]],r?'start':'end').o+txt(p[0]+(r?6:-6),p[1]+19,q.n+(q.n>1?' features':' feature'),15.5,500,C.ink2,r?'start':'end')}
  }else{const out=m.play.length;mid=txt(CX,CY+12,String(m.left||out),68,600,C.ink,'middle','letter-spacing="-2"')+txt(CX,CY+36,!m.left?'built, not '+m.live1+' yet':(n=>n.length===1?'left in '+n[0].name:'left in '+n.length+' features')(m.play.filter(f=>f.left)),16,600,C.ink2,'middle');
    if(m.fin.length){const s=m.fin.length+' '+m.live1,w=tw(s,15.5,600);mid+=`<rect x="${CX-w/2-9}" y="${CY+49}" width="6" height="12" rx="1.500" fill="${C.track}"/>`+txt(CX+7,CY+60,s,15.5,600,C.ink2,'middle')}}
  over+=`<g id="mid">${mid}</g>`;
  /* ---- upkeep and ideas: outside the ring, counted and closed */
  const u=m.upkeep,ut=u.done+u.open,bw=250,y0=H-(m.upLive.length?122:66);
  if(ut) over+=`<g data-tip="Upkeep|${u.done} done, ${u.open} left">`+row(30,y0,[['Upkeep',21,700,C.ink],[u.open+' left',21,600,C.track],['of '+ut,16,500,C.ink2]],'start',9).o
    +`<rect x="30" y="${y0+10}" width="${bw}" height="13" rx="2" fill="${C.ring}"/><rect x="30" y="${y0+10}" width="${bw*u.done/ut}" height="13" rx="2" fill="${C.track}"/></g>`;
  m.upLive.forEach((t,i)=>{const fy=H-22,x=52;const ln=wrap(t.title,16,600,350);over+=`<g data-id="${t.n}" data-tip="${tipOf(t)}">${man(t.live.who,t.live.v,t.live.pose,x,fy,PH)}</g>`+ln.map((s,j)=>txt(86,fy-22-(ln.length-1-j)*19,s,16,600,C.ink)).join('')+row(86,fy-2,[[told(t.live,'  '),15.5,500,C.ink2],...(t.x?[[t.x+' wait',15.5,700,C.track]]:[])],'start',10).o;
    for(const z of all.filter(z=>z.where==='ring'&&z.w.includes(t))){const p=pt(g,z.a,R+4),q=pt(g,z.a,R+46),sx=86+Math.max(...ln.map(s=>tw(s,16,600)))+10;thr+=`<path class="th def" data-from="${t.n}" data-to="${z.n}" d="M${sx} ${fy-28}C${sx+60} ${fy-28} ${xy(q)} ${xy(p)}" fill="none" stroke="${C.back}" stroke-width="2" stroke-linecap="round"/><circle cx="${p[0]}" cy="${p[1]}" r="3.500" fill="${C.back}"/>`}});
  const iw=tw(m.ideas.length+(m.ideas.length>1?' ideas':' idea'),17,600)+34;
  if(m.ideas.length) over+=`<g class="open" id="ideas" tabindex="0" role="button" aria-label="Ideas"><rect x="${30+bw+26}" y="${y0-9}" width="${iw}" height="34" rx="4" fill="${C.bg}" stroke="${C.trackTodo}" stroke-width="2" stroke-dasharray="4 5" stroke-linecap="round"/>${txt(30+bw+26+iw/2,y0+14,m.ideas.length+(m.ideas.length>1?' ideas':' idea'),17,600,C.ink2,'middle')}</g>`;
  /* ---- what can start, and the long count */
  const rx=W-30;let ex=rx;
  for(const [n,w] of [[m.ever[0],'of '+m.ever[1]+' ever'],...(m.today[0]||m.today[1]?[[m.today[1],'added'],[m.today[0],'done today']]:[])]){const q=row(ex,H-18,[[String(n),16,700,C.ink],[w,15.5,500,C.ink2]],'end',5);over+=q.o;ex-=q.W+20}
  if(m.can.length){const n=Math.min(2,m.can.length),yc=H-54-n*24;let wide=tw(m.shut?'Ready to start':'Can start now',19,700)+tw(String(m.can.length),19)+8-22;const L=m.can.slice(0,n).map(t=>{const p=[[t.title,16,600,C.ink],...(t.x?[[t.x+' wait',15.5,700,C.track]]:[])],w=tw(t.title,16,600)+(t.x?tw(t.x+' wait',15.5,700)+10:0);wide=Math.max(wide,w);return [t,p]});
    const x=rx-wide-22;over+=row(x,yc,[[m.shut?'Ready to start':'Can start now',19,700,C.ink],[String(m.can.length),19,500,C.ink2]]).o;
    L.forEach(([t,p],i)=>{const y=yc+25+i*24;over+=`<g data-id="${t.n}" data-tip="${esc(t.title)}|${esc(t.f.name)}${t.x?', '+t.x+' wait on it':''}"><circle cx="${x+7}" cy="${y-5}" r="5.500" fill="${C.bg}" stroke="${C.go}" stroke-width="3.500"/>${row(x+22,y,p,'start',10).o}</g>`})}
  return {shapes,under,thr,over,mid,g};
}

const askT=(m,q)=>q.f?m.feats.find(f=>f.name===q.f).rel:m.by.get(q.n), askN=(m,q)=>q.n2??askT(m,q).x;
/* ---- one feature, opened: every ticket, finished ones too */
function drawOpen(m,f){
  const top=m.top-4,shapes=new Map(),y0=top+58,room=H-54-y0,R=Math.min(190,room/2-34),g={cx:256,cy:y0+room/2+8},RI=R-42,GAP=360/(2*Math.PI*R)*3;
  let thr='',over='',under=`<circle cx="${g.cx}" cy="${g.cy}" r="${RI -3}" fill="${C.panel}" />`;const U=360/f.seq.length;
  f.seq.forEach((t,i)=>{t.o=(i+.5)*U;const [fi,st]=LOOK(t.k),bold=fi!==st,s=Math.min(GAP/2,U*.12);shapes.set(t.done?'d:'+f.name+':'+i:'t:'+t.n,{...g,a:i*U+s,b:(i+1)*U-s,r1:R+(t.live?5:0)-(bold?1.2:0),r0:RI+(bold?1.2:0),fill:fi,stroke:st,sw:bold?2.4:0,home:'cap:'+f.name,at:`data-id="${t.n}" data-tip="${tipOf(t)}"`})});
  for(const q of f.seq) if(!q.done) for(const t of f.seq) if(!t.done&&t.w.includes(q)) thr+=`<path class="th${q.live?' def':''}" data-from="${q.n}" data-to="${t.n}" d="${thread(g,q.o,t.o,RI -6,62,0)}" fill="none" stroke="${{stuck:C.stop,you:C.amberLine}[q.k]||C.back}" stroke-width="1.900" stroke-opacity=".85"/>`;
  const live=f.seq.filter(t=>t.live);live.forEach(t=>t.po=t.o);const need=PH/(R+34)*180/Math.PI;for(let k=0;k<60;k++)for(let i=1;i<live.length;i++){const d=live[i].po-live[i-1].po;if(d<need){live[i].po+=(need-d)/2;live[i-1].po-=(need-d)/2}}
  for(const t of live){const p=pt(g,t.po,R+34),l=t.live;under+=`<path d="M${xy(pt(g,t.o,R+5))}L${xy(pt(g,t.po,R+18))}" stroke="${{stuck:C.stop,you:C.amberLine}[t.k]||C.track}" stroke-width="2.600" stroke-linecap="round"/>`;over+=`<g data-id="${t.n}" data-tip="${tipOf(t)}">${l.who?man(l.who,l.v,l.pose,p[0],p[1]+PH/2,PH -4):nobody(p[0],p[1]+PH/2,PH -4)}</g>`}
  const mid=f.left?txt(g.cx,g.cy+12,String(f.left),60,600,C.ink,'middle')+txt(g.cx,g.cy+37,'left of '+f.N,17,600,C.ink2,'middle'):txt(g.cx,g.cy+12,String(f.N),60,600,C.ink,'middle')+txt(g.cx,g.cy+37,f.rel?'all built':'done',17,600,C.ink2,'middle');
  over+=`<g id="mid">${mid}</g>`;
  const sw=t=>`<i style="background:${LOOK(t.k)[0]};border-color:${LOOK(t.k)[1]}"></i>`, tk=t=>`<div class="tk${t.done?' did':''}" data-id="${t.n}">${sw(t)}<span class="num">${t.rel?'':esc(t.label)}</span><span class="nm">${esc(t.title)}${t.codedBy?' · '+esc(t.codedBy):''}${t.checkedBy?' · Review by '+esc(t.checkedBy):''}${t.live?`<br><span class="tag" style="color:${{stuck:C.stop,you:C.amberLine}[t.k]||C.ink2}">${esc(told(t.live,', '))}</span>`:''}</span>${t.done?'':t.w.length?`<span class="af">after ${esc(t.w[0].label)}${t.w.length>1?' +'+(t.w.length-1):''}</span>`:t.x?`<span class="af"><b>${t.x} wait</b></span>`:''}</div>`;
  const grp=(n,q)=>q.length?`<h3>${n}<span>${q.length}</span></h3>`+q.map(tk).join(''):'';
  const html=`<button id="back" style="top:${top+4}px"><svg viewBox="0 0 16 16"><path d="M10 2.500 4.500 8l5.500 5.500" fill="none" stroke="currentColor" stroke-width="2.600" stroke-linecap="round" stroke-linejoin="round"/></svg>All features</button>
   <div id="list" style="left:500px;top:${top}px;width:${W-500-30}px"><h1>${esc(f.name)}<span><b>${f.left?f.left+' left':f.rel?'Built, not '+m.live1+' yet':m.live1==='finished'?'Finished':'Live'}</b> ${f.left?'of '+f.N:f.N+' tickets'}</span></h1><div id="cols" style="height:${H-top-40-8-44}px">${grp('Working',live)}${grp('Can start',f.seq.filter(t=>t.k==='ready'))}${grp('Waiting',f.seq.filter(t=>t.k==='wait'||t.k==='behind'))}${grp('Done',f.seq.filter(t=>t.done))}</div></div>`;
  return {shapes,under,thr,over,mid,g,html};
}

/* =============================================================== MOVING BETWEEN PICTURES */
const NS='http://www.w3.org/2000/svg', L=Object.fromEntries(['under','thr','segs','over'].map(k=>[k,art.appendChild(document.createElementNS(NS,'g'))]));
const hex=c=>[1,3,5].map(i=>parseInt(c.slice(i,i+2),16)), mix=(a,b,t)=>a===b?a:'#'+hex(a).map((v,i)=>Math.round(lerp(v,hex(b)[i],t)).toString(16).padStart(2,'0')).join('');
const paint=(el,s)=>{el.setAttribute('d',arc(s));el.setAttribute('fill',s.fill);el.setAttribute('stroke',s.stroke);el.setAttribute('stroke-width',s.sw);el.style.opacity=s.op??''};
let raf=0;
function show(scene,openSlug,still){
  const m=scene,f=openSlug&&m.feats.find(f=>slug(f.name)===openSlug);
  if(f&&f.side===undefined) drawScene(m);
  for(const q of m.asks) q.side=undefined;
  drawScene(m); const P=f?drawOpen(m,f):drawScene(m);      // twice: the first pass finds each ticket's side
  const old=S&&S.shapes, was=S;
  S={scene,open:f&&slug(f.name),m,...P};
  cancelAnimationFrame(raf); art.classList.remove('hov'); $('#tip').hidden=true; $('#pop').hidden=true;
  const move=old&&!still&&!reduce.matches; R.host.classList.toggle('moving',!!move);
  art.setAttribute('viewBox',`0 0 ${W} ${H}`);art.style.width=W+'px';art.style.height=H+'px';
  for(const k of ['under','thr','over']) L[k].innerHTML=`<g class="${move?'fade':''}">${P[k]}</g>`;
  $('#page').innerHTML=P.html?`<div class="${move?'fade':''}">${P.html}</div>`:'';
  /* a very long feature: the oldest finished titles step back, and the ring still names them */
  const cl=$('#cols');if(cl){const did=[...cl.querySelectorAll('.did')];let n=0;while(cl.scrollWidth>cl.clientWidth+2&&did.length>1){if(!n)cl.insertAdjacentHTML('beforeend','<div class="tk more"></div>');did.pop().remove();n++;cl.lastChild.innerHTML='<span class="af" style="margin-left:43px">'+n+' more on the ring</span>'}}
  L.segs.innerHTML=''; const jobs=[];
  const born=(k,s)=>{const c=s.home&&old&&old.get(s.home);return c?{...c}:{...s,r1:(s.r1+s.r0)/2+1,r0:(s.r1+s.r0)/2-1,op:0}};
  const node=(s)=>{const e=document.createElementNS(NS,'path');e.setAttribute('class','t');e.setAttribute('stroke-linejoin','round');L.segs.appendChild(e);return e};
  if(move) for(const [k,s] of old) if(!P.shapes.has(k)){       // leaves: into its feature's block or mark if there is one
    const back=P.shapes.get(s.home), into=back||[...P.shapes.values()].find(z=>z.home===k), e=node();jobs.push([e,s,into?{...into,fill:C.track,stroke:C.track,sw:0}:{...s,r1:(s.r1+s.r0)/2+1,r0:(s.r1+s.r0)/2-1,op:0},true])}
  for(const [k,s] of P.shapes){const e=node();e._k=k;e._s=s;for(const q of (s.at||'').matchAll(/([\w-]+)="([^"]*)"/g)) e.setAttribute(q[1],q[2].replace(/&quot;/g,'"').replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&amp;/g,'&'));
    if(move) jobs.push([e,old.get(k)||born(k,s),s]); else paint(e,s)}
  if(!move) return;
  const T0=performance.now(),D=1050,ease=t=>t<.5?4*t*t*t:1-Math.pow(-2*t+2,3)/2;
  const step=now=>{const t=Math.min(1,(now-T0)/D),c=Math.min(1,t/.35),q=ease(clamp((t-.12)/.88,0,1));
    for(const [e,a,b,gone] of jobs){if(t>=1){gone?e.remove():paint(e,b);continue}
      paint(e,{cx:lerp(a.cx,b.cx,q),cy:lerp(a.cy,b.cy,q),a:lerp(a.a,b.a,q),b:lerp(a.b,b.b,q),r1:lerp(a.r1,b.r1,q),r0:lerp(a.r0,b.r0,q),fill:mix(a.fill,b.fill,c),stroke:mix(a.stroke,b.stroke,c),sw:lerp(a.sw,b.sw,c),op:lerp(a.op??1,b.op??1,q)})}
    if(t<1) raf=requestAnimationFrame(step); else R.host.classList.remove('moving')};
  step(T0);
}

/* =============================================================== POINTING, OPENING, GOING BACK */
let at='';
function point(el){
  const id=el&&el.closest('[data-id]')?.dataset.id, fn=!id&&el&&el.closest('.open[data-f]')?.dataset.f, key=id||fn||'';
  if(key===at) return; at=key; const t=id&&S.m.by.get(+id), keep=new Set(t?[t,...t.down,...t.up].map(o=>String(o.n)):[]), on=!!(t&&(!t.done)&&keep.size>1)||!!fn;
  art.classList.toggle('hov',on);
  art.querySelectorAll('.t').forEach(p=>p.classList.toggle('keep',on&&(fn?p.dataset.f===fn:p.dataset.id?keep.has(p.dataset.id):p.classList.contains('open')||!!p.dataset.mark)));
  art.querySelectorAll('.th').forEach(p=>p.classList.toggle('on',on&&!fn&&(p.dataset.from===id||p.dataset.to===id)));
  R.querySelectorAll('.tk').forEach(p=>{p.classList.toggle('hot',p.dataset.id===id);p.classList.toggle('off',on&&!keep.has(p.dataset.id))});
  const g=S.g, n=t&&!t.done&&(t.x||t.up.size), el2=$('#mid'); if(el2) el2.innerHTML=n?txt(g.cx,g.cy+12,String(n),64,600,C.ink,'middle')+txt(g.cx,g.cy+37,t.x?(n>1?'wait on it':'waits on it'):'to finish first',16,600,C.ink2,'middle'):S.mid;
}
const tp=$('#tip');
stage.addEventListener('pointermove',e=>{point(e.target);const g=e.target.closest('[data-tip]');tp.hidden=!g;if(!g)return;const [a,b]=g.dataset.tip.split('|');tp.innerHTML=`<b>${esc(a)}</b><span>${esc(b||'')}</span>`;tp.style.left=clamp(e.clientX-tp.offsetWidth/2,8,innerWidth-tp.offsetWidth-8)+'px';tp.style.top=(e.clientY-tp.offsetHeight-16)+'px'});
stage.addEventListener('pointerleave',()=>{point(null);tp.hidden=true});
const goBack=()=>host.open(null);
function ideas(){const p=$('#pop');p.hidden=!p.hidden;if(p.hidden)return;p.innerHTML='<b>Ideas</b><div style="columns:'+(S.m.ideas.length>10?2:1)+';column-gap:34px">'+S.m.ideas.map(i=>`<div>${esc(i.name)}</div>`).join('')+'</div>';const b=$('#ideas rect'),x=+b.getAttribute('x'),y=+b.getAttribute('y');p.style.left=x+'px';p.style.top=y-p.offsetHeight-10+'px'}
stage.addEventListener('click',e=>{const c=e.target.closest('[data-chat]');if(c){host.chat(c.dataset.chat);return}const o=e.target.closest('[data-open]');
  if(e.target.closest('#ideas')) ideas(); else {if(!e.target.closest('#pop'))$('#pop').hidden=true; if(e.target.closest('#back')) goBack(); else if(o&&!S.open) host.open(o.dataset.open)}});
R.addEventListener('keydown',e=>{if((e.key==='Enter'||e.key===' ')&&e.target.closest&&e.target.closest('#art .open')){e.preventDefault();e.target.dispatchEvent(new MouseEvent('click',{bubbles:true}))}});
return {
  show:(d,slugName,still)=>{at='';show(model(d),slugName,still)},
  fit:(w,h,k)=>{W=w;H=h;Z=k;stage.style.width=W+'px';stage.style.height=H+'px';stage.style.transform=`scale(${k})`},
  escape:()=>{if(!$('#pop').hidden){$('#pop').hidden=true;return true}if(S&&S.open){goBack();return true}return false},
  open:()=>S&&S.open
};
}

/* INSPECTORS: the Reviewer's five readers (D-074), small robots with a light on their head. Needs crew-lib.js and theme.js.
   At work they play on the Reviewer's left with a yellow light. Done, each runs over to the right: green is fine, red found a
   problem. The red ones queue at the Reviewer's desk. Once all have read, the first hands over its paper, acts out what's wrong while the
   Reviewer goes over it (the pose `check` in crew/review.js, the same clock), gets it back and joins the end of the queue. Only the one
   whose paper is on the desk speaks. Pointing at any of them says who it is. After a FIX the red ones carry their notes to the builder.
   The browser plays every move by itself (Web Animations), so the page can go on sleeping between its own frames. */
const Inspectors=(()=>{
const WHO={correctness:['Correctness','plan'],tests:['Tests','release'],security:['Security','watch'],maintainability:['Maintainability','manage'],design:['Design and docs','design']};
const SAYS={working:'Reading',fine:'Fine',problem:'Found a problem',done:'Finished reading'};
const TALL=84, HIGH=.58, STEP=.34;            // units from the feet to the light; its height and the room it takes, in heights of the Reviewer
const calm=matchMedia('(prefers-reduced-motion:reduce)');

/* ---- one inspector, its feet at 0,0, looking right */
function draw(subject,note){
  const {line:D,pale,paper}=theme, c=THEMES[theme.mode].c[WHO[subject][1]], tint=THEMES[theme.mode].tint[WHO[subject][1]];
  const part=(d,f)=>P(d,f,`stroke="${D}" stroke-width="2.2" stroke-linejoin="round"`), limb=d=>L(d,D,7.5)+L(d,pale,3.8);
  const leg=(x,k)=>`<g class="leg ${k}" style="transform-origin:${x}px -15px">${limb(`M${x} -15V-4`)}${part(`M${x-4} 0v-5h6q5 1 5 5z`,pale)}</g>`;
  const body={security:'M-14-36H14V-24Q12-14 0-9Q-12-14-14-24z',tests:'M-7-36H7V-30L15-11H-15L-7-30z'}[subject]||'M-13-36H13V-12H-13z';
  const shade={security:'M3-35H13V-24Q11-15 2-11z',tests:'M3-35H6V-30L13-12H6z'}[subject]||'M4-35H12V-13H7z';
  const badge={correctness:L('M-8-24l3 3l6-7',paper,2.4),tests:C(-3,-17,2.2,paper)+C(2,-23,1.6,paper),security:C(-3,-26,2.6,paper)+L('M-3-25v6',paper,2.4),
    maintainability:L('M-9-29h9M-9-24h9M-9-19h6',paper,2),design:C(-6,-28,2.2,'#e7c65c')+C(-1,-22,2.2,tint)+C(-7,-19,2.2,paper)}[subject];
  const hat={security:part('M-14-52Q-13-66 0-66Q13-66 14-52z',tint),design:part('M-15-57Q-15-68 1-67Q17-66 15-58Q0-62-15-57z',tint),maintainability:part('M-14-55Q-12-66 0-66Q12-66 14-55H20V-52H-14z',tint)}[subject]||'';
  const tool=note?`<g class="note" transform="translate(24 -30) rotate(8)">${B(-7,-11,15,19,paper,1.5,`stroke="${D}" stroke-width="1.8"`)}${L('M-3.500-5.500h8M-3.500-1h8M-3.500 3.500h5',D,1.5)}</g>`
    :subject==='maintainability'?L('M20-22L25-38M22-43l3 5l5-3',D,6)+L('M20-22L25-38M22-43l3 5l5-3',pale,3):subject==='design'?L('M20-20L26-40',D,6.5)+L('M20-20L25.500-37','#e7c65c',3.5):'';
  return `<svg viewBox="-34 -92 68 96" aria-hidden="true">${leg(-6,'l')}${leg(6,'r')}<g class="arm l" style="transform-origin:-12px -29px">${limb('M-12-29L-19-21')}</g>${part(body,c)}${P(shade,D)}${badge}
    <g class="arm r" style="transform-origin:12px -29px">${limb('M12-29L20-24')}${tool}</g>${C(0,-49,15.5,D)}${C(0,-49,14,c)}${C(0,-49,10.8,D)}${C(0,-49,9.4,paper)}${C(3.5,-49,5.6,c)}${C(4.3,-49,3,D)}${C(2.5,-51,1.3,paper)}${hat}
    ${L('M0-65V-73',D,5)}${L('M0-65V-73',pale,2.2)}<circle class="glow" cx="0" cy="-78" r="13"/><circle class="bulb" cx="0" cy="-78" r="6.5" stroke="${D}" stroke-width="2"/>${C(-2,-80,1.7,'#fff','opacity=".8"')}</svg>`;
}

/* ---- moves. A script is what one of them does in turn; `film` turns it into pictures for the browser.
   Places are in steps: 0 is the place next to the Reviewer, -1 the one behind it. Heights are in units of the drawing */
const FPS=24, S=Math.sin, PI=Math.PI, slow=q=>q*q*(3-2*q);
const run=(to,ms)=>({to,ms,run:true}), hop=(to,ms=520,up=34)=>({to,ms,up}), roll=(to,ms=800,turns=1)=>({to,ms,up:12,turns}), wait=(ms,face)=>({ms,face}), wave=(ms,face)=>({ms,face,wave:true}), jump=(n=1)=>Array(n).fill(hop(undefined,400,20));
function film(script,from,px,home=0,end=1){                // end: which way it looks at rest
  const body=[],l=[],r=[],arm=[]; let x=from,y=0,tip=0,face=end,ms=0;
  const put=(X,Y,a,swing,up)=>{body.push(`translate(${((X-home)*px.step).toFixed(1)}px,${(-Y*px.u).toFixed(1)}px) scaleX(${face}) rotate(${a.toFixed(1)}deg)`);l.push(`rotate(${swing.toFixed(0)}deg)`);r.push(`rotate(${(-swing).toFixed(0)}deg)`);arm.push(up)};
  for(const m of script.flat(3)){
    const to=m.to??x, y1=m.y??(m.up?0:y), t1=m.tip??0, n=Math.max(1,Math.round(m.ms/1000*FPS)); if(m.face)face=m.face;else if(Math.abs(to-x)>.05)face=to>x?1:-1;
    for(let i=0;i<n;i++){const q=i/n,t=i/FPS; put(x+(to-x)*(m.run||m.wave?slow(q):q),y+(y1-y)*q+(m.up?4*m.up*q*(1-q):0)+(m.run?Math.abs(S(t*PI*6.4))*3:0),tip+(t1-tip)*q+(m.turns||0)*360*slow(q)+(m.run?7:m.wave?S(t*PI*4)*5:0),m.run?S(t*PI*6.4)*42:m.up?26:0,m.up||m.wave?1:0)}
    x=to; y=y1; tip=t1; ms+=n/FPS*1000;
  }
  face=end; put(x,y,0,0,0);
  const say=(list,f)=>list.map(v=>({transform:f?f(v):v}));
  return {ms,body:say(body),l:say(l),r:say(r),al:say(arm,v=>`rotate(${v?115:0}deg)`),ar:say(arm,v=>`rotate(${v?-75:0}deg)`)};
}
function play(e,f){
  const go=(q,frames)=>{const x=e.querySelector(q);return x&&x.animate(frames,{duration:f.ms})};
  e._run=[go('.pl',f.body),go('.leg.l',f.l),go('.leg.r',f.r),go('.arm.l',f.al),go('.arm.r',f.ar)].filter(Boolean); return e._run[0].finished;
}
/* stops in the middle of a game and walks to where it should be */
function settle(e,ms=260){
  const p=e.querySelector('.pl'), at=e._run?getComputedStyle(p).transform:'none'; e._run?.forEach(a=>a.cancel()); e._run=null;
  if(at!=='none'&&!calm.matches)p.animate([{transform:at},{transform:p.style.transform||'none'}],{duration:ms,easing:'ease-out'});
}

/* ---- the games. Each gives a script for every player; everyone ends where they began. n = how many play */
const TOWER=58;                               // on somebody's head
const GAMES={
  tag:{from:2,play:n=>{const far=-Math.max(3,n)-.4;return i=>i===0?[run(far,1300),wait(160,1),hop(far+1.6,480),run(.1,900),wave(700,-1),run(0,150)]
    :i===1?[wait(180),run(far+.8,1350),wait(420,1),run(-.8,1000),jump(1),run(-1,200)]:[wave(900,1),jump(2),wave(900,-1),jump(1)]}},
  leapfrog:{from:2,play:n=>i=>{const out=[];for(let k=0;k<n;k++){const me=(i+k)%n; if(me===n-1){for(let j=n-2;j>=0;j--)out.push(hop(-j,460,TOWER));out.push(wait(420-60*Math.min(n,4),1))}else out.push(wait((n-2-me)*460,1),run(-me-1,300),wait(160+me*460+420-60*Math.min(n,4),1))}return out}},
  piggyback:{from:2,play:()=>i=>i===0?[wait(650,1),{ms:500},run(-.9,1100),run(0,1100),wait(1000,1)]:i===1?[run(-1.25,250),{to:0,ms:480,up:30,y:TOWER},wait(420),{to:-.9,ms:1100,wave:true},{to:0,ms:1100,wave:true},hop(-1,560,24),wait(440,1)]:[wait(700),jump(2),wave(1500,1),jump(3)]},
  hide:{from:1,behind:true,play:n=>i=>i===0?[run(1.9,900),wait(2300,-1),hop(1.1,420,26),wave(500,-1),run(0,600)]:[wave(500,1),wait(500,-1),wait(500,1),run(-i-.6,350),wait(400,-1),run(-i,300),wait(750,1),jump(3)]},
  tumble:{from:1,play:n=>i=>[wait(i*260),roll(-i-1.1,820,-1),wait(200,1),roll(-i,820,1),jump(1),wave(700,1)]},
  dance:{from:1,play:()=>i=>[wait(i*140),...[1,-1,1,-1].map(f=>({...hop(undefined,380,16),face:f})),roll(undefined,700,1),jump(2)]},
  race:{from:1,play:n=>i=>{const far=-Math.max(3,n);return [wait(120),run(far-.2+i*.25,1300+i*170),wait(200,1),run(-i,1500-i*90),jump(i?1:3)]}},
};
const pick=(n,last)=>{const all=Object.keys(GAMES).filter(g=>GAMES[g].from<=n&&g!==last);return all[Math.floor(Math.random()*all.length)]};
/* a game, some rest, another game; for as long as the box is on the page */
function next(box,ms){
  clearTimeout(box._timer); if(calm.matches)return;
  box._timer=setTimeout(async()=>{
    if(!box.isConnected)return; const team=box._team.filter(e=>!e._away); if(!team.length)return;
    if(document.hidden||page!=='now'||!box._play)return next(box,3000);
    const round=box._round=(box._round||0)+1, name=box._game=pick(team.length,box._game), g=GAMES[name], act=g.play(team.length); box.classList.toggle('behind',!!g.behind);
    try{await Promise.all(team.map((e,i)=>play(e,film(act(i),-i,box._px,-i))))}catch{return}     // stopped: whoever stopped it starts the next one
    if(round!==box._round)return; team.forEach(e=>e._run=null); box.classList.remove('behind'); next(box,1600+2600*Math.random());
  },ms);
}
/* those that are done don't freeze either: now and then one of them does something small */
function fidget(box){
  if(box._fidget||calm.matches)return;
  box._fidget=setTimeout(async()=>{
    box._fidget=0; if(!box.isConnected||box._left)return;
    const who=box._play&&!document.hidden&&page==='now'?[...box._minis.values()].filter(e=>e._state!=='working'&&!e._away&&!e._run&&!(box._open&&e===queued(box)[0])):[];
    if(who.length){const e=who[Math.floor(Math.random()*who.length)], acts=[[jump(2)],[wave(900,1),wave(600,-1)],[roll(undefined,800,1),jump(1)],[wait(500,-1),wait(400,1),jump(1)]];
      try{await play(e,film(acts[Math.floor(Math.random()*acts.length)],0,box._px,0,e._face));e._run=null}catch{}}
    fidget(box);
  },900+1500*Math.random());
}
/* ---- the queue at the desk. What the first one does while its paper is checked; `n` = how many stand behind it */
const fall=[{ms:420,tip:-90,y:-26},{ms:1100,tip:-90,y:-26},{ms:420,tip:0,y:0}];
const ACTS={
  drama:{play:()=>[[wave(900,-1),jump(1),wave(700,1),wave(500,-1),...fall,jump(2)]]},
  shoulders:{from:1,tall:true,play:()=>[[wait(200,1),{to:1,ms:480,up:30,y:TOWER,face:1},{ms:2700,wave:true,face:-1},hop(0,520,20),wait(300,-1)],[wait(500,-1),{ms:2900,wave:true,face:-1}]]},
  plead:{play:()=>[[jump(2),wave(800,-1),wait(300,1),wave(700,-1),roll(undefined,800,1),jump(2)]]},
  chorus:{from:1,play:n=>Array(n+1).fill(0).map((_,i)=>[wait(i*160,-1),wave(900,-1),jump(2),wave(900,-1),jump(1)])},
};
const queued=box=>box._queue.map(k=>box._minis.get(k)).filter(Boolean);
const goes=(box,e,script,from=0)=>play(e,film([script],from,box._px,0,-1)).then(()=>{e._run=null},()=>{});
function closeDesk(box){
  box._desk=(box._desk||0)+1; clearTimeout(box._bell); box._open=false; box.querySelectorAll('.says').forEach(b=>b.remove());
  for(const e of box._minis?.values()||[])if(e._gave||e._state==='problem'&&e._run&&!e._away){e._gave=false;e.classList.remove('gave');settle(e)}
}
function openDesk(box,{blurb,clock}){
  closeDesk(box); const mine=box._desk, MS=LOOP.check, here=()=>mine===box._desk&&box.isConnected; if(!box._queue.length)return;
  if(calm.matches){const e=queued(box)[0];e._gave=true;e.classList.add('gave');blurb(e);return}
  box._open=true; blurb(queued(box)[0]); let last;
  const later=(ms,f)=>{box._bell=setTimeout(()=>{if(here())f()},Math.max(0,ms))};
  const turn=()=>{
    const p=document.hidden||page!=='now'?undefined:clock?.(); if(p===undefined)return later(400,turn);
    if(p>.05){                                                                // come in halfway: the Reviewer may have the paper already
      const e=queued(box)[0], has=p>=CHECK.take&&p<CHECK.give; if(e&&has){e._gave=true;e.classList.add('gave')}
      return later((p<CHECK.take?CHECK.take-p:has?CHECK.give-p:1-p)*MS+20,()=>{if(e&&e._gave){e._gave=false;e.classList.remove('gave')}turn()});
    }
    const t0=performance.now()-p*MS, when=(q,f)=>later(t0+q*MS-performance.now(),f), row=queued(box), first=row[0], n=row.length-1; if(!first)return;
    const can=Object.keys(ACTS).filter(a=>(ACTS[a].from||0)<=n&&a!==last), act=ACTS[last=can[Math.floor(Math.random()*can.length)]], says=blurb(first);
    goes(box,first,[{to:-.3,ms:260,run:true},wave((CHECK.take-p)*MS-160,-1)]);          // holds it out
    when(CHECK.take+.012,()=>{
      first._gave=true; first.classList.add('gave');
      goes(box,first,[run(0,300),wait(350,-1)],-.3).then(()=>{if(!here()||!first._gave)return;if(act.tall&&says)says.style.opacity=0;act.play(n).forEach((script,i)=>row[i]&&goes(box,row[i],script))});
      when(CHECK.give-.08,()=>{
        if(says)says.style.opacity=''; goes(box,first,[{to:-.3,ms:260,run:true},wave(420,-1)]);
        when(CHECK.give,()=>{
          first._gave=false; first.classList.remove('gave'); if(!n){goes(box,first,[run(0,250),jump(1)],-.3);return when(1,turn)}
          says?.remove(); box._queue.push(box._queue.shift());                       // to the end of the queue; the others move up
          queued(box).forEach((e,i)=>{const x=box._first+box._px.step*i, d=(e._x-x)/box._px.step-(e===first?.3:0);e._x=x;e.style.transform=`translate(${x.toFixed(1)}px,0)`;goes(box,e,e===first?[{to:0,ms:760,up:46}]:[wait(80,-1),run(0,420)],d)});
          when(1,turn);
        });
      });
    });
  };
  turn();
}
const halt=box=>{clearTimeout(box._timer);box._round=(box._round||0)+1;box.classList.remove('behind');for(const e of box._team||[])if(!e._away)settle(e)};

function put(e,subject,state,mode,note=state==='problem'){
  const key=subject+note+theme.bg; if(e._key!==key){e.querySelector('.pl').innerHTML=draw(subject,note);e._key=key}
  e._face=state==='problem'&&!mode?-1:1; if(e._subject)e.querySelector('.pl').style.transform=e._face<0?'scaleX(-1)':'';     // in the queue it looks at the Reviewer
  e.className='mini '+state+(mode?' '+mode:'')+(e._gave?' gave':'');
}
function make(box,subject){const e=document.createElement('div');e.innerHTML='<div class="pl"></div>';e._subject=subject;e.setAttribute('role','img');box.append(e);return e}

/* ---- a ticket's inspectors. h: the Reviewer's height; left, right: how far it reaches; low: where the title's top is; wide: room for a blurb */
function show(box,readers,{h,left,right,low,wide,quiet,still,talk,leave,clock}){
  const px={step:STEP*h,u:HIGH*h/TALL}, first=!box._minis, sized=box._tall!==h; box._minis??=new Map(); box._px=px; box._tall=h; box._play=!quiet; box.style.setProperty('--u',px.u);
  if(leave){if(!box._left){box._left=true;box._said=null;halt(box);closeDesk(box);for(const e of box._minis.values()){if(leave==='carry'&&e._state==='problem')e.style.opacity=0;else{e.style.opacity=0;if(!calm.matches)e.animate([{opacity:1},{opacity:0}],{duration:420})&&play(e,film([jump(2)],0,px))}}}return}
  box._left=false; const now=new Set(readers.map(r=>r.subject)); let changed=false;
  for(const [k,e] of box._minis)if(!now.has(k)){e.remove();box._minis.delete(k);changed=true}
  const order=box._order=(box._order||[]).filter(k=>now.has(k)&&readers.find(r=>r.subject===k).state!=='working');
  for(const r of readers)if(r.state!=='working'&&!order.includes(r.subject))order.push(r.subject);
  const busy=readers.filter(r=>r.state==='working'), bad=k=>readers.find(r=>r.subject===k).state==='problem';
  box._queue=(box._queue||[]).filter(k=>order.includes(k)&&bad(k)); for(const k of order)if(bad(k)&&!box._queue.includes(k))box._queue.push(k);
  box._first=right+px.step*.5; const row=[...box._queue,...order.filter(k=>!bad(k))];
  const at=r=>r.state==='working'?-(left+px.step*(busy.indexOf(r)+.5)):box._first+px.step*row.indexOf(r.subject);
  if(box._team?.map(e=>e._subject).join()!==busy.map(r=>r.subject).join())changed=true;
  if(changed)halt(box);
  for(const r of readers){
    let e=box._minis.get(r.subject); const fresh=!e; if(fresh){e=make(box,r.subject);box._minis.set(r.subject,e)}
    const x=at(r), was=e._x??0, done=r.state!=='working', crossed=!fresh&&done&&e._state==='working', moves=!still&&!first&&!calm.matches;
    e._says=r.says; e.setAttribute('aria-label',about(r)); e.style.opacity=''; e.style.transform=`translate(${x.toFixed(1)}px,0)`; e._x=x;
    if(moves&&(fresh||crossed)){                                         // out from behind the Reviewer, or over to the other side
      e._gave=false; e._away=true; put(e,r.subject,'working',fresh?'':'over',r.state==='problem'); const mine=e._turn=(e._turn||0)+1;
      const d=(was-x)/px.step, ms=Math.max(500,Math.abs(d)*230);
      play(e,film([run(0,ms),...(crossed?[jump(r.state==='fine'?2:1)]:[])],d,px,0,r.state==='problem'?-1:1)).then(()=>{if(mine!==e._turn)return;e._away=false;e._run=null;put(e,r.subject,e._state);if(crossed)box._talk?.();if(!done)next(box,300)},()=>{e._away=false});
    }else if(!e._away||still){put(e,r.subject,r.state);if(moves&&!sized&&Math.abs(was-x)>1&&!e._away)play(e,film([run(0,350)],(was-x)/px.step,px,0,e._face)).then(()=>e._run=null,()=>{})}
    e._state=r.state;
  }
  box._team=busy.map(r=>box._minis.get(r.subject));
  /* once all have read, the desk opens. Only bad news speaks, and only the one whose paper it is */
  box._talk=()=>{
    const looks=!busy.length&&!quiet&&order.every(k=>!box._minis.get(k)._away), key=[...[...box._queue].sort().map(k=>k+box._minis.get(k)._says),low,wide,h,right,looks,talk,still,calm.matches].join('|'); if(box._said===key)return; box._said=key;
    const blurb=e=>{
      box.querySelectorAll('.says').forEach(b=>b.remove()); if(!talk||!e)return null;
      const b=document.createElement('div'); b.className='says'; b.textContent=e._says||WHO[e._subject][0]+' found a problem'; box.append(b); b.style.maxWidth=Math.max(90,wide)+'px';
      b.style.transform=`translate(${Math.min(box._first-14,right+Math.max(90,wide)-b.offsetWidth).toFixed(1)}px,${-low}px)`; return b;
    };
    if(looks)openDesk(box,{blurb,clock});else{closeDesk(box);blurb(queued(box).filter(e=>!e._away).pop())}
  };
  box._talk(); fidget(box); if(first||changed)next(box,first?900:700);
}
const about=r=>WHO[r.subject][0]+': '+(r.says||SAYS[r.state]).replace(/^./,c=>c.toLowerCase());
/* where the review is, in a few words */
function stand(readers){
  const n=readers.length, read=readers.filter(r=>r.state!=='working').length, bad=readers.filter(r=>r.state==='problem').length;
  return read<n||!bad&&readers.some(r=>r.state==='done')?`${read} of ${n} done reading`:bad?`Checking ${bad} claim${bad>1?'s':''}`:'Trying it out';
}
/* the one that carries a note back along the line */
function courier(e,subject,{h,running,flip}){
  if(!e._subject){e.innerHTML='<div class="mini"><div class="pl"></div></div>';e._subject=subject}
  e.style.setProperty('--u',HIGH*h/TALL); put(e.firstChild,subject,'problem',running?'running':''); e.firstChild.firstChild.style.transform=flip?'scaleX(-1)':'';
}
return {show,courier,about,stand,WHO,SAYS,GAMES,
  room:(n,h)=>n*STEP*h, checks:readers=>readers.every(r=>r.state!=='working')&&readers.some(r=>r.state==='problem'), found:readers=>readers.some(r=>r.state==='problem'), tall:h=>HIGH*h, hand:{x:26*HIGH*200/TALL,y:-32*HIGH*200/TALL},
  under:t=>{const e=t.closest?.('.mini');return e&&e._subject?{name:WHO[e._subject][0],says:e._state==='problem'&&e._says||SAYS[e._state]}:null}};
})();

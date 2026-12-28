/* FRESH BUILDERS: welding mask, torch, gas bottle, olive. All eight poses, see MOTION.md. */
(()=>{
const Z=.92; /* size of the torch, the same in the hand and on the back */
/* flame: base at 0,0. z = its size, 0 = out */
const flame=(k,x,y,a,z=1)=>z<.05?'':k.at(x,y,a,k.scale(+z.toFixed(3),k.lit('M-7 0C-19-10-17-24-6-33C-4-38-2-43 1-50C15-37 21-10 7 0z',k.tint)+P('M-3-2C-9-9-5-16 1-23C8-15 9-7 4-2z',k.paper)));
/* by level: a flame, a big one, a blaze with sparks. Pointed at the work it's a short jet, so it reaches just as far as the small one */
const fire=(k,a,z)=>{const v=k.lv;if(!v||z<.05)return flame(k,12,-43,10,z);const q=Math.max(0,Math.min(1,(Math.abs(((a+180)%360+360)%360-180)-12)/40)),w=q*q*(3-2*q);z*=1-[0,.32,.52][v]*w;
 return k.at(12,-41,(v>1?4:8)+2*w,k.scale(+z.toFixed(3),v>1
  ?k.lit('M-12 2C-34-6-44-26-38-48C-35-42-31-39-27-38C-31-62-20-78-14-94C-9-84-6-78-3-74C-3-96 6-112 16-126C17-108 24-96 27-82C31-86 33-91 34-97C46-78 47-60 42-44C46-46 49-50 51-54C54-28 38-6 12 2z',k.c)+P('M-8-2C-25-12-28-28-21-44C-18-38-15-35-11-34C-12-56 1-72 10-90C13-72 28-58 27-38C30-40 32-43 33-46C36-24 26-8 9-2z',k.tint)+P('M-4-4C-14-13-14-26-5-36C0-42 4-48 6-56C16-42 24-18 7-4z',k.paper)+(w>.5?'':k.fine(k.lit('M-30-84C-37-90-35-97-30-104C-25-97-23-90-30-84z',k.tint)+k.lit('M44-108C38-113 39-119 44-126C49-119 50-113 44-108z',k.tint)))
  :k.lit('M-9 1C-28-8-31-26-22-42C-19-37-16-34-13-33C-14-52-3-66 6-82C10-66 26-52 25-32C25-14 17-4 9 1z',k.c)+P('M-6-2C-17-10-17-22-10-32C-3-40 2-46 5-56C12-42 19-32 17-20C15-10 11-5 7-2z',k.tint)+P('M-3-3C-9-10-7-18 0-26C2-28 3-31 4-34C11-22 12-10 5-3z',k.paper)))};
/* torch: grip at 0,0 */
const torch=(k,x,y,a,z=1)=>k.at(x,y,a,k.scale(Z,fire(k,a,z)+k.rod('M0 15V-20L8-33',6,'lit')+k.at(9,-35,31,k.lit(k.box(-7,-8,14,11,1.5),k.c))));
/* the hose hangs from the torch, wherever that is, to the body; with the torch on the back it is out of sight behind the body */
const hose=(k,m,port,out=26)=>{const [x,y,a]=m.prop,q=k.turn([0,15*Z],a,[0,0]),d=k.turn([0,1],a,[0,0]),b=m.J(port),u=1-m.stowed,n=v=>v.toFixed(2),s=36*u;return k.rod(`M${n(x+q[0])} ${n(y+q[1])}C${n(x+q[0]+d[0]*s)} ${n(y+q[1]+d[1]*s)} ${n(b[0]+out*u)} ${n(b[1])} ${n(b[0])} ${n(b[1])}`,4,'dark')};
/* gas bottle: x centre, foot at y. The torch hangs behind it when stowed, so it needs no strap */
const bottle=(k,x,y,a=0,h=74)=>k.at(x,y,a,k.lit(k.box(-5,-h-14,10,16,1),k.pale)+k.rod(`M-9 ${-h-13}H9`,5,'lit')+k.part(`M-14 0V${-h+14}Q-14 ${-h} 0 ${-h}T14 ${-h+14}V0z`,5,k.tint)+k.cut(`M-12 ${-h+24}H12M -12 ${-h+32}H12`,k.line,3));
/* mask: chin at 0,0. win = window path */
const mask=(k,x,y,d,top,win,eyes,vents,kx,ky)=>k.at(x,y,0,k.part(d,[8,top,0],k.c)+k.plate(win,k.pale)+eyes+k.both([8,top,0],q=>k.cut(vents,q,3))+k.joint([-kx,ky],6.5)+k.joint([kx,ky],6.5,'dark'));
/* the work: two plates on the line with a seam between them. up 0..1 = rises from the line, weld 0..1 = the seam that is done. t.plain = a portrait, nothing beside the robot */
const plates=(k,x,h,up,weld)=>up<.02||k.t.plain?'':k.clip(`M${x-40}-90H${x+40}V0H${x-40}z`,k.at(x,(1-up)*(h+8),0,k.part(k.box(-17,-h,15,h-3.6,1),99,k.pale)+k.part(k.box(2,-h,15,h-3.6,1),-99,k.pale)+(weld<.03?'':k.at(0,-h,0,k.scale(+weld.toFixed(3),k.lit('M-9 2Q-9-6 0-6T9 2z',k.c))))));
/* the job, in loop time: 0 = torch upright (the still), 1 = flame on the seam. Down slowly, along the seam, up again; then a long pause */
const heat=(k,p)=>k.keys(p,[.04,0],[.1,-.05],[.27,1],[.42,1],[.6,0]);
/* one round sweep from UP to AT; `tuck` keeps the hand near the body while the torch points outward */
const sweep=(UP,AT,w,along,tuck=16)=>{const s=Math.sin(Math.PI*Math.max(0,w));return [UP[0]+(AT[0]-UP[0])*w-tuck*s+along,UP[1]+(AT[1]-UP[1])*w-5*s,UP[2]+(AT[2]-UP[2])*w]};
const quick=p=>p===undefined?p:Math.min(1,p*1.35); /* the action a little brisker than written, the rest is calm */
const job=(k,p,UP,AT,tuck)=>{const w=heat(k,p);return {w,prop:sweep(UP,AT,w,k.keys(p,[.1,0],[.26,-4],[.42,5],[.58,0]),tuck),ra:UP[2]+100*w,rb:1-2*Math.max(0,w),fire:k.keys(p,[.14,1],[.3,1.12],[.4,1.12],[.56,1]),plates:1,weld:k.keys(p,[.27,0],[.42,1],[.5,1],[.6,0])}};

/* antics: a cloud; and a spring from y0 up to y1 */
const puff=(k,x,y,r)=>r<1?'':k.lit(k.disc(x,y,+r.toFixed(1)));
const spring=(k,y0,y1)=>y0-y1<3?'':k.rod('M'+[...Array(7)].map((_,i)=>`${i%2?8:-8} ${(y0+(y1-y0)*i/6).toFixed(1)}`).join('L'),3,'lit');

/* 0: a boiler with one big wheel */
const stoker=(pose,t)=>{const k=kit(t,'fresh'),{c,pale,tint,paper,box,line,S}=k,E=[13,-128,-44],UP=[63,-118,0],AT=[74,-114,155];
 const tab={hip:[0,-34],left:[-38,-98],right:[44,-98],arm:{l:[25,23]},armR:{l:[24,23]},grip:[6,0],stow:[-58,-134,-17],
  base:{lh:'claw',L:[-52,-56],la:80,R:[58,-55],ra:80,rb:-1,lid:.32,fire:.85,dial:-30,plates:0,weld:0,blow:0},
  work:(q,p=quick(q))=>{const {w,...j}=job(k,p,UP,AT);return {...j,lean:4*w,head:2*w,look:[2+w,1.5*Math.max(0,w)],L:[-52-5*w,-62+w],dial:-30+60*Math.max(0,w),blink:[.5,.78]}},
  walk:p=>({lean:5,look:[3,0],head:-2,dial:50,L:p===undefined?[-70,-66]:[-62-7*k.wave(p,1,.25),-62-2*k.wave(p,2)],la:p===undefined?120:108+8*k.wave(p,1,.25),rb:.9}),
  hold:{rb:.9,blink:[.32,.88]},stand:{blink:[.2,.72]},
  take:{lean:-6,shift:5,head:2,L:[-66,-103],lh:'grab',la:-176,lb:-1},
  rest:{lean:3,bob:2,head:7,nod:6,lid:.85,fire:0,dial:-110,L:[-48,-53],R:[60,-52],la:86,ra:90},
  stuck:{lean:8,bob:2,head:7,nod:4,lid:.52,fire:0,dial:-95,L:[-30,-54],la:88,prop:[70,-62,168],ra:92,blink:[.18,.66]},
  cheer:p=>({prop:[66,-140+3*k.wave(p,1),4+4*k.wave(p,1,.2)],fire:1.1,dial:60,L:[-68,-133+3*k.wave(p,1,.1)],la:-110,lb:-1,rb:1,lean:-2,head:-3,lid:.14}),
  /* blows out the torch like a candle. It's the kind that comes back */
  antic:p=>({prop:k.keys(p,[.08,UP],[.16,[59,-114,-3]],[.72,[59,-114,-3]],[.88,UP]),ra:0,rb:1,plates:1,L:[-52,-62],
   fire:k.keys(p,[.19,1],[.235,0],[.36,0],[.39,1.35,'out'],[.44,1],[.54,1],[.6,0],[.71,0],[.74,1.5,'out'],[.8,1]),blow:k.keys(p,[.17,0],[.29,1,'lin'],[.291,0,'lin'],[.51,0],[.511,1,'lin'],[.66,2,'lin'],[.661,0,'lin']),
   lean:k.keys(p,[.08,0],[.15,-6],[.2,7],[.27,7],[.32,0],[.42,0],[.5,-9],[.55,10],[.63,10],[.69,0]),head:k.keys(p,[.08,0],[.15,-6],[.2,6],[.27,6],[.32,0],[.38,-5],[.43,0],[.5,-8],[.55,9],[.63,9],[.69,0]),dial:k.keys(p,[.08,-30],[.15,20],[.27,-60],[.4,-30],[.5,70],[.63,-90],[.78,-30]),
   look:k.keys(p,[.08,[2,0]],[.14,[4,0]],[.28,[4,0]],[.32,[-4,1]],[.36,[-4,1]],[.4,[4,0]],[.64,[4,0]],[.69,[-4,1]],[.84,[-4,1]],[.89,[2,0]]),lid:k.keys(p,[.35,.32],[.39,0],[.45,.1],[.52,.45],[.62,.45],[.67,.2],[.73,.2],[.78,.72],[.84,.72],[.89,.32])})};
 const m=k.play(pose,tab);
 const body=k.part('M-40-104Q-40-128-16-128H20Q44-128 44-104V-60Q44-44 28-44H-24Q-40-44-40-60z',E)+k.fine(k.both(E,x=>k.cut('M-28-116H32',x)))
  +C(6,-88,19,line)+C(6,-88,15.5,paper)+k.rot(m.dial,6,-88,L('M6-88V-98',line,S?4.6:3.4))+C(6,-88,3.6,line)+k.fine(L('M-4-83l-2 1M-3-96l-2-1.500M16-83l2 1M15-96l2-1.500',line,2.2))+k.rivets(E,[36,-56],[36,-114]);
 const win=box(-24,-45,48,22,3),eyes=[-11,12].map(x=>k.slot(x,-34,15,13,{look:m.look,lid:m.lid,lidCol:c})).join('');
 const head=mask(k,2,-131,'M-33-36C-33-60-18-70 0-70S33-60 33-36V-16L20 0H-20L-33-16z',-70,win,eyes,'M-10-13H10M-7-6H7',35,-36);
 const gear=k.rod('M30-52L36-14',8,'dark')+k.wheel(36,14,{side:'dark',spokes:2,turn:k.spin(m.run,14,2)});
 /* the big wheel stands in front of the body, but does not lean with it */
 const big=k.rot(-m.lean,...tab.hip,k.at(0,-m.bob,0,k.wheel(-12,33,{spokes:4,turn:k.spin(m.run,33,4)})));
 /* its breath: 0..1 a small one, 1..2 a big one */
 const breath=m.blow<=0?'':[0,.22,.44].map(d=>{const v=Math.min(1,Math.max(0,((m.blow>1?m.blow-1:m.blow)-d)/.56));return puff(k,46+54*v,-142-24*v,(m.blow>1?15:11)*Math.sin(Math.PI*v))}).join('');
 return plates(k,91,24,m.plates,m.weld)+k.figure(m,tab,{under:m.body(k.rod('M-58-128C-58-154-34-148-34-118',4,'dark')+bottle(k,-58,-48))+hose(k,m,[32,-62])+k.at(m.shift,0,0,gear),body:body+k.part(box(-14,-136,32,14,2),6,pale)+m.nodAt(0,-131,head)+big,prop:(x,y,a)=>torch(k,x,y,a,m.fire)})+breath};

/* 1: round belly, wide-awake, walks */
const kettle=(pose,t)=>{const k=kit(t,'fresh'),{c,pale,tint,paper,box,line,S}=k,UP=[63,-120,0],AT=[73,-116,152];
 const tab={hip:[0,-54],left:[-37,-104],right:[37,-104],arm:{l:[26,25],q:11},armL:{z:1.12},armR:{l:[25,24],z:1.08},grip:[6,0],legs:{half:23,reach:31,l:[23,22],q:12,boot:'big'},stow:[-54,-132,-18],
  base:{L:[-50,-57],la:75,R:[52,-58],ra:80,rb:-1,lid:.14,fire:.85,dial:25,plates:0,weld:0,boil:0},
  work:(q,p=quick(q))=>{const {w,...j}=job(k,p,UP,AT);return {...j,lean:5*w,head:3*w,look:[2+.8*w,2*Math.max(0,w)],L:[-44-9*w,-64+w],la:50+10*w,dial:25+45*Math.max(0,w),blink:[.46,.7,.92]}},
  walk:p=>({lean:6+.5*k.wave(p,2,.1),look:[3,0],head:-2-.6*k.wave(p,2,.1),dial:55,L:p===undefined?[-64,-66]:[-52+14*k.wave(p,1,.25),-62-3*k.wave(p,2,.25)],la:p===undefined?82:82-20*k.wave(p,1,.25),rb:.9}),
  hold:{rb:.9,blink:[.26,.8]},stand:{blink:[.32,.84]},
  take:{lean:-6,shift:8,head:2,L:[-66,-103],lh:'grab',la:-176,lb:-1},
  rest:{bob:3,lean:3,head:7,nod:6,lid:.82,fire:0,dial:-110,L:[-46,-54],R:[55,-54],la:86,ra:90},
  stuck:{bob:4,lean:9,head:8,nod:4,lid:.46,fire:0,dial:-95,L:[-26,-56],la:88,prop:[68,-66,168],ra:92,blink:[.22,.7]},
  cheer:p=>({prop:[64,-148+3*k.wave(p,1),4+5*k.wave(p,1,.2)],fire:1.1,dial:70,L:[-64,-145+3*k.wave(p,1,.1)],la:-105,lb:-1,rb:1,lean:-2,head:-3,lid:.03,bob:-1}),
  /* it's a kettle, after all: torch under the belly until the lid jumps */
  antic:(p,w=k.keys(p,[.08,0],[.22,1],[.56,1],[.72,0]))=>({prop:sweep(UP,[66,-76,238],w,0,24),ra:150*w,rb:1-2*w,plates:1,fire:k.keys(p,[.16,1],[.26,1.1],[.54,1.1],[.7,1]),dial:k.keys(p,[.22,25],[.46,260],[.62,260],[.84,25]),boil:k.keys(p,[.34,0],[.76,1,'lin'],[.761,0,'lin']),
   nod:k.keys(p,[.36,0],[.39,-13,'out'],[.42,0,'in'],[.455,-19,'out'],[.5,0,'in'],[.55,-27,'out'],[.62,0,'in'],[.64,4],[.68,0]),head:k.keys(p,[.36,0],[.39,-7],[.42,0],[.455,8],[.5,0],[.55,-9],[.62,7],[.8,7],[.86,0]),lean:k.keys(p,[.08,0],[.22,3],[.5,3],[.66,0]),
   look:k.keys(p,[.08,[2,0]],[.18,[2,3]],[.34,[2,3]],[.39,[0,-3]],[.6,[0,-3]],[.68,[-2,1]],[.82,[-2,1]],[.88,[2,0]]),lid:k.keys(p,[.34,.14],[.38,0],[.64,0],[.7,.45],[.81,.45],[.88,.14]),L:k.keys(p,[.34,[-44,-64]],[.39,[-66,-84]],[.6,[-66,-84]],[.74,[-44,-64]]),la:k.keys(p,[.34,50],[.4,150],[.6,150],[.74,50]),lh:p>.37&&p<.67?'open':'fist'})};
 const m=k.play(pose,tab),D=k.disc(0,-88,40);
 const body=k.part(D,11,pale)+k.clip(D,P('M-60-74H60V-40H-60z',line)+k.cut('M-60-74H60',c,3))+k.cut('M-24-62H-8M0-62H16',pale,3)
  +k.plate(box(-21,-116,42,34,4),c)+C(0,-99,12.5,paper)+k.rot(m.dial,0,-99,L('M0-99V-107',line,S?4.4:3.2))+C(0,-99,3.4,line);
 const win=box(-24,-52,48,25,4),eyes=[-11,12].map(x=>k.eye(x,-39.5,8,{look:m.look,iris:0,pupil:.5,lid:m.lid,lidCol:c,ring:1})).join('');
 const head=mask(k,0,-126,'M-31-66Q0-76 31-66L34-38Q32-12 14 0H-14Q-32-12-34-38z',-70,win,eyes,'M-11-16H11M-8-8H8',36,-39);
 const steam=m.boil<=0?'':[0,1,2,3,4,5,6].map(i=>{const s=i%2?1:-1,v=Math.min(1,Math.max(0,(m.boil-i*.11)/.34));return puff(k,s*(24+34*v),-130-52*v,(14+i%3*3)*Math.sin(Math.PI*v))}).join('');
 return plates(k,91,26,m.plates,m.weld)+k.figure(m,tab,{under:m.body(k.rod('M-56-134C-56-162-28-152-24-120',4,'dark')+bottle(k,-53,-58,-6,72))+hose(k,m,[24,-62])+k.legs(-54,m,tab.legs),body:body+(m.nod<-1?k.rod(`M0-120V${(-130+m.nod).toFixed(1)}`,13,'lit'):'')+steam+m.nodAt(0,-126,head),prop:(x,y,a)=>torch(k,x,y,a,m.fire)})};

/* 2: tall, leather apron, on one wheel */
const spoke=(pose,t)=>{const k=kit(t,'fresh'),{c,pale,tint,paper,box,line,S}=k,E=[7,-114,-50],UP=[63,-128,0],AT=[72,-123,152];
 const tab={hip:[0,-29],left:[-35,-122],right:[35,-122],arm:{l:[27,26]},armR:{l:[26,25]},board:[80,-102],grip:[6,0],stow:[-54,-138,-22],
  base:{L:[-46,-73],la:75,R:[48,-74],ra:80,rb:-1,lid:0,fire:.85,plates:0,weld:0},
  work:(q,p=quick(q))=>{const {w,...j}=job(k,p,UP,AT);return {...j,lean:5*w,head:3*w,look:[2+w,0],L:[-40-10*w,-79+w],la:50+10*w,blink:[.34,.66,.86]}},
  walk:p=>({lean:7,look:[3,0],head:-3,L:p===undefined?[-62,-80]:[-57-7*k.wave(p,1,.25),-78-2*k.wave(p,2)],la:p===undefined?95:92+8*k.wave(p,1,.25),rb:.9}),
  hold:{rb:.9,blink:[.38,.92]},stand:{blink:[.26,.78]},
  take:{lean:-7,shift:6,head:3,L:[-66,-103],lh:'grab',la:-176,lb:-1},
  rest:{lean:3,head:8,nod:6,lid:.82,fire:0,L:[-41,-71],R:[52,-71],la:86,ra:90},
  stuck:{lean:10,head:8,nod:4,lid:.45,fire:0,L:[-16,-72],la:88,prop:[70,-78,168],ra:92,blink:[.14,.6]},
  cheer:p=>({prop:[62,-160+3*k.wave(p,1),4+4*k.wave(p,1,.2)],fire:1.1,L:[-60,-165+3*k.wave(p,1,.1)],la:-105,lb:-1,rb:1,lean:-2,head:-4}),
  /* the torch upright on its open hand, and the wheel runs after it */
  antic:p=>{const s=k.keys(p,[.2,0],[.29,15],[.4,-18],[.49,12],[.57,0]),a=k.keys(p,[.17,0],[.25,17],[.35,-20],[.45,14],[.52,-4],[.57,0]),on=p>.13&&p<.62,tip=[66+s,-109],o=k.turn([0,17*Z],a,[0,0]),hop=k.keys(p,[.08,0],[.13,-9,'out'],[.17,0,'in'],[.58,0],[.62,-9,'out'],[.66,0,'in']),q=[tip[0]-o[0],tip[1]-o[1]],
    w=k.keys(p,[.08,0],[.14,1],[.61,1],[.68,0]),H=[UP[0]-6,UP[1]],F=[tip[0]-15,tip[1]+8];
   return {prop:[UP[0]+(q[0]-UP[0])*w,UP[1]+(q[1]-UP[1])*w+hop,a],shift:s,run:(t.run||0)+s,fire:1,R:k.keys(p,[.08,H],[.135,F],[.615,F],[.68,H]),ra:0,rh:on?'flat':'fist',rb:1,plates:1,lean:k.keys(p,[.2,0],[.29,-7],[.4,8],[.49,-6],[.57,0]),head:k.keys(p,[.12,0],[.2,-6],[.57,-6],[.65,0],[.73,6],[.84,6],[.89,0]),
    look:k.keys(p,[.08,[2,0]],[.15,[5,-3]],[.6,[5,-3]],[.7,[-4,1]],[.84,[-4,1]],[.89,[2,0]]),L:k.keys(p,[.08,[-40,-79]],[.18,[-76,-118]],[.29,[-62,-134]],[.4,[-88,-104]],[.49,[-62,-132]],[.57,[-76,-118]],[.7,[-40,-79]]),la:k.keys(p,[.08,50],[.18,190],[.57,190],[.7,50]),lh:on?'open':'fist',lb:k.keys(p,[.08,1],[.16,-.6],[.58,-.6],[.67,1])}}};
 const m=k.play(pose,tab);
 const body=k.part('M-26-138H26Q36-138 36-128V-112L24-96V-66H-24V-96L-36-112V-128Q-36-138-26-138z',5,pale)+k.cut('M-14-134V-112',line,4)+k.cut('M14-134V-112',pale,4)+k.part('M-18-114H18V-98L30-88V-63L23-56H-23L-30-63V-88L-18-98z',E)+k.both(E,x=>k.cut('M-15-84H15V-69H-15z',x));
 const fork=k.rod('M-15-62V-46L-3-29',7,'lit')+k.rod('M15-62V-46L3-29',7,'dark');
 /* one bright strip of glass with two pupils: not the two square eyes of Stoker */
 const win=box(-23,-57,46,21,3),gh=13,gy=-53,eyes=B(-18.5,gy,37,gh,paper,2)+[-8.5,9].map(x=>C((x+m.look[0]).toFixed(2),(gy+gh/2+.5+m.look[1]*.5).toFixed(2),S?4.6:4,line)).join('')+(m.lid<.02?'':B(-18.5,gy,37,+(gh*m.lid).toFixed(2),c,1)+B(-18.5,+(gy+gh*m.lid-1).toFixed(2),37,2.4,line));
 const head=mask(k,0,-140,'M-18-76H18L29-64V-26L15 0H-15L-29-26V-64z',-76,win,eyes,'M-12-26H12M-10-18H10M-7-10H7',31,-47);
 return plates(k,91,32,m.plates,m.weld)+k.figure(m,tab,{under:m.body(k.rod('M-52-142C-52-168-20-162-20-128',4,'dark')+bottle(k,-52,-62,0,74))+hose(k,m,[20,-76])+k.at(m.shift,0,0,k.wheel(0,29,{spokes:4,turn:k.spin(m.run,29,4)})),body:fork+body+k.part(box(-9,-146,18,14,1),2,pale)+m.nodAt(0,-140,head)+k.joint([0,-29],7),prop:(x,y,a)=>torch(k,x,y,a,m.fire)})};

/* 3, rare: the first model, a wind-up diving bell on tracks. The torch stands behind the far shoulder, so the key in the crown stays free */
const diver=(pose,t)=>{const k=kit(t,'fresh'),{c,pale,tint,paper,box,line,S}=k,UP=[65,-108,0],AT=[75,-108,155];
 const tab={hip:[0,-54],left:[-47,-79],right:[44,-82],arm:{l:[26,24],q:10},armL:{z:1.05},armR:{l:[26,25]},board:[78,-100],grip:[6,0],stow:[27,-112,20],
  base:{lh:'claw',L:[-64,-47],la:80,R:[62,-46],ra:80,rb:-1,lid:.15,fire:.85,plates:0,weld:0,wind:0,hop:0,cap:[0,0]},
  work:(q,p=quick(q))=>{const {w,...j}=job(k,p,UP,AT,8);return {...j,lean:3*w,look:[2+.8*w,2*Math.max(0,w)],L:[-64-3*w,-50+w],wind:p>.4?0:k.keys(p,[.12,0],[.4,180]),blink:[.48,.74]}},
  walk:p=>({lean:4,look:[3,0],L:p===undefined?[-73,-52]:[-69-5*k.wave(p,1,.25),-49-1.5*k.wave(p,2)],la:p===undefined?110:102+8*k.wave(p,1,.25),rb:.9}),
  hold:{rb:.9,blink:[.29,.85]},stand:{blink:[.23,.77]},
  take:{lean:-5,shift:4,L:[-72,-92],lh:'grab',la:-176,lb:-1},
  rest:{lean:2,bob:2,lid:.82,fire:0,L:[-58,-43],R:[62,-56],la:86,ra:90,look:[1,3]},
  stuck:{lean:8,bob:4,lid:.52,fire:0,L:[-46,-42],la:88,prop:[76,-58,168],ra:92,look:[1,3],wind:70,blink:[.16,.63]},
  cheer:p=>({prop:[66,-116+3*k.wave(p,1),4+4*k.wave(p,1,.2)],fire:1.1,L:[-88,-92+3*k.wave(p,1,.1)],la:-140,lb:-1,rb:1,lean:-2,lid:.05,wind:p===undefined?0:360*p}),
  /* wound up too far: the eyes go round with the key, everything jumps, and the cap goes up on its spring */
  antic:(p,j=k.keys(p,[.4,0],[.45,26,'out'],[.51,0,'in'],[.54,0],[.57,8,'out'],[.6,0,'in']),e=k.keys(p,[.12,0],[.41,1080,'in']),r=k.keys(p,[.1,0],[.2,1],[.38,1],[.44,0]))=>({hop:-j,bob:-j,prop:[UP[0],UP[1]-j,k.keys(p,[.4,0],[.45,10],[.53,-8],[.62,0])],rb:1,ra:0,plates:1,fire:k.keys(p,[.36,1],[.44,1.3],[.6,1]),
   wind:p>.88?0:k.keys(p,[.08,0],[.4,1440,'in'],[.64,1980,'out']),cap:k.keys(p,[.4,[0,0]],[.47,[-56,10],'out'],[.55,[-10,-14]],[.61,[-32,8]],[.67,[-1,-12]],[.71,[-9,-6]],[.75,[0,-12]],[.82,[0,-12]],[.87,[0,0]]),
   look:p<.44?[2*(1-r)+5*r*Math.cos(e*Math.PI/180),5*r*Math.sin(e*Math.PI/180)]:k.keys(p,[.44,[2,0]],[.48,[1,-4.5]],[.68,[1,-4.5]],[.75,[-2,2]],[.84,[-2,2]],[.89,[2,0]]),lid:k.keys(p,[.1,.15],[.18,0],[.7,0],[.76,.42],[.83,.42],[.88,.15]),
   L:k.keys(p,[.36,[-64,-50]],[.45,[-88,-104]],[.53,[-88,-78]],[.64,[-64,-50]]).map((v,i)=>i?v-j*.6:v),la:k.keys(p,[.38,80],[.45,215],[.53,190],[.64,80]),lb:k.keys(p,[.36,1],[.43,-.6],[.55,-.6],[.63,1])})};
 const m=k.play(pose,tab);
 const body=k.at(-34,-127,42,k.key(0,0,(m.run||0)/184*360+m.wind,1.12))+spring(k,-143,-146+m.cap[0])+k.at(0,m.cap[0],0,k.rot(m.cap[1],0,-143,k.rod('M-9-146V-152A9 9 0 0 1 9-152V-146',5,'lit')))
  +k.part('M-48-34V-97A48 48 0 0 1 48-97V-34z',14)+k.at(0,m.cap[0],0,k.rot(m.cap[1],0,-143,k.part(box(-15,-150,30,9,2),6,pale)))
  +C(0,-99,35,line)+k.part(k.disc(0,-99,31),9,pale)+C(0,-99,25.5,line)+(S?'':[...Array(8)].map((_,i)=>{const q=(45*i)*Math.PI/180,x=28.6*Math.cos(q);return C(x.toFixed(1),(-99+28.6*Math.sin(q)).toFixed(1),1.8,x<9!==k.F?line:pale)}).join(''))
  +[-11.5,12].map(x=>k.eye(x,-99,10.5,{pie:1,iris:0,pupil:.62,look:m.look,lid:m.lid,lidCol:c,ring:1})).join('')
  +k.joint([-37,-99],6)+k.joint([37,-99],6,'dark')
  +k.part(box(-54,-61,108,14,3),12,pale)+k.rivets(12,[-42,-54],[-24,-54],[-6,-54],[24,-54],[42,-54]);
 return plates(k,91,20,m.plates,m.weld)+k.figure(m,tab,{under:hose(k,m,[34,-60])+k.at(m.shift,m.hop,0,k.track(0,122,40,{run:m.run})),body,prop:(x,y,a)=>torch(k,x,y,a,m.fire)})};

CREW.fresh=[{name:'Stoker',say:'A boiler on one big wheel',draw:stoker,rig:1,antic:'Blows out the torch, but it comes back',loop:{antic:6500}},{name:'Kettle',say:'Round belly, walks in wide awake',draw:kettle,rig:1,walks:['big',31],antic:'Boils like a kettle until the lid jumps',loop:{antic:6000}},{name:'Spoke',say:'Tall, aproned, balances on one wheel',draw:spoke,rig:1,antic:'Balances the torch on its open hand',loop:{antic:6000}},{name:'Diver',say:'The first welder, an old diving bell',draw:diver,rig:1,antic:'Overwound: eyes roll and the cap jumps',loop:{antic:6000}}];
})();

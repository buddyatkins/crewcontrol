/* DESIGNERS: beret, brush, palette, dusty rose. All eight poses, see MOTION.md. */
(()=>{
/* grip at 0,0, bristles up */
/* by level: a fine brush, a wide one, a huge one in three colours. On the paper the hand holds it higher up, so the tip stays where it was */
const brush=(k,x,y,a,z=1)=>{const v=k.lv,wide='M-23-47L-25-86Q-14-80-8-92 0-82 8-91 14-80 25-86L23-47z';
 const tip=v===0?k.part(k.box(-6,-42,12,16,1.5),1,k.pale)+k.fine(k.cut('M-6-36H0'))+k.part('M-7-43C-11-56-3-62 1-76 8-65 11-54 7-43z',2,k.c)
  :v===1?k.part(k.box(-13,-43,26,17,2),1,k.pale)+k.part('M-14-44L-15-74Q-8-70-5-78 0-70 5-77 9-70 15-74L14-44z',2,k.c)
  :k.part(k.box(-22,-46,44,20,2),1,k.pale)+k.lit(wide,k.c)+k.clip(wide,B(-8,-95,16,50,k.paper)+B(8,-95,20,50,k.tint)+k.cut('M-8-47V-95M8-47V-95',k.line,2.6));
 const whole=k.rod('M0 22V-26',v?5.5:4.5,'lit')+tip;return k.at(x,y,a,k.scale(z,v?k.at(0,[0,2,14][v]*k.aimed(a),0,whole):whole))};
/* thumb hole at the lower right, where the fist sits */
const palette=(k,x,y,a,z=1)=>k.at(x,y,a,k.scale(z,k.lit('M-23-4C-23-20-5-24 9-21 23-18 28-6 22 2 18 7 10 3 8 8 6 14 6 20-4 19-16 18-23 8-23-4z',k.pale)+C(-13,-6,4.6,k.c)+C(-1,-13,4.6,k.line)+C(12,-10,4.6,k.tint)+C(-10,7,4.2,k.line)));
/* x,y = middle of the brim, d = outline, s = stem */
const beret=(k,x,y,a,d,e,s,shine)=>k.at(x,y,a,k.rod(s,4.5,'lit',k.c)+k.part(d,e)+k.fine(k.cut(shine,k.line,2.6)));

/* The palette lives in the LEFT hand while m.pal is 1 and out of sight behind the body at 0. On the way it turns edge-on, and there it changes from before to behind the body */
const painter=(k,m,tab,q)=>{const h=m.pal,a=m.la-176,o=k.turn([-17,-12],a,[0,0]),at=[m.L[0]+o[0],m.L[1]+o[1]],b=k.keys(h,[0,0],[.5,1]),home=m.J(tab.home),w=Math.max(.05,Math.abs(2*h-1)),front=h>.5;
 const pal=k.at(home[0]+(at[0]-home[0])*b,home[1]+(at[1]-home[1])*b,0,`<g transform="scale(${w.toFixed(3)} 1)">${palette(k,0,0,a-6)}</g>`);
 return k.figure(front?{...m,lh:'none'}:m,tab,{...q,under:(h>.01&&!front?pal:'')+q.under,prop:(x,y,a)=>brush(k,x,y,a)})+(front?pal+k.hand(m.lh,m.L[0],m.L[1],m.la,k.F?'dark':'lit',(tab.armL.z||1)*m.hand('lh')):'')};

/* t.plain = a portrait: nothing beside the robot. The work: a small paper on a stand. The old stroke rolls up out of sight, a new one is painted.
   up 0..1 = rises from the line, old 0..46 = how far the old stroke has rolled away, wet 0..38 = how long the new one is (in units: the player skips pictures whose numbers hardly differ) */
const paper=(k,up,old,wet)=>{if(up<.02||k.t.plain)return '';const s=(d,y)=>k.at(0,y,0,L('M-9-42C-4-54 0-52 2-45S7-38 11-49',k.c,9,`stroke-dasharray="${d.toFixed(1)} 60"`));
 return k.clip('M60-90H130V0H60z',k.at(90,(1-up)*76,0,k.rod('M0-26V-10',5,'lit')+k.lit(k.box(-13,-9.600,26,6,1.5),k.pale)+k.lit(k.box(-16,-68,32,44,1.5),k.paper)+k.clip(k.box(-15,-67,30,42,1),(old<45.5?s(38,-old):'')+(wet>.6?s(wet,0):''))+k.lit(k.box(-17,-71,34,6,1.5),k.pale)))};
/* one unhurried stroke, in the loop: lift, turn the brush over, touch, draw along, lift off, back up */
const DOWN=[60,-121,165],ALONG=[[.22,DOWN],[.32,[81,-120,168]]];
const stroke=(k,p,up,rise=[up[0]-3,up[1]-6,up[2]-9])=>k.keys(p,[.03,up],[.08,rise],[.195,[62,-129,160]],...ALONG,[.36,[84,-131,150]],[.47,up]);
const body=(k,p,rest,back,on)=>k.keys(p,[.03,rest],[.195,back],[.22,back],[.32,on],[.36,on],[.47,rest]);
const quick=p=>p===undefined?p:Math.min(1,p*1.2); /* the action a little brisker than written, the rest is calm */
const job=(k,p)=>({job:1,pal:1,old:k.keys(p,[.02,0],[.11,46]),wet:k.keys(p,[.22,0],[.32,38])});
const DEFAULTS={pal:0,job:0,old:0,wet:0,rb:-1};

/* 0: a studio easel on casters, a camera for a head */
const easel=(pose,t)=>{const k=kit(t,'design'),{c,pale,tint,paper:white,box,line}=k,E=[12,-138,-72],UP=[69,-140,7];
 const tab={hip:[0,-62],left:[-46,-122],right:[46,-116],arm:{l:[24,22],q:9},armL:{l:[21.5,21],z:.9},grip:[4,-1],stow:[-40,-128,-24],home:[0,-104],
  base:{...DEFAULTS,L:[-57,-84],la:80,R:[59,-76],ra:80,lid:.14},
  work:(q,p=quick(q))=>({...job(k,p),prop:stroke(k,p,UP),rb:k.keys(p,[.03,1],[.195,.8],[.36,.8],[.47,1]),lean:body(k,p,0,-3,3),head:body(k,p,0,2,3),L:body(k,p,[-46,-80],[-49,-82],[-43,-80]),la:176,look:k.keys(p,[.03,[3,1]],[.08,[4,4]],[.36,[5,4]],[.46,[3,1]]),blink:[.62,.9]}),
  walk:p=>({pal:1,lean:5,shift:-3,look:[5,1],head:-1,L:p===undefined?[-51,-80]:[-47-6*k.wave(p,1,.25),-80],la:p===undefined?172:173+5*k.wave(p,1,.25),rb:.9,bob:.6*k.wave(p,4)}),
  hold:{pal:1,L:[-46,-80],la:176,rb:.9,look:[4,1],blink:[.35,.9]},stand:{look:[3,1],blink:[.22,.74]},
  take:{lean:-6,shift:9,look:[-5,1],head:-2,L:[-64,-103],lh:'grab',la:-176,lb:-1,R:[58,-76]},
  rest:{head:8,nod:7,lid:.8,look:[3,4],L:[-53,-80],R:[55,-73],la:88,ra:90},
  stuck:{lean:8,head:9,nod:4,lid:.45,look:[3,5],L:[-41,-80],la:90,prop:[79,-80,178],ra:0,rb:1,blink:[.16,.64]},
  cheer:p=>({pal:1,prop:[66,-158+3*k.wave(p,1),4+5*k.wave(p,1,.2)],L:[-71,-147+3*k.wave(p,1,.1)],la:240,lb:-1,rb:1,lean:-2,head:-3,look:[4,-3],lid:.05})};
 const m=k.play(pose,tab),sp=k.spin(m.run,11,2);
 const legs=k.rod('M0-62V-22',7,'dark')+k.rod('M-36-36H36',5,'lit')+k.rod('M-24-62L-42-22',9,'lit')+k.rod('M24-62L42-22',9,'dark')
  +k.wheel(0,11,{side:'dark',spokes:2,turn:sp})+k.wheel(-44,13,{side:'lit',spokes:2,turn:k.spin(m.run,13,2)})+k.wheel(44,13,{side:'dark',spokes:2,turn:k.spin(m.run,13,2)});
 const pic=box(-37,-132,74,62,1),hill='M-40-98C-26-118-14-112-2-103S22-102 40-118V-70H-40z',low='M-40-84C-22-97-6-88 8-85S28-86 40-91V-70H-40z';
 const canvas=k.part(box(-46,-141,92,72,3),12,pale)+k.plate(pic,line)+k.clip(pic,k.clip(k.litSide(E),P(pic,white)+C(-20,-119,6.5,c)+P(hill,c)+P(low,line))+k.clip(k.half(18,0),L(hill,c,3)+L(low,c,3)))
  +k.part(box(-54,-73,108,11,2),12,c)+k.fine(k.cut('M-34-67.500H-8'));
 const head=k.part(box(-34,-196,64,44,6),99,line,{rim:k.rim})+k.plate(box(-34,-196,64,44,6),k.rim)
  +k.eye(8,-173,15.500,{look:m.look,lid:m.lid,lidCol:m.lid>.2?c:undefined,ring:4})+C(-21,-181,4.600,white)+k.fine(L('M-27-168H-15M-27-162H-15',pale,2.6));
 const hat=beret(k,-2,-192,-4,'M-38 0C-50-20-18-31 8-30 34-29 50-16 44-4 36 2 22-1 8-1-10-2-24 1-38 0z',[10,-30,0],'M0-28L-4-40','M-30-12Q-22-21-6-22');
 return paper(k,m.job,m.old,m.wet)+painter(k,m,tab,{under:k.at(m.shift,0,0,legs),body:canvas+k.part(box(-10,-156,20,18,2),2,pale)+m.nodAt(0,-146,head+hat)})};

/* 1: a tall thin painter, canvas for a chest, long legs, half-shut eyes */
const dandy=(pose,t)=>{const k=kit(t,'design'),{c,pale,tint,paper:white,box,line}=k,E=9,UP=[66,-146,8];
 const tab={hip:[0,-72],left:[-29,-128],right:[29,-128],arm:{l:[28,27],q:8},armL:{l:[22,21.5],z:.9},legs:{half:14,reach:33,l:[33,32],q:9,boot:'slim'},grip:[4,-1],stow:[-24,-124,-26],home:[0,-106],
  base:{...DEFAULTS,mus:0,mur:0,tw:0,L:[-39,-90],la:78,R:[40,-80],ra:80,lid:.38,look:[2.5,1]},
  work:(q,p=quick(q))=>({...job(k,p),prop:stroke(k,p,UP),rb:k.keys(p,[.03,.65],[.195,.8],[.36,.8],[.47,.65]),lean:body(k,p,0,-3,5),shift:body(k,p,0,-3,3),head:body(k,p,0,3,-2),L:body(k,p,[-39,-89],[-44,-92],[-34,-88]),la:176,look:k.keys(p,[.03,[2.5,1]],[.08,[3,3]],[.36,[3,3]],[.46,[2.5,1]]),lid:k.keys(p,[.03,.38],[.18,.46],[.36,.46],[.47,.38]),blink:[.7]}),
  walk:p=>({pal:1,lean:6+.5*k.wave(p,2,.1),head:-2,look:[3,1],L:p===undefined?[-46,-86]:[-37-9*k.wave(p,1,.75),-88-1.5*k.wave(p,2,.25)],la:p===undefined?168:173+7*k.wave(p,1,.75),rb:.85}),
  hold:{pal:1,L:[-39,-89],la:176,rb:.85,look:[2.5,1],blink:[.44,.88]},stand:{look:[2.5,1],blink:[.36,.84]},
  take:{lean:-6,shift:2,head:2,look:[-3,1],L:[-62,-103],lh:'grab',la:-176,lb:-1,R:[38,-82]},
  rest:{bob:3,lean:3,head:9,nod:5,lid:.86,look:[1,3],L:[-32,-85],R:[42,-76],la:88,ra:90},
  stuck:{bob:7,lean:10,head:9,nod:3,lid:.52,look:[1,3],L:[-19,-84],la:90,prop:[74,-80,178],ra:0,rb:1,blink:[.21,.75]},
  /* paints itself a moustache, is very pleased with it, and wipes it off behind the palette. mus mur = length of its two halves, tw = how it sits */
  antic:p=>{const K=(...q)=>k.keys(p,...q);return {job:1,pal:1,prop:K([.07,UP],[.15,[70,-126,-50]],[.19,[69,-137,-76]],[.21,[69,-137,-76]],[.3,[50,-140,-78]],[.35,[69,-139,-76]],[.44,[88,-144,-72]],[.48,[84,-136,-50]],[.56,UP]),rb:K([.07,.65],[.2,1],[.46,1],[.56,.65]),
   mus:K([.21,0],[.3,42],[.78,42],[.82,0]),mur:K([.35,0],[.44,42],[.78,42],[.82,0]),tw:K([.57,0],[.6,13],[.64,-13],[.68,13],[.72,0]),head:K([.1,0],[.2,3],[.46,3],[.54,-5],[.72,-5],[.8,0]),lean:K([.1,0],[.2,-2],[.46,-2],[.56,-4],[.72,-4],[.82,0]),
   look:K([.08,[2.5,1]],[.16,[2,4]],[.46,[2,4]],[.54,[0,0]],[.72,[0,0]],[.88,[0,0]],[.93,[2.5,1]]),lid:K([.08,.38],[.16,.2],[.46,.2],[.54,.12],[.72,.12],[.84,.5],[.9,.38]),L:K([.7,[-39,-89]],[.78,[5,-138]],[.83,[5,-138]],[.91,[-39,-89]]),la:K([.7,176],[.78,216],[.83,216],[.91,176])}},
  cheer:p=>({pal:1,prop:[58,-172+3*k.wave(p,1),6+5*k.wave(p,1,.2)],L:[-62,-152+3*k.wave(p,1,.1)],la:232,lb:-1,rb:1,lean:-2,head:-4,lid:.2,look:[2.5,-1.5],bob:-1})};
 const m=k.play(pose,tab),look={look:m.look,iris:0,pupil:.5,lid:m.lid};
 const torso=k.part(box(-29,-141,58,69,3),E)+k.lit(box(-20,-130,36,46,1.5),white)+k.clip(box(-20,-130,36,46,1.5),B(-24,-100,44,20,tint)+C(-6,-115,8.5,c)+P('M-10-84L4-108 18-84z',line))+k.rivets(E,[24,-79]);
 const head=k.part(box(-22,-191,46,41,8),6,pale)+k.eye(-8,-174,8,look)+k.eye(13,-174,8,look)+k.cut('M-11-157.500H2',line,3)
  +(m.mus>.6?k.at(-3,-160,m.tw,k.scale(1.3,k.at(3,160,0,[[-1,m.mus],[1,m.mur]].map(([s,n])=>n<.6?'':[[line,11],[c,6]].map(([q,w])=>L(`M${-3+s*2}-160C${-3+s*9}-151 ${-3+s*21}-151 ${-3+s*25}-160Q${-3+s*27}-167 ${-3+s*20}-167`,q,w,`stroke-dasharray="${n.toFixed(1)} 90"`)).join('')).join('')))):'');
 const hat=beret(k,0,-187,-7,'M-27 2C-34-8-46-10-45-20-42-34-12-36 8-31 28-26 34-10 28 2z',[4,-34,2],'M-8-30L-10-42','M-36-18Q-31-26-18-27');
 return paper(k,m.job,m.old,m.wet)+painter(k,m,tab,{under:k.legs(-74,m,tab.legs),body:torso+k.rod('M1-140V-152',9,'lit')+m.nodAt(0,-146,head+hat)})};

/* 2: a paint tin with the face on the tin, two short legs */
const tin=(pose,t)=>{const k=kit(t,'design'),{c,pale,tint,paper:white,box,line}=k,e=8,UP=[71,-122,7];
 const tab={hip:[0,-36],left:[-46,-106],right:[46,-98],arm:{l:[23,22],q:10},armL:{l:[23,22.5],z:.9},legs:{half:24,reach:24,l:[17,16],q:12,boot:'boot'},board:[81,-92],grip:[4,-1],stow:[-42,-112,-24],home:[0,-84],
  base:{...DEFAULTS,L:[-57,-66],la:78,R:[58,-58],ra:80,lid:.18,hat:0,look:[3,0]},
  work:(q,p=quick(q))=>({...job(k,p),prop:stroke(k,p,UP),rb:k.keys(p,[.03,1],[.195,.7],[.36,.7],[.47,1]),lean:body(k,p,0,-2,5),shift:body(k,p,0,-6,2),L:body(k,p,[-46,-61],[-52,-63],[-42,-62]),la:176,look:k.keys(p,[.03,[3,0]],[.08,[4,3]],[.36,[4,3]],[.46,[3,0]]),blink:[.66,.7,.95]}),
  walk:p=>({pal:1,lean:6+.5*k.wave(p,2,.1),shift:-11,look:[4,0],L:p===undefined?[-49,-67]:[-45-6*k.wave(p,1,.75),-67],la:p===undefined?172:174+5*k.wave(p,1,.75),rb:.8}),
  hold:{pal:1,shift:-6,L:[-51,-62],la:176,rb:.8,look:[3,0],blink:[.3,.34,.84]},stand:{look:[3,0],blink:[.26,.8]},
  take:{lean:-6,shift:10,look:[-4,0],L:[-62,-101],lh:'grab',la:-176,lb:-1,R:[64,-60]},
  rest:{bob:2,hat:7,lean:2,lid:.82,look:[1,4],L:[-51,-62],R:[55,-56],la:88,ra:90},
  stuck:{bob:3,lean:8,hat:4,lid:.5,look:[2,4],L:[-41,-64],la:90,prop:[85,-80,178],ra:0,rb:1,blink:[.19,.69]},
  cheer:p=>({pal:1,prop:[68,-140+3*k.wave(p,1),4+5*k.wave(p,1,.2)],L:[-66,-142+3*k.wave(p,1,.1)],la:232,lb:-1,rb:1,lean:-2,hat:-3,lid:.05,look:[3,-3],bob:-1})};
 const m=k.play(pose,tab),look={look:m.look,lid:m.lid,lidCol:m.lid>.21?tint:undefined};
 const can=box(-44,-132,88,96,4),E=[e,-132,-36];
 const drip='M-50-140H50V-108a6 6 0 0 1-12 0V-114a5 5 0 0 0-10 0V-111a6 6 0 0 1-12 0V-114a5 5 0 0 0-10 0a6 6 0 0 1-12 0a5 5 0 0 0-10 0V-111a6 6 0 0 1-12 0V-113a4 4 0 0 0-8 0V-76a6 6 0 0 1-12 0V-140z';
 const body1=k.part(can,E,pale)+k.clip(can,k.clip(k.litSide(E),P(drip,c)+k.cut(drip,line,3))+k.clip(k.half(e+7,0),L(drip,c,3)))
  +k.part(box(-49,-46,98,11,3),e,pale)+k.part(box(-49,-137,98,13,3),e,c)
  +k.eye(-19,-88,11.5,look)+k.eye(13,-88,11.5,look)+k.smile(-10,-65,22,line,4);
 const hat=beret(k,2,-136,3,'M-42 0C-56-18-24-36 6-35 38-34 58-18 50-4 42 2 24-1 8-1-10-2-28 1-42 0z',[8,-35,0],'M4-33L9-45','M-34-14Q-26-25-8-27');
 return paper(k,m.job,m.old,m.wet)+painter(k,m,tab,{under:k.legs(-40,m,tab.legs),body:body1+k.at(0,m.hat,0,hat)})};

/* 3, the rare one: the first of them, a tin cone in big shoes with a colour wheel on its chest, wound up by the key in the back of its head */
const fresco=(pose,t)=>{const k=kit(t,'design'),{c,pale,tint,paper:white,box,line}=k,E=[7,-150,-62],UP=[64,-142,8];
 const tab={hip:[0,-58],left:[-17,-134],right:[17,-134],arm:{l:[33,31],q:8.5,r:8},armL:{l:[27,26],z:.95},legs:{half:20,reach:28,l:[25,24],q:10,boot:'big'},grip:[4,-1],stow:[25,-114,27],home:[0,-80],
  base:{...DEFAULTS,L:[-48,-92],la:80,R:[48,-90],ra:80,lid:.16,look:[2.5,1],wind:0},
  work:(q,p=quick(q))=>({...job(k,p),wind:k.keys(p,[.08,0],[.36,180,'soft'],[.36,0]),prop:stroke(k,p,UP),rb:k.keys(p,[.03,.8],[.195,.8],[.36,.8],[.47,.8]),lean:body(k,p,0,-3,5),head:body(k,p,0,3,2),L:body(k,p,[-48,-88],[-52,-90],[-44,-87]),la:176,look:k.keys(p,[.03,[2.5,1]],[.08,[3.5,3]],[.36,[3.5,3]],[.46,[2.5,1]]),blink:[.6,.86]}),
  walk:p=>({pal:1,lean:6+.5*k.wave(p,2,.1),shift:-4,head:-2,look:[3,1],L:p===undefined?[-50,-86]:[-46-7*k.wave(p,1,.75),-87-1.5*k.wave(p,2,.25)],la:p===undefined?170:173+6*k.wave(p,1,.75),rb:.85}),
  hold:{pal:1,L:[-48,-88],la:176,rb:.85,look:[2.5,1],blink:[.4,.82]},stand:{look:[2.5,1],blink:[.3,.79]},
  take:{lean:-6,shift:4,head:2,look:[-3,1],L:[-64,-103],lh:'grab',la:-176,lb:-1,R:[46,-88]},
  rest:{bob:3,lean:2,head:10,nod:5,lid:.84,look:[1,3],L:[-42,-86],R:[46,-85],la:86,ra:90},
  stuck:{wind:62,bob:6,lean:11,head:12,nod:4,lid:.5,look:[1,3],L:[-28,-82],la:90,prop:[74,-80,178],ra:0,rb:1,blink:[.24,.7]},
  cheer:p=>({pal:1,prop:[56,-170+3*k.wave(p,1),6+5*k.wave(p,1,.2)],L:[-60,-96+4*k.wave(p,1,.1)],la:196,lb:-1,rb:1,lean:-2,head:-4,lid:.03,look:[2.5,-1.5],bob:-1,wind:p===undefined?0:360*p})};
 const m=k.play(pose,tab),look={look:m.look,pie:1,iris:0,pupil:.62,lid:m.lid,lidCol:m.lid>.2?tint:undefined};
 const w=(x,y,a,b,f)=>{const q=v=>`${(x+13*Math.cos(v*Math.PI/180)).toFixed(1)} ${(y+13*Math.sin(v*Math.PI/180)).toFixed(1)}`;return P(`M${x} ${y}L${q(a)}A13 13 0 0 1 ${q(b)}z`,f)};
 const wheel=k.lit(k.disc(-2,-91,13),white)+w(-2,-91,-90,30,c)+w(-2,-91,150,270,tint)+k.cut('M-2-91V-104M-2-91L9.300-84.500M-2-91L-13.300-84.500',line,2.4);
 const cone=k.part('M-16-150H16L31-62H-31z',E)+wheel+k.clip('M-16-150H16L31-62H-31z',k.part(box(-60,-71,120,8,0),7,pale))+k.clip('M-16-150H16L31-62H-31z',k.part(box(-60,-122,120,6,0),7,pale))+k.rivets(7,[-22,-67],[-7,-67],[21,-67])+k.part(box(-15,-155,30,9,3),4,pale);
 const head=k.key(-20,-170,(m.run||0)/184*360+m.wind)+k.part(k.disc(0,-174,24),6,pale)+k.eye(-8,-176,9,look)+k.eye(12,-176,9,look)
  +k.both(6,x=>L('M-14-160Q-13-155-8-157Q-2-159 2-162Q6-159 12-157Q17-155 18-160',x,k.S?4:3),pale);
 const hat=beret(k,0,-189,4,'M-27 1C-31-10-22-24 0-27 24-30 47-24 46-10 45 0 36 3 28 0 10-4-10-2-27 1z',[13,-28,2],'M-2-26L-5-38','M-19-10Q-14-18-4-19');
 return paper(k,m.job,m.old,m.wet)+painter(k,m,tab,{under:k.legs(-60,m,tab.legs),body:cone+m.nodAt(0,-152,head+hat)})};

CREW.design=[{name:'Easel',say:'A studio easel on casters',draw:easel,rig:1},{name:'Dandy',say:'Tall, slim and very particular',draw:dandy,rig:1,walks:['slim',33],loop:{antic:6000},antic:'Paints itself a moustache, wipes it off'},{name:'Gloss',say:'A cheerful paint tin on short legs',draw:tin,rig:1,walks:['boot',24]},{name:'Fresco',say:'The first painter, runs on clockwork',draw:fresco,rig:1,walks:['big',28]}];
})();

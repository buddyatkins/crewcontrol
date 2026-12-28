/* PROJECT MANAGERS: headset or handset, the "?" sign, brown. All eight poses, see MOTION.md. */
(()=>{
/* the sign: grip at 0,0, board up. h = how far the board is above the hand; the pole keeps its length, so a smaller h means the hand holds it higher up. Always all lit.
   below 0 = turned the other way, where the front has the answer (!) on it, only in the antic. ask 1 = the question, only in work: a readable ? means the owner is being asked. 0 = the plain back with a handset on it; in between the board turns on its pole */
const board=(k,f,aha)=>`<g transform="scale(${Math.max(.1,Math.abs(f)).toFixed(3)} 1)">${k.lit(k.box(-26,-25,52,50,3),k.c)+(f>0?B(-22,-21,44,42,k.paper,1.5)+(aha?L('M0-14V1',k.line,8)+C(0,12.5,4.6,k.line):QM(0,-1.6,k.S?1.3:1.16,k.line)):P('M-17 8V-1Q-17-10-8-10H8Q17-10 17-1V8Q17 9.500 15.500 9.500H8.500Q7 9.500 7 8V1H-7V8Q-7 9.500-8.500 9.500H-15.500Q-17 9.500-17 8z',k.pale))}</g>`;
/* by level: the sign, one arrow under it, two arrows */
const arrows=(k,h)=>!k.lv?'':k.at(0,-h+41,0,k.lit('M-22-10H17L29 0 17 10H-22z',k.tint)+k.cut('M-12 0H11',k.line,3))+(k.lv<2?'':k.at(0,-h+66,0,k.lit('M22-10H-17L-29 0-17 10H22z',k.pale)+k.cut('M12 0H-11',k.line,3)));
/* standing beside the robot, the pole ends on the line and never goes through it */
const POLE=124,sign=(k,x,y,a,q,ask,h=Math.max(q,POLE+(y+6)/Math.max(.5,Math.cos(a*Math.PI/180))))=>k.at(x,y,a,k.rod(`M0 ${(POLE-h).toFixed(2)}V${(-h+22).toFixed(2)}`,5,'lit')+arrows(k,h)+k.at(0,-h,0,board(k,Math.cos(Math.PI*(1-ask)),ask<0)));
/* ear cup; side decides light */
const cup=(k,x,y,w,h,side)=>side==='lit'?k.lit(k.box(x-w/2,y-h/2,w,h,4),k.tint):k.dark(k.box(x-w/2,y-h/2,w,h,4),k.c);
const mic=(k,d,x,y)=>k.rod(d,3.4,'lit')+k.lit(k.box(x-6,y-4.5,12,9,4),k.c);
/* the slow raise, in loop time: sink a little, up, stay, back; then a long pause. 0 = the still, -1 = lowest, 1 = highest */
const raise=(k,p)=>k.keys(p,[.05,0],[.17,-1],[.33,1],[.46,1],[.62,0]);
const lift=(w,at,low,high)=>at.map((q,i)=>q+(w<0?-w*(low[i]-q):w*(high[i]-q)));

/* 0: a whole telephone exchange in one cabinet, on two wheels */
const exchange=(pose,t)=>{const k=kit(t,'manage'),{c,pale,tint,paper,box,line,S}=k,E=[11,-176,-32],UP=[66,-116,.5];
 const tab={hip:[0,-30],left:[-42,-86],right:[42,-86],arm:{l:[25,23]},armR:{l:[25,24]},grip:[6,-1],stow:[-46,-106,-12],holster:[-59,-167,-12,{h:7,to:[20,22]}],
  base:{lh:'claw',L:[-55,-45],la:80,R:[56,-43],ra:80,rb:-1,lid:.14,pole:107,ask:0,dial:18,hat:0},
  work:(p,w=raise(k,p))=>({ask:1,prop:lift(w,UP,[67,-106,2],[64,-129,-2]),rb:1,L:lift(w,[-56,-48],[-54,-46],[-62,-50]),lean:-2*w,dial:18+10*w,hat:-2*Math.max(0,w),blink:[.4,.7,.93]}),
  walk:p=>({lean:5,dial:38,L:p===undefined?[-68,-50]:[-61-7*k.wave(p,1,.25),-48-2*k.wave(p,2)],la:p===undefined?125:112+10*k.wave(p,1,.25),rb:.9}),
  hold:{dial:30,rb:.9,blink:[.28,.84]},stand:{blink:[.22,.74]},
  take:{lean:-7,shift:4,dial:-35,L:[-66,-103],lh:'grab',la:-176,lb:-1},
  rest:{lean:3,bob:3,hat:6,lid:.8,dial:-70,L:[-50,-41],R:[58,-39],la:86,ra:90},
  stuck:{lean:7,shift:-13,bob:2,hat:4,lid:.46,dial:75,L:[-48,-40],la:88,prop:[66,-86,2],pole:44,ra:4,rb:1,blink:[.16,.64]},
  cheer:p=>({prop:[63,-130+3*k.wave(p,1),2+4*k.wave(p,1,.2)],L:[-68,-121+3*k.wave(p,1,.1)],la:-110,lb:-1,rb:1,lean:-2,lid:.04,dial:0,hat:-3})};
 const m=k.play(pose,tab);
 /* the eyes are two gauges: the needle looks, a shutter is the lid */
 const gauge=(x,y,r)=>C(x,y,r+2.6,line)+C(x,y,r,paper)+k.clip(k.disc(x,y,r),k.rot(m.dial,x,y+1,L(`M${x} ${y+1}V${y-r+4.5}`,line,S?4.8:3.8)+C(x,y+1,S?5.4:4.8,line))+P(`M${x-r-2} ${y-r-3}H${x+r+2}V${(y-r+2*r*m.lid).toFixed(2)}H${x-r-2}z`,c)+k.cut(`M${x-r-2} ${(y-r+2*r*m.lid).toFixed(2)}H${x+r+2}`,line,2.4));
 const gear=[-25,25].map(x=>k.part(box(x-7,-40,14,18,1),x<0?99:-99,pale)+k.wheel(x,18,{side:x<0?'lit':'dark',spokes:3,turn:k.spin(m.run,18,3)})).join('');
 const band=k.part('M-51-138V-150A51 47 0 0 1 51-150V-138H42V-150A42 38 0 0 0-42-150V-138z',8,pale);
 const body=k.part('M-40-150Q-40-176-16-176H16Q40-176 40-150V-34H-40z',E)
  +k.plate(box(-33,-165,66,51,5),k.rim)+gauge(-15,-145,12.5)+gauge(15,-145,12.5)+k.smile(3,-125,20,pale,2.4)
  +k.part(box(-31,-104,62,49,2),13,pale)
  +[[-3,-95],[9,-95],[21,-95],[21,-84],[-22,-73],[-22,-62],[-10,-62],[2,-62]].map(([x,y],i)=>S&&i%2?'':C(x,y,S?3.6:2.8,x<13?line:pale)).join('')
  +k.rod('M-21-94C-21-66 21-92 21-65',S?5.4:4.4,'lit',c)
  +k.fine(k.both(E,x=>k.cut('M-30-44H30',x)));
 const cups=cup(k,-47,-138,15,34,'lit')+cup(k,47,-138,15,34,'dark')+mic(k,'M-48-119Q-47-108-34-111',-26,-112);
 return k.figure(m,tab,{under:k.at(m.shift,0,0,gear),body:k.at(0,m.hat,0,band)+body+k.at(0,m.hat,0,cups),prop:(x,y,a)=>sign(k,x,y,a,m.pole,m.ask)})};

/* 1: switchboard chest, separate head with a headset, easy smile, walks */
const patch=(pose,t)=>{const k=kit(t,'manage'),{c,pale,tint,paper,box,line,S}=k,E=[13,-130,-54],UP=[67,-120,0];
 const tab={hip:[0,-54],left:[-46,-116],right:[46,-114],arm:{l:[27,26],q:11},armL:{z:1.12},armR:{l:[24,23],z:1.08},board:[80,-103],grip:[5,-1],legs:{half:24,reach:31,l:[23,22],q:11,boot:'big'},stow:[-46,-94,-15],holster:[-62,-153,-15,{h:7,to:[20,22]}],
  base:{L:[-54,-67],la:75,R:[56,-70],ra:80,rb:-1,lid:.3,pole:107,ask:0},
  work:(p,w=raise(k,p))=>({ask:1,prop:[...lift(w,UP.slice(0,2),[69,-109],[66,-133]),k.keys(p,[.17,0],[.3,-7],[.42,7],[.58,0])],rb:1,L:lift(w,[-49,-70],[-48,-69],[-58,-73]),la:50,lean:-2.5*w,head:2*w,look:[2,-1.2*Math.max(0,w)],blink:[.36,.78]}),
  walk:p=>({lean:6+.5*k.wave(p,2,.1),look:[3,0],head:-2-.6*k.wave(p,2,.1),L:p===undefined?[-68,-70]:[-55+14*k.wave(p,1,.25),-69-3*k.wave(p,2,.25)],la:p===undefined?80:82-20*k.wave(p,1,.25),rb:.9}),
  hold:{rb:.9,blink:[.34,.9]},stand:{blink:[.3,.8]},
  take:{lean:-5,shift:8,head:2,L:[-66,-103],lh:'grab',la:-176,lb:-1},
  rest:{bob:3,lean:3,head:8,nod:5,lid:.85,L:[-50,-64],R:[59,-66],la:86,ra:90},
  stuck:{bob:4,lean:8,shift:-15,head:8,nod:3,lid:.55,L:[-50,-63],la:88,prop:[66,-86,2],pole:44,ra:4,rb:1,blink:[.2,.7]},
  cheer:p=>({prop:[66,-155+3*k.wave(p,1),2+5*k.wave(p,1,.2)],pole:89,L:[-72,-158+3*k.wave(p,1,.1)],la:-105,lb:-1,rb:1,lean:-2,head:-3,lid:.1,bob:-1}),
  /* the plain sign whirls round and has the answer on it: aha! And back: it has forgotten it again. Never a ? here: nobody is being asked */
  antic:(p,j=k.keys(p,[.41,0],[.45,11,'out'],[.49,0,'in']))=>({pole:k.keys(p,[.1,107],[.24,92],[.64,92],[.76,107]),prop:[...k.keys(p,[.08,[67,-120]],[.15,[69,-108]],[.24,[66,-126]],[.62,[66,-126]],[.74,[67,-120]]).map((v,i)=>i?v-j:v),0],ask:k.keys(p,[.15,0],[.38,-3,'soft'],[.6,-3],[.74,0,'soft']),rb:1,bob:-j,fr:[22,j,0],fl:[-28,j,0],
   L:k.keys(p,[.1,[-49,-70]],[.36,[-49,-70]],[.45,[-73,-137]],[.56,[-73,-137]],[.68,[-52,-72]],[.74,[-52,-72]],[.79,[-79,-103]],[.84,[-79,-103]],[.9,[-49,-70]]),la:k.keys(p,[.36,50],[.45,-90],[.56,-90],[.68,50],[.74,50],[.79,-160],[.84,-160],[.9,50]),lh:p>.38&&p<.62?'point':p>.75&&p<.87?'open':'fist',
   lb:k.keys(p,[.36,1],[.43,-1],[.58,-1],[.66,1]),look:k.keys(p,[.1,[2,0]],[.17,[3,-3]],[.4,[3,-3]],[.45,[-1,1]],[.58,[-1,1]],[.64,[3,-3]],[.75,[3,-3]],[.79,[-1,1]],[.85,[-1,1]],[.9,[2,0]]),lid:k.keys(p,[.38,.3],[.43,.02],[.6,.02],[.72,.4],[.84,.4],[.9,.3]),head:k.keys(p,[.1,0],[.18,-5],[.38,-5],[.44,4],[.58,4],[.66,-4],[.75,-4],[.79,9],[.84,9],[.9,0])})};
 const m=k.play(pose,tab);
 const torso=k.part(box(-43,-130,86,76,5),E)+k.plate(box(-29,-121,58,40,3),tint)
  +[-19,-6.5,6.5,19].map(x=>C(x,-112,S?3.8:3.2,pale)).join('')+L('M-19-112C-19-80 6-80 6.5-112',c,S?6:4.6)+L('M-6.500-112C-6-84 19-84 19-112',pale,S?6:4.6)
  +k.lit(box(-31,-73,26,10,1.5),paper)+k.fine(k.cut('M-26-68H-12',line,2.4))+[4,20].map(x=>C(x,-68,4.6,line)+C(x,-68,2.6,x<13?tint:pale)).join('')+k.rivets(E,[-37,-60],[37,-60],[37,-124]);
 const band=k.part('M-35-152A35 37 0 0 1 35-152H27A27 28 0 0 0-27-152z',6,c);
 const head=k.part(box(-8,-138,16,12,1),2,pale)+band+k.part(box(-25,-172,50,39,7),7,pale)
  +[-10,12].map(x=>k.eye(x,-157,7.5,{look:m.look,iris:0,pupil:.5,lid:m.lid})).join('')+k.both(7,x=>k.smile(6,-143.5,20,x),pale)
  +cup(k,-31,-153,14,28,'lit')+cup(k,31,-153,14,28,'dark')+mic(k,'M-33-137Q-33-129-27-129',-22,-129);
 return k.figure(m,tab,{under:k.legs(-58,m,tab.legs),body:torso+m.nodAt(0,-134,head),prop:(x,y,a)=>sign(k,x,y,a,m.pole,m.ask)})};

/* 2: a rotary telephone, handset for a hat */
const dial=(pose,t)=>{const k=kit(t,'manage'),{c,pale,tint,paper,box,line,S}=k,E=[8,-160,-50],UP=[66,-118,.5];
 const tab={hip:[0,-52],left:[-37,-108],right:[37,-108],arm:{l:[26,24]},armR:{l:[25,24]},grip:[6,-1],legs:{half:20,reach:29,l:[22,21],q:10,boot:'boot'},stow:[-52,-114,-12],holster:[-66,-181,-12,{h:7,to:[20,22]}],
  base:{L:[-52,-62],la:75,R:[54,-63],ra:78,rb:-1,lid:.2,pole:107,ask:0,hat:[0,0],ring:0},
  /* it lifts its hat, the handset, while the sign is up */
  work:(p,w=raise(k,p))=>({ask:1,prop:lift(w,UP,[68,-107,2],[67,-130,3]),rb:1,L:lift(w,[-50,-68],[-49,-66],[-58,-71]),la:60,lean:-2*w,hat:k.keys(p,[.2,[0,0]],[.34,[-9,-5]],[.46,[-9,-5]],[.6,[0,0]]),ring:k.keys(p,[.2,0],[.36,62],[.44,62],[.62,0]),blink:[.3,.67,.9]}),
  walk:p=>({lean:6+.5*k.wave(p,2,.1),look:[3,0],hat:[0,-2-.8*k.wave(p,2,.1)],L:p===undefined?[-66,-68]:[-54+13*k.wave(p,1,.25),-66-3*k.wave(p,2,.25)],la:p===undefined?90:84-20*k.wave(p,1,.25),rb:.9}),
  hold:{rb:.9,blink:[.24,.78]},stand:{blink:[.36,.86]},
  take:{lean:-7,shift:8,L:[-66,-103],lh:'grab',la:-176,lb:-1},
  rest:{bob:3,lean:3,lid:.82,hat:[3,5],L:[-48,-59],R:[57,-59],la:86,ra:90},
  stuck:{bob:4,lean:8,shift:-15,lid:.48,hat:[2,9],L:[-46,-60],la:88,prop:[66,-86,2],pole:44,ra:4,rb:1,blink:[.24,.74]},
  cheer:p=>({prop:[73,-145+3*k.wave(p,1),3+4*k.wave(p,1,.2)],pole:97,L:[-68,-143+3*k.wave(p,1,.1)],la:-110,lb:-1,rb:1,lean:-2,lid:.05,hat:[-8+3*k.wave(p,1,.1),-4]})};
 const m=k.play(pose,tab);
 const cord=k.rod(`M-44 ${(-150+m.hat[0]).toFixed(2)}C-62-128-40-112-52-92S-46-66-36-64`,4,'lit',c);
 const holes=[...Array(S?6:9)].map((_,i)=>{const q=(-215+m.ring+i*(S?50:31))*Math.PI/180;return [17*Math.cos(q),-90+17*Math.sin(q)]});
 const body=k.part('M-24-162H24L46-60Q48-50 38-50H-38Q-48-50-46-60z',E)
  +C(0,-90,28.5,line)+k.part(k.disc(0,-90,24),0,pale)+k.both(0,q=>holes.map(([x,y])=>C(x.toFixed(1),y.toFixed(1),S?4.2:3.5,q)).join(''),pale)+C(0,-90,9.5,line)+C(0,-90,7,c)
  +k.fine(k.both(E,x=>k.cut('M-36-57H36',x)));
 const eyes=[-11,12].map(x=>k.eye(x,-137,8.5,{look:m.look,iris:0,pupil:.5,lid:m.lid,lidCol:tint})).join('');
 const hook=k.part(box(-15,-172,30,14,2),4,pale);
 const phone=k.part('M-54-150V-172Q-54-192-32-192H32Q54-192 54-172V-150Q54-147 51-147H32Q29-147 29-150V-160Q29-167 22-167H-22Q-29-167-29-160V-150Q-29-147-32-147H-51Q-54-147-54-150z',9,pale)+k.fine(k.cut('M-40-183H-8')+k.both(9,x=>k.cut('M-50-156H-33M33-156H50',x),k.rim));
 return k.figure(m,tab,{under:k.legs(-56,m,tab.legs),body:cord+body+eyes+hook+k.at(0,m.hat[0],0,k.rot(m.hat[1],0,-165,phone)),prop:(x,y,a)=>sign(k,x,y,a,m.pole,m.ask)})};

/* 3, rare: the first model, a wind-up candlestick telephone. The sign stands behind its back, so the key at the back of the head stays free */
const candle=(pose,t)=>{const k=kit(t,'manage'),{c,pale,tint,paper,box,line,S}=k,UP=[66,-114,.5];
 const tab={hip:[0,-50],left:[-29,-106],right:[29,-106],arm:{l:[27,25]},armR:{l:[26,25]},grip:[6,-1],stow:[-4,-126,-5],
  base:{L:[-46,-62],la:75,R:[48,-62],ra:80,rb:-1,lid:.13,pole:107,ask:0,hat:[0,0],ring:0,wind:0},
  /* the receiver hops on its hook while the sign is up */
  work:(p,w=raise(k,p))=>({ask:1,prop:lift(w,UP,[67,-104,2],[65,-127,-2]),rb:1,L:lift(w,[-46,-64],[-45,-62],[-54,-68]),la:65,lean:-2*w,head:2*w,hat:k.keys(p,[.2,[0,0]],[.34,[-7,14]],[.46,[-7,14]],[.6,[0,0]]),ring:k.keys(p,[.2,0],[.36,60],[.44,60],[.62,0]),wind:p>.42?0:k.keys(p,[.17,0],[.42,180]),blink:[.35,.71,.92]}),
  walk:p=>({lean:5,look:[3,0],head:-2,L:p===undefined?[-58,-66]:[-51-7*k.wave(p,1,.25),-64-2*k.wave(p,2)],la:p===undefined?100:92+8*k.wave(p,1,.25),rb:.9}),
  hold:{rb:.9,blink:[.3,.82]},stand:{blink:[.24,.8]},
  take:{lean:-6,shift:-4,head:3,L:[-66,-99],lh:'grab',la:-176,lb:-1},
  rest:{lean:3,head:9,nod:5,lid:.82,L:[-41,-58],R:[50,-60],la:86,ra:90},
  stuck:{lean:9,shift:-15,head:11,nod:5,lid:.52,L:[-34,-58],la:88,prop:[66,-86,2],pole:44,ra:4,rb:1,wind:70,blink:[.18,.66]},
  cheer:p=>({prop:[66,-134+3*k.wave(p,1),2+4*k.wave(p,1,.2)],L:[-77,-112+3*k.wave(p,1,.1)],la:-120,lh:'open',lb:-1,rb:1,lean:-2,head:-3,lid:.05,hat:[-6+3*k.wave(p,1,.1),10],wind:p===undefined?0:360*p})};
 const m=k.play(pose,tab),holes=[...Array(S?5:7)].map((_,i)=>{const q=(-200+m.ring+i*(S?55:38))*Math.PI/180;return [10.5*Math.cos(q),-83+10.5*Math.sin(q)]});
 const gear=[-31,31].map(x=>k.wheel(x,13,{side:x<0?'lit':'dark',spokes:2,turn:k.spin(m.run,13,2)})).join('');
 const body=k.part('M-20-124H20V-46H-20z',9)+C(0,-83,19,line)+k.part(k.disc(0,-83,15.5),0,pale)+k.both(0,q=>holes.map(([x,y])=>C(x.toFixed(1),y.toFixed(1),S?3:2.4,q)).join(''),pale)+C(0,-83,5,c)
  +k.part(box(-29,-119,58,14,4),9,pale);
 /* the foot stays level on its wheels, only the column leans */
 const foot=k.part('M-25-58H25Q29-43 45-37Q49-35 49-30V-22H-49V-30Q-49-35-45-37Q-29-43-25-58z',[11,-58,-24],c)+k.part(box(-54,-27,108,10,3),11,pale);
 /* the receiver hangs from its hook on the shade side */
 const phone=k.rod('M26-160H45',5,'dark')+k.at(46,-164+m.hat[0],m.hat[1],k.part('M-5 0H5V26L10 38V43H-10V38L-5 26z',-99,c)+k.fine(k.cut('M-4 25H4',c,2.6)));
 const head=k.key(-30,-157,(m.run||0)/184*360+m.wind,1.12)+phone+k.part(box(-9,-130,18,14,1),2,pale)+k.part(k.disc(0,-157,33),10,c)+k.part(k.disc(0,-157,25.5),9,pale)
  +[-10.5,11.5].map(x=>k.eye(x,-163,9.5,{pie:1,iris:0,pupil:.62,look:m.look,lid:m.lid,lidCol:tint})).join('')
  +C(1,-142,10.4,line)+C(1,-142,7.6,tint)+C(1,-142,4,line);
 return k.figure(m,tab,{under:m.body(m.nodAt(0,-124,head)+body)+k.at(m.shift,0,0,gear+foot),body:'',prop:(x,y,a)=>sign(k,x,y,a,m.pole,m.ask)})};

CREW.manage=[{name:'Exchange',say:'A whole switchboard on two wheels',draw:exchange,rig:1},{name:'Patch',say:'Easy smile, walks and talks',draw:patch,rig:1,walks:['big',31],antic:'Finds the answer, then forgets it',loop:{antic:6000}},{name:'Dial',say:'A desk phone that got up and left',draw:dial,rig:1,walks:['boot',29]},{name:'Candle',say:'The first phone, still taking calls',draw:candle,rig:1}];
})();

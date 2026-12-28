/* PRODUCT OWNERS: the hotel's front of house. Pillbox hat with chin strap, bow tie, brass buttons, round "?" paddle, wine. */
(()=>{
/* the paddle: grip at 0,0, disc up. Always all lit. face 1 = the question, 0 = its plain back with a bell; in between it turns on its pole. What is on it stays upright */
const paddle=(k,x,y,a,face,h=66)=>{const f=Math.cos(Math.PI*(1-face)),w=Math.max(.1,Math.abs(f)),r=27,v=k.lv,R=[27,33,37][v];
 if(v&&Math.abs(a)>120)h-=[0,14,24][v]; /* head down it stays above the line */
 /* by level: plain, framed, a rosette with ribbons */
 const petals=(e,f)=>[...Array(12)].map((_,i)=>C(((R-1)*Math.cos(i*Math.PI/6)).toFixed(2),((R-1)*Math.sin(i*Math.PI/6)).toFixed(2),e,f)).join('');
 const frame=!v?'':(v>1?petals(14,k.line)+petals(9.5,k.tint):'')+k.lit(k.disc(0,0,R),v>1?k.pale:k.tint),tails=v<2?'':k.lit('M-16 26L-26 66-14 60-6 68-2 30z',k.c)+k.lit('M16 26L26 66 14 60 6 68 2 30z',k.c);
 const front=frame+k.lit(k.disc(0,0,r),k.c)+C(0,0,r-4.5,k.paper)+QM(0,-3.6,k.S?1.34:1.18,k.line);
 const back=frame+k.lit(k.disc(0,0,r),k.c)+P('M-13 6A13 13 0 0 1 13 6z',k.pale)+B(-16,8.5,32,4.5,k.pale,1)+B(-2.5,-13,5,5,k.pale,1);
 return k.at(x,y,a,k.rod(`M0 13V${-h+r}`,5.5,'lit')+k.at(0,-h-(v?5:0),-a,tails+`<g transform="scale(${w.toFixed(3)} 1)">${f>0?front:back}</g>`))};
/* pillbox hat: x,y = middle of its lower edge, w = half width */
const pillbox=(k,x,y,w,h,e,a=0)=>k.at(x,y,a,k.part(`M${-w} 0L${-w-3} ${-h+3}Q${-w-3} ${-h} ${-w} ${-h}H${w}Q${w+3} ${-h} ${w+3} ${-h+3}L${w} 0z`,[e,-h,0])+k.clip(`M${-w-4} ${-8.5}H${w+4}V1H${-w-4}z`,k.part(`M${-w} 0V-7H${w}V0z`,e,k.tint))+k.cut(`M${-w-1}-8.5H${w+1}`,k.line,2.6));
const bow=(k,x,y,z=1)=>k.at(x,y,0,k.scale(z,k.lit('M0-3L-18-10V10L0 3L18 10V-10z',k.paper)+k.lit(k.box(-5,-5.5,10,11,2),k.tint)));
const buttons=(k,xs,ys)=>xs.map(x=>ys.map(y=>C(x,y,k.S?4.4:3.9,k.line)+C(x,y,k.S?3.3:2.7,k.pale)).join('')).join('');
/* hold it up; once in a while a slow raise with a small bow, then a long quiet part */
const raise=(k,p,a,b)=>k.keys(p,[.06,a],[.2,b],[.32,b],[.47,a]);

/* 0: a luggage trolley: hoop, trunk, and a desk bell for a head */
const lobby=(pose,t)=>{const k=kit(t,'owner'),{c,pale,tint,box,line}=k,E=[11,-92,-36];
 const tab={hip:[0,-36],left:[-42,-84],right:[42,-84],arm:{l:[27,26],q:10},board:[80,-98],stow:[-34,-88,-30],
  base:{L:[-60,-46],la:80,R:[60,-46],ra:80,rb:-1,lid:.3,hat:0,ask:0,grin:2.4},
  work:p=>({prop:raise(k,p,[70,-114,3],[70,-130,0]),ask:1,rb:.9,lean:raise(k,p,0,3),head:raise(k,p,0,3),nod:raise(k,p,0,3),L:raise(k,p,[-60,-48],[-26,-62]),la:raise(k,p,80,10),lb:raise(k,p,1,.9),blink:[.1,.56,.84]}),
  walk:p=>({lean:4,look:[3,0],L:p===undefined?[-68,-52]:[-64-6*k.wave(p,1,.25),-51-1.5*k.wave(p,2)],la:95,rb:.85}),
  hold:{rb:.85,blink:[.24,.8]},stand:{blink:[.26,.74]},
  take:{lean:-6,shift:5,L:[-66,-103],lh:'grab',la:-176,lb:-1,R:[54,-46]},
  rest:{nod:7,head:4,lid:.8,L:[-54,-42],R:[54,-40],la:86,ra:90},
  stuck:{lean:8,head:7,nod:4,lid:.5,L:[-42,-38],la:88,prop:[76,-97,178],ra:0,blink:[.2,.68]},
  cheer:p=>({prop:[62,-130+3*k.wave(p,1),4+5*k.wave(p,1,.2)],L:[-70,-122+3*k.wave(p,1,.1)],lh:'open',la:-110,lb:-1,rb:1,lean:-2,head:-3,lid:.1})};
 const m=k.play(pose,tab),look={look:m.look,lid:m.lid};
 const cart=k.at(m.shift,0,0,k.rod('M0-206H-22Q-58-206-58-170V-34',5.5,'lit')+k.rod('M0-206H22Q58-206 58-170V-34',5.5,'dark')+k.lit(k.disc(0,-208,6),c)
  +k.wheel(-42,15,{side:'lit',turn:k.spin(m.run,15)})+k.wheel(42,15,{side:'dark',turn:k.spin(m.run,15)})+k.part(box(-67,-37,134,14,3),8,pale));
 const trunk=k.part(box(-43,-92,86,52,4),E)+k.part(box(-31,-92,11,52,1),99,tint)+k.dark(box(22,-92,11,52,1),k.c)+buttons(k,[-8,8],[-66,-51]);
 const head=k.part('M-37-104V-112A37 40 0 0 1 37-112V-104z',9,pale)+k.part(box(-43,-106,86,10,3),9,pale)
  +k.both(9,x=>k.cut('M-24-146Q-34-128-32-107M24-146Q34-128 32-107',x,2.8),k.rim)+k.plate(box(-25,-134,50,22,5))+k.slot(-11,-123,16,13,look)+k.slot(12,-123,16,13,look)
  +pillbox(k,0,-147,24,20,7,m.hat-5);
 return k.figure(m,tab,{under:cart,body:trunk+m.nodAt(0,-96,head+bow(k,0,-88)),prop:(x,y,a)=>paddle(k,x,y,a,m.ask)})};

/* 1: the bellhop: tall, slim, short jacket, hat at an angle */
const page=(pose,t)=>{const k=kit(t,'owner'),{c,pale,tint,box,line}=k,E=[8,-134,-72];
 const tab={hip:[0,-62],left:[-34,-122],right:[34,-122],arm:{l:[27,26],q:9.5},legs:{half:16,reach:30,l:[28,27],q:11,boot:'slim'},stow:[-28,-96,-33],
  base:{L:[-45,-74],la:80,R:[45,-73],ra:80,rb:-1,lid:.24,hat:0,ask:0,grin:2.4,slip:0,hy:0},
  work:p=>({prop:raise(k,p,[65,-138,3],[65,-153,0]),ask:1,rb:.85,lean:raise(k,p,0,5),head:raise(k,p,0,3),nod:raise(k,p,0,2),L:raise(k,p,[-46,-75],[-10,-88]),la:raise(k,p,80,5),blink:[.12,.62,.9]}),
  walk:p=>({lean:5+.5*k.wave(p,2,.1),shift:-8,look:[3,0],head:-2,L:p===undefined?[-60,-78]:[-48+14*k.wave(p,1,.25),-76-3*k.wave(p,2,.25)],la:p===undefined?80:84-18*k.wave(p,1,.25),rb:.85}),
  hold:{rb:.85,blink:[.34,.88]},stand:{blink:[.2,.66]},
  take:{lean:-6,shift:6,head:2,L:[-66,-103],lh:'grab',la:-176,lb:-1,R:[40,-74]},
  rest:{grin:.4,bob:3,lean:3,head:10,nod:6,lid:.85,L:[-40,-70],R:[46,-68],la:86,ra:90,hat:4},
  stuck:{grin:-.4,bob:4,lean:10,head:9,nod:4,lid:.5,L:[-22,-68],la:88,prop:[74,-97,178],ra:0,hat:5,blink:[.16,.7]},
  /* twirls the paddle like a baton; on the second turn it knocks the hat off, straight up. Only the plain back shows: a "?" would look like a question for you. slip = how far up the pole the hand sits, hy = height of the hat */
  antic:p=>{const K=(...q)=>k.keys(p,...q);return {prop:[...K([.08,[65,-138]],[.17,[72,-146]],[.24,[72,-146]],[.32,[56,-146]],[.46,[56,-146]],[.6,[65,-138]]),K([.09,3],[.16,22],[.22,-60,'in'],[.42,-660,'lin'],[.5,-717,'out'],[.5,3])],ra:3,rb:.85,ask:0,slip:K([.09,0],[.2,30],[.46,30],[.6,0]),
   hy:K([.33,0],[.43,-54,'out'],[.54,0,'in'],[.58,-10,'out'],[.62,0,'in']),hat:K([.33,0],[.54,-346,'lin'],[.54,14],[.76,14],[.8,0,'in']),nod:K([.53,0],[.555,5,'out'],[.64,0]),
   look:K([.1,[2,0]],[.16,[3,1]],[.32,[3,1]],[.36,[1,-4]],[.54,[1,-4]],[.6,[0,0]],[.82,[0,0]],[.88,[2,0]]),lid:K([.32,.24],[.35,0],[.58,0],[.64,.5],[.8,.5],[.86,.24]),head:K([.6,0],[.66,-4],[.76,-4],[.84,0]),
   L:K([.62,[-46,-75]],[.7,[-66,-122]],[.75,[-58,-160]],[.79,[-37,-166],'in'],[.82,[-37,-166]],[.86,[-64,-122]],[.91,[-46,-75]]),la:K([.62,80],[.76,280],[.82,280],[.91,80]),lb:K([.62,1],[.7,-1],[.84,-1],[.91,1])}},
  cheer:p=>({prop:[60,-168+3*k.wave(p,1),3+5*k.wave(p,1,.2)],L:[-60,-164+3*k.wave(p,1,.1)],lh:'open',la:-105,lb:-1,lean:-2,head:-3,rb:1,lid:.06,bob:-1})};
 const m=k.play(pose,tab),look={look:m.look,iris:0,pupil:.52,lid:m.lid};
 const jacket=k.part('M-20-65H20L18-56H-18z',4,pale)+k.part('M-28-134H28Q35-134 34-126L27-80 0-68-27-80-34-126Q-35-134-28-134z',E)
  +k.lit('M-15-134H15L11-82 0-77-11-82z',tint)+buttons(k,[-6,6],[-109,-97,-85]);
 const head=k.part(box(-25,-178,50,42,8),7,pale)+k.cut('M-22-172L-20-149Q-19-141-11-141H11Q19-141 20-149L22-172',c,3.4)+k.eye(-9.500,-162,7,look)+k.eye(10.500,-162,7,look)+k.both(7,x=>k.smile(1,-150,12,x,m.grin),pale)
  ;
 return k.figure(m,tab,{under:k.legs(-60,m,tab.legs),body:jacket+m.nodAt(0,-138,head+pillbox(k,-2,-175+m.hy,25,24,6,m.hat-7))+bow(k,0,-127,.9),prop:(x,y,a)=>{const s=k.turn([0,m.slip],a,[0,0]);return paddle(k,x+s[0],y+s[1],a,m.ask)}})};

/* 2: the desk bell itself, on two short legs */
const chime=(pose,t)=>{const k=kit(t,'owner'),{c,pale,tint,box,line}=k,E=[13,-146,-50];
 const tab={hip:[0,-44],left:[-48,-92],right:[48,-92],arm:{l:[25,24],q:11},armL:{z:1.1},armR:{z:1.05},legs:{half:26,reach:26,l:[17,16],q:12,boot:'big'},board:[80,-96],stow:[-30,-94,-30],
  base:{L:[-68,-58],la:78,R:[68,-58],ra:80,rb:-1,lid:.15,hat:0,ask:0,grin:2.4},
  work:p=>({prop:raise(k,p,[70,-120,3],[71,-134,0]),ask:1,rb:.85,lean:raise(k,p,0,5),hat:raise(k,p,0,3),L:raise(k,p,[-68,-59],[-36,-62]),la:raise(k,p,78,10),blink:[.03,.52,.76]}),
  walk:p=>({lean:4+.5*k.wave(p,2,.1),shift:-6,look:[4,0],L:p===undefined?[-76,-64]:[-68+8*k.wave(p,1,.25),-61-2*k.wave(p,2,.25)],la:88,rb:.85}),
  hold:{rb:.85,blink:[.4,.92]},stand:{blink:[.3,.82]},
  take:{lean:-6,shift:6,L:[-70,-103],lh:'grab',la:-176,lb:-1,R:[62,-56]},
  rest:{grin:.4,bob:4,lean:2,hat:4,lid:.85,L:[-60,-51],R:[64,-51],la:86,ra:90},
  stuck:{grin:-.4,bob:4,lean:9,hat:5,lid:.5,L:[-50,-50],la:88,prop:[82,-97,178],ra:0,blink:[.24,.74]},
  cheer:p=>({prop:[70,-137+3*k.wave(p,1),4+5*k.wave(p,1,.2)],L:[-78,-132+3*k.wave(p,1,.1)],lh:'open',la:-110,lb:-1,rb:1,lean:-2,hat:-3,lid:.05,bob:-1})};
 const m=k.play(pose,tab),look={look:m.look,lid:m.lid};
 const bell=k.part('M-50-50V-94A50 54 0 0 1 50-94V-50z',E)+k.part(box(-58,-52,116,13,4),10,pale)
  +k.cut('M-24-143C-43-112-37-87 0-87S43-112 24-143',pale,3)+k.eye(-15,-115,12,look)+k.eye(15,-115,12,look)+k.smile(1,-97,14,pale,m.grin)+bow(k,0,-76,.95)+buttons(k,[-8,8],[-59]);
 return k.figure(m,tab,{under:k.legs(-42,m,tab.legs),body:bell+pillbox(k,0,-142,25,23,8,m.hat-4),prop:(x,y,a)=>paddle(k,x,y,a,m.ask)})};

/* 3, the rare one: the first of them, a tin barrel on two pram wheels, wound up by the key in the back of its head */
const porter=(pose,t)=>{const k=kit(t,'owner'),{c,pale,tint,box,line}=k,E=[11,-112,-38];
 const tab={hip:[0,-40],left:[-36,-96],right:[36,-96],arm:{l:[25,24],q:10},armL:{z:1.05},armR:{z:1.05},board:[80,-98],stow:[20,-126,20],
  base:{L:[-60,-59],la:78,R:[60,-58],ra:80,rb:-1,lid:.12,hat:0,ask:0,grin:2.6,wind:0},
  work:p=>({prop:raise(k,p,[68,-118,3],[68,-136,0]),ask:1,rb:.85,wind:k.keys(p,[.05,0],[.34,180,'soft'],[.34,0]),lean:raise(k,p,0,5),head:raise(k,p,0,4),nod:raise(k,p,0,2),L:raise(k,p,[-60,-60],[-26,-66]),la:raise(k,p,78,8),lb:raise(k,p,1,.9),blink:[.6,.88]}),
  walk:p=>({lean:5,shift:-4,look:[3,0],head:-1,L:p===undefined?[-66,-64]:[-60-7*k.wave(p,1,.25),-61-1.5*k.wave(p,2)],la:92,rb:.85}),
  hold:{rb:.85,blink:[.28,.84]},stand:{blink:[.32,.7]},
  take:{lean:-6,shift:4,L:[-68,-100],lh:'grab',la:-178,lb:-1,R:[54,-58]},
  rest:{grin:.6,nod:5,head:7,lid:.8,L:[-54,-54],R:[54,-53],la:86,ra:90},
  stuck:{grin:-.4,wind:62,lean:10,head:10,nod:5,lid:.5,hat:4,L:[-40,-52],la:88,prop:[78,-97,178],ra:0,blink:[.2,.72]},
  cheer:p=>({prop:[62,-132+3*k.wave(p,1),4+5*k.wave(p,1,.2)],L:[-76,-108+4*k.wave(p,1,.1)],lh:'open',la:-150,lb:-1,rb:1,lean:-2,head:-3,hat:-4,lid:.02,wind:p===undefined?0:360*p})};
 const m=k.play(pose,tab),look={look:m.look,pie:1,iris:0,pupil:.62,lid:m.lid,lidCol:m.lid>.2?tint:undefined},sp=k.spin(m.run,27,4);
 const barrel='M-29-112H29A66 66 0 0 1 29-38H-29A66 66 0 0 1-29-112z',hoop=k.clip(barrel,k.part(box(-60,-55,120,8,0),11,pale));
 const body=k.part(barrel,E)+hoop+k.rivets(11,[-28,-51],[-9,-51],[28,-51])+k.lit(k.disc(-2,-73,12),tint)+P('M-9-71A7 7 0 0 1 5-71z',line)+B(-11,-69.500,18,3,line,1);
 const head=k.key(-22,-139,(m.run||0)/184*360+m.wind)+k.part(k.disc(0,-137,26),7,pale)
  +k.eye(-10,-138,10,look)+k.eye(12,-138,10,look)+k.both(7,x=>k.smile(1,-121,15,x,m.grin),pale)+pillbox(k,0,-154,23,22,8,m.hat-6);
 return k.figure(m,tab,{under:k.at(m.shift,0,0,k.wheel(30,27,{side:'dark',spokes:4,turn:sp})+k.wheel(-30,27,{side:'lit',spokes:4,turn:sp})),body:body+m.nodAt(0,-114,head)+bow(k,0,-107,.95),prop:(x,y,a)=>paddle(k,x,y,a,m.ask)})};

CREW.owner=[{name:'Lobby',say:'A luggage trolley with a bell on top',draw:lobby,rig:1},{name:'Page',say:'The bellhop, hat at an angle',draw:page,rig:1,walks:['slim',30],loop:{antic:5500},antic:'Twirls the paddle, loses the hat'},{name:'Chime',say:'A desk bell on two short legs',draw:chime,rig:1,walks:['big',26]},{name:'Porter',say:'The first bellhop, wound up by key',draw:porter,rig:1}];
})();

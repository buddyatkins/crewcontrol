/* RELEASE: captain's cap, flag, teal. All eight poses. */
(()=>{
/* The flag is carried in the LEFT hand and always drawn behind the body. Its own numbers, resting value in `base`:
   fh 1 = in the hand and flying, 0 = rolled and strapped to the back; fa = angle in the hand; fs = how far the pole has slid down through the fist;
   fw = width of the cloth, fb = its tail down (+) or up (-), fd 1 = hanging limp */
const REST={fh:0,fa:0,fs:0,fw:1,fb:0,fd:0},HELD={fh:1};
const ramp=(v,a,b)=>{v=Math.max(0,Math.min(1,(v-a)/(b-a)));return v*v*(3-2*v)},mix=(a,b,v)=>a+(b-a)*v;
/* grip at 0,0. f 0..1 = from rolled to flying */
/* by level: a flag, a bigger one, a giant one with stripes; the pole grows with it, so that it flies above the cap */
const flag=(k,x,y,a,h,f,m)=>{const v=k.lv,G=[1,1.5,2.05][v];h+=[0,22,46][v]*f;const T=-h+4,big=s=>v?k.at(3,T,0,k.scale(G,k.at(-3,-T,0,s))):s,q=(X,Y,x,y)=>[3+mix(X*m.fw,x,m.fd)*f,T+mix(Y,y,m.fd)],b=m.fb;
 const cloth=f<.03?'':big(k.dark(k.poly([q(25,8+5*b,10,24),q(48,2+15*b,21,44),q(40,19+14*b,15,52),q(48,36+15*b,19,70),q(25,38+5*b,9,54)])+'z',k.c)
   +k.lit(k.poly([q(0,0,0,0),q(27,6+6*b,14,20),q(27,42+6*b,12,58),q(0,36,0,38)])+'z',k.c)+k.at(...q(13,21+3*b,7,30),0,`<g transform="scale(${+Math.max(.05,f*mix(m.fw,.55,m.fd)).toFixed(3)} 1)">${k.lit(k.disc(0,0,6.5),k.paper)}</g>`)+(v>1?k.cut(k.poly([q(1,5,1,5),q(26,11,14,24)])+k.poly([q(1,31,1,33),q(26,37,12,53)]),k.paper,2.6):''));
 const u=(1-f)*[1,1.25,1.6][v],roll=f>.97?'':k.part(k.poly([[-4*u,-h+8],[4*u,-h+8],[11*u,-h+20],[6*u,-h+66],[-6*u,-h+66],[-11*u,-h+20]])+'z',3*u,k.c)+(f>.5?'':k.cut(`M${-10*u}${-h+30}L${9*u} ${-h+22}M${-8*u}${-h+50}L${7*u} ${-h+42}`,k.pale,3.4)),pole=k.rod(`M0 24V${-h}`,5,'lit');
 return k.at(x,y,a,k.at(0,m.fs,0,(f>.5?cloth+roll+pole:pole+cloth+roll)+k.lit(k.disc(0,-h-2,5),k.pale)))};
/* where the flag is now: on its way it follows the hand, and lets go halfway */
const colours=(k,m,tab,h)=>{const e=ramp(m.fh,.3,.8),s=m.J(tab.stow),r=k.turn([5,0],m.la,[0,0]),A=tab.stow[2]+m.lean,g=26*ramp(m.fh,0,.6);
 const y=mix(s[1],m.L[1]+r[1],e),a=mix(A,m.fa,e),fs=Math.min(m.fs,(-6-y)/Math.cos(a*Math.PI/180)-24); /* the pole never goes through the line */
 return flag(k,mix(s[0],m.L[0]+r[0],e),y,a,h,ramp(m.fh,.4,1),{...m,fs,fw:m.fw*(tab.cloth||1)})+(m.fh>.6?'':m.body(k.at(g,g*.6,0,k.holster(...tab.holster))))};
/* the strap is drawn by colours, not by figure */
const tab2=tab=>({...tab,holster:null});
/* one slow wave: a little to the right, wide to the left, back over, settle; then a long pause. a = resting angle, w = size */
const sweep=(k,p,a,w=1)=>({fh:1,fa:k.keys(p,[.04,a],[.1,a+6*w],[.2,a-19*w],[.31,a+10*w],[.39,a-4*w],[.46,a]),fw:k.keys(p,[.04,1],[.1,1.08],[.16,1.1],[.25,.74],[.35,1.07],[.46,1]),
 fb:k.keys(p,[.04,0],[.1,-.35],[.17,.5],[.26,-.7],[.36,.45],[.46,0]),fs:k.keys(p,[.04,0],[.14,14],[.35,14],[.46,0])});
/* a value that goes to b for the time of the wave */
const during=(k,p,a,b)=>k.keys(p,[.03,a],[.15,b],[.34,b],[.47,a]);
/* the cap: x,y = middle of the band's lower edge, w = half width of the band */
const cap=(k,x,y,w,h,o={})=>{const f=o.flare||10,top=o.top||k.pale,band=o.band||k.c,e=o.e??9;
 return k.at(x,y,o.a||0,k.part(`M${-w}-10L${-w-f} ${-h+15}C${-w-f} ${-h+4} ${-w*.7} ${-h-2} 0 ${-h-2}S${w+f} ${-h+4} ${w+f} ${-h+15}L${w}-10z`,e,top)
  +k.part(k.box(-w,-13,2*w,13,2),9,band)+k.dark(`M${-w*.35} 0H${w+3}L${w+16} 7Q${w+16} 10 ${w+12} 10H${-w*.2}z`)
  +k.lit(k.disc(2,-17,7),k.tint)+C(2,-17,2.6,k.line))};

/* 0: a forklift, crate on the forks. The mast ends below the clipboard */
const hoist=(pose,t)=>{const k=kit(t,'release'),{c,pale,tint,box,line}=k,E=[8,-84,-20],H=138;
 const tab={hip:[0,-24],left:[-30,-97],right:[35,-94],arm:{l:[23,22],q:10},armR:{l:[19,18]},board:[80,-105],stow:[-47,-74,-12],holster:[-52,-97,-12,{h:12,to:[12,20]}],
  base:{...REST,cx:0,cy:0,cr:0,fk:0,L:[-52,-62],la:85,R:[52,-66],ra:80,rb:-1,lid:.3},
  work:p=>({...sweep(k,p,0),L:during(k,p,[-63,-112],[-64,-119]),la:180,lb:-1,R:[56.5,-72],ra:84,rb:-.9,look:k.keys(p,[.05,[3,0]],[.13,[-2,0]],[.36,[-2,0]],[.46,[3,0]]),lean:k.keys(p,[.04,0],[.1,1],[.2,-2.5],[.31,1.5],[.46,0]),head:k.keys(p,[.04,0],[.2,3],[.31,-2],[.46,0]),blink:[.56,.85]}),
  walk:p=>({lean:4,look:[4,0],L:p===undefined?[-66,-68]:[-61-6*k.wave(p,1,.25),-66-1.5*k.wave(p,2)],la:100,rb:.8,bob:.6*k.wave(p,4)}),
  hold:{rb:.8,blink:[.3,.86]},stand:{blink:[.24,.72]},
  take:{lean:-5,shift:6,L:[-66,-103],lh:'grab',la:-176,lb:-1,R:[46,-66]},
  rest:{head:7,nod:9,lid:.8,L:[-50,-58],R:[50,-62],la:88,ra:90},
  stuck:{...HELD,lean:-6,head:-6,nod:5,lid:.45,look:[-1,2],L:[-66,-92],la:180,lb:-1,fa:-3,fs:62,fd:1,R:[42,-62],ra:88,blink:[.17,.64]},
  cheer:p=>({...HELD,L:[-60,-134+3*k.wave(p,1)],la:-168,lb:1,fa:-7+6*k.wave(p,1,.2),fs:22,fb:.4*k.wave(p,1,.45),R:[62,-122+3*k.wave(p,1,.1)],rh:'open',ra:-65,rb:1,lean:-2,head:-4,lid:.1}),
  /* the forks toss the crate, it lands on the cap; a look; a nod drops it back. cx cy cr = the crate, fk = the forks */
  antic:p=>({...tab.work(0),blink:[.57],fk:k.keys(p,[.08,0],[.16,4],[.2,-34,'in'],[.24,-28,'out'],[.45,-28],[.6,0],[.825,0],[.845,5,'out'],[.88,0]),
   cx:k.keys(p,[.2,0],[.42,-74.5,'lin'],[.67,-74.5],[.73,-52,'in'],[.825,0,'lin']),cy:k.keys(p,[.08,0],[.16,4],[.2,-34,'in'],[.32,-206,'out'],[.42,-167,'in'],[.45,-161,'out'],[.5,-167],[.67,-167],[.73,-160,'in'],[.825,0,'in'],[.845,5,'out'],[.88,0]),cr:k.keys(p,[.2,0],[.42,-360,'lin'],[.67,-360],[.73,-338,'in'],[.825,0,'lin']),
   nod:k.keys(p,[.42,0],[.45,6,'out'],[.5,0]),head:k.keys(p,[.62,0],[.66,-4],[.73,15,'in'],[.8,15],[.88,0]),lean:k.keys(p,[.08,0],[.16,2],[.2,-3,'in'],[.3,0]),fa:k.keys(p,[.1,0],[.25,-9],[.8,-9],[.9,0]),
   look:k.keys(p,[.08,[3,0]],[.14,[4,1]],[.26,[3,-2]],[.4,[1,-2]],[.5,[0,-2]],[.56,[0,0]],[.68,[0,0]],[.74,[4,1]],[.9,[3,0]]),lid:k.keys(p,[.18,.3],[.26,.02],[.46,.02],[.54,.5],[.76,.5],[.9,.3])})};
 const m=k.play(pose,tab),lk={look:m.look,lid:m.lid};
 const mast=k.rod('M34-40H56',5,'dark')+k.part(box(52,-70,9,56,1),-99,pale)+k.at(0,m.fk,0,k.part('M52-20H94V-13H52z',99,pale)),
  crate=k.at(78.5+m.cx,-36.5+m.cy,m.cr,k.part(box(-12.5,-12.5,25,25,2),99,tint)+k.cut('M-7.500-7.500L7.500 7.500M7.500-7.500L-7.500 7.500',line,3.4));
 const chassis=k.part('M-62-72Q-62-84-50-84H40V-20H-56Q-62-20-62-26z',E)+k.hazard(-48,-66,78,13);
 const cab=k.part(box(-28,-148,64,68,3),12,pale)+k.plate(box(-21,-136,50,30,3))+k.slot(-7,-122,17,16,lk)+k.slot(16,-122,17,16,lk)+k.both(12,x=>k.cut('M-12-95H22',x),k.rim);
 const hat=cap(k,4,-146,31,42,{top:c,band:pale,e:[9,-38,-10],flare:9});
 return k.figure(m,tab2(tab),{under:m.body(mast+chassis)+k.at(m.shift,0,0,k.wheel(-36,22,{side:'lit',turn:k.spin(m.run,22)})+k.wheel(20,18,{side:'dark',turn:k.spin(m.run,18)})),
  body:cab+m.nodAt(4,-146,hat)+crate,prop:()=>colours(k,m,tab,H)})};

/* 1: the captain, coat, brass and moustache */
const skipper=(pose,t)=>{const k=kit(t,'release'),{c,pale,tint,paper,box,line}=k,E=[13,-134,-46],H=160;
 const tab={hip:[0,-52],left:[-45,-116],right:[44,-116],arm:{q:12},armL:{l:[25,24],q:13,z:1.15},armR:{l:[24,23],z:1.05},cloth:.9,legs:{half:22,reach:31,l:[23,22],q:12,boot:'big'},stow:[-13,-57,-24],holster:[-52,-144,-24,{h:22,to:[20,24]}],
  base:{...REST,hk:0,L:[-55,-70],la:78,R:[55,-70],ra:78,rb:-1,lid:.22},
  work:p=>({...sweep(k,p,-6,.95),L:during(k,p,[-64,-90],[-66,-98]),la:180,lb:.9,R:k.keys(p,[.04,[63,-128]],[.2,[66,-120]],[.36,[66,-120]],[.47,[63,-128]]),rh:'point',ra:k.keys(p,[.04,-12],[.2,0],[.36,0],[.47,-12]),rb:1,look:k.keys(p,[.05,[2,1]],[.13,[-3,0]],[.36,[-3,0]],[.46,[2,1]]),lean:k.keys(p,[.04,0],[.1,1.5],[.2,-3.5],[.31,2],[.46,0]),head:k.keys(p,[.04,0],[.1,-1],[.2,2],[.31,-1],[.46,0]),blink:[.52,.78]}),
  walk:p=>({lean:6+.5*k.wave(p,2,.1),look:[3,1],head:-2-.6*k.wave(p,2,.1),L:p===undefined?[-66,-68]:[-54+13*k.wave(p,1,.25),-69-2.5*k.wave(p,2,.25)],la:p===undefined?120:88-20*k.wave(p,1,.25),rb:.85}),
  hold:{rb:.85,blink:[.36,.9]},stand:{blink:[.3,.66]},
  take:{lean:-5,shift:9,head:2,L:[-66,-103],lh:'grab',la:-176,lb:-1,R:[54,-72]},
  rest:{bob:3,lean:3,head:8,nod:5,lid:.82,L:[-50,-66],R:[58,-66],la:86,ra:88},
  stuck:{...HELD,bob:4,lean:-8,head:-6,nod:3,lid:.5,look:[-1,2],L:[-70,-92],la:180,lb:.9,fa:-3,fs:62,fd:1,R:[45,-68],ra:92,blink:[.2,.7]},
  cheer:p=>({...HELD,L:[-70,-152+3*k.wave(p,1)],la:-160,lb:1,fa:-9+6*k.wave(p,1,.2),fs:46,fb:.4*k.wave(p,1,.45),R:[70,-156+3*k.wave(p,1,.1)],ra:-68,rb:1,rh:'open',lean:-1,head:-3,lid:.05,bob:-1}),
  /* the flag takes the cap along, the salute finds no brim, the flag brings it back. hk 1 = the cap hangs on the pole */
  antic:p=>({...tab.work(0),blink:[.56,.835],hk:k.keys(p,[.25,0],[.27,1],[.795,1],[.815,0]),fa:k.keys(p,[.08,-6],[.13,-13],[.235,35.4],[.27,35.4],[.4,-3,'out'],[.45,2],[.66,2],[.785,35.4],[.82,35.4],[.9,-6]),
   fs:k.keys(p,[.08,0],[.235,39],[.27,39],[.4,30],[.66,30],[.785,39],[.82,39],[.9,0]),L:k.keys(p,[.08,[-64,-90]],[.235,[-66,-98]],[.82,[-66,-98]],[.9,[-64,-90]]),fw:k.keys(p,[.08,1],[.18,.8],[.33,1.08],[.45,1]),fb:k.keys(p,[.08,0],[.2,.4],[.33,-.5],[.45,0],[.66,0],[.74,.4],[.9,0]),
   R:k.keys(p,[.36,[63,-128]],[.41,[74,-126]],[.47,[45,-160]],[.55,[45,-160]],[.585,[35,-181]],[.62,[42,-172]],[.655,[35,-181]],[.7,[42,-168]],[.8,[63,-128]]),ra:k.keys(p,[.36,-12],[.41,-60],[.47,-150],[.7,-150],[.8,-12]),rh:p>.42&&p<.75?'flat':'point',
   look:k.keys(p,[.36,[2,1]],[.44,[2,0]],[.55,[2,0]],[.6,[-3,-4]],[.76,[-3,-4]],[.82,[0,-3]],[.88,[2,1]]),lid:k.keys(p,[.4,.22],[.46,.42],[.55,.42],[.6,0],[.76,0],[.84,.22]),lean:k.keys(p,[.08,0],[.2,2],[.3,-2],[.42,-3],[.55,-3],[.66,0]),head:k.keys(p,[.4,0],[.46,-5],[.55,-5],[.6,-8],[.76,-8],[.84,0]),nod:k.keys(p,[.8,0],[.83,4,'out'],[.88,0])})};
 const m=k.play(pose,tab),look={look:m.look,iris:0,pupil:.5,lid:m.lid};
 const coat=k.part('M-34-134H34Q48-132 49-116L50-84 43-46H-43L-50-84-49-116Q-48-132-34-134z',E)
  +k.lit('M-19-134H19L0-100z',paper)+k.lit('M-5-131H5L3-122 6-110 0-103-6-110-3-122z',tint)
  +k.cut('M0-100V-47',line,3)+[-86,-70].map(y=>C(-13,y,3.6,paper)+C(-13,y,1.2,line)+C(22,y,3.6,paper)).join('')
  +k.fine(k.cut('M-38-62H-24',line));
 const head=k.part('M-25-178H25L22-134Q21-130 16-130H-16Q-21-130-22-134z',9,pale)+k.eye(-9.5,-154.5,7.2,look)+k.eye(12.5,-154.5,7.2,look)
  +k.at(0,5,0,k.lit('M2-146Q-8-152-15-143Q-20-138-26-141Q-22-130-10-132Q-2-133 2-138Q6-133 14-132Q26-130 30-141Q24-138 19-143Q12-152 2-146z',paper));
 /* where the cap is: on the head, or on the tip of the flagpole, seen from the leaning body */
 const g=k.turn([5,0],m.la,[0,0]),tp=k.turn([0,-(162-m.fs)],m.fa,[0,0]),on=k.turn([m.L[0]+g[0]+tp[0]-m.shift,m.L[1]+g[1]+tp[1]+26-m.bob],-m.lean,tab.hip),hd=k.turn([0,-172],m.head,[0,-134]);
 const hat=cap(k,mix(hd[0],on[0],m.hk),mix(hd[1]+m.nod,on[1],m.hk),28,32,{flare:8,a:mix(m.head,m.fa*.25-m.lean,m.hk)}),crown=k.lit(box(-6,-186,12,10,2),tint);
 return k.figure(m,tab2(tab),{under:k.legs(-54,m,tab.legs),body:coat+m.nodAt(0,-134,crown+head)+hat,prop:()=>colours(k,m,tab,H)})};

/* 2: a tugboat on three wheels */
const tug=(pose,t)=>{const k=kit(t,'release'),{c,pale,tint,paper,box,line}=k,E=[8,-78,-24],H=148;
 const tab={hip:[0,-28],left:[-26,-97],right:[28,-96],arm:{q:9},armL:{l:[25,23]},armR:{l:[24,22]},stow:[-58,-48,-6],holster:[-62,-90,-6,{h:12,to:[14,18]}],
  base:{...REST,rr:0,rx:-45,ry:-124,rs:.35,rw:0,fu:0,L:[-46,-60],la:85,R:[48,-62],ra:85,rb:-1,lid:.3},
  work:p=>({...sweep(k,p,0,1.05),L:during(k,p,[-67,-101],[-67,-110]),la:180,lb:-1,R:k.keys(p,[.05,[62,-122]],[.16,[66,-112]],[.3,[60,-126]],[.42,[62,-122]]),rh:'open',ra:k.keys(p,[.05,-50],[.16,-30],[.3,-62],[.42,-50]),rb:1,look:k.keys(p,[.06,[2,0]],[.14,[-3,0]],[.35,[-3,0]],[.45,[2,0]]),lean:k.keys(p,[.04,0],[.1,1],[.2,-3.5],[.31,2],[.46,0]),blink:[.6,.9]}),
  walk:p=>({lean:-3+.4*k.wave(p,2),look:[3,0],L:p===undefined?[-54,-64]:[-50-6*k.wave(p,1,.25),-64-1.5*k.wave(p,2)],la:92,rb:.9,bob:.6*k.wave(p,3)}),
  hold:{rb:.9,blink:[.25,.8]},stand:{blink:[.34,.88]},
  take:{lean:-5,shift:8,L:[-66,-103],lh:'grab',la:-176,lb:-1,R:[46,-62]},
  rest:{head:7,nod:8,lid:.82,L:[-42,-58],R:[44,-58],la:88,ra:90},
  stuck:{...HELD,lean:-9,head:-5,nod:5,lid:.48,look:[-1,2],L:[-69,-86],la:180,lb:-1,fa:-2,fs:56,fd:1,R:[40,-58],ra:92,blink:[.12,.58]},
  cheer:p=>({...HELD,L:[-58,-128+3*k.wave(p,1)],la:-168,lb:1,fa:-7+6*k.wave(p,1,.2),fs:16,fb:.4*k.wave(p,1,.45),R:[60,-130+3*k.wave(p,1,.1)],rh:'open',ra:-68,rb:1,lean:-5,head:-3,lid:.08}),
  /* holds its breath, blows a smoke ring, and the ring settles over the cap like a halo. rx ry rr = the ring, rs = how flat, rw = how thick; fu = the funnel */
  antic:p=>({...tab.work(0),blink:[.6],fu:k.keys(p,[.08,0],[.2,11],[.235,-9,'in'],[.29,0]),rx:k.keys(p,[.2,-45],[.3,-47],[.4,-24],[.5,1],[.88,1]),ry:k.keys(p,[.2,-120],[.3,-166,'out'],[.4,-206],[.5,-195],[.74,-195],[.88,-228,'in']),
   rr:k.keys(p,[.19,5],[.23,9],[.4,19],[.5,30],[.74,30],[.88,40]),rs:k.keys(p,[.24,.35],[.36,.95],[.4,.95],[.5,.34]),rw:k.keys(p,[.18,0],[.22,8],[.42,8],[.5,6.5],[.74,6.5],[.88,0]),
   lean:k.keys(p,[.08,0],[.2,4],[.235,-5,'in'],[.34,0]),nod:k.keys(p,[.08,0],[.2,6],[.235,-2,'in'],[.3,0]),head:k.keys(p,[.48,0],[.56,-6],[.72,-6],[.82,0]),lid:k.keys(p,[.08,.3],[.18,.85],[.22,.85],[.26,.02],[.5,.02],[.58,.3],[.64,.52],[.74,.52],[.82,.3]),
   look:k.keys(p,[.08,[2,0]],[.22,[2,0]],[.28,[-3,-3]],[.4,[-1,-4]],[.54,[1,-4]],[.62,[0,0]],[.76,[0,0]],[.8,[1,-3]],[.89,[2,0]]),fa:k.keys(p,[.1,0],[.22,-10],[.8,-10],[.9,0]),
   R:k.keys(p,[.08,[62,-122]],[.2,[52,-104]],[.235,[64,-116],'in'],[.5,[64,-116]],[.6,[58,-126]],[.76,[58,-126]],[.88,[62,-122]])})};
 const m=k.play(pose,tab),look={look:m.look,lid:m.lid,ring:1};
 const wheels=[-38,0,38].map(x=>k.wheel(x,16,{side:x>0?'dark':'lit',spokes:2,turn:k.spin(m.run,16,2)})).join('');
 const hp='M-68-78H36L74-92 58-36Q54-24 42-24H-50Q-60-24-62-34z';
 const hull=k.part(hp,E)+k.clip(k.litSide(E),k.clip(hp,B(-80,-70,170,9,pale)+k.cut('M-80-70H90M-80-61H90',line,2.6)))+k.cut('M18-65H62',pale,3)
  +[-44,-22].map(x=>C(x,-44,6.5,line)+C(x,-44,3,pale)).join('')+[24,44].map(x=>C(x,-44,5.5,pale)).join('');
 const funnel=k.at(0,m.fu,0,k.lit(box(-54,-122,18,46,1),c)+k.lit(box(-57,-130,24,12,2),pale));
 const oval=`M${(m.rx-m.rr).toFixed(2)} ${m.ry.toFixed(2)}a${m.rr.toFixed(2)} ${(m.rr*m.rs).toFixed(2)} 0 1 0 ${(2*m.rr).toFixed(2)} 0a${m.rr.toFixed(2)} ${(m.rr*m.rs).toFixed(2)} 0 1 0 ${(-2*m.rr).toFixed(2)} 0z`,ringOf=(col,w)=>P(oval,'none',`stroke="${col}" stroke-width="${w.toFixed(2)}"`);
 const ring=m.rw<.05?'':ringOf(line,m.rw+2*k.LW*Math.min(1,m.rw/4))+ringOf(paper,m.rw);
 const cabin=k.part(box(-26,-142,54,66,3),9,pale)+k.plate(box(-20,-132,42,25,3))+k.eye(-8,-119.5,7.5,look)+k.eye(12,-119.5,7.5,look)+k.both(9,x=>k.cut('M-10-97H14M-10-90H14',x),k.rim);
 return k.figure(m,tab2(tab),{under:k.at(m.shift,0,0,wheels),body:ring+funnel+cabin+m.nodAt(1,-140,cap(k,1,-140,29,38,{flare:8}))+hull,prop:()=>colours(k,m,tab,H)})};

/* 3, rare: the original, a wind-up tin steam engine with a cowcatcher; the rod between its wheels really goes round */
const engine=(pose,t)=>{const k=kit(t,'release'),{c,pale,tint,paper,box,line}=k,E=[42,-94,-44],H=140,W=17;
 const tab={hip:[-4,-36],left:[-42,-89],right:[4,-82],arm:{q:9.5},armL:{l:[24,23]},armR:{l:[29,28]},board:[80,-104],stow:[-48,-84,-9],holster:[-59,-150,-9,{h:12,to:[14,18]}],
  base:{...REST,up:0,hop:0,L:[-36,-53],la:82,R:[20,-46],ra:80,rb:-1,lid:.12,wind:0},
  work:p=>({...sweep(k,p,0),L:during(k,p,[-66,-113],[-67,-120]),la:180,lb:-1,R:during(k,p,[20,-46],[26,-48]),ra:during(k,p,80,62),look:k.keys(p,[.05,[3,0]],[.13,[-3,-1]],[.36,[-3,-1]],[.46,[3,0]]),lean:k.keys(p,[.04,0],[.1,1],[.2,-2.5],[.31,1.5],[.46,0]),head:k.keys(p,[.04,0],[.2,3],[.31,-2],[.46,0]),wind:p>.44?0:k.keys(p,[.08,0],[.44,360]),blink:[.58,.84]}),
  walk:p=>({lean:2+.4*k.wave(p,2),look:[4,0],L:p===undefined?[-42,-54]:[-39-6*k.wave(p,1,.25),-53-1.5*k.wave(p,2)],la:92,rb:.9}),
  hold:{rb:.9,blink:[.32,.84]},stand:{blink:[.26,.7]},
  take:{lean:-4,shift:8,look:[-4,0],L:[-66,-103],lh:'grab',la:-176,lb:-1,R:[20,-46]},
  rest:{head:6,nod:7,lid:.8,L:[-36,-50],R:[17,-44],la:88,ra:90},
  stuck:{...HELD,lean:-5,head:-6,nod:5,lid:.48,look:[-1,3],wind:70,L:[-71,-109],la:180,lb:-1,fa:-17,fs:90,fd:1,R:[14,-42],ra:92,blink:[.15,.6]},
  cheer:p=>({...HELD,L:[-66,-122+3*k.wave(p,1)],la:-168,lb:1,fa:-5+6*k.wave(p,1,.2),fs:14,fb:.4*k.wave(p,1,.45),R:[48,-108+3*k.wave(p,1,.1)],rh:'open',ra:-50,rb:1,lean:-2,head:-4,lid:.02,wind:p===undefined?0:360*p}),
  /* overwound: the key races, a jolt, a hop, and the cap shoots up on its spring. up = the cap, hop = the whole engine */
  antic:p=>{const hop=k.keys(p,[.4,0],[.45,15,'out'],[.5,0,'in']),q=[0,-hop],on=v=>[v[0],v[1]-hop];return {...tab.work(0),blink:[.78],hop,bob:-hop+k.keys(p,[.32,0],[.4,3],[.42,0]),wind:p>.48?0:k.keys(p,[.08,0],[.2,180],[.4,1080,'in'],[.47,1260,'out']),
   up:k.keys(p,[.4,0],[.47,52,'out'],[.53,24],[.59,42],[.65,28],[.71,36],[.78,0,'in']),nod:k.keys(p,[.78,0],[.8,6,'out'],[.85,0]),head:k.keys(p,[.44,0],[.5,-5],[.57,5],[.64,-3],[.72,0]),lean:k.keys(p,[.32,0],[.4,2],[.45,-5,'out'],[.54,0]),
   L:on(k.keys(p,[.1,[-66,-113]],[.4,[-66,-110]],[.46,[-68,-112],'out'],[.55,[-66,-113]])),fa:k.keys(p,[.38,0],[.46,-18,'out'],[.55,-12],[.72,-12],[.84,0]),R:on(k.keys(p,[.38,[20,-46]],[.45,[44,-76],'out'],[.6,[44,-76]],[.75,[20,-46]])),ra:k.keys(p,[.38,80],[.45,20],[.6,20],[.75,80]),
   look:k.keys(p,[.08,[3,0]],[.15,[-4,2]],[.36,[-4,2]],[.44,[0,0]],[.5,[0,-4]],[.74,[0,-4]],[.8,[0,0]],[.87,[0,0]],[.9,[3,0]]),lid:k.keys(p,[.1,.12],[.36,0],[.72,0],[.79,.55,'in'],[.86,.4],[.9,.12])}}};
 const m=k.play(pose,tab),look={look:m.look,lid:m.lid,lidCol:tint,pie:1,iris:0,pupil:.62};
 /* both big wheels carry a pin; the rod joins the pins, so it stays level and travels in a circle */
 const turn=k.spin(m.run,W,.5),pin=k.turn([8,0],turn+215,[0,0]),y=-W+pin[1],q=k.joint;
 const gear=k.at(m.shift,-m.hop,0,k.wheel(52,12,{side:'dark',spokes:2,turn:k.spin(m.run,12,2)})+k.wheel(-34,W,{side:'lit',spokes:2,turn})+k.wheel(12,W,{side:'dark',spokes:2,turn})
  +k.rod(`M${(-34+pin[0]).toFixed(2)} ${y.toFixed(2)}H${(12+pin[0]).toFixed(2)}`,4.5,'lit')+q([-34+pin[0],y],3.6)+q([12+pin[0],y],3.6));
 const boiler=k.part('M34-92V-116L28-128H56L50-116V-92z',42,c)+k.part(box(24,-136,36,10,3),42,pale)
  +k.part('M-10-94H56Q68-94 68-82V-46H-10z',E)+k.part(box(26,-97,8,54,1),99,pale)+k.fine(k.cut('M57-84V-54',c,2.6))
  +k.dark('M64-40H72L93-9H64z',pale)+k.cut('M72-29V-16M81-23V-16',pale,2.6)+k.part(box(-60,-46,130,9,2),20,pale);
 const cab=k.part(box(-56,-146,52,102,4),-16,pale)+k.lit(box(-48,-84,27,31,2),tint)+k.lit(k.disc(-34.5,-69,8),paper)+k.cut('M-34.500-69L-30.500-74',line,2.6)
  +k.eye(-41,-121,10,look)+k.eye(-17,-121,10,look)+k.both(-16,x=>k.smile(-25,-102,18,x),pale);
 const hat=(m.up>.5?k.rod(k.poly([...Array(8)].map((_,i)=>[-30+(i%2?11:-11),-146-(m.up+8)*i/7])),4.5,'lit'):'')+k.at(0,-m.up,0,cap(k,-30,-142,26,42,{flare:2,top:c,band:pale,e:[13,-44,-10]}));
 return k.figure(m,tab2(tab),{under:gear,body:k.key(-54,-59,(m.run||0)/184*360+m.wind,1.05)+boiler+cab+m.nodAt(-30,-142,hat),prop:()=>colours(k,m,tab,H)})};

CREW.release=[{name:'Hoist',say:'A forklift, never without a crate',draw:hoist,rig:1,loop:{work:8000,antic:6000},antic:'Tosses the crate and ends up wearing it'},{name:'Skipper',say:'Coat, moustache and big boots',draw:skipper,rig:1,walks:['big',31],loop:{work:8600,antic:6000},antic:'Salutes, but the flag has the cap'},{name:'Tug',say:'A tugboat on three wheels',draw:tug,rig:1,loop:{work:7600,antic:6000},antic:'Blows a smoke ring and wears it as a halo'},{name:'Puffer',say:'The first captain, a wind-up engine',draw:engine,rig:1,loop:{work:8000,antic:5600},antic:'Overwound: the cap goes up on a spring'}];
})();

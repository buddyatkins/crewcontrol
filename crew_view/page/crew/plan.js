/* ARCHITECTS: twin round lenses, blueprint, drafting tools, blue. All eight poses, see MOTION.md. */
(()=>{
/* the sheet, centre at 0,0 */
/* by level: the plan of a house, of offices, of a castle, on a bigger sheet each time. x, y, width, height */
const SIZE=[[-31,-24,62,48],[-32,-38,70,62],[-25,-58,82,82]];
const drawing=k=>k.lv===0?L('M-7 14V-3L9-17 25-3V14zM5 14V3H13V14',k.paper,k.S?4:3)
 :k.lv===1?L(k.S?'M-14 15V-27H8V15M8-12H26V15M-20 15H31':'M-14 15V-27H8V15M8-12H26V15M-20 15H31M-8-19H-4M-1-19H3M-8-9H-4M-1-9H3M-6 15V4H1V15M14-4H20M14 4H20',k.paper,k.S?4:3)
 :k.at(13,0,0,L('M-28 15H33M-24 15V-34H-19V-29H-14V-34H-9V15M14 15V-34H19V-29H24V-34H29V15M-9-12H-4V-17H1V-12H5V-17H9V-12H14M-3 15V4Q2.500-4 8 4V15M2.500-17V-46L15-40 2.500-35'+(k.S?'':'M-18-18V-12M23-18V-12'),k.paper,k.S?4:3));
const print=(k,x,y,a,z=1)=>k.at(x,y,a,k.scale(z,k.lit(k.box(...SIZE[k.lv],2),k.c)+drawing(k)+(k.lv?'':k.fine(L('M-19-1V14M-21-1H-17M-21 14H-17',k.paper,2.4)))));
/* the same sheet rolled up, for travelling */
const THICK=[1,1.25,1.55],roll=(k,x,y,a,z=1)=>k.at(x,y,a,k.scale(k.lv?z*THICK[k.lv]+' '+z:z,k.part(k.box(-10,-46,20,92,3),2)+k.part(k.box(-12,-49,24,11,2),3,k.pale)+k.part(k.box(-12,38,24,11,2),3,k.pale)));
/* from open (0) to rolled (1): the sheet winds itself in from both sides, then the roll gets its full length */
const sheet=(k,x,y,a,s,z=1)=>{if(s<.02)return print(k,x,y,a,z);if(s>.98)return roll(k,x,y,a,.95);
 const e=v=>v*v*(3-2*v),u=e(Math.min(1,s/.6)),v=e(Math.max(0,(s-.45)/.55)),[X,Y,W,H]=SIZE[k.lv],T=20*THICK[k.lv],w=W-(W-16)*u,h=H+(92-H)*v,q=T*Math.min(1,u*1.6),mid=(X+W/2)*(1-u),cy=(Y+H/2)*(1-v),b=k.box(mid-w/2,cy-H/2,w,H,2);
 return k.at(x,y,a,k.scale(+(z+(.95-z)*s).toFixed(3),k.lit(b,k.c)+k.clip(b,drawing(k))+(u>.02?k.part(k.box(mid-w/2-q*.2*(1-v)-q*.5*v+(w/2)*v,cy-h/2,Math.max(5,q),h,2),k.F?99:99):'')+(v>.02?k.part(k.box(-T/2-2*v,cy-h/2-3*v,T+4*v,4+7*v,2),3,k.pale)+k.part(k.box(-T/2-2*v,cy+h/2-4-4*v,T+4*v,4+7*v,2),3,k.pale):'')))};
/* dividers: two needles on a joint, held at the joint, points down. gap = half the opening in degrees */
const dividers=(k,x,y,a,gap)=>k.at(x,y,a,k.rod('M0-4V-15',5.5,'lit',k.c)+[1,-1].map(s=>k.at(0,0,-s*gap,(s>0?k.dark:k.lit)('M-3.500 0H3.500V26L.8 44H-.8L-3.500 26z')+k.cut('M-3.500 25H3.500',s>0?k.rim:k.line,2.4))).join('')+k.joint([0,0],5.5));
/* the same sheet folded, for the antics: f 0 = open, 1 = done. PLANE has its nose to the right, HAT its brim down */
const flat=k=>{const [x,y,w,h]=SIZE[k.lv],X=x+w,Y=y+h,m=y+h/2;return [[X,m],[X,Y],[x,Y],[x,m],[x,y],[X,y]]},PLANE=[[34,1],[4,8],[-14,17],[-15,3],[-31,-13],[8,-7]],HAT=[[33,12],[31,20],[-31,20],[-33,12],[-1.5,-22],[1.5,-22]];
const folded=(k,x,y,a,f,to)=>{if(f<.02)return print(k,x,y,a);const q=flat(k).map((p,i)=>p.map((v,j)=>v+(to[i][j]-v)*f)),d=k.poly(q)+'z',z=Math.max(0,1-1.5*f),g=Math.max(0,f*2-1);
 return k.at(x,y,a,k.lit(d,k.c)+k.clip(d,(z>.02?k.scale(+z.toFixed(3),drawing(k)):'')+(g>.02?to===HAT?P(`M-40 ${24-13*g}H40V30H-40z`,k.tint)+k.cut(`M-40 ${24-13*g}H40`,k.line,2.8):P(k.poly([q[0],q[4],[-15,-13+16*g]])+'z',k.tint)+k.cut(k.poly([q[0],[-15,-13+16*g]]),k.line,2.8):'')))};
/* called away in the middle of it: first unfold, then roll up */
const unfold=m=>Math.max(0,m.fold-1.5*m.stowed),reroll=m=>m.fold>0?Math.max(0,m.stowed-m.fold/1.5):m.stowed;
/* one of the twin lenses */
const lens=(k,x,y,r,side,o={})=>k.part(k.disc(x,y,r-k.LW),side==='lit'?99:-99,o.fill||k.c,{rim:k.c})+k.eye(x,y,r-k.LW -5,{lid:.2,...o});


/* 0: a pair of drafting compasses that walks on its points. The needles slide in and out of the legs, so the hip rides level */
const stilts=(pose,t)=>{const k=kit(t,'plan'),{c,pale,tint,paper,box,line}=k,H=-128,LEN=128.8,SH=[72,-107,-5],REACH=44;
 const G=k.gait('peg',REACH).len,foot=q=>{q=((q%1)+1)%1;const D=.53,x0=G/4;if(q<D)return [x0-G*q,0,0];
  const v=(q-D)/(1-D),v2=v*v,v3=v2*v,T=(1-D)*G,a=x0-G*D; /* leaves and lands at the speed of the line */
  return [a*(2*v3-3*v2+1)-T*(v3-2*v2+v)+x0*(3*v2-2*v3)-T*(v3-v2),9*Math.sin(Math.PI*v)**2,0]};
 const tab={hip:[0,H],left:[-21,H-5],right:[21,H-5],arm:{l:[29,28],q:8},grip:[27,-14],stow:[-28,-136,-32],holster:[-34,-146,-32,{h:20,to:[12,26]}],
  base:{lh:'claw',L:[-42,-92],la:85,R:[40,-86],ra:85,rb:-1,lid:.12,fold:0,fly:0,fl:[-33,0,0],fr:[33,0,0]},
  /* it measures: the pen leg steps out, marks the line and comes back */
  work:p=>({prop:k.keys(p,[.05,SH],[.17,[75,-113,-8]],[.33,[75,-113,-8]],[.48,SH]),rb:.8,fr:[k.keys(p,[.07,33],[.18,56],[.33,56],[.45,33]),p===undefined?0:10*Math.sin(Math.PI*k.keys(p,[.07,0],[.18,1]))**2+10*Math.sin(Math.PI*k.keys(p,[.33,0],[.45,1],[1,1],[1.01,0]))**2,0],
   shift:k.keys(p,[.07,0],[.18,7],[.33,7],[.46,0]),bob:k.keys(p,[.05,0],[.18,5],[.33,5],[.46,0]),lean:k.keys(p,[.05,0],[.16,4],[.33,4],[.46,0]),head:k.keys(p,[.05,0],[.16,6],[.33,6],[.46,0]),L:k.keys(p,[.05,[-42,-92]],[.18,[-52,-96]],[.33,[-52,-96]],[.46,[-42,-92]]),
   look:k.keys(p,[.03,[3,1]],[.12,[4,5]],[.34,[4,5]],[.46,[4,0]],[.6,[4,0]],[.68,[3,1]]),blink:[.7,.95]}),
  walk:p=>({lean:5,head:-2,look:[4,1],bob:p===undefined?6:3+3*Math.cos(4*Math.PI*p),fr:p===undefined?[47.8,0,0]:foot(p),fl:p===undefined?[-57,0,0]:foot(p+.5),L:p===undefined?[-54,-92]:[-47-11*k.wave(p,1,.25),-91],la:p===undefined?120:105+16*k.wave(p,1,.25),rb:.95}),
  hold:{look:[3,1],rb:.95,blink:[.38,.92]},stand:{look:[3,1],blink:[.27,.78]},
  take:{lean:-7,shift:0,bob:1,head:3,look:[-4,1],L:[-64,-103],lh:'grab',la:-176,lb:-1,R:[36,-88],fl:[-38,0,0],fr:[36,0,0]},
  rest:{bob:7,head:8,nod:4,lid:.82,look:[2,4],L:[-33,-76],R:[34,-75],la:88,ra:90,fl:[-39,0,0],fr:[39,0,0]},
  stuck:{bob:14,lean:9,head:9,nod:3,lid:.45,look:[2,5],L:[-26,-72],la:90,prop:[74,-59,-3],ra:60,rb:.8,fl:[-54,0,0],fr:[50,0,0],blink:[.18,.67]},
  /* folds the sheet into a paper plane; it flies once round the head and back into the hand. fly = degrees flown */
  antic:p=>{const K=(...q)=>k.keys(p,...q),fly=K([.3,0],[.51,180,'lin'],[.51,-180],[.72,0,'lin']),v=(39-fly)*Math.PI/180,w=K([.28,0],[.33,1],[.7,1],[.76,0]);return {prop:K([.18,SH],[.26,[58,-100,-5]],[.3,SH,'in'],[.34,[80,-122,-5],'out'],[.44,SH],[.72,SH],[.75,[66,-100,-5],'out'],[.82,SH]),ra:-5,rb:.8,fly,fold:K([.09,0],[.19,1],[.8,1],[.9,0]),
   look:k.keys(w,[0,[3,1]],[1,[7*Math.cos(v),6*Math.sin(v)]]),head:w*5*Math.cos(v),lid:K([.26,.12],[.32,0],[.74,0],[.8,.12]),lean:K([.18,0],[.26,-4],[.33,5],[.45,-2],[.68,-2],[.75,3],[.84,0]),L:K([.18,[-42,-92]],[.27,[-54,-98]],[.45,[-58,-96]],[.7,[-58,-96]],[.8,[-42,-92]]),blink:[.83]}},
  cheer:p=>({prop:[70,-186+3*k.wave(p,1),-8+4*k.wave(p,1,.2)],rb:1,L:[-56,-170+3*k.wave(p,1,.1)],la:-110,lb:-1,lean:-2,head:-3,lid:.03,look:[3,-3]})};
 const m=k.play(pose,tab),hx=m.shift,hy=H+m.bob,deg=f=>{const x=f[0]-hx,y=-hy-3.6-f[1];return [Math.atan2(-x,y)*180/Math.PI,Math.hypot(x,y)]};
 const [AL,ll]=deg(m.fl),[AR,lr]=deg(m.fr);
 const leg=(ang,l,side,pen)=>{const d=(side==='lit')!==k.F,s=(p,f=c)=>d?k.lit(p,f):k.dark(p,f===c?c:k.rim);
  return k.at(hx,hy,ang,(pen?s(`M-6 ${l-46}H6V${l-34}L0 ${l}L-6 ${l-34}z`,pale)+P(`M-2.500 ${l-12}H2.500L0 ${l}z`,d?line:pale):s(`M-4 ${l-46}H4V${l-34}L0 ${l}L-4 ${l-34}z`,pale))+s(`M-9 0H9L7 ${LEN -34}H-7z`)+k.cut(`M0 26V46`,d?line:c,3)+s(box(-9,LEN -40,18,11,2),pale))};
 const rad=v=>v*Math.PI/180,p=(r,v)=>`${(r*Math.sin(rad(v))).toFixed(1)} ${(r*Math.cos(rad(v))).toFixed(1)}`,s1=Math.min(-AL,-AR)-4,s2=Math.max(-AL,-AR)+4;
 const band=`M${p(66,s1)}A66 66 0 0 0 ${p(66,s2)}L${p(80,s2)}A80 80 0 0 1 ${p(80,s1)}z`;
 const arc=k.at(hx,hy,0,k.part(band,0,tint)+(k.S?'':k.clip(band,k.both(0,x=>[-27,-21,-15,-9,-4,4,9,15,21,27].map(v=>k.cut(`M${p(67,v)}L${p(66+(v%2?8:5),v)}`,x,2.2)).join('')))));
 const chest=k.part('M-22-14H22L16 14Q0 22-16 14z',4,c)+k.lit(k.disc(0,1,6.5),pale)+k.cut('M-3.500 1H3.500',line,2.4);
 const o={look:m.look,lid:m.lid,lidCol:m.lid>.2?tint:undefined},head=k.part(box(-6,-90,12,16,1),1,pale)+k.fine(k.cut('M-6-84H6M-6-79H6'))+k.part(box(-12,-96,24,8,2),2,c)+k.part('M-26-46C-26-68-14-76 0-76S26-68 26-46Q24-24 0-22-24-24-26-46z',2,pale)
  +k.cut('M-10-29H-1',line,2.8)+lens(k,-19,-50,20,'lit',o)+lens(k,20,-50,20,'dark',o)+k.cut('M-3-52Q.5-55 4-52',pale,3);
 return k.figure(m,tab,{under:leg(AL,ll,'lit',0)+leg(AR,lr,'dark',1)+arc,body:k.at(0,H,0,k.rod('M0-14V-26',9,'lit')+chest+m.nodAt(0,-20,head)),prop:(x,y,a)=>{const f=unfold(m);if(f<.02)return sheet(k,x,y,a,reroll(m));x-=8*f;y+=2*f;if(!m.fly)return folded(k,x,y,a-46*f,f,PLANE);
  const e=k.keys(Math.abs(m.fly),[0,0],[70,1]),X=x+(SH[0]-8-x)*e,Y=y+(SH[1]+2-y)*e,v=Math.atan2(Y+166,X)-m.fly*Math.PI/180,r=Math.hypot(X,Y+166),q=r+(82-r)*e;return folded(k,q*Math.cos(v),-166+q*Math.sin(v),a-46*f-m.fly,f,PLANE)}})};

/* 1: a drafting table on wheels, calm and heavy-lidded. It holds the sheet away, then close, and agrees with itself */
const table=(pose,t)=>{const k=kit(t,'plan'),{c,pale,tint,paper,box,line}=k,E=[14,-120,-76],SH=[70,-134,-4],NEAR=[66,-143,-10];
 const tab={hip:[0,-50],left:[-44,-112],right:[44,-112],arm:{l:[24,23],q:10},armR:{l:[22,21]},board:[82,-96],grip:[5,-26],stow:[-42,-126,-26],holster:[-52,-147,-26,{h:20,to:[12,26]}],
  base:{L:[-61,-72],la:80,R:[60,-74],ra:80,rb:-1,lid:.36,furl:0,spy:0,tele:0,you:0,wink:0,big:.1},
  work:p=>({prop:k.keys(p,[.05,SH],[.18,[73,-138,4]],[.27,[73,-138,4]],[.39,NEAR],[.47,NEAR],[.6,SH]),rb:.9,la:80,L:k.keys(p,[.05,[-66,-76]],[.18,[-62,-73]],[.27,[-62,-73]],[.39,[-69,-79]],[.47,[-69,-79]],[.6,[-66,-76]]),lean:k.keys(p,[.05,0],[.18,-3],[.27,-3],[.39,3],[.47,3],[.6,0]),
   head:k.keys(p,[.05,0],[.18,-3],[.27,-3],[.39,5],[.47,5],[.6,0]),look:k.keys(p,[.05,[3,1]],[.14,[5,0]],[.47,[5,0]],[.58,[3,1]]),lid:k.keys(p,[.05,.36],[.18,.22],[.27,.22],[.39,.42],[.47,.42],[.6,.36]),blink:[.68,.93]}),
  walk:p=>({lean:5,shift:-9,head:-1,look:[4,1],L:p===undefined?[-72,-76]:[-68-6*k.wave(p,1,.25),-75],la:p===undefined?110:100+10*k.wave(p,1,.25),rb:.9,bob:.6*k.wave(p,4)}),
  hold:{shift:-7,look:[3,1],rb:.9,blink:[.32,.86]},stand:{look:[3,1],blink:[.4,.82]},
  take:{lean:-6,shift:10,head:2,look:[-4,1],L:[-64,-103],lh:'grab',la:-176,lb:-1,R:[62,-74]},
  rest:{head:7,nod:6,lid:.85,look:[2,3],L:[-58,-68],R:[57,-71],la:88,ra:90},
  stuck:{lean:8,head:8,nod:3,lid:.55,look:[2,4],L:[-46,-68],la:90,prop:[75,-50,-2],ra:130,rb:-1,blink:[.23,.73]},
  /* rolls the sheet into a spyglass, looks out, then turns it to you: an enormous eye. tele = pulled out, you = turned to the viewer, big = the lid of that eye */
  antic:p=>{const K=(...q)=>k.keys(p,...q);return {prop:K([.09,SH],[.17,[74,-140,20]],[.27,[47,-179,90]],[.77,[47,-179,90]],[.89,SH]),ra:-4,rb:K([.1,.9],[.2,-.9],[.8,-.9],[.89,.9]),la:80,L:K([.1,[-66,-76]],[.28,[-60,-72]],[.76,[-60,-72]],[.88,[-66,-76]]),furl:K([.08,0],[.19,.45],[.79,.45],[.9,0]),spy:K([.17,0],[.27,1],[.77,1],[.87,0]),
   tele:K([.31,0],[.35,1.12,'out'],[.38,1],[.71,1],[.76,0]),you:K([.47,0],[.54,1],[.66,1],[.72,0]),big:K([.57,.08],[.6,1],[.62,1],[.65,.08]),wink:K([.2,0],[.27,1],[.76,1],[.83,0]),
   lean:K([.16,0],[.28,2],[.44,2],[.54,0]),head:K([.16,0],[.28,2],[.44,2],[.54,-3],[.68,-3],[.8,0]),look:K([.1,[3,1]],[.2,[5,-1]],[.76,[5,-1]],[.88,[3,1]]),blink:[.85]}},
  cheer:p=>({prop:[70,-171+3*k.wave(p,1),-6+4*k.wave(p,1,.2)],rb:1,L:[-68,-148+3*k.wave(p,1,.1)],la:-110,lb:-1,lean:-2,head:-3,lid:.18,look:[3,-3]})};
 const m=k.play(pose,tab);
 const base=k.part('M-36-34H36L48-24V-18H-48V-24z',4,pale)+[-38,38].map(x=>k.wheel(x,14,{side:x<0?'lit':'dark',spokes:2,turn:k.spin(m.run,14,2)})).join('');
 const board=k.part('M-42-130H42L54-62H-54z',14)+k.part('M-28-120H28L34-76H-34z',E,tint)+k.both(E,x=>k.cut('M-20-84V-110H4V-96H20V-84ZM4-96V-84',x,2.8),tint)
  +k.part(box(-58,-68,116,11,2),12,pale)+k.fine(k.cut('M-50-62.500H-24'))+k.rivets(14,[-41,-76],[42,-76]);
 const o={look:m.look,lid:m.lid,lidCol:tint},ol=m.wink>.01?{...o,lid:m.lid+(1-m.lid)*m.wink}:o,head=k.rot(-24,-36,-170,k.lit('M-41-196H-32V-150H-41z',c)+k.lit('M-41-196L-36.500-208-32-196z',pale))+k.part(box(-34,-186,68,45,7),3,pale)
  +k.both(3,x=>k.smile(2,-148,14,x,2),pale)+lens(k,-16,-167,17.500,'lit',ol)+lens(k,19,-167,17.500,'dark',o)+k.part(box(-26,-195,52,10,3),6,c);
 return k.figure(m,tab,{under:k.at(m.shift,0,0,k.part(box(-8,-62,16,34,1),2,pale)+base),body:k.part(box(-9,-142,18,16,1),2,pale)+board+m.nodAt(0,-134,head),prop:(x,y,a)=>{y+=12*m.spy;const d=2*Math.max(0,1-m.furl/.45),tele=Math.max(0,m.tele-d),you=Math.max(0,m.you-d);if(tele<.01)return sheet(k,x,y,a,Math.max(m.stowed,m.furl),.86);
  const q=1-you,cap=Math.min(1,tele*4),X=x-22,l=44*q,j=l+25*tele*q,r=11+16*you;return (q>.03?k.lit(box(X+l-6*q,y-8,j-l+6*q,16,1),pale)+k.lit(box(X,y-10.5,Math.max(5,l),21,2),c)+(cap<1?'':k.cut(`M${X+l-7*q} ${y-10}V${y+10}`,line,3)):'')
   +k.at(X+j,y,0,`<g transform="scale(${Math.max(.18*cap,you).toFixed(3)} ${cap.toFixed(2)})">${k.lit(k.disc(0,0,r),you>.04?c:pale)+(you>.04?k.eye(0,0,r-6,{look:[0,0],iris:.68,pupil:.42,lid:m.big,lidCol:tint}):'')}</g>`)}})};

/* 2: a set square on two legs, stern under a straight brow. It measures with its dividers */
const square=(pose,t)=>{const k=kit(t,'plan'),{c,pale,tint,paper,box,line}=k,E=[5,-62,-46],SH=[67,-86,-6];
 const tab={hip:[0,-46],left:[-15,-128],right:[15,-128],arm:{l:[31,30],q:9},legs:{half:20,reach:26,l:[20,19],q:11,boot:'boot'},grip:[23.7,-19.2],stow:[-32,-116,-30],holster:[-49,-145,-30,{h:20,to:[16,26]}],
  base:{L:[-46,-79],la:78,R:[43,-78],ra:80,rb:-1,lid:.32,dv:0,gap:11,fold:0,ox:0,oy:0,oa:0},
  work:p=>({dv:1,prop:SH,ra:80,rb:-.6,la:95,L:k.keys(p,[.06,[-65,-94]],[.17,[-66,-100]],[.42,[-66,-100]],[.55,[-65,-94]]),lb:.7,gap:k.keys(p,[.15,16],[.25,30],[.31,30],[.4,16]),lean:k.keys(p,[.05,0],[.17,-3],[.42,-3],[.55,0]),head:k.keys(p,[.05,0],[.17,-4],[.42,-4],[.55,0]),
   look:k.keys(p,[.04,[3,1]],[.13,[-7,6]],[.42,[-7,6]],[.54,[3,1]]),blink:[.62,.9]}),
  walk:p=>({lean:6+.5*k.wave(p,2,.1),head:-2,look:[5,1],lh:'claw',L:p===undefined?[-54,-84]:[-39+15*k.wave(p,1,.25),-80-2*k.wave(p,2,.25)],la:p===undefined?125:98+20*k.wave(p,1,.25),rb:.9}),
  hold:{look:[4,1],rb:.9,blink:[.42,.88]},stand:{look:[3,1],blink:[.31,.66]},
  take:{lean:-6,shift:6,head:2,look:[-5,1],L:[-64,-103],lh:'grab',la:-176,lb:-1,R:[42,-80]},
  rest:{bob:3,lean:2,head:8,nod:5,lid:.84,look:[2,4],L:[-40,-74],R:[44,-73],la:88,ra:90},
  stuck:{bob:4,lean:9,head:9,nod:3,lid:.5,look:[3,6],L:[-34,-72],la:90,prop:[72,-54,-3],ra:80,rb:-.8,blink:[.2,.68]},
  /* folds the sheet into a paper hat and tosses it onto its own head. Not a flicker. ox oy oa = how far the hat is from the hand */
  antic:p=>{const K=(...q)=>k.keys(p,...q),T=[72,-126,-6],nod=K([.43,0],[.45,5,'out'],[.5,0],[.67,0],[.7,6],[.72,0,'in']);return {dv:1,gap:16,la:95,lb:.7,L:[-65,-94],prop:K([.08,SH],[.2,T],[.25,[70,-116,-6]],[.28,T,'in'],[.31,[70,-134,-6],'out'],[.4,T],[.8,T],[.83,[73,-119,-6],'out'],[.92,SH]),ra:80,rb:K([.08,-.6],[.2,-1],[.84,-1],[.92,-.6]),fold:K([.1,0],[.21,1],[.82,1],[.91,0]),nod,
   ox:K([.28,0],[.43,-72,'lin'],[.72,-72],[.8,0,'lin']),oy:K([.28,0],[.36,-112,'out'],[.43,-98,'in'],[.72,-98],[.76,-112,'out'],[.8,0,'in'])+nod,oa:K([.28,0],[.43,-354,'lin'],[.43,6],[.72,6],[.8,-360,'lin'],[.8,0]),
   look:K([.08,[3,1]],[.14,[5,2]],[.27,[5,2]],[.33,[0,-7]],[.42,[0,-7]],[.48,[0,0]],[.72,[0,0]],[.77,[5,0]],[.88,[3,1]]),lid:K([.27,.32],[.33,.1],[.43,.1],[.48,.36],[.54,.36],[.57,1],[.6,1],[.63,.36],[.86,.32])}},
  cheer:p=>({dv:1,gap:20,prop:[72,-157+3*k.wave(p,1),-6+4*k.wave(p,1,.2)],ra:-50,rb:1,L:[-69,-150+3*k.wave(p,1,.1)],la:-85,lb:-1,lean:-2,head:-3,lid:.15,look:[4,-3],bob:-1})};
 const m=k.play(pose,tab),b=k.keys(m.dv,[0,0],[1,1]),home=m.J([-2,-104]),gr=k.turn([7,0],m.la,[0,0]);
 const hole='M0-108L22-62H-22z';
 const body=k.part('M-9-144H9L52-46H-52z',E)+P(hole,k.bg,`stroke="${line}" stroke-width="5" stroke-linejoin="round"`)+k.fine([0,1,2,3,4,5].map(i=>k.cut(`M${-17-i*5.3} ${-122+i*12}l${i%2?6:10} 2.500`,line,2.4)).join(''));
 const o={look:m.look,lid:m.lid,lidCol:m.lid>.36?tint:undefined},head=k.part(box(-7,-190,14,26,1),1,pale)+lens(k,-22,-172,25,'lit',o)+lens(k,23,-172,25,'dark',o)+k.part(box(-42,-202,86,10,2),4,pale)+k.fine(k.cut('M-35-197H-14'));
 /* the dividers are always behind the body: they slide out of sight without a change of layer */
 return k.figure(m,tab,{under:(b>.01?dividers(k,home[0]+(m.L[0]+gr[0]-home[0])*b,home[1]+(m.L[1]+gr[1]-home[1])*b,((((m.la-95)%360+540)%360)-180)*b,m.gap*b):'')+k.legs(-50,m,tab.legs),body:body+k.part(box(-8,-158,16,20,1),1,pale)+m.nodAt(0,-146,head),prop:(x,y,a)=>{const f=unfold(m);return f<.02?sheet(k,x+m.ox,y+m.oy,a+m.oa,reroll(m)):folded(k,x+m.ox,y+m.oy,a+m.oa,f,HAT)}})};

/* 3, the rare one: the first of them, a tin drum on two pegs under a protractor, wound up by the key in the back of its head. As the key turns the sheet rolls up and opens again */
const plumb=(pose,t)=>{const k=kit(t,'plan'),{c,pale,tint,paper,box,line}=k,E=[12,-110,-56],SH=[72,-126,-4];
 const tab={hip:[0,-56],left:[-42,-98],right:[42,-98],arm:{l:[25,24],q:10},armL:{z:1.05},legs:{half:24,reach:28,l:[25,24],q:12,boot:'peg'},board:[81,-98],grip:[4,-21],stow:[34,-138,16],
  base:{L:[-62,-60],la:78,R:[62,-59],ra:80,rb:-1,lid:.16,wind:0,furl:0,hat:0},
  work:p=>({prop:k.keys(p,[.05,SH],[.2,[70,-124,2]],[.26,[70,-124,2]],[.4,[74,-134,-6]],[.5,[74,-134,-6]],[.62,SH]),rb:.9,la:78,furl:k.keys(p,[.05,0],[.2,.5],[.26,.5],[.4,0]),wind:k.keys(p,[.05,0],[.4,360,'soft'],[.4,0]),
   lean:k.keys(p,[.05,0],[.2,3],[.26,3],[.4,-3],[.5,-3],[.62,0]),head:k.keys(p,[.05,0],[.2,4],[.26,4],[.4,-2],[.5,-2],[.62,0]),L:k.keys(p,[.05,[-62,-61]],[.2,[-56,-60]],[.26,[-56,-60]],[.4,[-66,-64]],[.5,[-66,-64]],[.62,[-62,-61]]),look:k.keys(p,[.03,[3,1]],[.12,[4,0]],[.5,[4,0]],[.62,[3,1]]),blink:[.68,.92]}),
  walk:p=>({lean:5+.5*k.wave(p,2,.1),shift:-6,head:-2,look:[4,1],L:p===undefined?[-68,-64]:[-62+9*k.wave(p,1,.25),-62-2*k.wave(p,2,.25)],la:p===undefined?95:90-14*k.wave(p,1,.25),rb:.88}),
  hold:{look:[3,1],rb:.88,blink:[.34,.9]},stand:{look:[3,1],blink:[.24,.72]},
  take:{lean:-6,shift:6,head:2,look:[-4,1],L:[-68,-100],lh:'grab',la:-178,lb:-1,R:[56,-60]},
  rest:{bob:3,lean:2,head:8,nod:5,lid:.84,look:[2,3],L:[-56,-54],R:[60,-54],la:86,ra:90},
  stuck:{wind:62,bob:5,lean:10,head:10,nod:4,lid:.52,look:[2,4],L:[-44,-52],la:88,prop:[78,-50,-2],ra:130,rb:-1,blink:[.17,.66]},
  /* overwound: the key whirls, a jolt, both pegs off the ground, and the protractor flies up on its spring. hat = how far out the spring is */
  antic:p=>{const K=(...q)=>k.keys(p,...q),bob=K([.1,0],[.33,6],[.355,-3,'in'],[.39,-22,'out'],[.43,0,'in'],[.455,5,'out'],[.52,0]),up=Math.max(0,-bob);return {prop:K([.1,SH],[.33,[69,-122,-4]],[.39,[74,-136,-10],'out'],[.5,[72,-126,-4]],[.6,SH]),ra:-4,rb:.9,la:K([.33,78],[.39,150,'out'],[.52,150],[.64,78]),L:K([.1,[-62,-61]],[.33,[-58,-58]],[.39,[-82,-90],'out'],[.52,[-80,-86]],[.64,[-62,-61]]),lb:K([.33,1],[.39,-.3],[.52,-.3],[.64,1]),bob,fr:[22,up,0],fl:[-28,up,0],
   wind:K([.08,0],[.38,900,'in'],[.38,0]),furl:K([.36,0],[.4,.5,'out'],[.62,.5],[.74,0]),hat:K([.36,0],[.44,42,'out'],[.51,14],[.57,30],[.63,8],[.68,14],[.73,0]),look:K([.1,[3,1]],[.18,[-6,0]],[.34,[-6,0]],[.42,[0,-7]],[.7,[0,-6]],[.76,[0,0]],[.86,[0,0]],[.91,[3,1]]),lid:K([.1,.16],[.3,.3],[.37,0],[.74,0],[.79,1],[.81,1],[.85,.16])}},
  cheer:p=>({prop:[68,-150+3*k.wave(p,1),-6+4*k.wave(p,1,.2)],rb:1,L:[-80,-106+4*k.wave(p,1,.1)],la:-155,lb:-1,lean:-2,head:-3,lid:.02,look:[3,-2],bob:-1,wind:p===undefined?0:360*p})};
 const m=k.play(pose,tab);
 const body=k.part(box(-8,-128,16,20,1),1,pale)+k.part(box(-41,-108,82,50,1),E)+k.cut('M-41-64L-27.300-100-13.700-64 0-100 13.700-64 27.300-100 41-64',pale,3.2)
  +k.part(box(-47,-114,94,11,3),12,pale)+k.part(box(-47,-63,94,11,3),12,pale);
 const o={look:m.look,pie:1,iris:0,pupil:.62,lid:m.lid,lidCol:m.lid>.2?tint:undefined},arc='M-35-170A35 35 0 0 1 35-170z',hole='M-13-173A13 13 0 0 1 13-173z';
 const head=k.key(-34,-148,(m.run||0)/184*360+m.wind)+k.part(box(-29,-170,58,44,6),3,pale)+k.both(3,x=>k.smile(1,-131,13,x,2),pale)
  +lens(k,-19,-150,20,'lit',o)+lens(k,20,-150,20,'dark',o)+(m.hat>.5?(d=>k.rod(d,3.6,'lit'))(k.poly([0,1,2,3,4,5,6].map(i=>[i%6?(i%2?10:-10):0,-168-(m.hat+4)*i/6]))):'')+(s=>m.hat>.01?k.at(0,-m.hat,0,s):s)(k.part(arc,9)+[[[-60,-30,0],line],[[30,60],c]].map(([q,x])=>k.cut(q.map(v=>{const s=Math.sin(v*Math.PI/180),q=Math.cos(v*Math.PI/180);return `M${(33*s).toFixed(1)} ${(-170-33*q).toFixed(1)}L${(25*s).toFixed(1)} ${(-170-25*q).toFixed(1)}`}).join(''),x,2.8)).join('')+P(hole,k.bg,`stroke="${line}" stroke-width="5" stroke-linejoin="round"`));
 return k.figure(m,tab,{under:k.legs(-60,m,tab.legs),body:body+m.nodAt(0,-122,head),prop:(x,y,a)=>sheet(k,x,y,a,Math.max(m.stowed,m.furl),.88)})};

CREW.plan=[{name:'Stilts',say:'Drafting compasses, walks on points',draw:stilts,rig:1,walks:['peg',44],loop:{antic:5500},antic:'Sends a paper plane round its head'},{name:'Drafty',say:'A drawing table on wheels',draw:table,rig:1,loop:{antic:6000},antic:'Looks at you through a rolled-up drawing'},{name:'Square',say:'A stern set square on two legs',draw:square,rig:1,walks:['boot',26],loop:{antic:5500},antic:'Tosses a paper hat onto its own head'},{name:'Plumb',say:'The first architect, on tin pegs',draw:plumb,rig:1,walks:['peg',28],antic:'Overwound: the hat pops up on its spring'}];
})();

/* MONITORS: lamp, antenna, lookout, slate. All eight poses; at work they scan slowly from side to side. */
(()=>{
const cos=a=>Math.cos(a*Math.PI/180),sin=a=>Math.sin(a*Math.PI/180);
/* an upright oval; a very thin one is a line */
const oval=(x,y,rx,ry)=>{rx=Math.max(.3,rx).toFixed(2);return `M${(x-rx).toFixed(2)} ${y}a${rx} ${ry} 0 1 0 ${2*rx} 0a${rx} ${ry} 0 1 0 ${-2*rx} 0z`};
/* searchlight on a pivot at 0,0. yaw 0 = shines right, 90 = at you, 180 = left: it really turns, the light stays on the left */
const lamp=(k,x,y,a,z=1,yaw=0,stem=false,on=1)=>{const u=cos(yaw),v=Math.max(0,sin(yaw)),Y=-19,X=q=>(q*u).toFixed(2),s=u<0?-1:1,
  /* drum: back at -23, neck at 5, both round; rim from 15 to 21 */
  drum=`M${X(-23)} ${Y-16}L${X(6)} ${Y-16}${v>.02?`A${(16*v).toFixed(2)} 16 0 0 ${s>0?1:0} ${X(6)} ${Y+16}`:`V${Y+16}`}L${X(-23)} ${Y+16}${v>.02?`A${(16*v).toFixed(2)} 16 0 0 ${s>0?1:0} ${X(-23)} ${Y-16}`:''}z`,
  R=22,w=3+(R-3)*v,e=14*u+8*v,rim=`M${X(4)} ${Y-13}L${X(15)} ${Y-R}H${X(21)}V${Y+R}H${X(15)}L${X(4)} ${Y+13}z`;
 /* by level: off, on, full beam. The rays are gone while it shines at you, and on its back */
 const glow=k.lv?on*Math.max(0,Math.min(1,(Math.abs(u)-.3)/.4)):0,rays=glow<.05?'':(k.lv>1?[-34,-17,0,17,34]:[-20,0,20]).map((q,i)=>{const l=37+(k.lv>1?(i%2?15:25):11)*glow,p=d=>(s*d*cos(q)*Math.abs(u)).toFixed(1)+' '+(Y+d*sin(q)).toFixed(1);return k.rod('M'+p(37)+'L'+p(l),4,'lit',k.paper)}).join('');
 return k.at(x,y,a,k.scale(z*[1,1.1,1.25][k.lv],rays+(stem?k.rod('M0 26V-4',7,'lit'):'')+k.lit(drum,k.c)+(Math.abs(u)>.55?k.cut(`M${X(-15)} ${Y-9}V${Y+9}M${X(-7)} ${Y-9}V${Y+9}`,k.line,3.4):'')
  +(Math.abs(u)>.05?k.lit(oval(19*u,Y,12.5*Math.abs(u)+R*.42*v,16.5),k.paper)+k.part(rim,e,k.pale):'')
  +(v>.02?k.part(oval(18*u,Y,w,R),e,k.pale)+k.plate(oval(18*u+u*w*.2,Y,R*.76*v,R*.76))+P(oval(18*u+u*w*.2,Y,R*.64*v,R*.64),k.paper):'')))};
/* lattice: dark behind, girders in front, a bolt where they cross */
const truss=(k,x0,x1,y0,y1,f=`M${-x0} ${y0}H${x0}L${x1} ${y1}H${-x1}z`)=>k.plate(f,k.c)+k.clip(f,k.both(0,x=>k.cut(`M${-x0} ${y0}L${x1} ${y1}M${x0} ${y0}L${-x1} ${y1}`,x===k.line?k.tint:k.c,k.S?5:6.5),k.c))+C(0,y0+(y1-y0)*x0/(x0+x1),5,k.pale)+C(0,y0+(y1-y0)*x0/(x0+x1),2,k.line);
const aerial=(k,x,y,h)=>k.rod(`M${x} ${y}V${y-h}`,3.6,'lit')+k.lit(k.disc(x,y-h,5),k.pale);
/* there and back: rest at a, slowly to b, look, slowly back */
const scan=(k,p,a,b,late=0)=>k.keys(p,[.05+late,a],[.25+late,b,'soft'],[.33+late,b],[.53+late,a,'soft']);

/* 0: a watchtower on wheels; the lamp on its roof turns all the way round */
const tower=(pose,t)=>{const k=kit(t,'watch'),{c,pale,tint,paper,box,line}=k,E=[10,-138,-86];
 const tab={hip:[0,-30],left:[-42,-112],right:[42,-112],arm:{q:9},armL:{l:[25,24]},armR:{l:[21,20]},stow:[0,-90,0],
  base:{lh:'claw',L:[-57,-68],la:85,R:[57,-76],ra:85,rb:-1,yaw:0,tip:0,ae:0,lid:.36},
  work:p=>({yaw:scan(k,p,0,180),tip:-6+scan(k,p,0,12),look:[scan(k,p,8,-13,-.015),0],L:scan(k,p,[-60,-68],[-68,-84]),la:scan(k,p,98,130),R:scan(k,p,[64,-118],[58,-78]),ra:scan(k,p,-8,60),rb:scan(k,p,1,-.6),rh:'point',lean:scan(k,p,0,-1.5),blink:[.6,.88]}),
  walk:p=>({lean:4,look:[13,0],L:p===undefined?[-68,-70]:[-64-6*k.wave(p,1,.25),-70-1.5*k.wave(p,2)],la:p===undefined?120:110,rb:.9,bob:.6*k.wave(p,4)}),
  hold:{look:[9,0],rb:.9,blink:[.3,.86]},stand:{look:[8,0],blink:[.22,.7]},
  take:{lean:-6,shift:6,look:[-13,0],L:[-66,-103],lh:'grab',la:-176,lb:-1,R:[52,-74]},
  rest:{look:[3,2],lid:.8,tip:24,L:[-53,-66],R:[53,-73],la:88,ra:90,bob:2},
  stuck:{lean:8,look:[5,2],lid:.56,tip:38,L:[-40,-66],la:90,R:[70,-66],ra:88,blink:[.16,.62]},
  cheer:p=>({look:[6,-1],lid:.14,tip:-20+5*k.wave(p,1),L:[-72,-146+3*k.wave(p,1,.1)],la:-110,lb:-1,R:[70,-142+3*k.wave(p,1,.2)],ra:-66,rb:1,rh:'open',lean:-2}),
  /* the lamp turns faster and faster on its own; one tug on the antenna and it stops. ae = the antenna */
  antic:p=>({...tab.work(0),blink:[.8],yaw:p>.7?0:k.keys(p,[.08,0],[.26,180,'in'],[.575,1080,'lin'],[.61,1098,'out'],[.67,1080]),tip:k.keys(p,[.3,-6],[.4,4],[.575,4],[.6,-14,'out'],[.68,-6]),
   look:k.keys(p,[.1,[8,0]],[.2,[-10,0]],[.28,[12,0]],[.35,[-12,0]],[.41,[12,0]],[.47,[-12,0]],[.53,[-6,-2]],[.62,[-6,-2]],[.7,[0,0]],[.84,[0,0]],[.9,[8,0]]),lid:k.keys(p,[.12,.36],[.24,.05],[.48,.05],[.56,.55],[.84,.55],[.9,.36]),
   lh:'claw',L:k.keys(p,[.38,[-60,-68]],[.46,[-72,-128]],[.53,[-55,-152]],[.56,[-55,-152]],[.585,[-61,-143],'in'],[.63,[-61,-143]],[.7,[-74,-122]],[.8,[-60,-68]]),la:k.keys(p,[.38,98],[.46,-60],[.53,-25],[.63,-25],[.7,-10],[.8,98]),lb:k.keys(p,[.38,1],[.45,-1],[.7,-1],[.78,1]),
   ae:k.keys(p,[.56,0],[.585,-20,'in'],[.63,-20],[.655,12,'out'],[.7,-5],[.75,0]),lean:k.keys(p,[.3,0],[.45,2.5],[.56,2.5],[.585,-3,'in'],[.7,0]),R:k.keys(p,[.1,[64,-118]],[.26,[60,-84]],[.76,[60,-84]],[.88,[64,-118]]),ra:k.keys(p,[.1,-8],[.26,55],[.76,55],[.88,-8]),rb:k.keys(p,[.1,1],[.26,-.6],[.76,-.6],[.88,1])})};
 const m=k.play(pose,tab),[ex,ey]=m.look,H=21*m.lid;
 const legs=k.part('M-28-88H28L41-32H-41z',8,c)+truss(k,20,29,-80,-41)+k.part(box(-50,-37,100,11,2),8,pale);
 const hut=k.part(box(-40,-138,80,50,2),10)+k.plate(box(-31,-128,62,25,12),pale)+k.clip(box(-29,-126,58,21,10),B(-29,-126,58,21,paper)+C(ex,-115+ey,11,c)+C(ex+1,-115+ey,6,line)+C(ex-1,-118+ey,2,paper)+B(-29,-127,58,(H+1).toFixed(2),line))
  +k.part(box(-48,-92,96,10,2),8,pale);
 const roof=k.part('M-34-158H34L52-138H-52z',[8,-158,-138],c)+k.rot(m.ae,-37,-154,aerial(k,-37,-154,50));
 const top=lamp(k,8,-166,m.tip,1.1,m.yaw,false,pose==='rest'||pose==='stuck'?0:1)+k.lit(box(-6,-168,28,10,1),pale);
 return k.figure(m,tab,{under:k.at(m.shift,0,0,k.wheel(-34,18,{side:'lit',turn:k.spin(m.run,18)})+k.wheel(34,18,{side:'dark',turn:k.spin(m.run,18)})),body:legs+hut+top+roof,prop:()=>''})};

/* 1: a pylon out for a walk: lamp in the hand, a dish on its hat */
const pylon=(pose,t)=>{const k=kit(t,'watch'),{c,pale,tint,paper,box,line}=k,E=6;
 const tab={hip:[0,-72],left:[-24,-126],right:[24,-126],arm:{l:[29,28],q:9},armR:{l:[27,26]},grip:[6,-1],legs:{half:14,reach:33,l:[33,32],q:9,boot:'slim'},stow:[-17,-137,-108],holster:[-37,-129,-108,{h:28,to:[16,28]}],
  base:{L:[-38,-74],la:78,R:[40,-76],ra:78,rb:-1,yaw:0,dh:0},
  work:p=>({prop:scan(k,p,[63,-113,-6],[56,-104,2]),ra:scan(k,p,-4,4),yaw:scan(k,p,0,78),rb:.95,look:scan(k,p,[2,0],[-4,0],-.015),lean:scan(k,p,0,-3),head:scan(k,p,0,-3),L:scan(k,p,[-34,-76],[-40,-78]),la:scan(k,p,60,76),blink:[.64,.92]}),
  walk:p=>({lean:6+.5*k.wave(p,2,.1),look:[3,0],head:-2-.7*k.wave(p,2,.1),L:p===undefined?[-54,-80]:[-38+16*k.wave(p,1,.25),-76-3*k.wave(p,2,.25)],la:p===undefined?110:84-22*k.wave(p,1,.25),rb:.9}),
  hold:{rb:.9,blink:[.34,.82]},stand:{blink:[.3,.62]},
  take:{lean:-7,shift:9,head:3,look:[-4,0],L:[-66,-103],lh:'grab',la:-176,lb:-1,R:[34,-76]},
  rest:{bob:4,lean:3,head:9,nod:5,lid:.85,L:[-30,-70],R:[42,-72],la:88,ra:90},
  stuck:{bob:6,lean:11,head:9,nod:3,lid:.5,prop:[58,-78,62],ra:62,rb:-1,L:[-8,-70],la:90,blink:[.22,.68]},
  cheer:p=>({prop:[72,-148+3*k.wave(p,1),-14+6*k.wave(p,1,.2)],rb:1,L:[-52,-170+3*k.wave(p,1,.1)],la:-105,lb:-1,lean:-2,head:-3,lid:.05,bob:-1}),
  /* the light goes round and finds the robot itself: a fright, a closer look, a wave. dh = the hat with the dish */
  antic:p=>({...tab.work(0),blink:[.42,.5],prop:k.keys(p,[.08,[63,-113,-6]],[.26,[72,-126,0]],[.74,[72,-126,0]],[.88,[63,-113,-6]]),ra:k.keys(p,[.08,-4],[.26,0],[.74,0],[.88,-4]),yaw:k.keys(p,[.08,0],[.28,180,'soft'],[.72,180],[.88,0,'soft']),
   lean:k.keys(p,[.08,0],[.28,3],[.325,-10,'out'],[.4,-10],[.52,3],[.72,3],[.86,0]),head:k.keys(p,[.28,0],[.325,-9,'out'],[.4,-9],[.52,6],[.72,6],[.86,0]),dh:k.keys(p,[.285,0],[.33,20,'out'],[.375,0,'in'],[.39,4,'out'],[.41,0,'in']),
   look:k.keys(p,[.08,[2,0]],[.2,[4,0]],[.72,[4,0]],[.86,[2,0]]),lid:k.keys(p,[.26,.25],[.31,0],[.42,0],[.5,.45],[.55,.1],[.72,.1],[.86,.25]),
   L:k.keys(p,[.28,[-34,-76]],[.325,[-62,-98],'out'],[.44,[-58,-94]],[.54,[-58,-162]],[.59,[-46,-168]],[.64,[-62,-160]],[.69,[-46,-168]],[.73,[-56,-162]],[.88,[-34,-76]]),la:k.keys(p,[.28,60],[.325,130,'out'],[.44,130],[.54,-105],[.59,-75],[.64,-115],[.69,-75],[.73,-100],[.88,60]),lb:k.keys(p,[.44,1],[.52,-1],[.74,-1],[.84,1]),lh:p>.46&&p<.8?'open':'fist'})};
 const m=k.play(pose,tab),dx=m.look[0],dy=m.look[1];
 const torso=k.part('M-23-138H23L33-70H-33z',E)+truss(k,15,23,-128,-82)+k.part(box(-35,-78,70,9,2),6,pale);
 const eyes=[-7,12].map(x=>C(x+dx*.5,-157.5,5,paper)+C(x+dx*.85+.5,-157.5+dy*.6,2.3,line)).join('');
 const lids=m.lid>.26?B(-19,-164,40,((m.lid-.25)/.75*12).toFixed(2),line):'';
 const head=k.part(box(-6,-146,12,12,1),2,pale)+k.part(box(-27,-172,54,30,3),9,pale)+k.plate(box(-21,-165,44,15,6))+eyes+lids+k.at(0,-m.dh,0,k.part(box(-34,-180,68,9,2),6,c));
 const dish=k.rod('M8-182V-192',6,'lit')+k.at(9,-196,28,k.rod('M0-2V-23',3.6,'lit')+k.lit(k.disc(0,-24,4),k.pale)+k.part('M-29-12H29C25 7 11 10 0 10S-25 7-29-12z',5,c)+k.fine(k.cut('M-17-2Q-11 4-3 4.500',line)));
 return k.figure(m,tab,{under:k.legs(-74,m,tab.legs),body:torso+m.nodAt(0,-140,k.at(0,-m.dh,0,aerial(k,-27,-180,38)+dish)+head),prop:(x,y,a)=>k.at(x,y,a,lamp(k,0,-14,0,.95,m.yaw,true,pose==='stuck'?0:1-m.stowed))})};

/* a telescope in three drawers, thick end in front. grip at 0,0; eye end at -26, ext 1 = pulled out. yaw as in lamp; lens = you see the glass */
const scope=(k,x,y,a,ext,yaw)=>{const u=cos(yaw),v=sin(yaw),p=(ext-1)*19,q=2*p,tube=(x0,x1,r,f,e)=>{const A=(x0*u).toFixed(2),Z=x1*u,w=r*v;return k.part(`M${A}${-r}H${Z.toFixed(2)}${w>.3?`A${w.toFixed(2)} ${r} 0 0 1 ${Z.toFixed(2)} ${r}`:`V${r}`}H${A}z`,e,f)},
  end=57+q,g=16*v,f=1+[0,.25,.5][k.lv]*(1-(a>0?k.aimed(a):0)),eye=s=>k.lv?k.at(-26*u*(1-f),0,0,k.scale(f,s)):s; /* by level: bigger, and with a small finder on top; the eye end stays where it is */
 const finder=k.lv<2||u<.4?'':k.at(6*u,-19,0,k.scale(.5,tube(-20,24,8.5,k.tint,99)+tube(20,44,13,k.pale,99)))+k.rod(`M${(16*u).toFixed(1)}-8V-17`,4,'lit');
 return k.at(x,y,a,eye(finder+tube(-26,2,5,k.pale,99)+tube(-28,-22,8,k.pale,99)+tube(-3+p*.2,28+p,8.5,k.pale,99)+tube(22+p,end-8,12.5,k.c,99)+tube(end-9,end,16,k.pale,99)
  +k.lit(oval(end*u,0,g+2.5,16),k.pale)+(g>1.5?P(oval(end*u,0,g*.72,11.5),k.line)+P(oval(end*u,0,g*.58,9.3),k.paper):'')))};

/* 2: a stout lighthouse that never puts its telescope down for long */
const light=(pose,t)=>{const k=kit(t,'watch'),{c,pale,tint,paper,box,line}=k,E=[11,-126,-42],EYE=[20,-153];
 /* the eye end stays at the eye, whichever way the telescope points */
 const aim=(yaw,a)=>[EYE[0]+25*cos(yaw)*cos(a),EYE[1]+25*cos(yaw)*sin(a),a];
 const tab={hip:[0,-44],left:[-32,-108],right:[32,-108],arm:{q:11},armL:{l:[27,26],z:1.1},armR:{l:[25,23],z:1.05},grip:[7,-1],legs:{half:22,reach:27,l:[19,18],q:12,boot:'big'},stow:[-43,-138,-108],holster:[-44,-140,-108,{h:14,to:[10,24]}],
  base:{L:[-52,-62],la:80,R:[50,-62],ra:80,rb:-1,lid:.24,ext:0,yaw:30,big:0},
  work:p=>{const yaw=scan(k,p,30,66),a=scan(k,p,-9,3);return {prop:aim(yaw,a),ra:-62,rb:1,ext:1,yaw,look:scan(k,p,[5,0],[1,1],-.01),lean:scan(k,p,0,-3),shift:0,L:scan(k,p,[-52,-62],[-57,-66]),blink:[.62,.9]}},
  walk:p=>({lean:6+.5*k.wave(p,2,.1),look:[6,0],head:-2-.6*k.wave(p,2,.1),L:p===undefined?[-66,-66]:[-50+13*k.wave(p,1,.25),-62-2.5*k.wave(p,2,.25)],la:p===undefined?115:84-18*k.wave(p,1,.25),rb:.85}),
  hold:{look:[4,0],rb:.85,blink:[.28,.84]},stand:{look:[4,0],blink:[.26,.74]},
  take:{lean:-6,shift:9,head:2,look:[-6,0],L:[-66,-103],lh:'grab',la:-176,lb:-1,R:[46,-64]},
  rest:{bob:2,lean:2,head:6,nod:6,lid:.82,L:[-46,-58],R:[50,-58],la:86,ra:90},
  stuck:{bob:4,lean:9,head:7,nod:4,lid:.5,look:[3,3],prop:[72,-65,90],ra:0,rb:.9,ext:1,yaw:0,L:[-28,-58],la:90,blink:[.14,.6]},
  cheer:p=>({prop:[56,-150+3*k.wave(p,1),-62+6*k.wave(p,1,.2)],ra:-20,rb:1,ext:1,yaw:30,L:[-62,-150+3*k.wave(p,1,.1)],la:-108,lb:-1,lean:-2,head:-3,lid:.06,look:[4,-2],bob:-1}),
  /* the telescope turns to YOU: an enormous eye in the lens, a slow blink; then a sheepish look over the rim. big = the lens */
  antic:p=>({...tab.work(0),blink:[.75,.82],yaw:k.keys(p,[.08,30],[.24,90],[.62,90],[.74,55],[.9,30]),prop:k.keys(p,[.08,aim(30,-9)],[.24,[10,-130,0]],[.62,[10,-130,0]],[.7,[54,-112,0]],[.82,[54,-112,0]],[.9,aim(30,-9)]),ra:k.keys(p,[.08,-62],[.24,-75],[.62,-75],[.7,-10],[.82,-10],[.9,-62]),
   big:k.keys(p,[.2,0],[.31,1,'out'],[.58,1],[.66,0]),look:k.keys(p,[.08,[5,0]],[.31,[0,0]],[.35,[0,0]],[.38,[-5,0]],[.42,[-5,0]],[.45,[5,0]],[.48,[0,0]],[.8,[0,0]],[.84,[-5,-1]],[.9,[5,0]]),lid:k.keys(p,[.1,.24],[.3,.08],[.48,.08],[.515,1],[.53,1],[.57,.08],[.76,.02],[.9,.24]),
   lean:k.keys(p,[.08,0],[.26,2],[.6,2],[.7,-4],[.82,-4],[.9,0]),head:k.keys(p,[.62,0],[.7,-4],[.82,-4],[.9,0]),L:k.keys(p,[.62,[-52,-62]],[.7,[-66,-82]],[.8,[-66,-82]],[.9,[-52,-62]]),la:k.keys(p,[.62,80],[.7,150],[.8,150],[.9,80])})};
 const m=k.play(pose,tab);
 /* a straight tower with one broad stripe winding round it and a door: a lighthouse, not a skirt with hoops */
 const bp='M-34-126H34L38-44H-38z',band=(y,f)=>P(`M-60 ${y+16}L60 ${y-20}V${y+4}L-60 ${y+40}z`,f)+k.cut(`M-60 ${y+16}L60 ${y-20}M-60 ${y+40}L60 ${y+4}`,line,3);
 const body=k.part(bp,E)+k.clip(bp,k.clip(k.litSide(E),band(-112,pale)+band(-62,pale))+k.clip(k.half(18,0),k.cut('M-60-96L60-132M-60-72L60-108M-60-46L60-82M-60-22L60-58',c,2.4)))
  +k.lit('M-18-44V-62A9.500 9.500 0 0 1 1-62V-44z',tint)+C(-3,-55,1.8,line)+k.part(box(-42,-50,84,9,2),10,pale);
 const head=k.part(box(-27,-172,54,42,2),12,pale)+k.eye(3,-152,13.5,{look:m.look,lid:m.lid,iris:.6,pupil:.34,ring:4.5})+k.part(box(-39,-134,78,10,2),10,pale);
 const dome=k.part('M-32-172C-32-194-18-203 0-203S32-194 32-172z',[10,-203,-172])+k.part(box(-37,-176,74,8,2),9,pale)+k.fine(k.cut('M-22-181Q-20-190-12-195',line))+aerial(k,0,-203,16);
 return k.figure(m,tab,{under:k.legs(-46,m,tab.legs),body:body+m.nodAt(0,-128,dome+head),prop:(x,y,a)=>scope(k,x,y,a,m.ext,m.yaw)+(m.big<.01?'':k.at(x,y-35*m.big,0,k.scale(.48+.77*m.big,k.part(k.disc(0,0,33),13,pale)+k.eye(0,0,24,{look:[m.look[0]*1.5,m.look[1]],lid:m.lid,lidCol:c,iris:.62*m.big,pupil:.36*m.big,ring:3.5}))))})};

/* 3, rare: the original, a slim wind-up tin lighthouse on a track: it looks out of its own lamp room */
const wick=(pose,t)=>{const k=kit(t,'watch'),{c,pale,tint,paper,box,line}=k,E=[8,-140,-36];
 const tab={hip:[0,-36],left:[-24,-114],right:[24,-114],arm:{l:[27,26],q:9},grip:[6,-1],board:[80,-102],stow:[25,-134,8],
  base:{L:[-46,-66],la:80,R:[46,-66],ra:80,rb:-1,yaw:0,lid:.1,wind:0,up:0,sw:0,hop:0},
  work:p=>({prop:scan(k,p,[64,-108,-6],[57,-100,2]),ra:scan(k,p,-4,4),yaw:scan(k,p,0,78),rb:.95,look:scan(k,p,[3,0],[-4,0],-.015),lean:scan(k,p,0,-3),head:scan(k,p,0,-3),L:scan(k,p,[-46,-66],[-52,-70]),la:scan(k,p,80,96),wind:p>.53?0:k.keys(p,[.05,0],[.53,360,'lin']),blink:[.62,.9]}),
  walk:p=>({lean:5,look:[4,0],head:-1,L:p===undefined?[-48,-64]:[-43-7*k.wave(p,1,.25),-63-1.5*k.wave(p,2)],la:92,rb:.9,bob:.6*k.wave(p,4)}),
  hold:{rb:.9,blink:[.31,.85]},stand:{blink:[.24,.7]},
  take:{lean:-6,shift:10,head:2,look:[-4,0],L:[-66,-103],lh:'grab',la:-176,lb:-1,R:[36,-66]},
  rest:{lean:2,head:7,nod:4,lid:.8,L:[-42,-62],R:[48,-62],la:88,ra:90},
  stuck:{lean:10,head:9,nod:3,lid:.5,wind:70,prop:[48,-84,62],ra:62,rb:-1,L:[-22,-62],la:90,blink:[.18,.64]},
  cheer:p=>({prop:[72,-142+3*k.wave(p,1),-14+6*k.wave(p,1,.2)],rb:1,L:[-72,-124+3*k.wave(p,1,.1)],la:-160,lb:-1,lean:-1,head:-3,lid:.02,wind:p===undefined?0:360*p}),
  /* overwound: the key races, a jolt, and the lamp room springs out like a jack-in-the-box, far to the side and never high: the window ends just above it. up = the spring, sw = its swing, hop = the whole tower */
  antic:p=>{const hop=k.keys(p,[.38,0],[.42,7,'out'],[.46,0,'in']),on=(x,y,a)=>a===undefined?[x,y-hop]:[x,y-hop,a];return {...tab.work(0),blink:[.83],hop,bob:-hop,wind:p>.46?0:k.keys(p,[.08,0],[.19,180],[.38,1080,'in'],[.45,1260,'out']),
   up:k.keys(p,[.38,0],[.42,2],[.49,34,'out'],[.565,6],[.64,30],[.71,5],[.79,0,'in']),sw:k.keys(p,[.38,0],[.49,42,'out'],[.64,-38],[.74,10],[.79,0]),nod:k.keys(p,[.79,0],[.805,4,'out'],[.85,0]),lean:k.keys(p,[.3,0],[.38,2],[.43,-3,'out'],[.5,-3],[.64,3],[.78,0]),
   prop:on(...k.keys(p,[.38,[64,-108,-6]],[.44,[70,-100,14],'out'],[.7,[70,-100,14]],[.86,[64,-108,-6]])),ra:k.keys(p,[.38,-4],[.44,14,'out'],[.7,14],[.86,-4]),L:on(...k.keys(p,[.36,[-46,-66]],[.43,[-70,-100],'out'],[.7,[-70,-100]],[.84,[-46,-66]])),la:k.keys(p,[.36,80],[.43,185,'out'],[.7,185],[.84,80]),lh:p>.4&&p<.77?'open':'fist',
   look:k.keys(p,[.08,[3,0]],[.14,[-4,0]],[.34,[-4,0]],[.42,[0,0]],[.5,[4,2]],[.57,[0,0]],[.64,[-4,2]],[.72,[0,0]],[.88,[0,0]],[.9,[3,0]]),lid:k.keys(p,[.1,.1],[.3,0],[.76,0],[.8,.6,'in'],[.86,.4],[.9,.1])}}};
 const m=k.play(pose,tab),look={look:m.look,lid:m.lid,lidCol:tint,pie:1,iris:0,pupil:.62};
 const bp='M-18-140H18L37-36H-37z';
 const tower=k.part(bp,E)+k.clip(bp,k.clip(k.litSide(E),B(-60,-88,120,22,pale)+k.cut('M-60-88H60M-60-66H60',line,3))+k.clip(k.half(15,0),k.cut('M0-88H60M0-66H60',c,2.4)))
  +k.lit(k.disc(-3,-108,9),paper)+k.cut('M-3-108L1-113',line,2.6)+k.lit('M-15-36V-49A8 8 0 0 1 1-49V-36z',tint)+k.part(box(-43,-41,86,8,2),9,pale);
 const room=k.key(-23,-169,(m.run||0)/184*360+m.wind,1.05)+k.part(box(-27,-192,54,46,2),12,pale)+k.eye(-10,-170,10.5,look)+k.eye(15,-170,10.5,look)
  +k.part(box(-33,-149,66,10,2),10,pale)+k.part('M-34-190Q-11-199-5-228H5Q11-199 34-190z',[6,-228,-190])+aerial(k,0,-228,12);
 const spring=m.up>.5?k.rod(k.poly([...Array(7)].map((_,i)=>[i%2?11:-11,-136-(m.up+4)*i/6])),5,'lit'):'';
 return k.figure(m,tab,{under:k.at(m.shift,-m.hop,0,k.track(0,112,38,{run:m.run})),body:k.rot(m.sw,0,-138,spring)+tower+k.rot(m.sw,0,-138,m.nodAt(0,-142,k.at(0,-m.up,0,room))),prop:(x,y,a)=>k.at(x,y,a,lamp(k,0,-14,0,.95,m.yaw,true,pose==='stuck'?0:1-m.stowed))})};

CREW.watch=[{name:'Tower',say:'A lookout hut that rolls into place',draw:tower,rig:1,loop:{work:9000,antic:6200},antic:'The lamp runs wild; one tug and it stops'},{name:'Pylon',say:'Long legs, lamp in hand, dish on top',draw:pylon,rig:1,walks:['slim',33],loop:{work:8200,antic:6000},antic:'Frightened by its own light, then waves'},{name:'Beacon',say:'A stout lighthouse with a telescope',draw:light,rig:1,walks:['big',27],loop:{work:8600,antic:6200},antic:'Looks at you with an enormous eye'},{name:'Wick',say:'The first lookout, a tin lighthouse',draw:wick,rig:1,loop:{work:8600,antic:5600},antic:'Overwound: its head pops up on a spring'}];
})();

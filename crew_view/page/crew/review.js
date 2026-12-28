/* REVIEWERS: one big magnifying-glass eye, violet. All eight poses, see MOTION.md. */
(()=>{
const n=v=>(v<0?'':' ')+(+v).toFixed(1);
/* the lens is the head: x,y centre, r outer radius. lid 0..1 = open to shut */
const lens=(k,x,y,r,o={})=>{const {c,pale,paper,line,S}=k,g=r-(o.band||9),[px,py]=o.look||[4,0],i=o.iris||g*.6,R=g-3,edge=v=>`M-60${n(v)}Q0 ${n(v-g*.36)} 60 ${n(v)}`,
  shut=(v,col,rim)=>{if(v<.01)return '';const e=edge(-R-1+v*(2*R+2+g*.2));return P(e+'V-80H-60z',col)+k.cut(e,rim,3.2)}; /* hood = a dark lid that stays; the shutter comes out from under it */
 return k.at(x,y,0,k.part(k.disc(0,0,r-k.LW),'M-90-90H52L0 0 40 90H-90z',c)+C(0,0,g+(S?1.5:.5),line)+C(0,0,R,paper)
  +k.clip(k.disc(0,0,R),C(n(px),n(py),i,c)+C(n(px*1.2),n(py*1.2),i*.56,line)+C(n(px*1.2-i*.24),n(py*1.2-i*.26),i*.19,paper)
   +(o.mark>.02?k.scale(+(1.15*o.mark).toFixed(3),k.lit('M3.8 -18.6L6.3 -5.7L18.9 -2.2L7.4 4.2L7.9 17.3L-1.7 8.3L-14.0 12.8L-8.4 1.0L-16.5 -9.3L-3.5 -7.7z',paper)):'')+(!o.hood||o.lid>o.hood+.01?shut(o.lid,k.tint,line):'')+(o.hood?shut(Math.min(o.lid,o.hood),line,c):''))
  +C(0,0,R,'none',`stroke="${line}" stroke-width="2"`)+k.fine(k.cut(`M${n(-(r-6.500))} 2A${n(r-6.500)} ${n(r-6.500)} 0 0 1 ${n(-(r-6.500)*.55)} ${n(-(r-6.500)*.835)}`,pale,2.4)))};
const brow=(k,x,y,r,a)=>k.at(x,y,a,k.part(`M${-r*.93} ${-r*.62}Q0 ${-r*1.62} ${r*.93} ${-r*.62}L${r*.76} ${-r*.42}Q0 ${-r*1.22} ${-r*.76} ${-r*.42}z`,r*.3,k.tint));

/* by level: nothing, a pile of paperwork beside it, a tower. It stands on the line and comes up out of it, to the right at work and to the left at the desk; hr, hl 0..1 = how far */
const piled=tab=>{const add=(name,own)=>{const was=tab[name];tab[name]=typeof was==='function'?p=>({...was(p),...own}):{...was,...own}};add('base',{hr:0,hl:0});for(const name of ['work','rest','stuck','antic'])add(name,{hr:1});add('check',{hl:1});return tab};
const heap=(k,m)=>{if(!k.lv||k.t.plain)return '';const N=k.lv>1?(k.S?8:11):k.S?3:4,z=k.S?1.38:1;let y=0,s='';
 for(let i=0;i<N;i++){const h=[9,7,10,8][i%4]*z,w=[42,38,40,36][i%4],dx=[0,3,-3,2,-1][i%5]*(k.lv>1?1.4:1);y-=h;s+=k.lit(k.box(dx-w/2,y,w,h,1),[k.c,k.paper,k.tint,k.paper][i%4]);y-=.6}
 const one=(x,up)=>up<.02?'':k.clip(`M${x-40}-140H${x+40}V0H${x-40}z`,k.at(x,(1-up)*(6-y),0,s));return one(110,m.hr)+one(-72,m.hl)};

/* "check", the same for all four: a reader hands over its paper, it goes on the desk, a magnifying glass goes over it line by line, a look at
   whoever brought it, once more over the paper, and it's handed back. Goes with the queue in inspectors.js, which has the same times (CHECK).
   ck = the desk is there, pp = the paper: 0 on the desk, 1 in the hand; pv = the Reviewer has it, gl = the glass: 0 on the desk, 1 in the hand */
const spot=tab=>[tab.right[0]+53,tab.right[1]+10];
const checking=(k,tab,own)=>p=>{p??=.4;const K=(...q)=>k.keys(p,...q),[x,y]=spot(tab),[sx,sy]=tab.right,out=[sx+(tab.arm.l[0]+tab.arm.l[1])-3,sy+6],on=[x-16,y+8],side=[x-18,y+28],
  at=(a,b)=>[x+a-28,y+b+16],scan=[[.27,at(-8,-11)],[.31,at(9,-11)],[.34,at(-8,-2)],[.38,at(9,-2)],[.41,at(-8,8)],[.45,at(9,8)],[.48,at(2,3)],[.6,at(2,3)],[.63,at(-8,-4)],[.68,at(9,-4)],[.71,at(-6,5)],[.75,at(8,5)]],
  see=([q,[a,b]])=>[q,[own.x+(a+28-x)*.28,own.y+(b-16-y)*.22]],up=[own.x+3,own.y-5];
 return {ck:1,R:K([0,out],[.09,out],[.17,on],[.22,side],...scan,[.79,side],[.83,on],[.9,out]),ra:K([.09,8],[.17,20],[.22,-30],[.75,-30],[.83,20],[.9,8]),rb:.7,rh:'fist',
  pp:K([.1,1],[.17,0],[.83,0],[.9,1]),pv:p>=CHECK.take&&p<CHECK.give?1:0,gl:p>.215&&p<.795?1:0,
  look:K([0,up],[.1,up],[.2,see(scan[0])[1]],...scan.slice(0,7).map(see),[.5,up],[.59,up],...scan.slice(8).map(see),[.84,up],[1,up]),
  lean:K([.1,0],[.24,own.lean],[.46,own.lean],[.5,1],[.59,1],[.63,own.lean+1],[.76,own.lean+1],[.85,0]),head:K([.1,0],[.24,10],[.46,10],[.5,-7],[.59,-7],[.63,12],[.76,12],[.85,0]),
  lid:K([.1,own.lid],[.24,own.lid*.4],[.46,own.lid*.4],[.5,own.lid+.12],[.59,own.lid+.12],[.63,own.lid*.4],[.8,own.lid]),blink:[.12,.53,.88],...own.also}};
/* the desk with the paper on it, and the glass, in front of the robot and under its right hand */
const table=(k,tab,m)=>{const up=m.ck||0;if(up<.02)return '';const [x,y]=spot(tab),{line,pale,paper,tint,c,box}=k,s=k.S?1.4:1.3;
 const sheet=m.pv?((v,X,Y)=>k.at(X,Y,-4+10*v,k.scale(s,k.lit(box(-16,-21,32,42,2),paper)+L('M-10-12H2M-10-4H10M-10 4H10M-10 12H6',line,k.S?3.2:2.4)+C(9,-13,4.2,'#d9534a'))))(m.pp,x+(m.R[0]+17-x)*m.pp,y+(m.R[1]-10-y)*m.pp):'';
 const glass=(X,Y,a)=>k.at(X,Y,a,k.rod('M0 0L14-8',6.5,'lit',tint)+C(28,-16,19,line)+C(28,-16,15.5,tint)+C(28,-16,12,paper)+L('M21-19H35M21-12H31',line,k.S?4.4:3.6));
 return k.at(0,(1-up)*40,0,k.clip('M-150-300H200V'+(-(1-up)*40).toFixed(1)+'H-150z',k.rod(`M${x} ${y+30}V-6`,8,'lit')+k.lit(box(x-19,-7,38,6,2),tint)+k.part(box(x-26,y-31,52,63,3),x+8,c)+k.lit(box(x-30,y+29,60,8,2),pale)+sheet+(m.gl?'':glass(x-22,y+34,28))))
  +(m.gl?glass(m.R[0]+2,m.R[1]-1,m.ra+30):'')};

/* 0: a filing desk on castors with a rubber stamp in the left hand, stamping what it has read */
const ledger=(pose,t)=>{const k=kit(t,'review'),{c,pale,tint,paper,box,line}=k,E=[14,-96,-28];
 const stamp=(x,y,h)=>k.at(x,y,0,k.rod(`M0-12V${n(h)}`,6,'lit')+k.part(box(-18,h,36,11,2),5,c)+k.lit(box(-15,h+11,30,5,1),pale)+k.lit(k.disc(0,-15,8),c)); /* grip at 0,0 */
 /* the pile it stamps, standing on the line; up 0..1 like the girder of the builders */
 const pile=up=>up<.02||t.plain?'':k.clip('M-95-60H-40V0H-95z',k.at(-66,(1-up)*36,0,k.lit(box(-16,-12,34,8.4,1),paper)+k.lit(box(-18,-20,34,8,1),tint)+k.lit(box(-15,-27.5,31,7.500,1),paper)));
 const tab={hip:[0,-28],left:[-39,-84],right:[39,-84],arm:{l:[24,22],q:9},armL:{z:.95},stow:[0,-60,0],
  base:{L:[-58,-46],la:80,R:[56,-46],ra:80,rb:-1,lb:1,lid:0,st:0,job:0,ex:4,nx:-9,br:-4,hx:-29,mk:0,sr:0,sf:0},
  work:p=>({st:1,job:1,la:180,lb:-1,L:k.keys(p,[.1,[-59,-63]],[.21,[-60,-99]],[.29,[-60,-101]],[.314,[-59,-63],'in'],[.335,[-59,-67],'out'],[.365,[-59,-63]]),lean:k.keys(p,[.1,0],[.24,1.5],[.29,1.5],[.314,-3,'in'],[.42,-3],[.55,0]),
   look:k.keys(p,[.03,[4,1]],[.11,[-9,8]],[.43,[-9,8]],[.54,[4,1]]),ex:k.keys(p,[.03,4],[.13,-7],[.43,-7],[.56,4]),nx:k.keys(p,[.03,-9],[.13,-15],[.43,-15],[.56,-9]),head:k.keys(p,[.03,0],[.13,-9],[.29,-9],[.314,-6,'in'],[.43,-6],[.56,0]),br:k.keys(p,[.03,-4],[.13,-8],[.43,-8],[.56,-4]),blink:[.45,.8]}),
  walk:p=>({lean:4,shift:-9,ex:12,nx:-1,head:6,br:5,look:[10,1],L:p===undefined?[-64,-50]:[-60-7*k.wave(p,1,.25),-50],la:p===undefined?95:95+8*k.wave(p,1,.25),bob:.6*k.wave(p,4)}),
  hold:{look:[7,3],ex:6,nx:-7,blink:[.33,.88]},stand:{look:[4,1],blink:[.24,.7]},
  take:{hx:31,lean:-4,shift:13,ex:-8,nx:5,head:-6,br:-6,look:[-10,3],L:[-63,-101],lh:'grab',la:-172,lb:-1,R:[58,-44]},
  rest:{nod:11,head:8,br:9,lid:.8,look:[3,6],L:[-54,-42],R:[54,-41],la:88,ra:90},
  stuck:{st:1,lean:-9,shift:4,bob:2,head:-9,nod:8,ex:-4,nx:-15,br:10,lid:.42,look:[-4,8],L:[-56,-36],la:180,R:[42,-46],ra:92,blink:[.2,.66]},
  /* stamps its own eye: a star, nothing that could mean passed or failed. mk = the star on the glass, sr = turn of the stamp, sf = the stamp is in front (it changes while it is clear of the desk) */
  antic:p=>{const K=(...q)=>k.keys(p,...q),sr=K([.1,0],[.22,-30],[.31,-60],[.355,-115,'in'],[.4,-115],[.5,-40],[.64,0]);return {st:1,job:1,sr,la:180+sr,lb:-1,sf:p>.2&&p<.56?1:0,mk:p>.37&&p<.76?1:0,L:K([.08,[-59,-63]],[.2,[-76,-88]],[.31,[-80,-112]],[.355,[-46,-126],'in'],[.4,[-46,-126]],[.47,[-78,-108]],[.55,[-76,-88]],[.66,[-59,-63]]),
   ex:K([.18,4],[.3,-20],[.4,-20],[.5,8],[.84,8],[.9,4]),nx:K([.18,-9],[.3,-24],[.4,-24],[.5,-8],[.9,-9]),nod:K([.18,0],[.3,26],[.4,26],[.5,0]),head:K([.18,0],[.3,-6],[.355,-6],[.38,4,'out'],[.5,5],[.66,5],[.84,0]),br:K([.18,-4],[.3,-9],[.355,-9],[.38,6],[.5,-10],[.66,-10],[.8,-4]),lean:K([.2,0],[.31,-3],[.4,-3],[.52,0]),
   look:K([.06,[4,1]],[.14,[-10,8]],[.3,[-9,9]],[.38,[0,0]],[.84,[0,0]],[.9,[4,1]]),lid:K([.352,0],[.37,1,'in'],[.42,1],[.49,0],[.56,0],[.575,1],[.585,1],[.61,0],[.71,0],[.75,1],[.78,1],[.84,0])}},
  check:p=>checking(k,tab,{x:8,y:6,lean:9,lid:.16,also:{st:0,job:0,ex:8,nx:-6,br:-8}})(p),
  cheer:p=>({st:1,lid:0,la:180,lb:-1,L:[-62,-122+3*k.wave(p,1,.1)],R:[62,-122+3*k.wave(p,1)],ra:-70,rh:'open',rb:1,lean:-2,br:-9,look:[4,-3]})};
 const m=k.play(pose,piled(tab)),b=1-k.keys(m.st,[0,1],[1,0]),home=m.J([m.hx,-131]);
 const gear=[-28,28].map(x=>k.part(box(x-7,-36,14,16,1),x<0?99:-99,pale)+k.wheel(x,15,{side:x<0?'lit':'dark',spokes:2,turn:k.spin(m.run,15,2)})).join('');
 const desk=k.part(box(-39,-98,78,68,3),E)+k.part(box(-30,-86,60,17,2),14,tint)+C(0,-77.500,3.4,line)
  +k.plate(box(-30,-63,48,7,2),c)+P('M-25-60H13V-37L6.700-33 .300-37-6-33-12.300-37-18.700-33-25-37z',paper)+k.checks(-21,-50,k.S?1:2,k.S?1.15:.9)+k.rivets(E,[-33,-37],[33,-37])
  +k.part(box(-47,-106,94,10,2),14,pale)+k.fine(k.cut('M-40-101H-16'));
 const y=-134+m.nod,ny=-124+m.nod*.5,neck=k.lit(box(-10,-116,20,9,2),pale)+k.rod(k.poly([[0,-115],[m.nx,ny],[m.ex,y]]),7,'lit')+k.joint([m.nx,ny],6);
 const head=k.rot(m.head,m.ex,y,lens(k,m.ex,y-38,44,{look:m.look,iris:20,lid:m.lid,mark:m.mk})+brow(k,m.ex,y-38,44,m.br));
 /* the stamp is behind the desk, so it slides out of sight without a change of layer; only the antic brings it in front */
 const g=m.sr?k.turn([-7,-4],m.sr,[0,0]):[-7,-4],sx=home[0]+(m.L[0]+g[0]-home[0])*b,sy=home[1]+(m.L[1]+g[1]-home[1])*b,st=()=>k.rot(m.sr,sx,sy,stamp(sx,sy,6+10*b)),front=m.sf>.5;
 return heap(k,m)+pile(m.job)+k.figure(m,tab,{under:(front?'':st())+k.at(m.shift,0,0,gear),body:desk+neck+head+(front?k.rot(-m.lean,...tab.hip,k.at(-m.shift,-m.bob,0,st())):''),prop:()=>'',front:()=>table(k,tab,m)})};

/* 1: tall and upright, level lid, not easily impressed: reads the sheet line by line */
const proof=(pose,t)=>{const k=kit(t,'review'),{c,pale,tint,paper,box,line}=k,E=[11,-136,-70],SH=[72,-114,7],UP=[72,-133,2];
 const tab={hip:[0,-70],left:[-31,-123],right:[30,-123],arm:{l:[28,27],q:10},legs:{half:18,reach:34,l:[32,31],q:11,boot:'boot'},grip:[17,-12],stow:[0,-102,0],
  base:{L:[-42,-76],la:70,R:[45,-76],ra:80,rb:-1,lid:.28,ex:4,zoom:0},
  work:p=>({prop:k.keys(p,[.05,SH],[.17,UP],[.42,UP],[.55,SH]),rb:.6,L:k.keys(p,[.05,[-37,-80]],[.17,[-42,-82]],[.42,[-42,-82]],[.55,[-37,-80]]),la:20,lean:k.keys(p,[.05,0],[.17,3],[.42,3],[.55,0]),head:k.keys(p,[.05,0],[.17,5],[.42,5],[.55,0]),ex:k.keys(p,[.05,4],[.17,7],[.42,7],[.55,4]),
   look:k.keys(p,[.05,[5,1]],[.15,[9,-7]],[.2,[9,-7]],[.38,[9,8]],[.44,[9,8]],[.54,[5,1]]),lid:k.keys(p,[.05,.28],[.17,.2],[.38,.32],[.44,.32],[.55,.28]),blink:[.6,.86]}),
  walk:p=>({lean:6+.5*k.wave(p,2,.1),ex:9,look:[10,1],L:p===undefined?[-52,-78]:[-40+15*k.wave(p,1,.25),-77-2*k.wave(p,2,.25)],la:p===undefined?100:92+16*k.wave(p,1,.25),rb:.85}),
  hold:{look:[6,3],rb:.85,blink:[.4,.93]},stand:{look:[5,1],blink:[.3,.62]},
  take:{lean:-7,ex:-7,shift:4,look:[-9,2],L:[-62,-103],lh:'grab',la:-174,lb:-1,R:[46,-78],ra:100},
  rest:{bob:3,lean:3,head:9,nod:6,lid:.82,look:[4,6],L:[-36,-72],R:[46,-70],la:88,ra:90},
  stuck:{bob:7,lean:9,head:10,nod:5,lid:.46,look:[4,9],L:[-22,-68],la:88,prop:[64,-49,4],ra:92,rb:-.7,blink:[.24,.7]},
  /* bends towards you until its eye fills the view, blinks once, is not impressed. zoom = how near */
  antic:p=>{const K=(...q)=>k.keys(p,...q);return {prop:K([.08,SH],[.2,[80,-94,10]],[.76,[80,-94,10]],[.9,SH]),rb:K([.08,.6],[.2,.3],[.76,.3],[.9,.6]),L:K([.08,[-37,-80]],[.24,[-46,-80]],[.76,[-46,-80]],[.9,[-37,-80]]),la:K([.08,20],[.24,60],[.76,60],[.9,20]),
   look:K([.08,[5,1]],[.13,[5,1]],[.18,[0,0]],[.66,[0,0]],[.7,[-9,-2]],[.76,[-9,-2]],[.84,[5,1]]),lid:K([.12,.28],[.18,0],[.44,0],[.49,1],[.53,1],[.59,.5],[.76,.5],[.88,.28]),zoom:K([.22,0],[.38,1,'soft'],[.68,1],[.82,0]),head:K([.22,0],[.38,-4],[.68,-4],[.82,0]),ex:K([.2,4],[.36,0],[.7,0],[.84,4])}},
  check:p=>checking(k,tab,{x:8,y:7,lean:12,lid:.28,also:{ex:10}})(p),
  cheer:p=>({prop:[76,-172+3*k.wave(p,1),6+4*k.wave(p,1,.2)],rb:1,L:[-62,-166+3*k.wave(p,1,.1)],la:-105,lb:-1,lean:-2,head:-4,lid:.12,look:[5,-3],bob:-1})};
 const m=k.play(pose,piled(tab));
 const torso=k.part(box(-31,-136,62,66,4),E)+k.lit(box(-21,-128,31,13,2),tint)+k.cut('M-12-121.500H1',line,3.4)+k.lit(box(-21,-106,36,26,2),paper)+L('M-12-93l6 7 12-14',line,4)+k.rivets(E,[-25,-75],[25,-75],[25,-129]);
 const ex=m.ex,head=k.rod(k.poly([[0,-134],[ex*.6,-146]]),12,'lit')+m.nodAt(ex*.6,-142,(s=>m.zoom>.001?k.at(ex,-146,0,k.scale(+(1+.52*m.zoom).toFixed(3),k.at(-ex,146,0,s))):s)(k.lit(box(ex-11,-220,22,9,2),c)+lens(k,ex,-176,40,{look:m.look,iris:16+3*m.zoom,lid:m.lid})));
 const sheet=(x,y,r)=>k.at(x,y,r,k.lit(box(-17,-23,34,46,2),paper)+k.checks(-12,-9,k.S?2:3,.95));
 return heap(k,m)+k.figure(m,tab,{under:k.legs(-72,m,tab.legs),body:torso+head,prop:sheet,front:()=>table(k,tab,m)})};

/* 2: the glass itself: a huge lens whose handle is the body. It bends over the strip and pulls it past */
const loupe=(pose,t)=>{const k=kit(t,'review'),{c,pale,tint,paper,box,line}=k,E=[5,-99,-47],LO=[62,-79,-4],HI=[66,-90,-4];
 const tab={hip:[0,-50],left:[-17,-91],right:[17,-91],arm:{l:[24,23],q:9},legs:{half:16,reach:25,at:8,l:[20,20],q:10,boot:'boot'},board:[80,-97],grip:[27.3,-5.3],stow:[0,-72,0],
  base:{lh:'fist',L:[-30,-52],la:75,R:[34,-52],ra:80,rb:-1,lid:.3},
  work:p=>({prop:k.keys(p,[.07,LO],[.18,[62,-72,-4]],[.38,HI],[.44,HI],[.57,LO]),ra:80,rb:-.8,L:k.keys(p,[.05,[-22,-61]],[.18,[-28,-62]],[.42,[-28,-62]],[.56,[-22,-61]]),la:25,lean:k.keys(p,[.05,0],[.18,7],[.41,7],[.56,0]),shift:k.keys(p,[.05,0],[.18,-6],[.41,-6],[.56,0]),head:k.keys(p,[.05,0],[.18,7],[.41,7],[.56,0]),
   look:k.keys(p,[.04,[5,0]],[.15,[11,9]],[.41,[11,9]],[.53,[5,0]]),lid:k.keys(p,[.05,.3],[.18,.2],[.41,.2],[.55,.3]),blink:[.64,.92]}),
  walk:p=>({lean:7+.5*k.wave(p,2,.1),head:4,look:[13,1],lh:'claw',L:p===undefined?[-50,-56]:[-36+13*k.wave(p,1,.25),-54-2*k.wave(p,2,.25)],la:p===undefined?135:100+22*k.wave(p,1,.25),rb:.9}),
  hold:{look:[8,3],rb:.9,blink:[.28,.82]},stand:{look:[5,0],blink:[.38,.9]},
  take:{lean:-7,head:-3,look:[-13,2],L:[-61,-98],lh:'grab',la:-172,lb:-1,R:[38,-56],ra:100},
  rest:{bob:3,lean:2,head:8,nod:4,lid:.82,look:[4,7],L:[-24,-47],R:[31,-46],la:88,ra:90},
  stuck:{bob:4,lean:8,head:9,nod:3,lid:.48,look:[5,10],L:[-14,-46],la:88,prop:[56,-34,2],ra:84,rb:-.8,blink:[.17,.72]},
  /* its pupil comes loose, drops and rolls round the glass like a marble, twice; the robot leans after it */
  antic:p=>{const K=(...q)=>k.keys(p,...q),v=K([.22,90],[.27,125],[.33,60],[.58,-560,'io'],[.65,-655],[.71,-612],[.77,-630])*Math.PI/180,r=K([.08,0],[.13,0],[.18,17,'in'],[.8,17],[.87,0]),x=r*Math.cos(v),y=r*Math.sin(v),w=K([.2,0],[.3,1],[.7,1],[.82,0]);
   return {prop:LO,ra:80,rb:-.8,L:K([.1,[-22,-61]],[.24,[-38,-70]],[.76,[-38,-70]],[.88,[-22,-61]]),la:K([.1,25],[.24,120],[.76,120],[.88,25]),look:[K([.08,5],[.18,0],[.8,0],[.87,5])+x,y],lean:w*x*.38,head:w*x*.5,lid:K([.08,.3],[.15,.02],[.77,.02],[.8,1],[.83,1],[.89,.3])}},
  check:p=>checking(k,tab,{x:9,y:8,lean:12,lid:.3,also:{}})(p),
  cheer:p=>({prop:[74,-108+3*k.wave(p,1),-4+4*k.wave(p,1,.2)],ra:-30,rb:1,L:[-60,-106+3*k.wave(p,1,.1)],la:-125,lb:-1,lean:-2,head:-5,lid:.12,look:[4,-4],bob:-1})};
 const m=k.play(pose,piled(tab));
 const body=k.at(0,-7,0,k.part('M-15-94H15L24-58V-48L16-40H-16L-24-48V-58z',[5,-92,-40])+k.fine(k.both(E,x=>k.cut('M-17-60H17M-17-52H17',x)))+k.part(box(-18,-104,36,12,3),4,pale)+k.fine(k.cut('M-13-98H-3')));
 const head=lens(k,0,-155,47,{band:10,look:m.look,iris:17,lid:m.lid,hood:.3});
 const strip=(x,y,r)=>k.at(x,y,r,k.lit('M-15-30H15V28L10 23 5 28 0 23-5 28-10 23-15 28z',paper)+k.checks(-10,-14,k.S?2:3,.86));
 return heap(k,m)+k.figure(m,tab,{under:k.legs(-50,m,tab.legs),body:body+m.nodAt(0,-105,head),prop:strip,front:()=>table(k,tab,m)})};

/* 3, rare: the original, a wind-up tin box camera on slim legs. It holds the sheet up, takes its picture, and the key winds the film on */
const camera=(pose,t)=>{const k=kit(t,'review'),{c,pale,tint,paper,box,line}=k,E=[19,-186,-82],SH=[81,-112,7],UP=[81,-130,3];
 const tab={hip:[0,-80],left:[-42,-104],right:[42,-104],arm:{l:[23,22],q:9},legs:{half:19,reach:35,l:[37,36],q:8,boot:'slim'},grip:[17,-12],stow:[0,-128,0],
  base:{L:[-59,-68],la:80,R:[59,-68],ra:80,rb:-1,lid:.16,ex:3,wind:0,pic:0},
  work:p=>({prop:k.keys(p,[.05,SH],[.16,UP],[.42,UP],[.55,SH]),rb:1,L:k.keys(p,[.05,[-59,-68]],[.17,[-64,-74]],[.42,[-64,-74]],[.55,[-59,-68]]),la:k.keys(p,[.05,80],[.17,100],[.42,100],[.55,80]),lean:k.keys(p,[.05,0],[.17,4],[.42,4],[.55,0]),ex:k.keys(p,[.05,3],[.16,6],[.42,6],[.55,3]),
   look:k.keys(p,[.05,[5,0]],[.15,[9,-1]],[.42,[9,-1]],[.54,[5,0]]),lid:k.keys(p,[.23,.16],[.243,1,'in'],[.262,1],[.29,.16,'out']),wind:k.keys(p,[.3,0],[.42,180],[.42,0]),blink:[.66,.9]}),
  walk:p=>({lean:6+.5*k.wave(p,2,.1),ex:6,look:[8,0],L:p===undefined?[-66,-72]:[-55+11*k.wave(p,1,.25),-68-2*k.wave(p,2,.25)],la:p===undefined?105:92+14*k.wave(p,1,.25),rb:.85}),
  hold:{look:[7,2],ex:5,rb:.85,blink:[.36,.9]},stand:{look:[5,0],blink:[.27,.66]},
  take:{lean:-6,shift:6,ex:-6,look:[-9,2],L:[-61,-103],lh:'grab',la:-174,lb:-1,R:[56,-66],ra:95},
  rest:{bob:6,lean:3,lid:.8,look:[4,6],L:[-54,-60],R:[59,-60],la:88,ra:90},
  stuck:{bob:10,lean:10,lid:.5,look:[5,9],wind:70,L:[-32,-55],la:88,prop:[76,-62,8],ra:88,rb:-.8,blink:[.2,.68]},
  /* overwound: the key whirls, a jolt, the shutter rattles, and out of the slot comes a picture of itself. It has a look and takes it back. pic = how far out */
  antic:p=>{const K=(...q)=>k.keys(p,...q),bob=K([.1,0],[.33,6],[.355,-3,'in'],[.39,-22,'out'],[.43,0,'in'],[.455,5,'out'],[.52,0]),up=Math.max(0,-bob);return {prop:K([.1,SH],[.33,[80,-108,7]],[.39,[84,-122,-2],'out'],[.5,[88,-108,10]],[.78,[88,-108,10]],[.9,SH]),rb:1,L:K([.1,[-59,-68]],[.33,[-55,-64]],[.39,[-82,-92],'out'],[.5,[-64,-72]],[.9,[-59,-68]]),la:K([.33,80],[.39,140,'out'],[.52,95],[.9,80]),bob,fr:[17,up,0],fl:[-23,up,0],
   wind:K([.08,0],[.38,900,'in'],[.38,0],[.77,0],[.88,-180],[.88,0]),lid:K([.33,.16],[.37,0],[.4,0],[.415,1],[.43,0],[.45,0],[.465,1],[.48,0],[.5,0],[.515,1],[.53,0],[.68,0],[.71,1],[.73,1],[.77,.16]),pic:K([.53,0],[.62,1.08,'out'],[.65,1],[.77,1],[.88,0]),
   look:K([.1,[5,0]],[.18,[-9,0]],[.34,[-9,0]],[.4,[0,0]],[.54,[0,0]],[.61,[2,11]],[.78,[2,11]],[.88,[5,0]]),ex:K([.54,3],[.62,4],[.78,4],[.88,3])}},
  check:p=>checking(k,tab,{x:7,y:5,lean:8,lid:.16,also:{ex:5}})(p),
  cheer:p=>({prop:[79,-150+3*k.wave(p,1),6+4*k.wave(p,1,.2)],rb:1,L:[-79,-98+3*k.wave(p,1,.1)],la:176,lb:-1,lean:-1,lid:.06,look:[4,-4],bob:-1,wind:p===undefined?0:360*p})};
 const m=k.play(pose,piled(tab)),ex=m.ex;
 const body=k.key(-40,-160,(m.run||0)/184*360+m.wind,1.05)
  +k.lit(k.disc(-22,-194,6),c)+k.part(box(-8,-205,34,20,3),12,pale)+k.plate(box(-1,-199,14,8,1),k.rim)
  +k.part(box(-42,-186,84,104,5),E)+k.part(box(-46,-188,92,10,3),19,pale)
  +k.plate(box(-26,-95,52,5,1),c)+k.rivets(E,[-36,-171],[36,-171],[-36,-89],[36,-89]);
 const lens=k.part(k.disc(ex,-137,34),ex+12,pale)+k.fine([0,60,120,180,240,300].map(a=>{const q=k.turn([ex+30,-137],a+30,[ex,-137]);return C(q[0].toFixed(1),q[1].toFixed(1),1.7,q[0]<ex+12?line:pale)}).join(''))
  +k.eye(ex*1.2,-137,24.5,{pie:1,iris:0,pupil:.62,look:m.look,lid:m.lid,lidCol:tint,ring:3.6});
 const sheet=(x,y,r)=>k.at(x,y,r,k.lit(box(-17,-23,34,46,2),paper)+k.checks(-12,-9,k.S?2:3,.95));
 const pic=m.pic>.01?k.clip('M-40-91H40V0H-40z',k.at(0,-91-44*(1-m.pic),0,k.lit(box(-19,-6,38,46,1.5),paper)+k.lit(k.disc(0,18,11.5),c)+C(0,18,6.5,line)+P('M0 18L3 5 12 12z',c))):'';
 return heap(k,m)+k.figure(m,tab,{under:k.legs(-84,m,tab.legs),body:body+pic+lens,prop:sheet,front:()=>table(k,tab,m)})};

CREW.review=[{name:'Ledger',say:'A rolling desk with a rubber stamp',draw:ledger,rig:1,loop:{antic:5500},antic:'Stamps its own eye by mistake'},{name:'Proof',say:'Tall, patient, hard to impress',draw:proof,rig:1,walks:['boot',34],loop:{antic:5500},antic:'Takes a very close look at you'},{name:'Loupe',say:'All lens, on two short legs',draw:loupe,rig:1,walks:['boot',25],loop:{antic:5500},antic:'Its pupil rolls round the glass'},{name:'Shutter',say:'The first reviewer, an old box camera',draw:camera,rig:1,walks:['slim',35],loop:{antic:5500},antic:'Overwound, it snaps a picture of itself'}];
})();

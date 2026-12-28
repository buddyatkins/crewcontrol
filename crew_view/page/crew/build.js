/* BUILDERS: hard hat, hammer, green. All eight poses; the example for MOTION.md. */
(()=>{
/* grip at 0,0, head up */
/* by level: a hammer, a big one with two faces, a rocket. The right side strikes, so the rocket burns on the left: burn 0 = out (on the back), 1 = lit, 2 = also flares up with the blow. x of the striking face stays where it was while it strikes: only upright is the handle longer */
const rocket=(k,a,burn)=>{const g=((a+180)%360+360)%360-180,push=Math.max(0,Math.min(1,(g-8)/30))*Math.max(0,Math.min(1,(150-g)/30)),z=(.62+.5*push*Math.max(0,burn-1))*Math.min(1,burn)*(1+.09*k.wave(k.t.phase,22));
 return (z<.05||Math.abs(g)>(burn>1?150:60)?'':k.at(-30,-78,0,k.scale(+z.toFixed(3),k.lit('M2-14C-12-22-30-21-44-13C-40-9-37-7-33-6C-46-5-58-2-70 3C-56 6-45 8-34 8C-37 11-40 13-43 16C-28 22-12 21 2 14z',k.tint)+k.lit('M2-7C-12-11-24-7-36 1C-24 7-12 10 2 7z',k.paper))))
  +k.part('M-20-90L-33-98V-58L-20-66z',99,k.c)+k.part(k.box(-22,-94,44,32,6),2,k.pale)+k.cut('M-11-93V-63',k.line,3)+k.lit(k.disc(3,-78,7),k.tint)+k.part(k.box(17,-98,13,40,2),-99,k.c)};
const hammer=(k,x,y,a,z=1,burn=1)=>{const v=k.lv,f=[1,1.42,1.6][v],w=k.aimed(a),low=Math.max(0,Math.min(1,(Math.abs(a)%360-110)/50)),up=[0,16,32][v]*(1-w);
 const face=q=>k.part(k.box(q,-96,13,36,2),q<0?99:-99,k.c),head=v===2?rocket(k,a,burn):v?k.part(k.box(-24,-92,48,28,1),0,k.pale)+k.lit(k.box(-7,-92,14,28,0),k.tint)+face(-35)+face(22):k.part(k.box(-22,-92,40,28,1),0,k.pale)+k.part('M18-92H22L29-85V-71L22-64H18z',-99,k.pale)+k.part(k.box(-34,-96,13,36,2),99,k.c)+k.fine(k.cut('M-14-85H-4'));
 return k.at(x,y,a,k.scale(z,k.rod(`M0 14V${v?(-64-up).toFixed(1):-64}`,[5,6,7][v],'lit')+(v?k.at([0,-12,-19][v]*w,-70-up+[0,10,15][v]*low,0,k.scale(f,k.at(0,70,0,head))):head)))};

/* t.plain = a portrait: nothing beside the robot. The work: a length of girder with a bolt in it, standing on the line. up 0..1 = rises from the line, hit = the bolt gives a little */
const girder=(k,x,up,hit=0)=>up<.02||k.t.plain?'':k.clip(`M${x-40}-90H${x+40}V0H${x-40}z`,k.at(x,(1-up)*66,0,k.rod(`M0 ${-48+hit}V-36`,6,'lit')+k.lit(k.box(-8.5,-51+hit,17,7,1.5),k.c)+k.part('M-17-36H17V-27.500H6V-12H17V-3.600H-17V-12H-6V-27.500H-17z',1,k.pale)));
/* the blow, in loop time: still, wind up, strike, spring back, settle, look at it, lift again; then a long pause */
const beat=p=>p===undefined?p:p*5/3; /* the blow is written for a loop of 4.2 s; the rest is pause */
const blow=(k,p,up,back,hit,mid,out)=>{const off=[hit[0]-1,hit[1]-11,hit[2]-13];return k.keys(p,[.05,up],[.17,back],...(out?[[.19,out,'in'],[.208,hit,'lin']]:[[.205,hit,'in']]),[.24,off,'out'],[.285,hit],[.38,hit],...(mid?[[.47,mid,'in'],[.58,up,'out']]:[[.56,up]]))};
const peg=(k,p)=>k.keys(p,[.2,0],[.21,3,'lin'],[.5,3],[.7,0]);

/* antics. soar: the hammer in the air from grip A to grip B, turning about its middle, c above the grip; top = the highest that middle gets. v 0..1 */
const soar=(k,v,A,B,top,c=40)=>{const mid=q=>{const r=k.turn([0,-c],q[2],[0,0]);return [q[0]+r[0],q[1]+r[1]]},a=mid(A),b=mid(B),u=Math.sqrt(a[1]-top),w=Math.sqrt(b[1]-top),t=u/(u+w),y=v<t?top+(1-v/t)**2*u*u:top+((v-t)/(1-t))**2*w*w,g=A[2]+(B[2]-A[2])*v,r=k.turn([0,-c],g,[0,0]);return [a[0]+(b[0]-a[0])*v-r[0],y-r[1],g]};
/* thrown at r, caught at c: up = the keys before, down = the keys after, fly = where the hammer is between, wait = the empty hand */
const toss=(k,p=0,g,up,down,r,c,wait,fly)=>{const hand=q=>{const o=k.turn([-g[0],-g[1]],q[2],[0,0]);return [q[0]+o[0],q[1]+o[1]]},A=up[up.length-1][1],B=down[0][1],air=p>r&&p<c,prop=p<=r?k.keys(p,...up):air?fly(p):k.keys(p,...down);
 return {prop,R:air?k.keys(p,[r,hand(A)],[r+(c-r)*.45,wait],[c,hand(B)]):hand(prop),ra:air?k.keys(p,[r,A[2]],[r+.03,-60],[c-.03,-60],[c,B[2]]):prop[2],rh:air?'open':'fist'}};
const puff=(k,x,y,r)=>r<1?'':k.lit(k.disc(x,y,+r.toFixed(1)));
const spring=(k,y0,y1)=>y0-y1<3?'':k.rod('M'+[...Array(7)].map((_,i)=>`${i%2?8:-8} ${(y0+(y1-y0)*i/6).toFixed(1)}`).join('L'),3,'lit');

/* 0: squat, one solid block on tracks */
const dozer=(pose,t)=>{const k=kit(t,'build'),{c,pale,paper,box,line}=k,E=[10,-128,-36],UP=[65,-122,2],HIT=[20,-77,88];
 const tab={hip:[0,-38],left:[-47,-98],right:[46,-96],arm:{l:[25,24],q:10},armR:{z:1.05},board:[80,-109],stow:[-34,-76,-24],holster:[-72,-135,-24],
  base:{lh:'claw',L:[-61,-58],la:75,R:[60,-56],ra:80,rb:-1,lid:.3,job:0,peg:0,hat:0},
  work:(q,p=beat(q))=>({prop:blow(k,p,UP,[60,-126,-16],HIT,[70,-80,44],[80,-82,46]),rb:k.keys(p,[.17,1],[.19,0,'in'],[.208,-1,'out'],[.38,-1],[.56,1]),lean:blow(k,p,[0],[-2.5],[4])[0],L:k.keys(p,[.05,[-62,-60]],[.17,[-65,-60]],[.205,[-58,-62]],[.38,[-58,-62]],[.55,[-62,-60]]),
   look:k.keys(p,[.05,[2,0]],[.12,[4,1]],[.5,[4,1]],[.62,[2,0]]),lid:.3,job:1,peg:peg(k,p),blink:[.32,.62,.93]}),
  walk:p=>({lean:5,look:[4,0],L:p===undefined?[-74,-62]:[-68-6*k.wave(p,1,.25),-61-1.5*k.wave(p,2)],la:100,rb:.8,bob:.6*k.wave(p,4)}),
  hold:{rb:.8,blink:[.3,.86]},stand:{blink:[.2,.7]},
  take:{lean:-6,shift:6,L:[-72,-103],lh:'grab',la:-176,lb:-1,R:[54,-54]},
  rest:{hat:13,lid:.75,L:[-57,-52],R:[57,-50],la:85,ra:90},
  stuck:{lean:7,hat:4,lid:.42,L:[-44,-50],la:88,prop:[74,-84,178],ra:0,blink:[.15,.62]},
  cheer:p=>({prop:[67,-138+3*k.wave(p,1),4+5*k.wave(p,1,.2)],L:[-74,-136+3*k.wave(p,1,.1)],la:-110,lb:-1,rb:1,lean:-2,hat:-3,lid:.12}),
  /* up goes the hammer, down on its own hat. Not a word about it */
  antic:p=>({...toss(k,p,[5,-1],[[.08,UP],[.15,[63,-108,6]],[.2,[66,-130,0],'in']],[[.47,[66,-128,2]],[.51,[65,-112,6],'out'],[.6,UP]],.2,.47,[62,-112],p=>p<.35?soar(k,(p-.2)/.15,[66,-130,0],[66,-212,-450],-222):soar(k,(p-.35)/.12,[66,-212,-450],[66,-128,-718],-221)),rb:1,job:1,
   hat:k.keys(p,[.345,0],[.365,29,'in'],[.4,26],[.67,26],[.75,-3],[.79,0]),bob:k.keys(p,[.345,0],[.37,4,'in'],[.42,0]),look:k.keys(p,[.14,[2,0]],[.2,[1,-2]],[.34,[1,-2]],[.5,[-4,0]],[.82,[-4,0]],[.88,[2,0]]),lid:k.keys(p,[.38,.3],[.5,.5],[.82,.5],[.88,.3]),
   L:k.keys(p,[.54,[-62,-60]],[.6,[-73,-84]],[.655,[-62,-105]],[.74,[-64,-131]],[.79,[-74,-104]],[.89,[-62,-60]]),la:k.keys(p,[.54,75],[.65,-20],[.75,-20],[.89,75]),lb:k.keys(p,[.54,1],[.6,.2],[.65,-1],[.76,-1],[.84,1])})};
 const m=k.play(pose,tab),look={look:m.look,lid:m.lid};
 const body=k.part('M-42-130H42L48-62 43-38H-43L-48-62z',E)
  +k.plate('M-35-118H35V-72L30-67H-30L-35-72z',k.rim)
  +k.slot(-16,-105,21,16,look)+k.slot(16,-105,21,16,look)
  +k.teeth(0,-81,54,17,5)
  +k.hazard(-43,-59,86,13)+k.rivets(E,[-39,-64],[39,-64]);
 const hat=k.part('M-45-134C-46-163-28-178 0-178S46-163 45-134z',[12,-178,-134])+k.cut('M-15-175V-136',line,4)+k.cut('M25-172V-136',c,3)
  +k.part(box(-56,-139,112,10,3),10,pale)+k.fine(k.cut('M-48-134H-16'));
 return girder(k,88,m.job,m.peg)+k.figure(m,tab,{under:k.track(0,134,40,{run:m.run}),body:body+k.at(0,m.hat,0,hat),prop:(x,y,a)=>hammer(k,x,y,a,.9,(pose==='work'||pose==='job'?2:1)*(1-(m.stowed||0)))})};

/* 1: broad shoulders on two short legs, easy smile */
const rivet=(pose,t)=>{const k=kit(t,'build'),{c,pale,tint,box,line}=k,E=[13,-138,-58],UP=[67,-135,2],HIT=[21,-79,88];
 const tab={hip:[0,-58],left:[-49,-123],right:[46,-122],arm:{l:[28,27],q:12.5},armL:{z:1.18},armR:{z:1.12,q:11.5},grip:[6,-2],legs:{half:22,reach:32,l:[25,24],q:12,boot:'big'},stow:[-22,-94,-30],holster:[-64,-147,-30],
  base:{L:[-56,-72],la:70,R:[56,-71],ra:75,rb:-1,lid:.2,job:0,peg:0,wink:0},
  work:(q,p=beat(q))=>({prop:blow(k,p,UP,[60,-143,-20],HIT,[80,-104,42],[86,-122,34]),rb:k.keys(p,[.17,.75],[.19,0,'in'],[.208,-1,'out'],[.38,-1],[.56,.75]),lean:blow(k,p,[0],[-3],[7])[0],head:blow(k,p,[0],[2],[-1])[0],bob:blow(k,p,[0],[-1],[4])[0],
   L:k.keys(p,[.05,[-53,-72]],[.17,[-58,-74]],[.205,[-46,-73]],[.38,[-46,-73]],[.55,[-53,-72]]),la:55,look:k.keys(p,[.05,[2,0]],[.12,[3,2]],[.5,[3,2]],[.62,[2,0]]),job:1,peg:peg(k,p),blink:[.35,.7]}),
  walk:p=>({lean:6+.6*k.wave(p,2,.1),shift:-13,look:[3,0],head:-2-.8*k.wave(p,2,.1),L:p===undefined?[-71,-74]:[-54+17*k.wave(p,1,.25),-73-3*k.wave(p,2,.25)],la:p===undefined?75:82-22*k.wave(p,1,.25),rb:.85}),
  hold:{rb:.85,blink:[.36,.9]},stand:{blink:[.28,.76]},
  take:{lean:-5,shift:10,head:2,L:[-66,-103],lh:'grab',la:-176,lb:-1,R:[52,-72]},
  rest:{bob:3,lean:3,head:9,nod:7,lid:.85,L:[-50,-68],R:[56,-66],la:85,ra:88},
  stuck:{bob:5,lean:9,head:8,nod:3,lid:.5,L:[-34,-66],la:88,prop:[74,-83,178],ra:-2,blink:[.18,.66]},
  cheer:p=>({prop:[67,-172+3*k.wave(p,1),3+5*k.wave(p,1,.2)],L:[-73,-166+3*k.wave(p,1,.1)],la:-105,lb:-1,lean:-2,head:-3,rb:1,lid:.05,bob:-1}),
  /* two turns in the air, caught without looking, and a wink */
  antic:p=>({...toss(k,p,[6,-2],[[.08,UP],[.16,[66,-94,10]],[.21,[68,-119,0],'in']],[[.43,[68,-117,0]],[.47,[66,-96,10],'out'],[.57,UP]],.21,.43,[62,-100],p=>soar(k,(p-.21)/.22,[68,-119,0],[68,-117,720],-206)),rb:.75,job:1,
   bob:k.keys(p,[.08,0],[.16,6],[.21,-2,'in'],[.27,0],[.42,0],[.47,6],[.57,0]),look:k.keys(p,[.1,[2,0]],[.17,[2,-2]],[.21,[2,-2]],[.26,[-1.5,1]],[.72,[-1.5,1]],[.79,[2,0]]),wink:k.keys(p,[.59,0],[.62,1],[.68,1],[.71,0]),head:k.keys(p,[.21,0],[.28,-6],[.42,-6],[.55,0],[.6,8],[.7,8],[.79,0]),
   L:k.keys(p,[.08,[-53,-72]],[.16,[-58,-76]],[.27,[-50,-77]],[.72,[-50,-77]],[.82,[-53,-72]]),la:k.keys(p,[.16,55],[.27,15],[.72,15],[.82,55])})};
 const m=k.play(pose,tab),look={look:m.look,iris:0,pupil:.5,lid:m.lid};
 const torso=k.part('M-45-138H45Q53-138 51-129L35-58H-35L-51-129Q-53-138-45-138z',E)
  +k.lit(box(-25,-124,42,32,3),tint)+[-15,-4,7].map(x=>k.cut(`M${x}-117V-99`,line,4.4)).join('')
  +k.plate('M-38-75H38L35-58H-35z',c)+k.lit(box(-8,-72,16,11,2),pale)+k.rivets(E,[-28,-82],[-14,-82],[28,-82]);
 const head=k.part(box(-23,-174,46,38,5),9,pale)+k.eye(-10,-158,7.500,{...look,lid:m.lid+(1-m.lid)*m.wink})+k.eye(12,-158,7.500,look)+k.both(9,x=>k.smile(3,-145,20,x),pale);
 const hat=k.part('M-31-172C-32-198-18-208 1-208S33-198 32-172z',[14,-208,-172])+k.lit('M-6-210H6V-174H-6z',tint)+k.part(box(-37,-174,80,9,4),12,pale)+k.fine(k.cut('M-24-184Q-22-194-15-199',line,2.6));
 return girder(k,88,m.job,m.peg)+k.figure(m,tab,{under:k.legs(-62,m,tab.legs),body:torso+m.nodAt(0,-140,head+hat),prop:(x,y,a)=>hammer(k,x,y,a,.86,(pose==='work'||pose==='job'?2:1)*(1-(m.stowed||0)))})};

/* 2: tall and slim, a pressure cylinder with a peaked helmet, on a three-cornered track */
const piston=(pose,t)=>{const k=kit(t,'build'),{c,pale,tint,box,line}=k,E=[7,-148,-80],UP=[64,-138,2],HIT=[20,-81,88];
 const tab={hip:[0,-54],left:[-32,-134],right:[32,-134],arm:{l:[28,26],q:9,r:11},board:[80,-104],grip:[6,-1],stow:[-28,-96,-24],holster:[-65,-154,-24,{to:[14,38]}],
  base:{lh:'claw',L:[-46,-86],la:80,R:[46,-85],ra:80,rb:-1,job:0,peg:0,up:0,hat:0,hiss:0},
  work:(q,p=beat(q))=>({prop:blow(k,p,UP,[56,-144,-20],HIT,[70,-108,42],[74,-122,34]),rb:k.keys(p,[.17,.8],[.19,0,'in'],[.208,-.9,'out'],[.38,-.9],[.56,.8]),lean:blow(k,p,[0],[-4],[9])[0],head:blow(k,p,[0],[2],[-2])[0],
   L:k.keys(p,[.05,[-48,-84]],[.17,[-54,-86]],[.205,[-36,-86]],[.38,[-36,-86]],[.55,[-48,-84]]),look:k.keys(p,[.05,[1,0]],[.12,[2,0]],[.5,[2,0]],[.62,[1,0]]),job:1,peg:peg(k,p),blink:[.33,.6,.88]}),
  walk:p=>({lean:6,shift:-8,look:[2,0],head:-1,L:p===undefined?[-66,-88]:[-58-8*k.wave(p,1,.25),-86-2*k.wave(p,2)],la:100,rb:.9,bob:.6*k.wave(p,4)}),
  hold:{look:[1,0],rb:.9,blink:[.25,.8]},stand:{look:[1,0],blink:[.33,.88]},
  take:{lean:-8,shift:8,head:3,look:[-2,0],L:[-66,-103],lh:'grab',la:-176,lb:-1,R:[34,-84]},
  rest:{lean:3,bob:6,head:10,nod:6,lid:.8,look:[1,0],L:[-40,-76],R:[48,-74],la:88,ra:90},
  stuck:{bob:5,lean:12,head:9,nod:3,lid:.45,look:[1,0],L:[-20,-78],la:90,prop:[74,-86,178],ra:0,blink:[.2,.7]},
  cheer:p=>({prop:[58,-172+3*k.wave(p,1),3+5*k.wave(p,1,.2)],L:[-56,-176+3*k.wave(p,1,.1)],la:-105,lb:-1,lean:-2,head:-4,rb:1,look:[1,0]}),
  /* pumps itself up, notch by notch, takes in the view, and lets the air out */
  antic:(p,u=k.keys(p,[.1,0],[.14,17],[.21,17],[.25,34],[.32,34],[.36,52],[.62,52],[.67,-7,'in'],[.73,2],[.79,0]))=>({up:u,bob:-u,prop:[UP[0],UP[1]-u+k.keys(p,[.62,0],[.66,-6],[.72,7],[.79,0]),k.keys(p,[.62,2],[.68,-12],[.74,10],[.81,2])],rb:.8,job:1,
   L:k.keys(p,[.08,[-48,-84]],[.36,[-54,-82]],[.62,[-54,-82]],[.67,[-66,-122]],[.76,[-50,-82]],[.82,[-48,-84]]).map((v,i)=>i?v-u:v),lb:k.keys(p,[.62,1],[.66,-.4],[.75,1]),la:k.keys(p,[.62,80],[.67,210],[.77,80]),
   look:k.keys(p,[.36,[1,0]],[.4,[-2,0]],[.46,[-2,0]],[.49,[2,2]],[.6,[2,2]],[.72,[-2,1]],[.83,[-2,1]],[.88,[1,0]]),head:k.keys(p,[.37,0],[.41,-7],[.46,-7],[.51,10],[.6,10],[.67,-3],[.76,0]),lid:k.keys(p,[.64,.25],[.67,0],[.74,0],[.78,.5],[.84,.5],[.88,.25]),hat:k.keys(p,[.62,0],[.665,-26],[.72,3,'in'],[.76,0]),hiss:k.keys(p,[.63,0],[.86,1,'lin'],[.861,0,'lin'])})};
 const m=k.play(pose,tab),look={look:m.look,pw:4.600,lid:m.lid>.26?m.lid:0};
 const tube=m.up<1?'':k.at(m.shift,0,0,k.part(box(-6,-62-m.up,12,m.up+14,1),1,pale)),hiss=m.hiss<=0||m.hiss>=1?'':[-1,1].map(s=>[0,.14,.3].map(d=>{const v=Math.min(1,Math.max(0,(m.hiss-d)/.6));return puff(k,s*(16+46*v),-62-20*v,(15-12*d)*Math.sin(Math.PI*v))}).join('')).join('');
 const waist=k.part(box(-10,-84,20,32,2),2,pale)+k.both(2,x=>k.cut('M-10-72H10M-10-64H10',x,2.6),k.rim);
 const torso=k.part(box(-26,-148,52,68,9),E)+k.teeth(0,-123,38,18,4)+k.fine(k.both(E,x=>k.cut('M-17-101H17M-17-93H17',x)));
 const head=k.part(box(-7,-158,14,14,1),2,pale)+k.part(box(-18,-190,36,34,3),0,pale)+k.slot(-8,-171,10,15,look)+k.slot(9,-171,10,15,look);
 const cap=k.part('M-23-187V-198C-23-210-13-216 0-216S23-210 23-198V-187z',[7,-216,-187])+k.cut('M-10-213V-189',line,3.4)+k.part('M-25-190H32L41-181H-25z',7,pale)+k.fine(k.cut('M-19-185.500H-3'));
 return girder(k,88,m.job,m.peg)+k.figure(m,tab,{under:tube+m.body(waist)+hiss+k.at(m.shift,0,0,k.triTrack(114,58,{run:m.run})),body:torso+m.nodAt(0,-152,head+k.at(0,m.hat,0,cap)),prop:(x,y,a)=>hammer(k,x,y,a,.88,(pose==='work'||pose==='job'?2:1)*(1-(m.stowed||0)))})};

/* 3, rare: the first model, the wind-up tin robot of the toy shop. The hammer hangs over the far shoulder, so the key at the back of the head stays free */
const tinker=(pose,t)=>{const k=kit(t,'build'),{c,pale,tint,paper,box,line,S}=k,E=[12,-132,-60],UP=[67,-133,2],HIT=[21,-79,88];
 const tab={hip:[0,-58],left:[-47,-112],right:[46,-114],arm:{l:[27,26],q:12},armL:{z:1.12},armR:{z:1.1,l:[26,25],q:11.5},grip:[6,-2],legs:{half:24,reach:25,l:[25,24],q:15,boot:'big',lift:6},stow:[13,-112,27],
  base:{L:[-56,-66],la:75,R:[56,-66],ra:80,rb:-1,lid:.13,job:0,peg:0,dial:-40,wind:0,hat:[0,0]},
  work:(q,p=beat(q))=>({prop:blow(k,p,UP,[60,-141,-20],HIT,[80,-104,42],[86,-120,34]),rb:k.keys(p,[.17,.6],[.19,0,'in'],[.215,-.7,'out'],[.38,-.7],[.56,.6]),lean:blow(k,p,[0],[-3],[7])[0],head:blow(k,p,[0],[2],[-2])[0],bob:blow(k,p,[0],[-1],[4])[0],
   L:k.keys(p,[.05,[-55,-66]],[.17,[-60,-68]],[.205,[-49,-67]],[.38,[-49,-67]],[.55,[-55,-66]]),la:62,look:k.keys(p,[.05,[2,0]],[.12,[3,2]],[.5,[3,2]],[.62,[2,0]]),dial:k.keys(p,[.05,-40],[.17,-60],[.205,45,'in'],[.38,45],[.56,-40]),wind:p>.56?0:k.keys(p,[.24,0],[.56,180]),job:1,peg:peg(k,p),blink:[.38,.74]}),
  walk:p=>({lean:5+.8*k.wave(p,2,.1),shift:-6,look:[3,0],head:-2,dial:20,L:p===undefined?[-68,-70]:[-57+11*k.wave(p,1,.25),-67-2*k.wave(p,2,.25)],la:p===undefined?85:85-14*k.wave(p,1,.25),rb:.6}),
  hold:{rb:.6,blink:[.32,.88]},stand:{blink:[.25,.72]},
  take:{lean:-5,shift:8,head:2,L:[-66,-99],lh:'grab',la:-176,lb:-1},
  rest:{bob:3,lean:3,head:7,nod:5,lid:.83,dial:-80,L:[-50,-61],R:[57,-61],la:86,ra:90},
  stuck:{bob:6,lean:10,head:9,nod:5,lid:.52,dial:-80,L:[-36,-61],la:88,prop:[74,-83,178],ra:-2,wind:70,blink:[.21,.69]},
  cheer:p=>({prop:[67,-160+3*k.wave(p,1),3+5*k.wave(p,1,.2)],L:[-89,-124+3*k.wave(p,1,.1)],la:-125,lh:'open',lb:-1,lean:-2,head:-3,rb:1,lid:.05,bob:-1,dial:50,wind:p===undefined?0:360*p}),
  /* wound up too far: the key races, a jolt, and the hat goes up on its spring */
  antic:(p,j=k.keys(p,[.38,0],[.43,11,'out'],[.49,0,'in']),b=k.keys(p,[.35,0],[.38,8],[.43,-11,'out'],[.49,0,'in'],[.52,6,'out'],[.58,0]))=>({fr:[22,j,0],fl:[-28,j,0],bob:b,prop:[UP[0],UP[1]+b,k.keys(p,[.37,2],[.43,12],[.52,-6],[.6,2])],rb:.6,job:1,
   wind:p>.88?0:k.keys(p,[.08,0],[.38,1440,'in'],[.6,1980,'out']),dial:k.keys(p,[.08,-40],[.37,110,'in'],[.44,140],[.52,-70],[.6,-20],[.68,-40]),hat:k.keys(p,[.38,[0,0]],[.43,[-15,-4],'in'],[.5,[-38,-6],'out'],[.56,[-10,12]],[.6,[-26,-6]],[.64,[-2,10]],[.68,[-11,4]],[.72,[0,9]],[.81,[0,9]],[.86,[0,0]]),
   L:k.keys(p,[.2,[-55,-66]],[.36,[-62,-70]],[.43,[-86,-140]],[.5,[-86,-112]],[.62,[-55,-66]]),la:k.keys(p,[.36,62],[.43,230],[.5,190],[.62,62]),lb:k.keys(p,[.36,1],[.4,-.3],[.52,-.3],[.6,1]),
   look:k.keys(p,[.1,[2,0]],[.16,[-4,0]],[.34,[-4,0]],[.44,[1,-4]],[.66,[1,-4]],[.72,[-1.5,2]],[.82,[-1.5,2]],[.87,[2,0]]),lid:k.keys(p,[.1,.13],[.2,0],[.68,0],[.74,.36],[.81,.36],[.86,.13]),head:k.keys(p,[.72,0],[.77,6],[.81,6],[.84,-6],[.88,0])})};
 const m=k.play(pose,tab);
 const torso=k.part(box(-40,-132,80,74,3),E)+k.plate('M-40-76H40V-58H-40z',c)+(S?'':[-32,-16,0,16,32].map(x=>C(x,-67,2.3,pale)).join(''))
  +C(-14,-105,18,line)+C(-14,-105,14.5,paper)+k.rot(m.dial,-14,-103,L('M-14-103V-114',line,S?4.6:3.4))+C(-14,-103,3.6,line)
  +k.lit(box(15,-120,15,30,2),tint)+[-112,-105,-98].map(y=>k.cut(`M18.500 ${y}H26.500`,line,3)).join('');
 const head=k.key(-26,-160,(m.run||0)/184*360+m.wind,1.12)+k.dark(box(24,-169,12,18,2),c)+k.part(box(-9,-142,18,14,1),2,pale)+k.part(box(-29,-184,58,44,3),8,pale)
  +[-12,13].map(x=>k.eye(x,-166,10,{pie:1,iris:0,pupil:.62,look:m.look,lid:m.lid,lidCol:c})).join('')+k.both(8,x=>k.smile(2,-149,26,x,3.5),pale);
 const hat=k.part('M-24-184V-193Q-24-208-9-208H9Q24-208 24-193V-184z',9)+k.lit('M-6-212H6V-186H-6z',tint)+k.part(box(-31,-187,70,8,2),10,pale);
 return girder(k,88,m.job,m.peg)+k.figure(m,tab,{under:k.legs(-62,m,tab.legs),body:m.nodAt(0,-134,spring(k,-182,-184+m.hat[0])+head+k.at(0,m.hat[0],0,k.rot(m.hat[1],0,-184,hat)))+torso,prop:(x,y,a)=>hammer(k,x,y,a,.86,(pose==='work'||pose==='job'?2:1)*(1-(m.stowed||0)))})};

CREW.build=[{name:'Dozer',say:'Low, wide and on tracks',draw:dozer,rig:1,antic:'Drops the hammer on its own hat',loop:{antic:6000}},{name:'Rivet',say:'Big shoulders, walks to work',draw:rivet,rig:1,walks:['big',32],antic:'Spins the hammer, catches it and winks'},{name:'Piston',say:'Tall and slim on a climbing track',draw:piston,rig:1,antic:'Pumps itself up and lets the air out',loop:{antic:6000}},{name:'Tinker',say:'The first builder, wound up and ready',draw:tinker,rig:1,walks:['big',25],antic:'Overwound: the hat goes up on a spring',loop:{antic:6000}}];
})();

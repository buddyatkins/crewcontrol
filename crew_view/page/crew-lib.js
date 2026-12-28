/* CREW LIB: one robot style, two modes. Light falls from the left. Feet at 0,0, up is negative.
   Every part comes from kit(t,kind); see STYLE.md. Only colour roles change between modes, never geometry. */
const KINDS=['owner','design','plan','manage','build','fresh','review','release','watch'];
const NAME={owner:'Product Owner',design:'Designer',plan:'Architect',manage:'Project Manager',build:'Builder',fresh:'Fresh builder',review:'Reviewer',release:'Release',watch:'Monitor'};
const CREW={};
const MARK={red:'#b4483f',ok:'#2b6f5b'}; /* on the clipboard; its paper is pale in both modes */
const ROLL=184,STEP=small=>small?16:11.5; /* wheels and tracks: units per loop, a whole number of tread plates */
const PAUSE=2600; /* ms of stillness the player adds after every work loop; tables are written without it */
const LOOP={work:7000,walk:0,hold:6800,take:0,stand:7600,rest:0,stuck:6800,cheer:1500,antic:5000,check:7000}; /* ms per loop; 0 = no loop of its own (walk goes by distance) */
const CHECK={take:.1,give:.9}; /* when the Reviewer takes a paper and gives it back, in parts of its `check` loop. The one who brings it goes by the same clock */
/* who runs a robot: their mark is the joint of its near shoulder. 24 by 24. t.ai = one of these names; without it the joint is plain */
const LOGO={claude:'m4.7144 15.9555 4.7174-2.6471.079-.2307-.079-.1275h-.2307l-.7893-.0486-2.6956-.0729-2.3375-.0971-2.2646-.1214-.5707-.1215-.5343-.7042.0546-.3522.4797-.3218.686.0608 1.5179.1032 2.2767.1578 1.6514.0972 2.4468.255h.3886l.0546-.1579-.1336-.0971-.1032-.0972L6.973 9.8356l-2.55-1.6879-1.3356-.9714-.7225-.4918-.3643-.4614-.1578-1.0078.6557-.7225.8803.0607.2246.0607.8925.686 1.9064 1.4754 2.4893 1.8336.3643.3035.1457-.1032.0182-.0728-.164-.2733-1.3539-2.4467-1.445-2.4893-.6435-1.032-.17-.6194c-.0607-.255-.1032-.4674-.1032-.7285L6.287.1335 6.6997 0l.9957.1336.419.3642.6192 1.4147 1.0018 2.2282 1.5543 3.0296.4553.8985.2429.8318.091.255h.1579v-.1457l.1275-1.706.2368-2.0947.2307-2.6957.0789-.7589.3764-.9107.7468-.4918.5828.2793.4797.686-.0668.4433-.2853 1.8517-.5586 2.9021-.3643 1.9429h.2125l.2429-.2429.9835-1.3053 1.6514-2.0643.7286-.8196.85-.9046.5464-.4311h1.0321l.759 1.1293-.34 1.1657-1.0625 1.3478-.8804 1.1414-1.2628 1.7-.7893 1.36.0729.1093.1882-.0183 2.8535-.607 1.5421-.2794 1.8396-.3157.8318.3886.091.3946-.3278.8075-1.967.4857-2.3072.4614-3.4364.8136-.0425.0304.0486.0607 1.5482.1457.6618.0364h1.621l3.0175.2247.7892.522.4736.6376-.079.4857-1.2142.6193-1.6393-.3886-3.825-.9107-1.3113-.3279h-.1822v.1093l1.0929 1.0686 2.0035 1.8092 2.5075 2.3314.1275.5768-.3218.4554-.34-.0486-2.2039-1.6575-.85-.7468-1.9246-1.621h-.1275v.17l.4432.6496 2.3436 3.5214.1214 1.0807-.17.3521-.6071.2125-.6679-.1214-1.3721-1.9246L14.38 17.959l-1.1414-1.9428-.1397.079-.674 7.2552-.3156.3703-.7286.2793-.6071-.4614-.3218-.7468.3218-1.4753.3886-1.9246.3157-1.53.2853-1.9004.17-.6314-.0121-.0425-.1397.0182-1.4328 1.9672-2.1796 2.9446-1.7243 1.8456-.4128.164-.7164-.3704.0667-.6618.4008-.5889 2.386-3.0357 1.4389-1.882.929-1.0868-.0062-.1579h-.0546l-6.3385 4.1164-1.1293.1457-.4857-.4554.0608-.7467.2307-.2429 1.9064-1.3114Z',codex:'M22.2819 9.8211a5.9847 5.9847 0 0 0-.5157-4.9108 6.0462 6.0462 0 0 0-6.5098-2.9A6.0651 6.0651 0 0 0 4.9807 4.1818a5.9847 5.9847 0 0 0-3.9977 2.9 6.0462 6.0462 0 0 0 .7427 7.0966 5.98 5.98 0 0 0 .511 4.9107 6.051 6.051 0 0 0 6.5146 2.9001A5.9847 5.9847 0 0 0 13.2599 24a6.0557 6.0557 0 0 0 5.7718-4.2058 5.9894 5.9894 0 0 0 3.9977-2.9001 6.0557 6.0557 0 0 0-.7475-7.0729zm-9.022 12.6081a4.4755 4.4755 0 0 1-2.8764-1.0408l.1419-.0804 4.7783-2.7582a.7948.7948 0 0 0 .3927-.6813v-6.7369l2.02 1.1686a.071.071 0 0 1 .038.052v5.5826a4.504 4.504 0 0 1-4.4945 4.4944zm-9.6607-4.1254a4.4708 4.4708 0 0 1-.5346-3.0137l.142.0852 4.783 2.7582a.7712.7712 0 0 0 .7806 0l5.8428-3.3685v2.3324a.0804.0804 0 0 1-.0332.0615L9.74 19.9502a4.4992 4.4992 0 0 1-6.1408-1.6464zM2.3408 7.8956a4.485 4.485 0 0 1 2.3655-1.9728V11.6a.7664.7664 0 0 0 .3879.6765l5.8144 3.3543-2.0201 1.1685a.0757.0757 0 0 1-.071 0l-4.8303-2.7865A4.504 4.504 0 0 1 2.3408 7.872zm16.5963 3.8558L13.1038 8.364 15.1192 7.2a.0757.0757 0 0 1 .071 0l4.8303 2.7913a4.4944 4.4944 0 0 1-.6765 8.1042v-5.6772a.79.79 0 0 0-.407-.667zm2.0107-3.0231l-.142-.0852-4.7735-2.7818a.7759.7759 0 0 0-.7854 0L9.409 9.2297V6.8974a.0662.0662 0 0 1 .0284-.0615l4.8303-2.7866a4.4992 4.4992 0 0 1 6.6802 4.66zM8.3065 12.863l-2.02-1.1638a.0804.0804 0 0 1-.038-.0567V6.0742a4.4992 4.4992 0 0 1 7.3757-3.4537l-.142.0805L8.704 5.459a.7948.7948 0 0 0-.3927.6813zm1.0976-2.3654l2.602-1.4998 2.6069 1.4998v2.9994l-2.5974 1.4997-2.6067-1.4997Z'};
const THEMES={
 light:{mode:'light',small:false,
  bg:'#f7f9fb',ink:'#242b3c',ink2:'#586178',amber:'#875603',amberLine:'#e0b052',go:'#2b6f5b',track:'#242b3c',trackTodo:'#a6afc0',back:'#7d69b0',btn:'#e2b659',btnText:'#242b3c',
  line:'#242b3c',pale:'#e3e8ee',paper:'#fdfdfc',rim:'#98a2b5',limb:'#98a2b5',frame:'#e3e8ee',halo:'none',
  c:{owner:'#74476e',design:'#bd6c87',plan:'#6189bd',manage:'#a67c5c',build:'#4a917b',fresh:'#979d48',review:'#8973ba',release:'#45909f',watch:'#7b88a4'},
  tint:{owner:'#bfa0bb',design:'#e3b7c6',plan:'#afc6e3',manage:'#d8bfab',build:'#9dcbbd',fresh:'#cbd094',review:'#c7bbe2',release:'#a0cdd6',watch:'#c0c8d7'}},
 dark:{mode:'dark',small:false,
  bg:'#292a2f',ink:'#e6e2d8',ink2:'#aba79d',amber:'#e0a243',amberLine:'#e0a243',go:'#7fb8a3',track:'#dedad0',trackTodo:'#74757d',back:'#9282c0',btn:'#e0a243',btnText:'#121214',
  line:'#0b0b0e',pale:'#dedad0',paper:'#ebe7de',rim:'#a19d94',limb:'#a19d94',frame:'#dedad0',halo:'none',
  c:{owner:'#8a5c84',design:'#b86e88',plan:'#6789b4',manage:'#aa8160',build:'#52917b',fresh:'#999f54',review:'#8b7aba',release:'#4e8d9d',watch:'#8290a8'},
  tint:{owner:'#bd9db9',design:'#d6a5b5',plan:'#a3bad6',manage:'#cfb096',build:'#92c0ae',fresh:'#c4c98e',review:'#beb2dd',release:'#92c0ca',watch:'#b6becd'}}};

/* raw marks */
const P=(d,f,x='')=>`<path d="${d}" fill="${f}" ${x}/>`,
 L=(d,c,w=3,x='')=>`<path d="${d}" fill="none" stroke="${c}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round" ${x}/>`,
 C=(x,y,r,f,k='')=>`<circle cx="${x}" cy="${y}" r="${r}" fill="${f}" ${k}/>`,
 B=(x,y,w,h,f,r=0,k='')=>`<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${f}" ${k}/>`,
 QM=(x,y,s,c)=>`<g transform="translate(${x} ${y}) scale(${CREW_FLIP?-s+' '+s:s})">${L('M-7-5a7.500 7.500 0 1 1 10.500 7c-2.500 1.200-3.500 2.500-3.500 5',c,4.6)}${C(0,14.5,2.9,c)}</g>`;

let CREW_UID=0,CREW_FLIP=false; /* only makes clip ids unique; the robot now being drawn travels left */
const CREW_SEEN={short:null,joints:{},board:null,grab:null,state:null}; /* where the last drawing had its clipboard, its grabbing hand, and its joints: read by the player */
/* flip: the player mirrors the whole picture, so the kit mirrors the light first and it still falls from the left */
const kit=(t,kind)=>{
 const F=CREW_FLIP=!!t.flip,swap=s=>F?(s==='dark'?'lit':'dark'):s;
 const S=!!t.small,I=t.line,c=t.c[kind],tint=t.tint[kind],pale=t.pale,paper=t.paper,LW=S?4.8:3.6,RW=S?3.2:2.2,halo=t.halo==='bg'?t.bg:t.halo;
 const lv=t.level||0; /* how strong its model is, 0 1 2: the better the tool it holds. 0 is the tool as it always was */
 const n=v=>+(+v).toFixed(2),rad=a=>a*Math.PI/180,sj='stroke-linejoin="round"',sc='stroke-linecap="round"';
 /* ---- geometry */
 const at=(x,y,a,s)=>`<g transform="translate(${n(x)} ${n(y)})${a?` rotate(${n(a)})`:''}">${s}</g>`;
 const rot=(a,x,y,s)=>a?`<g transform="rotate(${n(a)} ${n(x)} ${n(y)})">${s}</g>`:s;
 const scale=(z,s)=>`<g transform="scale(${z})">${s}</g>`;
 const turn=(p,a,o)=>{const k=Math.cos(rad(a)),s=Math.sin(rad(a)),x=p[0]-o[0],y=p[1]-o[1];return [o[0]+x*k-y*s,o[1]+x*s+y*k]};
 const box=(x,y,w,h,r=2)=>`M${n(x+r)} ${n(y)}h${n(w-2*r)}a${r} ${r} 0 0 1 ${r} ${r}v${n(h-2*r)}a${r} ${r} 0 0 1 ${-r} ${r}h${n(2*r-w)}a${r} ${r} 0 0 1 ${-r} ${-r}v${n(2*r-h)}a${r} ${r} 0 0 1 ${r} ${-r}z`;
 const disc=(x,y,r)=>`M${n(x-r)} ${n(y)}a${r} ${r} 0 1 0 ${2*r} 0a${r} ${r} 0 1 0 ${-2*r} 0z`;
 const poly=p=>'M'+p.map(q=>n(q[0])+' '+n(q[1])).join('L');
 const clip=(d,s)=>{const id='cw'+t.mode[0]+(S?'s':'')+(++CREW_UID);return `<clipPath id="${id}"><path d="${d}"/></clipPath><g clip-path="url(#${id})">${s}</g>`};
 const half=(x,left)=>{if(F){x=-x;left=!left}return left?`M-400-400H${n(x)}V200H-400z`:`M${n(x)}-400H400V200H${n(x)}z`};
 /* the lit side: a number is a straight edge at that x, [x,y0,y1] is a cut-tooth edge, a path string is the lit area itself */
 const litSide=e=>{if(typeof e==='string')return e;if(!Array.isArray(e))return half(e,1);let [x,a,b,h=9,w=8]=e;if(S){h*=1.6;w*=1.35}const m=Math.max(1,Math.round((b-a)/h)),s=(b-a)/m,g=F?-1:1;let d=`M${-400*g}-400H${n(g*(x-w/2))}V${n(a)}`;for(let i=0;i<m;i++)d+=`L${n(g*(x+w/2))} ${n(a+s*(i+.5))}L${n(g*(x-w/2))} ${n(a+s*(i+1))}`;return d+`V200H${-400*g}z`};
 const edgeX=e=>Array.isArray(e)?e[0]:e,isLit=(x,e)=>F?x>-edgeX(e):x<edgeX(e);
 const lights=(e,s)=>F&&typeof e==='string'?`<g transform="scale(-1 1)">${clip(e,`<g transform="scale(-1 1)">${s}</g>`)}</g>`:clip(litSide(e),s);
 /* ---- surfaces */
 const hal=(d,w)=>halo==='none'?'':P(d,halo,`stroke="${halo}" stroke-width="${w}" ${sj}`);
 const part=(d,e=0,fill=c,o={})=>(o.halo?hal(d,2*LW+5):'')+P(d,I,`stroke="${I}" stroke-width="${2*LW}" ${sj}`)+P(d,I,`stroke="${o.rim||(fill===c||fill===tint?c:t.rim)}" stroke-width="${RW}" ${sj}`)+lights(e,P(d,fill,`stroke="${fill}" stroke-width="${RW}" ${sj}`));
 const lit=(d,fill=pale,o={})=>(o.halo?hal(d,2*LW+5):'')+P(d,fill,`stroke="${I}" stroke-width="${2*LW}" ${sj} paint-order="stroke"`);
 const dark=(d,rim=t.limb,o={})=>(o.halo===false?'':hal(d,2*LW+5))+P(d,I,`stroke="${I}" stroke-width="${2*LW}" ${sj}`)+P(d,I,`stroke="${rim}" stroke-width="${RW}" ${sj}`);
 const plate=(d,rim=t.rim)=>P(d,I,`stroke="${rim}" stroke-width="${RW}" ${sj}`);
 /* a stroked rod, same three layers. side: 'lit' | 'dark' */
 const rod=(d,q,side='lit',col)=>{const s=(k,w)=>`<path d="${d}" fill="none" stroke="${k}" stroke-width="${n(w)}" ${sj} ${sc}/>`;
  return side==='lit'?s(I,q+2*LW)+s(col||pale,q):(halo==='none'?'':s(halo,q+2*LW+5))+s(I,q+2*LW)+s(col||t.limb,q+RW)+s(I,q-RW)};
 /* ---- marks */
 const fine=s=>S?'':s;
 const cut=(d,col=I,q=2.6)=>`<path d="${d}" fill="none" stroke="${col}" stroke-width="${S?q*1.4:q}" ${sj}/>`;
 const both=(e,fn,shade=c,gap=Array.isArray(e)?7:0)=>clip(half(edgeX(e)-gap,1),fn(I))+clip(half(edgeX(e)+gap,0),fn(shade));
 const rivets=(e,...q)=>S?'':q.map(([x,y])=>C(x,y,2.1,isLit(x,e)?I:pale)).join('');
 const patch=(x,y,a=0,z=1)=>S?'':at(x,y,a,scale(z,lit(box(-8,-6,16,12,1.5),tint)+[[-5,-3],[5,-3],[-5,3],[5,3]].map(([p,q])=>C(p,q,1.3,I)).join('')));
 const hazard=(x,y,w,h)=>B(x-1.5,y-1.5,w+3,h+3,I)+clip(box(x,y,w,h,.5),[...Array(Math.ceil(w/(S?26:19))+1)].map((_,i)=>{const s=S?26:19,k=x-h*.7+i*s;return P(`M${n(k)} ${n(y+h)}l${n(h*.7)} ${-h}h${n(s*.52)}l${n(-h*.7)} ${h}z`,c)}).join(''));
 const checks=(x,y,rows=2,z=1,col=I)=>at(F?x+25*z:x,y,0,scale(F?-z+' '+z:z,[...Array(rows)].map((_,i)=>L(`M0 ${i*12}l3 3.500 5.500-8`,col,S?3.4:2.7)+cut(`M13 ${i*12-1}H25`,col,2.8)).join('')));
 /* ---- faces */
 const eye=(x,y,r,o={})=>{const [dx,dy]=o.look||[r*.22,0],lid=o.lid||0,ir=o.iris??.62,pu=o.pupil??.36,ring=o.ring??(S?3.6:2.8);
  return C(x,y,r+ring,I)+C(x,y,r,paper)+clip(disc(x,y,r),(ir?C(n(x+dx),n(y+dy),n(r*ir),o.col||c):'')+C(n(x+dx*1.25),n(y+dy*1.25),n(r*pu),I)+(o.pie?P(poly([[x+dx*1.25,y+dy*1.25],[x+dx*1.25+r*.35,y+dy*1.25-r*1.1],[x+dx*1.25+r*1.1,y+dy*1.25-r*.5]])+'z',paper):r>6?C(n(x+dx*1.25-r*.16),n(y+dy*1.25-r*.17),n(Math.max(1.4,r*.13)),paper):'')
   +(lid?rot(o.tilt||0,x,y,B(n(x-r*1.5),n(y-r*1.6),n(r*3),n(r*(.6+2*lid)),o.lidCol||I)+(o.lidCol?cut(`M${n(x-r*1.5)} ${n(y-r+2*lid*r)}H${n(x+r*1.5)}`,I,3):'')):''))+C(x,y,r,'none',`stroke="${I}" stroke-width="1.4"`)};
 const slot=(x,y,w,h,o={})=>{const [dx,dy]=o.look||[1.5,0],lid=o.lid||0,pw=o.pw||w*.36;return B(x-w/2-2.6,y-h/2-2.6,w+5.2,h+5.2,I,3)+B(x-w/2,y-h/2,w,h,paper,1.5)+B(n(x+dx-pw/2),n(y-h/2+h*.16+dy),n(pw),n(h*.84-Math.max(0,dy)),I,.5)+(lid?B(x-w/2,y-h/2,w,n(h*lid),o.lidCol||c,1)+B(x-w/2,n(y-h/2+h*lid-1),w,2.4,I):'')};
 const smile=(x,y,w,col=pale,bow=3)=>L(`M${n(x-w/2)} ${y}Q${x} ${n(y+bow*2)} ${n(x+w/2)} ${n(y-1)}`,col,S?4:3);
 const teeth=(x,y,w,h,k=4)=>plate(box(x-w/2,y-h/2,w,h,2),paper)+[...Array(k)].map((_,i)=>B(n(x-w/2+w*(i+.5)/k-w/k*.29),y-h/2+3,n(w/k*.58),h-6,paper,.8)).join('');
 /* ---- joints and limbs */
 const joint=(p,r=7,side='lit',fill=pale)=>{const x=n(p[0]),y=n(p[1]);return side==='lit'?C(x,y,r+LW*.75,I)+C(x,y,r,fill)+C(x,y,n(r*.38),I):C(x,y,r+LW*.75,I)+C(x,y,r,I,`stroke="${t.limb}" stroke-width="${RW}"`)+C(x,y,n(r*(S?.42:.36)),fill===c?c:pale)};
 const ik=(a,b,l1,l2,k)=>{let dx=b[0]-a[0],dy=b[1]-a[1],d=Math.hypot(dx,dy)||.01;const m=l1+l2-.2,lo=Math.abs(l1-l2)+.2,f=d>m?m/d:d<lo?lo/d:1;dx*=f;dy*=f;d*=f;
  const u=(l1*l1-l2*l2+d*d)/(2*d),h=Math.sqrt(Math.max(0,l1*l1-u*u)),e=[a[0]+dx,a[1]+dy],j=q=>[a[0]+dx/d*u-dy/d*h*q,a[1]+dy/d*u+dx/d*h*q];
  if(typeof k==='number')return [j(Math.max(-1,Math.min(1,k))),e];
  const score={left:p=>-p[0],right:p=>p[0],up:p=>-p[1],down:p=>p[1]}[k],A=j(1),Z=j(-1);return [score(A)>=score(Z)?A:Z,e]};
 /* hands: wrist at 0,0, fingers along +x */
 const HAND={
  fist:(f,k)=>f('M-5-6Q-5-10.500 0-10.500H10Q15.500-10.500 15.500-5V6Q15.500 11 10 11H0Q-5 11-5 6.500z')+cut('M6.500-3.800H15.500M6.500 1.300H15.500M6.500 6.300H15',k,2),
  grab:(f,k,r)=>r('M4-5L13-12.500 25-9.500',6)+r('M4 5L13 11.500 22 7.500',6)+f(disc(3,0,8))+C(3,0,2.6,k),
  open:(f,k,r)=>r('M1-6L4-15',5.5)+r('M6 -4.500L21-8',5)+r('M7 .5L24 .5',5)+r('M6 5L20 8.500',5)+f('M-5-5.500Q-4-8.500 0-8.500H8Q11-8.500 11-5V6Q11 9 8 9H0Q-4 9-5 6z'),
  flat:(f,k,r)=>r('M4 2L24 1',6.5)+r('M3-3L9-11',5.5)+f(disc(3,0,7.5))+fine(cut('M12 1.500H23',k,1.8)),
  point:(f,k,r)=>r('M5-3L27-4',5.5)+f('M-5-6Q-5-9.500 0-9.500H8Q13-9.500 13-4V6Q13 10.500 8 10.500H0Q-5 10.500-5 6z')+cut('M6 1H13M6 5.500H13',k,2),
  claw:f=>f('M-6-5H-1L4-10.500H16V-5H8L4.500-1.800V1.800L8 5H16V10.500H4L-1 5H-6z')};
 const hand=(type,x,y,a=0,side='lit',z=1)=>{if(type==='grab')CREW_SEEN.grab=[x+14*z*Math.cos(rad(a)),y+14*z*Math.sin(rad(a)),0];return at(x,y,a,scale(z,side==='lit'?HAND[type](d=>lit(d),I,(d,q)=>rod(d,q,'lit')):HAND[type](d=>dark(d,t.frame),pale,(d,q)=>rod(d,q,'dark',t.frame))+''))};
 const emblem=([x,y])=>{const z=11/12;return C(n(x),n(y),n(14.5+LW*.9),I)+C(n(x),n(y),14.5,pale)+at(x,y,0,`<g transform="scale(${n(F?-z:z)} ${n(z)})">${at(-12,-12,0,P(LOGO[t.ai],I,`stroke="${I}" stroke-width="${t.ai==='claude'?.9:.35}"`))}</g>`)};
 /* arm(shoulder,wrist,{side,bend,l,q,hand,a,z,r}) */
 const arm=(s,h,o={})=>{const side=swap(o.side||'lit'),l=o.l||[30,29],q=o.q||9,[e,b]=o.elbow?[o.elbow,h]:ik(s,h,l[0],l[1],o.bend||'down'),_=CREW_SEEN.joints[o.side==='dark'?'elbowR':'elbowL']=e,__=Math.hypot(b[0]-h[0],b[1]-h[1])>1.5&&(CREW_SEEN.short=[o.side,Math.hypot(b[0]-h[0],b[1]-h[1])]),a=o.a??Math.atan2(b[1]-e[1],b[0]-e[0])/Math.PI*180;
  return rod(poly([s,e]),q,side,side==='lit'?pale:t.limb)+rod(poly([e,b]),q+1,side,side==='lit'?tint:c)+(LOGO[t.ai]&&o.side!=='dark'?emblem(s):o.r===0?'':joint(s,o.r||q*.85,side,o.cap||pale))+joint(e,q*.62,side)+(o.hand==='none'?'':hand(o.hand||'fist',b[0],b[1],a,side,o.z||1))};
 /* boots: ankle at 0,0, toe to the right. The outline is what stands on the line */
 const BOOT={
  boot:{p:[[-10,9],[20,9]],d:'M-9-7H7L9-1 17 2Q20 3.500 20 9H-10z',m:'M-9 4.500H18'},
  big:{p:[[-13,11],[25,11]],d:'M-11-9H9L12-3 20-1Q25 1 25 11H-13V-5z',m:'M-12 5.500H23'},
  slim:{p:[[-7,7],[20,7]],d:'M-6-6H5L8 0 18 2.500Q20 3.500 20 7H-7z',m:''},
  peg:{p:[[-9,5],[9,5]],d:'M-6-5H6L9 5H-9z',m:''}};
 const boot=(type,x,a,o={})=>{const b=BOOT[type],f=o.face||1,s=Math.sin(rad(a)),k=Math.cos(rad(a)),y=-Math.max(...b.p.map(([u,v])=>u*s+v*k))-LW-(o.lift||0),col=o.col||(o.side==='dark'?t.limb:pale);
  return {ankle:[x,y],s:at(x,y,0,`<g transform="scale(${f} 1) rotate(${a})">${o.side==='dark'?P(b.d,I,`stroke="${I}" stroke-width="${2*LW}" ${sj}`)+P(b.d,I,`stroke="${col}" stroke-width="${RW}" ${sj}`):lit(b.d,col)}${b.m?fine(cut(b.m,o.side==='dark'?col:I,2)):''}</g>`)}};
 /* leg(hip,footX,angle,{side,l,q,boot,bootCol,face}): angle + is heel up on the toe, - is toe up on the heel */
 const leg=(hip,x,a=0,o={})=>{const side=swap(o.side||'lit'),q=o.q||10,l=o.l||[24,24],f=o.face||1,b=boot(o.boot||'boot',x,a,{side,face:Math.abs(f)<.45?(f<0?-.45:.45):f,col:o.bootCol,lift:o.lift}),[k,e]=ik(hip,b.ankle,l[0],l[1],o.lift===undefined?(f>0?'right':'left'):-f);CREW_SEEN.joints[o.side==='dark'?'kneeR':'kneeL']=k;
  return rod(poly([hip,k]),q,side)+rod(poly([k,e]),q,side)+b.s+joint(k,q*.6,side)};
 const stand=(top,w,o={})=>leg([w*.8,top],w-2,0,{...o,side:'dark'})+leg([-w*.8,top],-w-4,0,{...o,side:'lit'});
 const stride=(top,o={})=>{if(t.phase!==undefined&&!o.face){const g={...gait(o.boot||'boot',o.reach||30)},h=o.hip||7,m={shift:0,bob:0,face:1,hips:[h,-h],fr:step(g,t.phase),fl:step(g,t.phase+.5)};return legs(top,m,o)}
  const f=o.face||1,r=o.reach||30,hw=o.hip||7,A=leg([hw,top],f>0?r-3:r+4,f>0?-16:32,{...o,side:'dark'}),Z=leg([-hw,top],f>0?-r-4:-r+3,f>0?32:-16,{...o,side:'lit'});return A+Z};
 /* ---- running gear: r, w and h are outer sizes, all rest on y=0 */
 const wheel=(x,r,o={})=>{const R=r-LW,y=o.y??-r,e=o.side?(swap(o.side)==='lit'?99:-99):0,ri=R*.66,k=o.spokes??3,open=o.open;
  return at(x,y,0,part(disc(0,0,R),e,o.col||pale)+C(0,0,n(ri),I)+`<circle r="${n(ri)}" fill="none" stroke="${I}" stroke-width="${RW}"/>`+rot(o.turn||0,0,0,[...Array(k)].map((_,i)=>rot(180/k*i,0,0,cut(`M${n(-ri)} 0H${n(ri)}`,pale,S?2.6:2.6))).join(''))+C(0,0,n(R*.3),c)+C(0,0,n(R*.11+.6),I))};
 /* len = length of the tread, run = distance travelled: the plates pass by, always a whole number of them */
 const TD=(len,run)=>{const [a,b]=S?[9,7]:[7,4.5];if(run===undefined)return `stroke-dasharray="${a} ${b}"`;const p=len/Math.round(len/(a+b)),q=a/(a+b)*p;return `stroke-dasharray="${n(q)} ${n(p-q)}" stroke-dashoffset="${n(-(((run/STEP(S))%1+1)%1)*p)}"`};
 const roller=(x,y,r,e=0)=>isLit(x,e)?C(x,y,r,I)+C(x,y,n(r*.42),pale):C(x,y,r,pale)+C(x,y,n(r*.42),I);
 const tread=(outer,inner,e,len,run)=>part(outer,e,pale)+both(e,k=>`<path d="${inner}" fill="none" stroke="${k}" stroke-width="${S?3:2.6}" ${TD(len,run)}/>`,t.rim);
 const track=(x,w,h,o={})=>{const e=o.edge??0,a=x-w/2+LW,W=w-2*LW,H=h-2*LW,r=n(H/2-.01),k=o.rollers||4,p=H/2+1;
  return tread(box(a,-h+LW,W,H,r),box(a+5,-h+LW+5,W-10,H-10,n(H/2-5.01)),e,2*(W-H)+Math.PI*(H-10),o.run)+[...Array(k)].map((_,i)=>roller(n(a+p+(W-2*p)*i/(k-1)),n(-h/2),S?H*.23:H*.24,x+e)).join('')};
 const triTrack=(w,h,o={})=>{const b=-LW,a=w/2-LW,top=-h+LW,q=w*.19,tri=(i)=>{const T=top+i,U=b-i,s=q-i*.35,z=a-i*1.5;return `M${n(-s+6)} ${n(T)}H${n(s-6)}Q${n(s)} ${n(T)} ${n(s+5)} ${n(T+5)}L${n(z-3)} ${n(U-15+i*.6)}Q${n(z+3)} ${n(U-7+i*.3)} ${n(z-2)} ${n(U-2.5)}Q${n(z-5)} ${n(U)} ${n(z-11)} ${n(U)}H${n(-z+11)}Q${n(-z+5)} ${n(U)} ${n(-z+2)} ${n(U-2.5)}Q${n(-z-3)} ${n(U-7+i*.3)} ${n(-z+3)} ${n(U-15+i*.6)}L${n(-s-5)} ${n(T+5)}Q${n(-s)} ${n(T)} ${n(-s+6)} ${n(T)}z`};
  return tread(tri(0),tri(5.5),0,2*Math.hypot(a-9-q,h-24)+2*q+2*a+6,o.run)+[[-.34,-16.500,7],[-.115,-16,7],[.115,-16,7],[.34,-16.500,7]].map(([f,y,r])=>roller(n(f*w),y,r)).join('')+both(0,k=>C(0,n(top+16),7.5,k)+C(0,n(top+16),3,k===I?pale:I),pale)};
 /* the wind-up key of the rare fourth robots, on the left (their back). x,y = where it goes into the body; turn = degrees, the same again every 180 */
 const key=(x,y,turn=0,z=1)=>{const f=.3+.7*Math.abs(Math.cos(rad(turn)));return at(x,y,0,scale(z,rod('M4 0H-13',6,'lit')+at(-21,0,0,`<g transform="scale(1 ${n(f)})">${lit('M0-5C-3-9-9-13-9-19A9.500 9.500 0 0 1 10-19C10-13 4-9 4-5V5C4 9 10 13 10 19A9.500 9.500 0 0 1-9 19C-9 13-3 9 0 5z',tint)}${f>.45?C(.5,-19,3.6,I)+C(.5,19,3.6,I):''}</g>`)))};
 /* ---- the job */
 const board=(x,y,a=0)=>{CREW_SEEN.board=[x,y,a];return at(x,y,a,(F?s=>scale('-1 1',s):s=>s)(hal(box(-17,-22,34,46,3),2*LW+5)+P(box(-17,-22,34,46,3),I,`stroke="${I}" stroke-width="${2*LW}" ${sj}`)+P(box(-17,-22,34,46,3),I,`stroke="${t.frame}" stroke-width="${RW}"`)+P('M-12.500-15H12.500V19.500H-12.500z',paper)+lit(box(-8,-28,16,10,2),pale)
   +(MARK[t.mark]?L(t.mark==='ok'?'M-7.500 3L-2 9.500 8-6.500':'M-7-5.500L7 9.500M7-5.500L-7 9.500',MARK[t.mark],S?6.5:5.2):S?cut('M-7.500-8H7.500M-7.500 .5H7.500M1 9H7.500',I,3):L('M-9-8.500l2.500 3 4-6',I,2.4)+cut('M1 -8.500H9.500M-8 .5H9.500M1 7.500H9.500M1 14H7',I,2.4))))};
 const carry=(s,o={})=>{const {x=80,y=-100,a=6}=o,h=turn([x-24,y+16],a,[x,y]);return board(x,y,a)+arm(s,h,{side:'dark',a:a-4,...o})};
 /* ---- motion. See MOTION.md. p = phase 0..1, undefined = the still */
 const EASE={io:v=>v*v*(3-2*v),in:v=>v*v*v,out:v=>1-(1-v)**3,lin:v=>v,soft:v=>v*v*v*(v*(6*v-15)+10)};
 const lerp=(a,b,v)=>Array.isArray(a)?a.map((q,i)=>q+(b[i]-q)*v):a+(b-a)*v;
 /* keys(p,[time,value],[time,value,ease],...): the value at p. Numbers or arrays. Ease shapes the way INTO that key: io in out lin soft */
 const keys=(p,...q)=>{if(p===undefined||p<=q[0][0])return q[0][1];for(let i=1;i<q.length;i++)if(p<q[i][0])return lerp(q[i-1][1],q[i][1],EASE[q[i][2]||'io']((p-q[i-1][0])/(q[i][0]-q[i-1][0])));return q[q.length-1][1]};
 const wave=(p,times=1,shift=0)=>p===undefined?0:Math.sin((p*times+shift)*2*Math.PI);
 /* blink(p,ms,at,...): 1 = shut. Real time, whatever the length of the loop */
 const blink=(p,ms,...q)=>p===undefined?0:Math.round(8*Math.max(0,...q.map(a=>{const d=p*ms-Math.round(a*ms*.06)/.06;return d<0||d>290?0:d<90?EASE.io(d/90):d<130?1:1-EASE.io((d-130)/160)})))/8; /* starts on a whole 60th of a second and in eighths, so all blinks share the same few pictures */
 /* how far a tool points away from upright: 0 up to 30 degrees, 1 from 90 on. A bigger tool has to fit where the small one works */
 const aimed=a=>EASE.io(Math.max(0,Math.min(1,(Math.abs(((a+180)%360+360)%360-180)-30)/60)));
 const spin=(run,r,spokes=3)=>{const s=180/spokes;return run===undefined?0:run/ROLL*Math.max(1,Math.round(ROLL/r*180/Math.PI/s))*s};
 /* one foot of the walk. q = phase of this foot, 0 = heel touches down. It stands for half the loop and moves back at exactly the walking speed */
 const pivot=(b,a)=>{const [u,v]=b.p[a<0?0:1],A=rad(a);return u-(u*Math.cos(A)-v*Math.sin(A))};
 const gait=(type,reach)=>{const b=BOOT[type],g0=reach-3-pivot(b,-16),g1=-reach-4-pivot(b,32);return {b,g0,len:2*(g0-g1)}};
 const DUTY=.53,step=(G,q)=>{q=((q%1)+1)%1;const ang=v=>v<.11?-16*(1-EASE.io(v/.11)):v<.27?0:v<.5?32*EASE.io((v-.27)/.23):32+(v-.5)*150;
  if(q<DUTY){const a=ang(q);return [G.g0-G.len*q+pivot(G.b,a),0,a]}
  const v=(q-DUTY)/(1-DUTY),T=(1-DUTY)*G.len,h=.6*T,x0=G.g0-G.len*DUTY+pivot(G.b,ang(DUTY)),x1=G.g0+pivot(G.b,-16),v2=v*v,v3=v2*v;
  return [x0*(2*v3-3*v2+1)-h*(v3-2*v2+v)+x1*(3*v2-2*v3)-h*(v3-v2),(G.lift||8)*Math.sin(Math.PI*v)**2,keys(v,[0,ang(DUTY)],[.55,14],[1,-16])]};
 /* the joints of every pose that are the same for everyone; a robot's own table goes on top */
 const DEF={work:{},walk:{},hold:{look:[2,0]},stand:{look:[2,0]},take:{look:[-3,0],face:-1},rest:{lid:.8,look:[0,2]},stuck:{lid:.45,look:[1,2]},cheer:{lid:.08}};
 const HANDS=['hold','walk'];
 const pose=(name,p,tab,run)=>{const get=v=>typeof v==='function'?v(p):v||{},own=get(tab[name]),m={lean:0,shift:0,bob:0,head:0,nod:0,lid:.25,tilt:0,look:[2,0],face:1,lb:1,rb:1,lh:'fist',rh:'fist',run,...get(tab.base),...DEF[name],...own};
  const G=tab.legs,o=tab.hip,ms=(t.ms||LOOP[name]||6000)-(name==='work'&&t.pause||0);
  if(G){const w=G.half||20,hw=G.at||7;let hips=[w*.8,-w*.8],R=[w-2,0,0],Z=[-w-4,0,0];
   if(name==='walk'){const g={...gait(G.boot||'boot',G.reach||30),lift:G.lift};hips=[hw,-hw];R=step(g,p||0);Z=step(g,(p||0)+.5);if(p!==undefined)m.bob-=(G.bob??1.6)*(1-Math.cos(4*Math.PI*p))/2}
   if(name==='take'){hips=[hw+2,-hw-2];R=[w+4,0,20];Z=[-w-2,0,0]}
   m.hips=m.hips||hips;m.fr=m.fr||R;m.fl=m.fl||Z}
  const q=blink(p,ms,...(m.blink||[]));delete m.blink;m.lid+=(1-m.lid)*q;
  if(p!==undefined&&name==='hold')m.look=[m.look[0]+keys(p,[0,0],[.52,0],[.56,1.4],[.72,1.4],[.76,0]),m.look[1]];
  /* where things are: the hanging hand and the stowed prop ride with the body; what is held leads the hand */
  const J=(P)=>{const r=turn(P,m.lean,o);return [r[0]+m.shift,r[1]+m.bob]};
  m.held=m.prop?1:0;if(!m.prop){const s=tab.stow;m.prop=[...J(s),s[2]+m.lean]}
  if(HANDS.includes(name)){m.board=m.board||[tab.board?tab.board[0]:80,tab.board?tab.board[1]:-100,6];if(p!==undefined&&name==='walk')m.board=[m.board[0],m.board[1]+m.bob*.6,m.board[2]+.8*wave(p,2,.1)];m.R=turn([m.board[0]-24,m.board[1]+16],m.board[2],m.board);m.ra=m.board[2]-4}
  else if(m.held&&!own.R){m.ra=own.ra??m.prop[2];m.R=grip(m.prop,m.ra,tab)}
  m.la=m.la??75;m.ra=m.ra??75;return m};
 const grip=(q,a,tab)=>{const g=tab.grip||[5,-1],r=turn([-g[0],-g[1]],a,[0,0]);return [q[0]+r[0],q[1]+r[1]]};
 /* play(pose,table): all the joints of this moment. t.phase = where in the loop, t.run = distance rolled so far, t.from = joints it comes from, t.blend = 0..1 on the way */
 const play=(name,tab)=>{name=name==='job'?'work':name;const p=name==='work'&&t.pause&&t.phase!==undefined?Math.min(1,t.phase*t.ms/(t.ms-t.pause)):t.phase,run=name==='walk'?(p===undefined?undefined:p*ROLL):t.run,b=pose(name,p,tab,run);let m=b,a=t.from,w=t.blend;
  b.boardAt=b.board?'front':'';b.propAt=b.held?'front':'back';b.stowed=1-b.held;
  if(a&&w<1){const S=(x,y)=>EASE.io(Math.max(0,Math.min(1,(w-x)/y))),e=EASE.soft(w),sr=tab.right,sl=tab.left,via={},had=a.board&&a.boardAt,gives=had&&!b.board&&(name==='stand'||name==='take'||name==='cheer');
   const passes=!had&&b.board&&a.lh==='grab',swaps=!passes&&!gives&&!!had!==!!b.board,moves=a.held!==b.held;
   const near=[sr[0]+3,sr[1]+40];
   if(moves){via.prop=[near[0]-7,near[1]-3,-6];via.R=near}
   if(swaps){via.board=[near[0]-26,near[1]-14,3];via.R=near}
   if(passes){const x=sr[0]-14,y=sr[1]+34;via.R=[x,y];via.board=[x-20,y-12,0];via.L=[x-37,y-4]}
   const mix=(k,x,y)=>{if(x===undefined||x===null)return y;if(y===undefined||y===null)return x;if(typeof x==='string'||typeof y==='string')return w<.5?x:y;
    const v=via[k];if(!v){let d=y;if(k==='ra'||k==='la')d=x+((y-x)%360+540)%360-180;return lerp(x,d,e)}
    const c=v.map((q,i)=>2*q-(x[i]+y[i])/2);return x.map((q,i)=>q*(1-e)**2+2*c[i]*e*(1-e)+y[i]*e*e)};
   m={};for(const k of new Set([...Object.keys(a),...Object.keys(b)]))m[k]=mix(k,a[k],b[k]);
   /* one foot after the other */
   for(const [k,s] of [['fl',0],['fr',.38]])if(a[k]&&b[k]&&name!=='walk'){const v=Math.max(0,Math.min(1,(w-s)/.62)),d=Math.min(1,(Math.abs(a[k][0]-b[k][0])+Math.abs(a[k][2]-b[k][2])/3+18*Math.abs(a.face-b.face))/24);m[k]=lerp(a[k],b[k],EASE.soft(v));m[k][1]+=7*d*Math.sin(Math.PI*EASE.io(v))**2}
   /* behind the back = behind the middle of the body, and small, so that it cannot peek out of a narrow one */
   const back=[(sl[0]+sr[0])/2,(sl[1]+sr[1])/4+tab.hip[1]/2,0],from=had?a.board:passes?[...(tab.seen||[-76,-100]),0]:b.board?back:null,to=b.board||(had?back:null);
   m.boardZ=swaps?1-.88*(had?S(.36,.34):1-S(.3,.34)):1;
   m.board=gives||!from?null:mix('board',from,to);m.boardAt=!m.board?'':passes||!swaps?'front':'back';
   m.propAt=(a.held?b.held||w<(a.prop[2]>90?.26:.14):b.held&&w>(b.prop[2]>90?.74:.86))?'front':'back';m.held=b.held;m.stowed=lerp(a.stowed,b.stowed,e);
   /* arms change pose in their joints, so bones keep their length and an elbow never jumps: shoulder angle, then bend */
   const place=P=>q=>{const r=turn(P,q.lean,tab.hip);return [r[0]+q.shift,r[1]+q.bob]},sh={L:place(sl),R:place(sr)};
   const bones=(q,k,l,hand)=>{const s=sh[k](q),[e,h]=q['e'+k]&&hand===q[k]?[q['e'+k],q[k]]:ik(s,hand,l[0],l[1],q[k==='L'?'lb':'rb']),deg=(x,y)=>Math.atan2(y,x)*180/Math.PI,A=deg(e[0]-s[0],e[1]-s[1]),B=deg(h[0]-e[0],h[1]-e[1]);
    return [k==='L'?((A+30)%360+360)%360-30:((A+150)%360+360)%360-150,((B-A)%360+540)%360-180,Math.hypot(e[0]-s[0],e[1]-s[1]),Math.hypot(h[0]-e[0],h[1]-e[1])]};
   for(const k of ['L','R']){const l=(tab['arm'+k]||{}).l||(tab.arm||{}).l||[30,29],x=bones(a,k,l,a[k]),y=bones(b,k,l,b[k]);let v;
    if(via[k]){const z=bones({...m,lb:1,rb:-1},k,l,via[k]);v=x.map((q,i)=>q*(1-e)**2+2*(2*z[i]-(q+y[i])/2)*e*(1-e)+y[i]*e*e);if(v[1]*z[1]<0&&x[1]*z[1]>0&&y[1]*z[1]>0)v[1]=0}else v=lerp(x,y,e);
    const s=sh[k](m),E=[s[0]+v[2]*Math.cos(rad(v[0])),s[1]+v[2]*Math.sin(rad(v[0]))];m['e'+k]=E;m[k]=[E[0]+v[3]*Math.cos(rad(v[0]+v[1])),E[1]+v[3]*Math.sin(rad(v[0]+v[1]))]}
   /* what a hand holds goes where the hand goes; on its way to the back it lets go halfway */
   const tie=(P,Q,c)=>c>0?[P[0]+(Q[0]-P[0])*c,P[1]+(Q[1]-P[1])*c,P[2]]:P,inHand=a.held?b.held?1:1-S(.25,.3):b.held?S(.42,.3):0,g=tab.grip||[5,-1],gr=turn(g,m.ra,[0,0]);
   m.prop=tie(m.prop,[m.R[0]+gr[0],m.R[1]+gr[1]],inHand);
   if(m.board){const o=turn([24,-16],m.board[2],[0,0]),r=[m.R[0]+o[0],m.R[1]+o[1]];if(passes)m.board=tie(m.board,[m.L[0]+from[0]-a.L[0],m.L[1]+from[1]-a.L[1]],1-S(.3,.25));m.board=tie(m.board,r,had?b.board?1:1-S(.25,.25):S(.45,.27))}
   m.hand=k=>a[k]===b[k]?1:.78+.22*Math.abs(2*w-1)}
  /* an empty hand that is asked too far just stretches as far as it goes */
  else for(const [k,sh] of [['L',tab.left],['R',tab.right]])if(k==='L'||!b.held&&!b.board){const l=(tab['arm'+k]||{}).l||(tab.arm||{}).l||[30,29],r=turn(sh,b.lean,tab.hip),x=r[0]+b.shift,y=r[1]+b.bob,d=Math.hypot(b[k][0]-x,b[k][1]-y),q=(l[0]+l[1]-.3)/d;if(q<1)b[k]=[x+(b[k][0]-x)*q,y+(b[k][1]-y)*q]}
  if(!m.hand)m.hand=()=>1;
  const o=tab.hip;m.J=P=>{const r=turn(P,m.lean,o);return [r[0]+m.shift,r[1]+m.bob]};
  m.body=s=>at(m.shift,m.bob,0,rot(m.lean,o[0],o[1],s));
  m.nodAt=(x,y,s)=>at(0,m.nod,0,rot(m.head,x,y,s));
  const {hand:_,J:_j,body:_b,nodAt:_n,...plain}=m;CREW_SEEN.state=plain;return m};
 const legs=(top,m,G)=>{const g={...G,face:m.face};return at(m.shift,0,0,leg([m.hips[0],top+m.bob],m.fr[0],m.fr[2],{...g,side:'dark',lift:m.fr[1]})+leg([m.hips[1],top+m.bob],m.fl[0],m.fl[2],{...g,side:'lit',lift:m.fl[1]}))};
 /* holster(x,y,a,{h,to}): the strap that keeps a stowed prop on the back. x,y = middle of the prop, a = its angle, h = its thickness there; the tail runs to `to` behind the body */
 const holster=(x,y,a=0,o={})=>{const h=o.h||26,[p,q]=o.to||[16,30];return at(x,y,a,rod(`M0 ${n(h/2+1)}L${p} ${q}`,5,'dark')+rod(`M0 ${n(-h/2-1)}V${n(h/2+1)}`,5.5,'dark')+lit(box(-5.5,-4.5,11,9,2),tint)+fine(cut('M-2 0H2',I,2)))};
 /* figure(m,tab,{under,body,prop}): puts it all together, back to front */
 const figure=(m,tab,q)=>{const prop=()=>q.prop(...m.prop),brd=()=>{if(!m.board)return '';if(!(m.boardZ<1))return board(...m.board);const s=at(m.board[0],m.board[1],0,scale(n(m.boardZ),board(0,0,m.board[2])));CREW_SEEN.board=m.board;return s},L=tab.left,R=tab.right,s=tab.stow,h=tab.holster;
  return (m.propAt==='back'?prop():'')+(h&&m.stowed>.02?m.body(at(26*(1-m.stowed),16*(1-m.stowed),0,holster(...h))):'')+(m.boardAt==='back'?brd():'')
   +q.under+m.body(q.body)
   +arm(m.J(L),m.L,{...tab.arm,...tab.armL,bend:m.lb,elbow:m.eL,hand:m.lh,a:m.la,z:((tab.armL||{}).z||1)*m.hand('lh')})
   +(m.propAt==='front'?prop():'')+(m.boardAt==='front'?brd():'')+(q.front?q.front():'')
   +arm(m.J(R),m.R,{...tab.arm,...tab.armR,side:'dark',bend:m.rb,elbow:m.eR,hand:m.rh,a:m.ra,z:((tab.armR||{}).z||1)*m.hand('rh')})};
 return {t,S,lv,aimed,c,tint,pale,paper,line:I,bg:t.bg,rim:t.rim,LW,RW,at,rot,scale,turn,box,disc,poly,clip,half,litSide,part,lit,dark,plate,rod,fine,cut,both,rivets,patch,hazard,checks,eye,slot,smile,teeth,joint,ik,hand,arm,boot,leg,stand,stride,wheel,track,triTrack,roller,key,board,carry,F,keys,wave,blink,spin,step,gait,play,legs,holster,figure};
};

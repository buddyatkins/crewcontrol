/* ============================================================== COLOURS
   One set of colours for the whole page: the robots' own (THEMES in crew-lib.js) and what the page adds.
   The style sheets read them as --name, the drawings as theme.name. */
const MORE={
  light:{chip:'#e6eaf0',panel:'#ffffff',rule:'#dce1e9',ring:'#d5dbe4',goSoft:'#d3e8e0',goInk:'#1f5a49',stop:'#b23b2e',stopInk:'#9b2b20',stopSoft:'#f6ddd8',onStop:'#ffffff',undone:'#cf9a92',
    backInk:'#5f4a99',planInk:'#2f5a92',planSoft:'#d9e5f4',freshInk:'#5b6112',freshSoft:'#e8ebc6',backSoft:'#e5dff3',tip:'#242b3c',onTip:'#f7f9fb',pauseSoft:'#d6e6ea',pauseInk:'#24525f'},
  dark:{chip:'#3a3c43',panel:'#34363c',rule:'#3d3f46',ring:'#45474f',goSoft:'#2f4f45',goInk:'#a9d8c6',stop:'#b8473a',stopInk:'#f0958a',stopSoft:'#54302d',onStop:'#ffffff',undone:'#8f5f59',
    backInk:'#b9abe0',planInk:'#9cbbe2',planSoft:'#33445a',freshInk:'#c4c98e',freshSoft:'#474a2b',backSoft:'#433c59',tip:'#e6e2d8',onTip:'#292a2f',pauseSoft:'#2b454d',pauseInk:'#a9d3de'}};
const theme={}, nightfall=matchMedia('(prefers-color-scheme:dark)');
/* On a phone or another computer, chats can't be opened: they are in Orca, on the crew's Mac */
const afar=/^http/.test(location.protocol)&&!/^(127\.0\.0\.1|localhost)$/.test(location.hostname); document.documentElement.classList.toggle('afar',afar);
let choice='auto'; try{if(/^(light|dark)$/.test(localStorage.crewColours))choice=localStorage.crewColours}catch{}
/* Auto follows this Mac. Light and Dark stay until changed, in this browser */
function dress(){
  const mode=choice==='auto'?nightfall.matches?'dark':'light':choice, root=document.documentElement;
  for(const [k,v] of Object.entries({...THEMES[mode],...MORE[mode]})) if(typeof v==='string'){theme[k]=v;if(v[0]==='#')root.style.setProperty('--'+k,v)}
  root.style.colorScheme=mode; return mode;
}
dress();

/* ============================================================== THE LINE
   Straight pieces with round corners, walked by length, so that stripes, dashes and travellers all follow it. */
function route(pts,r=0){
  const segs=[]; let len=0, p=pts[0]; const add=s=>{if(s.n>.01){s.at=len;len+=s.n;segs.push(s)}}, straight=q=>{const n=Math.hypot(q[0]-p[0],q[1]-p[1]);add({n,x:p[0],y:p[1],a:Math.atan2(q[1]-p[1],q[0]-p[0])});p=q};
  for(let i=1;i<pts.length;i++){
    const b=pts[i], c=pts[i+1]; if(!c||!r){straight(b);continue}
    const a1=Math.atan2(b[1]-p[1],b[0]-p[0]), a2=Math.atan2(c[1]-b[1],c[0]-b[0]), t=Math.atan2(Math.sin(a2-a1),Math.cos(a2-a1)), k=Math.tan(Math.abs(t)/2), far=i===pts.length-2?1:.5;
    const cut=Math.min(r*k,Math.hypot(b[0]-p[0],b[1]-p[1]),Math.hypot(c[0]-b[0],c[1]-b[1])*far), R=k?cut/k:0;
    if(cut<.5){straight(b);continue}
    straight([b[0]-Math.cos(a1)*cut,b[1]-Math.sin(a1)*cut]); add({n:R*Math.abs(t),x:p[0],y:p[1],a:a1,R,t}); p=[b[0]+Math.cos(a2)*cut,b[1]+Math.sin(a2)*cut];
  }
  const at=d=>{d=Math.max(0,Math.min(len,d));const s=segs.find(s=>d<=s.at+s.n)||segs[segs.length-1], q=d-s.at; if(!s.R) return {x:s.x+Math.cos(s.a)*q,y:s.y+Math.sin(s.a)*q,a:s.a};
    const w=Math.sign(s.t), a=s.a+w*q/s.R; return {x:s.x+s.R*w*(Math.sin(a)-Math.sin(s.a)),y:s.y-s.R*w*(Math.cos(a)-Math.cos(s.a)),a}};
  const f=v=>v.toFixed(2), end=s=>{const q=at(s.at+s.n);return f(q.x)+' '+f(q.y)};
  return {len,at,d:`M${f(pts[0][0])} ${f(pts[0][1])}`+segs.map(s=>s.R?`A${f(s.R)} ${f(s.R)} 0 0 ${s.t>0?1:0} ${end(s)}`:'L'+end(s)).join('')};
}
/* the cuts that make a solid line a hazard line. `from` keeps two pieces of one line in step */
function hazardCuts(way,w,{to=way.len,from=0}={}){
  const f=v=>v.toFixed(2), step=w*1.6, h=w/2+.5; let d='';
  for(let q=step*.75-from%step;q<to-w*.8;q+=step){if(q<w*.4)continue;const p=way.at(q),c=Math.cos(p.a),s=Math.sin(p.a),at=(u,v)=>f(p.x+u*c-v*s)+' '+f(p.y+u*s+v*c);d+=`M${at(-w*.5,h)}L${at(w*.18,-h)}L${at(w*.48,-h)}L${at(-w*.2,h)}z`}
  return d;
}

/* ============================================================== THIS MAC
   Three dials beside the spend: processor, memory, disk. Pointing at them, or a tap, opens the last hour. */
const GAUGES=[['cpu','Processor'],['memory','Memory'],['disk','Disk']], HOUR=36e5;
const macButton=document.createElement('button'), macPanel=document.createElement('div');
macButton.className='mac'; macButton.hidden=true; macButton.setAttribute('aria-expanded','false'); macPanel.id='mac'; macPanel.hidden=true; document.body.append(macPanel);

function gauge(p,short){
  const at=(f,r)=>{const a=(135+270*f)*Math.PI/180;return (11+r*Math.cos(a)).toFixed(2)+' '+(11+r*Math.sin(a)).toFixed(2)}, arc=f=>`M${at(0,8.8)}A8.8 8.8 0 ${f>2/3?1:0} 1 ${at(f,8.8)}`, f=clamp(p/100,.01,1);
  return `<svg viewBox="0 0 22 22" class="${short?'short':''}" aria-hidden="true"><path class="rest" d="${arc(1)}"/><path d="${arc(f)}"/><path class="hand" d="M11 11L${at(f,5.4)}"/></svg>`;
}
/* by the clock, so a page that just started has a short line, and a Mac that slept has a hole in it */
function hourOf(past,i,short,end){
  const x=t=>(172-(end-t)/HOUR*168).toFixed(1), y=p=>(40-p*.36).toFixed(1), runs=[]; let last=0;
  for(const p of past){if(p[0]<end-HOUR)continue;if(p[0]-last>15e4)runs.push([]);runs[runs.length-1].push(p);last=p[0]}
  const line=r=>'M'+r.map(p=>x(p[0])+' '+y(p[i])).join('L'), tail=runs[runs.length-1]?.slice(-1)[0];
  return `<svg viewBox="0 0 178 44" class="${short?'short':''}" aria-hidden="true"><path class="base" d="M4 41H172"/>${runs.map(r=>`<path class="fill" d="${line(r)}V40H${x(r[0][0])}z"/><path class="run" d="${line(r)}"/>`).join('')}${tail?`<circle cx="${x(tail[0])}" cy="${y(tail[i])}" r="3.500"/>`:''}</svg>`;
}
function showMac(mac){
  const now=mac?JSON.stringify(mac):''; if(now===showMac.last) return; showMac.last=now;
  macButton.hidden=!mac; if(!mac){openMac(false);return}
  macButton.innerHTML=GAUGES.map(([k])=>gauge(mac[k].use,mac[k].short)).join('');
  macButton.setAttribute('aria-label','This Mac. '+[...mac.warn,...GAUGES.map(([k,n])=>n+' '+mac[k].says)].join('. '));
  const end=mac.past.length?mac.past[mac.past.length-1][0]:0;
  macPanel.innerHTML=`<h3>${afar?'The crew’s Mac':'This Mac'}<span>Last hour</span></h3>${mac.warn.map(w=>`<p>${esc(w)}</p>`).join('')}${GAUGES.map(([k,n],i)=>`<div class="g${mac[k].short?' short':''}"><span><b>${n}</b><small>${esc(mac[k].says)}</small></span>${hourOf(mac.past,i+1,mac[k].short,end)}</div>`).join('')}`;
  if(!macPanel.hidden) openMac(true);
}
showMac.last='';
/* the bar around it is drawn again now and then; the button itself stays the same one */
function seatMac(home,before=null){if(macButton.parentNode!==home||macButton.nextSibling!==before)home.insertBefore(macButton,before)}
function openMac(on){
  macPanel.hidden=!on; macButton.setAttribute('aria-expanded',on); if(!on) return;
  tip.hidden=true; const r=macButton.getBoundingClientRect(), w=macPanel.offsetWidth;
  macPanel.style.left=clamp(r.left+r.width/2-w/2,12,innerWidth-w-12)+'px'; macPanel.style.top=r.bottom+8+'px';
}
macButton.addEventListener('pointerenter',e=>{if(e.pointerType==='mouse')openMac(true)});
macButton.addEventListener('pointerleave',e=>{if(e.pointerType==='mouse')openMac(false)});
macButton.addEventListener('focus',()=>{if(macButton.matches(':focus-visible'))openMac(true)});
macButton.addEventListener('blur',()=>openMac(false));
macButton.addEventListener('click',e=>{if(e.pointerType!=='mouse')openMac(macPanel.hidden)});
document.addEventListener('pointerdown',e=>{if(!macButton.contains(e.target))openMac(false)},true);
addEventListener('keydown',e=>{if(e.key==='Escape')openMac(false)});
addEventListener('resize',()=>openMac(false));

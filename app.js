const $=s=>document.querySelector(s), view=$('section'), modal=$('dialog'), form=$('form')
const esc=s=>String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('"','&quot;')
let chartSource='signals'
try{chartSource=localStorage.getItem('ember.chartSource')||'signals'}catch{}
// Estimate from measured heat only. Channel 8 is a setpoint, never a sensor.
function measuredHeat(g,now){
 if(!g||!['Connected','Simulated'].includes(g.status)||!Array.isArray(g.rows)||!Number.isFinite(g.t)||now-g.t>90||g.t>now+10)return null
 const usable=g.rows.filter(r=>[5,6,7].includes(r.n)&&Number.isFinite(r.v)&&r.v>0&&r.v<=(r.n===5?650:525)&&now-(r.t??g.t)<=90&&(r.t??g.t)<=now+10)
 const probes=usable.filter(r=>r.n!==5)
 const selected=probes.length?probes:usable
 if(!selected.length)return null
 return {temp:selected.reduce((s,r)=>s+r.v,0)/selected.length,ids:selected.map(r=>r.n)}
}
function grillNotice(g){
 return g?.status==='Off or cooling'?'Off or cooling':g?.status==='Stale'?'Readings stale':g?.status==='Adapter not installed'?'Not configured':g?.status==='Simulated off'?'Off in demo':'No live readings'
}
function sourceButtons(hasGrill=true){
 if(tab==='Live'&&!measuredHeat(state.grill,state.now)){
  const unavailable=hasGrill?'':' disabled'
  const selected=hasGrill?chartSource:'signals'
  return '<div class="switch offlineSwitch">'+btn('signals','Signals',selected==='signals'?'selected':'')+
   ['grill','both'].map((k,i)=>'<button data-a="'+k+'" class="dim '+(selected===k?'selected':'')+'"'+unavailable+'>'+(i?'Both':'GMG')+'<small>'+(hasGrill?'History only':'Offline')+'</small></button>').join('')+'</div>'
 }
 return '<div class="switch">'+[['signals','Signals'],['grill','GMG'],['both','Both']].map(([key,label])=>btn(key,label,chartSource===key?'selected':'')).join('')+'</div>'
}
function sensor(n){
 if(n<5)return 'Signals '+n
 const pos=state.positions?.[n-6]
 return ['GMG pit','GMG probe 1','GMG probe 2','GMG setpoint'][n-5]+(pos?' · '+pos:'')
}
function grillStrip(g){
 if(!measuredHeat(g,state.now))return '<article class="pitIdle"><b>GMG</b><span>'+grillNotice(g)+(state.rows.some(r=>r.v!=null)?' · Signals only':'')+'</span></article>'
 const reading=n=>{const v=g.rows.find(r=>r.n===n)?.v;return v==null?'—':v+'°'}
 return '<article class="pit"><div><small>GMG pit · °F</small><b>'+reading(5)+'</b><small>Set to '+reading(8)+(cook?.info.smokerGoal?' · Goal '+cook.info.smokerGoal+'°':'')+'</small></div><div class="ambient">'+[6,7].map(n=>'<div><span>'+esc(state.positions?.[n-6]||'Probe '+(n-5))+'</span><b>'+reading(n)+'</b></div>').join('')+'</div></article>'
}
function average(points){
 if(!points.length)return 'No readings'
 return (points.reduce((total,p)=>total+p[2],0)/points.length).toFixed(1)+'°F avg'
}
const colors=['#dc5620','#167c74','#97701d','#7864c3'],dot=i=>'<i class=dot style="background:'+colors[i]+'"></i>'
const clock=t=>new Date(t*1000).toLocaleTimeString([],{hour:'numeric',minute:'2-digit'})
const date=t=>new Date(t*1000).toLocaleDateString([],{month:'short',day:'numeric',year:'numeric'})
const duration=t=>Math.floor(t/3600)+'h '+Math.floor(t%3600/60)+'m'
const btn=(a,l,p='')=>'<button type=button class="'+p+'" data-a="'+a+'">'+l+'</button>'
const heading=(title,sub,actions='')=>'<div class=row><div><h1>'+esc(title)+'</h1><small>'+esc(sub)+'</small></div><div class=actions>'+actions+'</div></div>'
const panel=(title,content,action='')=>'<article class=panel><div class=row><h2>'+esc(title)+'</h2>'+action+'</div>'+content+'</article>'
let state,tab='Live',cook,detail,chosen,query='',pair=[],channel=1,range=0,seq=0
// Standalone synthetic demo. No network requests to the journal or devices.
const releaseLink='<a class="releaseLink" href="https://github.com/StryxZilla/SmokerMonitor/releases/latest" target="_blank" rel="noopener noreferrer">Get PitLog for Windows ↗</a>'
const demoKey='ember-smokermonitor-v1'
function sample(t,c){
 const m=(t-c.start)/60,pit=c.setting+5*Math.sin(.48*m)-23*Math.exp(-(((m-53)/2)**2))
 return [44+150*(1-Math.exp(-m*c.speed/100)),40+153*(1-Math.exp(-m*c.speed/128)),pit+Math.sin(m)*3,null,pit,pit-7+3*Math.cos(m*.41),pit+6+4*Math.sin(m*.33),c.setting].map(v=>v==null?null:Math.round(v*10)/10)
}
function newCook(id,start,info,stop=null){
 return {id,start,stop,info,setting:230,speed:1,events:[],photos:[]}
}
function seedDemo(now){
 const cooks=['Sunday brisket','Pepper crust brisket','Oak smoked brisket'].map((title,k)=>{
 const start=now-[0,3,7][k]*86400-5760
 const c=newCook(3-k,start,{title,protein:'Beef',cut:'Brisket',meat:'Beef brisket · 9 lb',recipe:'Black pepper, kosher salt and oak pellets',equipment:'GMG pellet smoker',targets:{1:[165,160,null],2:[165,160,null],3:[230,265,200]},rating:[null,4,5][k],notes:k?'Juicy flat, crisp bark.':''},k?start+14400:null)
 c.setting=[230,245,220][k];c.speed=[1,1.12,.9][k]
 c.events.push({t:start+3180,n:0,note:'Spritz · apple cider'})
 return c
 })
 return {cooks,positions:['',''],minutes:30,plan:null}
}
function historyPoints(c,now){
 if(c.points)return c.points
 const points=[],end=c.stop||now
 const step=Math.max(30,Math.ceil((end-c.start)/3000))
 for(let t=c.start;t<=end;t+=step)sample(t,c).forEach((v,i)=>{if(v!=null&&(i<4||!(c.gaps||[]).some(([a,b])=>t>=a&&t<(b??Infinity))))points.push([i+1,t,v])})
 return points
}
let demo
async function api(path,b){
 const now=Math.floor(Date.now()/1000)
 if(!demo){
  try{demo=JSON.parse(localStorage.getItem(demoKey))}catch{}
  if(!demo){demo=seedDemo(now);try{localStorage.setItem(demoKey,JSON.stringify(demo))}catch{}}
 }
 const active=demo.cooks.find(c=>!c.stop)
 if(path==='/state'){
  const temps=active?sample(now,active):[]
  const rows=['Flat','Point','Pit','Spare'].map((label,i)=>({label,n:i+1,t:now,v:temps[i]??null,status:temps[i]==null?'NO PROBE':'Live',high:[165,165,265,null][i]}))
  const grill=demo.off?{status:'Simulated off',rows:[],t:now}:{status:'Simulated',t:now,rows:temps.slice(4).map((v,i)=>({n:i+5,v}))}
  return {mode:'demo',now,seen:now,grill,rows,minutes:demo.minutes,positions:demo.positions,plan:demo.plan,cooks:demo.cooks.map(({id,start,stop,info,photos})=>({id,start,stop,info,images:photos.slice().reverse()}))}
 }
 if(path.startsWith('/cook/')){
  const c=demo.cooks.find(x=>x.id===+path.slice(6))
  return {points:historyPoints(c,now),events:c.events.map((e,eventId)=>({...e,eventId})).sort((a,b)=>b.t-a.t),photos:c.photos}
 }
 const next=JSON.parse(JSON.stringify(demo)),c=next.cooks.find(x=>x.id===b.id)
 let result
 let id=Math.max(0,...next.cooks.map(x=>x.id))+1
 switch(b.action){
 case 'simulate':{
  next.off=!next.off
  const recording=next.cooks.find(c=>!c.stop)
  if(recording){
   recording.gaps??=[]
   if(next.off)recording.gaps.push([now])
   else if(recording.gaps.length)recording.gaps.at(-1)[1]=now
  }
  break
 }
 case 'delay': next.minutes=Number(b.minutes);break
 case 'positions':next.positions=[b.one,b.two];break
 case 'start':
  if(active)throw Error('A cook is already recording.')
  next.cooks.unshift(newCook(id,now,{...next.plan,title:b.title,targets:b.targets,smokerGoal:b.smokerGoal}));if(next.off)next.cooks[0].gaps=[[now]];next.plan=null;break
 case 'plan':{
  const old=next.cooks.find(x=>x.id===+b.copy)
  const plan={title:b.title,protein:b.protein,cut:b.cut,meat:b.meat}
  if(old)Object.assign(plan,{mirror:old.id,targets:old.info.targets,equipment:old.info.equipment,recipe:old.info.recipe})
  Object.assign(plan,{targets:b.targets,smokerGoal:b.smokerGoal,mirror:old?.id||null})
  if(b.current)Object.assign(next.cooks.find(x=>x.id===b.current).info,plan)
  else next.plan=plan
  break
 }
 case 'event':{
  const event={n:Number(b.n),note:b.note,t:b.t??now}
  if(b.eventId!=null)c.events[b.eventId]=event
  else c.events.push(event)
  break
 }
 case 'end':c.stop=now;c.info.reviewAt=now+next.minutes*60;break
 case 'save':
  if(b.info.targets||'smokerGoal' in b.info){
   const log=(n,label,x,y)=>{
    const show=v=>v==null?'off':v+'°F'
    if(show(x)!==show(y))c.events.unshift({n,t:now,note:label+' · '+show(x)+' → '+show(y)})
   }
   if('smokerGoal' in b.info)log(0,'Smoker goal',c.info.smokerGoal,b.info.smokerGoal)
   if(b.info.targets)for(let n=1;n<=4;n++)['Target','High alert','Low alert'].forEach((l,k)=>log(n,l,c.info.targets?.[n]?.[k],b.info.targets[n]?.[k]))
  }
  Object.assign(c.info,b.info)
  if(b.photo)c.photos.push(b.photo)
  if(b.reviewed||b.info.rating||b.info.notes||b.info.lessons)delete c.info.reviewAt
  break
 case 'merge':
 case 'import':{
  const [header,...lines]=b.csv.trim().split(/\r?\n/),channels=header.split(',').slice(1)
  const points=[]
  for(const line of lines){
   const [date,...values]=line.split(','),t=Date.parse(date)/1000
   if(!/(Z|[+-]\d\d:\d\d)$/i.test(date)||!Number.isFinite(t)||values.length!==channels.length||values.length>4)throw Error('Check the CSV format.')
   values.forEach((v,i)=>{if(!v.trim()||/^(NO PROBE|--|N\/A)$/i.test(v.trim()))return;if(!Number.isFinite(+v))throw Error('Invalid temperature');points.push([i+1,t,+v])})
  }
  if(!points.length)throw Error('No valid readings.')
  points.sort((a,b)=>a[1]-b[1])
  if(b.action==='merge'){
   if(!c?.stop||points[0][1]>c.stop||points.at(-1)[1]<c.start)throw Error('No overlap')
   const existing=historyPoints(c,now),known=new Set(existing.map(([n,t])=>n+':'+t))
   const extra=new Map(points.map(p=>[p[0]+':'+p[1],p]))
   for(const k of known)extra.delete(k)
   if(extra.size){
    c.points=existing.concat([...extra.values()]).sort((a,b)=>a[1]-b[1])
    c.start=Math.min(c.start,c.points[0][1])
    c.stop=Math.max(c.stop,c.points.at(-1)[1])
   }
   result={added:extra.size,total:existing.length+extra.size}
   break
  }
  const entry=newCook(id,points[0][1],{title:b.title,channels},points.at(-1)[1])
  entry.points=points;next.cooks.push(entry);break
 }
 default:throw Error('Unsupported demo action')
 }
 try{localStorage.setItem(demoKey,JSON.stringify(next))}catch{throw Error('Browser storage unavailable or full. Try a smaller photo or file.')}
 demo=next
 return result||b.id||id
}

let hoverPoint=null
function graph(lines,events=[],compare=false){
 const canvas=$('canvas'),ctx=canvas.getContext('2d'),w=canvas.clientWidth,h=canvas.clientHeight
 canvas.width=w*2;canvas.height=h*2;ctx.scale(2,2)
 const all=lines.flatMap(l=>l.points)
 if(!all.length){$('#hover').textContent='No readings for this selection';canvas.hidden=true;return}
 const end=Math.max(60,tab==='Live'&&cook?state.now-cook.start:0,...lines.map(l=>l.points.at(-1)?.[1]||0))
 const begin=range&&!compare?Math.max(0,end-range):0
 let lo=Infinity,hi=-Infinity
 for(const [,t,v] of all)if(t>=begin){lo=Math.min(lo,v);hi=Math.max(hi,v)}
 if(!Number.isFinite(lo)){canvas.hidden=true;$('#hover').textContent='No readings in this window';return}
 lo=Math.floor(lo/25)*25;hi=Math.ceil((hi+1)/25)*25
 const x=t=>42+(w-66)*(t-begin)/(end-begin),y=v=>h-30-(h-55)*(v-lo)/(hi-lo)
 ctx.font='12px system-ui';ctx.fillStyle='#647367'
 const ticks=h<140?2:4
 for(let i=0;i<=ticks;i++){
  let v=lo+(hi-lo)*i/ticks,t=begin+(end-begin)*i/ticks
  ctx.fillText(Math.round(v)+'°',1,y(v)+4);ctx.fillStyle='#ebeae1';ctx.fillRect(40,y(v),w-60,1);ctx.fillStyle='#647367'
  ctx.fillText(t<7200?Math.round(t/60)+'m':(t/3600).toFixed(1)+'h',x(t)-12,h-5)
 }
 let lastLabel=-100
 for(let e of [...events].sort((a,b)=>a.t-b.t))if(e.t>=begin&&e.t<=end){
  ctx.fillStyle='#738276';ctx.fillRect(x(e.t),19,1,h-49);const start=Math.min(w-80,x(e.t)+3);if(start>lastLabel+80){ctx.fillText(e.note.slice(0,11),start,13);lastLabel=start}
 }
 for(let l of lines){
  ctx.setLineDash(l.n===8?[6,4]:[])
  ctx.strokeStyle=ctx.fillStyle=l.color;ctx.lineWidth=l.n>=5?1.8:2.5;ctx.beginPath()
  let prev
  for(let [,t,v] of l.points)if(t>=begin){
   if(prev==null||t-prev>120){ctx.moveTo(x(t),y(v));ctx.fillRect(x(t)-2,y(v)-2,4,4)}
   else ctx.lineTo(x(t),y(v))
   prev=t
  }
  ctx.stroke()
 }
 const baseline=ctx.getImageData(0,0,canvas.width,canvas.height)
 const tip=document.createElement('div'),panel=canvas.closest('.panel')
 tip.className='chartTip';tip.hidden=true;panel.append(tip)
 const hint=$('#hover'),original=hint.textContent
 const outputs=[...panel.querySelectorAll('.traces output')],latest=outputs.map(o=>o.textContent)
 function clear(){
  ctx.putImageData(baseline,0,0)
  tip.hidden=true;hint.textContent=original
  outputs.forEach((el,i)=>el.textContent=latest[i])
  hoverPoint=null
 }
 function inspect(px,py){
  const t=Math.max(begin,Math.min(end,begin+(px-42)/(w-66)*(end-begin)))
  ctx.putImageData(baseline,0,0)
  ctx.fillStyle='#253b3280';ctx.fillRect(x(t),19,1,h-49)
  const heading=(compare?'':clock(cook.start+t)+' · ')+duration(t)+' elapsed'
  hint.textContent=heading
  const values=lines.map((l,i)=>{
   let low=0,high=l.points.length
   while(low<high){
    const mid=(low+high)>>1
    if(l.points[mid][1]<t)low=mid+1
    else high=mid
   }
   const a=l.points[low-1],b=l.points[low]
   const p=a&&(!b||t-a[1]<=b[1]-t)?a:b
   let value='—'
   if(p&&p[1]>=begin&&Math.abs(p[1]-t)<=(l.n>=5?30:60)){
    value=p[2].toFixed(1)+'°F'
    ctx.setLineDash([]);ctx.lineWidth=1.8;ctx.strokeStyle='#fff';ctx.fillStyle=l.color
    ctx.beginPath();ctx.arc(x(p[1]),y(p[2]),4,0,2*Math.PI);ctx.fill();ctx.stroke()
   }
   if(outputs[i])outputs[i].textContent=value
   return '<div><i style="background:'+l.color+'"></i><span>'+esc(l.label)+'</span><b>'+value+'</b></div>'
  })
  tip.innerHTML='<strong>'+heading+'</strong>'+values.join('')
  tip.hidden=false
  const box=panel.getBoundingClientRect(),rect=canvas.getBoundingClientRect()
  const left=rect.left-box.left+x(t),top=rect.top-box.top+py
  const pos=left>box.width/2?left-tip.offsetWidth-14:left+14
  tip.style.left=Math.max(4,Math.min(box.width-tip.offsetWidth-6,pos))+'px'
  tip.style.top=Math.max(4,Math.min(box.height-tip.offsetHeight-6,top-tip.offsetHeight/2))+'px'
 }
 canvas.onpointerdown=canvas.onpointermove=e=>{
  if(e.pointerType==='touch'&&e.type==='pointerdown')canvas.setPointerCapture(e.pointerId)
  hoverPoint={x:e.clientX,y:e.clientY,tab,id:cook?.id}
  inspect(e.offsetX,e.offsetY)
 }
 canvas.onpointerleave=canvas.onpointercancel=clear
 canvas.onpointerup=e=>{if(e.pointerType==='touch')clear()}
 if(hoverPoint&&hoverPoint.tab===tab&&hoverPoint.id===cook?.id){
  const rect=canvas.getBoundingClientRect(),{x,y}=hoverPoint
  if(x>=rect.left&&x<=rect.right&&y>=rect.top&&y<=rect.bottom)inspect(x-rect.left,y-rect.top)
  else clear()
 }
}
function series(d,c,n){return d.points.filter(p=>p[0]===n).map(([i,t,v])=>[i,t-c.start,v])}
function chart(lines,compare=false){
 const latest=Math.max(...lines.map(l=>l.points.at(-1)?.[1]??0))
 const legend=compare?'':'<div class="traces">'+lines.map(l=>{
  const label=l.n<5?l.label:['GMG pit','GMG 1','GMG 2','Setpoint'][l.n-5]
  const offline=tab==='Live'&&l.n>=5&&!measuredHeat(state.grill,state.now)
  return '<div class="'+(offline?'dim':'')+'" title="'+esc(l.label)+'"><span><i class="'+(l.n===8?'dash':'dot')+'" style="color:'+l.color+';background:'+l.color+'"></i>'+esc(label)+'</span><output>'+(!offline&&latest-l.points.at(-1)[1]<90?l.points.at(-1)[2].toFixed(1)+'°':'—')+'</output></div>'
 }).join('')+'</div>'
 return panel(compare?'Elapsed time · °F':'Temperature',legend+'<canvas aria-label="Temperature history"></canvas><div id=hover>Hover or drag for readings · °F</div>',compare?'':'<select id=range aria-label="Time range">'+[0,3600,1800].map((v,i)=>'<option value='+v+(range===v?' selected':'')+'>'+['Full cook','Last hour','Last 30 min'][i]+'</option>').join('')+'</select>')
}
// The simulated sensors are regularly sampled and follow a smooth heating curve.
function simulatedForecast(r,target){
 if(!target||r.v==null||!cook)return {}
 const pts=series(detail,cook,r.n),last=pts.at(-1)
 if(!last||last[1]-pts[0][1]<180)return {reason:'Learning trend'}
 const slopes=[240,480,900].map(span=>{
  const first=pts.find(p=>p[1]>=last[1]-span)
  return (last[2]-first[2])*60/(last[1]-first[1])
 })
 const [short,medium,long]=slopes,rate=.65*short+.25*medium+.1*long
 if(r.n===3)return {rate,reason:'Below target'}
 if(short<.06||rate<.06)return {rate,reason:'Plateau'}
 const heat=measuredHeat(state.grill,state.now),temp=heat?.temp
 if(temp&&temp<=target+1)return {rate,reason:'Check pit heat'}
 const minutes=temp?(temp-r.v)/rate*Math.log1p((target-r.v)/(temp-target)):(target-r.v)/rate
 const margin=Math.min(.7,.1+.5*Math.abs(short-medium)/rate+.175*Math.abs(medium-long)/rate)
 return {rate,minutes,early:minutes*(1-margin),late:minutes*(1+margin),source:temp?'GMG':'Signals'}
}
function card(r){
 const [target,high,low]=cook?.info.targets?.[r.n]||[],v=r.v,col=colors[r.n-1]
 let basis='',trend='Calculating…',eta='Set target'
 const f=simulatedForecast(r,target)
 if(Number.isFinite(f.rate))trend=(f.rate>0?'+':'')+f.rate.toFixed(2)+'°/min'
 if(target){
  basis=f.source
  eta=v!=null&&v>=target?'Target reached':Number.isFinite(f.minutes)?clock(r.t+60*f.early)+' – '+clock(r.t+60*f.late):f.reason||'ETA pending'
 }
  const alert=v!=null&&(r.alarm||(high!=null&&v>=high)||(low!=null&&v<=low))
 const name=esc(r.label)
 if(v==null)return '<div class="inactive"><span>CH '+r.n+' · '+name+'</span><span>'+esc(r.status==='NO PROBE'?'Disconnected':r.status)+'</span></div>'
 return '<div class="reading'+(alert?' alert':'')+'"><div class="probe"><b>'+dot(r.n-1)+name+'</b><small>CH '+r.n+(target?' · '+target+'° target':'')+(basis==='GMG'?(f.disagree?' · GMG spread':' · GMG'):'')+'</small></div><div class="measure"><b>'+v.toFixed(1)+'°</b><small>'+trend+'</small></div>'+
 (target?'<div class="progress"><i style="background:'+col+';width:'+Math.max(0,Math.min(100,v/target*100))+'%"></i></div><small class="eta">'+(eta.includes(' – ')?'Est. '+eta:eta)+'</small>':'')+'</div>'
}

// Phone screens use the available viewport, with tap navigation for longer records.
const phone=()=>matchMedia('(max-width:760px) and (orientation:portrait)').matches
let pane='',page=0,settingsPage='General'
function segments(names,current){
 return '<div class="segments">'+names.map(n=>btn('pane'+n,n,n===current?'selected':'')).join('')+'</div>'
}
function paginate(box){
 const items=[...box.children]
 if(!items.length)return
 const height=box.clientHeight
 if(box.scrollHeight<=height+1){page=0;return}
 const pages=[[]]
 let used=0
 for(const el of items){
  const size=el.offsetHeight+parseFloat(getComputedStyle(box).rowGap||0)
  if(used&&used+size>height-55){pages.push([]);used=0}
  pages.at(-1).push(el);used+=size
 }
 page=Math.min(page,pages.length-1)
 box.replaceChildren(...pages[page])
 box.insertAdjacentHTML('beforeend','<div class="pagenav">'+(page?btn('prev','‹ Prev'):'<span></span>')+'<small>'+(page+1)+' / '+pages.length+'</small>'+(page+1<pages.length?btn('next','Next ›'):'<span></span>')+'</div>')
}
function eventEdit(e){
 return e.eventId==null||/^(Telemetry gap$|(Target|High alert|Low alert|Smoker goal) · )/.test(e.note)?'':btn('changeEvent'+e.eventId,'Edit','link')
}
function eventDialog(c,e,post){
 const kinds=['Wrap','Sear','Rest','Smoker setting','Flip','Pull','Transport','Slice','Spritz','Note']
 const kind=kinds.find(x=>e?.note===x||e?.note.startsWith(x+' · '))||(e?'Note':'Wrap')
 const text=e?(e.note===kind?'':e.note.startsWith(kind+' · ')?e.note.slice(kind.length+3):e.note):''
 const local=t=>{const d=new Date(t*1000);return new Date(d-d.getTimezoneOffset()*60000).toISOString().slice(0,16)}
 const original=e?.t??c.stop??state.now
 const options=kinds.map(x=>'<option'+(kind===x?' selected':'')+'>'+x+'</option>').join('')
 dialog(e?'Edit event':'Add event','<label>When<input type="datetime-local" name=when required min="'+local(c.start)+'" value="'+local(original)+'"></label><div class=filters><label>Event<select name=kind>'+options+'</select></label><label>Channel<select name=n>'+['Entire cook','CH 1','CH 2','CH 3','CH 4'].map((x,n)=>'<option value='+n+(n===e?.n?' selected':'')+'>'+x+'</option>').join('')+'</select></label></div>'+input('note','Details or new setting',text),async d=>{
  const stamp=d.when===local(original)?original:Math.max(c.start,new Date(d.when).getTime()/1000)
  if(d.when<local(c.start)||!Number.isFinite(stamp)||stamp>(c.stop??Date.now()/1000))throw Error('Choose a time during this cook.')
  await post({action:'event',eventId:e?.eventId,t:stamp,n:d.n,note:d.kind+(d.note.trim()?' · '+d.note.trim():'')})
 })
}
function counts(){
 const totals={}
 for(const [n,t] of detail.points){
  const x=totals[n]??={count:0,last:null,gaps:0}
  if(x.last!=null&&t-x.last>(n<=4?120:60))x.gaps++
  x.last=t;x.count++
 }
 return Object.entries(totals).map(([n,x])=>sensor(+n)+' · '+x.count+(x.count===1?' reading':' readings')+(x.gaps?' · '+x.gaps+' gap'+(x.gaps===1?'':'s'):'')).join('\n')||'No samples yet'
}
function editGoals(info,post){
 const field=(name,value,label,min='')=>'<input type=number step=any inputmode=decimal aria-label="'+label+'" name="'+name+'" placeholder="—" '+min+' value="'+esc(value??'')+'">'
 const rows=[1,2,3,4].map(n=>'<b>CH '+n+'</b>'+['Target','High','Low'].map((l,k)=>field('g'+n+k,info.targets?.[n]?.[k],'CH '+n+' '+l,k?'':'min=1 max=1000')).join('')).join('')
 dialog('Targets & alerts · °F','<div class="goalGrid"><span></span><small>Target</small><small>High</small><small>Low</small>'+rows+'</div><label>Smoker goal'+field('pit',info.smokerGoal,'Smoker goal','min=1 max=1000')+'</label><small>Blank turns a setting off. Changes apply to this cook in PitLog only.</small>',async d=>{
  const read=k=>d[k]===''?null:Number(d[k]),targets={}
  for(let n=1;n<=4;n++){
   const values=[0,1,2].map(k=>read('g'+n+k))
   if(values[1]!=null&&values[2]!=null&&values[1]<=values[2])throw Error('CH '+n+' high must exceed low.')
   if(values.some(x=>x!=null))targets[n]=values
  }
  await post({action:'save',info:{targets,smokerGoal:read('pit')}})
 })
}
function phoneCook(live,c,i,rows,lines,hasGrill,hasSignals){
 const tabs=live?['Now','Chart','Log','Notes']:['Photos','Notes','Chart','Log']
 if(!tabs.includes(pane)||!c)pane=!live&&!c?.images?.length?'Notes':tabs[0]
 reminders(state)
 const title=esc(i?.title||state.plan?.title||'Ready to cook')
 const commands=live?(c?btn('event','+ Event','primary')+btn('menu','Options'):btn('plan','Choose cook')+btn('start','Start','primary')):btn('back','‹ Journal')+btn('edit','Edit & rate','primary')
 const subtitle=c?(live?'Recording':' '+date(c.start))+' · '+duration((c.stop||state.now)-c.start)+(i.partial?' · Partial':''):'Automatic detection on'
 view.innerHTML='<div class="phoneTitle"><h1>'+title+'</h1><small>'+esc(subtitle)+'</small></div>'+
 (c?segments(tabs,pane):'')+'<div class="stage"></div><div class="commands">'+commands+'</div>'
 const stage=$('.stage')
 if(pane==='Now'){
  stage.innerHTML=grillStrip(state.grill)+(rows.length?'<div class="signals"><div class="cap">Signals · °F <span>'+(state.seen?clock(state.seen):'')+'</span></div>'+rows.map(r=>'<button class="probeTap" data-a="inspect'+r.n+'">'+card(r)+'</button>').join('')+'</div>':'')
  for(const cls of ['compact','tiny','minimal']){
   if(stage.scrollHeight>stage.clientHeight+1)stage.classList.add(cls)
  }
  if(stage.scrollHeight>stage.clientHeight+1){
   const probes=[...stage.querySelectorAll('.probeTap')]
   stage.querySelector('.signals')?.remove()
   stage.classList.add('pages')
   stage.append(...probes)
   paginate(stage)
  }
 }else if(pane==='Photos'){
  stage.innerHTML='<div id="gallery"></div>'+btn('upload','Add photo')
  galleryGrid(imagesFor(c))
 }else if(pane==='Chart'){
  stage.innerHTML=(hasSignals&&(hasGrill||live)?sourceButtons(hasGrill):'')+chart(lines)
  graph(lines,detail.events.map(e=>({...e,t:e.t-c.start})))
 }else{
  stage.classList.add('pages')
  const entries=[]
  function note(label,value,edit=""){
   if(!value)return
   const chunks=Array.from(String(value))
   const size=Math.max(45,Math.floor((stage.clientHeight-134)/44)*Math.floor((stage.clientWidth-36)/16))
   let part=0
   while(chunks.length){
    let count=Math.min(chunks.length,size),newlines=0
    for(let k=0;k<count;k++)if(chunks[k]==='\n'&&++newlines>=Math.max(1,Math.floor((stage.clientHeight-120)/44))){count=k+1;break}
    entries.push('<div class="note"><small>'+esc(label)+(part++?' · continued':'')+'</small>'+(part===1?edit:'')+'<p class="text">'+esc(chunks.splice(0,count).join(''))+'</p></div>')
   }
  }
  if(pane==='Log'){
   if(!live)entries.push(btn('event','+ Event'))
   for(const e of detail.events)note(clock(e.t)+(e.n?' · CH '+e.n:''),e.note,eventEdit(e))
  }else{
   if(!live)entries.push('<div class=actions>'+btn('merge','Merge CSV')+btn('export','Export JSON','link')+'</div>')
   const old=state.cooks.find(x=>x.id===i.mirror)
   if(old){note('Mirroring',old.info.title);note('Previous lessons',old.info.lessons)}
   note('Cook',i.title)
   note('Readings saved',counts())
   if(i.smokerGoal)note('Smoker goal',i.smokerGoal+'°F')
   fields.forEach(([k,l])=>note(l,i[k]))
   Object.entries(i.targets||{}).forEach(([n,a])=>note('CH '+n,'Target '+(a[0]??'—')+'° · High '+(a[1]??'—')+'° · Low '+(a[2]??'—')+'°'))
   if(live)entries.push(btn('album'+c.id,'Cook photos · '+(c.images?.length||0)))
  }
  stage.innerHTML=entries.join('')||'<div class="note">No events recorded yet.</div>'
  paginate(stage)
 }
}
function phoneSettings(s,active){
 view.innerHTML='<h1>Settings</h1>'+segments(['General','Signals','GMG'],settingsPage)+'<div class="stage pages"></div>'
 const box=$('.stage')
 if(settingsPage==='General')box.innerHTML=panel('Photo reminder','<small>After the cook</small>',btn('delay',s.minutes+' min'))+'<div class="note"><small>Browser storage</small><p>'+esc('Demo only · saved on this device')+'</p>'+releaseLink+'</div><div class="note">Read-only monitoring. Keep native alarms on and verify doneness independently.</div>'
 if(settingsPage==='Signals')box.innerHTML=s.rows.map(r=>btn('probe'+r.n,'<span>CH '+r.n+' · '+esc(r.label)+'</span><span>'+(active?'Targets & alerts':'Details')+' ›</span>','config')).join('')||'<p>No readings yet.</p>'
 if(settingsPage==='GMG')box.innerHTML=panel('GMG',esc(s.grill?.status)+'<p>'+esc(sensor(6))+'</p><p>'+esc(sensor(7))+'</p>',btn('positions','Probe labels'))+btn('simulate',demo.off?'Restore simulated GMG':'Simulate GMG offline','config')
 paginate(box)
}

// Keep the new cook's target values separate from the benchmark and its alarms.
function targetFields(){
 const box=n=>{
  const label=state.rows.find(r=>r.n===n)?.label
  const name=n?'CH '+n+(label?' · '+label:''):'Smoker goal'
  return '<label class="goal"><span>'+esc(name)+'</span><input name="goal'+n+'" type="number" min="1" max="1000" step="any" inputmode="decimal" placeholder="Optional"><small id="ref'+n+'">No benchmark</small></label>'
 }
 return '<div class="targetStep"><h3>Targets · °F</h3><small>Set each probe for this cook. Blank clears a target.</small></div>'+
 '<div class="filters">'+box(1)+box(2)+'</div><div class="filters">'+box(3)+box(4)+'</div>'+
 '<div class="filters">'+box(0)+'<small class="goalHint">Planning only. Grill settings and alert limits stay independent.</small></div>'
}
function loadTargets(info,reference){
 for(let n=0;n<=4;n++){
  const value=obj=>n?obj?.targets?.[n]?.[0]:obj?.smokerGoal
  form.elements['goal'+n].value=value(info)??''
  const ref=value(reference)
  $('#ref'+n).textContent=reference?'Benchmark '+(ref==null?'—':ref+'°'):'No benchmark'
 }
}
function setupGoals(d,base){
 const targets={}
 for(let n=1;n<=4;n++){
  const [,high=null,low=null]=base?.targets?.[n]||[]
  const value=d['goal'+n]
  if(value!==''||high!=null||low!=null)targets[n]=[value===''?null:Number(value),high,low]
 }
 return {targets,smokerGoal:d.goal0===''?null:Number(d.goal0)}
}
function formPages(){
 if(!phone())return
 const controls=form.querySelector(':scope > .actions'),save=controls.querySelector('.primary')
 const pieces=[...form.children].filter(el=>!el.matches('h2,.actions,[role=alert]'))
 const available=(form.querySelector('.targetStep')?Math.min(window.innerHeight-52,modal.clientHeight+80):modal.clientHeight)-form.querySelector('h2').offsetHeight-controls.offsetHeight-78
 if(!form.querySelector('.targetStep')&&modal.scrollHeight<=modal.clientHeight+1)return
 const groups=[[]]
 let used=0
 for(const el of pieces){
  const size=el.offsetHeight+16
  if(used&&(el.matches('.targetStep')||used+size>available-22)){groups.push([]);used=0}
  groups.at(-1).push(el);used+=size
 }
 if(groups.length===1)return
 let current=0
 const prev=document.createElement('button'),next=document.createElement('button')
 prev.type=next.type='button'
 prev.textContent='Back'
 controls.insertBefore(prev,save);controls.append(next)
 const step=document.createElement('small')
 form.querySelector('h2').append(step)
 function show(index){
  current=index
  groups.forEach((items,j)=>items.forEach(el=>el.hidden=j!==index))
  prev.hidden=!index
  next.hidden=index===groups.length-1
  next.textContent='Next'
  if(save)save.hidden=!next.hidden
  step.textContent=' · '+(index+1)+' / '+groups.length
  modal.scrollTop=0
 }
 prev.onclick=()=>show(current-1)
 next.onclick=()=>{
  for(const node of groups[current]){
   for(const field of [node,...node.querySelectorAll('input,textarea,select')]){
    if(field.reportValidity&&!field.reportValidity())return
   }
  }
  show(current+1)
 }
 form.onkeydown=e=>{if(e.key==='Enter'&&e.target.tagName==='INPUT'&&!next.hidden){e.preventDefault();next.click()}}
 show(0)
}

function renderCook(live){
 const c=cook,i=c?.info,rows=state.rows
 const hasGrill=!!detail?.points.some(p=>p[0]>=5&&p[0]<=7)
 const hasSignals=!!detail?.points.some(p=>p[0]<=4)
 const source=!hasGrill?'signals':!hasSignals?'grill':chartSource
 const channels=source==='both'?[1,2,3,4,5,6,7,8]:source==='grill'?[5,6,7,8]:[1,2,3,4]
 const palette=[...colors,'#2148ad','#b2367d','#168899','#535d59']
 const lines=channels.map(n=>({
  n,color:palette[n-1],points:c?series(detail,c,n):[],
  label:n>4?sensor(n):(live?rows.find(r=>r.n===n)?.label:i.channels?.[n-1])||'CH '+n
 })).filter(l=>l.points.length)
 if(phone())return phoneCook(live,c,i,rows,lines,hasGrill,hasSignals)
 if(live){
  const status=c?'Recording · '+duration(state.now-c.start):'Automatic detection on'
  const controls=c?btn('event','+ Add event','primary')+btn('menu','Cook options ▾'):btn('plan','Choose cook')+btn('start','Start cook','primary')
  view.innerHTML='<div class="status"><span>'+esc(status)+'</span><small>'+ (state.seen?'Updated '+clock(state.seen):'')+'</small></div>'+
    '<div class="hero"><h1>'+esc(i?.title||state.plan?.title||'Ready to cook')+'</h1><div class="actions">'+controls+'</div></div>'+
    '<div class="monitor"><div>'+grillStrip(state.grill)+'<article class="panel demoInfo"><small>Interactive demo</small><h2>Try a cook</h2><p>Log a wrap, compare past cooks or switch to GMG on the chart. Readings are simulated and edits stay in this browser.</p>'+releaseLink+'</article></div>'+(rows.length?'<div class="signals"><div class="cap">Signals · °F</div>'+rows.map(card).join('')+'</div>':'')+'</div>'
 }else{
  view.innerHTML=btn('back','← Journal','link')+heading(i.title,date(c.start)+' · '+clock(c.start)+' · '+duration(c.stop-c.start)+(i.partial?' · Partial record':''),btn('edit','Edit & rate','primary')+btn('merge','Merge CSV')+btn('export','Export JSON'))
 }
 if(!live){
  album=imagesFor(c)
  view.innerHTML+=panel('Photos','<div class="tiles">'+album.map(({src},idx)=>btn('zoom'+idx,'<img alt="Cook photo" src="'+esc(src)+'">','tile')).join('')+'</div>',btn('upload','Add photo'))
 }
 if(c&&hasSignals&&(hasGrill||live))view.innerHTML+=sourceButtons(hasGrill)
 if(!c)return
 if(i.mirror){
 let old=state.cooks.find(x=>x.id===i.mirror)
 if(old)view.innerHTML+=panel('Mirroring '+old.info.title,'<p class=text>'+esc([i.meat,i.equipment,i.recipe,old.info.lessons].filter(Boolean).join('\n'))+'</p>')
 }
 view.innerHTML+=chart(lines)+panel('Timeline',detail.events.map(e=>'<div class=line><small>'+clock(e.t)+(e.n?' · CH '+e.n:'')+'</small>　'+esc(e.note)+' '+eventEdit(e)+'</div>').join('')||'<p>Events will appear here.</p>',live?'':btn('event','+ Event'))+
 panel('Cook notes','<div class=line><small>Readings saved</small><p class=text>'+esc(counts())+'</p></div>'+(i.smokerGoal?'<p>Smoker goal · '+i.smokerGoal+'°F</p>':'')+fields.map(([k,l])=>i[k]?'<div class=line><small>'+l+'</small><p class=text>'+esc(i[k])+'</p></div>':'').join('')+Object.entries(i.targets||{}).map(([n,a])=>'<p>CH '+n+' · Target '+(a[0]??'—')+'° · High '+(a[1]??'—')+'° · Low '+(a[2]??'—')+'°</p>').join(''))
 graph(lines,detail.events.map(e=>({...e,t:e.t-c.start})))
}
const cuts={
 Beef:['Brisket','Tri-tip','Chuck roast','Short ribs','Ribs','Ribeye','Prime rib','Steak','Tenderloin','Sirloin','Picanha','Other'],
 Pork:['Shoulder','Pork butt','Baby back ribs','Spare ribs','Ribs','Tenderloin','Loin','Belly','Chops','Ham','Other'],
 Chicken:['Whole','Breast','Thighs','Wings','Drumsticks','Other'],
 Turkey:['Whole','Breast','Thighs','Wings','Other'],
 Lamb:['Leg','Rack','Shoulder','Chops','Other'],
 Venison:['Backstrap','Shoulder','Tenderloin','Other'],
 Fish:['Salmon','Trout','Fillet','Whole','Other'],Other:['Sausage','Other']
}
function options(values,any){
 return '<option value="">'+any+'</option>'+values.map(v=>'<option>'+esc(v)+'</option>').join('')
}
function classify(info){
 const norm=v=>v.toLowerCase().replace(/[^a-z0-9]/g,'')
 const text=norm([info.meat,info.title].join(' '))
 const found=info.protein||Object.keys(cuts).find(k=>text.includes(norm(k)))
 const choices=cuts[found]||Object.values(cuts).flat()
 const cut=info.cut||[...choices].sort((a,b)=>b.length-a.length).find(k=>text.includes(norm(k)))
 const owners=Object.keys(cuts).filter(k=>cuts[k].includes(cut))
 return {protein:found||(owners.length===1?owners[0]:''),cut:cut||''}
}
const fields=[['protein','Meat'],['cut','Cut'],['meat','Cut, pieces, weight & thickness'],['equipment','Smoker & settings'],['recipe','Recipe, rub & method'],['rating','Rating (1–5)'],['notes','Doneness, flavor & texture'],['lessons','What to repeat or change']]
let album=[],photoIndex=0,galleryCook=0
function imagesFor(c){
 return (c.images||[]).map(src=>({src,c}))
}
function cover(c){
 const photos=imagesFor(c)
 return photos.length?'<img loading="lazy" class="cover" alt="" src="'+esc(photos[0].src)+'">':''
}
function galleryGrid(entries){
 album=entries
 const box=$('#gallery')
 const per=phone()?Math.max(2,Math.min(8,Math.floor((box.clientHeight-56)/117)*2)):12
 const pages=Math.max(1,Math.ceil(entries.length/per))
 page=Math.min(page,pages-1)
 box.innerHTML=entries.length?'<div class="tiles">'+entries.slice(page*per,page*per+per).map(({src,c},i)=>btn('zoom'+(page*per+i),'<img src="'+esc(src)+'" alt="'+esc(c.info.title)+'"><span>'+esc(c.info.title)+'</span>','tile')).join('')+'</div>':'<div class="empty"><h2>No photos yet</h2><p>Add a photo to a cook to see it here.</p></div>'
 if(pages>1)box.innerHTML+='<div class="pagenav">'+(page?btn('prev','‹ Prev'):'<span></span>')+'<small>'+(page+1)+' / '+pages+'</small>'+(page+1<pages?btn('next','Next ›'):'<span></span>')+'</div>'
}
function showPhoto(index){
 photoIndex=(index+album.length)%album.length
 const {src,c}=album[photoIndex]
 form.innerHTML='<div class="row"><small>'+date(c.start)+' · '+(photoIndex+1)+' / '+album.length+'</small>'+btn('cancel','Close')+'</div><img class="fullPhoto" src="'+esc(src)+'" alt="'+esc(c.info.title)+'"><div class="photoNav">'+(album.length>1?btn('older','‹'):'')+btn('visit'+c.id,esc(c.info.title)+' ›','visit')+(album.length>1?btn('newer','›'):'')+'</div>'
 if(!modal.open)modal.showModal()
}
function albumView(s){
 const match=s.cooks.find(c=>c.id===galleryCook)
 view.innerHTML=heading('Photo gallery','',btn('back','‹ Journal')+(s.cooks.length?btn('upload','Add photo','primary'):''))+
 '<select id="albumFilter" aria-label="Filter photos by cook"><option value="0">All cooks</option>'+s.cooks.map(c=>'<option value="'+c.id+'" '+(match===c?'selected':'')+'>'+esc(c.info.title)+' · '+date(c.start)+'</option>').join('')+'</select><div id="gallery"></div>'
 galleryGrid((match?[match]:s.cooks).flatMap(imagesFor))
}
function list(){
 $('#list').innerHTML=state.cooks.filter(c=>(JSON.stringify(c.info)+date(c.start)).toLowerCase().includes(query.toLowerCase())).map(c=>btn('open'+c.id,cover(c)+'<div class=row><b>'+esc(c.info.title)+'</b><span>'+(c.stop?(c.info.rating?'★ '+esc(c.info.rating)+'/5':'Review cook'):'Recording')+'</span></div><small>'+date(c.start)+' · '+(c.info.partial?'Partial':duration((c.stop||state.now)-c.start))+(c.images?.length?' · '+c.images.length+' 📷':'')+'</small>','panel list')).join('')||'<p>No matching cooks.</p>'
 if(phone())paginate($('#list'))
}
async function refresh(){
 view.dataset.screen=tab
 const token=++seq
 try{
 let s=await api('/state')
 if(token!==seq)return
 state=s; reminders(s)
 $('#mode').textContent='Demo data'
 $('#backup').textContent=tab==='Settings'&&s.backup?'Browser storage · '+s.backup:''
 let active=s.cooks.find(c=>!c.stop)
 $('aside').textContent=[s.error,...s.rows.filter(r=>r.v!=null&&(r.alarm||active?.info.targets?.[r.n]?.some((x,i)=>x!=null&&(i===1?r.v>=x:i===2&&r.v<=x)))).map(r=>'CH '+r.n+' alert · '+r.v+'°F')].filter(Boolean).join(' · ')
 document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('on',b.dataset.tab===tab||(['Gallery','Detail'].includes(tab)&&b.dataset.tab==='Journal')))
 if(tab==='Settings'){
 cook=active
 if(phone())return phoneSettings(s,active)
 view.innerHTML=heading('Settings','Preferences and connected devices')+
 panel('After the cook','<small>Photo and tasting reminder</small>',btn('delay',s.minutes+' min'))+
 panel('Signals',s.rows.map(r=>btn('probe'+r.n,'<span>CH '+r.n+' · '+esc(r.label)+'</span><span>'+(active?'Targets & alerts':'Details')+' ›</span>','config')).join('')||'<small>No recent readings</small>')+
 panel('GMG','<p>'+esc(s.grill?.status)+'</p><small>Ambient probes · '+esc(s.positions[0]||'Probe 1')+' / '+esc(s.positions[1]||'Probe 2')+'</small>',btn('positions','Probe labels'))+btn('simulate',demo.off?'Restore simulated GMG':'Simulate GMG offline','config')
 return
 }
 if(tab==='Gallery')return albumView(s)
 if(tab==='Journal'){
 view.innerHTML=heading('Cook journal',s.plan?'Next · '+s.plan.title:'Recipes, results and lessons',btn('plan','Plan next','primary')+btn('gallery','Gallery')+btn('import','Import CSV','link'))+'<input id=search type=search aria-label="Search cooks" placeholder="Search cut, recipe, notes or date"><div id=list></div>'
 $('#search').value=query;$('#search').oninput=e=>{query=e.target.value;page=0;list()};list();return
 }
 if(tab==='Compare'){
 const hist=s.cooks.filter(c=>c.stop)
 view.innerHTML=heading('Compare cooks','Aligned from the start of each cook')
 if(hist.length<2){view.innerHTML+='<p>Finish or import two cooks to compare them.</p>';return}
 const cs=[0,1].map(i=>hist.find(c=>c.id===pair[i])||hist[i])
 const ds=await Promise.all(cs.map(c=>api('/cook/'+c.id)))
 if(token!==seq)return
 pair=cs.map(c=>c.id)
 let lines=cs.map((c,i)=>({label:c.info.title,color:colors[i],points:series(ds[i],c,channel)}))
 view.innerHTML+=cs.map((c,i)=>'<label class="compare">'+dot(i)+(c.info.partial?'Partial':duration(c.stop-c.start))+' · '+average(lines[i].points)+(c.info.rating?' · ★ '+esc(c.info.rating):'')+'<select id=pair'+i+'>'+hist.map(h=>'<option value='+h.id+(h.id===c.id?' selected':'')+'>'+esc(h.info.title)+' · '+date(h.start)+'</option>').join('')+'</select></label>').join('')+'<label>Temperature source<select id=channel>'+[1,2,3,4,5,6,7,8].map(n=>'<option value='+n+(n===channel?' selected':'')+'>'+esc(sensor(n))+'</option>').join('')+'</select></label>'+chart(lines,true)
 graph(lines,[],true);return
 }
 let c=tab==='Live'?active:s.cooks.find(c=>c.id===chosen)
 let d=c?await api('/cook/'+c.id):null
 if(token!==seq)return
 cook=c;detail=d;renderCook(tab==='Live')
 }catch(e){$('aside').textContent='Disconnected · Live readings unavailable';if(tab==='Live')view.innerHTML='Reconnecting…'}
}

function input(k,l,v='',type='text'){
 return '<label>'+l+(type==='area'?'<textarea name='+k+'>'+esc(v)+'</textarea>':'<input name='+k+' value="'+esc(v)+'" type='+type+(type==='number'?' step="any"':'')+(k==='rating'?' min=1 max=5':'')+(k==='title'?' required':'')+'>')+'</label>'
}
function dialog(title,body,save){
 form.innerHTML='<h2 tabindex="-1" autofocus>'+title+'</h2>'+body+'<p role=alert></p><div class=actions>'+btn('cancel','Cancel')+(save?'<button class=primary>Save</button>':'')+'</div>'
 modal.showModal()
 modal.scrollTop=0
 form.onkeydown=null
 formPages()
 form.onsubmit=async e=>{
 e.preventDefault()
 if(!save)return
 let submit=form.querySelector('.primary')
 submit.disabled=true
 try{let next=await save(Object.fromEntries(new FormData(form)));modal.close();go(next||tab)}
 catch(err){form.querySelector('p[role]').textContent=err.message}
 finally{submit.disabled=false}
 }
}
function go(name){hoverPoint=null;page=0;pane='';tab=name;range=0;window.scrollTo(0,0);refresh()}
async function photo(file){
 if(!file?.size)return ''
 let img
 try{img=await createImageBitmap(file)}catch{throw Error('This browser could not open the photo. Try a JPEG or PNG copy.')}
 const c=document.createElement('canvas'),ratio=Math.min(1,1440/Math.max(img.width,img.height))
 c.width=img.width*ratio;c.height=img.height*ratio;c.getContext('2d').drawImage(img,0,0,c.width,c.height)
 return c.toDataURL('image/jpeg',.82)
}
document.onclick=e=>{
 let b=e.target.closest('button')
 if(!b)return
 if(b.dataset.tab)return go(b.dataset.tab)
 let a=b.dataset.a,id=cook?.id,i=cook?.info
 if(!a)return
 const post=data=>api('/change',{action:a,id,...data})
 if(a==='gallery'||a.startsWith('album')){galleryCook=+a.slice(5)||0;return go('Gallery')}
 if(a.startsWith('zoom'))return showPhoto(+a.slice(4))
 if(a==='older'||a==='newer')return showPhoto(photoIndex+(a==='older'?-1:1))
 if(a.startsWith('visit')){
  modal.close();chosen=+a.slice(5);go(state.cooks.find(c=>c.id===chosen).stop?'Detail':'Live');pane='Notes';return
 }
 if(a==='upload'){
  const single=tab==='Detail'
  const picker=single?'':'<label>Cook<select name=cid>'+state.cooks.map(c=>'<option value='+c.id+(c.id===galleryCook?' selected':'')+'>'+esc(c.info.title)+' · '+date(c.start)+'</option>').join('')+'</select></label>'
  return dialog('Add photo',picker+'<label>Take or choose a picture<input required name=file type=file accept="image/*"></label>',async d=>{
   const selected=single?id:+d.cid
   await post({action:'save',id:selected,info:{},photo:await photo(d.file)})
   if(galleryCook&&!single)galleryCook=selected
  })
 }
 if(a==='prev'||a==='next'){page=Math.max(0,page+(a==='prev'?-1:1));return tab==='Journal'?list():refresh()}
 if(a.startsWith('pane')){
  if(tab==='Settings')settingsPage=a.slice(4)
  else pane=a.slice(4)
  page=0;return refresh()
 }
 if(a.startsWith('inspect')){
  const r=state.rows.find(x=>x.n===+a.slice(7))
  return dialog('Channel '+r.n,card(r)+'<p>'+esc(r.status)+' · '+(r.t?clock(r.t):'No reading')+'</p><small>'+(measuredHeat(state.grill,state.now)?'GMG estimates use the measured cook-space temperature and recent heating rate.':'Estimates use the recent Signals heating rate.')+' Keep native alarms enabled.</small>')
 }
 if(a==='menu')return dialog('Cook options','<div class="menu">'+btn('goals','Targets & alerts')+btn('apply','Pick cook')+btn('coverage','Saved readings')+btn('edit','Edit cook details')+btn('end','Finish cook','finish')+'</div>')
 if(b.closest('.menu'))modal.close()
 if(a==='goals')return editGoals(i,post)
 if(a==='coverage')return dialog('Saved readings','<p class=text>'+esc(counts())+'</p><small>Gaps between saved readings longer than 2 minutes for Signals or 1 minute for GMG. After finishing, use Merge CSV to add missing Signals readings.</small>')
 if(['signals','grill','both'].includes(a)){
  chartSource=a
  try{localStorage.setItem('ember.chartSource',a)}catch{}
  return refresh()
 }
 if(a==='simulate')return post({}).then(refresh).catch(e=>{$('aside').textContent=e.message})
 if(a==='positions')dialog('Ambient probe labels','<small>Leave empty until you know which socket corresponds to each position. Labels apply to all history.</small>'+input('one','GMG probe 1',state.positions[0])+input('two','GMG probe 2',state.positions[1]),async d=>{await post(d)})
 if(a==='cancel')return modal.close()
 if(a==='back')return go('Journal')
 if(a.startsWith('open')){chosen=+a.slice(4);return go(state.cooks.find(c=>c.id===chosen).stop?'Detail':'Live')}
 if(a.startsWith('review')){
 const review=state.cooks.find(c=>c.id===+a.slice(6))
 if(!review||modal.open)return
 shownReviews.add(review.id)
 dialog('How did it come out?', '<p>'+esc(review.info.title)+'</p>'+(review.images?.length?'<small>'+review.images.length+' saved · no need to upload again</small>':'')+'<label>Add a photo (optional)<input type=file name=file accept="image/*"></label>'+input('notes','Tasting notes',review.info.notes,'area')+input('lessons','Next time',review.info.lessons,'area')+input('rating','Rating (1–5)',review.info.rating,'number')+'<small>Save completes the review. Later keeps the reminder active.</small>',async({file,...info})=>{await post({action:'save',id:review.id,reviewed:true,info,photo:await photo(file)})})
 form.querySelector('[data-a=cancel]').textContent='Later'
 }
 if(a==='delay')dialog('Photo & tasting reminder','<p>Applies to future finishes. Set 0 for immediate review. The review opens in PitLog when due or on your next visit. Uploading a photo alone keeps the reminder active.</p><label>Minutes after finish<input name=minutes type=number min=0 max=10080 required value='+state.minutes+'></label>',async d=>{await post(d)})
 if(a==='apply'||a==='plan'){
 const base=a==='apply'?i:state.plan
 const history=state.cooks.filter(c=>c.stop).map(c=>({...c,...classify(c.info)}))
 dialog(a==='apply'?'Choose this cook':'Plan the next cook',
 '<div class=filters><label>Meat (optional)<select name=protein>'+options(Object.keys(cuts),'Any meat')+'</select></label><label>Cut (optional)<select name=cut></select></label></div>'+
 '<label>Benchmark cook<select name=copy></select></label><small id=count aria-live=polite></small>'+
 input('title','What are you cooking?',base?.title)+input('meat','Weight, pieces & other details',base?.meat)+
 '<p id=preview></p><small>A benchmark copies its recipe and alerts. You can change the targets for this cook.</small>'+targetFields(),
 async d=>{
 const old=history.find(c=>c.id===+d.copy)
 await post({...d,...setupGoals(d,old?.info||base),protein:d.protein||old?.protein||'',cut:d.cut||old?.cut||'',action:'plan',current:a==='apply'?id:null})
 })
 const {protein,cut,copy,title,meat}=form.elements
 let draft=[title.value,meat.value],mirrored=false
 function choose(){
 const old=history.find(c=>c.id===+copy.value)?.info
 if(!mirrored)draft=[title.value,meat.value]
 mirrored=!!old
 loadTargets(old||base,old)
 title.value=old?.title??draft[0]
 meat.value=old?.meat??draft[1]
 $('#preview').textContent=phone()?'':[old?.equipment,old?.recipe,old?.lessons].filter(Boolean).join(' · ')
 }
 function filter(){
 const last=copy.value
 const matches=history.filter(c=>(!protein.value||c.protein===protein.value)&&(!cut.value||c.cut===cut.value))
 copy.innerHTML='<option value="">Custom cook</option>'+matches.map(c=>'<option value='+c.id+'>'+esc(c.info.title)+' · '+date(c.start)+' · ★ '+esc(c.info.rating||'—')+'</option>').join('')
 if(matches.some(c=>c.id===+last))copy.value=last
 else if(last)choose()
 $('#count').textContent=matches.length?matches.length+' matching cook'+(matches.length===1?'':'s'):'No matches. Try another filter or create a custom cook.'
 }
 function updateCuts(){
 const prev=cut.value
 const choices=cuts[protein.value]||[...new Set(Object.values(cuts).flat())].sort()
 cut.innerHTML=options(choices,'Any cut')
 if(choices.includes(prev))cut.value=prev
 filter()
 }
 protein.onchange=updateCuts;cut.onchange=filter;copy.onchange=choose
 protein.value=base?.protein||''
 updateCuts()
 cut.value=base?.cut||''
 filter()
 loadTargets(base,history.find(c=>c.id===base?.mirror)?.info)
 if(base?.mirror&&history.some(c=>c.id===base.mirror)){copy.value=String(base.mirror);mirrored=!!copy.value}
 }
 if(a==='edit')dialog('Cook details',input('title','Name',i.title)+fields.map(([k,l])=>['protein','cut'].includes(k)?'<label>'+l+'<select name='+k+'>'+options(k==='protein'?Object.keys(cuts):[...new Set(Object.values(cuts).flat())].sort(),'Unspecified').replace('<option>'+i[k]+'</option>','<option selected>'+esc(i[k])+'</option>')+'</select></label>':input(k,l,i[k],k==='rating'?'number':['recipe','notes','lessons'].includes(k)?'area':'text')).join('')+'<label>Add photo<input name=file type=file accept="image/*"></label>',async ({file,...info})=>{await post({action:'save',info,photo:await photo(file)})})
 if(a==='start'){
  const plan=state.plan
  dialog('Start cook',input('title','Cook name',plan?.title)+targetFields(),async data=>{await post({title:data.title,...setupGoals(data,plan)})})
  loadTargets(plan,state.cooks.find(c=>c.id===plan?.mirror)?.info)
 }
 if(a==='end')dialog('Finish recording?','<p>This closes the journal entry. The smoker is unaffected.</p>',async()=>{await post({});chosen=id;return 'Detail'})
 if(a==='event')return eventDialog(cook,null,post)
 if(a.startsWith('changeEvent'))return eventDialog(cook,detail.events.find(e=>e.eventId===Number(a.slice(11))),post)
 if(a.startsWith('probe')){
 let n=+a.slice(5),r=state.rows.find(r=>r.n===n),targets={...i?.targets}
 dialog('Channel '+n,'<p>'+esc(r.status)+' · '+(r.t?date(r.t)+' '+clock(r.t):'No telemetry')+'</p><small>Native limits · '+(r.low??'—')+' / '+(r.high??'—')+' °F</small>'+(id?['Target °F','Alert at or above °F','Alert at or below °F'].map((l,j)=>input('x'+j,l,targets[n]?.[j],'number')).join('')+'<small>Visual alerts while open. Blank disables a threshold. ETA uses recent heating and measured GMG heat when available. The range depends on recent heating trends.</small>':'<p>Start a cook to set alerts.</p>'),id?async d=>{targets[n]=Object.values(d).map(x=>x===''?null:+x);await post({action:'save',info:{targets}})}:null)
 }
 if(a==='merge')dialog('Fill gaps from CSV','<p>'+esc(i.title)+'</p><small>Choose only this cook. Include a header, ISO timestamps with UTC offset and 1–4 °F columns in channel order. Existing readings win. The cook expands to include the file.</small><input name=file required type=file accept=".csv">',async d=>{
  let result
  try{result=await post({csv:await d.file.text()})}
  catch{throw Error('Check timestamp offsets, channel columns and overlap with this finished cook.')}
  window.alert(result.added+' new samples added · '+result.total+' saved')
  return 'Detail'
 })
 if(a==='import')dialog('Import archive','<p>CSV with a header, ISO timestamp including offset, then 1–4 channel columns in °F. Leave missing values blank.</p>'+input('title','Cook name')+'<input name=file required type=file accept=".csv">',async d=>{chosen=await post({title:d.title,csv:await d.file.text()});return 'Detail'})
 if(a==='export'){
 let link=document.createElement('a');link.href=URL.createObjectURL(new Blob([JSON.stringify({...cook,...detail})],{type:'application/json'}));link.download='cook-'+id+'.json';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),5000)
 }
}
view.onchange=e=>{
 let k=e.target.id,v=+e.target.value
 if(k==='albumFilter'){galleryCook=v;page=0;albumView(state);return}
 if(k==='channel')channel=v
 if(k==='range'){range=v;e.target.blur()}
 if(k.startsWith('pair'))pair[+k.at(-1)]=v
 refresh()
}
const shownReviews=new Set()
function promptReview(s){
 if(document.hidden||modal.open||document.activeElement?.matches('input,select,textarea')||s.cooks.some(c=>!c.stop))return
 const due=s.cooks.find(c=>c.info.reviewAt&&c.info.reviewAt<=s.now&&!shownReviews.has(c.id))
 if(!due)return
 const button=document.querySelector('#reminders [data-a="review'+due.id+'"]')
 if(button)button.click()
}
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&!modal.open)refresh()})
refresh()
function reminders(s){
 const due=s.cooks.filter(c=>c.info.reviewAt&&c.info.reviewAt<=s.now)
 if(due.length)queueMicrotask(()=>{if(state===s)promptReview(s)})
 if(phone()){
  $('#reminders').innerHTML=due.length&&(tab==='Journal'||tab==='Detail'&&['Notes','Photos'].includes(pane)||tab==='Live'&&(!pane||pane==='Now'))?btn('review'+due[0].id,'Review '+esc(due[0].info.title)+(due.length>1?' + '+(due.length-1):''),'reviewDue'):''
  return
 }
 $('#reminders').innerHTML=due.map(c=>'<div class="warn row">How was '+esc(c.info.title)+'? '+btn('review'+c.id,'Review cook')+'</div>').join('')
}
setInterval(async()=>{
 if(tab==='Live'&&!modal.open&&document.activeElement?.tagName!=='SELECT')refresh()
 else try{let s=await api('/state');state=s;reminders(s)}catch{}
},10000)
window.addEventListener('resize',()=>{if(!modal.open&&document.activeElement?.id!=='search')refresh()})
if('serviceWorker' in navigator)navigator.serviceWorker.register('./sw.js')

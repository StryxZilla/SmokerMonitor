const $=s=>document.querySelector(s), view=$('section'), modal=$('dialog'), form=$('form')
const esc=s=>String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('"','&quot;')
const colors=['#dc5620','#167c74','#97701d','#7864c3'],dot=i=>'<i class=dot style="background:'+colors[i]+'"></i>'
const clock=t=>new Date(t*1000).toLocaleTimeString([],{hour:'numeric',minute:'2-digit'})
const date=t=>new Date(t*1000).toLocaleDateString([],{month:'short',day:'numeric',year:'numeric'})
const duration=t=>Math.floor(t/3600)+'h '+Math.floor(t%3600/60)+'m'
const btn=(a,l,p='')=>'<button type=button class="'+p+'" data-a="'+a+'">'+l+'</button>'
const heading=(title,sub,actions='')=>'<div class=row><div><h1>'+esc(title)+'</h1><small>'+esc(sub)+'</small></div><div class=actions>'+actions+'</div></div>'
const panel=(title,content,action='')=>'<article class=panel><div class=row><h2>'+esc(title)+'</h2>'+action+'</div>'+content+'</article>'
let state,tab='Live',cook,detail,chosen,query='',pair=[],channel=1,range=0,seq=0
async function api(path,body){
 const res=await fetch(path,body?{method:'POST',headers:{'X-Journal':'1'},body:JSON.stringify(body)}:{})
 if(!res.ok)throw Error('Could not save. Check the fields, duplicate imports and connection.')
 return res.json()
}
function graph(lines,events=[],compare=false){
 const canvas=$('canvas'),ctx=canvas.getContext('2d'),w=canvas.clientWidth,h=canvas.clientHeight
 canvas.width=w*2;canvas.height=h*2;ctx.scale(2,2)
 const all=lines.flatMap(l=>l.points)
 if(!all.length){ctx.fillText('No readings for this selection',15,40);return}
 const end=Math.max(60,...lines.map(l=>l.points.at(-1)?.[1]||0))
 const begin=range&&!compare?Math.max(0,end-range):0
 let lo=Infinity,hi=-Infinity
 for(const [,t,v] of all)if(t>=begin){lo=Math.min(lo,v);hi=Math.max(hi,v)}
 lo=Math.floor(lo/25)*25;hi=Math.ceil((hi+1)/25)*25
 const x=t=>42+(w-66)*(t-begin)/(end-begin),y=v=>h-30-(h-55)*(v-lo)/(hi-lo)
 ctx.font='12px system-ui';ctx.fillStyle='#647367'
 for(let i=0;i<=4;i++){
  let v=lo+(hi-lo)*i/4,t=begin+(end-begin)*i/4
  ctx.fillText(Math.round(v)+'°',1,y(v)+4);ctx.fillStyle='#ebeae1';ctx.fillRect(40,y(v),w-60,1);ctx.fillStyle='#647367'
  ctx.fillText(t<7200?Math.round(t/60)+'m':(t/3600).toFixed(1)+'h',x(t)-12,h-5)
 }
 for(let e of events)if(e.t>=begin&&e.t<=end){
  ctx.fillStyle='#738276';ctx.fillRect(x(e.t),19,1,h-49);ctx.fillText(e.note.slice(0,11),Math.min(w-80,x(e.t)+3),13)
 }
 for(let l of lines){
  ctx.strokeStyle=ctx.fillStyle=l.color;ctx.lineWidth=2.5;ctx.beginPath()
  let prev
  for(let [,t,v] of l.points)if(t>=begin){
   if(prev==null||t-prev>120){ctx.moveTo(x(t),y(v));ctx.fillRect(x(t)-2,y(v)-2,4,4)}
   else ctx.lineTo(x(t),y(v))
   prev=t
  }
  ctx.stroke()
 }
 canvas.onpointermove=e=>{
  let t=Math.max(begin,Math.min(end,begin+(e.offsetX-42)/(w-66)*(end-begin)))
  $('#hover').textContent=duration(t)+' · '+lines.map(l=>{
   let p=l.points.reduce((a,b)=>Math.abs(b[1]-t)<Math.abs(a[1]-t)?b:a,[0,Infinity])
   return l.label+' '+(Math.abs(p[1]-t)<90?p[2].toFixed(1)+'°':'—')
  }).join(' · ')
 }
}
function series(d,c,n){return d.points.filter(p=>p[0]===n).map(([i,t,v])=>[i,t-c.start,v])}
function chart(lines,compare=false){
 return panel(compare?'Elapsed time · °F':'Temperature · °F','<div class="actions legend">'+lines.map(l=>'<span><i class=dot style="background:'+l.color+'"></i>'+esc(l.label)+'</span>').join('')+'</div><canvas aria-label="Temperature history"></canvas><div id=hover>Trace the graph for readings</div>',compare?'':'<select id=range aria-label="Time range">'+[0,3600,1800].map((v,i)=>'<option value='+v+(range===v?' selected':'')+'>'+['Full cook','Last hour','Last 30 min'][i]+'</option>').join('')+'</select>')
}
function card(r){
 const [target,high,low]=cook?.info.targets?.[r.n]||[],v=r.v,col=colors[r.n-1]
 let trend='Waiting for trend',eta='Set target',pts=cook?series(detail,cook,r.n):[]
 pts=pts.filter(p=>p[1]>=pts.at(-1)[1]-600)
 if(v!=null&&pts.length>=3&&pts.at(-1)[1]-pts[0][1]>=180&&pts.every((p,i)=>!i||p[1]-pts[i-1][1]<=120)){
  let rate=60*(v-pts[0][2])/(pts.at(-1)[1]-pts[0][1])
  trend=(rate>0?'+':'')+rate.toFixed(2)+'°/min'
  let m=(target-v)/rate
  if(target)eta=v>=target?'Target reached':rate<.08||m>720?'ETA uncertain':clock(state.now+m*45)+' – '+clock(state.now+m*75)
 }else if(target)eta='ETA pending'
 const alert=v!=null&&(r.alarm||(high!=null&&v>=high)||(low!=null&&v<=low))
 return btn('probe'+r.n,'<div>'+dot(r.n-1)+'CH '+r.n+' · '+esc(r.label)+'</div><div class=num>'+(v==null?'—':v.toFixed(1)+'<small> °F</small>')+'</div><small>'+(v==null?esc(r.status):trend)+'</small><div class=bar><div style="background:'+col+';width:'+Math.max(0,Math.min(100,target&&v!=null?v/target*100:0))+'%"></div></div><small>'+(v==null?'No live data':(target?'Target '+target+'°':'No target')+'<br>'+eta)+'</small>'+(alert?'<div class=warn>Temperature alert</div>':''),'card'+(v==null?' muted':''))
}
function renderCook(live){
 const c=cook,i=c?.info,rows=state.rows
 const lines=[1,2,3,4].map(n=>({label:(live?rows.find(r=>r.n===n)?.label:i.channels?.[n-1])||'CH '+n,color:colors[n-1],points:c?series(detail,c,n):[]})).filter(l=>l.points.length)
 view.innerHTML=(live?'<span class=badge>'+ (c?'● Recording':'Monitoring')+'</span> '+(state.seen?'<small> Last poll '+clock(state.seen)+'</small>':''):btn('back','← Journal'))+
 heading(i?.title||state.plan?.title||'Waiting for a cook',c?date(c.start)+' · '+clock(c.start)+' · '+duration((c.stop||state.now)-c.start)+(i.partial?' · Partial record':''):'Automatic detection is on',c?(live?btn('apply','Pick cook'):'')+btn('edit',live?'Details':'Edit & rate')+(live?btn('end','Finish')+btn('event','+ Event','primary'):btn('export','Export JSON')):btn('start','Start cook','primary'))+
 (live?'<div class=grid>'+rows.map(card).join('')+'</div>':'')
 view.innerHTML+='<div class="row line"><small>Next · '+esc(state.plan?.title||'No cook planned')+'</small><div class=actions>'+btn('plan','Plan next')+btn('delay','Reminder · '+state.minutes+' min')+'</div></div>'
 if(!c)return
 if(i.mirror){
 let old=state.cooks.find(x=>x.id===i.mirror)
 if(old)view.innerHTML+=panel('Mirroring '+old.info.title,'<p class=text>'+esc([i.meat,i.equipment,i.recipe,old.info.lessons].filter(Boolean).join('\n'))+'</p>')
 }
 view.innerHTML+=chart(lines)+panel('Timeline',detail.events.map(e=>'<div class=line><small>'+clock(e.t)+(e.n?' · CH '+e.n:'')+'</small>　'+esc(e.note)+'</div>').join('')||'<p>Events will appear here.</p>')+
 panel('Cook notes',fields.map(([k,l])=>i[k]?'<div class=line><small>'+l+'</small><p class=text>'+esc(i[k])+'</p></div>':'').join('')+Object.entries(i.targets||{}).map(([n,a])=>'<p>CH '+n+' · Target '+(a[0]??'—')+'° · High '+(a[1]??'—')+'° · Low '+(a[2]??'—')+'°</p>').join('')+detail.photos.map(p=>'<img class=photo alt="Cook photo" src="'+esc(p)+'">').join(''))
 graph(lines,detail.events.map(e=>({...e,t:e.t-c.start})))
}
const fields=[['meat','Cut, pieces, weight & thickness'],['equipment','Smoker & settings'],['recipe','Recipe, rub & method'],['rating','Rating (1–5)'],['notes','Doneness, flavor & texture'],['lessons','What to repeat or change']]
function list(){
 $('#list').innerHTML=state.cooks.filter(c=>(JSON.stringify(c.info)+date(c.start)).toLowerCase().includes(query.toLowerCase())).map(c=>btn('open'+c.id,'<div class=row><b>'+esc(c.info.title)+'</b><span>'+(c.stop?(c.info.rating?'★ '+esc(c.info.rating)+'/5':'Review cook'):'Recording')+'</span></div><small>'+date(c.start)+' · '+(c.info.partial?'Partial':duration((c.stop||state.now)-c.start))+' · '+esc(c.info.meat)+'</small>','panel list')).join('')||'<p>No matching cooks.</p>'
}
async function refresh(){
 const token=++seq
 try{
 let s=await api('/state')
 if(token!==seq)return
 state=s; reminders(s)
 $('#mode').textContent=s.mode==='demo'?'Demo data':'Signals'
 $('#backup').textContent=s.backup?'Daily snapshot · '+s.backup:''
 let active=s.cooks.find(c=>!c.stop)
 $('aside').textContent=[s.error,...s.rows.filter(r=>r.v!=null&&(r.alarm||active?.info.targets?.[r.n]?.some((x,i)=>x!=null&&(i===1?r.v>=x:i===2&&r.v<=x)))).map(r=>'CH '+r.n+' alert · '+r.v+'°F')].filter(Boolean).join(' · ')
 document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('on',b.dataset.tab===tab))
 if(tab==='Journal'){
 view.innerHTML=heading('Cook journal','Recipes, results and lessons',btn('import','Import CSV'))+'<input id=search placeholder="Search cut, recipe, notes or date"><div id=list></div>'
 $('#search').value=query;$('#search').oninput=e=>{query=e.target.value;list()};list();return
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
 view.innerHTML+=cs.map((c,i)=>'<label>'+dot(i)+duration(c.stop-c.start)+' · ★ '+esc(c.info.rating||'Unrated')+'<select id=pair'+i+'>'+hist.map(h=>'<option value='+h.id+(h.id===c.id?' selected':'')+'>'+esc(h.info.title)+' · '+date(h.start)+'</option>').join('')+'</select></label>').join('')+'<select id=channel>'+[1,2,3,4].map(n=>'<option value='+n+(n===channel?' selected':'')+'>Channel '+n+'</option>').join('')+'</select>'+chart(lines,true)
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
 form.innerHTML='<h2>'+title+'</h2>'+body+'<p role=alert></p><div class=actions>'+btn('cancel','Cancel')+(save?'<button class=primary>Save</button>':'')+'</div>'
 modal.showModal()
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
function go(name){tab=name;range=0;window.scrollTo(0,0);refresh()}
async function photo(file){
 if(!file?.size)return ''
 const img=await createImageBitmap(file),c=document.createElement('canvas'),ratio=Math.min(1,1440/Math.max(img.width,img.height))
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
 if(a==='cancel')return modal.close()
 if(a==='back')return go('Journal')
 if(a.startsWith('open')){chosen=+a.slice(4);return go(state.cooks.find(c=>c.id===chosen).stop?'Detail':'Live')}
 if(a.startsWith('review')){
 const review=state.cooks.find(c=>c.id===+a.slice(6))
 dialog('How did it come out?', '<p>'+esc(review.info.title)+'</p><label>Take or choose a photo<input type=file name=file accept="image/*"></label>'+input('notes','Tasting notes',review.info.notes,'area')+input('lessons','Next time',review.info.lessons,'area')+input('rating','Rating (1–5)',review.info.rating,'number')+'<small>Save to dismiss this reminder.</small>',async({file,...info})=>{await post({action:'save',id:review.id,reviewed:true,info,photo:await photo(file)})})
 }
 if(a==='delay')dialog('Photo & tasting reminder','<p>Applies to future finishes. Set 0 for immediate review. Appears in Ember when open or on return.</p><label>Minutes after finish<input name=minutes type=number min=0 max=10080 required value='+state.minutes+'></label>',async d=>{await post(d)})
 if(a==='apply'||a==='plan'){
 let base=a==='apply'?i:state.plan
 dialog(a==='apply'?'Choose this cook':'Plan the next cook','<label>Mirror a finished cook<select name=copy><option value="">Custom cook</option>'+state.cooks.filter(c=>c.stop).map(c=>'<option value='+c.id+'>'+esc(c.info.title)+' · '+date(c.start)+' · ★ '+esc(c.info.rating||'—')+'</option>').join('')+'</select></label>'+input('title','What are you cooking?',base?.title)+input('meat','Cut, weight & pieces',base?.meat)+'<p id=preview></p><small>Copies recipe, smoker settings and targets. Verify probe assignments. '+(a==='plan'?'Applies on the next manual or automatic start.':'Replaces these details on this recording.')+'</small>',async d=>{await post({...d,action:'plan',current:a==='apply'?id:null})})
 form.elements.copy.onchange=e=>{
 const old=state.cooks.find(c=>c.id===+e.target.value)?.info
 form.elements.title.value=old?.title||''
 form.elements.meat.value=old?.meat||''
 $('#preview').textContent=[old?.equipment,old?.recipe,old?.lessons].filter(Boolean).join(' · ')
 }
 }
 if(a==='edit')dialog('Cook details',input('title','Name',i.title)+fields.map(([k,l])=>input(k,l,i[k],k==='rating'?'number':['recipe','notes','lessons'].includes(k)?'area':'text')).join('')+'<label>Add photo<input name=file type=file accept="image/*"></label>',async ({file,...info})=>{await post({action:'save',info,photo:await photo(file)})})
 if(a==='start')dialog('Start cook',input('title','Cook name',state.plan?.title),async data=>{await post(data)})
 if(a==='end')dialog('Finish recording?','<p>This closes the journal entry. The smoker is unaffected.</p>',async()=>{await post({});chosen=id;return 'Detail'})
 if(a==='event')dialog('Add event','<select name=kind>'+['Wrap','Sear','Rest','Smoker setting','Flip','Pull','Transport','Slice','Spritz','Note'].map(x=>'<option>'+x+'</option>').join('')+'</select><select name=n><option value=0>Entire cook</option>'+[1,2,3,4].map(n=>'<option value='+n+'>CH '+n+'</option>').join('')+'</select>'+input('note','Details or new setting'),async d=>{await post({n:d.n,note:d.kind+(d.note?' · '+d.note:'')})})
 if(a.startsWith('probe')){
 let n=+a.slice(5),r=state.rows.find(r=>r.n===n),targets={...i?.targets}
 dialog('Channel '+n,'<p>'+esc(r.status)+' · '+(r.t?date(r.t)+' '+clock(r.t):'No telemetry')+'</p><small>Native limits · '+(r.low??'—')+' / '+(r.high??'—')+' °F</small>'+(id?['Target °F','Alert at or above °F','Alert at or below °F'].map((l,j)=>input('x'+j,l,targets[n]?.[j],'number')).join('')+'<small>Visual alerts while open. Blank disables a threshold. ETA uses the last 10 minutes and a ±25% time window.</small>':'<p>Start a cook to set alerts.</p>'),id?async d=>{targets[n]=Object.values(d).map(x=>x===''?null:+x);await post({action:'save',info:{targets}})}:null)
 }
 if(a==='import')dialog('Import archive','<p>CSV with a header, ISO timestamp including offset, then 1–4 channel columns in °F. Leave missing values blank.</p>'+input('title','Cook name')+'<input name=file required type=file accept=".csv">',async d=>{chosen=await post({title:d.title,csv:await d.file.text()});return 'Detail'})
 if(a==='export'){
 let link=document.createElement('a');link.href=URL.createObjectURL(new Blob([JSON.stringify({...cook,...detail})],{type:'application/json'}));link.download='cook-'+id+'.json';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),5000)
 }
}
view.onchange=e=>{
 let k=e.target.id,v=+e.target.value
 if(k==='channel')channel=v
 if(k==='range')range=v
 if(k.startsWith('pair'))pair[+k.at(-1)]=v
 refresh()
}
refresh()
function reminders(s){
 $('#reminders').innerHTML=s.cooks.filter(c=>c.info.reviewAt&&c.info.reviewAt<=s.now).map(c=>'<div class="warn row">How was '+esc(c.info.title)+'? '+btn('review'+c.id,'Add photo & comments')+'</div>').join('')
}
setInterval(async()=>{
 if(tab==='Live')refresh()
 else try{let s=await api('/state');state=s;reminders(s)}catch{}
},10000)
window.addEventListener('resize',()=>{if(!modal.open&&tab!=='Journal')refresh()})
if('serviceWorker' in navigator)navigator.serviceWorker.register('/sw.js')



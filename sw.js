self.addEventListener('fetch',event=>{
 if(event.request.mode==='navigate') event.respondWith(fetch(event.request).catch(()=>new Response("PitLog is offline. Reconnect to see current temperatures. Keep native alarms enabled.",{headers:{"Content-Type":"text/plain"}})))
})

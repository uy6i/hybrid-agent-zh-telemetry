'use strict';
(() => {
 const button=$('followAI'), notice=$('syncNotice'), view=$('syncView');
 const session=document.querySelector('meta[name=session]');
 const initial=new URL(location.href);
 let follow=sessionStorage.getItem('hybridFollow')!=='off';
 let socket, retry, timeout, fallback, retryDelay=600, stopped=false, online=false;
 let initialized=false, suggestion, navigation=0, firstSync=true;
 let inbox=[];
 try{inbox=JSON.parse(sessionStorage.getItem('hybrid-notices')||'[]')}catch{}
 function paintQueue(){
  sessionStorage.setItem('hybrid-notices',JSON.stringify(inbox));
  suggestion=inbox[0];notice.hidden=!suggestion;
  if(!suggestion)return;
  const name=projects.find(p=>p.id===suggestion.project)?.name;
  $('syncText').textContent=(name?name+' · ':'')+'收到新 AI 任务'+(inbox.length>1?'（'+inbox.length+'）':'')
 }
 const sameRoom=(a,b)=>a.project===b.project&&a.room===b.room;
 const viewing=item=>item.project===project&&item.room===room&&item.tid===Team.focusId(room);
 function remember(item){
  if(viewing(item))return;
  inbox=inbox.filter(other=>!sameRoom(other,item));
  inbox.push(item)
 }
 async function checkInbox(batch){
  const available=projects.filter(p=>!p.hidden&&p.available);
  const results=await Promise.allSettled(available.map(async p=>{
   const mark='hybrid-last.'+p.id,old=sessionStorage.getItem(mark);
   const data=await api('inbox',{project:p.id,after:old??Number.MAX_SAFE_INTEGER});
   return {id:p.id,mark,old,...data}
  }));
  const restore=firstSync&&(initial.searchParams.get('follow')==='1'||!initial.hash&&!initial.searchParams.has('new'));
  const scoped=restore&&!initial.hash&&initial.searchParams.get('project');
  const candidates=[];
  inbox=inbox.filter(item=>available.some(p=>p.id===item.project)&&!viewing(item));
  for(const result of results){
   if(result.status==='rejected')continue;
   const {id,mark,old,items,latest}=result.value;
   sessionStorage.setItem(mark,String(latest?.seq||0));
   if(!latest)continue;
   const incoming=old!==null?items:[];
   for(const item of incoming)remember({project:id,...item});
   // A task started before the page connected is still the active target.
   // Preserve explicit links on the first load, including historical rounds.
   const atHome=restore&&(!scoped||scoped==='default'||scoped===id);
   if(batch.catchUp||batch.external===id||atHome||!firstSync&&incoming.length)
    candidates.push({project:id,...latest})
  }
  if(results.length&&results.every(x=>x.status==='rejected'))throw results[0].reason;
  firstSync=false;
  inbox.sort((a,b)=>b.stamp-a.stamp);paintQueue();
  return candidates.sort((a,b)=>b.stamp-a.stamp)[0]
 }
 const url=(item,auto)=>'?project='+encodeURIComponent(item.project)+'&view=team'+
  (item.tid?'&tid='+encodeURIComponent(item.tid):'')+(auto?'&follow=1':'')+'#'+encodeURIComponent(item.room);

 function paint(){
  const state=online?'实时同步已连接':'实时连接恢复中，暂用定时刷新';
  const action=follow?'自动打开新 AI 任务':'只更新列表和当前对话';
  button.dataset.online=String(online);
  button.setAttribute('aria-pressed',String(follow));
  button.title=state+' · '+action+'。点击切换';
  button.setAttribute('aria-label','跟随 AI，'+state);
  $('followLabel').textContent=online?(follow?'跟随 AI':'仅同步'):'重连中';
 }
 button.onclick=()=>{
  follow=!follow;
  sessionStorage.setItem('hybridFollow',follow?'on':'off');
  paint();
  if(follow)queue({inbox:true,catchUp:true,catalog:true,list:true,detail:true});
  toast(follow?'将自动打开新 AI 任务，输入时只提醒':'只同步列表和当前对话，不自动跳转')
 };
 function dismiss(){inbox.shift();paintQueue()}
 $('syncDismiss').onclick=dismiss;
 document.addEventListener('hybrid:navigate',()=>{
  navigation++;
  inbox=inbox.filter(x=>x.project!==project||x.room!==room);paintQueue()
 });
 function protectedInput(cross){
  return submitting||changingPermission||dialog.open||!$('popup').hidden||dictation||
   Studio.protected()||files.length||edit||$('input').value.length||cross&&drafts.size
 }
 function enter(event,auto=false){
  inbox=inbox.filter(x=>!sameRoom(x,event));paintQueue();
  if(event.project!==project){location.replace(url(event,auto));return}
  Team.focus(event.room,event.tid||'',auto);
  filter='';openRoom(event.room)
 }
 view.onclick=()=>{
  if(!suggestion)return;
  if(protectedInput(suggestion.project!==project)){
   window.open(url(suggestion),'_blank','noopener');dismiss();
   return
  }
  enter(suggestion)
 };

 // Coalesce fast start/model/finish bursts. Fetch authoritative data over HTTP.
 let changes={}, scheduled, working=false;
 function queue(change){
  Object.assign(changes,change);
  if(!working&&!scheduled)scheduled=setTimeout(flush,55)
 }
 async function flush(){
  scheduled=null;
  if(stopped)return;
  if(submitting){scheduled=setTimeout(flush,200);return}
  const batch=changes;changes={};working=true;
  try{
   if(!initialized){await startDesk();initialized=true;batch.inbox=true}
   else{
    if(batch.catalog)await renderProjects(true);
    if(batch.list)await refresh();
   }
   const before=batch.navigation??navigation;
   const next=batch.inbox&&await checkInbox(batch);
   if(next&&!viewing(next)){
    const cross=next.project!==project;
    if(follow&&!batch.held&&before===navigation&&!protectedInput(cross)&&!root.classList.contains('open')){
     enter(next,true);return
    }
    remember(next);paintQueue()
   }
   if(room&&batch.detail)await load()
  }catch(e){
   if(!stopped){
    changes={...batch,...changes};
    scheduled=setTimeout(flush,3000);
    if(!initialized)$('connected').textContent='正在重连';
    else if(online)error(e)
   }
  }finally{
   working=false;
   if(Object.keys(changes).length&&!scheduled&&!stopped)queue({})
  }
 }
 function onChange(event){
  if(event.event==='journal'){if(event.project===project)Hub.remote(event.room);return}
  if(event.event==='flow_done'&&event.project!==project)toast('其他分区的协作任务需要查看');
  if(event.event==='schedule'){toast('定时任务需要确认，请打开协作与工具。');return}
  if(event.event==='text'){if(event.project===project&&event.room===room)Studio.partial();return}
  const sync=event.event==='ready'||event.event==='sync';
  const change={};
  if(event.follow||sync)change.inbox=true;
  if(sync||event.follow||event.event==='projects')change.catalog=true;
  if(sync||event.event==='settings'||event.project===project){
   change.list=true;
   if(sync||event.room===room)change.detail=true
  }
  if(event.follow){
   change.external=event.project;
   if(initialized)change.navigation=navigation;
   change.held=!follow||protectedInput(event.project!==project)||root.classList.contains('open')
  }
  if(Object.keys(change).length)queue(change)
 }

 function offline(){
  online=false;paint();
  if(!fallback)fallback=setInterval(()=>{
   if(!document.hidden||busy)queue({list:true,detail:true,catalog:true,inbox:true})
  },4500)
 }
 async function reconnect(expired){
  if(stopped)return;
  offline();
  if(expired){
   try{
    const response=await fetch('/',{cache:'no-store',redirect:'error',signal:AbortSignal.timeout(5000)});
    const html=new DOMParser().parseFromString(await response.text(),'text/html');
    const next=html.querySelector('meta[name=session]')?.content;
    if(response.ok&&/^[a-f0-9]{48}$/.test(next)){session.content=next;grant=''}
   }catch{}
  }
  if(stopped)return;
  clearTimeout(retry);
  retry=setTimeout(connect,retryDelay+Math.random()*200);
  retryDelay=Math.min(12000,retryDelay*2)
 }
 function connect(){
  if(stopped)return;
  let ws;
  try{ws=new WebSocket('ws://'+location.host+'/ws')}catch{reconnect(false);return}
  socket=ws;
  timeout=setTimeout(()=>ws.close(),8000);
  ws.onopen=()=>ws.send(session.content);
  ws.onmessage=e=>{
   if(ws!==socket)return;
   const event=JSON.parse(e.data);
   if(event.event==='ready'){
    clearTimeout(timeout);clearInterval(fallback);fallback=null;
    online=true;retryDelay=600;paint()
   }
   onChange(event)
  };
  ws.onclose=e=>{
   if(ws!==socket)return;
   clearTimeout(timeout);socket=null;reconnect(e.code===4403)
  }
 }
 window.addEventListener('pagehide',()=>{
  stopped=true;clearTimeout(retry);clearTimeout(timeout);clearInterval(fallback);fallback=null;
  const old=socket;socket=null;old?.close()
 });
 window.addEventListener('pageshow',e=>{
  if(e.persisted){stopped=false;offline();connect()}
 });
 document.addEventListener('visibilitychange',()=>{
  if(!document.hidden&&!stopped)queue({list:true,detail:true,catalog:true,inbox:true})
 });
 paint();connect();queue({list:true})
})();

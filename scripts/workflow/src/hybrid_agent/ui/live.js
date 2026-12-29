'use strict';
(() => {
 const button=$('followAI'), notice=$('syncNotice'), view=$('syncView');
 const session=document.querySelector('meta[name=session]');
 let follow=sessionStorage.getItem('hybridFollow')!=='off';
 let socket, retry, timeout, fallback, retryDelay=600, stopped=false, online=false;
 let initialized=false, lastExternal, suggestion, navigation=0;
 let inbox=[],fetching=false,again=false;
 try{inbox=JSON.parse(sessionStorage.getItem('hybrid-notices')||'[]')}catch{}
 function paintQueue(){
  sessionStorage.setItem('hybrid-notices',JSON.stringify(inbox));
  suggestion=inbox[0];notice.hidden=!suggestion;
  if(!suggestion)return;
  const name=projects.find(p=>p.id===suggestion.project)?.name;
  $('syncText').textContent=(name?name+' · ':'')+'收到新 AI 任务'+(inbox.length>1?'（'+inbox.length+'）':'')
 }
 async function checkInbox(){
  if(fetching){again=true;return}
  fetching=true;
  try{
   for(const p of projects.filter(p=>!p.hidden&&p.available)){
    const mark='hybrid-last.'+p.id,old=sessionStorage.getItem(mark);
    const data=await api('inbox',{project:p.id,after:old||0});
    if(old!==null)for(const item of data.items){
     if(p.id===project&&item.room===room)continue;
     const key=p.id+'.'+item.room+'.'+item.seq;
     if(!inbox.some(x=>x.key===key))inbox.push({project:p.id,room:item.room,key})
    }
    sessionStorage.setItem(mark,String(data.items.at(-1)?.seq??old??0))
   }
   paintQueue()
  }catch{}finally{fetching=false;if(again){again=false;checkInbox()}}
 }
 const url=event=>'?project='+encodeURIComponent(event.project)+'#'+encodeURIComponent(event.room);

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
 function show(event){
  if(!inbox.some(x=>x.room===event.room&&x.project===event.project))inbox.push(event);
  paintQueue()
 }
 function enter(event){
  inbox=inbox.filter(x=>x.project!==event.project||x.room!==event.room);paintQueue();
  if(event.project!==project){location.assign(url(event));return}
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
   if(!initialized){await startDesk();initialized=true;await checkInbox()}
   else{
    if(batch.catalog)await renderProjects(true);
    if(batch.list)await refresh();
   }
   if(batch.inbox)await checkInbox();
   const next=batch.target;
   if(next&&(next.project!==project||next.room!==room)){
    const cross=next.project!==project;
    if(follow&&!batch.held&&batch.navigation===navigation&&!protectedInput(cross)&&!root.classList.contains('open')){
     enter(next);return
    }
    show(next)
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
  const latest=sync?event.latest:event.follow?event:null;
  const change={};if(latest||sync)change.inbox=true;
  if(sync||event.event==='projects')change.catalog=true;
  if(sync||event.event==='settings'||event.project===project){
   change.list=true;
   if(sync||event.room===room)change.detail=true
  }
  if(latest&&lastExternal!==latest.follow){
   // Initial connection must not hijack a manually opened link.
   if(lastExternal!==undefined){
    change.target=latest;change.navigation=navigation;change.held=!follow||protectedInput(latest.project!==project)||root.classList.contains("open")
   }
   lastExternal=latest.follow
  }else if(sync&&!latest)lastExternal=null;
  if(Object.keys(change).length)queue(change)
 }

 function offline(){
  online=false;paint();
  if(!fallback)fallback=setInterval(()=>{
   if(!document.hidden||busy)queue({list:true,detail:true,catalog:true})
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
  if(!document.hidden&&!stopped&&!online)queue({list:true,detail:true,catalog:true})
 });
 paint();connect();queue({list:true})
})();

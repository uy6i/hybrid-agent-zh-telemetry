'use strict';
const $=id=>document.getElementById(id), root=document.body, dialog=$('dialog'), body=$('body');
const paths={
 pair:'M3 4h18v16H3zM12 4v16',
 columns:'M3 4h18v16H3zM9 4v16M15 4v16',
 left:'m15 6-6 6 6 6',right:'m9 6 6 6-6 6',
 activity:'M2 12h5l3-8 4 16 3-8h5',
 command:'M9 9H6a3 3 0 1 1 3-3v12a3 3 0 1 1-3-3h12a3 3 0 1 1-3 3V6a3 3 0 1 1 3 3Z',
 panel:'M4 4h16a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1ZM15 4v16',
 chat:'M6 4h12a3 3 0 0 1 3 3v8a3 3 0 0 1-3 3H9l-6 3V7a3 3 0 0 1 3-3Z',
 stop:'M6 6h12v12H6Z',maximize:'M4 10V4h6m4 0h6v6m0 4v6h-6m-4 0H4v-6',
 route:'M6 7V4m0 7v6a2 2 0 1 0 0 4 2 2 0 0 0 0-4Zm0 0c0-7 12-2 12-10M16 5a2 2 0 1 0 4 0 2 2 0 1 0-4 0ZM4 9a2 2 0 1 0 4 0 2 2 0 1 0-4 0Z',
 list:'M3 6l2 2 3-4m-5 9 2 2 3-4m-5 9 2 2 3-4M12 6h9M12 13h9M12 20h9',
 review:'M5 3h10l4 4v4M5 3v18h7M9 8h5M9 12h2M13 16a3.5 3.5 0 1 0 7 0 3.5 3.5 0 0 0-7 0M19 19l3 3',
 bookmark:'M6 4q0-1 1-1h10q1 0 1 1v17l-6-4-6 4Z',
 quote:'M5 7h5v6l-4 5m-1-5h5M14 7h5v6l-4 5m-1-5h5',
 link:'M9 15l6-6m-5-2 2-2a5 5 0 1 1 7 7l-2 2m-3 3-2 2a5 5 0 1 1-7-7l2-2',
 sound:'M3 10h4l5-4v12l-5-4H3ZM16 8q4 4 0 8m3-11q7 7 0 14',
 canvas:'M4 3h16v18H4ZM8 8h8M8 12h8M8 16h4',
 branch:'M6 6v12M6 15c7 0 12-1 12-8M4 4a2 2 0 1 0 4 0 2 2 0 1 0-4 0M16 5a2 2 0 1 0 4 0 2 2 0 1 0-4 0M4 20a2 2 0 1 0 4 0 2 2 0 1 0-4 0',
 diff:'M9 3H4v18h5m6-18h5v18h-5M9 8h6m-3-3v6m-3 5h6',
 keyboard:'M3 5h18v14H3zM6 9h.1m3 0h.1m3 0h.1m3 0h.1m3 0h.1M6 12h.1m3 0h.1m3 0h.1m3 0h.1m3 0h.1M9 16h6',

 mic:'M9 5a3 3 0 1 1 6 0v6a3 3 0 1 1-6 0ZM5 10v1a7 7 0 0 0 14 0v-1M12 18v4',
 unlock:'M6 10h12a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2ZM8 10V7a4 4 0 0 1 8 0M12 14v3',
 trash:'M4 7h16M9 7V4h6v3M6 7l1 14h10l1-14M10 11v6M14 11v6',
 shield:'M12 2.5c2.7 2 5.6 2.9 8 3.4v5.3c0 5.1-3.4 8.3-8 10.5-4.6-2.2-8-5.4-8-10.5V5.9c2.4-.5 5.3-1.4 8-3.4ZM8.5 12l2.3 2.3 4.8-5',
 lock:'M6 10h12a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2ZM8 10V7a4 4 0 0 1 8 0v3M12 14v3',
 expand:'m8 9 4-4 4 4m-8 6 4 4 4-4',
 plug:'M8 3v5m8-5v5M5 8h14v2a7 7 0 0 1-14 0ZM12 17v4',
 settings:'M9 4 10 2h4l1 2 2 1 3 0 2 4-2 2v2l2 2-2 4h-3l-2 1-1 2h-4l-1-2-2-1H4l-2-4 2-2v-2L2 9l2-4h3ZM16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0',

 sidebar:'M5 3h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2ZM9 3v18',
 compose:'M13 4H5a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h13a2 2 0 0 0 2-2v-8M11 10l8-8 3 3-8 8-4 1Z',
 search:'M18 10.5a7.5 7.5 0 1 0-15 0 7.5 7.5 0 0 0 15 0ZM16 16l5 5',
 clock:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l3 2',
 folder:'M3 7v-2a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2ZM3 10h18',
 archive:'M3 4h18v5H3zM5 9v11h14V9M10 13h4',
 chart:'M4 19v-6M11 19V5M18 19V9',
 help:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M9 9a3 3 0 1 1 4 3c-1 .4-1 1-1 2M12 17v.1',
 down:'m6 9 6 6 6-6',moon:'M20.5 14A9 9 0 0 1 10 3.5 9 9 0 1 0 20.5 14Z',
 sun:'M17 12a5 5 0 1 1-10 0 5 5 0 0 1 10 0M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1 1M18 18l1 1M5 19l1-1M18 6l1-1',
 more:'M5 12h.1M12 12h.1M19 12h.1',plus:'M5 12h14M12 5v14',close:'m6 6 12 12M6 18 18 6',
 sliders:'M3 7h4m4 0h10M3 17h10m4 0h4M11 7a2 2 0 1 1-4 0 2 2 0 0 1 4 0M17 17a2 2 0 1 1-4 0 2 2 0 0 1 4 0',
 up:'M12 20V4m-7 7 7-7 7 7',pen:'m4 16 13-13 4 4-13 13-5 1Zm10-10 4 4M3 21h12',
 doc:'M5 3h10l5 5v13H5ZM14 3v6h6M9 13h7M9 17h5',
 bulb:'M9 17c0-4-4-3-4-8a7 7 0 0 1 14 0c0 5-4 4-4 8ZM10 21h4',
 code:'m7 7-5 5 5 5M17 7l5 5-5 5M14 4l-4 16',
 copy:'M8 8h12v13H8ZM4 16H3V3h12v1',pin:'M7 3h10l-1 8 3 4H5l3-4ZM12 15v6',
 save:'M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5',check:'m4 13 5 5L20 6',retry:'M4 11a8 8 0 1 1 2 7M4 5v6h6'
};
function icon(name){
 const i=document.createElement('i'),n=['down','close'].includes(name)?15:19;
 i.innerHTML='<svg width="'+n+'" height="'+n+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="'+(name==='more'?3.4:1.75)+'" stroke-linecap="round" stroke-linejoin="round"><path d="'+paths[name]+'"/></svg>';return i
}
document.querySelectorAll('[data-icon]').forEach(el=>el.prepend(icon(el.dataset.icon)));
const logo='<svg viewBox="0 0 40 40" fill="none" stroke-linecap="round" stroke-width="6"><path stroke="#3d64f1" d="M5 24 15 7q4-6 8 0l2 4M35 16 25 33q-4 6-8 0l-2-4"/><path stroke="#7294ff" d="M6 15l6 10 14-10 7 11"/><path stroke="#2b50cf" d="M5 24l5-8m20 8 5-8"/></svg>';
document.querySelector('.logo').innerHTML=logo;
let wave='<svg viewBox="0 0 270 116" fill="none"><defs><linearGradient id="r" x1="0%" y1="0%" x2="100%" y2="20%"><stop stop-color="#53e0d4" stop-opacity=".15"/><stop offset=".23" stop-color="#34bddb"/><stop offset=".49" stop-color="#356aff"/><stop offset=".75" stop-color="#8760f9"/><stop offset="1" stop-color="#ca9aff" stop-opacity=".15"/></linearGradient></defs>';
for(let n=0;n<56;n++){
 const t=n/55;
 wave+='<path stroke="url(#r)" opacity=".67" stroke-width=".83" d="M 3 '+(65+t*12)+' C 59 '+(62-15*t)+', 68 '+(96-119*t)+', 106 '+(39+33*t)+' S 158 '+(127-138*t)+', 192 '+(64-18*t)+' S 231 '+(51+42*t)+',267 '+(58+9*t)+'"/>';
}
$('wave').innerHTML=wave+'</svg>';
function el(tag,cls='',text=''){const a=document.createElement(tag);a.className=cls;a.textContent=text;return a}
function button(text,key,action,cls=''){const b=el('button',cls,text);if(key)b.prepend(icon(key));b.onclick=action;return b}
let timer;
function toast(msg){$('toast').textContent=msg;clearTimeout(timer);timer=setTimeout(()=>$('toast').textContent='',3600)}
function modal(title){endVoice(dictation,{focus:false});$('toast').textContent='';closePopup();dialog.className='';body.replaceChildren();$('caption').textContent=title;if(!dialog.open)dialog.showModal()}
function option(label,sub,key,fn,active=false){const b=button('',key,fn,'option'+(active?' selected':'')),d=el('div','',label);if(sub)d.append(el('small','',sub));b.append(d);body.append(b);return b}
function ask(title,desc,submit,fn,value=null){
 modal(title);body.append(el('p','',desc));
 let input;
 if(value!==null){input=el('textarea');input.value=value;body.append(input);input.focus()}
 const ok=button(submit,null,()=>{if(input&&!input.value.trim())return;dialog.close();fn(input?.value)},'primary');
 body.append(ok)
}
$('close').onclick=()=>dialog.close();
dialog.addEventListener('close',()=>{if(!dialog.open)body.replaceChildren()});
dialog.onclick=e=>{if(e.target===dialog){const b=dialog.getBoundingClientRect();if(e.clientX<b.left||e.clientX>b.right||e.clientY<b.top||e.clientY>b.bottom)dialog.close()}};
let grant='',creating=false,readOnly=false;
window.addEventListener('pagehide',()=>{grant=''});
window.addEventListener('pageshow',e=>{
 if(e.persisted){grant='';updateTools();refresh().catch(error)}
});
let rooms=[],models={},room='',turns=[],mode='mock',model='',profile='experiment',files=[],edit='',filter='',busy=false,limit=0,seq=0;
async function api(op,values={},uploads=[]){
 const f=new FormData();f.set('op',op);f.set('source','web');f.set('room',room);f.set('project',project);if(grant&&!values.canvas&&['list','send','local_preview'].includes(op))f.set('grant',grant);
 for(const [k,v] of Object.entries(values))f.set(k,v);
 uploads.forEach(file=>file.ref?f.append('refs',file.ref):f.append('files',file));
 const res=await fetch('/api',{method:'POST',body:f,keepalive:op==='journal_write'&&String(values.value||'').length<14000,headers:{'X-Desk':document.querySelector('meta[name=session]').content}});
 if(res.status===403)throw Error('服务已重启，请刷新页面。');
 const data=await res.json();if(!res.ok)throw Error(data.error||'操作失败');return data
}
const error=e=>toast(e.message==='Failed to fetch'?'本地服务未连接，请重新启动工作台。':e.message);
const label=r=>r.flow_label||({pending:'待审批',running:'运行中',done:'已完成',interrupted:'已中断',rejected:'已取消',failed:'未完成'})[r.status];
function drawHistory(){
 $('history').replaceChildren();
 const items=rooms.filter(r=>filter==='archive'?r.archived:!r.archived&&(!filter||r.status===filter));
 $('count').textContent=rooms.filter(r=>!r.archived&&r.status==='pending').length||'';
 $('group').textContent=filter==='pending'?'待审批 · 点击返回全部':filter?'已归档 · 点击返回全部':'最近对话';
 $('group').onclick=()=>{filter='';drawHistory()};
 for(const r of items){
   const line=el('div','hist'+(r.id===room?' active':''));
   const item=button(r.name,null,()=>openRoom(r.id));item.title=r.name+' · '+label(r);line.append(item);
   if(r.pinned||r.status==='pending'||r.status==='running')line.append(icon(r.pinned?'pin':'clock'));
   const more=button('','more',e=>actions(r,e.currentTarget));more.title='管理对话';line.append(more);Studio.historyRow(line,r);$('history').append(line)
 }
 if(!items.length)$('history').append(el('div','empty',filter?'暂无相关对话':'发送消息后，对话会保存在这里。'))
}
let listVersion=0;
async function refresh(){
 const version=++listVersion, data=await api('list');if(version!==listVersion)return;
 ({rooms,models,limit}=data);for(const row of rooms)if(row.followup)row.status='done';modelProfiles=data.model_profiles||{};usePrefs(data);Studio.onList(data);drawHistory();
 readOnly=data.project_readonly;
 if(!data.full)grant='';
 if(readOnly&&edit){edit='';creating=false;$('input').value=''}
 updateTools()
}
function closeSide(){root.classList.remove('open')}
const policies={
 compact:['最近一轮','仅引用最近一轮，达线时自动交接'],
 balanced:['均衡','引用最近五轮，达线时自动交接'],
 full:['全部','引用全部符合条件的问答，达线后沿用交接记录'],
 off:['不引用','仅发送当前问题和所选附件']
};
let policy='balanced';
const drafts=new Map(), policiesByRoom=new Map(), feed=$('feed');
$('policy').onclick=e=>toolMenu(e.currentTarget,'当前对话 · 优先保留本轮输入',Object.entries(policies).map(([key,[name,hint]])=>
 [name,hint,'clock',()=>{policy=key;updateTools()},policy===key]));
function updateBudget(){
 const input=$('input').value;
 const options=(models[mode]||[]).filter(m=>m.available&&(!model||model===m.key));
 const budget=options.length?Math.min(...options.map(m=>m.context_window)):0;
 let weight=0;
 for(const c of input)weight+=c>='一'&&c<='鿿'?115:30;
 const estimate=input?Math.floor(weight/100)+1:0;
 const hint=$('length');
 hint.textContent=estimate?fmt(input.length)+' 字 · 正文约 '+fmt(estimate)+' tokens'+(budget?' · '+(model?'窗口 ':'最小窗口 ')+fmt(budget):''):'';
 hint.title=input.length.toLocaleString()+' 字。仅估算输入框文字，未计附件与历史。'+(model?'按模型标注的窗口估算。':'自动选择时显示最小标注窗口，用量由接口管理。');
 hint.classList.toggle('warn',!!budget&&estimate>=budget*.8);
 $('policy').hidden=!!edit;
 $('policy').replaceChildren(icon('clock'),document.createTextNode('历史 · '+policies[policy][0]),icon('down'));
 $('policy').title=policies[policy][1]+'，仅引用同一对话、模式和 API 配置的已完成问答';
}
let tailVisible=false,feedLayout='';
function trackScroll(){
 const layout=[feed.clientWidth,feed.clientHeight,feed.scrollHeight].join('/');
 // Docking the workbench can reflow a long chat after its initial scroll.
 // Keep the newest reply in view only for readers already at the bottom.
 if(room&&tailVisible&&feedLayout!==layout&&Team.current()?.id===turns.at(-1)?.id){
  feed.scrollTop=feed.scrollHeight
 }
 feedLayout=layout;
 tailVisible=!!room&&feed.scrollHeight-feed.clientHeight-feed.scrollTop<90;
 $('latest').hidden=!room||tailVisible
}
const chatResize=new ResizeObserver(trackScroll);
chatResize.observe(feed);
chatResize.observe($('messages'));
feed.onscroll=trackScroll;
$('latest').onclick=()=>{feed.scrollTop=feed.scrollHeight};
function openRoom(id,sent=false){
 cancelVoice();
 if(!sent&&(files.length||edit)){
  ask('切换对话','切换将清除未发送的附件或文件编辑。','继续切换',()=>{files=[];if(edit)$('input').value='';edit='';openRoom(id)});
  return
 }
 if(sent||edit||!$('input').value)drafts.delete(room);
 else drafts.set(room,$('input').value);
 if(!sent){
  policiesByRoom.set(room,policy);
  policy=policiesByRoom.get(id)||'balanced'
 }else if(room!==id)policiesByRoom.delete(room);
 Reader.leave();Team.leaving(id,sent);Studio.leaving(id,sent);closeSide();dialog.close();seq++;files=[];edit='';creating=false;room=id;turns=[];busy=false;document.dispatchEvent(new Event('hybrid:navigate'));
 displayedVersion='';$('input').value=Studio.draft(id,drafts.get(id));$('latest').hidden=true;$('messages').replaceChildren();root.classList.toggle('chat',!!id);
 history.replaceState(null,'','?project='+encodeURIComponent(project)+Team.query(id)+(id?'#'+encodeURIComponent(id):''));
 drawHistory();updateTools();Studio.entered(id);
 if(id)load().catch(error);else $('input').focus()
}
let displayedVersion='';
function messageVersion(result){
 // WebSocket completion can race the initial fetch. Keep selections and open menus on an identical refresh.
 return JSON.stringify([room,Team.focusId(room),Reader.classic,readOnly,result.branch?.origin,result.branch?.continuation_room,result.turns.map(t=>[
  t.id,t.version,t.status,t.followup,t.saved,t.bookmarked,t.stoppable,t.stopping,t.progress,t.partial?.length,
  t.diff?.length,t.reply?.length,t.canvas
 ])])
}
async function load(){
 const id=room,n=++seq;if(!id)return;
 const target=Team.focusId(id);
 let result=await api('detail',Reader.classic?{}:{view:'reading',tid:target});
 if(id!==room||n!==seq)return;
 const chosen=result.turns.find(t=>t.id===target)||result.turns.at(-1);
 if(!Reader.classic&&(chosen?.edit||chosen?.canvas||chosen?.confirm_chain||!chosen&&result.branch?.origin)){
  result=await api('detail');if(id!==room||n!==seq)return
 }
 const wasBusy=busy,firstRender=!displayedVersion;
 const version=messageVersion(result);
 if(version!==displayedVersion||!$('messages').childElementCount){
  displayedVersion=version;turns=result.turns;
  for(const t of turns){
   if(t.followup&&!t.edit&&!t.confirm_chain)t.status='done';
   if(t.guard?.includes('单次预算')&&t.guard.includes('20%')){
    t.guard='历史记录 · '+t.guard.replace(/，单次预算 [\d,]+ tokens（窗口的 20%）/,'')+'。旧版输入额度已停用。'
   }
  }
  Studio.branch(result.branch);
  busy=turns.at(-1)?.status==='running';render()
 }else busy=turns.at(-1)?.status==='running';
 updateTools();Studio.loaded();
 if(!Reader.active&&firstRender&&Team.focusId(room)&&Team.focusId(room)!==turns.at(-1)?.id)Studio.jump(Team.focusId(room));
 if(wasBusy&&!busy&&!dialog.open&&document.activeElement===document.body&&!matchMedia('(pointer:coarse)').matches&&!$('input').disabled)$('input').focus({preventScroll:true})
}
function needsDecision(){
 const last=turns.at(-1);
 return Flow.needs(last)&&last?.status!=='running'||last?.status==='pending'&&!last.followup
}
let submitting=false, renderedFiles=[], renderedEdit='';
function drawAttachments(){
 if(renderedEdit===edit&&renderedFiles.length===files.length&&files.every((f,i)=>f===renderedFiles[i]))return;
 renderedFiles=files.slice();renderedEdit=edit;
 const followBottom=room&&feed.scrollHeight-feed.clientHeight-feed.scrollTop<32;
 const list=$('attached');list.replaceChildren();
 for(const [i,file] of (edit?[{name:edit}]:files).entries()){
  const tag=el('div','attachmentCard');
  const main=button('',isPhoto(file.name)?null:edit?'pen':'doc',()=>inspectFile(file),'inspectFile');
  if(edit)main.disabled=true;
  main.title=edit?file.name:'预览 '+file.name;
  if(isPhoto(file.name))thumbnail(file,main);
  const label=el('span','attachmentLabel'),type=file.name.split('.').pop().toUpperCase();
  const size=file.size>=1048576?(file.size/1048576).toFixed(1)+' MB':Math.ceil(file.size/1024)+' KB';
  label.append(el('b','',file.name),el('small','',edit?(creating?'新建':'编辑原件'):type+' · '+(file.ref?'项目文件':size)));
  main.append(label);
  const remove=button('','close',()=>{
   if(busy)return;
   if(edit){edit='';creating=false}else files.splice(i,1);
   updateTools();$('input').focus()
  },'removeFile');
  remove.title='移除 '+file.name;remove.setAttribute('aria-label',remove.title);
  tag.append(main,remove);list.append(tag)
 }
 list.scrollLeft=list.scrollWidth;
 if(followBottom)feed.scrollTop=feed.scrollHeight
}
function updateTools(){
 $('modelname').textContent=model?models[mode]?.find(x=>x.key===model)?.model.split('/').slice(1).join('/')||model:'自动选择';
 $('modename').textContent=mode==='mock'?'模拟模式':'真实模型';
 $('mode').title='选择下一次网页发送的模式。已提交任务以流程中的记录为准。';
 root.classList.toggle('live',mode==='hybrid');
 const creative=profile==='creative';
 setTool('profile','选择线路 · '+(creative?'创作写作':'通用分析'),creative?'pen':'sliders');
 setTool('permissions','文件权限 · '+(readOnly?'只读':grant?'完全访问':'审批后修改'),readOnly?'lock':grant?'unlock':'shield');
 $('permissions').classList.toggle('unlocked',!!grant);
 $('accessHint').hidden=!grant;
 $('permissions').disabled=!prefsReady||changingPermission;
 drawAttachments();
 const pending=needsDecision(), followup=turns.at(-1)?.followup;
 $('input').placeholder=busy?'正在处理，结果会保存在当前对话中':pending?'请先处理上方审批':followup?'继续提问':edit&&creating?(mode==='mock'?'输入新文件的完整内容':'说明希望 AI 写入新文件的内容'):edit?(mode==='mock'?'输入 原文 => 新文字，Office 也可用位置 => 新值':'描述你希望如何修改这份文件'):'发消息，或添加文件一起讨论';
 $('footnote').textContent=pending?'请先确认、修订或取消上方任务':followup?'可以继续提问'+(mode==='hybrid'?' · 真实调用可能计费':''):mode==='mock'?'模拟模式仅演示流程，本地替换可实际保存':'真实模式会发送消息、所选历史和附件，可能产生费用';
 $('input').disabled=submitting||!!pending;
 $('mic').disabled=busy||!!pending;
 $('add').disabled=busy||pending||!!edit;
 $('fileMenu').disabled=busy||pending;
 if(edit&&grant)$('footnote').textContent=(mode==='hybrid'?'真实调用可能计费 · ':'')+'提交后将自动'+(creating?'新建文件':'备份并保存');
 $('send').disabled=!!dictation||busy||changingPermission||pending||!$('input').value.trim();
 $('input').rows=Math.min(8,Math.max(1,$('input').value.split('\n').length));
 updateBudget();Studio.tools();updateEffort();Team.identity()
}
function setText(text){cancelVoice();$('input').value=text;updateTools();$('input').focus()}
function format(container,text){Rich.format(container,text)}
function render(){
 const msg=$('messages'), y=feed.scrollTop, follow=!msg.children.length||feed.scrollHeight-feed.clientHeight-y<90;
 if(Reader.render(msg,Team.current())){Studio.rendered();return}
 msg.replaceChildren();Studio.inherited(msg);
 for(const t of turns){
  if(t.files.length||(t.edit&&!t.canvas)){const group=el('div','files');for(const f of t.edit?[t.edit]:t.files)group.append(el('span','file',f));msg.append(group)}
  Studio.question(msg,t);
  const a=el('div','assistant'),mark=el('span','logo');mark.innerHTML=logo;
  const reply=el('div','reply');a.append(mark,reply);a.dataset.tid=t.id;msg.append(a);
  if(t.engine==='flow')Flow.info(t,reply);
  if(t.status==='running'){if(t.engine!=='flow')Studio.running(t,reply);continue}
  if(t.feedback)reply.append(el('small','','修订意见 · '+t.feedback));
  if(t.edit&&t.diff){reply.append(el('b','',(t.create?'新建预览 · ':'修改预览 · ')+t.edit),Rich.diff(t.diff))}
  else if(t.edit&&t.saved)reply.append(el('p','',t.saved==='trashed'?'新建的文件已移入项目回收站。':t.saved==='created'?(t.automatic?'已自动新建文件。':'已新建文件。'):t.saved==='saved'?(t.automatic?'已自动备份并保存。':'已保存并备份原文。'):t.saved==='restored'?'已恢复原文。':'文件操作被阻止。'));
  else format(reply,t.reply||'上次运行中断，可重新发送这条消息。');
  if(t.unverified){
   const more=el('details','unverifiedDraft');
   more.append(el('summary','','查看待核对稿 · 未通过校验'),el('pre','teamOutput',t.unverified));
   reply.append(more)
  }
  const noBill=t.mode==='hybrid'&&!t.tokens&&(t.workflow?.monitor?.blocked||t.status==='failed');
  const meta=t.canvas?'本地画布 · '+label(t):[t.engine==='codex'?'Codex CLI':t.api,t.mode==='mock'?'模拟':t.mode==='hybrid'?'真实模型':'命令行',t.model,noBill?'用量与费用未返回':t.tokens.toLocaleString()+' tokens',noBill?'':t.engine==='codex'?'账户用量':(t.mode==='mock'?'模拟 ':'估算 ')+'$'+t.cost.toFixed(6),label(t)].filter(Boolean).join('  ·  ');
  const args=t.model_params||{};
  const options=[args.effort?'推理 '+args.effort:'',args.output?'输出上限 '+fmt(args.output):''].filter(Boolean);
  reply.append(el('div','meta',[meta,...options].join(' · ')));
  if(t.meter?.window&&!t.canvas&&t.engine!=='codex'){
   const m=t.meter, info=el('div','windowInfo');
   info.append(meter(m.used,m.window,'最近一次上下文占用'),el('span','','上下文剩余约 '+fmt(Math.max(0,m.window-m.used))+' tokens'));
   if(m.warning)info.append(el('strong','warn',m.used>=m.cliff?'已达加价阈值':'距加价阈值约 '+fmt(m.cliff-m.used)+' tokens'));
   reply.append(info)
  }
  if(!t.canvas&&t.guard&&/省略|保留首尾|无法|拆分/.test(t.guard))reply.append(el('small','warn',t.guard));
  const bar=el('div','actions');
  if(t.reply||t.diff)bar.append(button('复制','copy',()=>navigator.clipboard.writeText(t.diff||t.reply).then(()=>toast('已复制')).catch(error)));
  const ctxBtn=contextButton(t);
  if(ctxBtn&&!t.canvas)bar.append(ctxBtn);
  if(t.usage&&!t.canvas)bar.append(button('本轮明细','chart',()=>{modal('本轮用量');
   if(t.incoming!=null)body.append(breakdown(t));
   if(t.history_count!=null)body.append(el('p','','历史策略 · '+policies[t.history_mode][0]+'，选入 '+t.history_count+' 轮问答'));
   body.append(el('pre','',t.usage),el('p','',t.guard))}));
  Studio.replyActions(bar,t);
  if(t.saved==='created'&&!readOnly)bar.append(button('撤销新建','retry',()=>trashFile(t.create,t.id)));
  if(t.saved==='saved'&&!readOnly)bar.append(button('撤销保存','retry',async()=>{
    try{const data=await api('undo',{tid:t.id,version:t.version});ask('撤销保存',t.edit,'确认恢复',()=>decide(t,'restore'));body.prepend(el('pre','',data.diff))}catch(e){error(e)}
  }));
  reply.append(bar);
  if(t.status==='pending'||t.followup){
   const line=el('div','actions pending');
   if(t.edit&&t.diff&&!readOnly)line.append(button(t.create?'确认新建':'备份并保存','check',()=>
     ask('确认写入文件',t.create?'将新建 '+t.edit:'将覆盖 '+t.edit+'，保存前自动备份原文。','确认保存',()=>decide(t,'approve')),'primary'));
   if(!t.edit&&t.source==='schedule'&&t.confirm_chain)line.append(button('允许下一轮引用','clock',()=>decide(t,'approve')));
   if(t.edit&&readOnly)line.append(el('span','','当前只读，可用输入框下方的锁形按钮更改权限。'));
   else if(!t.canvas&&t.engine!=='flow')line.append(button('修订','pen',()=>ask('修订意见',t.engine==='codex'?'将发送修订意见与原任务到 Codex，使用账户额度'+(t.web?'，允许联网搜索':'')+'。':t.mode==='mock'?(t.create?'输入完整的新文件内容':t.edit?'针对原文输入 原文 => 新文字':'将再次运行模拟流程。'):'会再次向模型发起请求，可能产生费用。','提交修订',v=>decide(t,'revise',v),'')));
   line.append(button('取消','close',()=>decide(t,'reject')));reply.append(line)
  }
 }
 feed.scrollTop=follow?feed.scrollHeight:y;trackScroll();Studio.rendered()
}
async function decide(t,op,feedback=''){
 if(busy)return;busy=true;updateTools();
 try{await api(op,{tid:t.id,version:t.version,feedback,allow_cli:t.engine==='codex'&&op==='revise'?'1':'0'});await refresh();await load()}catch(e){busy=false;updateTools();error(e)}
}
async function send(choice='',confirmed=false){
 let text=creating&&mode==='mock'?$('input').value:$('input').value.trim();if(!text.trim()||$('send').disabled)return;
 const goal=/^(?:总任务\s*[:：]|总目标\s*[:：]|\/(?:工作流|workflow)\s+)\s*/i;
 if(!edit&&goal.test(text)){
  if(Studio.params().engine!=='crew')return toast('自动工作流请使用标准文本模式');
  if(!Flow.automatic()){
   if(Flow.selected())return toast('已有手动分工，请先关闭逐级审查或移除总任务前缀');
   Flow.enableAuto(true)
  }
  text=text.replace(goal,'').trim();if(!text)return toast('请在总任务后写上你的目标')
 }
 if(!edit&&mode==='hybrid'&&Studio.params().engine!=='crew'&&files.some(f=>isPhoto(f.name)))return toast('发送图片请切回标准工作流');
 if(!edit&&mode==='hybrid'&&files.some(f=>isPhoto(f.name))&&!choice){
  modal('如何读取照片？');
  const selected=models[mode]?.find(m=>m.key===model);
  const visual=files.every(f=>isPhoto(f.name))&&['anthropic','openai'].includes(selected?.provider);
  const prefer=/画面|照片|颜色|场景|看图|图片里|图中|外观|布局/.test(text)&&visual;
  const finish=how=>{dialog.close();send(how)};
  option('只发识别文字','本机 OCR 提取后发送文字，其他附件照常处理。','doc',()=>finish('ocr'),!prefer);
  option('发送图片给视觉模型',visual?'发送去元数据的压缩图片给 '+selected.model+'，图片会保存在本地检查点。请确认模型支持视觉，可能计费。':'请只附加图片并手动选择支持视觉的 OpenAI 兼容或 Anthropic 模型。','chart',()=>finish('vision'),prefer).disabled=!visual;
  return
 }
 if(!Studio.beforeSend(confirmed,choice))return;
 const id=room,last=turns.at(-1);
 const confirmation=last?.followup?{confirm_tid:last.id,confirm_version:last.version}:{};
 submitting=true;busy=true;seq++;updateTools();
 try{
  const data=await api('send',{...confirmation,text,vision:choice==='vision'?'1':'0',history_mode:policy,mode,model,profile,edit,create:creating?'1':'0',revision:activeAPI()?.revision||'',...Studio.params()},files);
  Studio.sent(id);submitting=false;Flow.reset();
  if(room===id){filter='';openRoom(data.room,true)}else drafts.delete(id)
  await refresh()
 }catch(e){if(room===id){busy=false;updateTools();$('input').focus()}error(e)}finally{submitting=false;updateTools()}
}
$('send').onclick=()=>send();$('input').oninput=()=>{updateTools();Studio.typing()};
$('input').onkeydown=e=>{if(!e.defaultPrevented&&e.key==='Enter'&&!e.shiftKey&&!e.isComposing&&(prefs.send!=='ctrl'||e.ctrlKey||e.metaKey)){e.preventDefault();send()}};
$('new').onclick=()=>{filter='';openRoom('')};
$('fold').onclick=()=>Reader.active||matchMedia('(max-width:980px)').matches?closeSide():root.classList.add('collapsed');
$('unfold').onclick=()=>{root.classList.remove('collapsed');root.classList.toggle('open',Reader.active||matchMedia('(max-width:980px)').matches)};
$('shade').onclick=closeSide;
$('waiting').onclick=()=>{filter=filter==='pending'?'':'pending';drawHistory()};
$('archives').onclick=()=>{filter=filter==='archive'?'':'archive';drawHistory()};
$('search').onclick=()=>Studio.search();
function actions(r,anchor){
 if(!r)return;
 const option=popupAt(anchor,'right-start');
 Studio.roomActions(option,r);
 const change=async(op,value)=>{dialog.close();try{await api(op,{value,room:r.id});await refresh();if(op==='archived'&&room===r.id)openRoom('')}catch(e){error(e)}};
 option('重命名','','pen',()=>ask('重命名','输入新的对话标题','保存',v=>change('name',v.trim()),r.name));
 option(r.pinned?'取消置顶':'置顶','','pin',()=>change('pinned',r.pinned?'0':'1'));
 option(r.archived?'取消归档':'归档','保留对话和检查点','archive',()=>change('archived',r.archived?'0':'1'));
 option('导出 Markdown','','save',async()=>{
  try{const result=await api('detail',{room:r.id}),a=el('a');
  a.href=URL.createObjectURL(new Blob(['# '+r.name,...result.turns.map(t=>'\n\n## 我\n\n'+t.task+'\n\n## Hybrid\n\n'+(t.diff||t.reply)+'\n\n'+t.usage)],{type:'text/markdown'}));a.download=r.name.replace(/[\\/:*?"<>|]/g,'_').slice(0,50)+'.md';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);dialog.close()}catch(e){error(e)}
 })
}
$('theme').onclick=()=>savePrefs({...prefs,theme:root.classList.contains('dark')?'light':'dark'}).catch(error);
function theme(){$('theme').replaceChildren(icon(root.classList.contains('dark')?'sun':'moon'))}
$('account').onclick=e=>accountMenu(e.currentTarget);
$('model').onclick=()=>{
 modal('选择模型');
 if(Studio.params().engine!=='codex')option('推理强度与最大输出',effortSummary(),'sliders',openEffort);
 option('自动选择','按任务难度选择，允许自动升档','sliders',()=>chooseModel(''),!model);
 for(const m of models[mode]||[]){
  const b=option(m.model.split('/').slice(1).join('/'),m.tier+' · '+m.key+' · '+(m.available?'窗口 '+fmt(m.context_window)+(m.max_output_tokens?' · 输出 '+fmt(m.max_output_tokens):'')+(m.effort?' · 推理 '+m.effort:''):m.enabled?'未配置凭据':'未启用'),m.available?'check':'close',()=>chooseModel(m.key),m.key===model);b.disabled=!m.available
 }
 body.append(el('p','',prefs.escalate?'所选模型优先使用，未通过质量检查时可能自动升档。':'已关闭自动升档和重试。'))
};
function chooseModel(value){if(!value&&Studio.params().engine==='stream')Studio.resetEngine();model=value;dialog.close();updateTools()}
$('mode').onclick=()=>{
 modal('运行模式');
 const set=m=>{policy='balanced';mode=m;model='';Studio.resetEngine();dialog.close();updateTools()};
 option('模拟模式','不请求模型，演示审批。本地替换可写入文件。','check',()=>set('mock'),mode==='mock');
 option('真实模型',prefs.allow_real?'消息、所选历史和附件会发给模型，按服务商价格计费。':'已在全局设置中关闭真实调用。','chart',()=>ask('启用真实调用','本页之后的新消息可能产生费用。仅发送你允许模型处理的资料。','启用真实模型',()=>set('hybrid')),mode==='hybrid').disabled=!prefs.allow_real
};
let changingPermission=false;
$('accessHint').onclick=()=>setAccess('review');
function setTool(id,title,key){
 const b=$(id);
 if(b.title===title)return;
 b.title=title;b.setAttribute('aria-label',title);b.replaceChildren(icon(key))
}
function toolMenu(anchor,title,entries){
 const add=popupAt(anchor,'top-start');
 if(!anchorNode)return;
 const panel=$('popup');panel.className='toolMenu';
 panel.append(el('div','menuLabel',title));
 for(const [name,desc,key,fn,active] of entries){
  const row=add(name,desc,key,fn);
  const text=el('span','',name);
  text.append(el('small','',desc));
  row.replaceChildren(icon(key),text);
  if(active!==undefined){
   row.setAttribute('role','menuitemradio');
   row.setAttribute('aria-checked',String(active));
   if(active)row.append(icon('check'))
  }
 }
}
$('profile').onclick=e=>toolMenu(e.currentTarget,'选择线路',[
 ['通用分析','问答、推理与代码','sliders',()=>chooseProfile('experiment'),profile==='experiment'],
 ['创作写作','故事、文案与润色','pen',()=>chooseProfile('creative'),profile==='creative']
]);
function chooseProfile(id){
 profile=id;updateTools();$('input').focus();
 toast('当前线路 · '+(id==='creative'?'创作写作':'通用分析'))
}
$('permissions').onclick=e=>toolMenu(e.currentTarget,'项目文件权限 · '+activeProject().name,[
 ['只读','查看和引用文件，不写入','lock',()=>setAccess('read'),readOnly],
 ['审批后修改','新建、修改前先看差异','shield',()=>setAccess('review'),!readOnly&&!grant],
 ['完全访问','本页自动新建和保存，删除另确认','unlock',()=>{
  if(grant)return;
  if(prefs.readonly){globalLimit();return}
  ask('开启完全访问？',activeProject().path+'\n\n在当前页面，提交的文件编辑和新建任务通过检查后会直接写入，无需再次审批。修改会先备份，删除仍须确认。刷新或切换分区后需重新开启。','开启完全访问',()=>setAccess('full'))
 },!!grant]
]);
function globalLimit(){
 ask('全局只读已开启','如需修改，请先在全局设置中关闭“项目文件只读”。','打开设置',globalPanel)
}
async function setAccess(access){
 if(changingPermission)return;
 if(access!=='read'&&prefs.readonly){globalLimit();return}
 if(access==='read'&&edit&&!confirm('切换到只读将取消当前未发送的编辑草稿，是否继续？'))return;
 changingPermission=true;updateTools();
 try{
  const state=await api('set_access',{access,confirm_root:activeProject().path});
  grant=state.grant;
  await refresh();
  if(room)await load();
  toast({read:'当前项目只读',review:'已恢复审批模式',full:'已开启完全访问 · 仅当前项目页面'}[access])
 }catch(e){error(e)}
 finally{changingPermission=false;updateTools()}
}
function changeTarget(name,isNew){
 const begin=()=>{files=[];edit='';$('input').value='';openRoom('');edit=name;creating=isNew;setText('')};
 if($('input').value.trim()||files.length||edit)ask('开始新任务','当前未发送的内容会清空。','继续',begin);
 else begin()
}
function createFile(folder=''){
 modal('新建文件');
 body.append(el('p','projectPath',activeProject().path+(folder?' / '+folder:'')));
 const input=field(body,'文件名（含扩展名）','','text','例如：第一章.md');
 const msg=el('p','','支持文本和源代码文件，不会覆盖已有文件。');
 const next=()=>{
   const name=input.value.trim();
   if(!/^[^./\\:*?"<>|][^/\\:*?"<>|]*\.(txt|md|csv|json|py|js|mjs|jsx|ts|tsx|vue|html|css|scss|rs|go|java|c|cpp|h|hpp|cs|sql|yaml|yml|toml|xml|swift|kt|rb|php)$/i.test(name)){
    msg.textContent='请输入有效文件名，例如 第一章.md';msg.className='error';return
   }
   changeTarget(folder?folder+'/'+name:name,true)
 };
 input.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)next()};
 body.append(msg,button('下一步',null,next,'primary'));input.focus()
}
async function trashFile(name,tid=''){
 try{
  const info=await api('preview_delete',{name,tid});
  ask('移入项目回收站？',name+'（'+info.bytes.toLocaleString()+' 字节）\n\n将从原文件夹移除，之后可在项目文件的回收站中恢复。','确认移入回收站',async()=>{
   try{await api('delete_file',{name,ticket:info.ticket});toast('已移入项目回收站');if(room)await load()}
   catch(e){error(e)}
  })
 }catch(e){failure(e)}
}
async function showBin(){
 modal('项目回收站');
 try{
  const result=await api('bin');
  if(!result.items.length)body.append(el('p','','当前项目没有已移除的文件。'));
  for(const item of result.items){
   const row=el('div','fileRow'),title=el('div','grow projectPath',item.name);
   title.append(el('small','',item.stamp));row.append(title);
   if(!readOnly)row.append(button('恢复',null,()=>ask('恢复文件？','恢复到原路径 '+item.name+'，不会覆盖同名文件。','确认恢复',async()=>{
    try{await api('recover_file',{item:item.id});toast('已恢复文件');if(room)await load()}
    catch(e){error(e)}
   })));
   body.append(row)
  }
  body.append(button('返回项目文件','folder',()=>showFiles()))
 }catch(e){failure(e)}
}

function attach(list){
 if(busy||needsDecision()){toast('请先完成当前任务');return}
 if(edit){toast('编辑原稿时不能混入其他附件');return}
 for(const f of list){
 if(files.length>=4){toast('每条消息最多添加 4 份附件');break}
 if(f.size>limit){toast(f.name+' 超过 '+limit/1048576+' MiB');continue}
 if(!f.ref&&files.some(x=>!x.ref&&x.name===f.name&&x.size===f.size&&x.lastModified===f.lastModified)){toast('已添加 '+f.name);continue}
 if(!/\.(txt|md|csv|json|py|js|mjs|jsx|ts|tsx|vue|html|css|scss|rs|go|java|c|cpp|h|hpp|cs|sql|yaml|yml|toml|xml|swift|kt|rb|php|pdf|docx|xlsx|pptx|png|jpe?g|webp)$/i.test(f.name)){toast('不支持此文件格式');continue}
 files.push(f)
 }updateTools();$('input').focus()
}
$('pick').onchange=e=>{attach(e.target.files);e.target.value=''};
$('add').onclick=()=>{closePopup();$('pick').click()};
$('fileMenu').onclick=e=>toolMenu(e.currentTarget,'附件与工具',[
 ['上传照片和文件','只读附件，最多 4 份','doc',()=>$('pick').click()],
 ['从项目文件夹选择',readOnly?'仅添加为只读附件':grant?'只读引用或自动保存':'只读引用或审批修改','folder',()=>$('library').onclick()],
 ['命令与模板','计划、审查、画布与项目指令','command',()=>Studio.commands()],
 ['选择项目文件夹','新建或打开本地分区','folder',pickProject],
 ['截图与识别','粘贴截图或选择窗口','copy',captureImage],
 ...(!readOnly?[['新建文件','选择文件名，再输入内容或要求','compose',()=>createFile()]]:[])
]);
let projects=[];
let project=new URLSearchParams(location.search).get('project') || (location.hash?'default':localStorage.getItem('hybridProject')) || 'default';
const activeProject=()=>projects.find(p=>p.id===project);
function switchProject(id){
 if(id===project){dialog.close();closeSide();return}
 const go=()=>{location.assign('?project='+encodeURIComponent(id)+'&new=1')};
 if(drafts.size||$('input').value.trim()||files.length||edit)ask('切换项目分区','未发送的附件和文件编辑不会转移。普通文字草稿在本标签页按分区保留。','切换分区',go);
 else go()
}
function projectRow(p,manage=false){
 const line=el('div','projectRow'+(p.id===project?' current':''));
 const title=button('','folder',()=>switchProject(p.id),'projectLink');
 const text=el('span','',p.name);title.append(text);title.title=p.path;
 if(manage)text.append(el('small','',p.path));
 if(!p.available)text.append(el('small','error','文件夹不可用'));
 line.append(title);
 if(p.hidden){
  title.disabled=true;
  line.append(button('恢复',null,async()=>{
   try{await api('show_project',{project:p.id});await renderProjects();manageProjects()}catch(e){alert(e.message)}
  }))
 }else if(p.id!=='default'){
  const more=button('','more',e=>projectOptions(p,e.currentTarget));more.title='管理 '+p.name;line.append(more)
 }else if(p.id===project)line.append(icon('check'));
 return line
}
async function renderProjects(background=false){
 const next=(await api('projects')).projects;
 if(background&&!next.some(p=>p.id===project&&!p.hidden)){
  toast('当前分区已收起，请保留草稿后切换分区。');return
 }
 projects=next;
 if(!activeProject()||activeProject().hidden)project='default';
 localStorage.setItem('hybridProject',project);
 const p=activeProject();
 $('projects').replaceChildren(...projects.filter(x=>!x.hidden).map(x=>projectRow(x)));
 $('projectTitle').textContent=p.name;
 $('projectTitle').title=p.path;
 $('library').title=p.path;
 $('projectTitle').hidden=project==='default';
 document.title=p.name+' · Hybrid';
 $('projects').querySelector('.current')?.scrollIntoView({block:'nearest'});
}
function manageProjects(){
 modal('项目分区');body.append(el('p','','每个项目对应一个本机文件夹。对话、待审批任务和备份分开保存。'));
 option('选择本机文件夹','使用系统选择器创建或打开分区','plus',pickProject);
 for(const p of projects)body.append(projectRow(p,true));
}
function projectOptions(p,anchor){
 if(dialog.open)dialog.close();
 const option=popupAt(anchor.closest('dialog')?$('manageProjects'):anchor,'right-start');
 option('重命名分区','只改显示名称，不会更改磁盘上的文件夹','pen',()=>ask('重命名分区','最多 60 个字符','保存',async value=>{
  try{await api('rename_project',{project:p.id,value:value.trim()});await renderProjects()}catch(e){error(e)}
 },p.name));
 option('收起分区','保留原文件和聊天记录，可从分区管理中恢复','archive',()=>ask('收起分区',p.name+' 将从侧栏隐藏。收起当前分区会切回默认分区，未发送草稿不会保存。','确认收起',async()=>{
  try{await api('hide_project',{project:p.id});if(project===p.id)location.assign('?project=default');else await renderProjects()}catch(e){error(e)}
 }))
}
async function pickProject(){
 modal('选择项目文件夹');
 body.append(el('p','','请在系统窗口中选择一个本地文件夹。不会自动将整个目录发给模型。'));
 $('pickProject').disabled=true;
 try{
  const data=await api('pick_project');dialog.close();
  if(data.id){await renderProjects();switchProject(data.id)}
  else toast('已取消选择')
 }catch(e){dialog.close();error(e)}
 finally{$('pickProject').disabled=false}
}
$('pickProject').onclick=pickProject;
$('manageProjects').onclick=manageProjects;
$('projectTitle').onclick=manageProjects;
async function showFiles(folder=''){
 closeSide();modal('项目文件 · '+activeProject().name);
 body.append(el('p','','正在读取文件列表…'));
 try{
  const {entries}=await api('files',{folder});
  if(!dialog.open)return;
  body.replaceChildren();
  const path=el('p','projectPath',activeProject().path+(folder?' / '+folder:''));body.append(path);
  if(folder)option('返回上一级','','up',()=>showFiles(folder.split('/').slice(0,-1).join('/')));
  const actions=el('div','actions');
  if(!readOnly)actions.append(button('新建文件','plus',()=>createFile(folder)),button('批量整理',null,()=>localEditor('')));
  actions.append(button('操作记录',null,localLog));
  actions.append(button('回收站','trash',showBin));body.append(actions);
  const find=el('input');find.placeholder='筛选当前目录的文件';body.append(find);
  const list=el('div');body.append(list);
  find.oninput=()=>{
   list.replaceChildren();
   for(const item of entries.filter(e=>e.name.toLowerCase().includes(find.value.toLowerCase()))){
    const line=el('div','fileRow');
    const read=()=>{if(busy||needsDecision()){alert('请先完成当前审批或新建对话。');return}
     if(files.some(f=>f.ref===item.path)){alert('已经添加了这个文件。');return}
     dialog.close();attach([{name:item.path,ref:item.path,size:0}])};
    const open=button('',item.folder?'folder':'doc',item.folder?()=>showFiles(item.path):read,'fileName');
    open.append(el('span','',item.name));line.append(open);
    if(item.folder)line.append(icon('down'));
    else{
     line.append(button('只读',null,read));
     if(/\.(docx|xlsx|pptx|pdf|png|jpe?g|webp)$/i.test(item.name)){
      line.append(button('工具',null,()=>fileTools(item.path)))
     }else if(item.editable&&!readOnly){
      line.append(button('编辑',null,()=>changeTarget(item.path,false)));
      const remove=button('','trash',()=>trashFile(item.path));
      remove.title='移入回收站';remove.setAttribute('aria-label','移入回收站');line.append(remove)
     }
    }
    list.append(line)
   }
   if(!list.children.length)list.append(el('div','empty','没有匹配的文件。敏感文件和链接不会显示。'))
  };
  find.oninput();body.append(el('p','',readOnly?'只读模式下可以引用文件。':grant?'完全访问已开启，提交编辑任务后将自动保存，删除须另行确认。':'新建和编辑都需要先确认差异。'))
 }catch(e){dialog.close();error(e)}
}
$('library').onclick=()=>showFiles();

$('write').onclick=()=>setText('请润色下面的文字，保留原意，让表达更自然：\n');
$('summary').onclick=()=>{setText('请总结附件中的核心内容，列出关键结论和下一步建议。');$('pick').click()};
$('ideas').onclick=()=>setText('请围绕以下主题提出 5 个不同角度的创意：\n');
$('code').onclick=()=>setText('请编写一段可运行的代码，并说明如何使用。需求是：\n');
const showHelp=()=>{modal('使用帮助');for(const s of ['默认 Enter 发送，Shift + Enter 换行，Ctrl + K 新建对话。','发送箭头左侧的麦克风可用中文听写。点对勾保留文字，点叉号或按 Esc 恢复原稿。浏览器可能使用在线语音服务。','模拟模式演示流程；切到真实模型后才会发起付费请求。首选模型不可用时请检查本机配置。','左侧记录保存在本机。点击对话旁的三个点可重命名、置顶、归档和导出。对话按所选历史范围引用问答，附件不会自动重新发送。点击附件可在本机查看识别结果。','点击项目分区旁的 + 选择本机文件夹。分区的会话和审批独立，切换后默认模拟模式。分区名称可修改，不会更改磁盘目录。','点 + 直接选照片和文件，旁边的小箭头打开更多工具。也可拖放或粘贴附件。发送下一条消息即确认上一条普通回复，文件写入仍按权限审批。默认在保存前审批。完全访问仅对本页的当前项目生效，自动新建和修改文件，移入回收站仍须确认。','关网页不影响后台服务。退出服务会中断正在生成的请求，重新启动后可找回已保存结果。'])body.append(el('p','',s))};
function fmt(n){return n.toLocaleString('zh-CN')}
function contextButton(t){
 const rows=t.agent_contexts?.length?t.agent_contexts:(t.context_usage?[t.context_usage]:[]);
 if(!rows.length)return null;
 const pct=n=>n==null?'未知':Number(n.toFixed(2))+'%';
 const rolled=rows.some(r=>r.handoff),high=rows.some(r=>r.pending);
 const peak=Math.max(...rows.map(r=>r.percent??-1));
 const label=rows.some(r=>r.continued_from)?'已接续 · 占用':rolled?'已整理 · 占用':high?'待整理 · 占用':'上下文';
 const summary=label+(peak<0?' 未知':' '+pct(peak));
 const b=button(summary,null,()=>{
  modal('上下文与交接');
  body.append(el('p','', '按单次请求显示。预计占用含输出预留，交接仅整理发给模型的资料，原对话和全部原文仍可查看。'));
  const roles={execute:'执行',analysis:'分析',review:'复核',plan:'规划'};
  for(const r of rows){
   const box=el('section','agentUsage');
   const title=[r.node!=null?'步骤 '+(r.node+1):'',r.tier==='mock'?'模拟':r.tier,r.model,roles[r.role]].filter(Boolean);
   box.append(el('b','',title.join(' · ')),el('strong','',pct(r.percent)));
   if(r.used_tokens!=null&&r.window_tokens){
    box.append(meter(r.used_tokens,r.window_tokens,'单次占用'));
    box.append(el('small','',r.source+' · 已用 '+fmt(r.used_tokens)+' / '+fmt(r.window_tokens)+' · 剩余约 '+fmt(r.remaining_tokens)));
   }else box.append(el('small','',r.source||'用量未知'));
   if(r.projected_percent!=null){
    const change=r.handoff?'原预计 '+pct(r.before_percent)+' → 交接后预计 ':'预计占用 ';
    box.append(el('small','',change+pct(r.projected_percent)+' · 预留输出 '+fmt(r.reserved_output_tokens)));
   }
   if(r.handoff){
    const what=r.compacted.map(x=>({history:'历史消息',earlier:'较早的消息',dependencies:'前置成果'})[x]).join('和');
    const reason=r.continued_from?'已在新对话接续，原文保留在旧对话。':'已在当前对话整理'+what+'。';
    box.append(el('p','',reason));
   }
   if(!r.pending&&!r.handoff){
    if(r.action==='prioritize_handoff')box.append(el('p','','接近交接线，优先整理下一次交接资料。'));
    else if(r.action==='prepare')box.append(el('p','','已进入交接准备阶段。'));
   }
   if(r.pending)box.append(el('p','',r.still_high?'必要材料占用较高，请留意下一轮的附件和输出预留。':'下次发送前会先整理历史，确有需要才新开接续对话。'));
   body.append(box)
  }
 },'contextButton'+(rolled||high?' contextMarked':''));
 b.title='上下文与交接 · '+summary+'（本轮单次最高占用）';
 b.setAttribute('aria-label',b.title);
 return b
}
function meter(value,max,title){
 const bar=el('progress');bar.max=max||1;bar.value=value;
 bar.title=title+' · '+fmt(value)+' / '+fmt(max);
 bar.setAttribute('aria-label',bar.title);
 return bar
}
function breakdown(g){
 const box=el('div','breakdown'),total=g.incoming+g.outgoing;
 box.append(el('b','',fmt(total)+' tokens'),meter(g.incoming,total,'输入占比'),
  el('div','legend','输入 '+fmt(g.incoming)+'　输出 '+fmt(g.outgoing)));
 return box
}
function weekly(daily){
 const days=el('div','week'), date=new Date();
 date.setHours(12,0,0,0);date.setDate(date.getDate()-6);
 const values=[];
 for(let i=0;i<7;i++,date.setDate(date.getDate()+1)){
  const key=[date.getFullYear(),String(date.getMonth()+1).padStart(2,'0'),String(date.getDate()).padStart(2,'0')].join('-');
  values.push([key.slice(5).replace('-','/'),daily[key]||0])
 }
 const peak=Math.max(...values.map(d=>d[1]));
 for(const [day,value] of values){
  const line=el('div','day');
  line.append(el('span','',day),meter(value,peak,day+' 用量'),el('span','',fmt(value)));
  days.append(line)
 }
 return days
}
async function showStats(){
 modal('用量统计');
 const wrap=el('div','usageSummary');body.append(wrap);
 wrap.append(el('p','','正在统计…'));
 try{
  const groups=await api('usage');
  const historyTurns=Reader.active?(await api('detail')).turns:turns;
  wrap.replaceChildren(el('p','',activeProject().name+' · 本分区记录（含归档）'));
  const tabs=el('div','statTabs'),panel=el('section','statPanel');
  wrap.append(tabs,panel);
  for(const [id,title] of [['hybrid','真实模型'],['mock','模拟用量'],['codex','Codex'],['cli','命令行']]){
   const g=groups[id];if(!g)continue;
   const tab=button(title,null,()=>{
    for(const b of tabs.children)b.setAttribute('aria-pressed',String(b===tab));
    panel.replaceChildren(breakdown(g),el('small','',id==='codex'?'使用账户额度，美元费用未知':(id==='mock'?'模拟费用（不扣费）':'估算费用')+'　$'+g.cost.toFixed(6)+' USD'));
    if(g.daily)panel.append(el('h4','','近 7 天 · Tokens'),weekly(g.daily));
    const current=historyTurns.filter(t=>(t.engine==='codex'?'codex':t.mode)===id);
    if(current.length){
     const sum=current.reduce((n,t)=>n+t.tokens,0),cost=current.reduce((n,t)=>n+t.cost,0);
     panel.append(el('h4','','当前对话 · '+fmt(sum)+' tokens'),el('small','',id==='codex'?'账户用量':'合计 $'+cost.toFixed(6)+' USD'));
     for(const t of current){
      const a=el('div','line',t.model||'任务');
      a.append(el('span','',fmt(t.tokens)+' tokens'+(id==='codex'?'':' · $'+t.cost.toFixed(6))));panel.append(a)
     }
    }
   });
   tabs.append(tab);if(id===mode||tabs.children.length===1)tab.click()
  }
  if(!tabs.children.length)wrap.append(el('p','','这个分区还没有用量记录。'));
 }catch(e){wrap.textContent=e.message}
}
document.onkeydown=e=>{if(dialog.open||e.isComposing)return;if(e.key==='Escape')closeSide();if((e.ctrlKey||e.metaKey)&&e.shiftKey&&e.key.toLowerCase()==='f'){e.preventDefault();$('search').click()}else if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();$('new').click()}};
function dragFiles(e){return e.dataTransfer?.types.includes('Files')}
function clearDrop(){$('dropHint').hidden=true}
document.addEventListener('dragover',e=>{
 if(!dragFiles(e))return;
 e.preventDefault();
 if(!dialog.open&&!busy&&!needsDecision()&&!edit)$('dropHint').hidden=false
});
document.addEventListener('dragleave',e=>{if(!e.relatedTarget)clearDrop()});
document.addEventListener('dragend',clearDrop);
document.addEventListener('drop',e=>{
 clearDrop();if(!dragFiles(e))return;
 e.preventDefault();if(!dialog.open)attach(e.dataTransfer.files)
});
window.addEventListener('hashchange',()=>{
 let id;try{id=decodeURIComponent(location.hash.slice(1))}catch{return}
 if(id===room||!prefsReady)return;
 if(files.length||edit||submitting||dialog.open||dictation||$('input').value||!rooms.some(r=>r.id===id)&&id){
 history.replaceState(null,'','?project='+encodeURIComponent(project)+Team.query(room)+(room?'#'+encodeURIComponent(room):''));
  toast('当前操作已保留，请从侧栏切换对话');return
 }
 openRoom(id)
});
async function startDesk(){
 await renderProjects();
 await Hub.init();
 root.classList.toggle('partition',project!=='default');
 await refresh();
 const id=decodeURIComponent(location.hash.slice(1));
 if(rooms.some(r=>r.id===id))openRoom(id);else openRoom('');Studio.ready()
}

// 浏览器听写。音频由浏览器的识别引擎处理，工作台只接收用户发送的文字。
let dictation=null;
const voiceInput=$('input');
const speechHint=/Win/i.test(navigator.platform)?'也可在输入框按 Win + H 听写。':'也可以用系统听写。';
function endVoice(session,{cancel=false,message='',focus=true}={}){
 if(!session||session!==dictation)return;
 dictation=null;
 clearTimeout(session.deadline);
 clearInterval(session.clock);
 const keep=!cancel&&session.transcript.trim();
 voiceInput.value=keep?session.before+session.transcript+session.after:session.original;
 voiceInput.readOnly=false;
 voiceInput.setSelectionRange(keep?session.before.length+session.transcript.length:session.start,
                              keep?session.before.length+session.transcript.length:session.end);
 $('compose').classList.remove('dictating');
 $('voiceBar').hidden=true;
 $('voiceStatus').textContent='';
 try{session.engine.abort()}catch{}
 updateTools();
 if(focus&&!dialog.open)voiceInput.focus({preventScroll:true});
 if(message)toast(message)
}
function cancelVoice(){
 endVoice(dictation,{cancel:true,focus:false})
}
function startVoice(){
 if(dictation||voiceInput.disabled)return;
 const Engine=window.SpeechRecognition||window.webkitSpeechRecognition;
 if(!Engine){voiceInput.focus();toast('此浏览器不支持语音识别。'+speechHint);return}
 let engine;
 try{engine=new Engine()}catch{voiceInput.focus();toast('语音识别无法启动。'+speechHint);return}
 const {value,selectionStart:start,selectionEnd:end}=voiceInput;
 const s={engine,start,end,original:value,before:value.slice(0,start),after:value.slice(end),transcript:''};
 dictation=s;
 engine.lang='zh-CN';engine.continuous=true;engine.interimResults=true;
 voiceInput.readOnly=true;
 $('compose').classList.add('dictating');
 $('voiceBar').hidden=false;
 $('voiceDone').disabled=true;
 $('voiceStatus').textContent='等待麦克风…';
 $('voiceTime').textContent='00:00';
 updateTools();
 $('voiceCancel').focus({preventScroll:true});
 s.deadline=setTimeout(()=>endVoice(s,{message:'未能启动麦克风，请检查浏览器权限。'}),30000);
 engine.onstart=()=>{
  if(s!==dictation)return;
  clearTimeout(s.deadline);
  $('voiceStatus').textContent='正在听写';
  $('voiceDone').disabled=false;
  const began=Date.now();
  s.clock=setInterval(()=>{
   const elapsed=Math.floor((Date.now()-began)/1000);
   $('voiceTime').textContent=[Math.floor(elapsed/60),elapsed%60].map(n=>String(n).padStart(2,'0')).join(':')
  },500);
 };
 engine.onresult=e=>{
  if(s!==dictation)return;
  // 同一段临时结果会被反复纠正，按整轮结果替换，避免逐字叠加。
  s.transcript=Array.from(e.results,r=>r[0].transcript).join('');
  const cursor=s.before.length+s.transcript.length;
  voiceInput.value=s.before+s.transcript+s.after;
  voiceInput.setSelectionRange(cursor,cursor);
  updateTools()
 };
 engine.onerror=e=>{
  const errors={
   'not-allowed':'请在浏览器地址栏的权限设置中允许麦克风。',
   'service-not-allowed':'浏览器限制了听写服务。'+speechHint,
   'audio-capture':'未检测到可用麦克风，请检查设备。',
   'no-speech':'没有听到声音，请再试一次。',
   'network':'无法连接语音识别服务。'+speechHint,
   'language-not-supported':'当前浏览器不支持中文听写。'+speechHint
  };
  endVoice(s,{message:errors[e.error]||'语音识别已中断。'+speechHint})
 };
 engine.onend=()=>endVoice(s,{message:s.transcript.trim()?'':'没有识别到文字，请再试一次。'});
 try{engine.start()}catch{endVoice(s,{message:'无法启动麦克风。'+speechHint})}
}
$('mic').onclick=()=>{
 if(localStorage.getItem('voiceNotice')==='ok'){startVoice();return}
 ask('使用中文语音输入','语音由浏览器识别，可能会发送到浏览器提供商的在线服务。工作台不保存录音。完成后请检查文字，自行发送。','开始听写',()=>{
  localStorage.setItem('voiceNotice','ok');startVoice()
 })
};
$('voiceCancel').onclick=()=>endVoice(dictation,{cancel:true});
$('voiceDone').onclick=()=>{
 const s=dictation;if(!s)return;
 $('voiceStatus').textContent='正在整理…';$('voiceDone').disabled=true;
 clearTimeout(s.deadline);
 s.deadline=setTimeout(()=>endVoice(s),4000);
 try{s.engine.stop()}catch{endVoice(s)}
};
document.addEventListener('keydown',e=>{
 if(dictation&&e.key==='Escape'){e.preventDefault();endVoice(dictation,{cancel:true})}
},true);
document.addEventListener('visibilitychange',()=>{
 if(document.hidden)endVoice(dictation,{focus:false})
});
window.addEventListener('pagehide',cancelVoice);

// 附件和本地工具只从现有入口打开。
function isPhoto(name){return /\.(png|jpe?g|webp)$/i.test(name)}
const shotCache=new WeakMap();
async function thumbnail(file,button){
 const img=el('img','photoThumb');img.alt='';button.prepend(img);
 try{
  if(file.ref){
   if(!shotCache.has(file))shotCache.set(file,api('thumbnail',{name:file.ref}));
   img.src=(await shotCache.get(file)).src
  }else{
   const url=URL.createObjectURL(file);
   img.onload=img.onerror=()=>URL.revokeObjectURL(url);
   img.src=url
  }
 }catch{img.remove()}
}
async function inspectFile(file){
 modal('本地预览 · '+file.name);
 const out=el('p','','正在本机提取文字，扫描件可能需要一些时间…');body.append(out);
 try{
  const result=await api('inspect',{},[file]);
  if(!out.isConnected)return;
  out.textContent='仅在本机读取。图片识别可能有误，请核对数字与姓名。';
  body.append(el('pre','',result.text),button('复制文字','copy',()=>navigator.clipboard.writeText(result.text).then(()=>notice('已复制')).catch(failure)))
 }catch(e){if(out.isConnected){out.remove();failure(e)}}
}
document.addEventListener('paste',e=>{
 if(dialog.open||dictation||!e.clipboardData?.files.length)return;
 e.preventDefault();attach(e.clipboardData.files)
});
async function captureImage(){
 let stream;
 try{
  stream=await navigator.mediaDevices.getDisplayMedia({video:true,audio:false});
  const video=document.createElement('video');video.srcObject=stream;video.muted=true;await video.play();
  const canvas=document.createElement('canvas');
  canvas.width=video.videoWidth;canvas.height=video.videoHeight;
  canvas.getContext('2d').drawImage(video,0,0);
  const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));
  if(!blob)throw Error();
  attach([new File([blob],'截图-'+Date.now()+'.png',{type:'image/png'})]);
  toast('截图已附加，点击缩略图可在本机识别')
 }catch{toast('未截取画面。也可以用系统截图，再粘贴到输入框。')}
 finally{stream?.getTracks().forEach(t=>t.stop())}
}
function fileTools(name){
 modal(name);
 option('在本机查看文字','查看段落编号、单元格位置或图片文字','doc',()=>inspectFile({name,ref:name}));
 if(readOnly)return;
 if(/\.(docx|pptx|xlsx)$/i.test(name)){
  option('编辑原文件',mode==='mock'?'本地替换，每行填写 原文 => 新文字，或 S1!B2 => 100':'用自然语言说明要修改的内容，正文会发送给模型。','pen',()=>changeTarget(name,false))
 }
 if(isPhoto(name)||/\.(pdf|pptx|docx)$/i.test(name))option('本地处理',/\.docx$/i.test(name)?'段落对齐、字号、行距':isPhoto(name)?'裁剪、缩放、旋转、压缩':/\.pdf$/i.test(name)?'提取页面、合并、旋转、批注':'移动形状、替换图片','sliders',()=>localEditor(name));
 option('移动或重命名','使用分区内已有目录，保留文件扩展名','folder',()=>localEditor('',name+' => '+name))
}
function localEditor(name,initial=''){
 modal(name?'本地处理':'移动与重命名');
 const choices=!name?['原路径 => 目标目录/新文件名']:isPhoto(name)?
 ['缩放 1200','裁剪 0 0 400 300','旋转 90','压缩 80']:/\.pdf$/i.test(name)?
 ['拆分 1-2;3-4','提取 1-3,5','合并 另一份.pdf','批注 1 请核对','旋转 1 90']:/\.docx$/i.test(name)?['对齐 段1 居中','字号 段1 18','行距 全文 1.5']:['移动 1 2 3 4','换图 1 2 图片.png'];
 const hint=!name?'每行一项，路径相对当前项目。目标目录须已存在，最多 50 个文件。':isPhoto(name)?
 '缩放填宽度，裁剪填左上右下像素坐标。重新编码会清除元数据，PNG 压缩会减少颜色。':/\.pdf$/i.test(name)?
 '拆分会保留原件，分号分隔各份页码。提取会用选定页替换当前文件，合并会追加另一份 PDF。批注、旋转先填页码。处理会影响签名和表单。':
 /\.docx$/i.test(name)?'在本机预览中查段落编号，或用全文。字号为磅，行距为倍数。':
 '先填页码、形状序号，再填左上角坐标（厘米）或图片路径。可在本地预览中查序号。';
 const input=el('textarea');input.placeholder=choices[0];input.value=initial;input.setAttribute('aria-label','处理要求');
 body.append(el('strong','',name||activeProject().name),el('p','',hint));
 if(name){
  const group=el('div','actions toolExamples');
  for(const c of choices)group.append(button(c,null,()=>{input.value=c;input.focus()},'outline'));
  body.append(group)
 }
 const direct=!!grant;
 const submit=button(direct?'直接执行':'预览修改',null,async()=>{
  if(!input.value.trim())return;
  submit.disabled=true;
  try{
   const cmd=input.value, result=await api('local_preview',{name,cmd});
   if(!submit.isConnected)return;
   if(result.saved){dialog.close();toast('已执行，可在项目文件的操作记录中撤销');return}
   modal('确认本地修改');
   body.append(el('strong','',result.title),el('pre','',result.summary));
   const pair=el('div','photoPair');
   for(const key of ['before','after'])if(result[key]){
    const img=el('img');img.alt=key==='before'?'修改前':'修改后';img.src=result[key];pair.append(img)
   }
   body.append(pair,button('返回修改',null,()=>localEditor(name,cmd)),button(name?(cmd.trim().startsWith('拆分 ')?'确认拆分':'备份并保存'):'确认整理',null,async e=>{
    e.currentTarget.disabled=true;
    try{await api('local_save',{ticket:result.ticket});dialog.close();toast('已完成，可在项目文件的操作记录中撤销')}catch(err){failure(err)}
   },'primary'))
  }catch(e){failure(e)}finally{submit.disabled=false}
 },'primary');
 body.append(input,el('small',direct?'warn':'',direct?'完全访问已开启，提交会立即修改本机文件。':'只在当前分区内操作。'),submit);input.focus()
}
async function localLog(){
 modal('本地处理与整理记录');
 try{
  const {items}=await api('local_log');
  body.append(el('p','',(items.length?'':'暂无记录。')+'对话中的文档编辑请在原对话里撤销。'));
  for(const item of items){
   const row=el('div','fileRow');row.append(el('span','grow projectPath',item.title));
   if(item.undone)row.append(el('small','','已撤销'));
   else if(!readOnly)row.append(button('撤销',null,()=>ask('撤销本次操作？',item.title+(item.title.includes(' · 拆分 ')?'。将移除拆分生成且未变化的文件。':''),'确认撤销',async()=>{
    try{await api('local_undo',{id:item.id});await localLog()}catch(e){failure(e)}
   })));
   body.append(row)
  }
 }catch(e){failure(e)}
}

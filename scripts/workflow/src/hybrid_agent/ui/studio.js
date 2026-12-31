'use strict';
const Studio=(()=>{
 const initialTurn=new URLSearchParams(location.search).get('turn')||'';
 const input=$('input'),auto=$('complete'),findBar=$('findBar'),chips=$('chips'),queueBar=$('queueBar');
 const modes={chat:['对话','chat','常规问答和分析'],plan:['计划','list','先列步骤和验收条件'],review:['审查','review','按严重程度分析代码问题'],
  explain:['讲解','bulb','追踪代码的执行路径'],test:['测试','code','生成测试与边界用例'],write:['写作','pen','撰写或润色文稿']};
 let task='chat',engine='crew',persistent=false,effort='medium',web=false,cli=false,link={},nextJump='',lookup=0,query='',matches=[],index=0,
  previous=new Map(),readyOnce=false,ignoreNext=false,pendingBranch=null,lastInput='',streamBusy=false,streamAgain=false,voice=null;
 const config=()=>get('options',{size:15,wide:false,notify:true,confirm:false});
 function key(k){return 'hybrid.studio.1.'+project+'.'+k}
 function get(k,def,storage=localStorage){if(Hub.has(k))return Hub.get(k,def);try{return JSON.parse(storage.getItem(key(k)))??def}catch{return def}}
 function put(k,v,storage=localStorage){
  if(Hub.has(k))return Hub.put(k,v);
  try{if(v===null)storage.removeItem(key(k));else storage.setItem(key(k),JSON.stringify(v));return true}
  catch{toast('本地存储空间不足，请先下载需要的内容');return false}
 }
 function keep(id,value){put('draft.'+id,value||null,sessionStorage)}
 const draft=(id,local)=>local??get('draft.'+id,'',sessionStorage);
 function saveInput(){if(!edit&&!dictation&&!submitting)keep(room,input.value)}
 window.addEventListener('pagehide',saveInput);
 function resetEngine(){engine='crew';web=false;persistent=false}
 function applyAppearance(){
  const cfg=config();root.style.setProperty('--chatSize',(cfg.size||15)+'px');
  root.classList.toggle('broad',!!cfg.wide);root.classList.toggle('compactMeta',!!cfg.compact);
 }
 function ready(){
  applyAppearance();readyOnce=true;Panels.ready();
  if(initialTurn)nextJump=initialTurn;
  if(!room)input.focus({preventScroll:true})
 }
 function onList(data){
  cli=!!data.codex;
  if(engine!=='crew'&&(mode==='mock'||!prefs.allow_real))resetEngine();
  $('runCount').textContent=rooms.filter(r=>r.status==='running').length||'';
  const unread=new Set(get('unread',[]));
  for(const r of rooms){
   if(previous.get(r.id)==='running'&&r.status!=='running'){
    if(r.id!==room||document.hidden)unread.add(r.id);
    if(config().notify&&!(r.id===room&&r.flow_label))toast(r.name.slice(0,22)+' · '+label(r))
   }
  }
  put('unread',[...unread]);previous=new Map(rooms.map(r=>[r.id,r.status]));
  if(dialog.open&&$('taskRows'))drawTasks()
 }
 function historyRow(line,r){
  if(get('unread',[]).includes(r.id))line.classList.add('unread');
  if(r.origin)line.children[0].prepend(icon('branch'));
  line.dataset.state=r.status
 }
 function leaving(id,sent){
  if(readyOnce&&!sent&&!edit)saveInput();
  if(sent)keep(room,'');
  if(voice)stopVoice();
  if(!sent&&id!==room){task='chat';Flow.reset();persistent=false}
  link={};findBar.hidden=true;query='';matches=[];hideAuto();$('branchBar').hidden=true;
  root.classList.remove('writing');Panels.changed();
 }
 function entered(id){
  if(id)put('unread',get('unread',[]).filter(v=>v!==id));
  $('chatMenu').title=rooms.find(r=>r.id===id)?.name||'对话与工具';
  if(pendingBranch&&pendingBranch.id===id){
   const info=pendingBranch;pendingBranch=null;
   if(info.edit){setText(info.text);saveInput()}
  }
  if(!id)Panels.refresh()
 }
 function loaded(){
  RouteMap.loaded();Panels.refresh();Flow.update();
  if(nextJump){jump(nextJump);nextJump=''}
  if(!turns.length&&link.origin&&!$('messages').querySelector('.branchHint'))$('messages').append(el('div','branchHint','已创建独立分支，可以在下方继续提问。'))
 }
 function branch(value){
  link=value||{};const bar=$('branchBar');
  bar.hidden=!link.origin&&!link.continuation_room;
  bar.replaceChildren();
  if(link.origin){
   const from=rooms.find(r=>r.id===link.origin)?.name||'原对话';
   const label=link.continued_from?'接续自 ':'分支自 ';
   bar.append(button(label+from,'branch',()=>go(link.origin,link.anchor)));
   if(!link.continued_from&&link.items?.length)bar.append(el('span','',link.items.length+' 轮'))
  }
  if(link.continuation_room)bar.append(button('打开接续对话','right',()=>go(link.continuation_room)))
 }
 function inherited(msg){
  if(!link.items?.length)return;
  const d=el('details','prior');d.append(el('summary','',link.continued_from?'查看接续资料':'查看继承的 '+link.items.length+' 轮历史'));
  d.ontoggle=()=>{
   if(!d.open||d.childElementCount>1)return;
   for(const t of link.items){
    const text=el('div','reply');Rich.format(text,t.reply);
    d.append(el('div','user',t.task),text)
   }
  };msg.append(d)
 }
 function go(id,tid=''){
  if(id===room){dialog.close();closeSide();Panels.focusChat();if(tid)jump(tid);return}
  nextJump=tid;openRoom(id)
 }
 function jump(tid,tail=false){
  if(Reader.active){
   if(Team.current()?.id!==tid&&turns.some(t=>t.id===tid))Team.select(tid);
   return
  }
  const node=[...$('messages').querySelectorAll('.assistant')].find(x=>x.dataset.tid===tid);
  if(!node)return;
  const item=tail?node.querySelector('.pending')||node:node.previousElementSibling;
  item?.scrollIntoView({block:tail?'center':'start'});node.classList.add('located');setTimeout(()=>node.classList.remove('located'),1550)
 }
 function insert(value){
  if(input.disabled||edit||submitting)return toast('请先处理当前任务或新建对话');
  if(dialog.open)dialog.close();Panels.focusChat();
  setText([input.value.trimEnd(),value].filter(Boolean).join('\n\n'));saveInput();
  input.selectionStart=input.selectionEnd=input.value.length
 }
 function setMode(value){if(edit)return toast('文件编辑使用标准工作流');task=value;updateTools();input.focus()}
 function flowMenu(){
  modal('任务模式');
  for(const [k,[name,i,desc]] of Object.entries(modes))option(name,desc,i,()=>{dialog.close();setMode(k)},task===k);
  option('项目指令',get('instructions','')?'已设置，点击查看或停用':'设置本分区的写作和工作要求','sliders',instructions)
 }
 function engines(){
  modal('执行方式');
  option('标准工作流','模型路由、执行和复核，保留审批与升档设置。','route',()=>{resetEngine();dialog.close();updateTools()},engine==='crew');
  option('流式直答','直接请求指定的 OpenAI 兼容或 Anthropic 文本模型，逐步显示回答。单次请求，不自动重试。','activity',()=>{
   if(mode!=='hybrid'){ask('启用流式直答','切到真实模型，发送消息时可能计费。请选择支持流式传输的模型。','选择模型',()=>{mode='hybrid';engine='stream';model='';updateTools();$('model').click()})}
   else{engine='stream';dialog.close();updateTools();$('model').click()}
  },engine==='stream').disabled=!prefs.allow_real;
  option('Codex CLI',cli?'使用本机 Codex 登录，支持推理强度和联网搜索。每次发送单独确认。':'未找到本机 Codex CLI','code',codexSetup,engine==='codex').disabled=!cli||!prefs.allow_real;
  if(!prefs.allow_real)body.append(el('p','','全局设置已关闭真实模型调用。'))
 }
 function codexSetup(){
  if(!cli||!prefs.allow_real)return toast('请检查本机 Codex 和全局设置');
  modal('Codex CLI');dialog.className='config';
  body.append(el('p','','使用本机登录发起独立的只读文本任务。只提交当前问题、选中的历史和附件文本，不继承桌面对话。使用账户额度，费用以账户为准。'));
  const retain=selectField(body,'会话记录',[['off','独立任务'],['on','持续会话 · 在 Codex 本机保存']],persistent?'on':'off');
  body.append(el('small','','持续会话将复用本对话上一轮 Codex 记录，包含此前已提交的上下文。更换联网选项后新建会话。'));
  const level=selectField(body,'推理强度',[['low','低'],['medium','中'],['high','高'],['xhigh','很高'],['max','最高'],['ultra','超高']],effort);
  body.append(el('small','','具体支持档位和输出上限由本机 CLI 当前模型决定。'));
  const search=selectField(body,'联网搜索',[['off','关闭'],['on','允许 Codex 联网搜索']],web?'on':'off');
  body.append(button('选用 Codex',null,()=>{engine='codex';persistent=retain.value==='on';mode='hybrid';model='';effort=level.value;web=search.value==='on';dialog.close();updateTools()},'primary'))
 }
 const modelMenu=$('model').onclick;
 $('model').onclick=()=>engine==='codex'?codexSetup():modelMenu();
 function tools(){
  if(edit){if(engine==='codex'){mode='mock';model=''}resetEngine();task='chat'}
  const [title,i]=modes[task];
  $('taskMode').replaceChildren(icon(i),el('span','',title));$('taskMode').classList.toggle('enabled',task!=='chat');
  $('taskMode').disabled=!!edit;
  const engineName=engine==='codex'?'Codex · '+effort+(web?' · 联网':''):engine==='stream'?'流式直答':'标准工作流';
  $('engine').replaceChildren(icon('route'),el('span','',engineName),icon('down'));$('engine').disabled=!!edit;
  if(engine==='codex'){$('modelname').textContent=persistent?'Codex · 持续':'Codex CLI';$('footnote').textContent='使用 Codex 账户额度 · 发送前确认'+(web?' · 允许联网搜索':'')}
  const last=turns.at(-1),running=last?.status==='running';
  $('stopTask').hidden=!running;$('send').hidden=!!running;
  $('stopTask').disabled=!last?.stoppable;
  if(!room&&!edit)input.placeholder='输入消息，或用「总任务：」开始自动工作流';
  if(running&&!submitting)input.placeholder='可以先写下一条消息，当前任务结束后再发送';
  const currentTitle=rooms.find(r=>r.id===room)?.name;
  if(readyOnce)document.title=(currentTitle||activeProject()?.name||'工作台').slice(0,52)+' · Hybrid';
  chips.replaceChildren();
  if(!edit&&get('instructions',''))chips.append(button('项目指令','sliders',instructions));
  if(!edit&&task!=='chat')chips.append(button(title+'模式','close',()=>setMode('chat')));
  if(engine==='stream')chips.append(button('直答 · 不升档','close',()=>{resetEngine();updateTools()}));
  chips.hidden=!chips.childElementCount;
  drawQueue();Flow.tools(engine)
 }
 function beforeSend(confirmed,choice){
  if(!edit&&task!=='chat'&&choice==='vision')return toast('视觉请求请选择对话模式');
  if(!edit&&engine==='stream'&&!models.hybrid?.some(m=>m.key===model&&m.available&&['openai','anthropic'].includes(m.provider))){
   toast('请指定兼容的文本模型');$('model').click();return false
  }
  if(engine!=='crew'&&files.some(f=>isPhoto(f.name)))return toast('图片请使用标准工作流');
  if(Flow.selected()&&choice==='vision')return toast('视觉模式请关闭逐级审查');
  if(!confirmed&&mode==='hybrid'&&(engine==='codex'||config().confirm||get('instructions','')||Flow.selected())){
   const dest=engine==='codex'?'本机 Codex CLI':activeAPI()?.name||'原有模型池';
   const lines=['目标为 '+dest+(web&&engine==='codex'?'，允许联网搜索':'')+'。','将发送当前问题'+(files.length?'、'+files.length+' 个附件':'')+
    (policy==='off'||edit?'':'和符合条件的对话历史')+(!edit&&get('instructions','')?'，包含项目指令':'')+'。',engine==='codex'?'使用 Codex 账户额度，可能计费。':'按当前 API 配置计费。'];
   if(engine==='codex'&&persistent)lines.push('持续会话会在 Codex 保存记录，并可能带上此前已提交的全部内容。');
   if(Flow.automatic())lines.push('自动工作流会先调用规划模型拆解总目标，再按依赖执行、审查和汇总。');
   if(Flow.selected())lines.push('逐级审查将把所选资料及成果交给执行模型和上一级审查模型。可能包含并行调用、一次返修与复审。');
   const current=room,copy=input.value,settings=JSON.stringify([engine,mode,task,activeAPI()?.revision,model,policy,params(),turns.at(-1)?.version]);
   ask('确认本次发送',lines.join('\n'),'确认发送',()=>{if(current===room&&input.value===copy&&settings===JSON.stringify([engine,mode,task,activeAPI()?.revision,model,policy,params(),turns.at(-1)?.version]))send(choice,true);else toast('对话或配置有变化，请重新核对后发送')});
   return false
  }
  lastInput=input.value;return true
 }
 function params(){
  const info={...Flow.params(),engine,task_mode:task,instructions:edit?'':get('instructions','')};
  if(engine!=='codex')Object.assign(info,effortParams());
  if(engine==='codex')Object.assign(info,{allow_cli:'1',revision:'',persistent:persistent?'1':'0',effort,web:web?'1':'0'});
  return info
 }
 function sent(id){keep(id,'');if(id===room){task='chat';root.classList.remove('writing');hideAuto()}}
 function question(msg,t){
  const block=el('div','question'),row=el('div','questionTools');
  const a=button('','copy',()=>Rich.copy(t.task));a.title='复制问题';a.setAttribute('aria-label',a.title);row.append(a);
  if(t.status!=='running'&&!t.edit){
   const b=button('','pen',()=>fork(t,'edit'));b.title='编辑问题并分支';b.setAttribute('aria-label',b.title);row.append(b)
  }
  if(t.task_mode&&t.task_mode!=='chat')row.prepend(el('small','',modes[t.task_mode]?.[0]));
  const text=el('div','user',t.task);block.append(text,row);msg.append(block)
 }
 function running(t,reply){
  reply.append(button(t.stopping?'正在停止…':(t.progress||'已提交')+' · 查看进度','activity',()=>Panels.open('trace',t.id),'working'));
  const p=el('div','streamText',t.partial||'');p.id='streamText';p.setAttribute('aria-live','off');reply.append(p)
 }
 async function partial(){
  if(streamBusy){streamAgain=true;return}
  const t=turns.at(-1),out=$('streamText');
  if(!out||t?.status!=='running')return;
  streamBusy=true;
  try{
   const data=await api('partial',{tid:t.id,view:Reader.active?'reading':''});
   if(out.isConnected&&data.text){
    const scroll=out.closest('.readText')||feed;
    const follow=scroll.scrollHeight-scroll.scrollTop-scroll.clientHeight<100;
    out.textContent=data.text;if(follow)scroll.scrollTop=scroll.scrollHeight
   }
  }catch{}finally{streamBusy=false;if(streamAgain){streamAgain=false;partial()}}
 }
 async function stop(t=turns.at(-1)){
  if(!t?.stoppable||busy&&!turns.includes(t))return;
  try{await api('stop',{tid:t.id});toast('已请求停止，已发出的模型请求仍可能计费');await load()}catch(e){error(e)}
 }
 $('stopTask').onclick=()=>stop();

 function fork(t,kind){
  if(busy||submitting||edit||files.length)return toast('请先完成当前任务或移除附件');
  const before=kind!=='fork',modify=kind==='edit';
  const title=modify?'编辑后创建分支':before?'重新生成':'从此处创建分支';
  const desc=(before?'继承此问题之前的问答。':'继承到这条回复为止的问答。')+
   '原对话保持不变，附件需重新添加。'+(before?'将在新对话中填入问题，由你确认发送。':'');
  ask(title,desc,'创建分支',async value=>{
   if(submitting)return;
   try{
    const data=await api('fork',{tid:t.id,version:t.version,before:before?'1':'0'});
    pendingBranch={id:data.room,edit:before,text:modify?value:t.task};
    openRoom(data.room);await refresh();
    if(before)toast('已在独立分支填入问题，请确认模型和附件后发送')
   }catch(e){error(e)}
  },modify?t.task:null)
 }
 function stopVoice(){if(voice){speechSynthesis.cancel();voice=null}}
 function speak(text){
  if(voice){stopVoice();toast('已停止朗读');return}
  if(!window.speechSynthesis)return toast('当前浏览器不支持朗读');
  const voices=speechSynthesis.getVoices().filter(v=>v.localService);
  const v=voices.find(v=>/^zh/i.test(v.lang))||voices[0];
  if(!v)return toast('没有可用的本机语音，请检查系统语音包');
  const parts=text.match(/[\s\S]{1,180}/g)||[];let n=0;
  const next=()=>{if(!parts[n]){voice=null;return}
   const u=new SpeechSynthesisUtterance(parts[n++]);voice=u;u.voice=v;u.lang=v.lang;
   u.onend=()=>{if(u===voice)next()};u.onerror=()=>{if(u===voice){voice=null;toast('无法朗读此内容')}};
   speechSynthesis.speak(u)
  };next()
 }
 window.speechSynthesis?.getVoices();
 function deepLink(id,tid=''){
  const u=new URL('/',location.href);u.searchParams.set('project',project);if(tid)u.searchParams.set('turn',tid);u.hash=id;
  return u.href
 }
 function replyActions(bar,t){
  const text=t.diff||t.reply||'';
  bar.append(button('流程','route',()=>Panels.open('trace',t.id)));
  if(t.diff)bar.append(button('审阅','diff',()=>Panels.review(t)));
  else if(t.reply&&!t.edit)bar.append(button('画布','canvas',()=>Panels.importText(t.reply)));
  const save=button('', 'bookmark',async()=>{
   try{await api('bookmark',{tid:t.id,value:t.bookmarked?'0':'1'});toast(t.bookmarked?'已取消收藏':'已加入任务中心的收藏');await load()}catch(e){error(e)}
  });
  save.title=t.bookmarked?'取消收藏':'收藏回复';save.setAttribute('aria-label',save.title);save.setAttribute('aria-pressed',String(t.bookmarked));
  const more=button('','more',e=>{
   const add=popupAt(e.currentTarget,'top-end');
   add('加入项目记忆','','bookmark',()=>Hub.remember(text));
   if(!t.edit&&!Flow.needs(t)){
    if(['pending','done'].includes(t.status))add('从此处分支','','branch',()=>fork(t,'fork'));
    add('重新生成','在新分支中确认发送','retry',()=>fork(t,'retry'));
    add('再次编辑','填入原问题，不含附件','pen',()=>insert(t.task))
   }
   if(text){
    add('引用回复','','quote',()=>insert(text.split('\n').map(l=>'> '+l).join('\n')+'\n\n'));
    add('提取到计划','','list',()=>Panels.addPlan(text));
    add(voice?'停止朗读':'朗读回复','仅使用本机语音','sound',()=>speak(text));
    add('下载回复','','save',()=>Rich.download(t.diff?'changes.diff':'Hybrid.md',text))
   }
   add('复制本机链接','','link',()=>Rich.copy(deepLink(room,t.id)))
  });more.title='更多回复操作';more.setAttribute('aria-label',more.title);bar.append(save,more)
 }
 function roomActions(add,r){
  add('在右侧对照','','panel',()=>Panels.open('compare',r.id));
  add('复制本机链接','','link',()=>Rich.copy(deepLink(r.id)));
  add('在新标签打开','','panel',()=>window.open(deepLink(r.id),'_blank','noopener'));
  const ids=get('unread',[]);
  add(ids.includes(r.id)?'标为已读':'标为未读','','chat',()=>{put('unread',ids.includes(r.id)?ids.filter(s=>s!==r.id):[...ids,r.id]);drawHistory()})
 }
 async function exportChat(kind){
  const r=rooms.find(r=>r.id===room);if(!r)return;
  const data=Reader.active?await api('detail'):{branch:link,turns};
  const all=[...(data.branch.items||[]),...data.turns].map(t=>({question:t.task,answer:t.diff||t.reply,model:t.model,created:t.created,status:t.status,tokens:t.tokens}));
  const text=kind==='json'?JSON.stringify({title:r.name,turns:all},null,2):all.map(t=>
   (kind==='md'?'## ':'')+'我\n\n'+t.question+'\n\n'+(kind==='md'?'## ':'')+'Hybrid\n\n'+t.answer).join('\n\n');
  Rich.download(r.name.slice(0,56)+'.'+kind,text)
 }
 function chatMenu(e){
  const add=popupAt(e.currentTarget,'bottom-end');
  add('协作与工具','','branch',Hub.menu);
  add('命令菜单','Ctrl + Shift + P','command',commands);
  add('任务中心','','activity',activity);
  add('工作区','','panel',()=>Panels.open());
  add('跨对话对照','','chat',()=>Panels.open('compare'));
  if(room){
   add(Reader.classic?'返回阅读工作台':'展开完整对话',Reader.classic?'':'载入所有历史消息','list',Reader.toggleClassic);
   add('对话内查找','Ctrl + F','search',find);
   const r=rooms.find(r=>r.id===room);
   if(r)add('管理对话','重命名、置顶或归档','chat',()=>actions(r,$('chatMenu')));
   add('导出对话','','save',()=>{modal('导出到本机');for(const k of ['md','txt','json'])option(({md:'Markdown',txt:'纯文本',json:'JSON'})[k],'含分支引用的文字，不含附件原件','save',()=>{exportChat(k).catch(error);dialog.close()})})
  }
  add('项目指令','','sliders',instructions);add('提示词库','','doc',templates);
  add('切换深浅色','','moon',()=>$('theme').click());add('工作台偏好','','settings',preferences);add('键盘快捷键','','keyboard',shortcuts)
 }
 $('chatMenu').onclick=chatMenu;
 function search(){
  closeSide();modal('搜索对话');dialog.className='wide searchDialog';
  const inp=el('input');inp.placeholder='搜索当前分区的标题、提问和回复';inp.maxLength=160;
  const results=el('div','results');body.append(inp,results);let delay,n=0;
  function hit(r,desc,tid=''){
   const b=button('',tid?'search':'chat',()=>go(r.id,tid),'option'),s=el('div','',r.name);
   s.append(el('small','',desc));b.append(s);results.append(b)
  }
  inp.oninput=()=>{
   const version=++n,q=inp.value.toLowerCase().trim();clearTimeout(delay);
   results.replaceChildren();
   for(const r of rooms.filter(r=>r.name.toLowerCase().includes(q)))hit(r,(r.archived?'已归档 · ':'')+label(r));
   if(!q)return;
   const hint=el('p','','正在搜索正文…');results.append(hint);
   delay=setTimeout(async()=>{
    try{
     const data=await api('search_text',{q});if(n!==version||!results.isConnected)return;
     hint.textContent=data.matches.length?'正文匹配 · '+data.matches.length+(data.limited?' 以上':''):'没有匹配的正文';
     for(const m of data.matches){const r=rooms.find(r=>r.id===m.room);if(r)hit(r,m.kind+' · '+m.snippet,m.tid)}
    }catch(e){hint.textContent=e.message}
   },260)
  };
  inp.oninput();inp.focus()
 }
 function find(){
  if(!room)return;
  findBar.hidden=false;const q=el('input');q.placeholder=Reader.active?'查找当前显示的正文':'在本对话中查找';q.maxLength=160;
  const count=el('small');count.id='matches';
  const quit=()=>{query='';findBar.hidden=true;highlight();input.focus()};
  const control=(key,title,fn)=>{const b=button('',key,fn);b.title=title;b.setAttribute('aria-label',title);return b};
  findBar.replaceChildren(q,count,control('up','上一个',()=>selectMatch(-1)),control('down','下一个',()=>selectMatch(1)),control('close','关闭查找',quit));
  if(Reader.active){
   const all=button('全部轮次',null,async()=>{
    await Reader.toggleClassic();
    if(!Reader.active){all.remove();q.placeholder='在本对话中查找';highlight();q.focus()}
   });
   all.title='载入完整对话并查找';findBar.append(all)
  }
  q.oninput=()=>{query=q.value;index=0;highlight()};
  q.onkeydown=e=>{if(e.isComposing)return;if(e.key==='Enter')selectMatch(e.shiftKey?-1:1);if(e.key==='Escape'){e.stopPropagation();quit()}};
  q.focus()
 }
 function selectMatch(step){
  const n=matches.length;if(n){matches[index]?.classList.remove('found');index=(index+n+step)%n;
   const item=matches[index];item.classList.add('found');item.scrollIntoView({block:'center'})}
  if($('matches'))$('matches').textContent=(n?index+1:0)+' / '+n
 }
 function highlight(){
  for(const mark of $('messages').querySelectorAll('mark.match')){const p=mark.parentNode;mark.replaceWith(document.createTextNode(mark.textContent));p.normalize()}
  matches=[];if(!query){selectMatch(0);return}
  const pattern=new RegExp(query.replace(/[.*+?^$()|[\]\\]/g,'\\$&'),'gi');
  const walk=document.createTreeWalker($('messages'),NodeFilter.SHOW_TEXT);let n;const found=[];
  while(n=walk.nextNode())if(!n.parentElement.closest('button,svg,small,.meta')&&n.textContent.toLowerCase().includes(query.toLowerCase()))found.push(n);
  for(const text of found){
   const frag=document.createDocumentFragment();let p=0;
   for(const m of text.data.matchAll(pattern)){
    const mark=el('mark','match',m[0]);matches.push(mark);frag.append(text.data.slice(p,m.index),mark);p=m.index+m[0].length;
    if(matches.length>=1500)break
   }
   frag.append(text.data.slice(p));text.replaceWith(frag);if(matches.length>=1500)break
  }
  if(index>=matches.length)index=0;selectMatch(0)
 }
 function rendered(){if(!findBar.hidden)highlight()}
 const quote=button('引用','quote',()=>{const value=selection;quote.hidden=true;document.getSelection()?.removeAllRanges();insert('> '+value.replace(/\n/g,'\n> ')+'\n\n')},'quotePick');
 let selection='';quote.hidden=true;root.append(quote);
 document.addEventListener('selectionchange',()=>{
  const s=document.getSelection();
  if(!s||s.isCollapsed||!s.rangeCount||![$('messages'),document.querySelector('.sideReader')].some(node=>node?.contains(s.anchorNode)&&node.contains(s.focusNode))||dialog.open||input.disabled){quote.hidden=true;return}
  const r=s.getRangeAt(0).getBoundingClientRect();selection=s.toString();quote.hidden=!selection.trim();
  quote.style.left=Math.max(8,Math.min(innerWidth-90,r.left+r.width/2-35))+'px';quote.style.top=Math.max(8,r.top-42)+'px'
 });
 quote.onpointerdown=e=>e.preventDefault();feed.addEventListener('scroll',()=>quote.hidden=true);

 let group='all',taskVersion=0;
 function activity(which='all'){
  closeSide();modal('任务中心');dialog.className='wide tasks';
  const tabs=el('div','taskTabs'),list=el('div','results');list.id='taskRows';
  group=which;
  for(const [id,title] of [['all','全部'],['running','运行中'],['waiting','待接手'],['pending','待审批'],['failed','异常'],['saved','收藏'],['queue','待发送']]){
   const b=button(title,null,()=>{group=id;drawTasks()});b.dataset.group=id;tabs.append(b)
  }
  body.append(tabs,list);drawTasks()
 }
 function taskRow(r,list,tid='',title='',time=null){
  const item=button('',tid?'bookmark':r.origin?'branch':'chat',()=>go(r.id,tid),'option');
  const desc=el('div','grow',title||r.name);desc.append(el('small','',(r.archived?'已归档 · ':'')+new Date((time||r.time)*1000).toLocaleString('zh-CN')));
  item.append(desc,el('span','stage '+r.status,label(r)));list.append(item)
 }
 async function drawTasks(){
  const list=$('taskRows'),id=++taskVersion;if(!list)return;
  for(const b of body.querySelectorAll('[data-group]'))b.setAttribute('aria-pressed',String(b.dataset.group===group));
  list.replaceChildren();
  if(group==='saved'){
   try{
    const {items}=await api('saved_turns');if(id!==taskVersion)return;
    for(const item of items){const r=rooms.find(r=>r.id===item.room);if(r)taskRow(r,list,item.tid,item.title,item.created)}
   }catch(e){failure(e)}
  }else if(group==='queue'){
   list.append(subtitle('只列出这条对话在当前标签页暂存的消息，取回后由你发送。'));
   for(const [n,x] of queue().entries()){
    if(x.room!==room)continue;
    const row=el('div','queueRow');
    row.append(button(x.text,'pen',()=>{
     if(input.disabled||edit)return failure(Error('当前任务需要先处理'));
     insert(x.text);dropQueue(n)
    },'option'),button('移除',null,()=>{dropQueue(n);drawTasks()}));list.append(row)
   }
  }else{
   for(const r of rooms.filter(r=>group==='all'?!r.archived:group==='waiting'?['paused','external','attention','summary','blocked'].includes(r.status):group==='failed'?['interrupted','failed'].includes(r.status):group===r.status))taskRow(r,list)
  }
  if(!list.children.length)list.append(el('div','empty','暂无相关记录'))
 }
 const subtitle=text=>el('p','',text);
 const queue=()=>get('queue',[],sessionStorage);
 function dropQueue(n){const q=queue();q.splice(n,1);put('queue',q,sessionStorage);drawQueue()}
 function enqueue(){
  if(!input.value.trim()||files.length||edit)return toast('仅支持暂存输入框里的纯文字');
  if(put('queue',[...queue(),{text:input.value,room}],sessionStorage)){setText('');keep(room,'');hideAuto();drawQueue()}
 }
 function drawQueue(){
  const q=queue().filter(x=>x.room===room);queueBar.hidden=!q.length&&!(busy&&input.value.trim()&&!submitting);
  queueBar.replaceChildren();
  if(q.length)queueBar.append(button('待发送 '+q.length,'clock',()=>activity('queue')));
  if(busy&&input.value.trim()&&!submitting)queueBar.append(button('暂存这条','plus',enqueue))
 }
 function instructions(){
  modal('项目指令');const area=el('textarea');area.value=get('instructions','');area.placeholder='例如，回答使用中文，代码示例要附测试';
  body.append(subtitle('仅保存在本机。每次从本页发送普通对话时附带这些内容，适用于当前分区。清空后保存即可停用。'),area,
   button('保存指令','check',()=>{if(put('instructions',area.value.trim())){dialog.close();updateTools()}},'primary'));area.focus()
 }
 function templates(){
  modal('提示词库');const all=get('templates',[]);
  const editTemplate=(n=-1)=>{
   modal('编辑提示词');const title=field(body,'名称',all[n]?.title||''),area=el('textarea');
   area.value=all[n]?.text||(n<0?input.value:'');area.placeholder='输入可复用的提示词';
   body.append(area,button('保存',null,()=>{
    if(!title.value.trim()||!area.value.trim())return notice('请填写名称和正文','error');
    all[n<0?all.length:n]={title:title.value.trim(),text:area.value};if(put('templates',all))templates()
   },'primary'));
   if(n>=0)body.append(button('移除','trash',()=>ask('移除提示词',all[n].title,'移除',()=>{all.splice(n,1);put('templates',all);templates()})))
  };
  option('新建提示词','保存到此浏览器的当前项目','plus',()=>editTemplate());
  for(const [n,x] of all.entries()){
   const r=el('div','queueRow'),b=button('','doc',()=>insert(x.text),'option'),desc=el('div','',x.title);
   desc.append(el('small','',x.text.slice(0,85)));b.append(desc);r.append(b,button('编辑',null,()=>editTemplate(n)));body.append(r)
  }
  for(const [title,text] of [['排查错误','请根据以下现象分析原因，按验证成本排序，给出最小修复和回归用例。\n'],['交接当前任务','请按已完成、证据、未决问题和下一步整理交接记录。'],['对比方案','按相同标准比较以下方案的收益、成本和风险，最后给出建议。\n']])option(title,text,'doc',()=>insert(text))
 }
 function preferences(){
  modal('工作台偏好');dialog.className='config';const cfg=config();
  const size=selectField(body,'对话字号',[[14,'小 · 14'],[15,'标准 · 15'],[17,'大 · 17'],[19,'特大 · 19']],cfg.size);
  for(const [id,name] of [['wide','加宽阅读区'],['compact','收起回复下方的用量信息'],['notify','任务结束时在页面内提醒'],['confirm','每次发送真实请求前确认']]){
   const row=el('label','prefRow',name),c=el('input');c.type='checkbox';c.checked=!!cfg[id];c.onchange=()=>cfg[id]=c.checked;row.append(c);body.append(row)
  }
  body.append(subtitle('偏好仅在当前浏览器的此项目生效。Codex CLI 始终需要确认。'),
   button('保存偏好',null,()=>{cfg.size=Number(size.value);if(put('options',cfg)){applyAppearance();dialog.close()}},'primary'),
   button('全局设置','settings',globalPanel))
 }
 const keys=[['命令菜单','Ctrl Shift P'],['新对话','Ctrl K'],['搜索所有对话','Ctrl Shift F'],['查找当前对话','Ctrl F'],['展开或收起侧栏','Ctrl B'],['工作区','Ctrl J'],['文件','Ctrl Shift E'],['画布','Ctrl Shift L'],['打开设置','Ctrl ,'],['键盘快捷键','Ctrl /'],['切换模型','Ctrl Shift M'],['暂存输入','Alt Enter'],['取回上一条问题','↑'],['选择命令','/'],['引用文件','@']];
 function shortcuts(){
  modal('键盘快捷键');for(const [key,combo] of keys){
   const r=el('div','line',key);r.append(el('kbd','',combo));body.append(r)
  }
  body.append(subtitle('部分组合键可能由浏览器接管，也可点击命令菜单。'))
 }

 function entries(){
  return [
   ...Object.entries(modes).map(([id,[name,i,desc]])=>[id,name+'模式',i,()=>setMode(id),desc]),
   ['workflow','自动工作流','branch',()=>Flow.enableAuto(true),'只需输入总目标'],['team','任务分工','branch',Flow.configure],['hub','协作与工具','command',Hub.menu],
   ['memory','项目记忆','bookmark',Hub.memory],['schedule','定时与连续研究','clock',Hub.schedules],
   ['terminal','受控终端','code',Hub.terminal],['plugins','工具与技能','plug',Hub.plugins],
   ['new','新对话','compose',()=>$('new').click(),'Ctrl K'],
   ['search','搜索对话','search',search,'Ctrl Shift F'],
   ['tasks','任务中心','activity',()=>activity()],['saved','收藏回复','bookmark',()=>activity('saved')],
   ['flow','运行流程','route',()=>Panels.open('trace')],['canvas','打开画布','canvas',()=>Panels.open('canvas')],
   ['compare','对照阅读','panel',()=>Panels.open('compare')],
   ['todo','项目计划','list',()=>Panels.open('plan')],['files','项目文件','folder',()=>Panels.open('files'),'@'],
   ['diff','审阅变更','diff',()=>{Panels.open('files');Panels.changes()}],
   ['model','选择模型','sliders',()=>$('model').click()],['engine','执行方式','route',engines],
   ['codex','Codex CLI','code',codexSetup,'推理强度与联网搜索'],
   ['instructions','项目指令','sliders',instructions],['prompts','提示词库','doc',templates],
   ['queue','待发送列表','clock',()=>activity('queue')],['save','暂存输入','plus',enqueue,'Alt Enter'],
   ['usage','用量统计','chart',showStats],['prefs','工作台偏好','sliders',preferences],
   ['settings','全局设置','settings',globalPanel],['api','切换 API','plug',apiPanel],
   ['help','键盘快捷键','keyboard',shortcuts,'Ctrl /'],
   ...get('templates',[]).map((x,i)=>['p'+(i+1),x.title,'pen',()=>insert(x.text),'我的提示词']),
   ...(room?[['find','对话内查找','search',find],['export','导出 Markdown','save',()=>exportChat('md')]]:[])
  ]
 }
 const filterEntries=q=>entries().filter(e=>e.slice(0,2).join(' ').toLowerCase().includes(q.toLowerCase()));
 function commands(){
  closeSide();modal('命令菜单');dialog.className='wide commandDialog';
  const q=el('input'),list=el('div','commandList');q.placeholder='输入功能名或 / 命令';body.append(q,list);
  let selected=0;
  const refresh=()=>{
   list.replaceChildren();selected=0;
   for(const [id,title,i,fn,desc] of filterEntries(q.value.replace(/^\//,''))){
    const item=button(title,i,()=>{dialog.close();fn()},'commandItem');
    item.append(el('small','grow',desc||''),el('kbd','','/'+id));list.append(item)
   }
   list.firstElementChild?.classList.add('selected');
   if(!list.children.length)list.append(subtitle('未找到相关命令'))
  };
  q.oninput=refresh;q.onkeydown=e=>{if(e.isComposing)return;
   if(e.key==='Enter'){e.preventDefault();list.children[selected]?.click()}
   if(e.key.startsWith('Arrow')&&['Up','Down'].includes(e.key.slice(5))){
    e.preventDefault();list.children[selected]?.classList.remove('selected');selected=(selected+list.children.length+(e.key==='ArrowUp'?-1:1))%list.children.length;
    list.children[selected]?.classList.add('selected');list.children[selected]?.scrollIntoView({block:'nearest'})
   }
  };refresh();q.focus()
 }
 let cursor=0,autoDelay;
 function hideAuto(){lookup++;clearTimeout(autoDelay);auto.hidden=true;auto.replaceChildren();input.removeAttribute('aria-activedescendant')}
 function typing(){
  saveInput();hideAuto();if(edit||dictation||input.selectionStart!==input.selectionEnd)return;
  const at=input.selectionStart,match=input.value.slice(0,at).match(/(?:^|\s)([\/@])([^\s\/@]{0,56})$/);
  if(!match)return;
  const [,token,q]=match,id=lookup,original=input.value;cursor=0;
  function show(items){
   if(id!==lookup||input.value!==original)return;
   if(!items.length){auto.hidden=true;return}
   auto.replaceChildren();auto.hidden=false;
   for(const [n,[name,key,action,desc]] of items.slice(0,40).entries()){
    const b=button(name,key,()=>{
     if(original!==input.value||id!==lookup)return;
     hideAuto();input.setRangeText('',at-q.length-1,at,'end');updateTools();saveInput();action()
    },'commandItem');
    b.setAttribute('role','option');b.id='choice'+n;b.setAttribute('aria-selected',String(n===0));
    if(desc)b.append(el('kbd','',desc));auto.append(b)
   }
   input.setAttribute('aria-activedescendant','choice0');auto.scrollTop=0
  }
  if(token==='/')show(filterEntries(q).map(([id,title,i,fn])=>[title,i,fn,'/'+id]));
  else autoDelay=setTimeout(async()=>{
   try{
    const {paths}=await api('file_index',{q});
    show(paths.length?paths.map(path=>[path,'doc',()=>{if(files.some(f=>f.ref===path))toast('已经添加');else attach([{name:path,ref:path,size:0}])}]):[['打开项目文件','folder',()=>Panels.open('files')]])
   }catch(e){error(e)}
  },150)
 }
 input.addEventListener('keydown',e=>{
  if(e.isComposing)return;
  if(!auto.hidden&&['ArrowUp','ArrowDown','Escape','Tab','Enter'].includes(e.key)&&!e.shiftKey){
   e.preventDefault();e.stopImmediatePropagation();
   if(e.key==='Escape')return hideAuto();
   if(['Tab','Enter'].includes(e.key))return auto.children[cursor]?.click();
   auto.children[cursor]?.setAttribute('aria-selected','false');
   cursor=(cursor+(e.key==='ArrowUp'?-1:1)+auto.childElementCount)%auto.childElementCount;
   const b=auto.children[cursor];b.setAttribute('aria-selected','true');input.setAttribute('aria-activedescendant',b.id);b.scrollIntoView({block:'nearest'});return
  }
  if(e.altKey&&e.key==='Enter'){e.preventDefault();e.stopImmediatePropagation();enqueue()}
  if(e.key==='ArrowUp'&&!input.value&&!edit&&!busy){
    const last=turns.filter(t=>!t.edit).at(-1);
    if(last?.task_length||last?.index_only){
     e.preventDefault();
     const id=room;
     api('detail',{view:'turn',tid:last.id}).then(data=>{
      if(room===id&&!input.value&&!edit&&!busy){setText(data.turns[0].task);saveInput()}
     }).catch(error);
     return
    }
    const s=last?.task||lastInput;
   if(s){e.preventDefault();setText(s);saveInput()}
  }
 },true);
 document.addEventListener('pointerdown',e=>{if(!auto.contains(e.target)&&e.target!==input)hideAuto()});
 document.addEventListener('keydown',e=>{
  if(dialog.open||e.isComposing||dictation||!$('popup').hidden)return;
  if(e.key==='Escape'&&auto.hidden){
   if(root.classList.contains('writing'))root.classList.remove('writing');
   else if(!root.classList.contains('open')&&findBar.hidden&&Panels.visible())Panels.close();
   return
  }
  if(!e.ctrlKey&&!e.metaKey)return;
   const map={'shift+p':commands,'j':()=>$('showDesk').click(),'b':()=>$(root.classList.contains('open')||(!Reader.active&&!root.classList.contains('collapsed')&&innerWidth>980)?'fold':'unfold').click(),
   'shift+e':()=>Panels.open('files'),'shift+l':()=>Panels.open('canvas'),'shift+m':()=>$('model').click(),',':globalPanel,'/':shortcuts};
  if(room&&!e.target.closest('.editor'))map.f=find;
  const fn=map[(e.shiftKey?'shift+':'')+e.key.toLowerCase()];
  if(fn){e.preventDefault();e.stopImmediatePropagation();fn()}
 },true);
 $('activity').onclick=()=>activity();$('commands').onclick=commands;$('taskMode').onclick=flowMenu;$('engine').onclick=engines;
 $('plan').onclick=()=>setMode('plan');$('review').onclick=()=>setMode('review');
 $('expandInput').onclick=()=>{root.classList.toggle('writing');input.focus()};
 return {codexSetup,get,put,ready,onList,historyRow,leaving,draft,entered,loaded,branch,inherited,insert,setMode,resetEngine,tools,
  beforeSend,params,sent,question,running,partial,stop,replyActions,roomActions,search,jump,activity,commands,
  preferences,shortcuts,typing,rendered,reloadRooms:()=>refresh(),protected:()=>Flow.selected()||Panels.protected()||!findBar.hidden||!auto.hidden||task!=='chat'||root.classList.contains('writing')}
})();

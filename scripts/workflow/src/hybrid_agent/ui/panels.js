'use strict';
const Panels=(()=>{
 const desk=$('desk'),box=$('deskBody'),toggle=$('showDesk'),narrow=matchMedia('(max-width:759px)');
 const tabs={trace:'流程',files:'文件',canvas:'画布',plan:'计划',compare:'对照'};
 const nodeNames={intake_validate:'接收任务',plan_route:'选择模型',context_guard:'检查上下文',execute_crew:'模型执行',
  quality_gate:'质量检查',human_approval:'人工审批',auto_escalate:'自动升档',finalize:'完成任务',fallback_degrade:'结束任务',
  file_save:'写入文件',file_create:'创建文件',file_rollback:'恢复文件',write_permission:'检查权限',cancel:'停止生成'};
 const states={ok:'完成',pass:'审查完成',resumed:'已处理',awaiting_human:'待审批',fallback:'已回退',escalated:'已升档',
  compressed:'已压缩',blocked:'已阻止',saved:'已保存',approved:'已批准',automatic:'自动',created:'已创建',completed:'已完成',
  error:'出错',fail:'未通过',rejected:'已取消',degraded:'未完成',warn:'预警',restored:'已恢复',stopped:'已停止',circuit_breaker:'已达上限'};
 let tab='trace',request=0,folder='',preview='',canvasDoc,canvasTimer,editor,dirty=false,drawn='',first=true;
 const active=kind=>!desk.hidden&&tab===kind;
 const sub=(s)=>el('div','panelSub',s),head=(title,side)=>{const row=el('div','panelHeading');row.append(el('strong','grow',title));if(side)row.append(side);return row};
 const stamp=ms=>new Date(ms).toLocaleTimeString('zh-CN',{hour12:false,hour:'2-digit',minute:'2-digit',second:'2-digit'});
 function layout(){
  root.classList.toggle('withDesk',!desk.hidden);
  $('panelShade').hidden=desk.hidden||!narrow.matches;
  toggle.setAttribute('aria-expanded',String(!desk.hidden));
  $('wideDesk').hidden=narrow.matches;
  if(narrow.matches)root.classList.remove('wideDesk');
  trackScroll();RouteMap.mobile()
 }
 for(const [key,name] of Object.entries(tabs)){
  const b=button(name,null,()=>open(key));b.dataset.view=key;b.setAttribute('role','tab');$('deskTabs').append(b)
 }
 function open(kind=tab,tid=''){
  if(active('canvas')&&!saveDraft())return;
  closeSide();closePopup();if(dialog.open)dialog.close();
  const bottom=feed.scrollHeight-feed.scrollTop-feed.clientHeight<95;
  if(kind==='trace'&&tid&&Team.current()?.id!==tid)Team.select(tid);
  tab=kind;desk.hidden=false;layout();request++;drawn='';
  for(const b of $('deskTabs').children)b.setAttribute('aria-selected',String(b.dataset.view===tab));
  RouteMap.release(box);box.className='view-'+kind;box.replaceChildren();box.scrollTop=0;
  if(kind==='trace')trace();
  if(kind==='compare')compare(tid);
  if(kind==='files')showFolder(folder);
  if(kind==='plan')plan();
  if(kind==='canvas')canvas();
  if(bottom)feed.scrollTop=feed.scrollHeight;
  Studio.put('layout','open')
 }
 function close(){
  if(active('canvas')&&!saveDraft())return;
  const bottom=feed.scrollHeight-feed.scrollTop-feed.clientHeight<95;
  desk.hidden=true;root.classList.remove('wideDesk');request++;layout();Studio.put('layout','closed');
  if(bottom)feed.scrollTop=feed.scrollHeight
 }
 function ready(){
  const layout=Studio.get('layout','auto');
  if(!room&&!narrow.matches&&layout==='open')open('trace');
  else if(layout==='auto'&&!room)first=true
 }
 function syncNotes(key){if(key==='canvas'&&!dirty)canvasDoc=null;if(key==='plan'&&active('plan')&&!box.contains(document.activeElement))plan()}
 function changed(){
  RouteMap.changed();RouteMap.release(box);
  drawn='';
  if(active('trace')){request++;box.replaceChildren();if(!room)trace()}
 }
 function refresh(){
  const doc=canvasDoc||Studio.get('canvas',null);
  if(doc?.pending?.room===room){
   const turn=turns.at(-1);
   if(turn?.canvas&&turn.status!=='running'&&turn.status!=='pending'){
    if(turn.written_sha){doc.sha=turn.written_sha;doc.name=doc.pending.name}
    delete doc.pending;canvasDoc=doc;dirty=true;saveDraft()
   }
  }
  if(active('trace'))trace();
  if(first&&room&&!Reader.active&&!narrow.matches&&Studio.get('layout','auto')!=='closed'&&desk.hidden)open('trace');
  first=false
 }
 function expand(){root.classList.toggle('wideDesk');$('wideDesk').title=root.classList.contains('wideDesk')?'返回分栏':'切换全屏工作区'}
 toggle.onclick=()=>desk.hidden?open():close();
 $('wideDesk').onclick=expand;$('hideDesk').onclick=close;$('panelShade').onclick=close;
 narrow.onchange=()=>{
  // Switch the selected workflow to the inline phone view when the pane docks.
  if(narrow.matches&&active('trace')&&Team.current()?.engine==='flow'&&!box.querySelector('.inReplay')){
   desk.hidden=true;request++;drawn='';RouteMap.release(box)
  }
  layout()
 };
 const split=$('split');
 const resize=x=>{desk.style.setProperty('--panel',Math.max(294,Math.min(innerWidth*.56,x))+'px');trackScroll()};
 split.onpointerdown=e=>{split.setPointerCapture(e.pointerId);root.classList.add('splitting')};
 split.onpointermove=e=>{if(split.hasPointerCapture(e.pointerId))resize(innerWidth-e.clientX)};
 split.onlostpointercapture=()=>root.classList.remove('splitting');
 split.onkeydown=e=>{if(['ArrowLeft','ArrowRight'].includes(e.key))resize(desk.offsetWidth+(e.key==='ArrowLeft'?24:-24))};
 function trace(){
  const t=Team.current(),id=++request;
  if(t?.index_only)return;
  if(!t){
   const empty=el('div','startPanel');empty.append(icon('route'),el('strong','','等待新任务'),sub('下一轮会在这里显示模型选择、执行和审批记录。'),button('查看任务中心','activity',()=>Studio.activity(),'outline'));
   box.replaceChildren(empty);return
  }
  const signature=[room,t.id,t.version,t.status,t.progress,t.stopping,t.saved].join('/');
  if(drawn===signature&&box.childElementCount)return;
  if(!box.childElementCount)box.append(sub('读取运行记录…'));
  if(t.engine==='flow'){
   drawn=signature;
   const pick=el('select','turnSelect');pick.setAttribute('aria-label','选择运行轮次');
   turns.forEach((v,i)=>{const o=el('option','','第 '+(i+1)+' 轮 · '+v.task.slice(0,40));o.value=v.id;pick.append(o)});
   pick.value=t.id;pick.onchange=()=>{Team.select(pick.value);if(Reader.classic)trace()};
   Flow.sidebar(box,t,()=>id===request&&active('trace'),pick).catch(error);return
  }
  RouteMap.release(box);
  api('trace',{tid:t.id}).then(({events})=>{
   if(id!==request||!active('trace'))return;
   drawn=signature;
   const list=el('div','timeline'),wrap=el('div','flow'),pick=el('select','turnSelect');
   pick.setAttribute('aria-label','选择运行轮次');
   turns.forEach((turn,n)=>{const o=el('option','','第 '+(n+1)+' 轮 · '+(turn.task||'').slice(0,42));o.value=turn.id;pick.append(o)});
   pick.value=t.id;pick.onchange=()=>{Team.select(pick.value);if(Reader.classic)trace()};
   const status=el('span','stage '+t.status,t.stopping?'停止中':label(t));
   const row=el('div','flowTop');row.append(pick,status);wrap.append(row);
   const modelLabel=t.canvas?'本地文件编辑':t.engine==='codex'?'Codex CLI':t.progress||[t.tier,t.model||'正在分配模型'].filter(Boolean).join(' · ');
   const identity=el('div','flowModel');
   identity.append(el('strong','',modelLabel),sub([t.source==='mcp'?'MCP':t.source==='web'?'网页':t.source==='api'?'API':'',
    t.canvas?'本地画布':t.mode==='mock'?'模拟模式':t.engine==='stream'?'流式直答':t.engine==='codex'?t.effort+(t.web?' · 联网':''):'标准工作流',
    t.created?stamp(t.created*1000):''].filter(Boolean).join(' · ')));
   identity.append(button('流程图','branch',()=>Flow.open(t),'openGraph'));wrap.append(identity);
   const stage=(name,meta,time,state='')=>{
    const line=el('div','step '+state),dot=el('span','node');
    if(state==='wait'||state==='now')dot.append(icon('clock'));
    else if(state==='bad')dot.append(icon('close'));else dot.append(icon('check'));
    const desc=el('div','grow');desc.append(el('div','stepName',name),sub(meta));
    line.append(dot,desc,el('time','',time));list.append(line)
   };
   for(const e of events){
    if(t.followup&&e.status==='awaiting_human')continue;
    const wait=e.status==='awaiting_human'&&e===events.at(-1)&&t.status==='pending';
    const err=['error','fail','degraded','blocked','circuit_breaker'].includes(e.status);
    const parts=[states[e.status]||e.status];
    if(['plan_route','auto_escalate','execute_crew'].includes(e.node))parts.push([e.tier,e.model].filter(Boolean).join(' / '));
    if(e.latency_ms)parts.push(e.latency_ms>999?(e.latency_ms/1000).toFixed(1)+' s':e.latency_ms+' ms');
    if(e.node==='context_guard'&&t.history_count!=null)parts.push('引用 '+t.history_count+' 轮');
    if(t.canvas&&e.node==='plan_route')continue;
    if(t.canvas&&e.node==='execute_crew')parts.splice(1);
    stage(t.canvas&&e.node==='execute_crew'?'生成修改预览':nodeNames[e.node]||e.node,parts.filter(Boolean).join(' · '),stamp(e.timestamp),wait?'wait':err?'bad':'')
   }
   if(t.status==='running')stage(t.stopping?'正在停止':t.progress?'正在执行':'正在排队',t.progress||'等待执行','', 'now');
   if(!list.children.length)list.append(sub('本轮没有可读取的运行记录'));
   wrap.append(list);
   if(t.diff)wrap.append(button('审阅文件差异','diff',()=>review(t),'linkRow'));
  if(t.status==='pending'&&t.edit&&!t.diff)wrap.append(button('前往审批','check',()=>{focusChat();Studio.jump(t.id,true)},'linkRow'));
   if(t.status==='running'&&t.stoppable)wrap.append(button('停止生成','stop',()=>Studio.stop(t),'linkRow'));
   const stats=el('div','flowStats');
   stats.append(head('本轮用量',button('统计','chart',showStats)));
   const total=t.incoming+t.outgoing;
   const pair=el('div','statNumbers');pair.append(el('strong','',fmt(total)+' tokens'),el('span','',t.engine==='codex'?'使用账户额度':(t.mode==='mock'?'模拟 ':'估算 ')+'$'+Number(t.cost).toFixed(6)));
   stats.append(pair,meter(t.incoming,total,'输入占比'),sub('输入 '+fmt(t.incoming)+'　输出 '+fmt(t.outgoing)));
   if(t.guard)stats.append(sub(t.guard));if(!t.canvas)wrap.append(stats);
   const old=box.scrollTop;box.replaceChildren(wrap);box.scrollTop=old
  }).catch(e=>{if(id===request){drawn='';box.replaceChildren(sub(e.message))}})
 }
 function focusChat(){if(narrow.matches)close();root.classList.remove('wideDesk');closeSide()}
 function review(t){
  modal('审阅差异 · '+t.edit);dialog.className='wide reviewDialog';
  body.append(Rich.diff(t.diff),button('返回对话处理审批','check',()=>{dialog.close();focusChat();Studio.jump(t.id,true)},'primary'))
 }

 function fileRow(item){
  const row=el('div','treeRow'),pick=button('',item.folder?'folder':'doc',()=>item.folder?showFolder(item.path):showFile(item.path),'grow');
  pick.append(el('span','',item.name));pick.title=item.path;row.append(pick);
  if(!item.folder){
   const b=button('','plus',()=>reference(item.path));b.title='引用 '+item.path;b.setAttribute('aria-label',b.title);row.append(b)
  }
  return row
 }
 function reference(path){
  if(files.some(f=>f.ref===path))return toast('文件已经添加');
  focusChat();attach([{name:path,ref:path,size:0}])
 }
 async function showFolder(path){
  folder=path;preview='';const id=++request;
  const top=head(path||activeProject().name,button('管理','folder',()=>showFiles(path)));
  const list=el('div','tree'),search=el('input','fileFind');
  search.placeholder='查找项目文件';search.setAttribute('aria-label',search.placeholder);
  const tools=el('div','miniTools');
  if(path)tools.append(button('上一级','up',()=>showFolder(path.split('/').slice(0,-1).join('/'))));
  if(!readOnly)tools.append(button('新建','plus',()=>createFile(path)));
  tools.append(button('操作记录','clock',localLog),button('变更','diff',changes));
  box.replaceChildren(top,search,tools,list);list.append(sub('正在读取…'));
  let entries=[],delay,seq=0;
  function show(items,limited=false){
   list.replaceChildren(...items.map(fileRow));
   if(limited)list.append(sub('结果过多，请缩小搜索范围。'));
   if(!items.length)list.append(sub('没有匹配的文件。链接和敏感文件会隐藏。'))
  }
  search.oninput=()=>{
   clearTimeout(delay);const q=search.value.trim(),version=++seq;
   if(!q){show(entries);return}
   delay=setTimeout(async()=>{try{
    const result=await api('file_index',{q});
    if(version===seq&&id===request)show(result.paths.map(path=>({name:path,path})),result.limited)
   }catch(e){list.replaceChildren(sub(e.message))}},230)
  };
  try{
   const data=await api('files',{folder:path});
   if(id!==request)return;entries=data.entries;if(!search.value)show(entries)
  }catch(e){if(id===request)list.replaceChildren(sub(e.message),button('返回根目录','folder',()=>showFolder('')))}
 }
 const isText=name=>!/\.(pdf|docx|xlsx|pptx|jpe?g|png|webp)$/i.test(name);
 async function showFile(name){
  const id=++request;preview=name;
  const tools=el('div','miniTools');tools.append(button('返回','folder',()=>showFolder(folder)),button('引用','plus',()=>reference(name)));
  const out=el('div','fileView');out.append(sub('正在预览…'));box.replaceChildren(tools,head(name),out);
  try{
   const data=isText(name)?await api('source_text',{name}):await api('inspect',{},[{ref:name}]);
   if(id!==request)return;
   tools.append(button('复制','copy',()=>Rich.copy(data.text)));
   if(data.sha){
    tools.append(button('画布','canvas',()=>importText(data.text,name,data.sha)));
    if(!readOnly)tools.append(button('AI 编辑','pen',()=>{focusChat();changeTarget(name,false)}))
   }else tools.append(button('工具','sliders',()=>fileTools(name)));
   out.replaceChildren();
   if(/\.md$/i.test(name))Rich.format(out,data.text);
   else{
    const pre=el('pre','source');pre.append(Rich.highlight(data.text));out.append(pre)
   }
  }catch(e){if(id===request)out.replaceChildren(sub(e.message))}
 }
 async function changes(){
  const id=++request,wrap=el('div','changeList');
  box.replaceChildren(head('当前对话的改动',button('文件','folder',()=>showFolder(folder))),wrap);
  const records=Reader.active?(await api('detail')).turns:turns;
  if(id!==request)return;
  const edits=records.filter(t=>t.edit);
  for(const t of [...edits].reverse()){
   const item=el('div','editItem');
   item.append(head(t.edit),sub(label(t)+' · '+(t.saved||'等待确认')));
   if(t.diff)item.append(Rich.diff(t.diff));
   item.append(button('前往记录','link',()=>{focusChat();Studio.jump(t.id,true)}));
   wrap.append(item)
  }
  if(!edits.length)wrap.append(sub('此对话暂无文件改动'));
  const git=el('div','git');git.append(head('Git 工作区'),sub('读取当前分区…'));wrap.append(git);
  try{
   const status=await api('git_list');if(id!==request)return;
   git.replaceChildren(head('Git 工作区'),sub(status.message||('与 HEAD 对比 · '+status.items.length+' 处变更')));
   for(const f of status.items){
    const row=button(f.name,'diff',async()=>{
     try{
      const {diff}=await api('git_diff',{name:f.name});
      modal(f.name);dialog.className='wide reviewDialog';body.append(Rich.diff(diff),button('引用差异','quote',()=>{dialog.close();focusChat();Studio.insert('请审查以下变更。\n\n'+diff)}))
     }catch(e){error(e)}
    },'linkRow');row.append(el('small','',f.kind));git.append(row)
   }
  }catch(e){git.replaceChildren(sub(e.message))}
 }
 function saveDraft(){
  if(!dirty)return true;
  clearTimeout(canvasTimer);
  if(!Studio.put('canvas',canvasDoc)){toast('本地空间不足，请先下载画布内容');return false}
  dirty=false;return true
 }
 function importText(text,name='回复.md',sha=''){
  const apply=()=>{
   canvasDoc={text,name,sha,versions:[]};dirty=true;
   saveDraft();open('canvas')
  };
  const old=canvasDoc||Studio.get('canvas',null);
  if(old?.text&&old.text!==text){
   ask('替换当前画布','这会替换本分区的画布及其历史版本。项目文件不会改动。','替换画布',apply);
   body.append(button('下载当前画布','save',()=>Rich.download(old.name,old.text)))
  }else apply()
 }
 function canvas(){
  if(!canvasDoc)canvasDoc=Studio.get('canvas',null)||{text:'',name:'草稿.md',sha:'',versions:[]};
  const doc=canvasDoc;
  const tools=el('div','miniTools'),view=el('div','canvasPreview'),foot=el('div','canvasFoot'),info=el('small');
  editor=el('textarea','editor');editor.value=doc.text;editor.spellcheck=false;
  editor.placeholder='在这里写作、粘贴代码，或从回复和项目文件打开内容。';editor.setAttribute('aria-label','画布编辑器');
  const status=()=>info.textContent=(dirty?'暂未保存':'本机草稿')+' · '+fmt(doc.text.length)+' 字';
  editor.oninput=()=>{doc.text=editor.value;dirty=true;status();clearTimeout(canvasTimer);canvasTimer=setTimeout(()=>{saveDraft();status()},300)};
  function snapshot(){
   if(!doc.text)return;
   if(doc.versions.at(-1)?.text!==doc.text)doc.versions=[...doc.versions.slice(-7),{text:doc.text,time:Date.now()}];
   dirty=true;saveDraft();status()
  }
  const previewButton=button('预览','doc',()=>{
   view.hidden=!view.hidden;editor.hidden=!view.hidden;view.replaceChildren();
   if(editor.hidden){
    if(/\.html$/i.test(doc.name))Hub.preview(view,doc.text);else if(/\.(md|txt)$/i.test(doc.name))Rich.format(view,doc.text);
    else view.append(Rich.block(doc.text,doc.name.split('.').at(-1)))
   }
   previewButton.replaceChildren(icon(editor.hidden?'pen':'doc'),editor.hidden?'编辑':'预览')
  });
  view.hidden=true;
  tools.append(previewButton,button('版本','clock',()=>{
   modal('画布版本');body.append(el('p','','保留最近 8 个手动保存的版本，保存在本机项目数据库。'));
   option('保存当前版本',fmt(doc.text.length)+' 字','save',()=>{snapshot();dialog.close()}).disabled=!doc.text;
   for(const v of [...doc.versions].reverse())option(new Date(v.time).toLocaleString(),v.text.slice(0,55),'retry',()=>{
    ask('恢复画布版本','当前内容会先存为一个版本。','恢复',()=>{snapshot();doc.text=v.text;dirty=true;saveDraft();canvas()})
   })
  }),button('下载','save',()=>Rich.download(doc.name,doc.text)),button('引用','quote',()=>{
   const selected=doc.text.slice(editor.selectionStart,editor.selectionEnd);
   if(selected){focusChat();Studio.insert(selected);return}
   if(!doc.text)return;
   const file=new File([doc.text],doc.name.split('/').pop(),{type:'text/plain'});
   focusChat();attach([file])
  }));
  const title=head(doc.name,button('新画布','plus',()=>importText('','草稿.md')));
  const save=button('审阅并保存','diff',()=>{
   if(!doc.text.trim())return toast('请先填写画布内容');
   if($('input').value||files.length||edit||submitting)return toast('请先保留输入框中的内容或附件');
   modal('保存到当前项目');
   body.append(el('p','','将单独新建一条本地审批记录。先看差异，确认后才会写入磁盘，不调用模型。'));
   const name=field(body,doc.sha?'原文件路径':'新文件路径',doc.name,'text','例如 文档/草稿.md');
   name.readOnly=!!doc.sha;
   body.append(button('生成差异','diff',async e=>{
    const b=e.currentTarget;b.disabled=true;
    try{
     const data=await api('send',{room:'',mode:'mock',edit:name.value,create:doc.sha?'0':'1',
       text:doc.text,canvas:'1',sha:doc.sha,revision:activeAPI()?.revision||''});
     doc.pending={room:data.room,name:name.value};dirty=true;saveDraft();
     dialog.close();openRoom(data.room);open('trace');await Studio.reloadRooms()
    }catch(err){failure(err);b.disabled=false}
   },'primary'))
  },'primary');
  save.disabled=readOnly;save.title=readOnly?'只读模式无法保存':'保存前核对差异';
  foot.append(info,save);box.replaceChildren(title,tools,editor,view,foot);status()
 }

 function compare(id=''){
  const sel=el('select','turnSelect'),options=el('div','comparePick'),list=el('div','sideReader');
  sel.setAttribute('aria-label','选择对照对话');
  const first=el('option','','选择要对照的对话');first.value='';sel.append(first);
  for(const r of rooms.filter(r=>!r.archived||r.id===id)){
   const o=el('option','',r.name);o.value=r.id;sel.append(o)
  }
  sel.value=id;options.append(sel,button('','retry',()=>sel.onchange()));
  options.lastChild.setAttribute('aria-label','刷新对照内容');
  box.replaceChildren(options,list);
  sel.onchange=async()=>{
   const version=++request,other=sel.value;
   if(!other){
    list.replaceChildren(sub('选择一个对话固定在右侧。左边可以继续提问、切换对话或查看另一份回答。'));
    for(const r of rooms.filter(r=>!r.archived).slice(0,14)){
     list.append(button(r.name,'chat',()=>{sel.value=r.id;sel.onchange()},'compareRow'))
    }
    return
   }
   list.replaceChildren(sub('读取对话…'));
   try{
    const data=await api('detail',{room:other});if(version!==request)return;
    list.replaceChildren();
    for(const t of [...(data.branch?.items||[]),...data.turns]){
     const row=el('div','compareTurn'),reply=el('div','compareReply'),text=t.diff||t.reply||'';
     row.append(el('div','compareQ',t.task),sub([t.tier,t.model,label(t)].filter(Boolean).join(' · ')));
     if(t.diff)reply.append(Rich.diff(text));else Rich.format(reply,text||'等待回复');
     const actions=el('div','miniTools');
     if(text)actions.append(button('引用','quote',()=>Studio.insert(text.split('\n').map(line=>'> '+line).join('\n')+'\n\n')),
       button('复制','copy',()=>Rich.copy(text)));
     row.append(reply,actions);list.append(row)
    }
    if(!list.children.length)list.append(sub('这条对话暂时没有回复。'))
   }catch(e){if(version===request)list.replaceChildren(sub(e.message))}
  };
  sel.onchange()
 }
 function addPlan(text){
  const rows=text.split('\n').filter(s=>/^\s*(?:[-*]|\d+[.)、])\s+/.test(s)).slice(0,60);
  const tasks=rows.length?rows:[text.slice(0,300)];
  const old=Studio.get('plan',[]);
  if(Studio.put('plan',old.concat(tasks.map(s=>({text:s.replace(/^\s*(?:[-*]|\d+[.)、])\s+(?:\[[ xX]\]\s*)?/,'').slice(0,500),done:/^\s*[-*] \[[xX]\]/.test(s)})))))open('plan')
 }
 function plan(){
  const items=Studio.get('plan',[]),list=el('div','checkList'),done=items.filter(x=>x.done).length;
  const form=el('form','taskInput'),input=el('input');input.placeholder='添加计划步骤';input.maxLength=500;input.setAttribute('aria-label',input.placeholder);
  const add=button('添加','plus',null);add.type='submit';form.append(input,add);
  form.onsubmit=e=>{e.preventDefault();if(input.value.trim()){items.push({text:input.value.trim(),done:false});save();box.querySelector('input')?.focus()}};
  const save=()=>{if(Studio.put('plan',items))plan()};
  box.replaceChildren(head('项目计划',sub(done+' / '+items.length)),meter(done,items.length,'计划进度'),form,list);
  for(const [n,x] of items.entries()){
   const row=el('div','stepTask'),label=el('label'),cb=el('input');cb.type='checkbox';cb.checked=x.done;cb.onchange=()=>{x.done=cb.checked;save()};
   label.append(cb,el('span','',x.text));row.append(label);
   for(const [key,title,action] of [['pen','编辑步骤',()=>ask('编辑步骤','修改当前计划','保存',v=>{x.text=v.trim();save()},x.text)],
    ['up','上移',()=>{if(n){items.splice(n,1);items.splice(n-1,0,x);save()}}],
    ['close','移除步骤',()=>{items.splice(n,1);save()}]]){
     const b=button('',key,action);b.title=title;b.setAttribute('aria-label',title);if(!n&&key==='up')b.disabled=true;row.append(b)
   }
   list.append(row)
  }
  if(!items.length)list.append(sub('手动添加步骤，或在回复菜单中选择「提取到计划」。'));
  const actions=el('div','miniTools');
  const md=items.map(x=>'- ['+(x.done?'x':' ')+'] '+x.text).join('\n');
  if(items.length)actions.append(button('引用计划','quote',()=>{focusChat();Studio.insert(md)}),button('下载','save',()=>Rich.download('项目计划.md',md)));
  actions.append(button('制定计划','list',()=>{focusChat();Studio.setMode('plan')}));
  box.append(actions,sub('计划保存在当前分区的本机数据库。只有引用并发送后，模型才会收到内容。'))
 }
 window.addEventListener('pagehide',saveDraft);
 window.addEventListener('beforeunload',e=>{if(!saveDraft()){e.preventDefault();e.returnValue=true}});
 return {syncNotes,open,close,changed,ready,refresh,active,importText,addPlan,focusChat,review,changes,
  visible:()=>!desk.hidden,protected:()=>active('canvas')||active('plan')||active('files')||active('compare')||dirty}
})();

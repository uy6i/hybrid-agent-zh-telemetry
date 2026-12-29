'use strict';
const Hub=(()=>{
 const kinds=['canvas','plan','memory','instructions','templates'];
 const versions={},cache={},queued={},conflicts=new Set(),writing=new Set();
 let started=false;
 const has=k=>started&&kinds.includes(k);
 const local=k=>'hybrid.studio.1.'+project+'.'+k;
 const pending=k=>local(k)+'.pending';
 const get=(k,fallback)=>structuredClone(cache[k]??fallback);
 const info=s=>el('p','',s);
 async function init(){
  const data=await api('journal');
  for(const kind of kinds){
   const db=data.items[kind];let localValue=null,last=null;
   try{localValue=JSON.parse(localStorage.getItem(local(kind)));last=JSON.parse(sessionStorage.getItem(pending(kind)))}catch{}
   versions[kind]=db?.version||0;cache[kind]=db?.value??localValue;
   if(last&&JSON.stringify(db?.value)!==JSON.stringify(last.value)){
    cache[kind]=last.value;
    if(last.version!==(db?.version||0))conflicts.add(kind);
    else queued[kind]=last.value
   }else if(!db&&localValue!=null)queued[kind]=localValue;
   else if(db&&localValue!=null&&JSON.stringify(localValue)!==JSON.stringify(db.value)&&!localStorage.getItem(local(kind)+'.copied')){
    Studio.put('import.'+kind,localValue)
   }
  }
  started=true;
  for(const k of kinds)if(k in queued)await flush(k);
  indicate()
 }
 function indicate(){
  const b=$('toolHub');b.classList.toggle('hasConflict',!!conflicts.size);
  $('syncProblem').hidden=!conflicts.size
 }
 async function flush(k){
  if(writing.has(k)||conflicts.has(k))return;
  writing.add(k);
  try{
   while(k in queued){
    const value=queued[k];delete queued[k];
    const out=await api('journal_write',{kind:k,version:versions[k],value:JSON.stringify(value)});
    versions[k]=out.version;
    try{
     localStorage.setItem(local(k)+'.copied','1');
     if(!(k in queued))sessionStorage.removeItem(pending(k));
     else sessionStorage.setItem(pending(k),JSON.stringify({version:out.version,value:queued[k]}))
    }catch{}
   }
  }catch(e){conflicts.add(k);indicate();toast(e.message)}
  finally{writing.delete(k)}
 }
 function put(k,value){
  cache[k]=structuredClone(value);queued[k]=cache[k];
  try{sessionStorage.setItem(pending(k),JSON.stringify({version:versions[k],value}))}catch{}
  flush(k);return true
 }
 async function remote(k){
  if(!has(k)||writing.has(k)||conflicts.has(k))return;
  try{
   const data=(await api('journal')).items[k];
   if(!data||writing.has(k)||data.version<=versions[k])return;
   if(k==='canvas'&&Panels.active('canvas')||k==='plan'&&Panels.active('plan')||dialog.open&&['memory','templates','instructions'].includes(k)){
    conflicts.add(k);indicate();return
   }
   cache[k]=data.value;versions[k]=data.version;Panels.syncNotes(k);updateTools()
  }catch(e){error(e)}
 }
 async function resolve(){
  modal('处理未同步的副本');
  try{
   const db=(await api('journal')).items;const k=[...conflicts][0];
   if(!k){dialog.close();return}
   body.append(info('另一窗口保存了新版本，或本机写入未完成。请先下载需要保留的内容。'));
   for(const [title,value] of [['本页副本',cache[k]],['数据库版本',db[k]?.value]]){
    if(value==null)continue;
    option('下载'+title,k,'save',()=>Rich.download(title+'-'+k+'.json',JSON.stringify(value,null,2)))
   }
   function finish(useLocal){
    const current=cache[k];
    if(db[k]?.value!=null)Studio.put('backup.'+k+'.'+Date.now(),useLocal?db[k].value:current);
    conflicts.delete(k);versions[k]=db[k]?.version||0;delete queued[k];
    if(useLocal)put(k,current);
    else{cache[k]=db[k]?.value;sessionStorage.removeItem(pending(k))}
    dialog.close();Panels.syncNotes(k);if(Panels.active(k))Panels.open(k);indicate();updateTools()
   }
   option('用本页内容重新保存','将替换数据库版本','retry',()=>finish(true));
   option('载入数据库版本','关闭本页的未保存副本','doc',()=>finish(false))
  }catch(e){failure(e)}
 }
 $('syncProblem').onclick=resolve;
 const feature=(name,desc,key,fn)=>option(name,desc,key,fn);
 function menu(){
  closeSide();modal('协作与工具');dialog.className='wide hubDialog';
  if(conflicts.size)feature('未同步的副本','点击选择需要保留的版本','retry',resolve);
  feature('自动工作流','只填目标，自动分工、逐级审查和汇总','route',()=>{dialog.close();Flow.enableAuto(true)});
  feature('任务分工','并行研究、依赖关系和逐级审查','branch',Flow.configure);
  feature('协作记录','查看执行进度、返修记录和等待接手的任务','activity',runs);
  feature('定时与连续研究','安排运行时间与轮次，查看计划状态','clock',schedules);
  feature('项目记忆','保存已确认的决策、目标、资料和经验','bookmark',memory);
  feature('浏览器与预览','打开网页、预览本地 HTML 或截取窗口','panel',browserTools);
  feature('受控终端','浏览项目、检查语法、读取 Git 记录','code',terminal);
  feature('工具与技能','管理此分区的 MCP 服务和本地技能','plug',plugins);
  feature('Codex 连接','选择当前对话是否使用持续会话','sliders',()=>{dialog.close();Studio.codexSetup()});
  feature('项目变更','对比项目文件与本地 Git 提交','diff',()=>{dialog.close();Panels.open('files');Panels.changes()});
  if(kinds.some(k=>Studio.get('import.'+k,null)))feature('旧版副本','下载本浏览器保留的旧内容','save',()=>{
   modal('旧版副本');for(const kind of kinds){const val=Studio.get('import.'+kind,null);if(val)option(kind,'下载 JSON','save',()=>Rich.download(kind+'.json',JSON.stringify(val)))}
  })
 }
 $('toolHub').onclick=menu;
 async function runs(){
  modal('协作记录');dialog.className='wide';
  try{
   const {runs}=await api('flow_list');
   if(!runs.length)body.append(info('暂无协作记录。打开输入框下方的逐级审查，或选择任务分工。'));
   for(const r of runs){
    const t=rooms.find(x=>x.id===r.room);
    option(r.goal.slice(0,110),(t?label(t):r.state)+' · '+new Date(r.updated*1000).toLocaleString(),'branch',()=>{
     dialog.close();
     if(room!==r.room){Team.focus(r.room,r.id,false);openRoom(r.room)}
     else if(Team.current()?.id!==r.id)Team.select(r.id);
     else Flow.open(Team.current())
    })
   }
  }catch(e){failure(e)}
 }
 function memory(){
  modal('项目记忆');dialog.className='wide';
  const all=get('memory',[]);body.append(info('当前项目保存在本机的内容。Codex 可通过 MCP 读取。点击引用后才会放进输入框。'));
  option('记录一条记忆','已确认决策、证据、长期目标或经验','plus',()=>remember(''));
  const q=el('input');q.placeholder='搜索此项目的记忆';const list=el('div');body.append(q,list);
  q.oninput=()=>{
   list.replaceChildren();
   all.forEach((e,i)=>{
    if(!(e.text+e.category).toLowerCase().includes(q.value.toLowerCase()))return;
    const b=el('div','memoryItem'),actions=el('div','miniTools');
    actions.append(button('引用','quote',()=>Studio.insert(e.text)),button('编辑','pen',()=>remember(e.text,i)),
     button('移除','close',()=>ask('移除项目记忆','仅移除这条记录，原对话保留。','确认移除',()=>{all.splice(i,1);put('memory',all);memory()})));
    if(e.room)actions.append(button('原对话','link',()=>{dialog.close();openRoom(e.room)}));
    b.append(el('small','',e.category+' · '+new Date(e.time).toLocaleString()),el('div','',e.text),actions);list.append(b)
   })
  };q.oninput()
 }
 function remember(text,index=-1){
  const all=get('memory',[]),old=all[index];modal('保存项目记忆');dialog.className='wide config';
  const category=selectField(body,'类别',['决策','目标','经验','资料'].map(x=>[x,x]),old?.category||'决策');
  const input=el('textarea');input.value=text;
  body.append(input,button('保存到当前项目','save',()=>{
   if(!input.value.trim())return;
   const value={category:category.value,text:input.value.trim(),time:Date.now(),room:old?.room??room};
   if(index<0)all.unshift(value);else all[index]=value;
   put('memory',all);memory()
  },'primary'))
 }
 async function schedules(){
  modal('定时与连续研究');dialog.className='wide';
  body.append(info('由本机服务执行，关掉网页仍可运行。服务停止时任务保留，重启后补做最近到期的一轮。'));
  option('创建定时任务','仅使用你在这里填写的材料','plus',newSchedule);
  const list=el('div');body.append(list);
  try{
   const {items}=await api('schedule_list');
   for(const x of items){
    const row=el('div','memoryItem'),actions=el('div','miniTools');
    row.append(el('b','',x.text.slice(0,90)),el('small','',({ready:'已排期',dispatching:'提交中',blocked:'已阻塞',paused:'暂停',done:'已全部提交',cancelled:'已取消'})[x.state]+' · '+(x.mode==='hybrid'?'真实':'模拟')+' · '+x.model+' · 剩余 '+x.remaining+' 轮'),
     el('small','',x.reason||(x.state==='ready'?new Date(x.due*1000).toLocaleString():'')));
    if(!['cancelled','done','dispatching'].includes(x.state)){
     for(const [title,action] of [[x.state==='ready'?'暂停':'恢复',x.state==='ready'?'pause':'resume'],['取消计划','cancel']]){
      actions.append(button(title,null,async()=>{
       const real=x.mode==='hybrid'&&action==='resume';
       if((real||action==='cancel')&&!confirm(real?'恢复后可能立即发起真实调用并产生费用。确认恢复？':'取消尚未提交的轮次？'))return;
       try{await api('schedule_control',{id:x.id,action,confirm_cost:real?'确认真实调用':''});schedules()}catch(e){failure(e)}
      }))
     }
    }
    if(x.room)actions.append(button('最近一轮','link',()=>openRoom(x.room)));row.append(actions);list.append(row)
   }
  }catch(e){failure(e)}
 }
 function newSchedule(){
  modal('创建定时任务');dialog.className='config';
  const which=mode,revision=activeAPI()?.revision||'',options=(models[which]||[]).filter(x=>x.available);
  const key=selectField(body,'执行模型',options.map(x=>[x.key,x.tier+' · '+x.key]),model||options[0]?.key);
  const task=el('textarea');task.placeholder='每轮要研究的问题';body.append(task);
  const d=new Date(Date.now()+300000);
  const due=field(body,'本地首次运行时间',new Date(d-d.getTimezoneOffset()*60000).toISOString().slice(0,16),'datetime-local');
  const every=selectField(body,'间隔',[[0,'仅一次'],[3600,'每小时'],[86400,'每天'],[604800,'每周']],0);
  const rounds=field(body,'总轮次','1','number');rounds.min=1;
  const chain=selectField(body,'上轮成果',[['0','各轮独立'],['1','接续上一轮，未验收时暂停']],0);
  const review=selectField(body,'审查',[['0','标准流程'],['1','逐级审查'],['2','自动工作流']],0);
  body.append(info(which==='hybrid'?'当前是真实模式。计划授权覆盖指定轮次及所选审查流程，可能持续产生费用。':'当前为模拟模式。'),
   button('保存计划','clock',async e=>{
    const b=e.currentTarget;
    if(which==='hybrid'&&!confirm('确认将上述问题交给 '+key.value+' 执行 '+rounds.value+' 轮'+(review.value==='2'?'，包含自动规划、执行、审查和汇总':review.value==='1'?'，包含上一级审查和必要的返修':'')+'，允许外发并承担相应费用？'))return;
    b.disabled=true;
    try{await api('schedule_create',{model:key.value,mode:which,text:task.value,due:new Date(due.value).getTime()/1000,revision,
     interval:every.value,rounds:rounds.value,chain:chain.value,auto_plan:review.value==='2'?'1':'0',collaboration:review.value==='0'?'0':'1',confirm_cost:which==='hybrid'?'确认真实调用':''});schedules()}
    catch(err){failure(err);b.disabled=false}
   },'primary'))
 }

 function terminal(){
  modal('受控终端');dialog.className='wide';
  const log=el('pre','consoleLog','只读命令\npwd   ls [目录]   cat 文件   check 文件\ngit log   git status   git diff 文件\n');
  const form=el('form','flexRow'),cmd=el('input'),run=button('运行',null,null,'primary');
  cmd.placeholder='例如 ls';cmd.autocomplete='off';cmd.spellcheck=false;cmd.setAttribute('aria-label','终端命令');
  run.type='submit';form.append(cmd,run);body.append(info('仅在当前项目内读取信息或检查语法，不能执行任意脚本。'),log,form);
  const history=[];let cursor=0;
  cmd.onkeydown=e=>{if(e.key==='ArrowUp'||e.key==='ArrowDown'){e.preventDefault();cursor=Math.max(0,Math.min(history.length,cursor+(e.key==='ArrowUp'?-1:1)));cmd.value=history[cursor]||''}};
  form.onsubmit=async e=>{
   e.preventDefault();const s=cmd.value.trim();if(!s||run.disabled)return;
   history.push(s);cursor=history.length;run.disabled=true;cmd.value='';log.append('\n› '+s+'\n');
   try{log.append((await api('console',{cmd:s})).text+'\n')}catch(e){log.append(e.message+'\n')}
   finally{run.disabled=false;log.scrollTop=log.scrollHeight;cmd.focus()}
  };cmd.focus()
 }
 async function plugins(){
  modal('工具与技能');dialog.className='wide';
  body.append(info('工具按分区启用。技能只读取说明，MCP 仅开放在本机登记的只读工具。'));
  const list=el('div');body.append(list);
  try{
   const {items}=await api('tool_catalog');
   for(const item of items){
    const row=el('div','toolEntry'),info=el('div','grow',item.name);
    info.append(el('small','',item.kind==='skill'?'本机技能':'MCP 服务'));
    const open=button(item.kind==='skill'?'查看':'测试与工具',null,async()=>{
     if(item.kind==='skill'){
      try{const data=await api('tool_read',{id:item.id});modal(item.name);dialog.className='wide';body.append(el('pre','',data.text),button('引用说明','quote',()=>Studio.insert(data.text)))}catch(e){failure(e)}
     }else if(confirm('仅在信任此本机登记的服务时继续。启动 '+item.name+' 并读取工具列表？')){
      try{
       open.disabled=true;
       const {tools}=await api('tool_discover',{id:item.id,confirm:'1'});
       modal(item.name+' · '+tools.length+' 个工具');dialog.className='wide';
       for(const t of tools)option(t.name,(t.allowed?'可调用 · ':'仅展示 · ')+t.help,'plug',()=>useTool(item,t)).disabled=!t.allowed
      }catch(e){failure(e)}finally{open.disabled=false}
     }
    });open.disabled=!item.enabled;
    row.append(info,open,button(item.enabled?'停用':'启用',null,async()=>{
     try{await api('tool_toggle',{id:item.id,enabled:item.enabled?'0':'1'});plugins()}catch(e){failure(e)}
    },item.enabled?'':'outline'));list.append(row)
   }
   list.append(el('small','','新增本地 stdio 服务需要在应用目录的 hybrid-tools.toml 登记。'))
  }catch(e){failure(e)}
 }
 function useTool(item,t){
  modal(t.name);dialog.className='wide';
  const area=el('textarea'),result=el('pre');area.value='{}';
  body.append(info(t.help),el('pre','',JSON.stringify(t.schema,null,2)),area,
   button('确认调用','plug',async e=>{
    const b=e.currentTarget;b.disabled=true;
    try{JSON.parse(area.value);result.textContent=(await api('tool_call',{id:item.id,tool:t.name,params:area.value,confirm:'1'})).text}
    catch(err){failure(err)}finally{b.disabled=false}
   },'primary'),result,button('引用结果','quote',()=>Studio.insert(result.textContent)))
 }
 function browserTools(){
  modal('浏览器与预览');dialog.className='wide config';
  const addr=field(body,'网页地址','','url','https://');
  body.append(button('在新标签页打开','link',()=>{
   let u;try{u=new URL(addr.value)}catch{}
   if(!u||!['http:','https:'].includes(u.protocol)||u.username||u.password)return notice('请输入不含凭据的 HTTP 或 HTTPS 地址','error');
   window.open(u.href,'_blank','noopener,noreferrer')
  },'outline'));
  option('截取窗口','自行选择要附加的画面，不会自动发送给模型','copy',()=>{dialog.close();captureImage()});
  option('打开本地 HTML','在文件面板选择 HTML，进入画布后点预览','doc',()=>{dialog.close();Panels.open('files')});
  const links=[...new Set([...document.querySelectorAll('#messages a[href]')].map(x=>x.href))];
  for(const link of links)option(new URL(link).host,link,'link',()=>window.open(link,'_blank','noopener,noreferrer'))
 }
 function preview(container,text){
  const frame=el('iframe','htmlView');frame.setAttribute('sandbox','');frame.referrerPolicy='no-referrer';
  frame.title='静态 HTML 预览';
  // DOMParser could issue subresource requests. Parse into an inert template first.
  const tpl=el('template');tpl.innerHTML=text;
  const remove='script,iframe,object,embed,base,link,form,meta,style,svg,math,audio,video,source,img,picture,canvas,template';
  tpl.content.querySelectorAll(remove).forEach(x=>x.remove());
  for(const x of tpl.content.querySelectorAll('*'))for(const a of Array.from(x.attributes))
   if(!['lang','dir','colspan','rowspan','title'].includes(a.name))x.removeAttribute(a.name);
  frame.srcdoc='<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; base-uri \'none\'; form-action \'none\'">'+tpl.innerHTML;
  container.append(el('small','','静态阅读模式 · 脚本、样式、表单和网络资源已禁用'),frame)
 }
 window.addEventListener('beforeunload',e=>{if(conflicts.size||writing.size){e.preventDefault();e.returnValue=true}});
 return {has,get,put,remote,init,menu,remember,memory,plugins,terminal,preview,schedules}
})();

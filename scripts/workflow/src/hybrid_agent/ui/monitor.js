'use strict';
// Only observable workflow events or explicit local reports can create a row.
const Team=(()=>{
 const queryParams=new URLSearchParams(location.search);
 let targetRoom=decodeURIComponent(location.hash.slice(1));
 let targetId=queryParams.get('tid')||queryParams.get('turn')||'',direct=queryParams.get('view')==='team';
 let automatic=queryParams.get('follow')==='1';
 const focusId=id=>targetRoom===id?targetId:'';
 const current=()=>turns.find(t=>t.id===focusId(room))||turns.at(-1);
 function query(id){
  if(id!==targetRoom)return '';
  return (direct?'&view=team':'')+(targetId?'&tid='+encodeURIComponent(targetId):'')+(automatic?'&follow=1':'')
 }
 function focus(id,tid,following){
  targetRoom=id;targetId=tid;direct=true;automatic=following
 }
 function leaving(id,sent){
  if(sent||id!==targetRoom){targetRoom=id;targetId='';direct=false;automatic=false}
 }
 function select(tid){
  focus(room,tid,false);
  history.replaceState(null,'','?project='+encodeURIComponent(project)+query(room)+'#'+encodeURIComponent(room));
  if(!Reader.classic){load().catch(error);return}
  updateTools();RouteMap.loaded();Studio.jump(tid)
 }
 const role={execute:'执行',review:'审查',plan:'规划',local:'本机回报',summary:'汇总'};
 const status={returned:'已返回',running:'处理中',working:'本机执行中',failed:'失败',unknown:'结果未知',done:'本机已交付'};
 const names={sol:'GPT-6.2 Sol',terra:'GPT-6.1 Terra',luna:'Luna',opus:'Opus 5.6',opus55:'Opus 5.5',fable:'Fable 5.2'};
 const identityBox=$('runIdentity'),settings=$('sendSettings'),controls=$('nextControls');
 let expanded=false;
 settings.onclick=()=>{expanded=!expanded;updateTools()};
 function modelLabel(t){
  const rows=(t.workflow?.monitor?.rows||[]).filter(x=>x.tier!=='Codex'&&x.tier!=='mock');
  const active=rows.filter(x=>x.status==='running');
  const people=active.length?active:rows.slice(-1);
  function label(key,tier){
   const spec=models[t.mode]?.find(m=>m.key===key);
   return [tier||spec?.tier,names[key]||spec?.model.split('/').pop()||key].filter(Boolean).join(' · ')
  }
  if(people.length){
   const labels=new Set(people.map(x=>label(x.model,x.tier)));
   return [...labels].join(' / ')+(people.every(x=>x.role==='review')?' 审查':'')
  }
  if(t.engine==='codex')return 'Codex CLI';
  if(t.progress&&!t.workflow){
   const [tier,key]=t.progress.split(' · ');
   if(key)return label(key,tier)
  }
  return label(t.model,t.tier)||'正在分配模型'
 }
 function identity(){
  const t=current();
  const show=!!t&&!t.index_only&&(direct||['mcp','api','schedule'].includes(t.source));
  // The cursor describes the observed run. It never grants consent to the composer.
  if(show&&identityBox.hidden){
   controls.append($('model'),$('mode'))
  }else if(!show&&!identityBox.hidden){
   identityBox.after($('model'));$('followAI').after($('mode'))
  }
  identityBox.hidden=settings.hidden=!show;
  if(!show)expanded=false;
  const editing=!!($('input').value||files.length||edit||Flow.selected());
  const open=show&&(expanded||editing);
  controls.hidden=!open;
  settings.setAttribute('aria-expanded',String(open));
  settings.disabled=editing;
  root.classList.toggle('monitorOnly',show&&!open);
  if(!show)return;
  const route=t.automatic_plan?'自动工作流':t.engine==='flow'?'逐级审查':
   t.engine==='stream'?'流式直答':t.engine==='codex'?'本机执行':'标准工作流';
  const kind=t.mode==='hybrid'?'真实模型':t.mode==='mock'?'模拟模式':'命令行';
  const line=kind+' · '+route+' · 第 '+(turns.indexOf(t)+1)+' 轮';
  const who=modelLabel(t);
  if($('runModel').textContent!==who)$('runModel').textContent=who;
  if($('runMode').textContent!==line)$('runMode').textContent=line;
  identityBox.title=who+' · '+line;
  identityBox.dataset.mode=t.mode;
  identityBox.dataset.tid=t.id;
  if(t===turns.at(-1)&&t.flow_state==='external'&&t.workflow?.nodes.some(n=>n.state==='external'&&n.reviewer==='Codex'))
   $('input').placeholder='等待 Codex 复核';
  if(t===turns.at(-1)&&t.flow_state==='summary')$('input').placeholder='等待 Codex 汇总';
  if(!open&&!needsDecision())$('footnote').textContent=Reader.active?'':t.flow_label||label(t)
 }
 const verdict={pass:'审查完成',revise:'退回修改',uncertain:'无法判断'};
 const clock=stamp=>new Date(stamp*1000).toLocaleTimeString('zh-CN',{hour12:false});
 const ref=r=>({room:r.room,tid:r.id,version:r.version});
 const tokens=x=>x.incoming==null||x.outgoing==null?null:x.incoming+x.outgoing;
 const num=x=>x.toLocaleString('zh-CN');
 function usage(x){
  const parts=[];
  if(x.role==='local'||x.tier==='Codex'){
   parts.push('Codex 用量与费用未接入');
   if(x.context_percent!=null)parts.push('对话占用约 '+x.context_percent+'%');
  }else{
   parts.push(tokens(x)==null?'用量未返回':num(x.incoming)+' 输入 / '+num(x.outgoing)+' 输出');
   if(x.cost!=null)parts.push('估算 $'+x.cost.toFixed(6));
   if(x.usage_source)parts.push(x.usage_source);
   if(x.context_usage){
    const c=x.context_usage;
    parts.push(c.percent==null?'上下文未知':'上下文约 '+c.percent+'% · 剩余约 '+num(c.remaining_tokens));
    if(c.handoff)parts.push(c.continued_from?'新对话接续':'已整理上下文');
    if(c.pending)parts.push('下次派单前检查')
   }else if(x.window&&(x.incoming!=null||x.estimate!=null)){
    const n=x.incoming??x.estimate;
    parts.push('输入约占 '+(n*100/x.window).toFixed(2)+'%'+(x.incoming==null?'（估算）':''))
   }else parts.push('上下文未知')
  }
  return parts.join(' · ')
 }
 function help(box,r){
  const m=r.monitor;
  if(!m.blocked)return;
  const panel=el('div','teamGate');
  const choice=m.choice?.value;
  const note=choice==='wait'?'已选择等待接口恢复':choice==='codex'?'已选择 Codex 接手':
   m.all_tiers_failed?'三个档位均未完成，等你选择':'外部流程受阻，尚未接手';
  const explain=choice==='wait'?'进度已保留，不会自动重试。':choice==='codex'?
   '以本机回报为准，原接口状态保留。':'可以在对话中答复，也可在这里记录选择。';
  panel.append(el('strong','',note),el('div','teamHint',explain));
  if(turns.at(-1)?.id===r.id){
   const bar=el('div','teamChoose');
   for(const [value,title] of [['codex','Codex 接手'],['wait','等接口恢复']]){
    const b=button(title,null,async()=>{
     for(const k of bar.children)k.disabled=true;
     try{
      await api('flow_choice',{...ref(r),choice:value});
      if(room===r.room)await load();
      toast(value==='codex'?'已记录选择。若原对话已结束，请回到 Codex 说“继续”。':'已保留进度，不会自动重试')
     }catch(e){
      if(room===r.room)await load().catch(()=>{});
      for(const k of bar.children)k.disabled=k.getAttribute('aria-pressed')==='true';
      error(e)
     }
    });
    b.setAttribute('aria-pressed',String(choice===value));b.disabled=choice===value;bar.append(b)
   }
   panel.append(bar,el('div','teamHint','此处不启动模型。若 Codex 已结束本轮，请在原对话说“继续”。'))
  }
  box.append(panel)
 }
 function row(item,r){
  const wrap=el('div','teamItem'),head=el('div','teamLine');
  head.append(el('time','',clock(item.at)),el('strong','',names[item.model]||item.model),
    el('span','',role[item.role]+(item.node!=null?' #'+(item.node+1):'')),el('span','teamState',verdict[item.result]||status[item.status]));
  wrap.dataset.status=item.status;
  if(item.name&&item.name!==item.model)head.title=item.name;
  if(item.effort||item.max_output_tokens){
   head.append(el('div','teamConfig','推理 '+(item.effort||'服务默认')+' · 输出上限 '+(item.max_output_tokens?num(item.max_output_tokens):'服务默认')))
  }
  wrap.append(head,el('p','teamTask',item.task),el('div','teamHint',usage(item)));
  if(item.text)wrap.append(el('p','teamOutput',item.text));
  if(item.normalized)wrap.append(el('p','teamHint','已将多条意见整理为文本，审查结论保持原样。'));
  const f=item.failure;
  if(f){
   const stats=[];
   if(f.seconds!=null)stats.push(f.seconds.toFixed(2)+' 秒');
   if(f.first_text!=null)stats.push('首字 '+f.first_text.toFixed(2)+' 秒');
   if(f.characters)stats.push('收到 '+num(f.characters)+' 字符');
   stats.push(f.complete?'接收结束':'未确认完整接收');
   wrap.append(el('div','teamHint',stats.join(' · ')));
   if(f.withheld)wrap.append(el('div','teamHint','可能含凭据，未保留正文。'));
   if(f.draft_ref){
    const details=el('details','unverifiedDraft');
    const label=el('summary','','查看待核对稿 · 不会重发');
    const draft=el('pre','teamOutput');
    details.append(label,el('p','teamHint','仅供人工核对。此稿未通过校验，不会用于后续分工或验收。'),draft);
    details.ontoggle=async()=>{
     if(!details.open||draft.textContent)return;
     draft.textContent='正在读取…';
     try{
      const data=await api('flow_draft',{...ref(r),seq:f.draft_ref});
      draft.textContent=data.text
     }catch(e){draft.textContent='';details.open=false;error(e)}
    };
    wrap.append(details)
   }
  }
  if(item.more){
   const read=button('查看全文',null,async()=>{
    read.disabled=true;
    try{
     const full=await api('flow_get',ref(r));
     const record=full.monitor.rows.find(x=>x.seq===item.seq);
     if(!record||!wrap.isConnected)return;
     wrap.querySelector('.teamTask').textContent=record.task;
     if(record.text&&wrap.querySelector('.teamOutput'))wrap.querySelector('.teamOutput').textContent=record.text;
     read.remove()
    }catch(e){read.disabled=false;error(e)}
   });
   wrap.append(read)
  }
  return wrap
 }
 function render(box,r){
  if(box.dataset.version===String(r.version))return;
  const first=!box.dataset.version,prev=box.scrollTop;
  const expanded=new Set(Array.from(box.querySelectorAll('details[open]'),x=>x.dataset.lane));
  const rows=r.monitor.rows,apiRows=rows.filter(x=>['T1','T2','T3','unknown'].includes(x.tier));
  const sim=r.mode==='mock',returned=apiRows.filter(x=>x.status==='returned').length;
  box.replaceChildren();box.dataset.version=String(r.version);
  const count=el('div','teamSummary');
  count.append(el('strong','',sim?'本机模拟 · 未调用真实模型':'真实模型 · '+apiRows.length+' 次尝试'),
   el('span','',returned+' 次返回'));
  box.append(count);
  help(box,r);
  const lanes=['T1','T2','T3','Codex'];
  if(rows.some(x=>x.tier==='unknown'))lanes.push('unknown');
  if(rows.some(x=>x.tier==='mock'))lanes.push('mock');
  for(const tier of lanes){
   const list=rows.filter(x=>x.tier===tier).reverse();
   const keys=[...new Set(list.map(x=>names[x.model]||x.model))];
   const pending=r.nodes.some(n=>n.tier===tier&&['dispatched','queued'].includes(n.state));
   const top=list[0],title=tier==='unknown'?'其他':tier==='mock'?'模拟':tier;
   if(!top){
    const empty=el('div','teamLane teamEmpty');
    empty.append(el('strong','',title),el('span','',tier==='Codex'?'暂无本机回报':pending?'已安排，未执行':'未参与'));
    box.append(empty);continue
   }
   const details=el('details','teamLane'),summary=el('summary',''),identity=el('div','teamLine');
   details.dataset.lane=tier;details.dataset.status=top.status;
   const working=list.some(x=>x.status==='running');
   const who=keys.filter(k=>k!==title).join(' / ');
   identity.append(el('strong','',title),el('span','teamNames',who),el('span','teamState',working?'处理中':verdict[top.result]||status[top.status]));
   const records=list.filter(x=>tokens(x)!=null);
   const usageLine=tier==='Codex'?list.length+' 条记录 · '+clock(top.at):
     list.length+' 次尝试 · '+(records.length?num(records.reduce((v,x)=>v+tokens(x),0))+' Tokens · 估算 $'+
       records.reduce((v,x)=>v+(x.cost||0),0).toFixed(6)+(records.length<list.length?'（部分）':''):'用量与费用未知');
   summary.append(identity,el('div','teamHint',usageLine));
   if(top.status==='failed')summary.append(el('div','teamError',top.text));
   const drafts=list.filter(i=>i.failure?.draft_ref).length;
   if(drafts)summary.append(el('div','teamHint',drafts+' 份待核对稿 · 展开查看'));
   details.append(summary);
   for(const item of list)details.append(row(item,r));
   details.open=expanded.has(tier)||(first&&tier==='Codex'&&!!top);
   box.append(details)
  }
  box.append(el('p','teamFoot',sim?'模拟数据仅用于验证流程。':'展开档位查看任务、回复和每次用量。失败未返回用量时，不能据此判断免费。Codex 只显示已回报的本机工作。'));
  box.scrollTop=prev
 }
 // A short-lived UI receipt is deliberately separate from the durable task version.
 function observe(panel){
  let previous='',last=0;
  function seen(){
   const r=panel.run,w=panel.wrap;
   if(panel.reader&&Panels.visible()&&(Panels.active('trace')||innerWidth<760))return;
   if(!r.monitor||document.hidden||!w.isConnected||w.classList.contains('folded')||
      panel.position>=0||dialog.open||room!==r.room||!w.getClientRects().length)return;
   const rect=w.getBoundingClientRect();
   if(rect.bottom<=0||rect.right<=0||rect.top>=innerHeight||rect.left>=innerWidth)return;
   const following=$('followAI').getAttribute('aria-pressed')==='true'?'1':'0';
   const stamp=[r.id,r.version,panel.view,following].join('/');
   if(previous===stamp&&Date.now()-last<4600)return;
   last=Date.now();previous=stamp;
   api('flow_visible',{...ref(r),pane:panel.view,following}).catch(()=>{})
  }
  const timer=setInterval(seen,5100);
  document.addEventListener('visibilitychange',seen);
  return {seen,dispose(){clearInterval(timer);document.removeEventListener('visibilitychange',seen)}}
 }
 return {render,get direct(){return direct},observe,query,focusId,current,focus,leaving,select,identity,names}
})()

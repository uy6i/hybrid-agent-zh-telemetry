'use strict';
const Flow=(()=>{
 const names={running:'执行中',paused:'已暂停',blocked:'已阻塞',interrupted:'等待恢复',pending:'等待定时续用确认',delivered:'已交付',summary:'等待 Codex 汇总',attention:'需要协调',done:'已交付',cancelled:'已取消',external:'等待外部审查',queued:'等待执行',working:'执行中',review:'等待审查',checking:'审查中',passed:'审查通过',revise:'需要修订',pass:'通过',uncertain:'无法判断'};
 const stateName=n=>n.state==='external'?'等待 '+n.reviewer+' 复核':names[n.state]||n.state;
 const coin=x=>'$'+(+x||0).toFixed(6);
 const clock=t=>new Date(t*1000).toLocaleTimeString('zh-CN',{hour12:false});
 const needs=t=>t?.engine==='flow'&&!['delivered','done','cancelled'].includes(t.flow_state);
 const checked=$('tiered'),config=$('assign'),auto=$('autoPlan'),practice=$('practice');
 let steps=[],cross=false,watch=null,serial=0;
 const automatic=()=>auto.getAttribute('aria-pressed')==='true';
 const selected=()=>automatic()||checked.getAttribute('aria-pressed')==='true';
 function enableAuto(on){
  if(on&&(Studio.params().engine!=='crew'||edit||needsDecision()||busy))return toast('请在标准文本对话中开启自动工作流');
  toggle(false);auto.setAttribute('aria-pressed',String(on));updateTools();$('input').focus()
 }
 auto.onclick=()=>enableAuto(!automatic());
 practice.onclick=()=>{practice.setAttribute('aria-pressed',String(practice.getAttribute('aria-pressed')!=='true'));updateTools()};
 function toggle(on){
  auto.setAttribute('aria-pressed','false');practice.setAttribute('aria-pressed','false');
  checked.setAttribute('aria-pressed',String(on));
  checked.title=on?'已打开逐级审查，点击关闭':'逐级审查已关闭，点击开启';
  config.hidden=!on;config.textContent=steps.length?'分工 '+steps.length:'分工';
  if(!on){steps=[];cross=false}
 }
 function tools(engine){
  checked.hidden=!!edit||engine!=='crew';
  if(checked.hidden&&selected())toggle(false);
  checked.disabled=busy||submitting||needsDecision();
  config.disabled=checked.disabled;auto.hidden=checked.hidden;auto.disabled=checked.disabled;
  auto.title=automatic()?'取消自动编排':'只填目标，自动拆解、执行、审查与汇总';
  checked.hidden=checked.hidden||automatic();
  practice.hidden=mode!=='mock'||!automatic();practice.disabled=auto.disabled;
  if(selected()&&!checked.disabled)$('footnote').textContent='逐级审查 · T1 交 T2，T2 交 T3，T3 等待当前 Codex 复核'+(mode==='hybrid'?' · 多次调用可能计费':' · 模拟');
  if(automatic()&&!checked.disabled){
   $('input').placeholder='只写总目标，例如：为校园开放日设计半天的接待方案';
   $('footnote').textContent=mode==='mock'?'本机模拟拆解与审查 · 不调用真实模型':'自动规划、分派、审查和汇总会多次调用模型';
  }
  if(needs(turns.at(-1))&&!busy)$('footnote').textContent=turns.at(-1).flow_label+' · 打开协作流程查看下一步';
  const monitor=turns.at(-1)?.workflow?.monitor;
  if(monitor?.blocked){
   $('input').placeholder='请在执行明细或原 Codex 对话里选择';
   const choice=monitor.choice?.value;
   $('footnote').textContent=choice==='wait'?'已保留原进度 · 不会自动重试':choice==='codex'?
     '选择了 Codex 接手 · 以本机回报为准':'外部流程受阻 · 点击执行明细查看原因'
  }
 }
 checked.onclick=()=>{toggle(!selected());updateTools()};
 config.onclick=configure;
 toggle(false);
 function modelOptions(m=mode){
  return (models[m]||[]).filter(x=>x.available).map(x=>[x.key,x.tier+' · '+x.key])
 }
 function params(){
  if(automatic())return {auto_plan:'1',collaboration:'1',simulate_return:mode==='mock'&&practice.getAttribute('aria-pressed')==='true'?'1':'0',
   confirm_cost:mode==='hybrid'?'确认真实调用':''};
  return selected()?{collaboration:'1',steps:JSON.stringify(steps),cross:cross?'1':'0',confirm_cost:mode==='hybrid'?'确认真实调用':''}:{}
 }
 function configure(){
  if(edit||Studio.params().engine!=='crew')return toast('请在标准文本工作流中分工');
  modal('任务分工');dialog.className='wide config';
  const options=modelOptions(),wrap=el('div','assignment');
  const tasks=steps.length?structuredClone(steps):[{task:'',model:model||options[0]?.[0],after:[]}];
  body.append(el('p','','输入框里写总目标。各节点接收总目标、所选上下文和前置成果。没有依赖的节点并行运行。'),wrap);
  function draw(){
   wrap.replaceChildren();
   tasks.forEach((step,i)=>{
    const row=el('div','assignmentRow'),top=el('div','flexRow');
    const selector=selectField(top,'执行模型',options,step.model);
    if(!selector.value)selector.value=options[0]?.[0]||'';
    step.model=selector.value;
    const hint=el('small','grow');
    const describe=()=>{
     step.model=selector.value;
     const tier=models[mode].find(x=>x.key===step.model)?.tier;
     hint.textContent=({T1:'交 T2 审查',T2:'交 T3 审查',T3:'等待当前 Codex 复核'})[tier]||'没有可用模型'
    };
    selector.onchange=describe;describe();
    const remove=button('移除','close',()=>{
     tasks.splice(i,1);for(const item of tasks)item.after=item.after.filter(x=>x!==i).map(x=>x>i?x-1:x);draw()
    });remove.disabled=tasks.length===1;
    top.prepend(el('b','','#'+(i+1)));top.append(hint,remove);
    const text=el('textarea');text.placeholder='这个节点要完成什么？';text.value=step.task;
    text.oninput=()=>step.task=text.value;
    row.append(top,text);
    if(i){
     const deps=el('div','deps','等待完成');
     for(let j=0;j<i;j++){
      const b=button('#'+(j+1),null,()=>{
       step.after=step.after.includes(j)?step.after.filter(x=>x!==j):[...step.after,j];
       b.setAttribute('aria-pressed',String(step.after.includes(j)))
      });b.setAttribute('aria-pressed',String(step.after.includes(j)));deps.append(b)
     }row.append(deps)
    }
    wrap.append(row)
   })
  }
  draw();
  const row=el('label','prefRow','追加交叉讨论，比较结论与证据');const box=el('input');box.type='checkbox';box.checked=cross;row.append(box);
  const footer=el('div','miniTools');
  footer.append(button('添加节点','plus',()=>{tasks.push({task:'',model:options[1]?.[0]||options[0]?.[0],after:[]});draw();wrap.lastChild.scrollIntoView()}),
   button('改为自动分工',null,()=>{dialog.close();enableAuto(true)}),
   button('应用分工','check',()=>{
    if(tasks.some(t=>!t.task.trim()||!t.model))return notice('请填写每个节点的任务和模型','error');
    steps=tasks;cross=box.checked;toggle(true);dialog.close();updateTools();$('input').focus()
   },'primary'));
  body.append(row,footer)
 }
 function info(t,reply){
  const line=el('div','runNotice');
  line.append(button(names[t.flow_state]||t.flow_label,'route',()=>open(t),'runTitle'));
  if(t.workflow?.monitor)line.append(button('执行明细','activity',()=>{Panels.open('trace',t.id);$('deskBody').querySelector('.teamTab')?.click()}));
  line.append(button('流程图','panel',()=>open(t)));
  reply.append(line);
  if(!['pending','delivered','done','cancelled'].includes(t.flow_state)){
   const summary=t.workflow?RouteMap.overview(t.workflow):'正在读取进度…';
   const caption=t.workflow?.nodes.length&&t.flow_state==='running'?'已按目标安排以下工作，点击可查看任务说明和审查意见。':summary;
   reply.append(el('div','liveNarration',caption))
  }
  if(t.workflow&&t.status==='running'&&t.workflow.nodes.length){
   const rows=el('div','runningList');
   for(const n of t.workflow.nodes){
    const label=n.state==='working'&&n.revision?'正在修改':n.state==='checking'&&n.revision?'正在复审':({dispatched:'等待执行',dispatched_review:'等待审查'})[n.state]||stateName(n);
    const row=button('',null,()=>open(t,n.index),'runningRow');row.dataset.state=n.state;
    const title=el('span','grow',n.title||n.task);
    title.append(el('small','workPair',n.tier+' · '+n.model+'  →  '+(n.reviewer||'待配置')+' 审查'));
    row.append(icon(n.state==='passed'?'check':n.state==='checking'?'review':n.state==='working'?'activity':'clock'),title,el('small','',label));rows.append(row);
    if(n.revision&&n.note&&n.state==='working')rows.append(el('small','whyBack',n.note))
   }
   reply.append(rows)
  }
 }
 function strip(run,wrap,selectedNode=null){
  const bar=el('div','runActions');
  if(['done','cancelled'].includes(run.state))return bar;
  const add=(txt,action,icon)=>bar.append(button(txt,icon,()=>control(run,action,selectedNode)));
  if(run.state==='running')add('暂停','pause','clock');
  if(['paused','blocked','interrupted'].includes(run.state))add('恢复','resume','retry');
  if(selectedNode!=null&&!['running'].includes(run.state)){
   add('重跑','rerun','retry');add('改派','reassign','pen')
  }
  if(run.state==='delivered')return bar;
  add('取消任务','cancel','close');
  wrap.append(bar);return bar
 }
 async function control(r,action,n){
  const form={room:r.room,tid:r.id,version:r.version,action};
  if(n!=null)form.node=n.index;
  const paid=r.mode==='hybrid'&&!['pause','cancel'].includes(action);
  if(paid)form.confirm_cost='确认真实调用';
  async function apply(){
   try{await api('flow_control',form);await refresh();if(room===r.room)await load();if(dialog.open&&dialog.classList.contains('flowDialog'))updateMap()}
   catch(e){failure(e)}
  }
  if(action==='reassign'){
   modal('改派任务');dialog.className='config';
   const sel=selectField(body,'执行模型',modelOptions(r.mode),n.model),text=el('textarea');text.value=n.task;
   const links=el('div','deps','前置节点'),deps=new Set(n.after);
   for(const parent of r.nodes.filter(x=>x.index!==n.index)){
    const btn=button('#'+(parent.index+1),null,()=>{
     if(deps.has(parent.index))deps.delete(parent.index);else deps.add(parent.index);
     btn.setAttribute('aria-pressed',String(deps.has(parent.index)))
    });btn.title=parent.task;btn.setAttribute('aria-pressed',String(deps.has(parent.index)));links.append(btn)
   }
   body.append(text,links,el('p','','原版本将保留。所有依赖本节点的成果会重新生成。'+(paid?'提交后将再次调用真实模型并可能计费。':'')),
    button('确认改派',null,()=>{if(!text.value.trim())return;form.text=text.value;form.model=sel.value;form.after=JSON.stringify([...deps]);dialog.close();apply()},'primary'));return
  }
  if(action==='pause')return apply();
  const msg=action==='cancel'?'取消后停止后续分派，保留已经产生的记录。':action==='rerun'?'重新执行这个节点及依赖它的后续节点，保留原版本。':'从保留的进度继续。请先确认上一次请求没有重复执行。';
  const draftHint=paid&&r.monitor?.rows.some(x=>x.failure?.draft_ref)?'\n执行明细中有待核对稿，可先查看。重新请求可能重复计费。':'';
  if(confirm(msg+draftHint+(paid?'\n将向真实模型发送任务，可能产生费用。':'')))await apply()
 }
 async function sidebar(box,t,valid,pick){
  const r=t.workflow||await api('flow_get',{tid:t.id});
  if(!valid())return;
  RouteMap.dock(box,r,t,pick,strip,open)
 }
 function open(t=turns.at(-1),index=0,key=''){
  if(!t)return configure();
  modal(t.engine==='flow'?'协作流程':'本轮执行记录');dialog.className='flowDialog';
  const actions=el('div','mapTools'),stage=el('div','flowMap'),viewport=el('div','mapViewport'),details=el('section','nodeDetails');
  viewport.append(stage);
  const grid=el('div','mapGrid');grid.append(viewport,details);body.append(actions,grid);
  const state=watch={tid:t.id,room,activeKey:key||null,actions,stage,viewport,details,index,zoom:1,x:0,y:0,
    layout:Studio.get('dagre.'+t.id,{}),standard:t.engine!=='flow',ready:false};
  const move=()=>stage.style.transform='translate('+state.x+'px,'+state.y+'px) scale('+state.zoom+')';
  function zoom(k,x=viewport.clientWidth/2,y=viewport.clientHeight/2){
   const z=Math.max(.15,Math.min(2.5,state.zoom*k));
   state.x=x-(x-state.x)*z/state.zoom;state.y=y-(y-state.y)*z/state.zoom;state.zoom=z;move()
  }
  state.fit=()=>{
   const pos=Object.values(state.layout);
   if(!pos.length)return;
   const left=Math.min(...pos.map(p=>p.x)),top=Math.min(...pos.map(p=>p.y));
   const width=Math.max(...pos.map(p=>p.x))-left+184,height=Math.max(...pos.map(p=>p.y))-top+91;
   state.zoom=Math.max(.14,Math.min(1.12,(viewport.clientWidth-44)/width,(viewport.clientHeight-48)/height));
   state.x=(viewport.clientWidth-width*state.zoom)/2-left*state.zoom;
   state.y=(viewport.clientHeight-height*state.zoom)/2-top*state.zoom;move()
  };
  state.zoomBy=zoom;
  const observer=new ResizeObserver(()=>{if(same()&&state.ready)state.adjust()});
  const same=()=>watch===state&&stage.isConnected;
  observer.observe(viewport);dialog.addEventListener('close',()=>observer.disconnect(),{once:true});
  viewport.onwheel=e=>{e.preventDefault();const b=viewport.getBoundingClientRect();zoom(e.deltaY>0?.9:1.1,e.clientX-b.left,e.clientY-b.top)};
  viewport.onpointerdown=e=>{
   if(e.button!==0)return;
   const node=e.target.closest('.graphNode'),p=node?state.layout[node.dataset.key]:null;
   const x=e.clientX,y=e.clientY,start=p?{...p}:{x:state.x,y:state.y};
   const drag=e=>{
    const dx=e.clientX-x,dy=e.clientY-y;
    if(p){p.x=start.x+dx/state.zoom;p.y=start.y+dy/state.zoom;state.draw()}
    else{state.x=start.x+dx;state.y=start.y+dy;move()}
   };
   const done=ev=>{
    window.removeEventListener('pointermove',drag);window.removeEventListener('pointerup',done);window.removeEventListener('pointercancel',done);
    if(p){Studio.put('dagre.'+t.id,state.layout);if(Math.hypot(ev.clientX-x,ev.clientY-y)<5)node.onclick()}
   };
   window.addEventListener('pointermove',drag);window.addEventListener('pointerup',done);window.addEventListener('pointercancel',done)
  };
  updateMap()
 }

 function showText(parent,title,text){
  const b=el('details','nodeText'),h=el('summary','',title);b.append(h,el('pre','',text));parent.append(b)
 }
 function describe(s){
  const d=s.details,n=s.r.nodes[s.index]||s.r.nodes[0];
  if(!n){d.replaceChildren(el('small','','任务规划'),el('h3','',s.r.goal||'暂时没有记录'));
   if(!s.standard){d.append(el('p','',RouteMap.overview(s.r)));strip(s.r,d)}return
  }
  if(s.activeKey==='start'||s.activeKey==='end'){
   d.replaceChildren(el('small','',s.activeKey==='start'?'任务目标':'交付结果'),el('h3','',s.r.goal));
   d.append(el('p','',stateName(s.r)));strip(s.r,d);
   if(s.activeKey==='start'&&s.r.planning){const p=s.r.planning;d.append(el('p','',(p.kind==='local'?'本地模拟规划':'规划模型 · '+p.model)+' · '+p.seconds+' s · '+fmt(p.incoming+p.outgoing)+' tokens'))}
   if(s.r.summary)showText(d,'汇总',s.r.summary);
   for(const n of s.r.nodes)showText(d,'#'+(n.index+1)+' '+n.model,s.activeKey==='start'?n.task:n.history.filter(h=>h.answer).at(-1)?.answer||'等待执行');
   return
  }
  d.replaceChildren(el('small','',s.standard?'节点 '+(n.index+1):'任务 '+(n.index+1)+' · '+stateName(n)),el('h3','',n.task));
  if(!s.standard){
   d.append(el('p','',n.tier+' · '+n.model+' → '+(n.reviewer||'待配置')));
   if(n.note)d.append(el('p','nodeNote',n.note));
   strip(s.r,d,n);
   showText(d,'总目标',s.r.goal);
   for(const i of n.after){
    const dep=s.r.nodes[i];showText(d,'前置成果 #'+(i+1),dep.history.filter(e=>e.answer).at(-1)?.answer||'等待完成')
   }
  }
  for(const h of [...n.history].reverse()){
   const v=el('div','record');
   const verdict=h.result?' · '+(names[h.result]||h.result):'';
   v.append(el('b','',(h.role==='review'?'审查':'执行')+' · '+h.model+verdict));
   v.append(el('small','',[(h.cycle!=null?'版本 '+(h.cycle+1)+'.'+h.revision:''),h.at?clock(h.at):'',h.seconds!=null?h.seconds+' s':'',h.incoming!=null?fmt(h.incoming+h.outgoing)+' tokens':'',h.cost!=null?coin(h.cost):''].filter(Boolean).join(' · ')));
   showText(v,h.comments?'审查意见':'查看内容',h.answer||h.comments||'未记录正文');d.append(v)
  }
  if(!s.standard){
   const audit=el('div','eventLog');
   audit.append(el('b','','运行日志'));
   for(const e of [...s.r.events].reverse())audit.append(el('small','',clock(e.at)+' · '+(e.node==null?'':'#'+(e.node+1)+' ')+e.event));
   for(const e of s.r.history||[])showText(audit,'改派前 · '+e.model,e.task+(e.summary?'\n'+e.summary:''));
   d.append(audit)
  }
 }
 const standardLabels={intake_validate:'接收任务',plan_route:'选择模型',context_guard:'检查上下文',execute_crew:'模型执行',quality_gate:'质量检查',auto_escalate:'自动升档',human_approval:'人工审批',finalize:'完成',file_save:'文件保存',fallback_degrade:'结束任务'};
 async function updateMap(){
  const s=watch,id=++serial;if(!s||!dialog.open||!s.stage.isConnected)return;
  try{
   const data=await api(s.standard?'trace':'flow_get',{room:s.room,tid:s.tid});
   if(id!==serial||!s.stage.isConnected)return;
   const turn=turns.find(t=>t.id===s.tid);
   const r=s.standard?{state:turn?.status,nodes:data.events.map((e,i)=>({index:i,
    task:standardLabels[e.node]||e.node,model:e.model||'Hybrid',after:i?[i-1]:[],state:({awaiting_human:'等待审批',pass:'已通过',ok:'完成',resumed:'已处理',completed:'已完成',escalated:'已升档',error:'失败',fail:'未通过'})[e.status]||e.status,
    history:[{model:e.model||'Hybrid',seconds:e.latency_ms/1000,incoming:e.tokens_in,outgoing:e.tokens_out,cost:e.est_cost_usd,at:Date.parse(e.timestamp)/1000,
     answer:e.node==='intake_validate'?turn.task:e.node==='execute_crew'&&e.status==='ok'&&i===data.events.findLastIndex(x=>x.node==='execute_crew'&&x.status==='ok')?turn.reply:e.status}]}))}:data;
   s.r=r;
   if(!s.standard&&s.activeKey==null)s.activeKey=r.nodes.length?'n'+s.index:'start';
   if(s.waitingPlan&&r.nodes.length){s.layout={};s.ready=false}
   s.waitingPlan=!r.nodes.length;
   const graph=RouteMap.render(s.stage,r,{standard:s.standard,manual:s.layout,active:s.activeKey||'n'+s.index,pick:(i,key)=>{
    s.index=i;s.activeKey=key;describe(s);
    for(const b of s.stage.querySelectorAll('.graphNode'))b.classList.toggle('chosen',b.dataset.key===key)
   }});
   s.draw=graph.draw;
   s.actions.replaceChildren(el('span','grow',s.standard?'执行时间线':RouteMap.overview(r)+' · '+fmt(r.incoming+r.outgoing)+' tokens · '+coin(r.cost)),
    button('缩小',null,()=>s.zoomBy(.8)),button('放大',null,()=>s.zoomBy(1.25)),button('适应','maximize',s.fit),
    button('自动布局','route',()=>{s.layout={};Studio.put('dagre.'+s.tid,null);s.ready=false;updateMap()}),
    button('全屏','panel',()=>{dialog.classList.toggle('fullMap');requestAnimationFrame(s.adjust)}));
   const expanded=Array.from(s.details.querySelectorAll('details[open] summary'),h=>h.textContent);
   const y=s.details.scrollTop;
   describe(s);
   for(const el of s.details.querySelectorAll('details'))if(expanded.includes(el.querySelector('summary')?.textContent))el.open=true;
   s.details.scrollTop=y;
   s.adjust=()=>{
    s.fit();
    if(s.zoom<.7){s.zoom=Math.max(.7,Math.min(1,(s.viewport.clientWidth-32)/graph.w));s.x=(s.viewport.clientWidth-graph.w*s.zoom)/2;s.y=10;s.zoomBy(1)}
   };
   if(!s.ready||s.signature!==graph.signature){s.ready=true;s.signature=graph.signature;requestAnimationFrame(s.adjust)}
  }catch(e){if(s.stage.isConnected)failure(e)}
 }
 function update(){if(watch?.stage.isConnected&&dialog.open)updateMap()}
 function reset(){toggle(false)}
 return {params,tools,selected,enableAuto,automatic,configure,open,sidebar,needs,info,update,reset}
})();

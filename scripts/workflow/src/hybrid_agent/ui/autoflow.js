'use strict';
/* Dagre computes geometry only. Actual task state and review results always come from Hybrid. */
const RouteMap=(()=>{
 const tag=(name,cls)=>{const e=document.createElementNS('http://www.w3.org/2000/svg',name);if(cls)e.setAttribute('class',cls);return e};
 const badges={working:'执行中',queued:'待执行',dispatched:'排队中',dispatched_review:'等待送审',review:'等待送审',
  checking:'审查中',passed:'已通过',attention:'需协调',blocked:'已阻塞',external:'等待复核',
  paused:'已暂停',pending:'等待续用确认',delivered:'已交付',running:'进行中',cancelled:'已取消',interrupted:'等待恢复',summary:'待汇总',done:'已交付'};
 const lookup=k=>badges[k]||k;
 const sessions=new WeakMap();
 const liveNode=n=>['working','checking'].includes(n.state);
 const friendly=k=>({sol:'GPT-6.2 Sol',terra:'GPT-6.1 Terra',luna:'Luna',opus:'Opus 5.6',opus55:'Opus 5.5',fable:'Fable 5.2',carbon:'Carbon',neon:'Neon',hydrogen:'Hydrogen'})[k]||k||'未配置';
 function name(n){return n.title||n.task||'任务 '+(n.index+1)}
 function back(n){return n.revision>0&&['queued','dispatched','working'].includes(n.state)}
 function workText(n){
  if(back(n))return n.state==='working'?'修改中':'等待修改';
  if(n.state==='working')return n.deliverable?'汇总中':'执行中';
  if(n.state==='blocked')return hasDraft(n)?'已交稿':'受阻';
  if(['passed','checking','attention','review','dispatched_review','external'].includes(n.state))return n.revision?'已修改':'已交稿';
  return lookup(n.state)
 }
 function hasDraft(n){return n.has_output??n.history?.some(h=>h.cycle===n.cycle&&h.role==='execute'&&h.revision===n.revision)}
 function reviewText(n){
  if(n.state==='blocked'&&!hasDraft(n))return '尚未执行';
  if(back(n))return '已退回';
  if(n.state==='checking')return n.revision?'复审中':'审查中';
  if(['passed','attention','blocked','external','cancelled'].includes(n.state))return lookup(n.state);
  return '待审查'
 }
 const runReady=r=>r.nodes.length&&r.nodes.every(n=>n.state==='passed');
 function overview(r){
  if(r.state==='paused')return '暂停分派，保留当前进度';
  if(r.state==='blocked')return r.planning?.note||r.nodes.find(n=>n.state==='blocked')?.note||'等待处理阻塞';
  if(r.state==='interrupted')return '中断前的进度已保存，请核对后恢复';
  if(r.state==='attention')return '复审未通过或证据不足，请选择节点协调';
  if(r.state==='external')return '等待 '+[...new Set(r.nodes.filter(n=>n.state==='external').map(n=>n.reviewer))].join('、')+' 复核';
  if(r.state==='summary')return '各项审查已完成，等待 Codex 汇总';
  if(r.state==='pending')return '定时任务等待确认是否引用本轮成果';
  if(['done','delivered'].includes(r.state))return '已交付，可以继续提问';
  if(r.state==='cancelled')return '已取消，保留已有记录';
  if(!r.nodes.length)return '正在拆解总目标、安排分工';
  const current=r.nodes.filter(liveNode);
  if(!current.length)return runReady(r)?'各项审查已完成，正在汇总':'正在分派下一步';
  if(current.length>1&&current.every(n=>n.state==='checking'&&!n.revision))return current.length+' 项并行审查 · '+[...new Set(current.map(n=>friendly(n.reviewer)))].join('、');
  if(current.length>1&&current.every(n=>n.state==='working'&&!n.revision))return current.length+' 项并行执行 · '+[...new Set(current.map(n=>friendly(n.model)))].join('、');
  const first=current.find(back)||current.find(x=>x.state==='checking')||current[0];
  return (first.state==='checking'?friendly(first.reviewer)+(first.revision?' 正在复审':' 正在审查'):
    friendly(first.model)+(first.revision?' 正在修改':first.deliverable?' 正在汇总':' 正在执行'))+' · '+name(first)
 }
 function build(r,standard){
  const cards=[],edges=[];
  const add=(key,role,title,status,i,type,color,hot=false)=>cards.push({key,role,title,status,i,type,color,hot});
  const line=(a,b,kind='idle',caption='')=>edges.push({a,b,kind,caption});
  const auto=r.planning;
  if(!standard){
   const waiting=!r.nodes.length,planner=auto?.kind==='local'?'本地模拟':auto?friendly(auto.model):'总目标';
   add('start',planner,auto?'拆解与分工':r.goal,waiting?lookup(r.state):auto?'已编排':'已分派',0,'goal',waiting?(r.state==='running'?'active':r.state):'passed',waiting&&r.state==='running')
  }
  for(const n of r.nodes){
   const i=n.index,key='n'+i;
   if(standard){
    add(key,'步骤 '+(i+1)+' · '+friendly(n.model),n.task,n.state,i,'task','plain');
    for(const j of n.after)line('n'+j,key,'done');continue
   }
   const live=r.state==='running',forward=live&&n.state==='working'&&!back(n);
   const working=live&&n.state==='working',checking=live&&n.state==='checking',returning=live&&back(n);
   const drafted=n.state==='blocked'&&hasDraft(n);
   const execColor=returning?'revise':working?'active':drafted||['passed','checking','external','review','attention','dispatched_review'].includes(n.state)?'passed':n.state;
   add(key,n.tier+' · '+friendly(n.model),name(n),workText(n),i,n.deliverable?'final':'task',execColor,working);
   add('r'+i,'审查',friendly(n.reviewer),reviewText(n),i,'judge',returning?'revise':checking?'checking':n.state==='working'||n.state==='blocked'&&!hasDraft(n)?'queued':n.state,checking);
   const received=!['queued','dispatched','cancelled'].includes(n.state)||n.revision;
   for(const from of n.after.length?n.after.map(j=>'r'+j):['start'])line(from,key,forward?'forward':received?'done':'idle');
   const judgement=checking?'checking':returning?'revise':n.state==='passed'?'done':n.state==='external'?'wait':n.state==='attention'||n.state==='blocked'?'issue':'idle';
   line(key,'r'+i,judgement,checking?(n.revision?'复审':'审查'):returning?'退回修改':'')
  }
  if(!standard&&r.nodes.length){
   const delivered=['done','delivered','pending'].includes(r.state);
   add('end','交付',r.state==='summary'?'Codex 汇总':'交付结果',delivered?lookup(r.state):r.state==='cancelled'?'已取消':'待交付',r.nodes.length-1,'end',delivered?(r.state==='pending'?'pending':'done'):'queued');
   for(const n of r.nodes)if(!r.nodes.some(x=>x.after.includes(n.index)))line('r'+n.index,'end',n.state==='passed'?'done':'idle')
  }
  return {cards,edges}
 }
 // On narrow panes, keep each execution and its reviewer on one readable row.
 // Derive levels from the dependency graph, never from node indexes or completion times.
 function compactPlan(cards,edges,width){
  const positions={},paths=edges.map(()=>[]),parents=new Map(),depth=new Map([['start',-1]]);
  for(const edge of edges){
   if(!parents.has(edge.b))parents.set(edge.b,[]);
   parents.get(edge.b).push(edge.a)
  }
  function level(key){
   if(depth.has(key))return depth.get(key);
   const deps=parents.get(key)||[];
   const result=deps.length?Math.max(...deps.map(level))+1:0;
   depth.set(key,result);return result
  }
  const levels=new Map();
  for(const c of cards.filter(c=>c.type==='task'||c.type==='final')){
   const d=level(c.key);
   if(!levels.has(d))levels.set(d,[]);
   levels.get(d).push(c.i)
  }
  const gap=44,pad=18,usable=width-2*pad-gap,left=Math.floor(usable*.55);
  const cap=Math.min(174,width-2*pad),cx=(width-cap)/2;
  positions.start={x:cx,y:10,w:cap,h:46,track:'start'};
  let y=positions.start.y+positions.start.h;
  for(const [rank,indices] of [...levels].sort(([a],[b])=>a-b)){
   const join=y+11;y+=22;
   for(const i of indices){
    positions['n'+i]={x:pad,y,w:left,h:59,track:'work',join,rank};
    positions['r'+i]={x:pad+left+gap,y,w:usable-left,h:59,track:'check',rank};
    y+=66
   }
   y-=7
  }
  positions.end={x:cx,y:y+22,w:cap,h:46,track:'end'};
  return {positions,paths,w:width,h:y+78,compact:true}
 }
 function compactLine(g,p,q,e){
  const reverse=['checking','revise'].includes(e.kind);
  const center=p.y+p.h/2, next=q.y+q.h/2;
  const [track,pulse,tip,word]=g.children;
  const left=7,right=q.track==='check'?q.x+q.w+11:p.x+p.w+11;
  let d,arrow;
  if(p.track==='work'){
   const start=p.x+p.w,end=q.x;
   d='M'+(reverse?end:start)+' '+center+' H'+(reverse?start:end);
   arrow='M'+(reverse?start+6:end-6)+' '+(center-3.5)+' l'+(reverse?-4.5:4.5)+' 3.5 '+(reverse?4.5:-4.5)+' 3.5';
   word.setAttribute('text-anchor','middle');word.setAttribute('x',String((start+end)/2));word.setAttribute('y',String(center-5));
   word.textContent=e.caption==='退回修改'?'返修':e.caption
  }else if(q.track==='end'){
   const target=q.x+q.w/2;
   d='M'+(p.x+p.w)+' '+center+' H'+right+' V'+(q.y-11)+' H'+target+' V'+q.y;
   arrow='M'+(target-3.5)+' '+(q.y-6)+' l3.5 4.5 3.5 -4.5'
  }else{
   const from=p.track==='start'?'M'+(p.x+p.w/2)+' '+(p.y+p.h):'M'+(p.x+p.w)+' '+center+' H'+right;
   d=from+' V'+q.join+' H'+left+' V'+next+' H'+q.x;
   arrow='M'+(q.x-6)+' '+(next-3.5)+' l4.5 3.5 -4.5 3.5'
  }
  g.setAttribute('class','wire '+e.kind);
  track.setAttribute('d',d);pulse.setAttribute('d',d);tip.setAttribute('d',arrow)
 }
 function compute(cards,edges,small,width,manual){
  const w=small?Math.min(176,Math.max(127,Math.floor((width-36)/2))):184;
  const g=new dagre.graphlib.Graph();
  g.setGraph({rankdir:'TB',ranksep:small?30:42,nodesep:small?14:52,edgesep:14,marginx:small?8:24,marginy:small?12:24,ranker:'network-simplex'});
  g.setDefaultEdgeLabel(()=>({}));
  for(const c of cards){
   const size=small?{width:w,height:c.type==='judge'?48:c.type==='task'||c.type==='final'?76:59}:{width:184,height:91};
   g.setNode(c.key,size)
  }
  for(const e of edges)g.setEdge(e.a,e.b);
  dagre.layout(g);
  if(small&&g.graph().width>width+1&&cards.some(c=>c.type==='judge')){
   return compactPlan(cards,edges,width)
  }
  const positions={},paths=[];
  for(const c of cards){
   const p=g.node(c.key),custom=manual?.[c.key];
   const x=Number.isFinite(custom?.x)?custom.x:p.x-p.width/2;
   const y=Number.isFinite(custom?.y)?custom.y:p.y-p.height/2;
   positions[c.key]={x,y,w:p.width,h:p.height,originalX:p.x-p.width/2,originalY:p.y-p.height/2}
  }
  for(const e of edges)paths.push(g.edge(e.a,e.b).points);
  return {positions,paths,w:g.graph().width,h:g.graph().height}
 }
 function drawLine(g,p,q,e,points){
  if(p.track)return compactLine(g,p,q,e);
  const reverse=e.kind==='checking'||e.kind==='revise';
  const a={x:p.x+p.w/2,y:p.y+p.h},b={x:q.x+q.w/2,y:q.y};
  const m=(a.y+b.y)/2;
  const travel=reverse?[b,a]:[a,b],u=travel[0],v=travel[1];
  let d='M'+u.x+' '+u.y+' C'+u.x+' '+m+' '+v.x+' '+m+' '+v.x+' '+v.y;
  if(points.length>3&&!reverse&&p.x===p.originalX&&p.y===p.originalY&&q.x===q.originalX&&q.y===q.originalY){
   const middle=points.slice(1,-1);
   d='M'+a.x+' '+a.y+' L'+middle[0].x+' '+middle[0].y;
   for(let i=0;i<middle.length-1;i++){
    const one=middle[i],two=middle[i+1];d+=' Q'+one.x+' '+one.y+' '+(one.x+two.x)/2+' '+(one.y+two.y)/2
   }
   d+=' Q'+middle.at(-1).x+' '+middle.at(-1).y+' '+b.x+' '+b.y
  }
  const cls='wire '+e.kind;
  if(g.getAttribute('class')!==cls)g.setAttribute('class',cls);
  const [track,pulse,tip,label]=g.children;
  track.setAttribute('d',d);pulse.setAttribute('d',d);
  const sign=v.y>=u.y?1:-1;
  tip.setAttribute('d','M'+(v.x-3.5)+' '+(v.y-6*sign)+' l3.5 '+(4.5*sign)+' 3.5 '+(-4.5*sign));
  label.textContent=e.caption;label.setAttribute('x',String((a.x+b.x)/2+8));label.setAttribute('y',String(m+4))
 }
 function render(stage,r,{small=false,width=0,standard=false,manual=null,active='',pick}){
  const {cards,edges}=build(r,standard);
  const signature=JSON.stringify([r.id,small,width,cards.map(c=>c.key),edges.map(e=>[e.a,e.b])]);
  let s=sessions.get(stage);
  if(!s||s.signature!==signature||manual&&manual!==s.manual){
   const geom=compute(cards,edges,small,width,manual);
   stage.classList.toggle('stackedBranches',!!geom.compact);
   const svg=tag('svg','routeLines');svg.setAttribute('aria-hidden','true');
   svg.setAttribute('width','1');svg.setAttribute('height','1');
   s={signature,geom,manual,buttons:{},groups:[]};sessions.set(stage,s);
   for(const e of edges){
    const g=tag('g');g.dataset.from=e.a;g.dataset.to=e.b;
    g.append(tag('path','rail'),tag('path','signal'),tag('path','head'),tag('text','wireWord'));svg.append(g);s.groups.push(g)
   }
   if(small){stage.style.width=Math.ceil(geom.w)+'px';stage.style.height=Math.ceil(geom.h)+'px'}
   stage.replaceChildren(svg);
   for(const c of cards){
    const b=el('button',small?'routeTile':'graphNode');b.type='button';b.dataset.key=c.key;
    b.append(el('small',''),el('strong',''),el('span',''));s.buttons[c.key]=b;stage.append(b)
   }
   if(manual){
    for(const key of Object.keys(manual))if(!geom.positions[key])delete manual[key];
    for(const [key,p] of Object.entries(geom.positions))manual[key]={x:p.x,y:p.y}
   }
  }
  s.pick=pick;
  for(const c of cards){
   const b=s.buttons[c.key];
   b.className=(small?'routeTile':'graphNode')+' routeItem '+c.type+' '+c.color+(c.hot?' hot':'')+(c.key===active?' chosen':'');
   b.dataset.step=String(c.i);b.dataset.role=c.type;b.title=[c.title,c.role,c.status].join(' · ');
   b.setAttribute('aria-label',b.title);b.onclick=()=>s.pick(c.i,c.key);
   [c.role,c.title,c.status].forEach((v,i)=>{if(b.children[i].textContent!==v)b.children[i].textContent=v})
  }
  const draw=()=>{
   for(const [key,b] of Object.entries(s.buttons)){
    const p=s.geom.positions[key];
    if(manual)Object.assign(p,manual[key]);
    b.style.width=p.w+'px';b.style.height=p.h+'px';b.style.transform='translate('+p.x+'px,'+p.y+'px)'
   }
   edges.forEach((e,i)=>drawLine(s.groups[i],s.geom.positions[e.a],s.geom.positions[e.b],e,s.geom.paths[i]));
   if(s.geom.compact){
    // Shared rails are painted oldest first, with the active handoff visible on top.
    for(const g of s.groups)if(g.classList.contains('forward'))g.parentNode.append(g)
   }
  };
  draw();
  return {draw,w:s.geom.w,h:s.geom.h,signature,hot:cards.find(c=>c.hot)?.key}
 }

 function frames(r){
  if(!r.events?.some(e=>e.phase==='working'))return [];
  const result=[],history=r.nodes.map(()=>({state:'queued',revision:0}));let old='';
  for(const e of r.events){
   if(e.node!=null&&e.phase)history[e.node]={state:e.phase,revision:e.revision,model:e.model,reviewer:e.reviewer};
   const planning=!!r.planning&&e.planning!=='passed';
   const frame={...r,state:e.state||'running',planning:r.planning?{...r.planning,state:e.planning}:null,
    nodes:planning?[]:r.nodes.map((n,i)=>({...n,...history[i],history:[]}))};
   if(!planning&&!frame.nodes.length)continue;
   const key=[frame.state,planning,...history.map(n=>n.state+'/'+n.revision)].join('|');
   if(key===old)continue;
   old=key;
   if(e.phase==='dispatched'||e.phase==='dispatched_review'||!e.phase&&frame.state==='running'&&!planning&&e.node==null)continue;
   const last=result.at(-1),major=['working','checking'].includes(e.phase);
   const next={frame,at:e.at,major,seq:e.seq};
   if(last&&major&&last.major&&e.at-last.at<.22&&e.phase===last.phase&&e.revision===last.revision)result.pop();
   result.push({...next,phase:e.phase,revision:e.revision})
  }
  return result.filter((x,i)=>i===result.length-1||x.major||x.frame.state!=='running'||!x.frame.nodes.length||
   (result[i+1].at-x.at)>.25)
 }
 const panels=new WeakMap();
 const shortView=matchMedia('(max-width:759px)');
 const motion=matchMedia('(prefers-reduced-motion: reduce)');
 function dock(parent,r,t,pick,strip,open,mobile=false){
  let panel=panels.get(parent);
  if(!panel||panel.id!==r.id||!panel.wrap.isConnected){
   if(panel)panel.dispose();
   const wrap=el('section','liveBoard'+(mobile?' phoneBoard':''));
   const nav=el('div','boardNav'),badge=el('span','boardKind');
   const expand=button('全屏','maximize',()=>open(t),'graphBtn'),play=button('回放','retry',()=>runReplay(),'doReplay');
   expand.title='放大流程图与查看详情';expand.setAttribute('aria-label','查看协作图');
   const fold=button('','down',()=>{wrap.classList.toggle('folded');fold.setAttribute('aria-expanded',String(!wrap.classList.contains('folded')))});
   fold.title='收起或展开实时图';fold.setAttribute('aria-label',fold.title);
   const message=el('div','boardMessage'),live=el('div','nowLabel'),number=el('span','boardNumber');
   live.setAttribute('role','status');live.setAttribute('aria-live','polite');message.append(live,number);
   const progress=el('progress','boardProgress');progress.setAttribute('aria-label','任务完成进度');
   const frame=el('div','boardScroll'),map=el('div','smallMap'),log=el('div','boardLog');
   frame.tabIndex=0;frame.setAttribute('aria-label','任务流程图，选择节点查看详情');frame.append(map);
   const team=el('div','boardTeam');team.setAttribute('aria-label','实际执行记录');
   const tabs=el('div','boardTabs'),mapBtn=button('流程图',null,()=>switchView('map')),logBtn=button('记录',null,()=>switchView('log'));
   const teamBtn=button('执行明细',null,()=>switchView('team'),'teamTab');teamBtn.hidden=!r.monitor;
   tabs.append(mapBtn,teamBtn,logBtn);
   const toolbar=el('div','boardToolbar'),meter=el('small','boardBill');
   const controls=el('div','boardActions'),legend=el('div','boardLegend');
   for(const [kind,text] of [['go','执行'],['check','审查'],['back','返修']]){
    const legendItem=el('span',kind);legendItem.append(icon(kind==='go'?'down':'up'),document.createTextNode(text));legend.append(legendItem)
   }
   const track=button('跟随','route',()=>{panel.follow=!panel.follow;track.setAttribute('aria-pressed',String(panel.follow));if(panel.follow)paint()});
   track.setAttribute('aria-pressed','true');track.title='跟随当前步骤移动视图';
   const actions=el('div','boardTools');
   const replayFoot=el('div','replayFoot'),progressInput=el('input');progressInput.type='range';progressInput.min='0';
   progressInput.setAttribute('aria-label','回放进度');
   const goPlay=button('暂停',null,()=>{if(panel.timer){clearTimeout(panel.timer);panel.timer=null;goPlay.textContent='播放'}else{if(panel.position>=panel.frames.length-1)panel.position=-1;step()}});
   const rb=button('退出',null,()=>endReplay());
   replayFoot.append(goPlay,progressInput,rb);replayFoot.hidden=true;
   progressInput.oninput=()=>{clearTimeout(panel.timer);panel.timer=null;goPlay.textContent='播放';panel.position=Number(progressInput.value);paint()};
   nav.append(badge);if(!mobile&&pick)nav.append(pick);else nav.append(el('span','grow'));nav.append(play,expand);if(mobile)nav.append(fold);
   toolbar.append(tabs,legend,track);
   const meta=el('div','boardFooter');meta.append(meter,actions);
   wrap.append(nav,message,progress,toolbar,frame,team,log,replayFoot,controls,meta);
   parent.replaceChildren(wrap);
   let ro,raf;
   function dispose(){clearTimeout(panel.timer);ro?.disconnect();cancelAnimationFrame(raf);receipt.dispose()}
   panel={wrap,id:r.id,follow:true,run:r,view:'map',pick,t,position:-1,paint,controls,dispose};
   panels.set(parent,panel);
   const receipt=Team.observe(panel);
   function switchView(view,redraw=true){
    panel.view=view;log.hidden=view!=='log';team.hidden=view!=='team';
    frame.hidden=legend.hidden=track.hidden=view!=='map';
    for(const [btn,which] of [[mapBtn,'map'],[teamBtn,'team'],[logBtn,'log']])btn.setAttribute('aria-pressed',String(view===which));
    if(redraw)paint()
   }
   function startTracking(){
    if(!panel.follow)return;
    panel.follow=false;track.setAttribute('aria-pressed','false')
   }
   frame.addEventListener('wheel',startTracking,{passive:true});
   frame.addEventListener('touchmove',startTracking,{passive:true});
   function endReplay(){
    clearTimeout(panel.timer);panel.timer=null;panel.position=-1;replayFoot.hidden=true;
    play.textContent='回放';controls.hidden=false;toolbar.hidden=false;paint()
   }
   function step(){
    if(!wrap.isConnected){dispose();return}
    panel.position++;goPlay.textContent='暂停';paint();
    if(panel.position===panel.frames.length-1){panel.timer=null;goPlay.textContent='重播';return}
    panel.timer=setTimeout(step,panel.frames[panel.position].major?1650:1100)
   }
   function runReplay(){
    if(panel.position>=0){endReplay();return}
    panel.frames=frames(panel.run);if(!panel.frames.length)return;
    switchView('map',false);wrap.classList.remove('folded');panel.follow=true;track.setAttribute('aria-pressed','true');
    controls.hidden=true;toolbar.hidden=true;play.textContent='实时';replayFoot.hidden=false;
    progressInput.max=String(panel.frames.length-1);step()
   }
   function paint(){
    const replay=panel.position>=0,actual=panel.run;
    const shot=replay?panel.frames[panel.position]:null;
    const run=shot?shot.frame:actual;
    if(!wrap.isConnected)return;
    const c=run.nodes.filter(x=>x.state==='passed').length,total=run.nodes.length;
    const attention=run.nodes.some(back)?'revise':run.nodes.some(n=>n.state==='checking')?'checking':run.state;
    wrap.dataset.phase=attention;wrap.classList.toggle('inReplay',replay);
    badge.textContent=replay?'历史回放':(run.mode==='mock'?'模拟':'真实')+(run.state==='running'?' · 实时':' · '+lookup(run.state));
    if(replay)progressInput.value=String(panel.position);
    const desc=overview(run);if(live.textContent!==desc)live.textContent=desc;live.title=desc;
    number.textContent=total?c+' / '+total:run.state==='running'?'规划中':'';
    progress.max=total||1;progress.value=c;
    play.hidden=actual.state==='running'||!actual.events.some(x=>x.phase==='working');
    meter.textContent=(replay?'回放 · '+new Date(shot.at*1000).toLocaleTimeString('zh-CN',{hour12:false}):
      fmt(run.incoming+run.outgoing)+' tokens · '+(run.mode==='mock'?'模拟':'估算')+' $'+Number(run.cost).toFixed(6));
    if(!replay){
     log.replaceChildren();
     for(const e of [...run.events].reverse()){
      const item=el('div','boardEvent');
      item.append(el('time','',new Date(e.at*1000).toLocaleTimeString('zh-CN',{hour12:false})),
        el('span','',(e.node==null?'':'#'+(e.node+1)+' · ')+e.event));log.append(item)
     }
    }
    if(!replay&&run.monitor){
     const blocked=run.monitor.blocked;
     if(blocked&&!panel.wasBlocked&&panel.view==='map')switchView('team',false);
     panel.wasBlocked=blocked;
     if(panel.view==='team')Team.render(team,actual);
     if(blocked&&actual.mode==='hybrid'&&!actual.incoming&&!actual.outgoing)meter.textContent='用量与费用未返回';
     else if(actual.mode==='hybrid'&&run.monitor.rows.some(x=>x.status==='failed'&&(x.cost==null||x.usage_source==='仅有部分用量')))meter.textContent+=' · 部分用量未知';
     requestAnimationFrame(receipt.seen)
    }
    if(panel.view!=='map')return;
    const width=frame.clientWidth||300;
    const geom=render(map,run,{small:true,width,pick:(i,k)=>open(panel.t,i,k)});
    let focus=map.querySelector('.revise.hot,.checking.hot')||map.querySelector('.hot');
    if(!focus&&['pending','delivered','done'].includes(run.state))focus=map.querySelector('.end');
    if(!focus)focus=map.querySelector('.blocked,.external,.attention');
    if(panel.follow&&focus){
     cancelAnimationFrame(raf);
     raf=requestAnimationFrame(()=>{
      if(!focus.isConnected||frame.hidden)return;
      const p=focus.getBoundingClientRect(),v=frame.getBoundingClientRect();
      const pres=focus.classList.contains('judge')&&!map.classList.contains('stackedBranches')?105:35;
      const y=p.top-v.top,x=p.left-v.left;
      let sy=frame.scrollTop,sx=frame.scrollLeft;
      if(y<pres||y+p.height>v.height-12)sy+=y-(v.height-p.height)*.5;
      if(x<0||x+p.width>v.width)sx+=x-(v.width-p.width)*.5;
      if(geom.w<=v.width+2)sx=0;
      frame.scrollTo({top:sy,left:sx,behavior:motion.matches?'instant':'smooth'})
     })
    }
   }
   switchView(r.monitor&&(Team.direct||t.source==='mcp'||t.source==='api'||r.monitor.blocked)?'team':'map',false);
   ro=new ResizeObserver(()=>{if(!wrap.isConnected){dispose();return}if(frame.clientWidth&&panel.width!==frame.clientWidth){panel.width=frame.clientWidth;paint()}});
   ro.observe(frame);
  }
  panel.t=t;panel.run=r;
  if(panel.pick&&pick&&panel.pick!==pick&&panel.pick.children.length!==pick.children.length){
   panel.pick.replaceChildren(...Array.from(pick.options,x=>x.cloneNode(true)));panel.pick.value=t.id;
   panel.pick.onchange=()=>{pick.value=panel.pick.value;pick.onchange()}
  }
  panel.controls.replaceChildren();
  if(!mobile)strip(r,panel.controls);
  if(panel.position>=0&&r.state==='running'){clearTimeout(panel.timer);panel.position=-1;panel.wrap.querySelector('.replayFoot').hidden=true;panel.wrap.querySelector('.boardToolbar').hidden=false;panel.controls.hidden=false}
  panel.paint()
 }
 let activeId='',cache,recordVersion;
 function release(parent){
  panels.get(parent)?.dispose();panels.delete(parent)
 }
 function mobile(){
  const host=$('phoneWorkflow'),t=Team.current();
  if(Reader.active||!t||t.engine!=='flow'||!shortView.matches||Panels.visible()||root.classList.contains('writing')){
   host.hidden=true;return
  }
  if(cache&&cache.r.id===t.id){
   host.hidden=false;dock(host,cache.r,t,null,()=>{},Flow.open,true)
  }
 }
 function changed(){
  cache=null;activeId='';recordVersion=null;
  const host=$('phoneWorkflow');host.hidden=true;release(host);host.replaceChildren();
  root.classList.remove('watchFlow')
 }
 function loaded(){
  const t=Team.current();
  if(t?.engine!=='flow'){
   if(activeId)changed();
   return
  }
  root.classList.add('watchFlow');
  if(t.id!==activeId){
   activeId=t.id;
   if(!Reader.active&&!shortView.matches&&!Panels.visible()&&!dialog.open&&!root.classList.contains('open'))Panels.open('trace',Team.focusId(room))
  }
  if(t.workflow){
   cache={r:t.workflow};recordVersion=t.version;mobile()
  }else if(shortView.matches&&recordVersion!==t.version){
   recordVersion=t.version;
   api('flow_get',{tid:t.id}).then(r=>{if(activeId===r.id){cache={r};mobile()}}).catch(error)
  }
 }
 shortView.addEventListener('change',()=>{if(!Reader.active&&!shortView.matches&&activeId&&!Panels.visible()&&!dialog.open)Panels.open('trace');mobile()});
 return {render,dock,loaded,changed,release,mobile,overview,frames}
})();

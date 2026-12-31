'use strict';
// A turn is a view over an existing conversation. Switching views never sends a message.
const Reader=(()=>{
 const host=$('messages');
 let layout=sessionStorage.getItem('hybrid.reader')==='columns'?'columns':'pair';
 let classic=false,turn=null,pinned='',receipt=null,stage=null;
 const places=new Map();
 function leave(){
  receipt?.dispose();receipt=null;turn=null;classic=false;pinned='';places.clear();
  root.classList.remove('reading')
 }
 function toggleClassic(){
  const old=classic;
  classic=!old;
  return load().catch(e=>{classic=old;error(e)})
 }
 function control(text,key,fn,css=''){
  const b=button(text,key,fn,css);
  b.type='button';return b
 }
 function tool(title,key,fn){
  const b=control('',key,fn,'readIcon');
  b.title=title;b.setAttribute('aria-label',title);return b
 }
 function pick(label,options,value,change,cls){
  const select=el('select',cls);
  select.setAttribute('aria-label',label);
  for(const [key,title] of options){
   const o=el('option','',title);o.value=key;select.append(o)
  }
  select.value=value;
  select.title=select.selectedOptions[0]?.text||label;
  select.onchange=()=>change(select.value);
  return select
 }
 function toggle(text,key,selected,fn){
  const b=control(text,key,fn);
  b.setAttribute('aria-pressed',String(selected));return b
 }
 function caption(text){
  return (text||'').split(/\r?\n/,1)[0].replace(/^#+\s*/,'').trim().slice(0,56)||'未命名任务'
 }
 function name(model,tier=''){
  return [tier&&tier!==model&&tier!=='unknown'&&tier!=='mock'?tier:'',Team.names[model]||model].filter(Boolean).join(' · ')
 }
 function status(row){
  return ({pass:'审查完成',revise:'退回修改',uncertain:'待确认',running:'进行中',failed:'失败',
   unknown:'结果未知',done:'完成',working:'本机执行中'})[row.result||row.status]||''
 }
 function entry(t,field,who,title){
  return {key:field,field,who,title,text:t[field]||'',length:t[field+'_length'],
   recap:field==='reply'?t.recap:null}
 }
 function records(t){
  const rows=t.workflow?.monitor?.rows||[];
  const question=entry(t,'task','我','本轮问题');
  const final=entry(t,'reply',t.workflow?name(t.summary_by)||'Hybrid':name(t.model,t.tier)||'Hybrid',
   t.workflow?(t.status==='done'?'交付稿':'本轮进展'):'回答');
  const docs=[question],pairs=[];
  for(const row of rows){
   if(row===rows.at(-1)&&row.role==='summary'&&t.status==='done'){
    final.who=row.model;final.recap=row.recap||final.recap;continue
   }
   const revision=row.revision||0,cycle=row.cycle||0;
   const title=({execute:revision?'修订稿':'初稿',review:revision?'复审':'初审',plan:'规划',summary:'汇总',local:'本机记录'})[row.role];
   const doc={key:'s'+row.seq,field:'item',seq:row.seq,who:name(row.model,row.tier),title,
    text:row.text||'',length:row.text_length,state:status(row),review:row.role==='review',recap:row.recap};
   docs.push(doc);
   if(row.role!=='execute'&&row.role!=='review')continue;
   const node=t.workflow.nodes[row.node];
   const group=row.node+'/'+cycle;
   doc.step='步骤 '+(row.node+1)+' · 分派 '+(cycle+1);
   // A retry or a subsequent reassignment must never inherit a previous verdict.
   let pair=doc.review&&pairs.findLast(p=>p.group===group&&p.revision===revision&&p.left);
   if(!pair||pair.right){
    const match={group,revision,node,cycle,index:row.node};
    if(pair?.left)match.left=pair.left;
    pairs.push(match);pair=match
   }
   if(doc.review)pair.right=doc;else pair.left=doc;
  }
  if(t.unverified)docs.push(entry(t,'unverified','待核对','未通过校验的原稿'));
  if(!t.workflow&&t.status==='running'){
   final.stream=true;final.text=t.partial||'';final.length=0;final.state='正在生成'
  }
  docs.push(final);
  const latest=pairs.findLast(p=>p.node&&p.node.cycle===p.cycle&&p.node.revision===p.revision);
  const chosen=docs.find(d=>d.key===pinned)||latest?.right||latest?.left||final;
  const pair=pairs.findLast(p=>p.right===chosen||p.left===chosen);
  return {question,final,docs,pairs,chosen,pair,latest}
 }
 function fetchText(t,doc,extra){
  return api('read_text',{room,tid:t.id,version:t.version||'',field:doc.field,seq:doc.seq||'',...extra})
 }
 async function copy(t,doc){
  try{
   const text=doc.length?(await fetchText(t,doc,{whole:'1'})).text:doc.text;
   await Rich.copy(text)
  }catch(e){error(e)}
 }
 function summaryView(recap,mode){
  const section=el('div','readBrief');
  if(recap.title)section.append(el('h3','',recap.title));
  section.append(el('b','',mode==='mock'?'模拟摘要':'核心摘要'),el('p','',recap.summary));
  for(const [heading,items] of [['关键结论',recap.key_findings],['待解决问题',recap.open_questions]]){
   if(!items?.length)continue;
   section.append(el('b','',heading));
   const list=el('ul');
   for(const text of items)list.append(el('li','',text));
   section.append(list)
  }
  return section
 }
 function pane(t,doc,other){
  const box=el('section','readPane'+(other?' readAside':''));
  box.dataset.key=doc.key;
  const header=el('div','readHeading');
  const who=el('strong','',doc.who);
  who.title=doc.who;
  header.append(who,el('span','readRole',doc.title));
  if(doc.state)header.append(el('span','readState',doc.state));
  const canSummarize=!!(doc.recap?.summary&&doc.text&&!doc.stream);
  const switcher=control('',null,()=>{
   const wasShort=pos.short;
   pos[wasShort?'summaryY':'y']=scroll.scrollTop;
   pos.short=!wasShort;
   show()
  },'readToggle');
  if(canSummarize)header.append(switcher);
  if(doc.text&&!doc.stream)header.append(tool('复制'+doc.title+'全文','copy',()=>copy(t,doc)));
  const scroll=el('div','readText');
  scroll.setAttribute('aria-label',doc.who+' · '+doc.title);
  const content=el('div','reply');
  scroll.append(content);
  const footer=el('div','readPages');
  box.append(header,scroll,footer);
  const pos=places.get(doc.key)||{page:0,y:0,summaryY:0};
  if(canSummarize&&pos.short===undefined)pos.short=(doc.length||doc.text.length)>500;
  places.set(doc.key,pos);
  scroll.onscroll=()=>{if(scroll.isConnected)pos[box.dataset.display==='summary'?'summaryY':'y']=scroll.scrollTop};
  function paint({text,count,page}){
   content.replaceChildren();footer.replaceChildren();
   if(doc.stream){
    const stream=el('div','streamText',text||'正在等待模型回复…');
    stream.id='streamText';content.append(stream)
   }else if(!text){
    content.append(el('p','readEmpty',doc.hint||doc.state||'等待回复'))
   }else if(doc.field==='task'||doc.field==='unverified'){
    content.append(el('div','readPlain',text))
   }else Rich.format(content,text);
   if(count>1){
    const jump=pick('选择'+doc.title+'页码',Array.from({length:count},(_,i)=>[i,'第 '+(i+1)+' / '+count+' 页']),
     page,n=>loadPage(+n,0),'readPagePick');
    const prev=tool('上一页','left',()=>loadPage(page-1,0));
    const next=tool('下一页','right',()=>loadPage(page+1,0));
    prev.disabled=page===0;next.disabled=page===count-1;
    footer.append(prev,jump,next)
   }
   footer.hidden=count<2;
   scroll.scrollTop=pos.y;
   if(box.isConnected&&layout==='pair')linkTopics(box.parentElement)
  }
  let call=0;
  async function loadPage(page,y){
   const request=++call;
   if(!content.childElementCount)content.append(el('p','readEmpty','正在读取…'));
   try{
    const data=await fetchText(t,doc,{page});
    if(!box.isConnected||call!==request)return;
    pos.page=page;pos.y=y;paint(data);Studio.rendered()
   }catch(e){
    if(!box.isConnected||call!==request)return;
    content.replaceChildren(el('p','readEmpty',e.message),control('重新读取','retry',()=>load().then(draw).catch(error)))
   }
  }
  function show(){
   ++call;
   const short=canSummarize&&pos.short;
   box.dataset.display=short?'summary':'body';
   switcher.textContent=short?'原文':'摘要';
   switcher.title=short?'查看完整原文':'查看本次摘要';
   switcher.setAttribute('aria-label',switcher.title);
   content.replaceChildren();footer.hidden=true;
   if(short){
    content.append(summaryView(doc.recap,t.mode));
    scroll.scrollTop=pos.summaryY
   }else if(doc.length){
    loadPage(doc.field==='reply'&&t.status==='running'?0:pos.page,pos.y)
   }else paint({text:doc.text||'',page:0,count:1});
   if(box.isConnected){
    if(layout==='pair')linkTopics(box.parentElement);
    Studio.rendered()
   }
  }
  show();
  return box
 }
 function pending(pair,review){
  const n=pair.node;
  const waiting=review&&n?.state==='external';
  const current=n?.cycle===pair.cycle&&n?.revision===pair.revision;
  const hint=!current?'此版本没有对应记录':waiting?'等待 '+n.reviewer+' 复核':
   n?.state==='blocked'?n.note||'本步骤受阻':n?.state==='cancelled'?'本步骤已取消':
   n?.state==='passed'?'此版本没有对应记录':review?'交稿后显示审查意见':'正在等待执行记录';
  return {key:review?'await-review':'await-work',who:review?n?.reviewer||'审查':'执行',
   title:review?'审查意见':'正文',hint}
 }
 function choose(key){
  pinned=key;draw()
 }
 function linkTopics(grid){
  // Offer only headings that occur once on each visible page. Never infer a match by position.
  const strip=grid.previousElementSibling;
  if(!strip?.classList.contains('readTopics'))return;
  const outlines=Array.from(grid.querySelectorAll('.readPane'),pane=>{
   const heads=new Map();
   for(const h of pane.querySelectorAll('.readText :is(h3,h4,h5)')){
    const label=h.textContent.trim().replace(/^(?:\d+[.、)]|[一二三四五六七八九十]+、)\s*/,'');
    if(label&&label.length<=24)heads.set(label,heads.has(label)?null:h)
   }
   return heads
  });
  strip.replaceChildren();
  if(outlines.length===2&&!grid.querySelector('[data-display=summary]')){
   for(const [label,left] of outlines[0]){
    const right=outlines[1].get(label);
    if(!left||!right)continue;
    const go=control(label,null,()=>{
     for(const b of strip.children)b.setAttribute('aria-pressed',String(b===go));
     for(const heading of [left,right]){
      const scroll=heading.closest('.readText');
      scroll.scrollTop+=heading.getBoundingClientRect().top-scroll.getBoundingClientRect().top-8
     }
    });
    strip.append(go)
   }
  }
  strip.hidden=strip.childElementCount<2
 }
 const pairKey=p=>(p.right||p.left).key;
 function compare(grid,bar,m){
  const groups=new Map();
  for(const p of m.pairs){
   if(!groups.has(p.group))groups.set(p.group,[]);
   groups.get(p.group).push(p)
  }
  const focus=m.pair||m.latest||m.pairs.at(-1);
  if(focus){
   if(groups.size>1){
    const items=Array.from(groups,([key,list])=>{
     const p=list[0];
     const step=turn.workflow.nodes.length>1?'步骤 '+(p.index+1)+' · ':'';
     return [key,step+'第 '+(p.cycle+1)+' 次分派']
    });
    bar.append(pick('选择步骤和分派',items,focus.group,g=>choose(pairKey(groups.get(g).at(-1))),'readGroup'))
   }
   const buttons=el('div','readVersions');
   const group=groups.get(focus.group);
   for(const [i,p] of group.entries()){
    const text=p.revision?'修订与复审':'初稿与初审';
    const suffix=group.filter(x=>x.revision===p.revision).length>1?' '+(i+1):'';
    buttons.append(toggle(text+suffix,null,m.pair===p,()=>choose(pairKey(p))))
   }
   if(!m.pair&&m.chosen!==m.question&&m.chosen!==m.final){
    buttons.append(toggle(m.chosen.title,null,true,()=>choose(m.chosen.key)))
   }
   buttons.append(toggle(m.final.title,null,!m.pair&&(m.chosen===m.question||m.chosen===m.final),()=>choose(m.final.key)));
   bar.append(buttons)
  }
  const first=m.pair?m.pair.left||pending(m.pair,false):m.question;
  const second=m.pair?m.pair.right||pending(m.pair,true):m.chosen===m.question?m.final:m.chosen;
  grid.append(pane(turn,first,false),pane(turn,second,true))
 }
 function columns(grid,bar,m){
  const rounds=el('div','readRail readHistory'),timeline=el('div','readRail readSteps');
  const heading=(key,title)=>{const h=el('h3','',title);h.prepend(icon(key));return h};
  rounds.append(heading('clock','对话轮次'));
  timeline.append(heading('route','执行明细'));
  for(let i=turns.length-1;i>=0;i--){
   const item=turns[i],title=caption(item.task);
   const b=toggle('',null,item.id===turn.id,()=>Team.select(item.id));
   b.append(el('small','','第 '+(i+1)+' 轮'),el('span','',title));b.title=title;rounds.append(b)
  }
  const options=[];
  for(const doc of m.docs){
   const b=toggle('',null,m.chosen===doc,()=>choose(doc.key));
   const txt=doc.title+' · '+doc.who;
   const step=[doc.step||doc.state,doc.recap?.title].filter(Boolean).join(' · ');
   b.append(el('span','',txt));if(step)b.append(el('small','',step));
   b.title=txt+(step?'　'+step:'');timeline.append(b);options.push([doc.key,b.title])
  }
  bar.append(pick('选择本轮记录',options,m.chosen.key,choose,'readRecord'));
  grid.append(rounds,pane(turn,m.chosen,false),timeline)
 }
 async function openActions(t,anchor){
  const id=room;
  try{
   const full=(await api('detail',{view:'turn',tid:t.id})).turns[0];
   if(!anchor.isConnected||id!==room||t.id!==turn?.id||t.version!==full.version)return;
   const add=popupAt(anchor,'top-end');
   add('复制问题','','copy',()=>Rich.copy(full.task));
   if(full.reply){
    add('复制本轮回复','','copy',()=>Rich.copy(full.reply));
    add('下载本轮回复','','save',()=>Rich.download('Hybrid.md',full.reply));
    add('打开到画布','','canvas',()=>Panels.importText(full.reply))
   }
   add('展开完整对话','包括之前的所有轮次','list',toggleClassic)
  }catch(e){error(e)}
 }
 function draw(){
  if(!turn)return;
  const t=turn,m=records(t);
  const top=el('div','readTop'),bar=el('div','readOptions'),grid=el('div','readGrid'),foot=el('div','readFoot');
  const roundList=turns.map((v,i)=>[v.id,'第 '+(i+1)+' 轮 · '+caption(v.task)]).reverse();
  const roundSelect=pick('选择对话轮次',roundList,t.id,id=>Team.select(id),'readRound');
  const tabs=el('div','readSwitch');
  tabs.setAttribute('role','group');tabs.setAttribute('aria-label','阅读布局');
  for(const [key,title] of [['pair','双栏对照'],['columns','三栏阅读']]){
   const b=toggle(title,key,layout===key,()=>{
    if(key===layout)return;
    layout=key;sessionStorage.setItem('hybrid.reader',key);
    draw();requestAnimationFrame(()=>$(key+'View')?.focus({preventScroll:true}))
   });
   b.id=key+'View';tabs.append(b)
  }
  top.append(roundSelect,tabs);
  if(layout==='pair')compare(grid,bar,m);else columns(grid,bar,m);
  bar.hidden=!bar.childElementCount;
  const info=el('span','readInfo',label(t)||'');
  if(t.tokens)info.append(el('span','',' · '+fmt(t.tokens)+' tokens'));
  foot.append(info);
  const usageButton=contextButton(t);
  if(usageButton)foot.append(usageButton);
  if(t!==turns.at(-1))foot.append(control('最新一轮',null,()=>Team.select(turns.at(-1).id)));
  if(t.workflow)foot.append(control('流程图','branch',()=>Flow.open(t)));
  foot.append(control(t.workflow?'执行明细':'运行记录','activity',()=>Panels.open('trace',t.id),'readDetails'));
  const actions=tool('本轮操作','more',e=>openActions(t,e.currentTarget));foot.append(actions);
  receipt?.dispose();receipt=null;
  const topics=el('div','readTopics');
  topics.hidden=true;
  host.dataset.layout=layout;host.dataset.tid=t.id;host.replaceChildren(top,bar,topics,grid,foot);
  if(layout==='pair')linkTopics(grid);
  stage=grid;
  if(t.workflow){
   receipt=Team.observe({run:t.workflow,wrap:grid,view:layout,position:-1,reader:true});
   requestAnimationFrame(receipt.seen)
  }
  for(const s of grid.querySelectorAll('.readRail [aria-pressed=true]'))s.scrollIntoView({block:'nearest'});
  for(const box of grid.querySelectorAll('.readPane')){
   const pos=places.get(box.dataset.key);
   box.querySelector('.readText').scrollTop=(box.dataset.display==='summary'?pos.summaryY:pos.y)||0
  }
  if(t.status==='running'&&!t.workflow)Studio.partial()
 }
 function render(msg,t){
  if(classic||!t||t.edit||t.canvas||t.confirm_chain){
   receipt?.dispose();receipt=null;turn=null;stage=null;
   root.classList.remove('reading');delete msg.dataset.layout;delete msg.dataset.tid;
   return false
  }
  root.classList.add('reading');$('latest').hidden=true;
  if(turn?.id!==t.id){places.clear();pinned=''}
  else if(stage?.isConnected&&turn.version===t.version&&turn.status===t.status&&
          turn.progress===t.progress&&turn.stopping===t.stopping&&turn.bookmarked===t.bookmarked&&
          host.querySelector('.readRound')?.options.length===turns.length)return true;
  turn=t;draw();return true
 }
 return {render,leave,toggleClassic,get classic(){return classic},get active(){return !!turn}}
})();

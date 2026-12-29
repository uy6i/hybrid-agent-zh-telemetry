'use strict';
let prefs={send:'enter',allow_real:true},connections=[],prefsReady=false,anchorNode=null,detachPopup;
const activeAPI=()=>connections.find(c=>c.id===prefs.active);
function usePrefs(data){
 const previous=activeAPI()?.revision;
 prefs=data.prefs;connections=data.connections;
 if(!prefsReady)profile=prefs.profile;
 if(previous!==activeAPI()?.revision){model='';mode='mock'}
 if(!prefs.allow_real)mode='mock';
 if(prefs.readonly&&edit){creating=false;edit='';$('input').value='';toast('已开启只读，未提交的编辑已取消')}
 prefsReady=true;
 root.classList.toggle('dark',prefs.theme==='dark');theme();
 $('connected').textContent=activeAPI()?.name||'原有配置';
 $('connected').title=activeAPI()?.url||'使用项目原有模型池';
}
function closePopup(){
 if(detachPopup)detachPopup();
 detachPopup=null;
 if(anchorNode)anchorNode.setAttribute('aria-expanded','false');
 anchorNode=null;$('popup').hidden=true
}
function popupAt(anchor,placement){
 const same=anchorNode===anchor;
 closePopup();
 if(same)return ()=>{};
 const pop=$('popup'), {autoUpdate,computePosition,flip,shift,offset}=FloatingUIDOM;
 anchorNode=anchor;anchor.setAttribute('aria-expanded','true');
 pop.replaceChildren();pop.style.visibility='hidden';pop.hidden=false;pop.className=placement==='top-start'?'accountPop':'';
 const position=async()=>{
   if(!anchor.isConnected){closePopup();return}
   const {x,y}=await computePosition(anchor,pop,{placement,strategy:'fixed',
    middleware:[offset(6),flip({padding:9}),shift({padding:9,crossAxis:true})]});
   if(anchorNode===anchor){
     pop.style.left=x+'px';pop.style.top=y+'px';
     if(pop.style.visibility==='hidden'){
       pop.style.visibility='visible';
       pop.querySelector('button')?.focus({preventScroll:true})
     }
   }
 };
 requestAnimationFrame(()=>{
   if(anchorNode!==anchor)return;
   detachPopup=autoUpdate(anchor,pop,position);
 });
 return (title,desc,key,fn)=>{
   const b=button(title,key,()=>{closePopup();fn()},'popItem');
   b.setAttribute('role','menuitem');if(desc)b.title=desc;pop.append(b);return b
 }
}
document.addEventListener('pointerdown',e=>{
 if(anchorNode&&!anchorNode.contains(e.target)&&!$('popup').contains(e.target))closePopup()
});
document.addEventListener('keydown',e=>{
 if(!anchorNode)return;
 if(e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();anchorNode.focus();closePopup();return}
 if(e.key==='Tab'){closePopup();return}
 if(['ArrowUp','ArrowDown'].includes(e.key)){
  e.preventDefault();const items=[...$('popup').querySelectorAll('button')];
  items[(items.indexOf(document.activeElement)+(e.key==='ArrowDown'?1:-1)+items.length)%items.length]?.focus()
 }
},true);
function accountMenu(anchor){
 const add=popupAt(anchor,'top-start');
 if(!anchorNode)return;
 const head=el('div','popTitle','本地工作台');
 head.append(el('small','',activeAPI()?.name||'原有配置'));$('popup').append(head);
 add('用量统计','','chart',showStats);
 add('切换 API','','plug',apiPanel);
 add('全局设置','','settings',globalPanel);
 $('popup').append(el('hr'));
 add('工作台偏好','','sliders',()=>Studio.preferences());
 add('键盘快捷键','','keyboard',()=>Studio.shortcuts());
 add('使用帮助','','help',showHelp)
}
function notice(msg,kind=''){
 let out=$('configNotice');
 if(!out){out=el('div');out.id='configNotice';body.append(out)}
 out.className='notice '+kind;out.textContent=msg;out.scrollIntoView({block:'nearest'})
}
function failure(e){if(dialog.open)notice(e.message,'error');else error(e)}
async function apply(op,values){
 const data=await api(op,values);
 usePrefs(data);await refresh();
 if(room)await load()
}
async function savePrefs(next){
 const form={...next};
 for(const key of ['allow_real','readonly','escalate'])form[key]=next[key]?'1':'0';
 await apply('save_prefs',form)
}
function field(parent,title,value='',type='text',placeholder=''){
 const label=el('label','field',title),i=el('input');i.type=type;i.value=value;i.placeholder=placeholder;
 i.autocomplete='off';i.spellcheck=false;if(type==='number'){i.min='0';i.step='any'}
 label.append(i);parent.append(label);return i
}
function selectField(parent,title,options,value){
 const label=el('label','field',title),s=el('select');
 for(const [id,name] of options){const o=el('option','',name);o.value=id;s.append(o)}
 s.value=value;label.append(s);parent.append(label);return s
}
function globalPanel(){
 modal('全局设置');dialog.className='config';
 const main=el('div','fields');body.append(main);
 const appearance=selectField(main,'外观',[['light','浅色'],['dark','深色']],prefs.theme);
 const shortcut=selectField(main,'发送快捷键',[['enter','Enter'],['ctrl','Ctrl / ⌘ + Enter']],prefs.send);
 const route=selectField(main,'默认业务线',[['experiment','通用分析'],['creative','创作写作']],prefs.profile);
 body.append(el('p','','用量由 API 服务商管理。工作台仅统计消耗和估算费用。'));
 const next={...prefs};
 function toggle(label,sub,key){
  const wrap=el('label','prefRow'),desc=el('div','',label),i=el('input');i.type='checkbox';i.checked=prefs[key];
  i.onchange=()=>next[key]=i.checked;desc.append(el('small','',sub));wrap.append(desc,i);body.append(wrap)
 }
 toggle('自动升档与重试','关闭后，质量未达标时停止本轮。','escalate');
 toggle('允许真实模型调用','开启仅允许切换到真实模式，默认仍使用模拟。','allow_real');
 toggle('项目文件只读','禁止网页编辑、保存和撤销，仍可添加只读附件。','readonly');
 body.append(el('p','','设置适用于本机所有网页分区。完全访问只对当前项目页面生效。'));
 body.append(button('保存设置',null,async()=>{
  try{
   await savePrefs({...next,theme:appearance.value,profile:route.value,send:shortcut.value});
   profile=prefs.profile;updateTools();dialog.close();toast('设置已保存')
  }catch(e){failure(e)}
 },'primary'))
}
function apiPanel(){
 modal('切换 API');dialog.className='config';
 body.append(el('p','','选择后对所有分区的新请求生效。切换连接会回到模拟模式，旧对话不会自动转发给新服务。'));
 const addRow=(id,label,desc,item)=>{
  const active=prefs.active===id;
  const box=el('div','apiRow');
  const pick=button('',active?'check':'plug',async()=>{
   if(active){dialog.close();return}
   try{await apply('activate',{id});dialog.close();toast('已选择 '+label+'，当前为模拟模式')}catch(e){failure(e)}
  },'option'+(active?' selected':''));
  const text=el('span','',label);text.append(el('small','',desc));pick.append(text);box.append(pick);
  if(item){const editBtn=button('编辑','pen',()=>connectionEditor(item));box.append(editBtn)}
  body.append(box)
 };
 addRow('','原有配置','使用本机模型池和已有凭据');
 for(const c of connections)addRow(c.id,c.name,c.url+' · '+c.models.length+' 个模型',c);
 body.append(button('添加 API','plus',()=>connectionEditor(),'primary'))
}
function connectionEditor(item){
 modal(item?'编辑 API':'添加 API');dialog.className='config wide';
 const form=el('div','fields');body.append(form);
 const name=field(form,'连接名称',item?.name,'text','例如：我的中转站');
 const protocol=selectField(form,'接口协议',[['openai','OpenAI 兼容'],['anthropic','Anthropic 原生']],item?.protocol||'openai');
 const url=field(body,'API 基础地址',item?.url,'url','https://api.openai.com/v1');
 protocol.onchange=()=>url.placeholder=protocol.value==='anthropic'?'https://api.anthropic.com':'https://api.openai.com/v1';
 protocol.onchange();
 const key=field(body,'API 密钥','','password',item?'留空保留密钥，改地址或协议必须重填':'仅填写密钥，无需 Bearer');
 key.autocomplete='new-password';
 body.append(el('p','','密钥由 Windows 当前账户加密保存。请核实地址后再获取列表或发送测试。'));
 const rows=el('div','modelsBox'),records=[];
 function addModel(m={}){
  const card=el('div','modelCard'),line=el('div','modelLine');
  const id=field(line,'模型 ID',m.id,'text','服务商提供的完整 ID');
  const tier=selectField(line,'档位',[['T1','T1'],['T2','T2'],['T3','T3']],m.tier||'T1');
  card.append(line);
  const adv=el('details');adv.open=!!item;
  adv.append(el('summary','','窗口和价格 · 未填价格按 0 估算'));
  const grid=el('div','fields');adv.append(grid);
  const windowSize=field(grid,'上下文窗口（Token）',m.window||128000,'number');
  const output=field(grid,'接口声明的最大输出（可选）',m.output||'','number','Anthropic 接口需要');
  const cliff=field(grid,'加价阈值（Token）',m.cliff||'','number','默认等于窗口');
  const priceIn=field(grid,'输入美元 / 百万 Token',m.price_in??0,'number');
  const priceOut=field(grid,'输出美元 / 百万 Token',m.price_out??0,'number');
  const record=()=>({id:id.value.trim(),tier:tier.value,window:windowSize.value,output:output.value,cliff:cliff.value,price_in:priceIn.value,price_out:priceOut.value});
  records.push(record);
  line.append(button('移除',null,()=>{records.splice(records.indexOf(record),1);card.remove()}));
  card.append(adv);rows.append(card)
 }
 const params=()=>({id:item?.id||'',revision:item?.revision||'',name:name.value.trim(),protocol:protocol.value,url:url.value.trim(),key:key.value.trim(),models:JSON.stringify(records.map(r=>r()))});
 const tools=el('div','actions'),found=el('div','modelList');body.append(tools,found,rows);
 for(const m of item?.models||[{}])addModel(m);
 tools.append(button('手动添加模型','plus',()=>addModel()),button('获取模型列表','retry',async e=>{
  const trigger=e.currentTarget;trigger.disabled=true;found.replaceChildren(el('small','','正在获取…'));
  try{
   const result=await api('discover',params());found.replaceChildren();
   const s=selectField(found,'选择模型',result.ids.map(x=>[x,x]),result.ids[0]);
   found.append(button('添加',null,()=>{
    if(records.some(r=>r().id===s.value))return;
    const blank=rows.querySelector('.modelLine input');
    if(blank&&!blank.value.trim())blank.value=s.value;else addModel({id:s.value})
   },'outline'))
  }catch(err){found.replaceChildren(el('small','error',err.message))}
  finally{trigger.disabled=false}
 }));
 body.append(el('p','','模型列表可访问不代表模型可用。测试仅请求第一个模型一次，可能计费。'));
 const foot=el('div','actions configFoot');
 if(item)foot.append(button('删除连接',null,()=>ask('删除连接','本机将移除此连接及其密钥。已有对话保留，未完成的修订需要原连接。','确认删除',async()=>{
  try{await apply('remove_connection',{id:item.id});apiPanel()}catch(e){failure(e)}
 }),'error'));
 const test=button('测试模型',null,async()=>{
  if(!confirm('向 '+url.value+' 发送一次短消息测试第一个模型，可能计费。继续吗？'))return;
  test.disabled=true;
  try{await api('probe',params());notice('模型已响应。工作流的结构化输出还需实际使用时验证。')}
  catch(e){failure(e)}finally{test.disabled=false}
 },'outline');
 const save=button('保存并使用',null,async()=>{
  save.disabled=true;
  try{await apply('save_connection',params());key.value='';dialog.close();toast('已保存，新连接默认使用模拟模式')}
  catch(e){failure(e)}finally{save.disabled=false}
 },'primary');
 foot.append(button('返回',null,apiPanel),test,save);body.append(foot);name.focus()
}

'use strict';
// Marked is used only for tokenization. No model or file HTML is inserted into the document.
const Rich=(()=>{
 function download(name,text,type='text/plain'){
  const a=el('a');a.href=URL.createObjectURL(new Blob([text],{type:type+';charset=utf-8'}));
  a.download=name.replace(/[\\/:*?"<>|\x00-\x1f]/g,'_').slice(0,110)||'Hybrid.txt';
  a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000)
 }
 async function copy(text){
  try{await navigator.clipboard.writeText(text);dialog.open?notice('已复制'):toast('已复制')}
  catch{modal('复制内容');const box=el('textarea');box.value=text;body.append(box);box.select()}
 }
 function diff(text){
  const box=el('div','patch'),lines=text.split('\n');let add=0,del=0;
  const p=el('pre','diffLines');
  for(const l of lines.slice(0,4000)){
   const kind=/^(@@|\+\+\+ |--- )/.test(l)?'range':l[0]==='+'?'added':l[0]==='-'?'removed':'same';
   if(kind==='added')add++;if(kind==='removed')del++;
   p.append(el('span',kind,l||' '))
  }
  const h=el('div','codeTop');h.append(el('span','grow','变更预览'),el('b','plus','+'+add),el('b','minus','−'+del),
   button('复制','copy',()=>copy(text)));
  box.append(h,p);
  if(lines.length>4000)box.append(button('预览已截短 · 下载完整差异','save',()=>download('Hybrid.diff',text)));
  return box
 }
 const endings={javascript:'js',typescript:'ts',python:'py',rust:'rs',markdown:'md',csharp:'cs',shell:'sh',bash:'sh',golang:'go',plaintext:'txt'};
 function highlight(text){
  const code=el('code','syntax');
  if(text.length>80000){code.textContent=text;return code}
  const pattern=/(\/\/[^\n]*|#[^\n]*|\/\*[\s\S]*?\*\/|"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*'|\b(?:import|from|export|default|def|function|class|const|let|var|for|of|in|new|async|await|if|else|elif|return|raise|try|except|throw|while|true|false|null|None|True|False|public|static|fn|match|impl|interface|type|void|struct|switch|case|break|continue)\b|\b\d+(?:\.\d+)?\b)/g;
  let pos=0,n=0;
  for(const hit of text.matchAll(pattern)){
   if(++n>7000)break;
   const v=hit[0];code.append(text.slice(pos,hit.index),el('span',/^[#/]/.test(v)?'comment':/^['"]/.test(v)?'string':/^\d/.test(v)?'num':'keyword',v));
   pos=hit.index+v.length
  }
  code.append(text.slice(pos));return code
 }
 function block(text,lang=''){
  lang=(lang||'').split(/\s/)[0].toLowerCase().replace(/[^\w#+.-]/g,'').slice(0,24);
  if(lang==='diff'||lang==='patch')return diff(text);
  const box=el('section','codeBox'),header=el('div','codeTop'),pre=el('pre');
  const name='snippet.'+(endings[lang]||(/^[a-z0-9]+$/.test(lang)?lang:'txt'));
  header.append(el('span','grow',lang||'代码'),button('换行',null,()=>pre.classList.toggle('wrap')),
   button('画布','canvas',()=>Panels.importText(text,name)),button('复制','copy',()=>copy(text)),
   button('下载','save',()=>download(name,text)));
  pre.append(highlight(text));box.append(header,pre);return box
 }
 const tags={strong:'strong',em:'em',del:'del',paragraph:'p',blockquote:'blockquote'};
 function fill(parent,tokens,depth=0){
  for(const t of tokens||[]){
   if(depth>24){parent.append(t.raw||'');continue}
   const write=(a,tok=t)=>tok.tokens?.length?fill(a,tok.tokens,depth+1):a.append(tok.text||'');
   if(t.type==='space')continue;
   if(t.type==='code'){parent.append(block(t.text,t.lang));continue}
   if(t.type==='br'||t.type==='hr'){parent.append(el(t.type));continue}
   if(t.type==='codespan'){parent.append(el('code','',t.text));continue}
   if(t.type==='table'){
    const wrap=el('div','tableScroll'),table=el('table');
    for(const [i,row] of [t.header,...t.rows].entries()){
     const tr=el('tr');
     for(const c of row){const td=el(i?'td':'th');write(td,c);tr.append(td)}
     table.append(tr)
    }
    wrap.append(table);parent.append(wrap);continue
   }
   if(t.type==='list'){
    const list=el(t.ordered?'ol':'ul');
    if(t.ordered)list.start=Number(t.start)||1;
    for(const item of t.items){
     const li=el('li');
     if(item.task){const check=el('input');check.type='checkbox';check.checked=item.checked;check.disabled=true;li.append(check)}
     write(li,item);list.append(li)
    }
    parent.append(list);continue
   }
   if(t.type==='link'||t.type==='image'){
    let url;
    try{url=new URL(t.href)}catch{}
    if(url&&['http:','https:'].includes(url.protocol)&&!url.username&&!url.password){
     const a=el('a');a.href=url.href;a.rel='noopener noreferrer';a.target='_blank';a.title=url.host;write(a);parent.append(a)
    }else parent.append(t.text||t.raw);
    continue
   }
   if(t.type==='html'){parent.append(t.raw);continue}
   const tag=t.type==='heading'?'h'+Math.min(5,t.depth+2):Object.hasOwn(tags,t.type)?tags[t.type]:null;
   if(tag){const a=el(tag);write(a);parent.append(a)}else write(parent)
  }
 }
 function format(parent,text){
  const frag=document.createDocumentFragment();
  try{
   if(text.length>500000)throw new RangeError();
   fill(frag,marked.lexer(text,{gfm:true,breaks:true}));parent.append(frag)
  }catch{parent.append(el('p','plainText',text))}
 }
 return {format,block,diff,download,copy,highlight}
})();

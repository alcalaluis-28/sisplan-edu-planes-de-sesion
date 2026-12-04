 'use strict';
// Quill 2.0.3 local, BSD-3-Clause. El servidor recibe bloques permitidos, nunca HTML.
window.RichEditor=(()=>{
 const fields=['inicio','desarrollo','cierre','competencias','capacidades','desempenos','criterios','proposito','evidencia','instrumento','enfoque','acciones','competencia_transversal','desempenos_transversales','preparacion','materiales'];
 const editors=new Map(),imageURLs=new Map();let imageHandler=null,imageEditHandler=null,removeHandler=null,presenceHandler=null;
 const Delta=Quill.import('delta'),BlockEmbed=Quill.import('blots/block/embed');
 class SessionImage extends BlockEmbed{
  static blotName='sisplanImage';static tagName='figure';static className='session-image';
  static create(value){const node=super.create();node.dataset.image=value.id;node.dataset.width=value.width||100;node.contentEditable='false';
   const img=document.createElement('img');img.alt='Imagen de la actividad';img.style.width=(value.width||100)+'%';if(imageURLs.has(value.id))img.src=imageURLs.get(value.id);node.append(img);return node;}
  static value(node){return {id:node.dataset.image,width:Number(node.dataset.width)||100};}
 }
 Quill.register(SessionImage,true);
 function blocks(key){return RichFormat.fromDelta(editors.get(key).quill.getContents());}
 function sync(key){const result=blocks(key);editors.get(key).input.value=RichFormat.plain(result);return result;}
 function mount(key){
  const input=document.getElementById('f_'+key);if(!input)return;input.hidden=true;
  const label=input.closest('label'),wrapper=document.createElement('div');wrapper.className='rich-wrapper';
  const toolbar=document.createElement('div');toolbar.className='rich-toolbar';toolbar.setAttribute('role','toolbar');toolbar.setAttribute('aria-label','Formato de '+key);
  toolbar.innerHTML='<span class="ql-formats"><select class="ql-header" aria-label="Párrafo o subtítulo"><option value="3">Subtítulo</option><option selected>Párrafo</option></select></span><span class="ql-formats"><button type="button" class="ql-bold" aria-label="Negrita"></button><button type="button" class="ql-italic" aria-label="Cursiva"></button><button type="button" class="ql-underline" aria-label="Subrayado"></button></span><span class="ql-formats"><select class="ql-align" aria-label="Alineación"><option selected></option><option value="center"></option><option value="right"></option><option value="justify"></option></select></span><span class="ql-formats"><button type="button" class="ql-list" value="bullet" aria-label="Viñetas"></button><button type="button" class="ql-list" value="ordered" aria-label="Numeración"></button><button type="button" class="ql-indent" value="-1" aria-label="Reducir sangría"></button><button type="button" class="ql-indent" value="+1" aria-label="Aumentar sangría"></button><button type="button" class="ql-clean" aria-label="Limpiar formato"></button></span>';
  const host=document.createElement('div');host.id='rich_'+key;wrapper.append(toolbar,host);
  const holder=document.createElement('div');holder.className=label.className||'wide';label.before(holder);holder.append(label,wrapper);
  label.removeAttribute('for');label.id='label_'+key;
  const q=new Quill(host,{theme:'snow',formats:['bold','italic','underline','header','align','list','indent','sisplanImage'],modules:{toolbar:{container:toolbar},history:{delay:800,maxStack:100,userOnly:true}}});
  for(const [kind,title] of [['header','Párrafo o subtítulo'],['align','Alineación']]){const picker=toolbar.querySelector('.ql-'+kind+' .ql-picker-label');if(picker)picker.setAttribute('aria-label',title);}
  q.root.tabIndex=0;q.root.setAttribute('role','textbox');q.root.setAttribute('aria-multiline','true');q.root.setAttribute('aria-labelledby',label.id);
  q.root.addEventListener('click',event=>{const figure=event.target.closest('figure[data-image]');if(figure&&q.isEnabled())imageEditHandler?.(figure.dataset.image);});
  const entry={quill:q,root:q.root,input,wrapper,toolbar,lastSelection:null};editors.set(key,entry);
  q.on('selection-change',range=>{if(range)entry.lastSelection=range;});
  q.on('text-change',(delta,old,source)=>{sync(key);if(source!=='silent'){const previous=(old.ops||[]).filter(o=>o.insert?.sisplanImage).map(o=>o.insert.sisplanImage.id).sort().join('|');const next=blocks(key).filter(b=>b.type==='image').map(b=>b.id).sort().join('|');if(previous!==next)presenceHandler?.();input.dispatchEvent(new Event('input',{bubbles:true}));}});
  const extra=document.createElement('span');extra.className='editor-extra';toolbar.append(extra);
  function action(title,fn){const b=document.createElement('button');b.type='button';b.className='editor-tool';b.textContent=title;b.title=title;b.onmousedown=e=>e.preventDefault();b.onclick=fn;extra.append(b);return b;}
  action('Deshacer',()=>q.getModule('history').undo());action('Rehacer',()=>q.getModule('history').redo());
  if(['inicio','desarrollo','cierre'].includes(key))action('Insertar imagen',()=>{
   const range=q.getSelection()||entry.lastSelection||{index:q.getLength()-1,length:0};
   const before=RichFormat.fromDelta(q.getContents(0,range.index));const all=blocks(key);
   const index=Math.min(all.length,before.length);
   const file=document.createElement('input');file.type='file';file.accept='image/png,image/jpeg';
   file.hidden=true;wrapper.append(file);
   file.onchange=()=>{const selected=file.files[0];file.remove();if(selected&&imageHandler)imageHandler(selected,key,index);};file.oncancel=()=>file.remove();file.click();
  });
  const expand=action('Ampliar',()=>{wrapper.classList.toggle('expanded');expand.textContent=wrapper.classList.contains('expanded')?'Reducir':'Ampliar';q.focus();});
  wrapper.addEventListener('keydown',event=>{if(event.key==='Escape')wrapper.classList.remove('expanded');});
  // Pegar conserva formato permitido; no importa imágenes públicas ni estilos Word.
  q.clipboard.addMatcher('IMG',()=>new Delta());
  for(const selector of ['SCRIPT','STYLE','IFRAME','OBJECT'])q.clipboard.addMatcher(selector,()=>new Delta());
  q.root.addEventListener('paste',event=>{
   const html=event.clipboardData?.getData('text/html'),text=event.clipboardData?.getData('text/plain');
   if(event.clipboardData?.files?.length||/<img\b/i.test(html||'')){
    window.dispatchEvent(new CustomEvent('sisplan:paste-images'));
    if(!html&&!text){event.preventDefault();return;}
   }
   if(!html&&!text)return;event.preventDefault();event.stopImmediatePropagation();
   let delta=q.clipboard.convert({html:html||'',text:text||''});
   delta.ops=delta.ops.filter(op=>typeof op.insert==='string').map(op=>op.attributes?.header?{...op,attributes:{...op.attributes,header:3}}:op);
   if(/mso-|Microsoft Word|urn:schemas-microsoft-com/i.test(html||''))delta.ops=delta.ops.map(op=>typeof op.insert==='string'?{...op,insert:op.insert.replace(/\n{4,}/g,'\n\n\n')}:op);
   const range=q.getSelection(true)||entry.lastSelection||{index:q.getLength()-1,length:0};
   q.updateContents(new Delta().retain(range.index).delete(range.length).concat(new Delta(delta.ops)),'user');q.setSelection(range.index+new Delta(delta.ops).length(),0,'silent');
  },true);
  for(const button of toolbar.querySelectorAll('button')){button.title=button.getAttribute('aria-label')||button.textContent;}
 }
 function setBlocks(key,value){const entry=editors.get(key);entry.quill.setContents(RichFormat.toDelta(value),'silent');sync(key);}
 function load(content,editable){
  for(const [key,entry] of editors){let value=content.bloques?.[key]||String(content[key]||'').split('\n').map(text=>({type:'paragraph',runs:[{text}]}));value=structuredClone(value);
   const used=new Set(value.filter(b=>b.type==='image').map(b=>b.id));for(const im of content.imagenes||[])if(im.momento===key&&!used.has(im.id))value.push({type:'image',id:im.id});
   setBlocks(key,value);entry.quill.enable(editable);entry.toolbar.hidden=!editable;entry.quill.getModule('history').clear();
  }
 }
 function image(id,url){imageURLs.set(id,url);for(const entry of editors.values())entry.root.querySelectorAll('figure[data-image]').forEach(node=>{if(node.dataset.image===id)node.querySelector('img').src=url;});}
 function resize(id,width){for(const [key] of editors){const value=blocks(key);let found=false;for(const block of value)if(block.type==='image'&&block.id===id){block.width=width;found=true;}if(found)setBlocks(key,value);}}
 function moveImage(id,direction){for(const [key] of editors){const value=blocks(key);const at=value.findIndex(b=>b.type==='image'&&b.id===id),to=at+direction;if(at>=0&&to>=0&&to<value.length){[value[at],value[to]]=[value[to],value[at]];setBlocks(key,value);return true;}}return false;}
 return {fields,mount,load,getBlocks:()=>Object.fromEntries([...editors.keys()].map(k=>[k,sync(k)])),setBlocks,image,resize,moveImage,
  set:key=>{const text=editors.get(key).input.value;setBlocks(key,[{type:'list',ordered:false,items:text.split('\n').filter(Boolean).map(t=>[{text:t}])}]);},
  setImageHandler:fn=>imageHandler=fn,setImageEditHandler:fn=>imageEditHandler=fn,setRemoveHandler:fn=>removeHandler=fn,setPresenceHandler:fn=>presenceHandler=fn,
  focus:key=>{const entry=editors.get(key);if(entry)entry.quill.focus();else document.getElementById('f_'+key)?.focus();},
  instance:key=>editors.get(key)?.quill,
  serialize:root=>RichFormat.fromDelta(new Quill(document.createElement('div'),{formats:['bold','italic','underline','list','indent','align','header']}).clipboard.convert({html:root.innerHTML}))};
})();

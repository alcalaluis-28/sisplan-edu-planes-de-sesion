 'use strict';
// Contrato de bloques v2. Funciones puras, independientes de Quill y del navegador.
const RichFormat=(()=>{
 function fromDelta(delta){
  const blocks=[];let runs=[],imageLine=false;
  function line(attrs={}){
   if(imageLine&&!runs.length){const last=blocks.at(-1);if(attrs.align)last.align=attrs.align;imageLine=false;return;}
   const base={};if(attrs.align)base.align=attrs.align;if(attrs.indent)base.indent=attrs.indent;
   if(attrs.list){const ordered=attrs.list==='ordered',prior=blocks.at(-1);
    if(prior?.type==='list'&&prior.ordered===ordered&&(prior.align||'left')===(base.align||'left')&&(prior.indent||0)===(base.indent||0))prior.items.push(runs);
    else blocks.push({type:'list',ordered,items:[runs],...base});
   }else blocks.push({type:attrs.header?'heading':'paragraph',runs,...base});
   runs=[];imageLine=false;
  }
  for(const op of delta.ops||[]){
   if(typeof op.insert==='string'){
    const parts=op.insert.split('\n');
    parts.forEach((text,index)=>{if(text)runs.push({text,bold:!!op.attributes?.bold,italic:!!op.attributes?.italic,...(op.attributes?.underline?{underline:true}:{})});if(index<parts.length-1)line(op.attributes||{});});
   }else if(op.insert?.sisplanImage){
    if(runs.length)line();const im=op.insert.sisplanImage;
    blocks.push({type:'image',id:im.id,...(im.width&&im.width!==100?{width:im.width}:{})});imageLine=true;
   }
  }
  if(runs.length)line();
  return blocks;
 }
 function toDelta(blocks){
  const ops=[];
  function text(rs,attrs){for(const r of rs||[]){if(r.text)ops.push({insert:r.text,attributes:{...(r.bold?{bold:true}:{}),...(r.italic?{italic:true}:{}),...(r.underline?{underline:true}:{})}});}ops.push({insert:'\n',attributes:attrs});}
  for(const b of blocks){const attrs={};if(b.align&&b.align!=='left')attrs.align=b.align;if(b.indent)attrs.indent=b.indent;
   if(b.type==='image'){ops.push({insert:{sisplanImage:{id:b.id,width:b.width||100}}});ops.push({insert:'\n',attributes:attrs});}
   else if(b.type==='list'){for(const rs of b.items)text(rs,{...attrs,list:b.ordered?'ordered':'bullet'});}
   else text(b.runs,{...attrs,...(b.type==='heading'?{header:3}:{})});
  }
  if(!ops.length)ops.push({insert:'\n'});return {ops};
 }
 function plain(blocks){return blocks.filter(b=>b.type!=='image').flatMap(b=>b.items||[b.runs]).map(rs=>rs.map(r=>r.text).join('')).join('\n');}
 return {fromDelta,toDelta,plain};
})();
if(typeof window!=='undefined')window.RichFormat=RichFormat;
if(typeof module!=='undefined')module.exports=RichFormat;

'use strict';
// PDF.js local. Coordenadas normalizadas por página; cada comentario pertenece a un PDF enviado inmutable.
window.SisplanReview=(()=>{
 let host,model,sessionId,revision,pdf,page=1,zoom=1,generation=0,renderTask=null,library=null,adding=false;
 function elem(tag,text,cls){const e=document.createElement(tag);if(text)e.textContent=text;if(cls)e.className=cls;return e;}
 async function guard(fn){try{await fn();}catch(e){SisplanDialogs.toast(e.message,true);}}
 function writable(){return role==='direccion'&&model?.editable&&revision===model.revision_actual;}
 function notes(){return model.comentarios.filter(n=>n.revision===revision);}
 function mount(){
  host=elem('section',null,'panel pdf-review');host.id='pdfReview';host.hidden=true;$('editor').before(host);
  host.innerHTML='<div class="panel-heading"><h2>Revisión del documento</h2><button type="button" id="reviewToggle" class="secondary">Ocultar documento</button></div><div id="reviewBody"><p>Este visor muestra el documento enviado para revisión, anterior a la firma. El archivo aprobado se obtiene con Descargar PDF. Los comentarios se vinculan a la versión enviada. Al corregir y reenviar se conserva este historial.</p><div class="actions"><label>Envío<select id="reviewRevision"></select></label><button type="button" id="reviewPrevious" class="secondary">Anterior</button><span id="reviewPage" aria-live="polite"></span><button type="button" id="reviewNext" class="secondary">Siguiente</button><label>Zoom<select id="reviewZoom"><option value="0.75">75%</option><option value="1" selected>100%</option><option value="1.25">125%</option><option value="1.5">150%</option></select></label><button type="button" id="reviewAdd" class="secondary">Añadir comentario</button></div><p id="reviewHint" role="status"></p><div class="review-layout"><div class="pdf-scroll"><div class="pdf-sheet" id="reviewSheet"><canvas id="reviewCanvas" aria-label="Página del documento enviado"></canvas><div id="reviewPins"></div></div></div><aside id="reviewComments" aria-label="Comentarios de Dirección"></aside></div></div>';
  $('reviewToggle').onclick=()=>{const body=$('reviewBody');body.hidden=!body.hidden;$('reviewToggle').textContent=body.hidden?'Ver documento y comentarios':'Ocultar documento';if(!body.hidden&&!pdf)guard(loadPDF);};
  $('reviewRevision').onchange=()=>{revision=Number($('reviewRevision').value);page=1;guard(loadPDF);};
  $('reviewPrevious').onclick=()=>{if(page>1){page--;guard(render);}};$('reviewNext').onclick=()=>{if(pdf&&page<pdf.numPages){page++;guard(render);}};
  $('reviewZoom').onchange=()=>{zoom=Number($('reviewZoom').value);guard(render);};
  $('reviewAdd').onclick=()=>{adding=!adding;hint();};
  $('reviewSheet').onclick=e=>{if(!adding||!writable()||e.target.closest('button'))return;const rect=$('reviewCanvas').getBoundingClientRect();if(rect.width&&rect.height)guard(()=>createNote(Math.max(0,Math.min(1,(e.clientX-rect.left)/rect.width)),Math.max(0,Math.min(1,(e.clientY-rect.top)/rect.height))));};
 }
 function hint(){if(!$('reviewHint'))return;$('reviewAdd').hidden=!writable();$('reviewHint').textContent=writable()?(adding?'Haz clic en el punto de la página que deseas comentar.':'Añade comentarios y después devuelve con observaciones o aprueba. El docente los recibe al cerrar la revisión.'):'Documento enviado y comentarios de esa revisión. Puedes consultar los envíos anteriores.';}
 async function refresh(){model=await api('sesiones/'+sessionId+'/revisiones');drawNotes();hint();}
 async function open(row){
  if(!host)mount();generation++;renderTask?.cancel();await pdf?.loadingTask.destroy();sessionId=row.idplan;adding=false;pdf=null;host.hidden=true;
  if(!row.historial.some(e=>e.accion==='Enviada'))return;
  const id=sessionId;model=await api('sesiones/'+id+'/revisiones');if(current.idplan!==id||!model.revisiones.length)return;
  host.hidden=false;revision=model.revisiones[0].revision;page=1;
  $('reviewRevision').replaceChildren(...model.revisiones.map(r=>new Option('Revisión '+r.revision+' · '+localTime(r.fecha),r.revision)));
  $('reviewBody').hidden=role!=='direccion';$('reviewToggle').textContent=role==='direccion'?'Ocultar documento':'Ver documento y comentarios';
  hint();drawNotes();if(role==='direccion')await loadPDF();
 }
 async function loadPDF(){
  const seq=++generation,id=sessionId,rev=revision;renderTask?.cancel();$('reviewHint').textContent='Cargando documento…';
  library ||= await import('/static/vendor/pdfjs/pdf.mjs');library.GlobalWorkerOptions.workerSrc='/static/vendor/pdfjs/pdf.worker.mjs';
  const response=await fetch(`/api/sesiones/${id}/revisiones/${rev}/pdf`,{headers:{Authorization:'Bearer '+token}});
  if(!response.ok){const error=await response.json();throw new Error(error.error||'No se pudo abrir el PDF.');}
  const bytes=await response.arrayBuffer();if(seq!==generation)return;
  const next=await library.getDocument({data:new Uint8Array(bytes),isEvalSupported:false,standardFontDataUrl:"/static/vendor/pdfjs/standard_fonts/",wasmUrl:"/static/vendor/pdfjs/wasm/"}).promise;
  if(seq!==generation){await next.loadingTask.destroy();return;}await pdf?.loadingTask.destroy();pdf=next;hint();await render();
 }
 async function render(){
  if(!pdf)return;renderTask?.cancel();const seq=++generation;const item=await pdf.getPage(page);if(seq!==generation)return;
  const viewport=item.getViewport({scale:zoom}),canvas=$('reviewCanvas'),ratio=Math.min(window.devicePixelRatio||1,2);
  canvas.width=Math.round(viewport.width*ratio);canvas.height=Math.round(viewport.height*ratio);canvas.style.width=viewport.width+'px';canvas.style.height=viewport.height+'px';$('reviewSheet').style.width=viewport.width+'px';$('reviewSheet').style.height=viewport.height+'px';
  renderTask=item.render({canvasContext:canvas.getContext('2d'),viewport,transform:[ratio,0,0,ratio,0,0]});try{await renderTask.promise;}catch(e){if(e.name!=='RenderingCancelledException')throw e;}
  if(seq!==generation)return;$('reviewPage').textContent=`Página ${page} de ${pdf.numPages}`;$('reviewPrevious').disabled=page===1;$('reviewNext').disabled=page===pdf.numPages;drawNotes();
 }
 function drawNotes(){
  if(!model)return;const list=$('reviewComments'),pins=$('reviewPins');list.replaceChildren();pins.replaceChildren();
  if(!notes().length)list.append(elem('p','Esta revisión no tiene comentarios disponibles.'));
  notes().forEach((n,index)=>{
   const card=elem('article',null,'review-comment');card.id='note_'+n.id;
   const jump=elem('button',`${index+1}. Página ${n.pagina}`,'secondary');jump.type='button';jump.onclick=()=>guard(async()=>{page=n.pagina;await render();card.scrollIntoView({block:'nearest'});});card.append(jump,elem('p',n.texto),elem('small',n.autor+' · '+localTime(n.editado)));
   if(writable()&&n.puede_editar){
    const edit=elem('button','Editar','secondary');edit.type='button';edit.onclick=()=>guard(async()=>{const text=await SisplanDialogs.text('Editar comentario',n.texto);if(text!==null){await api(`sesiones/${sessionId}/revisiones/${revision}/comentarios/${n.id}`,'PUT',{texto:text,version:n.version});await refresh();}});
    const remove=elem('button','Eliminar','secondary');remove.type='button';remove.onclick=()=>guard(async()=>{if(await SisplanDialogs.confirm('¿Eliminar este comentario?')){await api(`sesiones/${sessionId}/revisiones/${revision}/comentarios/${n.id}`,'DELETE',{version:n.version});await refresh();}});card.append(edit,remove);
   }
   list.append(card);
   if(n.pagina===page){const pin=elem('button',String(index+1),'review-pin');pin.type='button';pin.style.left=(n.x*100)+'%';pin.style.top=(n.y*100)+'%';pin.title=n.texto;pin.setAttribute('aria-label','Comentario '+(index+1)+': '+n.texto);pin.onclick=e=>{e.stopPropagation();card.scrollIntoView({block:'nearest'});jump.focus();};pins.append(pin);}
  });
 }
 async function createNote(x,y){
  adding=false;hint();const id=sessionId,rev=revision,p=page;const text=await SisplanDialogs.text('Comentario en página '+p);if(text===null||sessionId!==id||revision!==rev)return;
  await api(`sesiones/${id}/revisiones/${rev}/comentarios`,'POST',{id:crypto.randomUUID(),pagina:p,x,y,texto:text});await refresh();SisplanDialogs.toast('Comentario guardado. Se enviará al docente al cerrar la revisión.');
 }
 return {open,pendingCount:()=>writable()?notes().length:0};
})();

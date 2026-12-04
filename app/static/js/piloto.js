'use strict';
const $=id=>document.getElementById(id);
const role=document.body.dataset.role;
const token=localStorage.getItem('sisplan_token');
if(!token || localStorage.getItem('sisplan_rol')!==role) location.replace('/');
$('identity').textContent=localStorage.getItem('sisplan_nombre')||'';
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const moments=['inicio','desarrollo','cierre'];
const saveQueue=new DraftSaveQueue();
const localTime=value=>value?new Intl.DateTimeFormat('es-PE',{timeZone:'America/Lima',dateStyle:'short',timeStyle:'short',hourCycle:'h23'}).format(new Date(value))+' (Lima)':'';
const required=['area','tema','duracion','competencias','capacidades','desempenos','criterios','proposito','evidencia','instrumento','enfoque','acciones','competencia_transversal','desempenos_transversales','preparacion','materiales',...moments];
const groups=[['Datos de la sesión',[['anio','Año escolar'],['grado','Grado'],['seccion','Sección'],['aula','Aula'],['area','Área'],['fechasesion','Fecha de sesión','date'],['tema','Título / tema','text','wide'],['duracion','Duración total (minutos)','number']]],
['Aprendizajes y propósito',[['competencias','Competencias'],['capacidades','Capacidades'],['desempenos','Desempeños'],['competencia_transversal','Competencia transversal'],['desempenos_transversales','Desempeños transversales'],['proposito','Propósito / meta']]],
['Evaluación',[['criterios','Criterios de evaluación'],['evidencia','Evidencia'],['instrumento','Instrumento de evaluación']]],
['Enfoques y preparación',[['enfoque','Enfoque transversal'],['acciones','Actitudes o acciones observables'],['preparacion','Preparación antes de la sesión'],['materiales','Recursos y materiales']]],
...moments.map(m=>[m[0].toUpperCase()+m.slice(1),[[m,'Estrategias / actividades','textarea','wide'],['tiempo_'+m,'Tiempo (minutos)','text']]])];
const pageSection=document.body.dataset.section||'inicio';
let selections=[],curriculumTouched=false,transversals=[],imageRegistry=new Map();
let autosaveTimer=null,detachCurriculum=false,schoolGroups=[],schoolAreas=[];
let reviewContext=null,previewURL=null,notificationRows=[],notificationNext=null;
let current=null,dirty=false,busy=false,catalog=[],selectedCatalog=null,images=[],urls=[],sessions=[];
const operationKeys=new Map();const imageCache=new Map();
function notify(message,error=false,scroll=true){SisplanDialogs.toast(message,error);$('notice').className='notice'+(error?' error':'');$('notice').textContent=message;if(message.includes('Tu sesión expiró')){const link=document.createElement('a');link.href='/';link.textContent=' Volver a ingresar';link.className='text-link';$('notice').append(link);}if(scroll)$('notice').scrollIntoView({block:'nearest'});}
async function api(path,method='GET',data=null){
 const headers={Authorization:'Bearer '+token};let body;
 if(data instanceof FormData)body=data;else if(data!==null){headers['Content-Type']='application/json';body=JSON.stringify(data);}
 let signature;
 if(method!=='GET'){
  signature=method+path+(data instanceof FormData?JSON.stringify([...data].map(([k,v])=>[k,v instanceof File?[v.name,v.size,v.lastModified]:v])):body);
  if(!operationKeys.has(signature))operationKeys.set(signature,crypto.randomUUID());
  headers['Idempotency-Key']=operationKeys.get(signature);
 }
 let response;
 try{response=await fetch('/api/'+path,{method,headers,body});}catch(e){throw new Error('No se pudo conectar. Tus cambios siguen en pantalla. Reintenta la misma acción.');}
 let result;
 try{result=await response.json();}catch(e){throw new Error('El servidor no devolvió una respuesta válida. Tus cambios siguen en pantalla; reintenta.');}
 if(response.status===401){throw new Error('Tu sesión expiró. Copia los cambios sin guardar antes de volver a ingresar.');}
 if(!response.ok){if(response.status<500)operationKeys.delete(signature);const error=new Error(result.error||'No se pudo completar la acción.');error.status=response.status;throw error;}
 if(signature&&!(path.startsWith('asistencia/')&&result.estado==='generando'))operationKeys.delete(signature);
 return result;
}
async function run(fn){if(busy)return;busy=true;clearTimeout(autosaveTimer);$('editor').inert=true;const disabledBefore=new Map([...document.querySelectorAll('button')].map(b=>[b,b.disabled]));disabledBefore.forEach((was,b)=>b.disabled=true);try{await saveQueue.wait().catch(()=>{});await fn();}catch(e){if(dirty&&current)$('savedAt').textContent='No se pudo guardar. Los cambios siguen en pantalla; vuelve a intentarlo.';notify(e.message,true,false);}finally{busy=false;$('editor').inert=false;disabledBefore.forEach((was,b)=>b.disabled=was);window.SisplanReports?.syncControls?.();}}
function canEdit(){return role==='docente'&&current&&['Borrador','Observada'].includes(current.estado);}
function changed(){if(!canEdit())return;window.SisplanAI?.syncEligibility?.();saveQueue.changed();clearTimeout(autosaveTimer);autosaveTimer=setTimeout(autoSave,1800);dirty=true;$('savedAt').textContent='Hay cambios sin guardar.';completion();}
function hasRequired(key){const value=$('f_'+key)?.value.trim()||'';return key==='duracion'?/^\d+$/.test(value)&&Number(value)>=1&&Number(value)<=1440:!!value;}
const fieldLabels=Object.fromEntries(groups.flatMap(([section,fields])=>fields.map(([key,label])=>[key,moments.includes(key)?section+' · '+label:label])));
function markMissing(keys){
 for(const key of required){const input=$('f_'+key),editor=$('rich_'+key),target=editor?.closest('.rich-wrapper')||input;target.classList.toggle('invalid',keys.includes(key));(editor?.querySelector('.ql-editor')||input).setAttribute('aria-invalid',String(keys.includes(key)));}
}
function showMissing(keys){
 markMissing(keys);notify((keys.length===1?'Falta completar: ':'Faltan completar: ')+keys.map(k=>fieldLabels[k]).join(', '),true);
 const list=document.createElement('ul');
 for(const key of keys){const li=document.createElement('li'),link=document.createElement('a');link.href='#'+($('rich_'+key)?'rich_':'f_')+key;link.textContent=fieldLabels[key]+(key==='duracion'?' (entre 1 y 1440 minutos)':'');link.onclick=e=>{e.preventDefault();const target=$('rich_'+key)||$('f_'+key);target.scrollIntoView({block:'center'});RichEditor.focus(key);};li.append(link);list.append(li);}
 $('notice').append(list,document.createTextNode('Puedes guardar el borrador y completarlo después.'));
}
function completion(){if(!current)return;const done=required.filter(hasRequired).length;$('completion').textContent=done+'/'+required.length+' campos necesarios completos';markMissing(required.filter(k=>!hasRequired(k)&&($('rich_'+k)?.closest('.rich-wrapper')||$('f_'+k)).classList.contains('invalid')));timingHint();}
function field([key,label,type,wide],index){
 const short=index===0||type==='text';type=type||(short?'text':'textarea');const max=short?200:moments.includes(key)?20000:8000;
 const mark=required.includes(key)?' *':' (opcional)';
 if(key==='anio')return '<input type="hidden" id="f_anio">';
 if(key==='area')return '<label for="f_area">Área *<select id="f_area"></select></label>';
 if(key==='grado')return '<label for="f_grado">Grado (opcional)<select id="f_grado"><option value="">Por definir</option>'+[1,2,3,4,5,6].map(g=>`<option value="${g}">${g}.º</option>`).join('')+'</select></label>';
 return `<label class="${wide||type==='textarea'?'wide':''}" for="f_${key}">${esc(label+mark)}${type==='textarea'?`<textarea id="f_${key}" rows="4" maxlength="${max}"></textarea>`:`<input id="f_${key}" type="${type}" maxlength="${max}" ${key==='duracion'?'min="1" max="1440" inputmode="numeric" placeholder="Por ejemplo, 90"':''}>`}</label>`;
}
const curriculumHTML=`<div id="catalogBlock" class="help"><strong>Elige los aprendizajes que trabajarás</strong><p>Selecciona área y grado en los datos de la sesión. Estos textos están preparados para revisión pedagógica y puedes editarlos.</p><label for="catalog">Competencia del área<select id="catalog"></select></label><div id="catalogItems"></div><button id="applyCatalog" type="button" class="secondary">Añadir a la sesión</button><div id="curriculumChosen" class="curriculum-cards"></div></div>`;
const transversalHTML=`<div id="transversalBlock" class="help"><strong>Aprendizajes transversales</strong><p>Elige una competencia y los desempeños que trabajarás; pulsa Añadir para completar los campos de la sesión.</p><label for="transversalCatalog">Competencia transversal<select id="transversalCatalog"></select></label><div id="transversalItems"></div><button id="addTransversal" type="button" class="secondary">Añadir competencia transversal</button><div id="transversalChosen" class="curriculum-cards"></div></div>`;
$('fields').innerHTML=groups.map(([title,fields],i)=>`<section class="panel" id="section_${i}"><h2>${i+1}. ${esc(title)}</h2>${i===0?'<div class="teacher-summary"><p>Docente: <strong id="teacherName"></strong></p><p>El área corresponde a esta sesión. Los datos del grupo se toman de la asignación disponible.</p></div>':''}${i===1?curriculumHTML+'<p id="provenance"></p>'+transversalHTML:''}<div class="grid ${i===0?'basic-grid':''}">${fields.map(f=>field(f,i)).join('')}</div>${i===0?'<p id="timingNote" class="timing-note"></p>':''}</section>`).join('');
const legacy=document.createElement('details');legacy.id='legacyResources';legacy.className='panel';legacy.hidden=true;legacy.innerHTML='<summary>Recursos por momento de una versión anterior</summary><p>Estos datos se conservan. Para sesiones nuevas utiliza Recursos y materiales.</p>'+moments.map(m=>field(['recursos_'+m,'Recursos anteriores · '+m,'textarea'],4)).join('');$('fields').append(legacy);if($('aiPanel'))$('section_1').after($('aiPanel'));
RichEditor.fields.forEach(RichEditor.mount);
$('editorNav').innerHTML=groups.map(([title],i)=>`<a href="#section_${i}">${esc(title)}</a>`).join('');
$('editor').addEventListener('input',e=>{if(!e.target.closest('#aiPanel'))changed();});
$('editor').addEventListener('submit',e=>e.preventDefault());
document.querySelectorAll('form').forEach(f=>f.noValidate=true);
document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='hidden'&&dirty&&!busy)autoSave();});
document.querySelectorAll('a[href]').forEach(link=>{if(link.getAttribute('href').startsWith('/'))link.addEventListener('click',async e=>{if(!dirty)return;e.preventDefault();const href=link.href;if(await abandon()){dirty=false;location.href=href;}});});
async function abandon(){return !dirty||await SisplanDialogs.confirm('Hay cambios sin guardar. ¿Quieres descartarlos?');}
function cleanupImages(){urls.forEach(URL.revokeObjectURL);urls=[];imageCache.clear();}
async function list(){
 sessions=await api('sesiones/');renderList();
}
function renderList(){
 const states=role==='docente'?['Borrador','Pendiente','Observada','Aprobada']:['Pendiente','Observada','Aprobada'];
 $('counts').innerHTML=states.map(s=>`<div class="stat"><strong>${sessions.filter(x=>x.estado===s).length}</strong>${s}</div>`).join('');
 const q=$('search').value.toLocaleLowerCase();const state=$('filterState').value;
 const area=$('filterArea').value,grade=$('filterGrade').value;const rows=sessions.filter(s=>(!state||s.estado===state)&&(!area||s.area===area)&&(!grade||s.grado===grade)&&[s.codigo_sesion,s.tema,s.docente,s.area,s.grado,s.seccion].join(' ').toLocaleLowerCase().includes(q));
 $('sessions').innerHTML=rows.length?rows.map(s=>`<article class="session-card"><div><span class="badge ${esc(s.estado)}">${esc(s.estado)}</span><h3>${esc(s.tema||'Sesión sin título')}</h3><p>${esc(s.docente)} · ${esc(s.area||'Área por completar')}</p><p>${esc(s.grado?s.grado+' grado':'Grado por completar')} ${esc(s.seccion)} · ${esc(s.fechasesion||'Sin fecha')} · ${esc(s.codigo_sesion||"#"+s.idplan)} · R${s.version_contenido||1}</p></div><button data-open="${s.idplan}" class="secondary">${role==='docente'&&['Borrador','Observada'].includes(s.estado)?'Continuar':'Ver sesión'}</button></article>`).join(''):'<div class="panel">No hay sesiones que coincidan. '+(role==='docente'?'Crea una sesión para comenzar.':'Aquí aparecerán las sesiones enviadas por los docentes.')+'</div>';
 $('sessions').querySelectorAll('[data-open]').forEach(b=>b.onclick=()=>run(()=>openSession(Number(b.dataset.open))));
}
function capturePosition(){return {x:window.scrollX,y:window.scrollY,editors:RichEditor.fields.map(k=>[k,$('rich_'+k)?.querySelector('.ql-editor')?.scrollTop||0])};}
function restorePosition(p){for(const [k,top] of p.editors){const e=$('rich_'+k)?.querySelector('.ql-editor');if(e)e.scrollTop=top;}window.scrollTo(p.x,p.y);}
async function openSession(id,{preservePosition=false}={}){
 const position=preservePosition?capturePosition():null;
 clearTimeout(autosaveTimer);detachCurriculum=false;if(current?.idplan!==id)cleanupImages();current=await api('sesiones/'+id);saveQueue.reset();dirty=false;selectedCatalog=null;images=structuredClone(current.contenido.imagenes||[]);imageRegistry=new Map([...(current.contenido.adjuntos_registrados||[]),...images].map(im=>[im.id,structuredClone(im)]));selections=structuredClone(current.contenido.curriculo?.selecciones||[]);curriculumTouched=false;
 $('editor').hidden=role==='direccion';hideViews();$('detailView').hidden=false;history.replaceState({},'',`/${role}/sesion/${id}`);activeMenu(role==='direccion'&&current.estado==='Observada'?'observaciones':role==='direccion'&&current.estado==='Aprobada'?'aprobaciones':'sesiones');
 $('sessionStatus').textContent=current.estado+' · '+current.codigo_sesion+' · Revisión '+current.version_contenido;
 $('sessionTitle').textContent=current.contenido.tema||'Nueva sesión de aprendizaje';
 $('savedAt').textContent=(current.confirmacion_docente?'Último envío confirmado por '+current.confirmacion_docente.actor+' · R'+current.confirmacion_docente.revision_contenido+' · '+localTime(current.confirmacion_docente.fecha)+'. ':'Guardado. ')+(current.estado==='Observada'?'Corrige las observaciones y vuelve a enviar.':current.estado==='Pendiente'?'En espera de Dirección.':current.estado==='Aprobada'?'La sesión aprobada conserva su contenido. Puedes duplicarla.':'Puedes continuar en otro momento.');
 const teacher=current.contenido.docente||{};$('teacherName').textContent=[teacher.nombres,teacher.apellidos].filter(Boolean).join(' ');
 $('f_area').innerHTML='<option value="">Seleccionar área</option>'+[...new Set([...schoolAreas,...(!canEdit()?[current.contenido.area]:[])].filter(Boolean))].map(a=>`<option>${esc(a)}</option>`).join('');
 groups.flatMap(g=>g[1]).forEach(([key])=>{const f=$('f_'+key);f.value=current.contenido[key]||'';f.disabled=!canEdit();f.classList.remove('invalid');});
 $('legacyResources').hidden=!moments.some(m=>current.contenido['recursos_'+m]);for(const m of moments){$('f_recursos_'+m).value=current.contenido['recursos_'+m]||'';$('f_recursos_'+m).disabled=!canEdit();}
 RichEditor.load(current.contenido,canEdit());markMissing([]);filterCatalog();renderGroups();
 if($('reuse'))$('reuse').hidden=!canEdit();
 if($('usePrimaryTemplate'))$('usePrimaryTemplate').hidden=!canEdit();
 $('teacherActions').hidden=!canEdit();$('uploadControls').hidden=true;$('catalogBlock').hidden=!canEdit();
 if($('editHelp'))$('editHelp').hidden=!canEdit();$('transversalBlock').hidden=!canEdit();renderChosen();
 $('reviewActions').hidden=!(role==='direccion'&&current.estado==='Pendiente');$('comment').value='';
 $('save').textContent=current.estado==='Observada'?'Guardar corrección':'Guardar borrador';
 $('submit').textContent=current.estado==='Observada'?'Revisar corrección y reenviar':'Revisar y enviar';
 const observations=current.historial.filter(e=>e.accion==='Observada');
 $('observations').innerHTML=observations.length?'<strong>Observaciones de Dirección</strong>'+observations.map(e=>`<p>${esc(e.comentario)}<br><small>${esc(e.actor)} · ${esc(localTime(e.fecha))}</small></p>`).join(''):'';
 $('history').innerHTML=current.historial.map(e=>`<div class="history-event"><strong>${esc(e.accion)}</strong> · R${e.revision_contenido||1} · ${esc(e.actor)} · ${esc(localTime(e.fecha))}${e.comentario?'\n'+esc(e.comentario):''}</div>`).join('')||'Registro histórico anterior a esta versión.';
 $('provenance').textContent=current.contenido.curriculo?'Fuente: '+current.contenido.curriculo.procedencia+' · '+current.contenido.curriculo.version:'';
 if(role==='docente')await renderImages();completion();$('editor').hidden=role==='direccion';if($('aiPanel'))$('aiPanel').hidden=role==='direccion';if($('reuse'))$('reuse').hidden=!canEdit();
 await SisplanReview.open(current);if(window.SisplanAI)await SisplanAI.show();if(position)restorePosition(position);else window.scrollTo({top:0});
}
const primaryTemplate = {
 proposito: 'Al finalizar, ¿qué podrán hacer los estudiantes con lo aprendido?',
 criterios: '¿Qué se observará para comprobar el avance hacia el propósito?',
 evidencia: '¿Qué producto, explicación o actuación mostrará el aprendizaje?',
 instrumento: '¿Con qué instrumento recogerás la evidencia?',
 enfoque: 'Indica el enfoque transversal pertinente a la sesión.',
 acciones: 'Describe una acción que permita observar el enfoque elegido.',
 preparacion: 'Organiza los materiales y el espacio de acuerdo con las actividades.',
 materiales: 'Enumera los materiales y recursos que usarán los estudiantes.',
 inicio: [
  ['Motivación','Presenta una situación cercana que despierte el interés por el tema.'],
  ['Recojo de saberes previos','Pregunta qué conocen y escucha sus ideas.'],
  ['Conflicto cognitivo','Plantea una pregunta o un reto que invite a revisar esas ideas.'],
  ['Acuerdos de convivencia','Recuerda con el grupo los acuerdos que ayudarán a trabajar.'],
  ['Propósito de la sesión','Comunica qué aprenderán y para qué.'],
  ['Criterios de evaluación','Comparte qué se observará para reconocer el avance.']
 ],
 desarrollo: [
  ['Actividad principal','Propón una actividad acorde a la competencia y al grado. Detalla qué harán los estudiantes.'],
  ['Acompañamiento','Guía la actividad con preguntas y brinda retroalimentación según lo observado.'],
  ['Puesta en común','Invita a compartir lo realizado y contrastar los resultados.']
 ],
 cierre: [
  ['Metacognición','¿Qué aprendimos? ¿Cómo aprendimos? ¿Para qué nos servirá lo aprendido?'],
  ['Transferencia del aprendizaje y tarea','Propón una forma sencilla de aplicar lo aprendido en otra situación.']
 ]
};
if ($('usePrimaryTemplate')) $('usePrimaryTemplate').onclick = () => run(async () => {
 if (!canEdit() || !await SisplanDialogs.confirm('La plantilla agregará orientaciones editables a los campos vacíos. Revísalas y adáptalas a tu sesión. ¿Continuar?')) return;
 const blocks = RichEditor.getBlocks();
 let count = 0;
 for (const [field, value] of Object.entries(primaryTemplate)) {
  if ($('f_'+field).value.trim()) continue;
  const paragraph = text => ({type:'paragraph', runs:[{text}]});
  const content = Array.isArray(value) ? value.flatMap(([title, text]) => [
   {type:'heading', runs:[{text:title, bold:true}]}, paragraph(text)
  ]) : [paragraph(value)];
  RichEditor.setBlocks(field, [...blocks[field].filter(block => block.type==='image'), ...content]);
  count++;
 }
 if (!count) return notify('Los campos de la plantilla ya tienen contenido.', false, false);
 changed();
 notify('Plantilla aplicada. Revisa y adapta las orientaciones antes de enviar.', false, false);
});
function payload(){const bloques=RichEditor.getBlocks();syncImageReferences(bloques,false);return {...current.contenido,...Object.fromEntries(moments.map(m=>['recursos_'+m,$('f_recursos_'+m).value])),...Object.fromEntries(groups.flatMap(g=>g[1]).map(([k])=>[k,$('f_'+k).value])),version_formulario:2,formato_bloques:2,bloques};}
async function save(automatic=false){
 clearTimeout(autosaveTimer);$('savedAt').textContent='Guardando…';
 try{
  await saveQueue.flush(async()=>{
   const captured=saveQueue.revision;
   const body={version:current.version,contenido:payload(),imagenes:structuredClone(images),catalogo_id:selectedCatalog,desvincular_curriculo:detachCurriculum};if(curriculumTouched)body.selecciones_curriculares=selections.map(i=>({id:i.id,capacidades:i.capacidades.map(x=>x.id),desempenos:i.desempenos.map(x=>x.id)}));
   const result=await api('sesiones/'+current.idplan,'PUT',body);
   current.version=result.version;current.version_contenido=result.revision_contenido;
   current.contenido={...current.contenido,...body.contenido,imagenes:body.imagenes,curriculo:result.curriculo};
   if(saveQueue.revision===captured){selectedCatalog=null;detachCurriculum=false;curriculumTouched=false;}
   $('sessionTitle').textContent=body.contenido.tema||'Nueva sesión de aprendizaje';
   $('sessionStatus').textContent=current.estado+' · '+current.codigo_sesion+' · Revisión '+current.version_contenido;
  },!automatic);
  dirty=saveQueue.dirty;
  $('savedAt').textContent=dirty?'Los cambios anteriores se guardaron; hay cambios nuevos pendientes.':'Cambios guardados. Versión '+current.version;
  if(dirty)autosaveTimer=setTimeout(autoSave,1800);
  if(!automatic)notify('Cambios guardados.',false,false);window.SisplanAI?.syncEligibility?.();
 }catch(e){dirty=saveQueue.dirty;$('savedAt').textContent='No se pudo guardar. Los cambios siguen en pantalla; vuelve a intentarlo.';throw e;}
}
async function renderImages(){
 $('images').replaceChildren();const sessionId=current.idplan;
 for(const im of images){
  let url=imageCache.get(im.id);
  if(!url){const res=await fetch(`/api/sesiones/${sessionId}/imagenes/${encodeURIComponent(im.id)}`,{headers:{Authorization:'Bearer '+token}});if(!res.ok)continue;url=URL.createObjectURL(await res.blob());urls.push(url);imageCache.set(im.id,url);}
  if(current.idplan!==sessionId)return;RichEditor.image(im.id,url);
  const card=document.createElement('div');card.className='image-card';
  const photo=document.createElement('img');photo.src=url;photo.alt='Imagen de '+im.momento;
  const label=document.createElement('span');label.textContent=im.momento[0].toUpperCase()+im.momento.slice(1);
  card.append(photo,label);
  if(canEdit()){const button=document.createElement('button');button.type='button';button.className='secondary';button.textContent='Editar imagen';button.onclick=()=>editImage(im.id);card.append(button);}
  $('images').append(card);
 }
}
async function pickImage(){return new Promise(resolve=>{const f=document.createElement('input');f.type='file';f.accept='image/png,image/jpeg';f.hidden=true;document.body.append(f);f.onchange=()=>{const file=f.files[0];f.remove();resolve(file);};f.oncancel=()=>{f.remove();resolve(null);};f.click();});}
async function editImage(id){
 if(!canEdit()||busy)return;const scroll=capturePosition();const sessionId=current.idplan,im=images.find(i=>i.id===id);if(!im)return;
 const block=RichEditor.getBlocks()[im.momento].find(b=>b.type==='image'&&b.id===id),width=block?.width||100;
 const result=await Swal.fire({title:'Editar imagen',imageUrl:imageCache.get(id),imageHeight:150,imageAlt:'Imagen de la sesión',
 html:'<label for="imageAction">Acción</label><select id="imageAction" class="swal2-select"><option value="size">Cambiar tamaño</option><option value="replace">Reemplazar archivo</option><option value="up">Mover antes</option><option value="down">Mover después</option><option value="remove">Eliminar</option></select><label for="imageWidth">Tamaño</label><select id="imageWidth" class="swal2-select">'+[25,50,75,100].map(w=>`<option value="${w}" ${w===width?'selected':''}>${w}% del ancho</option>`).join('')+'</select>',
 showCancelButton:true,confirmButtonText:'Aplicar',cancelButtonText:'Cancelar',preConfirm:()=>({action:$('imageAction').value,width:Number($('imageWidth').value)})});
 if(!result.isConfirmed||current.idplan!==sessionId)return;
 const choice=result.value;
 if(choice.action==='replace'){const file=await pickImage();if(file&&current.idplan===sessionId&&images.some(i=>i.id===id))await run(()=>addImage(file,im.momento,images.findIndex(i=>i.id===id)));restorePosition(scroll);return;}
 if(choice.action==='remove'&&!await SisplanDialogs.confirm('¿Eliminar esta imagen de la sesión?'))return;
 await run(async()=>{
  if(current.idplan!==sessionId)return;
  if(choice.action==='size')RichEditor.resize(id,choice.width);
  else if(choice.action==='remove'){for(const m of moments)RichEditor.setBlocks(m,RichEditor.getBlocks()[m].filter(b=>b.type!=='image'||b.id!==id));}
  else if(!RichEditor.moveImage(id,choice.action==='up'?-1:1)){notify('La imagen ya está en ese extremo.');return;}
  syncImageReferences(undefined,false);changed();await save();await renderImages();
 });restorePosition(scroll);
}
async function addImage(file,moment,replaceIndex=null,blockIndex=null){
 if(!file)throw new Error('Selecciona una imagen.');
 if(file.size>2*1024*1024||!['image/png','image/jpeg'].includes(file.type))throw new Error('Usa PNG o JPG de hasta 2 MB.');
 // Guardar antes evita perder texto al refrescar tras la carga.
 if(dirty)await save();
 const form=new FormData();form.append('version',current.version);form.append('momento',moment);form.append('imagen',file);if(replaceIndex!==null)form.append('reemplazar_id',images[replaceIndex].id);
 if(blockIndex!==null)form.append('posicion_bloque',blockIndex);
 const r=await api('sesiones/'+current.idplan+'/imagenes','POST',form);
 await openSession(r.idplan,{preservePosition:true});
 $('imageFile').value='';notify('Imagen guardada en '+moment+'.',false,false);
}
async function download(format){
 if(dirty){await save();}
 const res=await fetch(`/api/sesiones/${current.idplan}/${format}`,{headers:{Authorization:'Bearer '+token}});
 if(!res.ok){const d=await res.json();throw new Error(d.error||'No se pudo generar el archivo.');}
 const url=URL.createObjectURL(await res.blob());const a=document.createElement('a');a.href=url;a.download=`${current.codigo_sesion}_R${current.version_contenido}.${format}`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 notify('Archivo descargado.');
}
$('search').oninput=renderList;$('filterArea').onchange=renderList;$('filterGrade').onchange=renderList;$('filterState').onchange=renderList;$('refresh').onclick=()=>run(list);
$('back').onclick=()=>run(async()=>{if(!await abandon())return;dirty=false;cleanupImages();location.href=`/${role}/sesiones`;});
$('logout').onclick=async()=>{if(await abandon()){dirty=false;localStorage.removeItem('sisplan_token');localStorage.removeItem('sisplan_rol');localStorage.removeItem('sisplan_nombre');localStorage.removeItem('sisplan_cambio_obligatorio');location.href='/';}};
async function createNew(){const prefs=await api('sesiones/preferencias');const r=await api('sesiones/','POST',{contenido:{...prefs,version_formulario:2}});await openSession(r.idplan);}if($('new'))$('new').onclick=()=>run(createNew);
$('save').onclick=()=>run(save);
$('submit').onclick=()=>run(()=>openPreview(true));
$('preview').onclick=()=>run(()=>openPreview(false));
if($('clone'))$('clone').onclick=()=>run(async()=>{if(dirty)await save();const r=await api('sesiones/'+current.idplan+'/clonar','POST',{version:current.version});await openSession(r.idplan);notify('Copia creada como borrador. Revisa la fecha y el contenido.');});
$('upload').onclick=()=>run(()=>addImage($('imageFile').files[0],$('imageMoment').value));
$('pdf').onclick=()=>run(()=>download('pdf'));$('docx').onclick=()=>run(()=>download('docx'));
$('approve').onclick=()=>run(async()=>{if(!await SisplanDialogs.confirm('¿Apruebas esta versión? El contenido quedará cerrado.'))return;const r=await api('sesiones/'+current.idplan+'/aprobar','PUT',{version:current.version});await openSession(r.idplan);await refreshNotifications();notify('Sesión aprobada.');});
$('observe').onclick=()=>run(async()=>{const count=SisplanReview.pendingCount?.()||0;const comment=$('comment').value.trim()||(count?'Revisa los '+count+' comentarios señalados en el documento.':'');if(!comment)throw new Error('Añade un comentario sobre el PDF o indica qué debe corregir el docente.');const r=await api('sesiones/'+current.idplan+'/observar','PUT',{version:current.version,comentario:comment});await openSession(r.idplan);await refreshNotifications();notify('Observación enviada al docente.');});
$('passwordButton').onclick=()=>$('passwordDialog').showModal();$('cancelPassword').onclick=()=>$('passwordDialog').close();
$('passwordForm').onsubmit=e=>{e.preventDefault();run(async()=>{if(dirty)throw new Error('Guarda primero la sesión antes de cambiar la contraseña.');try{const n=[...$('newPassword').value].length;if(n<8||n>24)throw new Error('La nueva clave debe tener entre 8 y 24 caracteres.');await api('auth/cambiar-clave','POST',{clave_actual:$('oldPassword').value,clave_nueva:$('newPassword').value});localStorage.removeItem('sisplan_token');localStorage.removeItem('sisplan_cambio_obligatorio');location.href='/';}catch(error){$('passwordError').textContent=error.message;SisplanDialogs.toast(error.message,true);}});};
if(localStorage.getItem('sisplan_cambio_obligatorio')==='1'){
 $('cancelPassword').hidden=true;$('passwordDialog').oncancel=e=>e.preventDefault();$('passwordDialog').showModal();$('notice').textContent='Cambia tu contraseña temporal para continuar.';
}else run(async()=>{
 const sc=await api('sesiones/catalogos');schoolAreas=sc.areas;schoolGroups=sc.grupos;
 if(sc.perfil){const name=sc.perfil.nombres+' '+sc.perfil.apellidos;$('identity').textContent=name;$('avatar').textContent=name.split(/\s+/).filter(Boolean).slice(0,2).map(n=>n[0]).join('');$('directorPortrait').hidden=sc.perfil.usuario!=='direccion.director';$('avatar').hidden=!$('directorPortrait').hidden;}
 const c=await api('curriculo/');catalog=c.items;transversals=c.transversales||[];
 $('filterArea').innerHTML='<option value="">Todas las áreas</option>'+schoolAreas.map(a=>`<option>${esc(a)}</option>`).join('');
 await list();await refreshNotifications();
 if(pageSection==='editor')await openSession(Number(document.body.dataset.sessionId));
 else if(pageSection==='nueva')await createNew();
 else if(pageSection==='inicio')await showDashboard();
 else if(['reportes','usuarios'].includes(pageSection))await SisplanReports.show(pageSection);
 else{hideViews();$('listView').hidden=false;activeMenu(pageSection);const initial=new URLSearchParams(location.search).get('estado')||({'observaciones':'Observada','aprobaciones':'Aprobada'}[pageSection]||'');$('filterState').value=initial;$('filterState').disabled=['observaciones','aprobaciones'].includes(pageSection);if(pageSection==='buscar'){$('listTitle').textContent='Buscar y reutilizar mis sesiones';$('listDescription').textContent='Consulta una sesión propia para duplicarla o reutilizar una sección.';}if(pageSection==='observaciones')$('listTitle').textContent='Sesiones observadas';if(pageSection==='aprobaciones')$('listTitle').textContent='Sesiones aprobadas';renderList();}
}).finally(()=>{$('pageLoading').hidden=true;});

function filterCatalog(){
 $('catalogItems').replaceChildren();$('transversalItems').replaceChildren();
 const filtered=catalog.filter(i=>i.area===$('f_area').value&&String(i.grado)===$('f_grado').value);
 $('catalog').innerHTML='<option value="">'+(filtered.length?'Seleccionar competencia':'Elige área y grado para consultar el catálogo')+'</option>'+filtered.map(i=>`<option value="${esc(i.id)}">${esc(i.competencia)}</option>`).join('');
 const tr=transversals.filter(i=>String(i.grado)===$('f_grado').value);
 $('transversalCatalog').innerHTML='<option value="">Seleccionar competencia transversal</option>'+tr.map(i=>`<option value="${esc(i.id)}">${esc(i.competencia)}</option>`).join('');
}
function getCurricularSnippet(text){
 if(!text)return '';
 const clean=text.trim();
 const words=clean.split(/\s+/);
 if(words.length<=2)return clean;
 let count=1;
 if(words[0].length<7){
  count=2;
  if((words[0].length+(words[1]?words[1].length:0))<8&&words.length>2)count=3;
 }
 let snippet=words.slice(0,count).join(' ').replace(/[.,:;—-]+$/,'');
 return snippet+'...';
}
function getCurricularParagraphs(text){
 if(!text)return [];
 const trimmed=text.trim();
 if(trimmed.includes('\n'))return trimmed.split(/\r?\n+/).map(p=>p.trim()).filter(Boolean);
 if(trimmed.includes('◦'))return trimmed.split(/(?=\s*◦)/).map(p=>p.trim()).filter(Boolean);
 return [trimmed];
}
function getCurricularRef(record){
 return record.paginas_pdf?.length?('Página PDF '+record.paginas_pdf.join(', ')):'';
}
function setupCatalogDelegation(target){
 const container=typeof target==='string'?$(target):target;
 if(!container||container.dataset.delegated)return;
 container.dataset.delegated='true';
 container.addEventListener('click',e=>{
  const btn=e.target.closest('.catalog-toggle-btn');
  if(!btn)return;
  e.preventDefault();
  e.stopPropagation();
  if(btn.classList.contains('catalog-expand-cap')){
   const choice=btn.closest('.catalog-choice');
   if(!choice)return;
   const collapsed=choice.querySelector('.catalog-collapsed');
   const expanded=choice.querySelector('.catalog-expanded');
   if(collapsed&&expanded){
    collapsed.hidden=true;expanded.hidden=false;
    const collapseBtn=expanded.querySelector('.catalog-collapse-cap');
    if(collapseBtn)collapseBtn.focus();
   }
   return;
  }
  if(btn.classList.contains('catalog-collapse-cap')){
   const choice=btn.closest('.catalog-choice');
   if(!choice)return;
   const collapsed=choice.querySelector('.catalog-collapsed');
   const expanded=choice.querySelector('.catalog-expanded');
   if(collapsed&&expanded){
    expanded.hidden=true;collapsed.hidden=false;
    const expandBtn=collapsed.querySelector('.catalog-expand-cap');
    if(expandBtn)expandBtn.focus();
   }
   return;
  }
  if(btn.classList.contains('catalog-expand-des-initial')){
   const itemBody=btn.closest('.catalog-desempeno-item');
   if(!itemBody)return;
   const total=parseInt(itemBody.dataset.totalParagraphs,10)||1;
   itemBody.dataset.currentStep='1';
   const collapsed=itemBody.querySelector('.catalog-collapsed');
   const prog=itemBody.querySelector('.catalog-progressive-container');
   collapsed.hidden=true;prog.hidden=false;
   const p0=prog.querySelector('[data-pindex="0"]');
   if(p0)p0.hidden=false;
   const nextBtn=prog.querySelector('.catalog-expand-des-more');
   const finalRef=prog.querySelector('.catalog-final-ref');
   const collapseBtn=prog.querySelector('.catalog-collapse-des');
   if(total<=1){
    if(nextBtn)nextBtn.hidden=true;
    if(finalRef)finalRef.hidden=false;
    if(collapseBtn){collapseBtn.hidden=false;collapseBtn.focus();}
   }else{
    if(nextBtn){
     if(p0)p0.appendChild(nextBtn);
     nextBtn.hidden=false;
     nextBtn.focus();
    }
    if(finalRef)finalRef.hidden=true;
    if(collapseBtn)collapseBtn.hidden=true;
   }
   return;
  }
  if(btn.classList.contains('catalog-expand-des-more')){
   const itemBody=btn.closest('.catalog-desempeno-item');
   if(!itemBody)return;
   const total=parseInt(itemBody.dataset.totalParagraphs,10)||1;
   let currentStep=parseInt(itemBody.dataset.currentStep,10)||1;
   currentStep++;
   itemBody.dataset.currentStep=String(currentStep);
   const prog=itemBody.querySelector('.catalog-progressive-container');
   const nextP=prog.querySelector(`[data-pindex="${currentStep-1}"]`);
   if(nextP)nextP.hidden=false;
   const nextBtn=btn;
   const finalRef=prog.querySelector('.catalog-final-ref');
   const collapseBtn=prog.querySelector('.catalog-collapse-des');
   if(currentStep>=total){
    if(nextBtn)nextBtn.hidden=true;
    if(finalRef)finalRef.hidden=false;
    if(collapseBtn){collapseBtn.hidden=false;collapseBtn.focus();}
   }else{
    if(nextP)nextP.appendChild(nextBtn);
    nextBtn.hidden=false;
    nextBtn.focus();
   }
   return;
  }
  if(btn.classList.contains('catalog-collapse-des')){
   const itemBody=btn.closest('.catalog-desempeno-item');
   if(!itemBody)return;
   const total=parseInt(itemBody.dataset.totalParagraphs,10)||1;
   itemBody.dataset.currentStep='0';
   const collapsed=itemBody.querySelector('.catalog-collapsed');
   const prog=itemBody.querySelector('.catalog-progressive-container');
   prog.querySelectorAll('.catalog-paragraph').forEach(p=>{if(p.dataset.pindex!=='0')p.hidden=true;});
   prog.hidden=true;collapsed.hidden=false;
   const nextBtn=prog.querySelector('.catalog-expand-des-more');
   const finalRef=prog.querySelector('.catalog-final-ref');
   const collapseBtn=prog.querySelector('.catalog-collapse-des');
   const p0=prog.querySelector('[data-pindex="0"]');
   if(total<=1){
    if(nextBtn)nextBtn.hidden=true;
    if(finalRef)finalRef.hidden=false;
    if(collapseBtn)collapseBtn.hidden=false;
   }else{
    if(nextBtn&&p0){
     p0.appendChild(nextBtn);
     nextBtn.hidden=false;
    }
    if(finalRef)finalRef.hidden=true;
    if(collapseBtn)collapseBtn.hidden=true;
   }
   const initialBtn=collapsed.querySelector('.catalog-expand-des-initial');
   if(initialBtn)initialBtn.focus();
   return;
  }
 });
}
function choices(item,target,transversal=false){
 const container=$(target);if(!container)return;
 setupCatalogDelegation(target);
 if(!item){container.innerHTML='';return;}
 const keys=transversal?['desempenos']:['capacidades','desempenos'];
 container.innerHTML=keys.map(key=>{
  const title=key==='capacidades'?'Capacidades':('Desempeños de '+item.grado+'.º');
  const records=item[key+'_detalle']||[];
  return `<fieldset><legend>${title} que deseas incluir</legend><div class="catalog-choices">${records.map(record=>{
   const refText=getCurricularRef(record);
   if(key==='capacidades'){
    const snippet=getCurricularSnippet(record.texto);
    return `<label class="catalog-choice" for="cb_${esc(record.id)}"><input type="checkbox" id="cb_${esc(record.id)}" data-key="capacidades" value="${esc(record.id)}" checked><span class="catalog-item-body"><span class="catalog-collapsed"><span class="catalog-snippet">${esc(snippet)}</span> <button type="button" class="catalog-toggle-btn catalog-expand-cap" aria-expanded="false" title="Ver texto completo de la capacidad">[Ver más]</button></span><span class="catalog-expanded" hidden><span class="catalog-full-text">${esc(record.texto)}</span>${refText?`<small class="catalog-ref catalog-final-ref">${esc(refText)}</small>`:''}<button type="button" class="catalog-toggle-btn catalog-collapse-cap" aria-expanded="true" title="Contraer capacidad">[Ver menos]</button></span></span></label>`;
   }else{
    const snippet=getCurricularSnippet(record.texto);
    const paragraphs=getCurricularParagraphs(record.texto);
    return `<label class="catalog-choice" for="cb_${esc(record.id)}"><input type="checkbox" id="cb_${esc(record.id)}" data-key="desempenos" value="${esc(record.id)}"><span class="catalog-item-body catalog-desempeno-item" data-total-paragraphs="${paragraphs.length}" data-current-step="0"><span class="catalog-collapsed"><span class="catalog-snippet">${esc(snippet)}</span> <button type="button" class="catalog-toggle-btn catalog-expand-des-initial" aria-expanded="false" title="Ver texto del desempeño">[Ver más]</button></span><span class="catalog-progressive-container" hidden><span class="catalog-paragraphs">${paragraphs.map((p,idx)=>`<span class="catalog-paragraph" data-pindex="${idx}" ${idx>0?'hidden':''}>${esc(p)}${idx===0&&paragraphs.length>1?` <button type="button" class="catalog-toggle-btn catalog-expand-des-more" aria-expanded="false" title="Ver siguiente párrafo">[Ver más]</button>`:''}</span>`).join('')}</span><span class="catalog-progressive-footer">${refText?`<small class="catalog-ref catalog-final-ref" ${paragraphs.length>1?'hidden':''}>${esc(refText)}</small>`:''}<button type="button" class="catalog-toggle-btn catalog-collapse-des" ${paragraphs.length>1?'hidden':''} aria-expanded="true" title="Contraer desempeño">[Ver menos]</button></span></span></span></label>`;
   }
  }).join('')}</div></fieldset>`;
 }).join('');
}
$('catalog').onchange=()=>choices(catalog.find(i=>i.id===$('catalog').value),'catalogItems');
$('transversalCatalog').onchange=()=>choices(transversals.find(i=>i.id===$('transversalCatalog').value),'transversalItems',true);
function selectionRecords(item,key,target){const ids=new Set([...$(target).querySelectorAll(`input[data-key="${key}"]:checked`)].map(n=>n.value));return item[key+'_detalle'].filter(r=>ids.has(r.id));}
async function addSelection(transversal){
 const item=(transversal?transversals:catalog).find(i=>i.id===$(transversal?'transversalCatalog':'catalog').value);if(!item){notify('Selecciona una competencia.',true);return;}
 const target=transversal?'transversalItems':'catalogItems';const selected={...item,capacidades:transversal?[]:selectionRecords(item,'capacidades',target),desempenos:selectionRecords(item,'desempenos',target)};
 if(!selected.desempenos.length){notify('Selecciona al menos un desempeño que trabajarás en esta sesión.',true);return;}
 const field=transversal?'competencia_transversal':'competencias';if($('f_'+field).value.trim()&&!await SisplanDialogs.confirm('Se actualizarán los campos curriculares con las competencias elegidas. Revisa los textos personalizados antes de continuar.'))return;
 selections=selections.filter(i=>i.id!==item.id);selections.push(selected);curriculumTouched=true;detachCurriculum=false;selectedCatalog=null;applySelectedTexts(transversal);renderChosen();changed();notify('Aprendizajes añadidos. Puedes editar los textos.',false,false);
}
function applySelectedTexts(transversal){
 const selected=selections.filter(i=>!!i.transversal===transversal);
 const competenceField=transversal?'competencia_transversal':'competencias';$('f_'+competenceField).value=selected.map(i=>i.competencia).join('\n');RichEditor.set(competenceField);
 for(const key of transversal?['desempenos']:['capacidades','desempenos']){
  const value=[];for(const item of selected){if(selected.length>1)value.push({type:'heading',runs:[{text:item.competencia}]});if(item[key].length)value.push({type:'list',ordered:false,items:item[key].map(r=>[{text:r.texto}])});}
  RichEditor.setBlocks(transversal?'desempenos_transversales':key,value);
 }
 $('provenance').textContent='Catálogo curricular CNEB · '+(current?.contenido.curriculo?.version||'primaria-2026-v2.1')+' · textos seleccionados editables';
}
function renderChosen(){
 for(const [target,transversal] of [['curriculumChosen',false],['transversalChosen',true]]){
  $(target).innerHTML=selections.filter(i=>!!i.transversal===transversal).map(i=>`<article class="curriculum-card"><strong>${esc(i.competencia)}</strong><small>${transversal?'':(i.capacidades.length+' capacidades · ')}${i.desempenos.length} desempeños</small>${canEdit()?`<button type="button" class="secondary" data-remove-curriculum="${esc(i.id)}">Quitar selección</button>`:''}</article>`).join('');
  $(target).querySelectorAll('[data-remove-curriculum]').forEach(button=>button.onclick=async()=>{if(!await SisplanDialogs.confirm('Se actualizarán los textos del catálogo seleccionado. ¿Continuar?'))return;const item=selections.find(i=>i.id===button.dataset.removeCurriculum);selections=selections.filter(i=>i.id!==item.id);curriculumTouched=true;applySelectedTexts(!!item.transversal);renderChosen();changed();});
 }
}
$('applyCatalog').onclick=()=>addSelection(false);$('addTransversal').onclick=()=>addSelection(true);
for(const key of ['area','grado'])$('f_'+key).addEventListener('change',async()=>{
 const source=selections.length?(selections.find(i=>!i.transversal)||selections[0]):current?.contenido.curriculo?.original;
 if(source&&((!source.transversal&&source.area!==$('f_area').value)||String(source.grado)!==$('f_grado').value)){
  if(!await SisplanDialogs.confirm('Los aprendizajes seleccionados corresponden a otro grupo o área. ¿Conservar los textos y desvincular el catálogo para revisarlos?')){$('f_area').value=source.area==='Competencias transversales'?$('f_area').value:source.area;$('f_grado').value=source.grado;}
  else{detachCurriculum=true;curriculumTouched=true;selections=[];selectedCatalog=null;renderChosen();$('provenance').textContent='Textos conservados para revisión; selección curricular desvinculada.';}
 }
 filterCatalog();changed();
});
function renderGroups(){
 let wrapper=$('groupChooser');if(!wrapper){wrapper=document.createElement('div');wrapper.id='groupChooser';$('teacherName').closest('.teacher-summary').append(wrapper);}
 const available=schoolGroups.filter(g=>g.anio===$('f_anio').value);
 for(const key of ['grado','seccion']){const field=$('f_'+key);if(field.tagName==='SELECT')field.disabled=!canEdit()||available.length>0;else field.readOnly=available.length>0;}
 wrapper.replaceChildren();if(!available.length)return;
 if(available.length===1){const g=available[0];wrapper.className='group-summary';wrapper.textContent=`Grupo asignado: ${g.grado}.º ${g.seccion} · ${g.anio}`;if(canEdit()){$('f_grado').value=g.grado;$('f_seccion').value=g.seccion;filterCatalog();}return;}
 if(!canEdit())return;const label=document.createElement('label');label.textContent='Grupo asignado';const select=document.createElement('select');select.append(new Option('Seleccionar grupo',''));
 for(const g of available){const option=new Option(`${g.grado}.º ${g.seccion} · ${g.anio}`,g.idgrupo);option.selected=g.grado===$('f_grado').value&&g.seccion===$('f_seccion').value;select.append(option);}
 select.onchange=()=>{const group=available.find(g=>String(g.idgrupo)===select.value);if(group){$('f_grado').value=group.grado;$('f_seccion').value=group.seccion;$('f_grado').dispatchEvent(new Event('change'));}};label.append(select);wrapper.append(label);
}
$('f_anio').addEventListener('change',()=>{const previous=$('f_grado').value;renderGroups();if(previous!==$('f_grado').value)$('f_grado').dispatchEvent(new Event('change'));filterCatalog();});
if($('reuse'))$('reuse').onclick=()=>{
 const choices=sessions.filter(s=>s.idplan!==current.idplan);$('reuseSource').innerHTML=choices.map(s=>`<option value="${s.idplan}">${esc(s.tema||'Sin título')} · ${esc(s.area)} · ${esc(s.codigo_sesion||"#"+s.idplan)} · R${s.version_contenido||1}</option>`).join('');
 if(!choices.length){notify('Primero crea otra sesión propia para reutilizar su contenido.');return;}$('reuseDialog').showModal();
};
$('cancelReuse').onclick=()=>$('reuseDialog').close();
$('confirmReuse').onclick=()=>run(async()=>{if(dirty)await save();const r=await api(`sesiones/${current.idplan}/reutilizar`,'POST',{version:current.version,origen:Number($('reuseSource').value),seccion:$('reuseSection').value});$('reuseDialog').close();await openSession(r.idplan);notify('Sección reutilizada. Revisa el contenido antes de enviar.');});

RichEditor.setRemoveHandler(id=>{images=images.filter(i=>i.id!==id);changed();renderImages();});

async function autoSave(){if(!dirty||!canEdit())return;if(busy){autosaveTimer=setTimeout(autoSave,500);return;}try{await save(true);}catch(e){notify(e.message,true,false);}}

function timingHint(){
 const total=Number($('f_duracion').value),times=moments.map(m=>$('f_tiempo_'+m).value.trim());
 const filled=times.every(t=>/^\d+(?:\s*min(?:utos)?)?$/.test(t)),sum=filled?times.reduce((n,t)=>n+parseInt(t),0):0;
 $('timingNote').className='timing-note'+(total&&filled&&sum!==total?' error':'');
 $('timingNote').textContent=!total?'Indica la duración total antes de enviar. Los tiempos por momento son opcionales.':filled?(sum===total?`Tiempos distribuidos: ${sum} de ${total} minutos.`:`Los tiempos suman ${sum} minutos; la duración total es ${total}. Revisa la distribución antes de enviar.`):`Duración: ${total} minutos. Puedes completar los tiempos de cada momento cuando los tengas.`;
}
function hideViews(){for(const id of ['dashboardView','listView','detailView','futureView','pageLoading','reportsView']){const view=$(id);if(view)view.hidden=true;}}
function activeMenu(section){document.querySelectorAll('.app-sidebar [data-section]').forEach(link=>{if(link.dataset.section===section)link.setAttribute('aria-current','page');else link.removeAttribute('aria-current');});}
async function showDashboard(){
 hideViews();$('dashboardView').hidden=false;activeMenu('inicio');$('dashboardCounts').textContent='Cargando indicadores…';
 const data=await api('panel/?anio='+encodeURIComponent($('dashboardYear').value));
 $('dashboardYear').innerHTML=data.anios.map(year=>`<option ${year===data.anio?'selected':''}>${esc(year)}</option>`).join('');
 const metrics=[['Total',role==='docente'?'Mis sesiones':'Total de sesiones',data.total,'Todas las sesiones del año','▤'],...Object.entries(data.estados).map(([state,count])=>[state,state,count,({Borrador:'En preparación',Pendiente:'En revisión por Dirección',Observada:'Requieren ajustes',Aprobada:'Sesiones validadas'})[state],({Borrador:'✎',Pendiente:'◷',Observada:'!',Aprobada:'✓'})[state]])];
 $('dashboardCounts').className='dashboard-stats'+(role==='direccion'?' direction':'');
 $('dashboardCounts').innerHTML=metrics.map(([state,label,count,note,icon])=>`<article class="metric ${esc(state)}"><div class="metric-icon" aria-hidden="true"><svg aria-hidden="true"><use href="/static/img/icons.svg#${({Total:'file',Borrador:'edit',Pendiente:'clock',Observada:'alert',Aprobada:'check'})[state]}"></use></svg></div><div><strong>${count}</strong><span>${label}</span><small>${note}</small></div></article>`).join('');
 $('dashboardRecent').innerHTML=data.recientes.length?`<table><thead><tr><th>Sesión</th>${role==='direccion'?'<th>Docente</th>':''}<th>Área</th><th>Grupo</th><th>Estado</th></tr></thead><tbody>${data.recientes.map(i=>`<tr><td><a href="/${role}/sesion/${i.idplan}">${esc(i.tema||'Sin título')}</a><small>${esc(i.codigo_sesion||'')} · R${i.version_contenido||1} · ${esc(i.fechasesion||'Sin fecha')}</small></td>${role==='direccion'?`<td>${esc(i.docente)}</td>`:''}<td>${esc(i.area||'Por definir')}</td><td>${esc([i.grado?i.grado+'.º':'',i.seccion].filter(Boolean).join(' ')||'Por definir')}</td><td><span class="badge ${esc(i.estado)}">${esc(i.estado)}</span></td></tr>`).join('')}</tbody></table>`:'<p class="empty">Todavía no hay sesiones para este año.</p>';
 $('dashboardNotices').innerHTML=data.avisos.length?data.avisos.map(i=>`<div class="work-notice"><a href="/${role}/sesion/${i.idplan}">${esc(i.tema||'Sesión sin título')}</a><p>${esc(i.area||'Área por definir')} · ${esc(i.estado)}</p></div>`).join(''):'<p class="empty">No hay sesiones que requieran atención en este momento.</p>';
 $('dashboardSummary').innerHTML=Object.entries(data.estados).map(([state,count])=>`<div class="summary-row"><span>${state}</span><div class="bar ${state}" aria-hidden="true"><span style="width:${data.total?Math.round(count*100/data.total):0}%"></span></div><strong>${count}</strong></div>`).join('');
 $('dashboardActivity').innerHTML=data.actividad.length?data.actividad.map(e=>`<div class="activity-row"><span class="activity-dot" aria-hidden="true"></span><p><a href="/${role}/sesion/${e.idplan}">${esc(e.tema||'Sesión')}</a> · ${esc(e.accion)}<small>${esc(e.actor)} · ${esc(localTime(e.fecha))}</small></p></div>`).join(''):'<p class="empty">Sin actividad registrada para este año.</p>';
 if($('dashboardTeachers'))$('dashboardTeachers').innerHTML=data.por_docente.length?data.por_docente.map(i=>`<div class="teacher-row"><span>${esc(i.docente)}<strong>${i.cantidad}</strong></span><div class="bar" aria-hidden="true"><span style="width:${Math.round(i.cantidad*100/data.total)}%"></span></div></div>`).join(''):'<p class="empty">Sin sesiones recibidas.</p>';
}
$('dashboardYear').onchange=()=>run(showDashboard);
function menu(open){const small=window.innerWidth<=800,wasOpen=document.body.classList.contains('menu-open');document.body.classList.toggle('menu-open',open);$('appSidebar').inert=small&&!open;document.querySelector('.app-content').inert=small&&open;$('menuToggle').setAttribute('aria-expanded',String(open));$('menuBackdrop').hidden=!open;if(open)$('sidebarClose').focus();else if(wasOpen)$('menuToggle').focus();}
$('menuToggle').onclick=()=>menu(!document.body.classList.contains('menu-open'));$('menuBackdrop').onclick=()=>menu(false);$('sidebarClose').onclick=()=>menu(false);window.addEventListener('resize',()=>menu(false));menu(false);window.addEventListener('keydown',event=>{if(event.key==='Escape')menu(false);});
function syncImageReferences(bloques=RichEditor.getBlocks(),redraw=true){
 const referenced=new Map();for(const m of moments)for(const block of bloques[m]||[])if(block.type==='image')referenced.set(block.id,m);
 for(const im of images)imageRegistry.set(im.id,structuredClone(im));
 const next=[];for(const [id,moment] of referenced){const im=imageRegistry.get(id);if(im)next.push({...im,momento:moment});}
 const differs=JSON.stringify(next)!==JSON.stringify(images);images=next;if(differs&&redraw)renderImages();
}
RichEditor.setImageHandler((file,moment,index)=>run(()=>addImage(file,moment,null,index)));
RichEditor.setImageEditHandler(editImage);
RichEditor.setPresenceHandler(()=>{syncImageReferences();changed();});
window.addEventListener('sisplan:paste-images',()=>notify('Pega el texto y añade las imágenes con Insertar imagen para conservarlas en la sesión.',false,false));

async function openPreview(forSend=false){
 if(forSend){
  const absent=required.filter(k=>!hasRequired(k));markMissing(absent);
  if(absent.length){showMissing(absent);return;}
 }
 if(dirty)await save();
 const response=await fetch(`/api/sesiones/${current.idplan}/${forSend?'revision-previa':'pdf'}`,{headers:{Authorization:'Bearer '+token}});
 if(!response.ok){const body=await response.json();throw new Error(body.error||'No se pudo generar la vista previa.');}
 const revision=forSend?Number(response.headers.get('X-SISPLAN-Revision')):current.version_contenido;
 if(forSend&&(revision!==current.version_contenido||Number(response.headers.get('X-SISPLAN-Version'))!==current.version))throw new Error('La sesión cambió en otra ventana. Vuelve a abrirla para revisar el contenido actual.');
 if(previewURL)URL.revokeObjectURL(previewURL);previewURL=URL.createObjectURL(await response.blob());
 reviewContext=forSend?{id:current.idplan,version:current.version,revision,token:response.headers.get('X-SISPLAN-Confirmacion')}:null;
 $('previewTitle').textContent=forSend?'Revisar antes de enviar':'Vista previa de la sesión';
 $('previewMeta').textContent=`${current.codigo_sesion} · Revisión ${revision} · ${current.estado}`;
 $('previewFrame').src=previewURL;$('previewFallback').href=previewURL;
 $('previewConfirmation').hidden=!forSend;$('reviewChecked').checked=false;$('confirmSend').disabled=true;$('reviewError').textContent='';
 $('previewDialog').showModal();
}
function clearPreview(){reviewContext=null;$('previewFrame').removeAttribute('src');$('previewFallback').removeAttribute('href');if(previewURL){URL.revokeObjectURL(previewURL);previewURL=null;}}
$('closePreview').onclick=()=>$('previewDialog').close();$('previewDialog').addEventListener('close',clearPreview);
$('reviewChecked').onchange=()=>$('confirmSend').disabled=!$('reviewChecked').checked;
$('confirmSend').onclick=()=>run(async()=>{
 if(!reviewContext||!$('reviewChecked').checked)throw new Error('Confirma que revisaste la sesión.');
 if(dirty||current.idplan!==reviewContext.id||current.version_contenido!==reviewContext.revision)throw new Error('Hay cambios posteriores a la vista previa. Cierra y vuelve a revisar la sesión.');
 try{
  const r=await api(`sesiones/${reviewContext.id}/enviar`,'POST',{version:reviewContext.version,confirmacion:reviewContext.token,confirmado:true});
  $('previewDialog').close();await openSession(r.idplan);await refreshNotifications();notify('Sesión revisada y enviada a Dirección.');
 }catch(e){$('reviewError').textContent=e.message;throw e;}
});
async function refreshNotifications(more=false){
 const result=await api('notificaciones/'+(more&&notificationNext?'?antes='+notificationNext:''));
 notificationRows=more?[...notificationRows,...result.items]:result.items;notificationNext=result.siguiente;
 $('notificationCount').textContent=String(result.no_leidas);$('notificationButton').setAttribute('aria-label',`Notificaciones: ${result.no_leidas} sin leer`);
 $('moreNotifications').hidden=!notificationNext;
 $('notificationItems').innerHTML=notificationRows.length?notificationRows.map(n=>`<article class="notification-item ${n.leida_en?'read':'unread'}"><p><strong>${esc(n.accion==='Enviada'?'Sesión enviada a Dirección':n.accion==='Observada'?'Corrección requerida':'Sesión aprobada')}</strong> · ${n.leida_en?'Leída':'Sin leer'}</p><p>${esc(n.codigo_sesion)} · R${n.revision_contenido} ${n.tema?'· '+esc(n.tema):''}</p><p>${esc(n.actor)} · ${esc(localTime(n.fecha))}</p>${n.comentario?`<p>${esc(n.comentario)}</p>`:''}<div class="actions"><a href="${esc(n.url)}" data-notification="${n.idnotificacion}">Ver sesión</a>${!n.leida_en?`<button class="secondary" data-read="${n.idnotificacion}">Marcar como leída</button>`:''}</div></article>`).join(''):'<p>No tienes notificaciones.</p>';
 $('notificationItems').querySelectorAll('[data-notification]').forEach(link=>link.onclick=e=>{e.preventDefault();run(async()=>{if(!await abandon())return;await api('notificaciones/'+link.dataset.notification+'/leida','PUT',{});location.href=link.href;});});
 $('notificationItems').querySelectorAll('[data-read]').forEach(b=>b.onclick=()=>run(async()=>{await api('notificaciones/'+b.dataset.read+'/leida','PUT',{});await refreshNotifications();}));
}
$('notificationButton').onclick=()=>run(async()=>{await refreshNotifications();$('notificationsDialog').showModal();});
$('closeNotifications').onclick=()=>$('notificationsDialog').close();$('refreshNotifications').onclick=()=>run(()=>refreshNotifications());$('moreNotifications').onclick=()=>run(()=>refreshNotifications(true));

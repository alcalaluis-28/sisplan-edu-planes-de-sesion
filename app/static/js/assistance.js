'use strict';
const aiLabels={proposito:'Propósito',criterios:'Criterios',evidencia:'Evidencia',instrumento:'Instrumento',enfoque:'Enfoque',acciones:'Acciones observables',preparacion:'Preparación',materiales:'Materiales',inicio:'Inicio',desarrollo:'Desarrollo',cierre:'Cierre',recursos_inicio:'Recursos de inicio',recursos_desarrollo:'Recursos de desarrollo',recursos_cierre:'Recursos de cierre',tiempo_inicio:'Minutos de inicio',tiempo_desarrollo:'Minutos de desarrollo',tiempo_cierre:'Minutos de cierre'};
const aiTimes=['tiempo_inicio','tiempo_desarrollo','tiempo_cierre'];
let aiBusy=false,aiProposals=new Map(),aiPending=new Map();
window.SisplanAI={
 status:null,
 errorReason(code){
  const reasons={credenciales:'Gemini rechazó la clave o los permisos del proyecto. Revisa el acceso a la API en Google AI Studio',solicitud_rechazada:'Gemini rechazó los parámetros de la solicitud. Revisa el modelo y la configuración del conector',modelo_no_disponible:'El modelo no está disponible para este proyecto',cuota_proveedor:'Se alcanzó una cuota de Gemini. Revisa los límites de tu proyecto en Google AI Studio',contenido_bloqueado:'Gemini bloqueó el contenido. Revisa el título y el contexto pedagógico',tiempo_agotado:'Gemini no respondió dentro del tiempo permitido. Puedes volver a intentarlo más tarde',configuracion:'Revisa AI_PROVIDER y AI_MODEL en la configuración del servidor',respuesta_no_valida:'Gemini respondió, pero la propuesta estaba incompleta o no cumplía la estructura de la sesión. No se aplicó una propuesta parcial',proveedor:'Gemini devolvió un error del servicio. Puedes volver a intentarlo más tarde',proveedor_temporal:'Gemini está temporalmente no disponible o devolvió un error interno. Espera unos minutos antes de volver a intentarlo',conexion:'El servidor de SISPLAN no pudo completar la conexión con Gemini. Revisa Internet, el proxy o el firewall de ese equipo',dns:'El servidor de SISPLAN no pudo resolver la dirección de Gemini. Revisa la conexión y el DNS de ese equipo',certificado:'No se pudo verificar la conexión segura con Gemini. Revisa la fecha del equipo y los certificados del proxy o antivirus'};
  return reasons[code]||'No se pudo completar la generación con Gemini. No hay un motivo detallado disponible para este intento';
 },
 setQuota(status){
  SisplanAI.status=status;
  if($('aiQuota'))$('aiQuota').textContent=`Tu consumo de IA: ${status.usadas_hoy}/${status.limite_diario} hoy · ${status.usadas_mes}/${status.limite_mensual} este mes. Límites por docente; reinicio según hora de Lima.`;
 },
 async refreshQuota(id){
  try{const status=await api('asistencia/estado');if(current?.idplan===id){SisplanAI.setQuota(status);SisplanAI.syncEligibility();}}catch(e){/* El contador se actualizará al volver a abrir la sesión. */}
 },
 missing(){
  const absent=[];for(const [key,label] of [['tema','título'],['area','área'],['grado','grado'],['duracion','duración (1 a 1440 minutos)']]){const v=$('f_'+key)?.value.trim();if(!v||(key==='duracion'&&(!/^\d+$/.test(v)||+v<1||+v>1440)))absent.push(label);}
  const chosen=selections,main=chosen.filter(i=>!i.transversal),tr=chosen.filter(i=>i.transversal);
  if(!main.length||main.some(i=>!i.capacidades.length||!i.desempenos.length))absent.push('competencias, capacidades y desempeños del área');
  if(!tr.length||tr.some(i=>!i.desempenos.length))absent.push('competencia y desempeños transversales');
  if(chosen.some(i=>String(i.grado)!==$('f_grado').value||(!i.transversal&&i.area!==$('f_area').value)))absent.push('aprendizajes correspondientes al área y grado');
  return absent;
 },
 syncEligibility(){
  if(!$('aiGenerate'))return;const missing=SisplanAI.missing(),s=SisplanAI.status;
  $('aiPrerequisites').textContent=missing.length?'Para utilizar la IA, falta completar: '+missing.join('; ')+'.':'Datos mínimos completos. Puedes completar los campos vacíos con IA o continuar manualmente.';
  $('aiOptions').hidden=!!missing.length;$('aiGenerate').hidden=!!missing.length;
  $('aiGenerate').disabled=aiBusy||!s?.configurada||(!aiPending.has(current?.idplan)&&(s.usadas_hoy>=s.limite_diario||s.usadas_mes>=s.limite_mensual));
 },
 async show(){
  const box=$('aiPanel');if(!box)return;box.hidden=!canEdit();if(!canEdit())return;
  box.innerHTML='<h2>✦ Autocompletar con IA</h2><p id="aiStatus" role="status">Consultando disponibilidad…</p><p id="aiQuota" role="status"></p><div id="aiControls"></div><div id="aiProposals"></div>';
  try{
   const id=current.idplan,status=await api('asistencia/estado');if(current.idplan!==id)return;
   $('aiStatus').textContent=status.mensaje;
   SisplanAI.setQuota(status);
   $('aiControls').innerHTML=`<p id="aiPrerequisites" role="status"></p><div id="aiOptions"><p>Completa título, área, grado, duración y selecciona aprendizajes del catálogo. Se enviará ese contexto curricular y, al proponer momentos, el propósito y los criterios que ya estén escritos y no se estén generando juntos. No se envían tu perfil, cuenta, firmas ni imágenes; revisa que los textos no incluyan datos personales.</p><details><summary>Opciones avanzadas de generación</summary><label>Modo<select id="aiMode"><option value="vacios">Completar campos vacíos</option><option value="seleccionados">Proponer cambios en campos seleccionados</option></select></label><details><summary>Elegir campos para proponer</summary><div class="ai-fields">${Object.entries(aiLabels).filter(([k])=>!aiTimes.includes(k)&&!k.startsWith('recursos_')).map(([k,label])=>`<label class="catalog-choice"><input type="checkbox" value="${k}" checked><span>${esc(label)}</span></label>`).join('')}<label class="catalog-choice"><input type="checkbox" value="tiempos" checked><span>Distribución de tiempos (los tres momentos)</span></label></div></details></details><p>Al completar vacíos, el texto se coloca y guarda directamente en los campos del borrador para que lo revises y edites. Los cambios en campos ya escritos se presentan aparte. Las competencias y desempeños se toman del catálogo; las imágenes se conservan. La sesión solo se envía a Dirección cuando la revisas y confirmas.</p></div><button id="aiGenerate" type="button" ${!status.configurada||aiBusy||status.usadas_hoy>=status.limite_diario||status.usadas_mes>=status.limite_mensual?'disabled':''}>${aiBusy?'Completando borrador…':'Completar campos vacíos con IA'}</button>`;
   $('aiGenerate').onclick=()=>SisplanAI.generate();$('aiMode').onchange=()=>{$('aiGenerate').textContent=$('aiMode').value==='vacios'?'Completar campos vacíos con IA':'Generar propuestas para revisar';};SisplanAI.syncEligibility();
   try{
    const history=await api('asistencia/sesiones/'+id);if(current.idplan!==id)return;
    const latest=history.items.find(r=>r.estado==='lista'&&Object.keys(r.campos).some(k=>!r.aceptaciones.some(a=>a.campos.includes(k))));
    if(latest&&!aiProposals.has(id))aiProposals.set(id,latest);
    const cached=aiProposals.get(id),fresh=history.items.find(r=>r.idsolicitud===cached?.idsolicitud);
    if(fresh)Object.assign(cached,{contexto_vigente:fresh.contexto_vigente,campos_aplicables:fresh.campos_aplicables,aceptaciones:fresh.aceptaciones});
    const log=document.createElement('details');log.innerHTML='<summary>Registro de asistencia (últimas 10 solicitudes)</summary>'+history.items.map(r=>`<p>${esc(localTime(r.fecha))} · ${esc(r.modelo)} · ${esc(r.prompt_version)} · ${esc(r.estado)} · ${r.aceptaciones.length?'Aceptado: '+esc(r.aceptaciones.flatMap(a=>a.campos).map(k=>aiLabels[k]).join(', ')):'Sin campos aceptados'}${r.estado==='fallida'?'<br>Motivo: '+esc(SisplanAI.errorReason(r.error)):''}</p>`).join('');box.append(log);
   }catch(e){/* El editor manual y las propuestas de esta pestaña siguen disponibles. */}
   SisplanAI.render();
  }catch(e){$('aiStatus').textContent='Asistencia no disponible. Puedes seguir editando manualmente. '+e.message;}
 },
 async generate(){
  if(aiBusy||busy||!canEdit())return;const missing=SisplanAI.missing();if(missing.length){SisplanAI.syncEligibility();notify('Completa antes: '+missing.join('; '),true,false);return;}
  let base=aiPending.get(current.idplan)||null;
  if(!base)await run(async()=>{if(dirty)await save();const fields=[...$('aiControls').querySelectorAll('input:checked')].flatMap(i=>i.value==='tiempos'?aiTimes:[i.value]);if(SisplanAI.missing().length)throw new Error('Completa los datos mínimos y la selección curricular.');base={id:current.idplan,revision:current.version_contenido,modo:$('aiMode').value,campos:fields};});
  if(!base)return;aiBusy=true;$('aiGenerate').disabled=true;$('aiGenerate').textContent='Generando propuesta…';$('aiStatus').textContent='Generando propuesta. Puedes seguir redactando; tus cambios se conservarán.';
  aiPending.set(base.id,base);try{
   const r=await api('asistencia/sesiones/'+base.id,'POST',{revision:base.revision,modo:base.modo,campos:base.campos});
   if(r.estado==='generando')throw new Error('La solicitud sigue en curso. Reintenta la misma acción para consultar su resultado sin generar otra.');
   aiPending.delete(base.id);
   if(r.estado!=='lista'){
    throw new Error(SisplanAI.errorReason(r.error)+'. No se modificó tu sesión; puedes seguir completándola manualmente.');
   }
   aiProposals.set(base.id,r);if(current?.idplan===base.id){
    const history=await api('asistencia/sesiones/'+base.id),fresh=history.items.find(item=>item.idsolicitud===r.idsolicitud);
    if(fresh)Object.assign(r,{contexto_vigente:fresh.contexto_vigente,campos_aplicables:fresh.campos_aplicables,aceptaciones:fresh.aceptaciones});
    if(current?.idplan!==base.id)return;
    SisplanAI.render();
    if(base.modo==='vacios')await SisplanAI.apply(r,null,true);
    else $('aiStatus').textContent='Revisa los cambios propuestos. Puedes aplicarlos juntos o por campo; tu texto actual sigue en el borrador.';
   }
  }catch(e){if(e.status&&e.status<500)aiPending.delete(base.id);notify(e.message,true,false);if($('aiStatus'))$('aiStatus').textContent=e.message;}
  finally{aiBusy=false;await SisplanAI.refreshQuota(base.id);if($('aiGenerate')){$('aiGenerate').disabled=false;$('aiGenerate').textContent=aiPending.has(base.id)?'Consultar intento pendiente':'Completar campos vacíos con IA';SisplanAI.syncEligibility();}}
 },
 async apply(r,fields=null,onlyEmpty=false){
  if(busy){$('aiStatus').textContent='Propuesta disponible. Espera a que termine la acción actual y pulsa Aplicar propuestas compatibles al formulario.';return;}
  await run(async()=>{
   if(current?.idplan!==r.idplan||!canEdit())return;
   if(dirty)await save();
   // Consultar de nuevo tras guardar: no usar una revisión o un contexto anterior.
   const history=await api('asistencia/sesiones/'+r.idplan);
   const fresh=history.items.find(item=>item.idsolicitud===r.idsolicitud);
   if(!fresh)throw new Error('No se encontró la propuesta. Vuelve a abrir la sesión para consultarla.');
   Object.assign(r,{contexto_vigente:fresh.contexto_vigente,campos_aplicables:fresh.campos_aplicables,aceptaciones:fresh.aceptaciones});
   SisplanAI.render();
   if(!fresh.contexto_vigente){$('aiStatus').textContent='La propuesta quedó desactualizada porque cambió el contexto curricular. Conservamos tus campos y los textos propuestos para consulta. Completa la selección curricular antes de generar nuevamente.';return;}
   let keys=(fields||Object.keys(r.campos)).filter(k=>fresh.campos_aplicables.includes(k));
   if(onlyEmpty)keys=keys.filter(k=>!current.contenido[k]?.trim());
   if(!aiTimes.every(k=>keys.includes(k)))keys=keys.filter(k=>!aiTimes.includes(k));
   if(!keys.length){$('aiStatus').textContent='No hay campos compatibles para completar. Se conservaron los campos que editaste; los textos propuestos siguen disponibles para consulta.';return;}
   const result=await api('asistencia/sesiones/'+r.idplan+'/aplicar','POST',{version:current.version,idsolicitud:r.idsolicitud,campos:Object.fromEntries(keys.map(k=>[k,r.campos[k]]))});
   r.aceptaciones.push({campos:keys});await openSession(result.idplan,{preservePosition:true});
   const message=`IA: ${keys.length} campos completados y guardados en el borrador. Revísalos dentro del formulario antes de enviar a Dirección.`;
   $('aiStatus').textContent=message;notify(message,false,false);
  });
 },
 render(){
  const holder=$('aiProposals'),r=aiProposals.get(current?.idplan);if(!holder)return;holder.replaceChildren();if(!r)return;
  const done=new Set((r.aceptaciones||[]).flatMap(a=>a.campos));const keys=Object.keys(r.campos).filter(k=>!done.has(k));
  const stale=r.contexto_vigente===false,available=new Set(r.campos_aplicables||[]);
  holder.innerHTML=`<p><strong>${stale?'Propuesta desactualizada':'Propuestas para revisar'}</strong> · ${esc(r.proveedor)} / ${esc(r.modelo)} · ${esc(r.prompt_version)} · revisión base ${r.revision_base}</p>`;
  if(stale)holder.insertAdjacentHTML('beforeend','<p role="status">Cambió el contexto curricular. Esta propuesta no se puede aplicar al borrador actual. Puedes consultar o copiar sus textos, o generar otra cuando termines de seleccionar los aprendizajes.</p>');
  if(!stale&&keys.some(k=>available.has(k))){
   const all=document.createElement('button');all.id='aiApplyAll';all.type='button';all.textContent='Aplicar propuestas compatibles al formulario';all.onclick=()=>SisplanAI.apply(r);holder.append(all);
  }
  const groups=keys.filter(k=>!aiTimes.includes(k)).map(k=>[k]);if(keys.some(k=>aiTimes.includes(k)))groups.push(aiTimes);
  for(const fields of groups){const card=document.createElement('article');card.className='ai-proposal';
   card.innerHTML=fields.map(k=>`<label>${esc(aiLabels[k])}<textarea data-ai-field="${k}" rows="${aiTimes.includes(k)?1:5}" maxlength="${['inicio','desarrollo','cierre'].includes(k)?12000:6000}">${esc(r.campos[k])}</textarea></label>`).join('')+'<div class="actions"><button type="button" class="accept-ai">Aceptar '+(fields.length===3?'estos tiempos':'este campo')+'</button><button type="button" class="secondary discard-ai">Descartar</button></div>';
   card.querySelector('.accept-ai').disabled=stale||!fields.every(k=>available.has(k));
   if(!stale&&!fields.every(k=>available.has(k)))card.insertAdjacentHTML('beforeend','<p>Este campo cambió desde la solicitud. Se conserva tu redacción; puedes copiar la propuesta manualmente.</p>');
   card.querySelectorAll('textarea').forEach(t=>t.oninput=()=>{r.campos[t.dataset.aiField]=t.value;});
   card.querySelector('.discard-ai').onclick=()=>{for(const k of fields)delete r.campos[k];SisplanAI.render();};
   card.querySelector('.accept-ai').onclick=()=>SisplanAI.apply(r,fields);holder.append(card);
  }
  if(!groups.length)holder.insertAdjacentHTML('beforeend','<p>No quedan campos pendientes de esta propuesta.</p>');
 }
};

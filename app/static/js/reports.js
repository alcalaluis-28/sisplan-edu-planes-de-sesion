'use strict';
const accountLabels = {crear:'Crear cuenta', activar:'Activar', desactivar:'Desactivar', restablecer:'Restablecer contraseña', historial:'Historial'};
async function manageAccount(account, action) {
 const base = 'usuarios/'+account.idpersona+'/';
 const username = account.usuario || account.usuario_sugerido;
 if (action === 'historial') {
  const result = await api(base+'historial');
  const list = document.createElement('ul');
  for (const event of result.items) {
   const li = document.createElement('li');
   li.textContent = `${accountLabels[event.accion]} · ${event.usuario} · ${event.actor} · ${localTime(event.fecha)}`;
   list.append(li);
  }
  if (!result.items.length) list.textContent = 'Todavía no hay acciones registradas.';
  await Swal.fire({titleText:'Historial · '+account.nombre, html:list, confirmButtonText:'Cerrar'});
  return false;
 }
 const data = {usuario:username};
 if (action === 'crear' || action === 'restablecer') {
  const choice = await Swal.fire({
   titleText:accountLabels[action]+' · '+account.nombre,
   text:'Usuario: '+username+'. Entrega la contraseña temporal al titular. Deberá cambiarla al ingresar.',
   input:'password', inputAutoTrim:false, inputLabel:'Contraseña temporal (8 a 24 caracteres)',
   inputAttributes:{minlength:8,maxlength:48,autocomplete:'new-password'},
   inputValidator:value => !value.trim() || [...value].length<8 || [...value].length>24 ? 'Ingresa entre 8 y 24 caracteres.' : undefined,
   showCancelButton:true, confirmButtonText:'Confirmar', cancelButtonText:'Cancelar'
  });
  if (!choice.isConfirmed) return false;
  data.clave_temporal = choice.value;
 } else if (!await SisplanDialogs.confirm(accountLabels[action]+' la cuenta de '+account.nombre+' ('+username+')')) return false;
 const result = await api(base+action, 'POST', data);
 notify(result.mensaje, false, false);
 return true;
}
const reportStates = [
 ['Aprobada', 'approved'],
 ['Pendiente', 'pending'],
 ['Observada', 'observed'],
 ['Borrador', 'draft']
];
const reportChart = `<section id="reportChart" class="panel report-chart" aria-labelledby="reportChartTitle">
 <h2 id="reportChartTitle">Sesiones por estado</h2>
 <div class="report-chart-controls">
  <div class="actions" role="group" aria-label="Agrupar sesiones">
   <button id="reportGroupTeachers" type="button" class="secondary" aria-pressed="true">Por docente</button>
   <button id="reportGroupAreas" type="button" class="secondary" aria-pressed="false">Por área</button>
  </div>
  <label id="reportOnlyPendingLabel" class="report-pending-filter"><input id="reportOnlyPending" type="checkbox"> Solo docentes con pendientes</label>
 </div>
 <ul class="report-chart-legend" aria-label="Estados de sesión">
  ${reportStates.map(([state, color])=>`<li><span class="report-state-${color}" aria-hidden="true"></span>${state}</li>`).join('')}
 </ul>
 <p id="reportChartScope">Los borradores se muestran solo como cantidades y se excluyen de la búsqueda por código o título.</p>
 <div id="reportBars" aria-live="polite"></div>
</section>`;

function drawReportChart(result, mode) {
 const byTeacher = mode === 'docentes';
 const pendingOnly = byTeacher && $('reportOnlyPending').checked;
 const selectedTeacher = result.filtros.docente;
 const chart = result.grafica;
 $('reportGroupTeachers').setAttribute('aria-pressed', byTeacher);
 $('reportGroupAreas').setAttribute('aria-pressed', !byTeacher);
 $('reportOnlyPendingLabel').hidden = !byTeacher;
 const groups = chart[mode]
  .filter(group => !byTeacher || !selectedTeacher || String(group.idpersona) === selectedTeacher)
  .filter(group => !pendingOnly || group.estados.Pendiente > 0 || group.estados.Observada > 0)
  .map(group => ({...group, total: reportStates.reduce((sum, [state]) => sum + group.estados[state], 0)}))
  .sort((a,b) => b.total - a.total || a.nombre.localeCompare(b.nombre, 'es'));
 if (!groups.length) {
  $('reportBars').textContent = pendingOnly
   ? 'Ningún docente tiene sesiones pendientes u observadas con estos filtros.'
   : 'No hay resultados para estos filtros.';
  return;
 }
 const max = Math.max(1, ...groups.map(group => group.total));
 $('reportBars').innerHTML = `<ul class="report-bar-list">
  ${groups.map(group => {
   const counts = reportStates.map(([state]) => group.estados[state]+' '+state.toLowerCase()).join(', ');
   const segments = reportStates.filter(([state]) => group.estados[state]).map(([state,color]) => {
    const value = group.estados[state];
    return `<span class="report-state-${color}" style="width:${value/max*100}%" title="${state}: ${value}">${value}</span>`;
   }).join('');
   return `<li class="report-bar-row" aria-label="${esc(group.nombre+' · '+counts)}">
    <span class="report-bar-name">${esc(group.nombre)}</span>
    <span class="report-bar-track" aria-hidden="true">${segments}</span>
    <strong class="report-bar-total" aria-label="Total: ${group.total}">${group.total}</strong>
   </li>`;
  }).join('')}
 </ul><p class="report-chart-axis" aria-hidden="true">Número de sesiones</p>`;
}

window.SisplanReports={
 async show(kind){
  hideViews();activeMenu(kind);let view=document.getElementById('reportsView');if(!view){view=document.createElement('section');view.id='reportsView';$('listView').before(view);}view.hidden=false;
  const users=kind==='usuarios';
  const graph = !users && role === 'direccion';
  const option=(v,label=v)=>`<option value="${esc(v)}">${esc(label)}</option>`;
  const select=(id,label,opts)=>`<label for="r_${id}">${label}<select id="r_${id}" name="${id}">${option('','Todos')+opts}</select></label>`;
  const input=(id,label,type='text',value='')=>`<label for="r_${id}">${label}<input id="r_${id}" name="${id}" type="${type}" value="${esc(value)}" maxlength="200"></label>`;
  view.innerHTML=`<div class="section-title"><div><p class="eyebrow">SISPLAN EDU</p><h1>${users?'Gestión de usuarios':'Reportes de sesiones'}</h1><p>${users?'Gestiona el acceso de los docentes registrados y consulta su historial.':'Filtra los resultados y descarga la tabla completa en Excel o PDF.'}</p></div></div><form id="reportFilters" class="panel report-filters">${input('q',users?'Nombre':'Código o título','search')}${input('anio','Año escolar', 'text',users?'':'2026')}${users?select('rol','Función',option('docente','Docente')+option('direccion','Dirección'))+select('estado','Estado de cuenta',['activo','inactivo','sin cuenta'].map(x=>option(x)).join('')):select('area','Área',schoolAreas.map(a=>option(a)).join(''))+select('grado','Grado',[1,2,3,4,5,6].map(g=>option(g,g+'.º')).join(''))+input('seccion','Sección')+select('estado','Estado',(['Borrador','Pendiente','Observada','Aprobada'].filter(s=>role==='docente'||s!=='Borrador')).map(s=>option(s)).join(''))+(role==='direccion'?select('docente','Docente',''):'')+`<label for="r_tipo_fecha">Tipo de fecha<select id="r_tipo_fecha" name="tipo_fecha">${option('clase','Fecha de clase')+option('envio','Fecha de envío (Lima)')}</select></label>`+input('desde','Desde','date')+input('hasta','Hasta','date')+`<label for="r_sin_fecha">Registro de fecha<select id="r_sin_fecha" name="sin_fecha">${option('todos','Todos')+option('si','Solo sin fecha')+option('no','Solo con fecha')}</select></label>`}<div class="actions"><button type="submit">Buscar</button><button id="reportClear" type="button" class="secondary">Limpiar</button></div></form>${graph?reportChart:''}<div id="reportSummary" class="panel" aria-live="polite"></div>${users?'':`<div class="actions report-downloads"><button id="reportExcel" class="secondary">Descargar tabla Excel</button><button id="reportPDF" class="secondary">Descargar tabla PDF</button></div>`}<div id="reportTable" class="panel table-scroll"></div><div class="actions report-pagination"><button id="reportPrev" class="secondary">Anterior</button><span id="reportPage"></span><button id="reportNext" class="secondary">Siguiente</button><label>Filas por página<select id="reportSize"><option>10</option><option selected>25</option><option>50</option><option>100</option></select></label></div>`;
  let page=1,size=25,applied='',pages=1;
  let chartMode = 'docentes', chartResult;
  if (graph) {
   $('reportGroupTeachers').onclick = () => { chartMode = 'docentes'; if (chartResult) drawReportChart(chartResult, chartMode); };
   $('reportGroupAreas').onclick = () => { chartMode = 'areas'; if (chartResult) drawReportChart(chartResult, chartMode); };
   $('reportOnlyPending').onchange = () => { if (chartResult) drawReportChart(chartResult, chartMode); };
  }
  SisplanReports.syncControls=()=>{if(!view.hidden){$('reportPrev').disabled=page<=1;$('reportNext').disabled=page>=pages;}};
  async function load(apply=false){
   if(apply){applied=new URLSearchParams(new FormData($('reportFilters'))).toString();page=1;}
   const result=await api((users?'usuarios/':'reportes/')+'?'+applied+'&pagina='+page+'&tamano='+size);
   if (graph && result.grafica) {
    const teacherFilter = $('r_docente');
    if (!chartResult) teacherFilter.insertAdjacentHTML('beforeend',
     result.grafica.docentes.map(teacher => option(teacher.idpersona, teacher.nombre)).join(''));
    chartResult = result;
    drawReportChart(result, chartMode);
   }
   const tableStates = Object.entries(result.estados || {}).filter(([state]) => !graph || state !== 'Borrador');
   $('reportSummary').textContent=users?`${result.total} usuarios.`:`${result.total} sesiones · ${tableStates.map(([k,v])=>k+': '+v).join(' · ')}. ${result.sin_fecha} sin fecha en este resultado; ${result.sin_fecha_antes_periodo} antes del periodo. Los rangos excluyen fechas vacías. ${result.alcance}.`;
   const headers=users?['Nombre','Usuario','Función','Grupos / año','Estado de cuenta','Acciones']:['Código / revisión','Docente','Área / grupo','Título','Estado','Clase','Envío (Lima)'];
   const cells=r=>users?[r.nombre,r.usuario||r.usuario_sugerido||'—',r.rol,r.grupos.length?r.grupos.map(g=>g.anio+' · '+g.grado+'.º '+g.seccion).join('; '):'Sin asignación registrada',r.estado]:[r.codigo_sesion+' · R'+r.revision,r.docente,[r.area,r.grado?r.grado+'.º':'',r.seccion].filter(Boolean).join(' · '),r.tema||'Sin título',r.estado,r.fechasesion||'Sin fecha',r.fechaenvio?localTime(r.fechaenvio):'Sin envío'];
   const actions = r => {
    if (!r.gestionable) return '<td>—</td>';
    const keys = r.estado === 'sin cuenta' ? ['crear'] : [r.estado === 'activo' ? 'desactivar' : 'activar', 'restablecer'];
    keys.push('historial');
    return '<td><div class="actions">'+keys.map(key =>
     `<button type="button" class="secondary" data-person="${Number(r.idpersona)}" data-account-action="${key}">${accountLabels[key]}</button>`
    ).join('')+'</div></td>';
   };
   $('reportTable').innerHTML=result.items.length?`<table><caption>${users?'Usuarios del sistema':'Sesiones del conjunto filtrado'}</caption><thead><tr>${headers.map(h=>'<th scope="col">'+esc(h)+'</th>').join('')}</tr></thead><tbody>${result.items.map(r=>'<tr>'+cells(r).map(c=>'<td>'+esc(c)+'</td>').join('')+(users?actions(r):'')+'</tr>').join('')}</tbody></table>`:'<p>No hay resultados para estos filtros.</p>';
   if (users) $('reportTable').querySelectorAll('[data-account-action]').forEach(button => {
    const account = result.items.find(item => item.idpersona===Number(button.dataset.person));
    button.onclick = () => run(async () => {
     const action = button.dataset.accountAction;
     if (await manageAccount(account, action) && action !== 'historial') await load();
    });
   });
   pages=result.paginas;$('reportPage').textContent=`Página ${page} de ${Math.max(1,result.paginas)} · ${result.total} resultados`;SisplanReports.syncControls();
  }
  $('reportFilters').onsubmit=e=>{e.preventDefault();run(()=>load(true));};$('reportClear').onclick=()=>run(async()=>{$('reportFilters').reset();$('r_anio').value='';await load(true);});
  $('reportPrev').onclick=()=>run(async()=>{page--;await load();});$('reportNext').onclick=()=>run(async()=>{page++;await load();});$('reportSize').onchange=()=>run(async()=>{size=Number($('reportSize').value);page=1;await load();});
  if(!users){for(const format of ['xlsx','pdf'])$(format==='xlsx'?'reportExcel':'reportPDF').onclick=()=>run(async()=>{
   const response=await fetch('/api/reportes/exportar/'+format+'?'+applied,{headers:{Authorization:'Bearer '+token}});if(!response.ok){const r=await response.json();throw new Error(r.error||'No se pudo exportar.');}
   const url=URL.createObjectURL(await response.blob()),a=document.createElement('a');a.href=url;a.download='SISPLAN_reporte.'+format;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);notify('Reporte descargado con los filtros de la tabla.');
  });}
  await load(true);
 }
};

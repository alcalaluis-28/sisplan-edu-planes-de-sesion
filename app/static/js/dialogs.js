'use strict';
window.SisplanDialogs={
 async confirm(text){return (await Swal.fire({text,icon:'question',showCancelButton:true,confirmButtonText:'Continuar',cancelButtonText:'Cancelar',confirmButtonColor:'#0564ed'})).isConfirmed;},
 toast(text,error=false){if(Swal.isVisible()&&!Swal.getPopup()?.classList.contains('swal2-toast')){if(error)Swal.showValidationMessage(text);return;}return Swal.fire({text,icon:error?'error':'success',toast:true,position:'top-end',showConfirmButton:error,confirmButtonText:'Entendido',timer:error?undefined:3500,timerProgressBar:true});},
 async text(title,value=''){const r=await Swal.fire({title,input:'textarea',inputValue:value,inputAttributes:{maxlength:4000},showCancelButton:true,confirmButtonText:'Guardar',cancelButtonText:'Cancelar',inputValidator:v=>!v.trim()?'Escribe un comentario.':undefined});return r.isConfirmed?r.value.trim():null;}
};
// Los formularios auxiliares se muestran dentro de SweetAlert2, sin diálogos nativos.
for(const dialog of document.querySelectorAll('dialog')){
 const home=document.createComment('Ubicación de '+dialog.id);dialog.before(home);
 let active=false;
 function restore(){if(!active)return;active=false;dialog.removeAttribute('open');home.after(dialog);dialog.dispatchEvent(new Event('close'));}
 dialog.showModal=()=>{
  active=true;dialog.setAttribute('open','');
  Swal.fire({html:dialog,width:dialog.id==='previewDialog'?'min(1150px, 96vw)':'min(750px, 94vw)',showConfirmButton:false,showCloseButton:false,allowOutsideClick:false,
   allowEscapeKey:()=>dialog.dispatchEvent(new Event('cancel',{cancelable:true})),willClose:restore,customClass:{htmlContainer:'sisplan-modal-content'}});
 };
 dialog.close=()=>{if(active){restore();Swal.close();}};
}

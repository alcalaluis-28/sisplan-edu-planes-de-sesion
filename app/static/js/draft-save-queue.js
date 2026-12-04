'use strict';
// Serializa guardados y conserva cambios escritos durante una petición en curso.
class DraftSaveQueue {
 constructor(){this.revision=0;this.savedRevision=0;this.flight=null;}
 get dirty(){return this.revision!==this.savedRevision;}
 changed(){this.revision++;}
 reset(){if(this.flight)throw new Error('Hay un guardado en curso.');this.revision=0;this.savedRevision=0;}
 async wait(){if(this.flight)await this.flight;}
 async flush(send,all=true){
  if(this.flight)await this.flight;
  while(this.dirty){
   // Capturar el contenido ahora, antes de permitir otra edición.
   const revision=this.revision;
   this.flight=(async()=>{await send();this.savedRevision=revision;})();
   try{await this.flight;}finally{this.flight=null;}
   if(!all)break;
  }
 }
}
if(typeof module!=='undefined')module.exports=DraftSaveQueue;
if(typeof window!=='undefined')window.DraftSaveQueue=DraftSaveQueue;

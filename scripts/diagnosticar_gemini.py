"""Diagnóstico sin secretos. Solo --generar realiza UNA generación de prueba."""
import argparse
import http.client
import json
import os
from pathlib import Path
import re
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--generar',action='store_true',help='Consume una solicitud real de Gemini con contexto de prueba, sin datos personales. No modifica sesiones ni contadores internos.')
    args=parser.parse_args()
    # En Docker prevalece el entorno activo; fuera de Docker se lee el .env local.
    env=ROOT/'.env'
    if env.is_file():
        for line in env.read_text(encoding='utf-8-sig').splitlines():
            if '=' in line and not line.lstrip().startswith('#'):
                key,value=line.split('=',1)
                if key.strip().startswith('AI_'):os.environ.setdefault(key.strip(),value.strip().strip('\"\''))
    model=os.environ.get('AI_MODEL','');key=os.environ.get('AI_API_KEY','').strip()
    print('Modelo:',model if re.fullmatch(r'gemini-[A-Za-z0-9._-]{1,90}',model) else 'no válido')
    print('Clave presente:',bool(key),'; IA habilitada:',os.environ.get('AI_ENABLED','false').lower()=='true')
    if not key or not re.fullmatch(r'gemini-[A-Za-z0-9._-]{1,90}',model):
        print('Resultado: configuración incompleta. No se ha realizado ninguna solicitud.')
        return 1
    if not args.generar:
        connection=http.client.HTTPSConnection('generativelanguage.googleapis.com',timeout=20)
        try:
            connection.request('GET','/v1beta/models/'+model,headers={'x-goog-api-key':key})
            response=connection.getresponse()
            body=json.loads(response.read(65536))
            print('Consulta de modelo: HTTP',response.status)
            if response.status==200:
                print('Método generateContent disponible:','generateContent' in body.get('supportedGenerationMethods',[]))
                print('Esto NO comprueba permisos de generación ni la cuota. Para probar una generación: añadir --generar.')
                return 0
            print('Revisar modelo, permisos y clave en Google AI Studio. No se imprime el cuerpo de error remoto.')
            return 1
        except Exception as exc:
            print('Fallo de conexión o respuesta:',type(exc).__name__)
            return 1
        finally:connection.close()
    from flask import Flask
    from app.config import Config
    from app import assistance
    app=Flask(__name__);app.config.from_object(Config)
    if not app.config['AI_ENABLED'] or app.config['AI_PROVIDER']!='gemini':
        print('Resultado: IA deshabilitada o proveedor diferente. No se ha generado nada.')
        return 1
    data={'tema':'Indagamos por qué se oscurece el plátano','area':'Ciencia y Tecnología','grado':'4','duracion':'90',
          'curriculo':{'estado':'contexto técnico de prueba','selecciones':[
              {'competencia':'Indaga mediante métodos científicos para construir sus conocimientos','capacidades':['Problematiza situaciones para hacer indagación','Genera y registra datos e información'],'desempenos':['Hace preguntas y compara observaciones para responder una pregunta de indagación.']}]}}
    fields=[f for f in assistance.FIELDS if not f.startswith('recursos_')]
    print('Generación real: una solicitud con contexto técnico, sin nombres, firmas o imágenes. Sin reintentos automáticos.',flush=True)
    start=time.monotonic()
    with app.app_context():
        try:
            result,usage=assistance.provider_call(data,fields)
            print('Resultado: OK;',len(result),'campos; subtítulos:',{k:len(v) for k,v in result.titles.items()})
            print('Tokens informados por Gemini:',usage)
            return 0
        except Exception as exc:
            print('Resultado: FALLIDA; motivo:',assistance.error_code(exc))
            if isinstance(exc,assistance.ProviderError):print('HTTP del proveedor:',exc.http_status)
            if isinstance(exc,ValueError) and str(exc) in ('metacognicion_incompleta','subapartados_requeridos','faltan_subapartados','cantidad_subapartados','estructura','contenido','tiempos','respuesta_incompleta','respuesta_vacia','contenido_subapartado','estructura_subapartados','subapartado_invalido','titulo_subapartado','respuesta_grande'):
                print('Validación:',str(exc))
            print('No se han cambiado sesiones, credenciales ni cuotas internas. La solicitud sí puede contar en Google.')
            return 1
        finally:print('Segundos:',round(time.monotonic()-start,1))


if __name__=='__main__':sys.exit(main())

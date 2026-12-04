"""Contrato Gemini mediante HTTPS simulado: sin clave, red, BD o consumo real."""
import copy,http.client,json,socket,ssl,sys,unittest
from pathlib import Path
from unittest.mock import MagicMock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from flask import Flask
from app import assistance

class GeminiTests(unittest.TestCase):
    def setUp(self):
        self.app=Flask(__name__)
        self.app.config.update(AI_ENABLED=True,AI_PROVIDER='gemini',AI_MODEL='gemini-3.5-flash-lite',AI_API_KEY='CLAVE_FICTICIA_NO_REAL',AI_TIMEOUT_SECONDS=45,AI_MAX_OUTPUT_TOKENS=5000)
        self.ctx=self.app.app_context();self.ctx.push()
        self.data={'tema':'Beneficios del plátano','area':'Ciencia y Tecnología','grado':'4','duracion':'90','curriculo':{'estado':'provisional','selecciones':[]}}
        self.good={'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':json.dumps({'campos':{'proposito':'Explicamos con evidencias los beneficios de un alimento.'}})}]}}],'usageMetadata':{'promptTokenCount':40,'candidatesTokenCount':30,'totalTokenCount':72,'thoughtsTokenCount':2}}
    def tearDown(self):self.ctx.pop()
    def test_empty_editor_is_not_a_concurrent_edit(self):
        empty={'criterios':''}
        normalized={'criterios':'','bloques':{'criterios':[{'type':'paragraph','runs':[{'text':'','bold':False,'italic':False}]}]}}
        self.assertEqual(assistance.field_hash(empty,'criterios'),assistance.field_hash(normalized,'criterios'))
        normalized['criterios']='Mi criterio'
        self.assertNotEqual(assistance.field_hash(empty,'criterios'),assistance.field_hash(normalized,'criterios'))
    def test_empty_moment_with_image_remains_protected(self):
        self.assertNotEqual(assistance.field_hash({'inicio':''},'inicio'),assistance.field_hash({'inicio':'','bloques':{'inicio':[{'type':'image','id':'imagen-propia'}]}},'inicio'))
    def test_applicability_tracks_context_fields_and_acceptance(self):
        content={'tema':'Experimento','area':'Ciencia y Tecnología','grado':'4','duracion':'90','criterios':'','inicio':'','curriculo':{'selecciones':[{'competencia':'Indaga','area':'Ciencia y Tecnología','grado':'4','capacidades':[{'texto':'Observa'}],'desempenos':[{'texto':'Registra'}]},{'competencia':'Gestiona su aprendizaje de manera autónoma','transversal':True,'grado':'4','capacidades':[],'desempenos':[{'texto':'Organiza acciones para alcanzar su meta.'}]}]}}
        row={'contexto_sha256':assistance.sha(assistance.context(content)),'campos_base':{k:assistance.field_hash(content,k) for k in ('criterios','inicio')},'propuestas':{'criterios':'Criterio generado','inicio':'Inicio generado'},'aceptaciones':[]}
        self.assertEqual(assistance.applicability(row,content)['campos_aplicables'],['criterios','inicio'])
        content['criterios']='Mi criterio'
        self.assertEqual(assistance.applicability(row,content)['campos_aplicables'],['inicio'])
        row['aceptaciones']=[{'campos':['inicio']}]
        self.assertEqual(assistance.applicability(row,content)['campos_aplicables'],[])
        content['tema']='Otro contexto'
        self.assertFalse(assistance.applicability(row,content)['contexto_vigente'])
    def transport(self,body=None,status=200,read_error=None):
        connection=MagicMock();response=connection.getresponse.return_value;response.status=status
        response.read1.side_effect=read_error if read_error else [json.dumps(self.good if body is None else body).encode(),b'']
        with patch('app.assistance.http.client.HTTPSConnection',return_value=connection) as factory:
            result=assistance.provider_call(self.data,['proposito'])
        return result,connection,factory
    def test_endpoint_headers_schema_context(self):
        result,c,f=self.transport();self.assertEqual(result[0]['proposito'],'Explicamos con evidencias los beneficios de un alimento.')
        self.assertEqual(result[1],{'prompt_tokens':40,'completion_tokens':30,'total_tokens':72,'thinking_tokens':2})
        self.assertEqual(f.call_args.args,('generativelanguage.googleapis.com',));request=c.request.call_args
        self.assertEqual(request.args,('POST','/v1beta/models/gemini-3.5-flash-lite:generateContent'))
        self.assertEqual(request.kwargs['headers']['x-goog-api-key'],'CLAVE_FICTICIA_NO_REAL');self.assertNotIn('Authorization',request.kwargs['headers'])
        payload=json.loads(request.kwargs['body']);self.assertNotIn('CLAVE_FICTICIA_NO_REAL',json.dumps(payload));self.assertNotIn('?',request.args[1])
        self.assertEqual(set(payload),{'systemInstruction','contents','generationConfig'})
        self.assertEqual(json.loads(payload['contents'][0]['parts'][0]['text']),{'contexto':self.data,'campos_solicitados':['proposito']})
        generation=payload['generationConfig'];self.assertEqual(generation['candidateCount'],1);self.assertLessEqual(generation['maxOutputTokens'],5000)
        self.assertEqual(generation['thinkingConfig'],{'thinkingLevel':'MINIMAL','includeThoughts':False})
        schema=generation['responseFormat']['text']['schema'];self.assertEqual(schema['properties']['campos']['required'],['proposito']);self.assertFalse(schema['properties']['campos']['additionalProperties'])
        self.assertIn('autocompletar-sesion-v2',payload['systemInstruction']['parts'][0]['text']);c.close.assert_called_once()
    def test_partial_text_and_thought_not_stored(self):
        body=copy.deepcopy(self.good);text=body['candidates'][0]['content']['parts'][0]['text']
        body['candidates'][0]['content']['parts']=[{'thought':True,'text':'Este texto interno no es una propuesta.'},{'text':text[:12]},{'text':text[12:]}]
        self.assertIn('proposito',assistance.gemini_response(body,['proposito'],90)[0])
    def test_empty_truncated_html_and_unrequested(self):
        invalid=[{}, {'candidates':[]}, {'candidates':[{'finishReason':'MAX_TOKENS','content':{'parts':[{'text':'{}'}]}}]}]
        for value in ('', '{}','{"campos":{"proposito":"<script>x</script>"}}','{"campos":{"proposito":"x","competencias":"inventada"}}'):
            body=copy.deepcopy(self.good);body['candidates'][0]['content']['parts']=[{'text':value}];invalid.append(body)
        for body in invalid:
            with self.subTest(body=body),self.assertRaises((ValueError,KeyError)):assistance.gemini_response(body,['proposito'],90)
    def test_tools_or_images_rejected(self):
        for part in ({'functionCall':{'name':'aprobar'}},{'inlineData':{'data':'inexistente'}},{'text':'{}','fileData':{'fileUri':'archivo'}}):
            body=copy.deepcopy(self.good);body['candidates'][0]['content']['parts']=[part]
            with self.subTest(part=part),self.assertRaises(ValueError):assistance.gemini_response(body,['proposito'],90)
    def test_safety_block(self):
        for body in ({'promptFeedback':{'blockReason':'SAFETY'}},{'candidates':[{'finishReason':'SAFETY'}]}):
            with self.subTest(body=body),self.assertRaisesRegex(RuntimeError,'contenido_bloqueado'):assistance.gemini_response(body,['proposito'],90)
    def test_http_errors_do_not_disclose_response(self):
        for status,code in ((400,'solicitud_rechazada'),(401,'credenciales'),(403,'credenciales'),(404,'modelo_no_disponible'),(429,'cuota_proveedor'),(408,'proveedor_temporal'),(500,'proveedor_temporal'),(502,'proveedor_temporal'),(503,'proveedor_temporal'),(504,'proveedor_temporal'),(302,'proveedor')):
            with self.subTest(status=status),self.assertRaisesRegex(RuntimeError,'^'+code+'$'):self.transport({'error':{'message':'Texto remoto que no se debe mostrar'}},status)
    def test_failure_classification_preserves_safe_cause(self):
        for exc,code in ((TimeoutError(),'tiempo_agotado'),(socket.gaierror(),'dns'),(ssl.SSLError(),'certificado'),(ConnectionResetError(),'conexion'),(http.client.RemoteDisconnected(),'conexion'),(FileNotFoundError(),'configuracion'),(PermissionError(),'configuracion'),(RuntimeError('proveedor_temporal'),'proveedor_temporal'),(RuntimeError('credenciales'),'credenciales'),(ValueError('metacognicion_incompleta'),'respuesta_no_valida'),(RuntimeError('No revelar un secreto'),'respuesta_no_valida')):
            with self.subTest(code=code):self.assertEqual(assistance.error_code(exc),code)
        with self.assertRaises(assistance.ProviderError) as raised:self.transport(status=503)
        self.assertEqual(raised.exception.http_status,503)
        self.assertEqual(str(raised.exception),'proveedor_temporal')
    def test_metacognition_accepts_equivalent_questions(self):
        from app.assistance_sections import complete_reflection
        for text in ('¿Qué aprendimos? ¿Cómo aprendimos? ¿Para qué aprendimos?',
                     '¿Qué aprendimos sobre las frutas? ¿Cómo lo aprendimos? ¿Para qué nos servirá lo aprendido?',
                     '¿Qué hemos aprendido hoy? ¿Cómo lo hemos aprendido? ¿Para qué podemos usar lo aprendido?',
                     '¿Qué aprendimos hoy sobre el plátano? ¿Cómo realizamos nuestra indagación paso a paso? ¿Para qué nos sirve saber por qué se oscurece el plátano?',
                     '¿Qué aprendí? ¿Cómo lo aprendí? ¿Para qué me sirve lo aprendido?',
                     '¿Qué\naprendimos? ¿Cómo   lo aprendimos? ¿Para qué aplicaremos lo aprendido?'):
            with self.subTest(text=text):self.assertTrue(complete_reflection(text))
    def test_metacognition_still_requires_all_three_questions(self):
        from app.assistance_sections import complete_reflection
        for text in ('Reflexionamos sobre la sesión.',
                     '¿Qué aprendimos? ¿Cómo lo aprendimos?',
                     '¿Qué aprendimos? ¿Para qué nos sirve lo aprendido?',
                     '¿Cómo lo aprendimos? ¿Para qué nos sirve lo aprendido?',
                     'Qué aprendimos, cómo lo aprendimos y para qué nos sirve lo aprendido.',
                     '¿Qué materiales trajimos? ¿Cómo está el clima? ¿Para qué es el cuaderno?'):
            with self.subTest(text=text):self.assertFalse(complete_reflection(text))
    def test_complete_response_preserves_all_fields(self):
        from app.assistance_sections import TITLES
        fields = dict.fromkeys(('proposito', 'criterios', 'evidencia', 'instrumento',
                                'enfoque', 'acciones', 'preparacion', 'materiales'),
                               'Propuesta ficticia para una clase de ciencias.')
        fields.update(tiempo_inicio='15', tiempo_desarrollo='60', tiempo_cierre='15')
        for moment, titles in {**TITLES, 'desarrollo': ('Experimento', 'Puesta en común')}.items():
            fields[moment] = {'secciones': [
                {'titulo': title, 'texto': 'El grupo registra sus observaciones.'} for title in titles
            ]}
        fields['cierre']['secciones'][0]['texto'] = '¿Qué aprendimos? ¿Cómo aprendimos? ¿Para qué aprendimos?'
        raw = {'campos': fields}
        body={'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':json.dumps(raw)}]}}]}
        result,_=assistance.gemini_response(body,list(raw['campos']),90)
        self.assertEqual(set(result),set(raw['campos']))
        self.assertEqual(len(result),14)
        self.assertEqual(result.titles['cierre'],['Metacognición','Transferencia del aprendizaje y tarea'])
    def test_timeout_no_retry_and_close(self):
        c=MagicMock();c.getresponse.return_value.status=200;c.getresponse.return_value.read1.side_effect=TimeoutError()
        with patch('app.assistance.http.client.HTTPSConnection',return_value=c),self.assertRaises(TimeoutError):assistance.provider_call(self.data,['proposito'])
        c.request.assert_called_once();c.close.assert_called_once()
    def test_size_limit(self):
        with self.assertRaisesRegex(ValueError,'respuesta_grande'):self.transport(read_error=[b'x'*131073])
    def test_bad_model_or_provider_never_sends(self):
        for overrides in ({'AI_MODEL':'gemini-x?key=otra'},{'AI_MODEL':'gemini-x/otra'},{'AI_PROVIDER':'deepseek'}):
            with self.subTest(overrides=overrides),patch.dict(self.app.config,overrides),patch('app.assistance.http.client.HTTPSConnection') as factory:
                self.assertFalse(assistance.configured())
                with self.assertRaisesRegex(RuntimeError,'configuracion'):assistance.provider_call(self.data,['proposito'])
                factory.assert_not_called()
    def test_no_key_or_disabled(self):
        self.assertTrue(assistance.configured())
        with patch.dict(self.app.config,AI_API_KEY=''):self.assertFalse(assistance.configured())
        with patch.dict(self.app.config,AI_ENABLED=False):self.assertFalse(assistance.configured())

if __name__=='__main__':unittest.main(verbosity=2)

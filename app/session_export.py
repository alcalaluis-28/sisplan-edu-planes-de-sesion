"""Plantilla institucional Carta. Un solo DOCX origina ambas salidas."""
import io,os,subprocess,tempfile
from pathlib import Path
from PIL import Image
from werkzeug.exceptions import ServiceUnavailable
from .rich_content import blocks_for
from .uploads import ruta_imagen
from .director_signature import IMAGE as DIRECTOR_IMAGE

ROOT=Path(__file__).resolve().parents[1]
TEMPLATE_VERSION='sisplan-carta-5.2'

def image_path(im):
    path=ruta_imagen(im['id'])
    if not path or not path.is_file():raise ServiceUnavailable('Falta una imagen de la sesión. Restaure el adjunto antes de exportar.')
    return path

def convert_pdf(docx):
    binary=os.environ.get('SOFFICE_BIN','/usr/bin/soffice')
    with tempfile.TemporaryDirectory(prefix='sisplan-export-') as tmp:
        root=Path(tmp);source=root/'sesion.docx';source.write_bytes(docx)
        try:
            result=subprocess.run([binary,'-env:UserInstallation='+ (root/'profile').as_uri(),'--headless','--convert-to','pdf','--outdir',tmp,str(source)],capture_output=True,timeout=75)
        except (OSError,subprocess.TimeoutExpired) as exc:
            raise ServiceUnavailable('No se pudo convertir el documento a PDF. Reintente; la sesión conserva su estado.') from exc
        target=root/'sesion.pdf'
        if result.returncode or not target.exists() or not target.read_bytes().startswith(b'%PDF'):
            raise ServiceUnavailable('El conversor no generó un PDF válido. La sesión conserva su estado.')
        return target.read_bytes()

def generate(row,format):
    data=word(row)
    return data if format=='docx' else convert_pdf(data)

def word(row):
    from docx import Document
    from docx.shared import Cm,Pt,RGBColor,Inches
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from .document_fonts import embed_title_font
    doc=Document();c=row['contenido'];teacher=c.get('docente',{})
    blue='073F91';cyan='C6E7F7';pale='EDF6FC';border='A7BED4'
    section=doc.sections[0];section.page_width=Inches(8.5);section.page_height=Inches(11)
    section.left_margin=section.right_margin=Cm(1.5)
    section.top_margin=Cm(3.85);section.bottom_margin=Cm(1.5)
    section.header_distance=Cm(.15);section.footer_distance=Cm(.65)
    width=18.59
    for name in ('Normal','Title','Subtitle','Heading 1','Heading 2','Heading 3','Caption'):
        style=doc.styles[name];style.font.name='Carlito';style.font.color.rgb=RGBColor(0,0,0)
        style.font.italic=False;style.font.bold=name.startswith('Heading');style.font.underline=False
        for node in list(style.element.xpath('.//w:pBdr')):node.getparent().remove(node)
        for fonts in style.element.xpath('.//w:rFonts'):
            for attr in list(fonts.attrib):
                if attr.lower().endswith('theme'):del fonts.attrib[attr]
        style.font.size=Pt(11 if name=='Normal' else 9 if name=='Caption' else 23 if name=='Title' else 12)
        pf=style.paragraph_format;pf.space_after=Pt(4);pf.line_spacing=1.05
        pf.keep_with_next=False;pf.widow_control=True
    title=doc.styles['Title'];title.font.name='Caveat';title.paragraph_format.alignment=1
    title.paragraph_format.space_after=Pt(8);title.paragraph_format.keep_with_next=True
    doc.styles['Caption'].font.color.rgb=RGBColor.from_string('4E5D6C')
    core=doc.core_properties;core.title=c.get('tema') or 'Sesión de aprendizaje';core.author='SISPLAN EDU'
    core.subject='Sesión de aprendizaje';core.identifier='';core.comments=''
    def table(widths,container=doc,borders=True):
        t=container.add_table(rows=0,cols=len(widths)) if container is doc else container.add_table(rows=0,cols=len(widths),width=Cm(sum(widths)))
        t.autofit=False;t._sis_widths=widths
        for col,w in zip(t.columns,widths):col.width=Cm(w)
        pr=t._tbl.tblPr
        b=OxmlElement('w:tblBorders')
        for side in ('top','left','bottom','right','insideH','insideV'):
            el=OxmlElement('w:'+side);el.set(qn('w:val'),'single' if borders else 'nil');el.set(qn('w:sz'),'5');el.set(qn('w:color'),border);b.append(el)
        pr.append(b)
        return t
    def addrow(t):
        cells=t.add_row().cells
        for cell,w in zip(cells,t._sis_widths):
            cell.width=Cm(w);cell.vertical_alignment=0
            pr=cell._tc.get_or_add_tcPr();margins=OxmlElement('w:tcMar')
            for side,val in [('top','90'),('left','115'),('bottom','90'),('right','115')]:
                node=OxmlElement('w:'+side);node.set(qn('w:w'),val);node.set(qn('w:type'),'dxa');margins.append(node)
            pr.append(margins)
            for p in cell.paragraphs:p.paragraph_format.space_after=Pt(2)
        return cells
    def shade(cell,color):
        node=OxmlElement('w:shd');node.set(qn('w:fill'),color);cell._tc.get_or_add_tcPr().append(node)
    def label(cell,value,dark=False,center=False):
        shade(cell,blue if dark else cyan);p=cell.paragraphs[0];p.text=value;p.alignment=1 if center else 0
        p.paragraph_format.keep_with_next=True
        for r in p.runs:r.bold=True;r.font.color.rgb=RGBColor.from_string('FFFFFF' if dark else blue)
    def repeat(t):
        tag=OxmlElement('w:tblHeader');t.rows[0]._tr.get_or_add_trPr().append(tag)
        t.rows[0]._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
    def gap():
        p=doc.add_paragraph();p.paragraph_format.space_after=Pt(0);p.paragraph_format.line_spacing=Pt(5);p.add_run().font.size=Pt(1)
    # Banda geométrica y cabecera completa se repiten en todas las páginas.
    p=section.header.paragraphs[0];p.paragraph_format.left_indent=Cm(-1.5);p.paragraph_format.right_indent=Cm(-1.5);p.paragraph_format.first_line_indent=Cm(0);p.paragraph_format.space_after=Pt(0)
    p.paragraph_format.line_spacing=1;p.add_run().add_picture(str(ROOT/'app/static/img/documentos/cabecera.png'),width=section.page_width)
    brand=table([3.0,width-6.0,3.0],section.header,borders=False);cells=addrow(brand)
    for cell in cells:cell.vertical_alignment=1
    p=cells[0].paragraphs[0];p.alignment=0;p.add_run().add_picture(str(ROOT/'app/static/img/logo_plataforma.png'),height=Cm(1.9))
    code=cells[0].add_paragraph(row.get('codigo_sesion',''));code.alignment=1
    code.paragraph_format.space_after=Pt(0);code.paragraph_format.line_spacing=1
    fill=OxmlElement('w:shd');fill.set(qn('w:fill'),blue);code._p.get_or_add_pPr().append(fill)
    for run in code.runs:run.bold=True;run.font.size=Pt(8);run.font.color.rgb=RGBColor(255,255,255)
    p=cells[1].paragraphs[0];p.alignment=1;r=p.add_run('SISPLAN EDU');r.bold=True;r.font.size=Pt(21);r.font.color.rgb=RGBColor.from_string(blue)
    p=cells[2].paragraphs[0];p.alignment=2;p.add_run().add_picture(str(ROOT/'app/static/img/escudo.png'),height=Cm(1.9))
    for p in section.header.paragraphs[1:]:p.paragraph_format.space_after=Pt(0);p.paragraph_format.line_spacing=Pt(1)
    footer=section.footer.paragraphs[0];footer.alignment=2
    footer.add_run('Página ').font.size=Pt(9)
    for field in ('PAGE','NUMPAGES'):
        if field=='NUMPAGES':footer.add_run(' de ').font.size=Pt(9)
        node=OxmlElement('w:fldSimple');node.set(qn('w:instr'),field);footer._p.append(node)
    p=doc.add_paragraph('Sesión de aprendizaje','Title');p.runs[0].font.name='Caveat'
    name=' '.join(filter(None,(teacher.get('nombres'),teacher.get('apellidos'))))
    date='/'.join(reversed(c['fechasesion'].split('-'))) if c.get('fechasesion') else ''
    metadata=table([width/4]*4);cells=addrow(metadata)
    for cell,value in zip(cells,['FECHA','GRADO','SECCIÓN','DURACIÓN']):label(cell,value,center=True)
    cells=addrow(metadata)
    for cell,value in zip(cells,[date,c.get('grado','')+'.º' if c.get('grado') else '',c.get('seccion',''),c.get('duracion','')+' minutos' if c.get('duracion') else '']):
        cell.text=value;cell.paragraphs[0].alignment=1
    for title,key,value in [('TÍTULO / TEMA','tema',c.get('tema','')),('DOCENTE',None,name),('ÁREA','area',c.get('area',''))]:
        cells=addrow(metadata);label(cells[0],title);dest=cells[1].merge(cells[3]);dest.text=value
        if key=='tema':
            for r in dest.paragraphs[0].runs:r.bold=True
    if c.get('aula'):
        cells=addrow(metadata);label(cells[0],'AULA');cells[1].merge(cells[3]).text=c['aula']
    gap()
    def render(cell,key,width):
        if hasattr(cell,'text'):cell.text=''
        first=True
        def para():
            nonlocal first
            p=cell.paragraphs[0] if first and hasattr(cell,'text') else cell.add_paragraph();first=False
            p.paragraph_format.keep_with_next=False;p.paragraph_format.keep_together=False
            p.paragraph_format.space_after=Pt(4)
            return p
        def put(p,rs):
            for item in rs:
                r=p.add_run(item['text']);r.bold=item.get('bold',False);r.italic=item.get('italic',False);r.underline=item.get('underline',False)
        def formatting(p,block):
            p.alignment={'left':0,'center':1,'right':2,'justify':3}.get(block.get('align','left'),0)
            if block.get('indent'):p.paragraph_format.left_indent=Cm(min(.6*block['indent'],max(0,width-2)))
        list_ids={}
        for block in blocks_for(c,key):
            kind=block['type']
            if kind!='list':list_ids.clear()
            if kind=='image':
                im=next((i for i in c.get('imagenes',[]) if i['id']==block['id']),None)
                if not im:raise ServiceUnavailable('Referencia de imagen incompleta.')
                path=image_path(im)
                with Image.open(path) as img:w,h=img.size
                p=para();formatting(p,block);p.paragraph_format.keep_together=True
                p.add_run().add_picture(str(path),width=Cm(min((width-.4)*block.get('width',100)/100,16,9*w/h)))
                if im.get('descripcion'):
                    caption=para();caption.style='Caption';put(caption,[{'text':im['descripcion']}])
            elif kind=='list':
                # Numeración nativa de Word, independiente para cada lista.
                numbering=doc.part.numbering_part.element
                ids=[int(n.get(qn('w:abstractNumId'))) for n in numbering.findall(qn('w:abstractNum'))]
                aid=max(ids,default=-1)+1
                abstract=OxmlElement('w:abstractNum');abstract.set(qn('w:abstractNumId'),str(aid))
                lvl=OxmlElement('w:lvl');lvl.set(qn('w:ilvl'),'0')
                for tag, val in [('start','1'),('numFmt','decimal' if block['ordered'] else 'bullet'),('lvlText','%1.' if block['ordered'] else '•'),('suff','tab')]:
                    el=OxmlElement('w:'+tag);el.set(qn('w:val'),val);lvl.append(el)
                abstract.append(lvl);numbering.append(abstract)
                list_key=(block['ordered'],block.get('indent',0))
                num_id=list_ids.get(list_key)
                if num_id is None:
                    num_id=numbering.add_num(aid).numId;list_ids[list_key]=num_id
                for item in block['items']:
                    p=para();pr=p._p.get_or_add_pPr();np=OxmlElement('w:numPr')
                    for tag,val in [('ilvl','0'),('numId',str(num_id))]:
                        el=OxmlElement('w:'+tag);el.set(qn('w:val'),val);np.append(el)
                    pr.append(np);formatting(p,block)
                    left=min(1+.6*block.get('indent',0),max(1,width-2))
                    p.paragraph_format.left_indent=Cm(left);p.paragraph_format.first_line_indent=Cm(-.8)
                    p.paragraph_format.tab_stops.add_tab_stop(Cm(left));put(p,item)
            else:
                p=para();formatting(p,block);put(p,block['runs'])
                if kind=='heading':
                    p.style='Heading 3'
                    p.paragraph_format.keep_with_next=True
                    for r in p.runs:r.bold=True
    def fields_table(title,fields,widths=None):
        t=table(widths or [width/len(fields)]*len(fields));cells=addrow(t)
        for cell,(caption,key) in zip(cells,fields):label(cell,caption,dark=True)
        repeat(t);cells=addrow(t)
        for cell,(_,key),w in zip(cells,fields,t._sis_widths):render(cell,key,w)
        gap();return t
    def field_rows(fields):
        t=table([3.5,width-3.5])
        for caption,key in fields:
            cells=addrow(t);label(cells[0],caption);render(cells[1],key,width-3.5)
        gap();return t
    field_rows([('Propósito de la sesión','proposito')]+([('Estándar de aprendizaje','estandar')] if c.get('estandar') else [])+([('Proyecto','proyecto')] if c.get('proyecto') else []))
    fields_table('Aprendizajes',[('COMPETENCIAS','competencias'),('CAPACIDADES','capacidades'),('DESEMPEÑOS','desempenos')],[5.1,5.6,width-10.7])
    fields_table('Evaluación',[('CRITERIOS DE EVALUACIÓN','criterios'),('EVIDENCIA DE APRENDIZAJE','evidencia'),('INSTRUMENTO DE EVALUACIÓN','instrumento')],[7.2,5.7,width-12.9])
    fields_table('Enfoques',[('ENFOQUE TRANSVERSAL','enfoque'),('ACTITUDES O ACCIONES OBSERVABLES','acciones')],[5.1,width-5.1])
    fields_table('Transversales',[('COMPETENCIA TRANSVERSAL','competencia_transversal'),('DESEMPEÑOS TRANSVERSALES','desempenos_transversales')],[5.1,width-5.1])
    fields_table('Preparación',[('ANTES DE LA SESIÓN','preparacion'),('RECURSOS Y MATERIALES','materiales')])
    sequence=table([3.2,width-3.2]);cells=addrow(sequence)
    label(cells[0],'MOMENTO',dark=True);label(cells[1],'SECUENCIA DE ACTIVIDADES',dark=True);repeat(sequence)
    for key in ('inicio','desarrollo','cierre'):
        cells=addrow(sequence);shade(cells[0],pale)
        # Mantener el cierre junto si cabe en una página. Word/LibreOffice
        # permiten dividir la fila cuando su contenido supera una página.
        # Evita un título aislado y el icono separado al final de Desarrollo.
        if key=='cierre':sequence.rows[-1]._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
        # Una sola unidad visual. Varios párrafos con keepNext en esta celda
        # encadenaban filas completas en LibreOffice y dejaban páginas casi vacías.
        p=cells[0].paragraphs[0];p.alignment=1
        p.paragraph_format.keep_with_next=False;p.paragraph_format.keep_together=True
        p.add_run(key.upper()).bold=True;p.add_run().add_break()
        p.add_run().add_picture(str(ROOT/'app/static/img/documentos'/(key+'.png')),width=Cm(1.15))
        duration=c.get('tiempo_'+key,'')
        if duration:
            p.add_run().add_break();p.add_run(duration+(' min' if duration.isdigit() else ''))
        render(cells[1],key,width-3.2)
        if c.get('recursos_'+key):
            p=cells[1].add_paragraph();p.add_run('Recursos: ').bold=True;p.add_run(c['recursos_'+key])
    gap()
    approval=c.get('aprobacion') if row['estado']=='Aprobada' else None
    signature=table([width/2,width/2],borders=False);cells=addrow(signature)
    if approval and approval.get('tipo')=='real':
        cells[0].paragraphs[0].add_run().add_picture(str(DIRECTOR_IMAGE),width=Cm(5.0))
    else:
        cells[0].paragraphs[0].paragraph_format.space_before=Cm(1.3)
    from .teacher_signature import for_document,path_for
    teacher_stamp=for_document(row)
    teacher_path=path_for(teacher_stamp,teacher)
    if teacher_path:
        with Image.open(teacher_path) as im:sw,sh=im.size
        cells[1].paragraphs[0].add_run().add_picture(str(teacher_path),width=Cm(min(5.0,1.5*sw/sh)))
    else:
        cells[1].paragraphs[0].paragraph_format.space_before=Cm(1.3)
    for cell,caption in zip(cells,('DIRECCIÓN','DOCENTE')):
        cell.vertical_alignment=3
        p=cell.add_paragraph('____________________________');p.paragraph_format.space_after=Pt(1)
        p=cell.add_paragraph(caption);p.runs[0].bold=True
        for p in cell.paragraphs:p.alignment=1;p.paragraph_format.space_after=Pt(1)
    signature.rows[0]._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
    embed_title_font(doc)
    out=io.BytesIO();doc.save(out);return out.getvalue()

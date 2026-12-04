"""Detalle tabular con las insignias institucionales en PDF y Excel."""
from datetime import date,datetime
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape
from zipfile import ZipFile,ZIP_DEFLATED
import io,re,math
from .time_display import LIMA
NS='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
ET.register_namespace('',NS)
HEADERS=('Código','Revisión','Docente','Año','Área','Grado','Sección','Título / tema','Estado','Fecha de clase','Envío (Lima)','Duración (min)')
WIDTHS=(24,12,34,10,28,10,10,45,16,18,24,18)
def tag(name):return '{'+NS+'}'+name
def clean(v):return re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]','',str(v if v is not None else ''))
def values(item,typed=False):
    day=date.fromisoformat(item['fechasesion']) if item.get('fechasesion') else None
    sent=datetime.fromisoformat(item['fechaenvio'].replace('Z','+00:00')).astimezone(LIMA).replace(tzinfo=None) if item.get('fechaenvio') else None
    duration=item.get('duracion','')
    return [item.get('codigo_sesion',''),item.get('revision',''),item.get('docente',''),item.get('anio',''),item.get('area',''),item.get('grado',''),item.get('seccion',''),item.get('tema',''),item.get('estado',''),
            (day-date(1899,12,30)).days if typed and day else day.strftime('%d/%m/%Y') if day else None,
            (sent-datetime(1899,12,30)).total_seconds()/86400 if typed and sent else sent.strftime('%d/%m/%Y %H:%M') if sent else None,
            int(duration) if str(duration).isdigit() else duration]

def excel(d):
    template=Path(__file__).resolve().parents[1]/'templates_documentos/reporte_sesiones.xlsx';out=io.BytesIO()
    with ZipFile(template) as source,ZipFile(out,'w',ZIP_DEFLATED) as target:
        root=ET.fromstring(source.read('xl/worksheets/sheet1.xml'));sheet=root.find(tag('sheetData'))
        styles={c.attrib['r']:c.attrib.get('s','0') for c in sheet.iter(tag('c'))}
        for old_row in list(sheet):
            if old_row.get('r') != '1': sheet.remove(old_row)
        def row(n,data):
            lines=max((sum(max(1,math.ceil(len(line)/max(5,WIDTHS[c]-3))) for line in clean(v).split('\n')) for c,v in enumerate(data)),default=1)
            r=ET.SubElement(sheet,tag('row'),r=str(n),ht=str(min(409,max(36,lines*16+8))),customHeight='1')
            for col,value in enumerate(data):
                letter=chr(65+col);cell=ET.SubElement(r,tag('c'),r=letter+str(n),s=styles.get(letter+str(min(n,3)),'0'))
                if isinstance(value,(int,float)) and not isinstance(value,bool):ET.SubElement(cell,tag('v')).text=str(value)
                elif value is not None:
                    cell.set('t','inlineStr');text=ET.SubElement(ET.SubElement(cell,tag('is')),tag('t'));text.set('{http://www.w3.org/XML/1998/namespace}space','preserve');text.text=clean(value)
        row(2,HEADERS)
        for n,item in enumerate(d['items'],3):row(n,values(item,typed=True))
        last=len(d['items'])+2;dimension=root.find(tag('dimension'))
        if dimension is None:dimension=ET.Element(tag('dimension'));root.insert(1 if root.find(tag('sheetPr')) is not None else 0,dimension)
        dimension.set('ref',f'A1:L{last}')
        # The clean template has no merges, named print ranges or native table references.
        af=ET.Element(tag('autoFilter'),ref=f'A2:L{last}');root.insert(list(root).index(sheet)+1,af)
        for part in source.namelist():target.writestr(part,ET.tostring(root,encoding='utf-8',xml_declaration=True) if part=='xl/worksheets/sheet1.xml' else source.read(part))
    return out.getvalue()

def pdf(d):
    from reportlab.platypus import SimpleDocTemplate,Paragraph,LongTable,TableStyle
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A3,landscape
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    fonts=Path(__file__).parent/'static/vendor/pdfjs/standard_fonts'
    for name,file in [('ReporteRegular','LiberationSans-Regular.ttf'),('ReporteNegrita','LiberationSans-Bold.ttf')]:
        if name not in pdfmetrics.getRegisteredFontNames():pdfmetrics.registerFont(TTFont(name,str(fonts/file)))
    normal=ParagraphStyle('cell',fontName='ReporteRegular',fontSize=9.5,leading=12,splitLongWords=True)
    header=ParagraphStyle('header',parent=normal,fontName='ReporteNegrita',textColor=colors.white)
    def cell(value,style=normal):return Paragraph(escape(clean(value)).replace('\n','<br/>'),style)
    rows=[[cell(h,header) for h in HEADERS]]+[[cell(v) for v in values(item)] for item in d['items']]
    widths=[100,60,130,42,110,40,60,188,70,85,110,65]
    table=LongTable(rows,colWidths=widths,repeatRows=1,hAlign='LEFT',splitInRow=1)
    table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#124b88')),('VALIGN',(0,0),(-1,-1),'TOP'),('GRID',(0,0),(-1,-1),0.35,colors.HexColor('#b9c8d8')),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#f2f6fb')]),('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7)]))
    out=io.BytesIO()
    logos=Path(__file__).parent/'static/img'
    def draw_logos(canvas, document):
        y=document.pagesize[1]-58
        left=document.leftMargin+6
        canvas.drawImage(str(logos/'escudo.png'),left,y,width=48,height=48,mask='auto')
        canvas.drawImage(str(logos/'logo_plataforma.png'),left+sum(widths)-48,y,width=48,height=48,mask='auto')
    SimpleDocTemplate(out,pagesize=landscape(A3),leftMargin=14,rightMargin=14,topMargin=65,bottomMargin=18,title='Reporte de sesiones').build(
        [table],onFirstPage=draw_logos,onLaterPages=draw_logos)
    return out.getvalue()

"""Fuente manuscrita incluida en DOCX para conservarla al abrir en otro equipo."""
import uuid
from pathlib import Path
from lxml import etree
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.part import Part
from docx.opc.packuri import PackURI
from docx.opc.constants import RELATIONSHIP_TYPE as RT
FONT=Path(__file__).parent/'static/fonts/Caveat-Regular.ttf'
def embed_title_font(doc):
    key=uuid.UUID('6793c807-e9f4-404a-a10a-c753c6a90180')
    data=bytearray(FONT.read_bytes());mask=key.bytes[::-1]
    for i in range(32):data[i]^=mask[i%16]
    table=doc.part.part_related_by(RT.FONT_TABLE)
    part=Part(PackURI('/word/fonts/Caveat-Regular.odttf'),'application/vnd.openxmlformats-officedocument.obfuscatedFont',bytes(data),doc.part.package)
    rel=table.relate_to(part,'http://schemas.openxmlformats.org/officeDocument/2006/relationships/font')
    root=etree.fromstring(table.blob);font=OxmlElement('w:font');font.set(qn('w:name'),'Caveat')
    embed=OxmlElement('w:embedRegular');embed.set(qn('r:id'),rel);embed.set(qn('w:fontKey'),'{'+str(key).upper()+'}');font.append(embed);root.append(font)
    table._blob=etree.tostring(root,xml_declaration=True,encoding='UTF-8',standalone=True)
    setting=OxmlElement('w:embedTrueTypeFonts');doc.settings.element.append(setting)

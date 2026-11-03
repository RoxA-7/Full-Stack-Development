from pathlib import Path
from xml.sax.saxutils import escape
from docx import Document
from docx.shared import Cm, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, HRFlowable
import pymupdf
import re
import json
import argparse

OUT=Path(__file__).resolve().parent
NAME='CW1_Application_Plan_Sample_Format'
HEADERS=['COM661 Full Stack Strategies and Development','Application Plan']
STUDENT='Student: Weiqi Luo | Student ID: B01089309'
SOURCE='https://www.mongodb.com/docs/manual/sample-data/sample-mflix/'
SECTIONS=[
    ('Application:',[
        ('body','Movie Discussion API - A searchable movie catalogue with user comments and replies. The backend will use Python/Flask, MongoDB with PyMongo, and Postman for testing; no website interface is planned for CW1.'),
    ]),
    ('Dataset:',[
        ('body',"Adapted from MongoDB's official sample_mflix dataset, using its movies and comments collections:"),
        ('link',SOURCE),
        ('body','I plan to use approximately 300 movies with their associated comments, subject to checking the source; actual imported counts will be documented. Movie fields will include title, year, genres, plot and available rating/release date, providing strings, numbers, arrays and dates. Comments will be matched using movie_id and embedded into their parent movie. Missing optional fields, inconsistent types and invalid references will be checked during preparation.'),
        ('body','The three-level structure will be Movie -> comments[] -> replies[]. Movies and comments come from the sample dataset; the comments are not verified audience reviews. The source has no replies, so a reproducible script will generate 1-3 demonstration replies for selected comments, marked is_demo=true. Users can also add replies through the API. Source-data changes and generated content will be documented. A separate users collection will store application accounts.'),
    ]),
    ('Functionality',[
        ('body','The API will support listing, retrieving, adding, editing and deleting movies, comments and replies. Requests will use RESTful resource URLs and appropriate HTTP verbs and status codes. Parent-child identifiers will be checked; deleting a movie removes its discussion tree, and deleting a comment removes its replies.'),
        ('body','Viewing data will be public. Registration, login and logout will use bcrypt password hashes, expiring JWTs and token revocation. Only administrators may add, edit or delete movie records. Logged-in users may add comments/replies and edit or delete their own contributions; administrators may moderate all discussion records. Imported comments remain sample records managed by administrators, without treating their original authors as authenticated application users.'),
        ('body','Additional features will include combined title/genre/year searches, sorting and pagination at all three levels. Aggregation queries will count movies by genre and rank movies by comment-plus-reply count within this demonstration database. Flask Blueprints will organise the API. Automated Postman tests will check CRUD persistence, permissions, invalid inputs, pagination, deletion effects and known statistical results. Input validation will check required fields, IDs, types and ranges.'),
    ]),
]

DOCUMENT_TITLE='COM661 Application Plan: Movie Discussion API'
CHECKS=['Application:', 'Dataset:', 'Functionality', 'sample_mflix', 'is_demo=true']
parser=argparse.ArgumentParser()
parser.add_argument('--content',type=Path,help='Optional content JSON for a new theme; default preserves the movie plan.')
args=parser.parse_args()
if args.content:
    content=json.loads(args.content.read_text(encoding='utf-8'))
    NAME=content['name']
    DOCUMENT_TITLE=content['document_title']
    SOURCE=content['source']
    SECTIONS=content['sections']
    CHECKS=content['checks']

# Word document: imitate the sample's centred header and three blue, underlined headings.
doc=Document()
sec=doc.sections[0]
sec.page_width,sec.page_height=Cm(21),Cm(29.7)
sec.top_margin=sec.bottom_margin=Cm(1.65)
sec.left_margin=sec.right_margin=Cm(2.1)
normal=doc.styles['Normal']
normal.font.name='Calibri'
normal.font.size=Pt(10.5)
normal.paragraph_format.line_spacing=1.05
normal.paragraph_format.space_after=Pt(6)
for line in HEADERS:
    p=doc.add_paragraph()
    p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after=Pt(6)
    run=p.add_run(line)
    run.bold=True
    run.font.size=Pt(11)
# Header separator line, as in the sample.
p=doc.paragraphs[-1]
ppr=p._p.get_or_add_pPr()
borders=OxmlElement('w:pBdr')
bottom=OxmlElement('w:bottom')
for key,value in [('val','single'),('sz','4'),('space','6'),('color','808080')]:
    bottom.set(qn('w:'+key),value)
borders.append(bottom)
ppr.append(borders)
p=doc.add_paragraph(STUDENT)
p.paragraph_format.space_before=Pt(4)
p.paragraph_format.space_after=Pt(7)
for r in p.runs:
    r.font.size=Pt(8.5)
for heading,paragraphs in SECTIONS:
    p=doc.add_paragraph()
    p.paragraph_format.space_before=Pt(7)
    p.paragraph_format.space_after=Pt(5)
    p.paragraph_format.keep_with_next=True
    r=p.add_run(heading)
    r.font.name='Calibri'
    r.font.size=Pt(11.5)
    r.font.color.rgb=RGBColor.from_string('315B9A')
    r.underline=True
    for kind,text in paragraphs:
        p=doc.add_paragraph(text)
        if kind=='link':
            for r in p.runs:
                r.font.color.rgb=RGBColor.from_string('0563C1')
                r.underline=True
        if kind=='note':
            for r in p.runs:
                r.font.size=Pt(9)
doc.core_properties.title=DOCUMENT_TITLE
doc.core_properties.subject='One-page plan following Sample Application Plan: Application, Dataset, Functionality'
doc.save(OUT/(NAME+'.docx'))

# PDF with the same heading hierarchy and content.
styles={
    'header':ParagraphStyle('header',fontName='Helvetica-Bold',fontSize=11,leading=14,alignment=TA_CENTER,spaceAfter=6),
    'student':ParagraphStyle('student',fontName='Helvetica',fontSize=8.3,leading=10,spaceAfter=6),
    'heading':ParagraphStyle('heading',fontName='Helvetica',fontSize=11.5,leading=14,spaceBefore=8,spaceAfter=6,keepWithNext=True,textColor=colors.HexColor('#315B9A')),
    'body':ParagraphStyle('body',fontName='Helvetica',fontSize=10,leading=13,spaceAfter=7),
    'link':ParagraphStyle('link',fontName='Helvetica',fontSize=10,leading=13,spaceAfter=7,textColor=colors.HexColor('#0563C1')),
    'note':ParagraphStyle('note',fontName='Helvetica',fontSize=8.7,leading=11,spaceAfter=3),
}
story=[Paragraph(escape(h),styles['header']) for h in HEADERS]
story += [HRFlowable(width='100%',thickness=0.5,color=colors.grey),Spacer(1,8),Paragraph(escape(STUDENT),styles['student'])]
for heading,paragraphs in SECTIONS:
    story.append(Paragraph('<u>'+escape(heading)+'</u>',styles['heading']))
    for kind,text in paragraphs:
        body=escape(text)
        if kind=='link':
            body='<link href="'+escape(text)+'"><u>'+body+'</u></link>'
        story.append(Paragraph(body,styles[kind]))
pdfpath=OUT/(NAME+'.pdf')
SimpleDocTemplate(str(pdfpath),pagesize=A4,leftMargin=59.5,rightMargin=59.5,topMargin=43,bottomMargin=43,title=DOCUMENT_TITLE,author='').build(story)
plain='\n'.join(HEADERS)+'\n'+STUDENT+'\n\n'+'\n\n'.join(h+'\n'+'\n\n'.join(t for _,t in ps) for h,ps in SECTIONS)+'\n'
(OUT/(NAME+'.txt')).write_text(plain,encoding='utf-8')
with pymupdf.open(pdfpath) as pdf:
    print('PDF pages:',len(pdf))
    assert len(pdf)==1,'Sample-format plan exceeds one page'
    text=pdf[0].get_text()
    for required in CHECKS:
        assert required in text,required
    pdf[0].get_pixmap(matrix=pymupdf.Matrix(1.5,1.5)).save(OUT/(NAME+'_preview.png'))
print('Approximate words:',len(re.findall(r'\S+',plain)))
print('Created:',NAME+'.docx',NAME+'.pdf')

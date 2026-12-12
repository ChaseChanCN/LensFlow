from pathlib import Path
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

root = Path(__file__).resolve().parents[1]
source = (root / '创新创业计划书-LensFlow.md').read_text(encoding='utf-8')
out = root / '创新创业计划书-LensFlow.docx'
doc = Document()
sec = doc.sections[0]
sec.top_margin = Inches(.8); sec.bottom_margin = Inches(.7)
sec.left_margin = Inches(.9); sec.right_margin = Inches(.9)

styles = doc.styles
for name, size, bold, before, after in [('Normal', 10.5, False, 0, 7), ('Title', 22, True, 0, 14), ('Heading 1', 15, True, 18, 8), ('Heading 2', 12, True, 12, 6)]:
    st = styles[name]
    st.font.name = 'Microsoft YaHei'; st.font.size = Pt(size); st.font.bold = bold; st.font.color.rgb = RGBColor(0,0,0)
    st._element.rPr.rFonts.set(qn('w:eastAsia'), 'Microsoft YaHei')
    st.paragraph_format.space_before = Pt(before); st.paragraph_format.space_after = Pt(after)
    st.paragraph_format.line_spacing = 1.25
styles['Heading 1'].paragraph_format.keep_with_next = True
styles['Heading 2'].paragraph_format.keep_with_next = True

def add_text(text, style=None):
    p = doc.add_paragraph(style=style)
    p.add_run(text.replace('**','').replace('`',''))
    return p

lines = source.splitlines()
i = 0
while i < len(lines):
    line = lines[i].strip()
    if not line:
        i += 1; continue
    if line.startswith('|'):
        rows=[]
        while i < len(lines) and lines[i].strip().startswith('|'):
            cells=[c.strip() for c in lines[i].strip().strip('|').split('|')]
            if not all(set(c) <= set('-: ') for c in cells): rows.append(cells)
            i+=1
        if rows:
            table=doc.add_table(rows=0, cols=len(rows[0]))
            table.alignment=WD_TABLE_ALIGNMENT.CENTER
            table.autofit=True
            for ri, cells in enumerate(rows):
                row=table.add_row()
                for ci, value in enumerate(cells):
                    cell=row.cells[ci]
                    cell.text=value.replace('**','').replace('`','')
                    cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
                    for p in cell.paragraphs:
                        p.paragraph_format.space_after=Pt(2)
                        for run in p.runs:
                            run.font.name='Microsoft YaHei'; run.font.size=Pt(9)
                            if ri==0: run.font.bold=True
            for row in table.rows:
                for cell in row.cells:
                    tcPr=cell._tc.get_or_add_tcPr()
                    borders=OxmlElement('w:tcBorders')
                    for edge in ('top','left','bottom','right'):
                        tag=OxmlElement(f'w:{edge}'); tag.set(qn('w:val'),'single'); tag.set(qn('w:color'),'D9D9D9'); borders.append(tag)
                    tcPr.append(borders)
        continue
    if line.startswith('# '): add_text(line[2:], 'Title')
    elif line.startswith('## '): add_text(line[3:], 'Heading 1')
    elif line.startswith('### '): add_text(line[4:], 'Heading 2')
    elif line.startswith('> '):
        p=add_text(line[2:]); p.runs[0].italic=True
    elif line.startswith('- '): add_text(line[2:], 'List Bullet')
    elif len(line)>2 and line[0].isdigit() and '. ' in line[:4]: add_text(line, 'List Number')
    else: add_text(line)
    i+=1

footer=sec.footer.paragraphs[0]
footer.alignment=WD_ALIGN_PARAGRAPH.CENTER
footer.add_run('LensFlow 大学生创新创业计划书｜申报草案')
doc.save(out)
print(out)

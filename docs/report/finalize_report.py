from pathlib import Path

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml.ns import qn
from docx.shared import Mm, Pt

from build_report import OUTPUT, set_font

document = Document(OUTPUT)
styles = document.styles
entry_styles = {}
for level, name in ((1, 'Курс_содержание_1'), (2, 'Курс_содержание_2')):
    try:
        style = styles[name]
    except KeyError:
        style = styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
    set_font(style, 'Times New Roman', 14)
    style.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    style.paragraph_format.space_after = Pt(5)
    style.paragraph_format.line_spacing = 1.5 if level == 1 else 1.0
    style.paragraph_format.left_indent = Mm(0 if level == 1 else 3.9)
    style.paragraph_format.tab_stops.add_tab_stop(
        Mm(169.8), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS
    )
    entry_styles[styles[f'toc {level}'].style_id] = style.style_id

for paragraph in document.element.body.iter(qn('w:p')):
    properties = paragraph.find(qn('w:pPr'))
    if properties is None:
        continue
    style = properties.find(qn('w:pStyle'))
    if style is not None and style.get(qn('w:val')) in entry_styles:
        style.set(qn('w:val'), entry_styles[style.get(qn('w:val'))])

document.save(OUTPUT)
print(f'Финальные стили содержания применены: {Path(OUTPUT).name}')

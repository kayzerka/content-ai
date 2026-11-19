"""Deterministic Markdown-to-PDF renderer; no AI in layout."""
from pathlib import Path
import re, html, hashlib
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, LongTable, TableStyle, KeepTogether, ImageAndFlowables, PageBreak
from reportlab.platypus.tableofcontents import TableOfContents
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

FONT_CANDIDATES = [
    '/System/Library/Fonts/Supplemental/Arial Unicode.ttf',
    '/System/Library/Fonts/Supplemental/Arial.ttf',
    '/System/Library/Fonts/Supplemental/DejaVuSans.ttf',
    '/Library/Fonts/Arial Unicode.ttf',
    '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
]

def _font():
    for path in FONT_CANDIDATES:
        if Path(path).is_file():
            try:
                pdfmetrics.registerFont(TTFont('MethodologyUnicode', path))
                return 'MethodologyUnicode'
            except Exception:
                pass
    raise RuntimeError('No Cyrillic-capable TTF font found. Install DejaVu Sans or Arial Unicode.')

def _inline(text):
    text = html.escape(text)
    text = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', text)
    text = re.sub(r'(?<!\*)\*([^*]+)\*', r'<i>\1</i>', text)
    return text


# METHODOLOGY_PDF_NAVIGATION_V1
def _pdf_effective_title(content, fallback):
    for raw in content.splitlines()[:45]:
        line=re.sub(r'^#{1,6}\s*', '', raw.strip())
        line=re.sub(r'\*\*(.*?)\*\*', r'\1', line).strip()
        m=re.match(r'^(\d{1,2})\s*(?:[-–—.]\s*)?(?:ЕНЕРГІЯ|АРКАН)\s*[-–—:]\s*(.+)$',line,re.I)
        if m and 1<=int(m.group(1))<=22:
            return f'{int(m.group(1))} ЕНЕРГІЯ — {m.group(2).strip()}'
    return fallback

class _NavigationDocTemplate(SimpleDocTemplate):
    def afterFlowable(self, flowable):
        level=getattr(flowable,'_method_heading_level',None)
        if level is None: return
        key=flowable._method_heading_key
        label=flowable._method_heading_label
        self.canv.bookmarkPage(key)
        self.canv.addOutlineEntry(label,key,level=0)
        self.notify('TOCEntry',(min(level-1,2),label,self.page,key))

def _navigation_toc(styles):
    toc=TableOfContents()
    toc.levelStyles=[
        ParagraphStyle('NavToc1',parent=styles['body'],fontSize=13,leading=20,leftIndent=0,spaceAfter=6),
        ParagraphStyle('NavToc2',parent=styles['body'],fontSize=12,leading=18,leftIndent=16,spaceAfter=4),
        ParagraphStyle('NavToc3',parent=styles['body'],fontSize=11,leading=16,leftIndent=32,spaceAfter=3)]
    return toc

# CONTENT_AI_AUTO_COLUMN_WIDTH_V3
def _method_auto_col_widths(rows, usable):
    import math
    n=max(map(len,rows))
    if n==1: return [usable]
    columns=[[str(r[i]) if i<len(r) else '' for r in rows] for i in range(n)]
    scores=[]
    for cells in columns:
        values=cells[1:] or cells
        lengths=sorted(len(v.strip()) for v in values)
        median=lengths[len(lengths)//2]
        word=max((len(w) for v in cells for w in v.split()),default=0)
        scores.append(max(1.0,math.sqrt(max(1,median))+0.6*min(word,28)))
    arcana=n==3 and 'аркан' in columns[0][0].lower()
    lows=[.12,.20,.45] if arcana else [min(.12,.65/n)]*n
    highs=[.19,.32,.68] if arcana else [min(.75,1-(n-1)*lows[0])]*n
    allocations=[None]*n
    pending=list(range(n))
    while pending:
        remaining=1-sum(v for v in allocations if v is not None)
        total=sum(scores[i] for i in pending)
        proposed={i:remaining*scores[i]/total for i in pending}
        capped=next((i for i in pending if proposed[i]<lows[i] or proposed[i]>highs[i]),None)
        if capped is None:
            for i in pending: allocations[i]=proposed[i]
            break
        allocations[capped]=max(lows[capped],min(highs[capped],proposed[capped]))
        pending.remove(capped)
    return [usable*f for f in allocations]

def render_pdf(content: str, title: str, output: Path):
    from services.methodology_filename_service import effective_title
    title = str(title).strip() or effective_title(_pdf_effective_title(content, title), '', content)
    font = _font()
    output.parent.mkdir(parents=True, exist_ok=True)
    styles = {
        'body': ParagraphStyle('MethodBody', fontName=font, fontSize=16, leading=24, spaceAfter=8),
        'title': ParagraphStyle('MethodTitle', fontName=font, fontSize=28, leading=38, alignment=TA_CENTER, spaceAfter=24, textColor=colors.HexColor('#17324d')),
        'h1': ParagraphStyle('MethodH1', fontName=font, fontSize=24, leading=33, spaceBefore=20, spaceAfter=12, textColor=colors.HexColor('#17324d'), keepWithNext=True),
        'h2': ParagraphStyle('MethodH2', fontName=font, fontSize=21, leading=30, spaceBefore=16, spaceAfter=9, textColor=colors.HexColor('#245475'), keepWithNext=True),
        'h3': ParagraphStyle('MethodH3', fontName=font, fontSize=18, leading=27, spaceBefore=12, spaceAfter=7, keepWithNext=True),
        'cell': ParagraphStyle('MethodCell', fontName=font, fontSize=16, leading=24),
    }
    headings=[]
    blocks=[]
    lines=content.splitlines()
    i=0
    while i<len(lines):
        line=lines[i].strip()
        if not line:
            blocks.append(Spacer(1,5)); i+=1; continue
        tarot_image = _tarot_pdf_image(line)
        if tarot_image is not None:
            # Native ReportLab float: wrap multiple paragraphs and list items.
            # ImageAndFlowables automatically returns to full page width below
            # the image, unlike a two-cell Table that consumes only one line.
            tarot_match = _TAROT_IMAGE_LINE.fullmatch(line)
            layout = tarot_match.group(4) if tarot_match else None
            if layout in ('wrap-left', 'wrap-right'):
                side_blocks = []
                next_i = i + 1
                # Consume regular text until the next image, markdown table,
                # or structural heading. Blank lines are preserved as spacing.
                while next_i < len(lines):
                    raw = lines[next_i].strip()
                    if raw.startswith(('![', '|', '#')):
                        break
                    if not raw:
                        if side_blocks:
                            side_blocks.append(Spacer(1, 5))
                        next_i += 1
                        continue
                    if raw.startswith(('- ', '* ')):
                        side_blocks.append(Paragraph('• ' + _inline(raw[2:]), styles['body']))
                    else:
                        side_blocks.append(Paragraph(_inline(raw), styles['body']))
                    next_i += 1
                    # Keep only the opening text alongside the image. The
                    # remaining paragraphs will flow normally after it.
                    if sum(isinstance(item, Paragraph) for item in side_blocks) >= 3:
                        break
                while side_blocks and isinstance(side_blocks[-1], Spacer):
                    side_blocks.pop()
                if side_blocks:
                    blocks.append(Spacer(1, 9))
                    blocks.append(ImageAndFlowables(
                        tarot_image, side_blocks,
                        imageSide='left' if layout == 'wrap-left' else 'right',
                        imageLeftPadding=0 if layout == 'wrap-left' else 14,
                        imageRightPadding=14 if layout == 'wrap-left' else 0,
                        imageTopPadding=0, imageBottomPadding=8,
                    ))
                    blocks.append(Spacer(1, 9))
                    i = next_i
                    continue
            blocks.append(Spacer(1,9)); blocks.append(tarot_image); blocks.append(Spacer(1,9)); i+=1; continue
        m=re.match(r'^(#{1,4})\s+(.+)',line)
        if m:
            level=min(len(m.group(1)),3)
            label=m.group(2)
            anchor=f'section-{len(headings)+1}'
            headings.append((level,label,anchor))
            heading=Paragraph(_inline(label),styles['h'+str(level)])
            heading._method_heading_level=level
            heading._method_heading_label=label
            heading._method_heading_key=anchor
            blocks.append(heading)
            i+=1; continue
        if line.startswith('|') and line.endswith('|'):
            rows=[]
            while i<len(lines):
                raw=lines[i].strip()
                if not (raw.startswith('|') and raw.endswith('|')): break
                cells=[c.strip() for c in raw[1:-1].split('|')]
                if not all(re.fullmatch(r':?-{3,}:?',c) for c in cells):
                    rows.append(cells)
                i+=1
            if rows:
                width=max(map(len,rows)); rows=[r+['']*(width-len(r)) for r in rows]
                usable=A4[0]-86
                # CONTENT_AI_ARCANA_TABLE_CONTINUATION_V2
                # Split only Arcana tables into per-Arcana tables. A long Arcana
                # description can continue on another page without repeating
                # the header halfway through the same Arcana.
                arcana_table = (width >= 2 and len(rows) > 1 and
                    re.search(r'аркан', rows[0][0], re.I) is not None and
                    any(re.match(r'^\s*(?:[1-9]|1\d|2[0-2])(?:\D|$)', r[0]) for r in rows[1:]))
                if arcana_table:
                    groups=[]
                    for r in rows[1:]:
                        new_arcana = re.match(r'^\s*(?:[1-9]|1\d|2[0-2])(?:\D|$)', r[0]) is not None
                        if new_arcana or not groups:
                            groups.append([])
                        groups[-1].append(r)
                    table_groups = [[rows[0]]+g for g in groups]
                else:
                    table_groups = [rows]
                # V4: one continuous table ensures that all Arcana headers,
                # rows and split-page fragments share the same origin and widths.
                # A new header is inserted only when a new Arcana begins.
                if arcana_table:
                    flat_rows=[]
                    header_indices=[]
                    for group in table_groups:
                        header_indices.append(len(flat_rows))
                        flat_rows.extend(group)
                else:
                    flat_rows=rows
                    header_indices=[0]
                column_widths=_method_auto_col_widths(rows, usable)
                table=LongTable(
                    [[Paragraph(_inline(c),styles['cell']) for c in r] for r in flat_rows],
                    colWidths=column_widths,
                    repeatRows=0 if arcana_table else (1 if len(rows)>1 else 0),
                    splitInRow=1, hAlign='LEFT')
                commands=[
                    ('GRID',(0,0),(-1,-1),.4,colors.HexColor('#aebfcb')),
                    ('VALIGN',(0,0),(-1,-1),'TOP'),
                    ('LEFTPADDING',(0,0),(-1,-1),7.8),
                    ('RIGHTPADDING',(0,0),(-1,-1),7.8),
                    ('TOPPADDING',(0,0),(-1,-1),7.8),
                    ('BOTTOMPADDING',(0,0),(-1,-1),7.8)]
                for header_idx in header_indices:
                    commands.append(('BACKGROUND',(0,header_idx),(-1,header_idx),
                                     colors.HexColor('#e6edf3')))
                table.setStyle(TableStyle(commands))
                blocks.append(table)
            continue
        if line.startswith(('- ','* ')):
            blocks.append(Paragraph('• '+_inline(line[2:]),styles['body']))
        else:
            blocks.append(Paragraph(_inline(line),styles['body']))
        i+=1
    story=[Paragraph(_inline(title),styles['title'])]
    # METHODOLOGY_NO_FORCED_TOC_V2: content begins directly after title.
    story+=blocks
    def footer(canvas,doc):
        canvas.setFont(font,10.4)
        canvas.setFillColor(colors.HexColor('#68798b'))
        canvas.drawRightString(A4[0]-43,28,str(doc.page))
    doc=_NavigationDocTemplate(str(output),pagesize=A4,leftMargin=43,rightMargin=43,topMargin=48,bottomMargin=45,title=title,author='Регресолог')
    doc.multiBuild(story,onFirstPage=footer,onLaterPages=footer,maxPasses=8)
    return {'path':str(output),'sha256':hashlib.sha256(output.read_bytes()).hexdigest(),'bytes':output.stat().st_size}


# TAROT_MAJOR_PICKER_V1_20261023
# Only explicit local tarot://major/<approved filename> links are rendered as images.
from reportlab.platypus import Image as _TarotPDFImage
from reportlab.lib.utils import ImageReader as _TarotImageReader

_TAROT_MAJOR_PDF_NAMES = (
    'fool','magician','high_priestess','empress','emperor','hierophant','lovers',
    'chariot','strength','hermit','wheel_of_fortune','justice','hanged_man',
    'death','temperance','devil','tower','star','moon','sun','judgement','world'
)
_TAROT_MAJOR_PDF_DIR = Path(__file__).resolve().parent.parent / 'data' / 'tarot_images' / 'major'
_TAROT_MAJOR_PDF_ALLOWED = {f'{i:02d}_{name}.jpg' for i,name in enumerate(_TAROT_MAJOR_PDF_NAMES)}
_TAROT_IMAGE_LINE = re.compile(r'^!\[([^\]\n]{0,150})\]\(tarot://major/([a-z0-9_]+\.jpg)(?:\?width=(small|medium|large)(?:&align=(left|center|right|wrap-left|wrap-right))?)?\)$') # TAROT_LAYOUT_PATCH_V1_20261023

def _tarot_pdf_image(line):
    match = _TAROT_IMAGE_LINE.fullmatch(line)
    if not match:
        return None
    filename = match.group(2)
    if filename not in _TAROT_MAJOR_PDF_ALLOWED:
        raise ValueError('Unapproved tarot image: ' + filename)
    path = _TAROT_MAJOR_PDF_DIR / filename
    if not path.is_file():
        raise FileNotFoundError('Missing tarot image: ' + str(path))
    image_w, image_h = _TarotImageReader(str(path)).getSize()
    width = {'small': 125, 'medium': 190, 'large': 265}.get(match.group(3), 190)
    img = _TarotPDFImage(str(path), width=width, height=width * image_h / image_w)
    img.hAlign = (match.group(4) or 'center').replace('wrap-', '').upper()
    return img

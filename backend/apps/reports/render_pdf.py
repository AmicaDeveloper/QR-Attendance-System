"""PDF rendering with ReportLab (A4; landscape automatically for wide tables)."""
import io
from xml.sax.saxutils import escape

from django.conf import settings
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table as RLTable, TableStyle

from .base import PDF_DETAIL_LIMIT

NAVY = colors.HexColor("#14284b")
LIGHT = colors.HexColor("#eef2f8")
GRID = colors.HexColor("#c5cfdf")
MAX_CELL = 300

_styles = getSampleStyleSheet()
BODY = ParagraphStyle("body", parent=_styles["BodyText"], fontName="Helvetica", fontSize=8.5, leading=10.5, alignment=TA_LEFT)
CELL = ParagraphStyle("cell", parent=BODY, fontSize=7.5, leading=9)
HEAD = ParagraphStyle("head", parent=CELL, fontName="Helvetica-Bold", textColor=colors.white)
LABEL = ParagraphStyle("label", parent=BODY, fontName="Helvetica-Bold", textColor=NAVY)
H2 = ParagraphStyle("h2", parent=_styles["Heading2"], fontName="Helvetica-Bold", fontSize=11, textColor=NAVY, spaceBefore=10, spaceAfter=4)
TITLE = ParagraphStyle("title", parent=_styles["Title"], fontName="Helvetica-Bold", fontSize=16, textColor=NAVY, alignment=TA_LEFT, spaceAfter=2)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=7.5, leading=9, textColor=colors.HexColor("#555555"))


def _text(value):
    text = "—" if value is None or value == "" else str(value)
    if len(text) > MAX_CELL:
        text = text[: MAX_CELL - 1] + "…"
    return escape(text).replace("\n", "<br/>")


class _NumberedCanvas(canvas.Canvas):
    """Writes 'Page x of y' once the total page count is known."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved = []

    def showPage(self):
        self._saved.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._saved)
        for state in self._saved:
            self.__dict__.update(state)
            self.setFont("Helvetica", 7.5)
            self.setFillColor(colors.HexColor("#555555"))
            self.drawRightString(self._pagesize[0] - 15 * mm, 9 * mm, f"Page {self._pageNumber} of {total}")
            super().showPage()
        super().save()


def _col_widths(columns, rows, available):
    weights = []
    for i, head in enumerate(columns):
        longest = max([len(str(head))] + [min(len(str(r[i])), 40) for r in rows[:200] if i < len(r)])
        weights.append(max(5, min(longest, 40)))
    scale = available / sum(weights)
    return [w * scale for w in weights]


def _table(table, available):
    rows = table.rows[:PDF_DETAIL_LIMIT]
    data = [[Paragraph(_text(c), HEAD) for c in table.columns]]
    data += [[Paragraph(_text(c), CELL) for c in r] for r in rows] or [[Paragraph("No records for this selection.", CELL)] + [""] * (len(table.columns) - 1)]
    t = RLTable(data, colWidths=_col_widths(table.columns, rows, available), repeatRows=1)
    style = [("BACKGROUND", (0, 0), (-1, 0), NAVY), ("GRID", (0, 0), (-1, -1), 0.25, GRID), ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]), ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
             ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]
    if not rows:
        style.append(("SPAN", (0, 1), (-1, 1)))
    t.setStyle(TableStyle(style))
    note = table.note or (f"Showing the first {PDF_DETAIL_LIMIT} of {len(table.rows)} rows. Use the Excel export for the complete listing." if len(table.rows) > PDF_DETAIL_LIMIT else "")
    return [Paragraph(_text(table.title), H2), t] + ([Paragraph(_text(note), SMALL)] if note else [])


def _pairs(pairs, available):
    data = [[Paragraph(_text(k), LABEL), Paragraph(_text(v), BODY)] for k, v in pairs]
    t = RLTable(data, colWidths=[available * 0.32, available * 0.68])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.25, GRID), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
    return t


def render_pdf(report, generated_by, reference):
    wide = any(len(t.columns) > 7 for t in report.tables)
    pagesize = landscape(A4) if wide else A4
    margin_x, top, bottom = 15 * mm, 24 * mm, 16 * mm
    buf = io.BytesIO()
    now = timezone.localtime()
    doc = SimpleDocTemplate(buf, pagesize=pagesize, leftMargin=margin_x, rightMargin=margin_x, topMargin=top, bottomMargin=bottom,
                            title=report.title, author=settings.REPORT_SYSTEM_NAME, subject=f"Reference {reference}")
    available = pagesize[0] - 2 * margin_x
    institution, system, disclaimer = settings.REPORT_INSTITUTION_NAME, settings.REPORT_SYSTEM_NAME, settings.REPORT_DISCLAIMER

    def chrome(cnv, d):
        w, h = pagesize
        cnv.saveState()
        cnv.setFillColor(NAVY)
        cnv.rect(0, h - 17 * mm, w, 17 * mm, stroke=0, fill=1)
        cnv.setFillColor(colors.white)
        cnv.setFont("Helvetica-Bold", 12)
        cnv.drawString(margin_x, h - 8.5 * mm, institution)
        cnv.setFont("Helvetica", 8)
        cnv.drawString(margin_x, h - 13 * mm, system)
        cnv.drawRightString(w - margin_x, h - 8.5 * mm, report.title)
        cnv.setFillColor(colors.HexColor("#555555"))
        cnv.setFont("Helvetica", 7)
        cnv.drawString(margin_x, 9 * mm, disclaimer[:150])
        cnv.drawString(margin_x, 5.5 * mm, f"Reference {reference}")
        cnv.restoreState()

    story = [Paragraph(_text(report.title), TITLE),
             Paragraph(_text(f"Period: {report.period}   |   Generated: {now:%d %b %Y %H:%M}   |   By: {generated_by}"), SMALL), Spacer(1, 5)]
    if report.info:
        story += [Paragraph("Details", H2), _pairs(report.info, available)]
    if report.summary:
        story += [Paragraph("Attendance statistics" if "attend" in " ".join(k.lower() for k, _ in report.summary) else "Summary", H2), _pairs(report.summary, available)]
    for note in report.notes:
        story.append(Paragraph(_text(note), SMALL))
    for table in report.tables:
        story += _table(table, available)
    if report.signatures:
        rows = [[Paragraph(_text(role), LABEL), "Name: ______________________", "Signature: ______________________", "Date: ____________"] for role in report.signatures]
        sig = RLTable(rows, colWidths=[available * 0.28, available * 0.24, available * 0.28, available * 0.2], rowHeights=[11 * mm] * len(rows))
        sig.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "BOTTOM"), ("FONTSIZE", (1, 0), (-1, -1), 8), ("FONTNAME", (1, 0), (-1, -1), "Helvetica")]))
        story += [Spacer(1, 12), KeepTogether([Paragraph("Authorisation", H2), sig])]
    doc.build(story, onFirstPage=chrome, onLaterPages=chrome, canvasmaker=_NumberedCanvas)
    return buf.getvalue()

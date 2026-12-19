"""PDF (ReportLab) and Excel (openpyxl) report generation."""
import io
from datetime import datetime, timezone

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from openpyxl import Workbook  # noqa: E402
from openpyxl.chart import LineChart, Reference  # noqa: E402
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side  # noqa: E402
from openpyxl.utils import get_column_letter  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.enums import TA_CENTER  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet  # noqa: E402
from reportlab.lib.units import mm  # noqa: E402
from reportlab.graphics.shapes import Drawing, Path, Polygon, Rect  # noqa: E402
from reportlab.platypus import (Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle)  # noqa: E402

from app.models import Assessment, User  # noqa: E402
from app.services.ml_service import DISCLAIMER, EMERGENCY, format_value, probability_display  # noqa: E402
from ml import config as C  # noqa: E402

NAVY, TEAL, GREEN, GRAY, AMBER = "#0B1F3A", "#0E9AA7", "#2E9E73", "#64748B", "#D97706"


def safe_text(v) -> str:
    """Neutralise spreadsheet formula injection."""
    s = str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


def fmt_dt(dt) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%d %b %Y, %H:%M UTC")


# ----------------------------------------------------------------------------- charts
def _png(fig) -> io.BytesIO:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=170, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf


def probability_chart(p: float, threshold: float) -> io.BytesIO:
    fig, ax = plt.subplots(figsize=(7, 1.3))
    ax.barh([0], [1], color="#E2E8F0", height=0.5)
    ax.barh([0], [p], color=AMBER if p >= threshold else TEAL, height=0.5)
    ax.axvline(threshold, color=NAVY, ls="--", lw=1.2)
    ax.text(threshold, 0.42, f"threshold {threshold:.2f}", ha="center", va="bottom", fontsize=7, color=NAVY)
    ax.set_xlim(0, 1)
    ax.set_ylim(-0.4, 0.7)
    ax.set_yticks([])
    ax.set_xticks([0, .25, .5, .75, 1])
    ax.set_xticklabels(["0%", "25%", "50%", "75%", "100%"], fontsize=7)
    for sp in ("top", "right", "left"):
        ax.spines[sp].set_visible(False)
    ax.set_title(f"Model estimate: {probability_display(p)}", fontsize=9, color=NAVY, loc="left")
    return _png(fig)


def contribution_chart(contribs: list, top: int = 8) -> io.BytesIO:
    items = contribs[:top][::-1]
    fig, ax = plt.subplots(figsize=(7, 3.2))
    ax.barh([f"{c['label']} ({c['value_display']})" for c in items], [c["shap"] for c in items],
            color=[AMBER if c["shap"] > 0 else TEAL for c in items])
    ax.axvline(0, color=NAVY, lw=0.8)
    ax.tick_params(labelsize=7)
    ax.set_xlabel("Contribution to the model's score (log-odds). Right = raised, left = lowered", fontsize=7)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    return _png(fig)


# ----------------------------------------------------------------------------- PDF
def _logo(size=14 * mm) -> Drawing:
    d = Drawing(size, size)
    d.add(Rect(0, 0, size, size, rx=3, ry=3, fillColor=colors.HexColor(NAVY), strokeColor=None))
    p = Path(strokeColor=colors.HexColor("#5EEAD4"), strokeWidth=1.6, fillColor=None)
    y = size * 0.5
    pts = [(0.12, 0.5), (0.32, 0.5), (0.4, 0.78), (0.5, 0.2), (0.6, 0.62), (0.68, 0.5), (0.88, 0.5)]
    p.moveTo(pts[0][0] * size, pts[0][1] * size)
    for x, yy in pts[1:]:
        p.lineTo(x * size, yy * size)
    d.add(p)
    return d


def build_assessment_pdf(a: Assessment, user: User, model_metrics: dict | None) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=18 * mm, title="CardioInsight AI Assessment Report", author="CardioInsight AI")
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Title"], fontName="Helvetica-Bold", fontSize=20, textColor=colors.HexColor(NAVY), alignment=0)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontName="Helvetica-Bold", fontSize=12, textColor=colors.HexColor(NAVY), spaceBefore=10, spaceAfter=4)
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9, leading=12.5, textColor=colors.HexColor("#1E293B"))
    small = ParagraphStyle("s", parent=body, fontSize=7.5, leading=10, textColor=colors.HexColor(GRAY))
    warn = ParagraphStyle("w", parent=body, backColor=colors.HexColor("#FEF3C7"), borderColor=colors.HexColor(AMBER),
                          borderWidth=0.8, borderPadding=6, leading=12.5)

    def tbl(data, widths, header=True):
        t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
        st = [("FONTSIZE", (0, 0), (-1, -1), 8.5), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
              ("ROWBACKGROUNDS", (0, 1 if header else 0), (-1, -1), [colors.white, colors.HexColor("#F1F5F9")]),
              ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#CBD5E1")),
              ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
        if header:
            st += [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(NAVY)), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                   ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold")]
        t.setStyle(TableStyle(st))
        return t

    head = Table([[_logo(), Paragraph("CardioInsight AI<br/><font size=10 color='%s'>Cardiovascular model assessment report</font>" % GRAY, h1)]],
                 colWidths=[18 * mm, 150 * mm])
    head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    story = [head, Spacer(1, 6)]
    story.append(Paragraph(EMERGENCY, warn))
    story.append(Paragraph("Report details", h2))
    story.append(tbl([["Name", user.full_name], ["Email", user.email], ["Assessment date", fmt_dt(a.created_at)],
                      ["Assessment ID", a.id], ["Report generated", fmt_dt(datetime.now(timezone.utc))]],
                     [40 * mm, 128 * mm], header=False))
    story.append(Paragraph("Model output", h2))
    story.append(tbl([["Estimated model probability", probability_display(a.probability)],
                      ["Model classification", f"{a.prediction_label} (decision threshold {a.threshold:.2f})"],
                      ["Meaning", "Positive = the model's 'heart disease present' class from its training data. "
                                  "This is not a diagnosis."]], [55 * mm, 113 * mm], header=False))
    story.append(Spacer(1, 4))
    story.append(Image(probability_chart(a.probability, a.threshold), width=168 * mm, height=31 * mm))
    contribs = a.explanation.get("contributions", [])
    story.append(KeepTogether([
        Paragraph("Feature contributions (SHAP)", h2),
        Image(contribution_chart(contribs), width=160 * mm, height=73 * mm),
        Paragraph(a.explanation.get("note", ""), small)]))
    story.append(Paragraph("Submitted information", h2))
    rows = [["Item", "Value"]]
    for f in C.ALL_FEATURES:
        rows.append([C.FEATURE_METADATA[f]["label"], format_value(f, a.inputs[f])])
    story.append(tbl(rows, [90 * mm, 78 * mm]))
    story.append(Paragraph("Top contributions in words", h2))
    rows = [["Input", "Effect on model score", "Contribution"]]
    for c in contribs[:8]:
        rows.append([f"{c['label']} ({c['value_display']})", {"increases": "raised", "decreases": "lowered",
                                                              "neutral": "barely changed"}[c["direction"]], f"{c['shap']:+.3f}"])
    story.append(tbl(rows, [95 * mm, 45 * mm, 28 * mm]))
    story.append(Paragraph("Model information", h2))
    info = [["Model", a.model_name], ["Model version", a.model_version], ["Decision threshold", f"{a.threshold:.2f}"]]
    if model_metrics:
        t = model_metrics.get("test", {})
        info.append(["Held-out test ROC-AUC", f"{t.get('roc_auc', 0):.3f} (on the dataset's own test split)"])
    story.append(tbl(info, [55 * mm, 113 * mm], header=False))
    story.append(Paragraph("Important limitations", h2))
    for line in ["The model was trained on a dataset of unverified provenance that appears to be synthetic.",
                 "It has been evaluated only on a held-out part of that dataset, with no external or clinical validation.",
                 "The estimate depends only on the 20 inputs listed; many relevant factors are not captured.",
                 "Feature contributions describe the model's arithmetic, not medical causes."]:
        story.append(Paragraph("&bull; " + line, body))
    story.append(Paragraph("Medical disclaimer", h2))
    story.append(Paragraph(DISCLAIMER, body))

    def footer(canvas, d):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor(GRAY))
        canvas.drawString(18 * mm, 10 * mm, "CardioInsight AI - educational model output, not medical advice")
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {d.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


# ----------------------------------------------------------------------------- Excel
def build_history_workbook(user: User, rows: list[Assessment]) -> bytes:
    wb = Workbook()
    thin = Side(style="thin", color="CBD5E1")
    hdr_fill, hdr_font = PatternFill("solid", fgColor="0B1F3A"), Font(bold=True, color="FFFFFF", name="Calibri")
    ws = wb.active
    ws.title = "Summary"
    ws.sheet_view.showGridLines = False
    ws["B2"], ws["B2"].font = "CardioInsight AI - assessment history", Font(size=16, bold=True, color="0B1F3A")
    meta = [("Name", safe_text(user.full_name)), ("Email", safe_text(user.email)),
            ("Generated", fmt_dt(datetime.now(timezone.utc))), ("Assessments", len(rows)),
            ("Average model probability", (sum(r.probability for r in rows) / len(rows)) if rows else None),
            ("Positive model outputs", sum(r.prediction for r in rows))]
    for i, (k, v) in enumerate(meta, start=4):
        ws.cell(i, 2, k).font = Font(bold=True, color="0B1F3A")
        c = ws.cell(i, 3, v)
        if k.startswith("Average") and v is not None:
            c.number_format = "0.0%"
    ws["B11"] = DISCLAIMER
    ws["B11"].alignment = Alignment(wrap_text=True, vertical="top")
    ws.merge_cells("B11:F14")
    ws["B11"].fill = PatternFill("solid", fgColor="FEF3C7")
    ws.column_dimensions["B"].width, ws.column_dimensions["C"].width = 28, 34

    wa = wb.create_sheet("Assessments")
    cols = ["Date (UTC)", "Assessment ID", "Model probability", "Classification", "Threshold", "Model version"] + \
           [C.FEATURE_METADATA[f]["label"] for f in C.ALL_FEATURES]
    wa.append(cols)
    for r in rows:
        wa.append([fmt_dt(r.created_at), r.id, r.probability, safe_text(r.prediction_label), r.threshold, safe_text(r.model_version)]
                  + [safe_text(format_value(f, r.inputs[f])) for f in C.ALL_FEATURES])
    for j, _ in enumerate(cols, start=1):
        c = wa.cell(1, j)
        c.fill, c.font = hdr_fill, hdr_font
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        wa.column_dimensions[get_column_letter(j)].width = 22 if j > 2 else (22 if j == 1 else 38)
    for i in range(2, len(rows) + 2):
        wa.cell(i, 3).number_format = "0.0%"
        for j in range(1, len(cols) + 1):
            wa.cell(i, j).border = Border(bottom=thin)
            if i % 2 == 1:
                wa.cell(i, j).fill = PatternFill("solid", fgColor="F1F5F9")
    wa.freeze_panes = "C2"
    wa.row_dimensions[1].height = 32
    if rows:
        wa.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{len(rows) + 1}"
        ch = LineChart()
        ch.title, ch.y_axis.title, ch.x_axis.title = "Model probability over time", "Probability", "Assessment #"
        ch.y_axis.number_format, ch.y_axis.scaling.min, ch.y_axis.scaling.max = "0%", 0, 1
        ch.add_data(Reference(wa, min_col=3, min_row=1, max_row=len(rows) + 1), titles_from_data=True)
        ch.height, ch.width = 8, 18
        wt = wb.create_sheet("Trend")
        wt["A1"] = "Each point is the model output for the values entered at that time; it does not measure a change in health."
        wt.add_chart(ch, "A3")
    wb.properties.creator = "CardioInsight AI"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()

"""Project-season monitoring draft. The same rows feed both formats."""

from collections import Counter
from io import BytesIO
from xml.sax.saxutils import escape
from openpyxl import Workbook
from openpyxl.styles import Font
from reportlab.lib.pagesizes import landscape, A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Table,
    TableStyle,
    Spacer,
    PageBreak,
)
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib import colors
from .models import load_config

DISCLAIMER = "Draft, not an official submission"


def render(ws, project, year, kind):
    constants = load_config()
    headers = [
        "Field",
        "Farmer",
        "Start",
        "End",
        "Evidence items",
        "Status",
        "Reason",
        "Stage",
        "t CO2e",
        "Low",
        "High",
    ]
    rows = []
    for f in ws.fields:
        values = list(f.estimate.model_dump().values()) if f.estimate else [None] * 3
        summary = ", ".join(
            f"{kind}: {count}" for kind, count in f.evidence_summary.items()
        )
        rows.append(
            [
                f.id,
                f.farmer,
                f.start,
                f.end,
                summary or "—",
                f.status,
                f.reason,
                f.stage,
                *values,
            ]
        )
    counts = Counter(f.status for f in ws.fields)
    meta = [
        ["Project", project],
        ["Year", year],
        [
            "Method",
            (
                "J-Credit methodology: pending source PDF"
                if ws.methodology_pending
                else ws.methodology
            ),
        ],
        ["Version", ws.version],
        ["Varying factors", ", ".join(ws.varying_factors)],
        ["Status counts", ", ".join(f"{k}: {v}" for k, v in sorted(counts.items()))],
        ["Confirmed fields", f"{ws.confirmed_fields} of {len(ws.fields)}"],
        ["Confirmed estimate", ws.confirmed.reduction_tco2e],
        ["Low", ws.confirmed.low_tco2e],
        ["High", ws.confirmed.high_tco2e],
        ["All declared fields, not confirmed", ws.total.reduction_tco2e],
        ["Notice", DISCLAIMER],
    ]
    assumptions = [
        [k, *[v[c] for c in ("value", "unit", "low", "high", "source")]]
        for k, v in constants.items()
    ]
    buf = BytesIO()
    if kind == "xlsx":
        book = Workbook()
        book.remove(book.active)
        for title, head, data in [
            ("Draft", ["Setting", "Value"], meta),
            ("Fields", headers, rows),
            (
                "Constants",
                ["Parameter", "Value", "Unit", "Low", "High", "Source"],
                assumptions,
            ),
        ]:
            sheet = book.create_sheet(title)
            for line in [head, *data]:
                sheet.append(line)
                for cell in sheet[sheet.max_row]:
                    if isinstance(cell.value, str):
                        cell.data_type = "s"
            for cell in sheet[1]:
                cell.font = Font(bold=True, color="185745")
            sheet.freeze_panes = "B2"
            for col in sheet.columns:
                sheet.column_dimensions[col[0].column_letter].width = min(
                    100, max(len(str(c.value or "")) for c in col) + 3
                )
        book.save(buf)
    else:
        font = "HeiseiKakuGo-W5"
        pdfmetrics.registerFont(UnicodeCIDFont(font))

        def p(text, size=10):
            return Paragraph(
                escape(str(text)),
                ParagraphStyle(
                    "text",
                    fontName=font,
                    fontSize=size,
                    leading=size * 1.45,
                    wordWrap="CJK",
                ),
            )

        def grid(data, widths):
            t = Table(
                [
                    [
                        p(f"{x:.3f}" if isinstance(x, float) else x or "—", 8)
                        for x in row
                    ]
                    for row in data
                ],
                colWidths=widths,
                repeatRows=1,
            )
            t.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#d7e8dc")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ]
                )
            )
            return t

        story = [
            p("Green Carbon ｜ モニタリング報告書（草案）", 20),
            p(DISCLAIMER),
            Spacer(1, 12),
            grid([["Setting", "Value"], *meta], [140, 400]),
            PageBreak(),
            p("Field register", 16),
            grid([headers, *rows], [50, 62, 60, 60, 52, 62, 140, 62, 55, 55, 55]),
            PageBreak(),
            p("Parameters and sources", 16),
            grid(
                [["Parameter", "Value", "Unit", "Low", "High", "Source"], *assumptions],
                [100, 62, 70, 50, 50, 360],
            ),
        ]
        SimpleDocTemplate(
            buf, pagesize=landscape(A4), leftMargin=32, rightMargin=32
        ).build(story)
    return buf.getvalue()

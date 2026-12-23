from io import BytesIO
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .models import Field

METRICS = ["reduction_tco2e", "low_tco2e", "high_tco2e"]


def excel(fields, result, config):
    book = Workbook()
    book.remove(book.active)

    def sheet(name, columns, rows):
        ws = book.create_sheet(name)
        ws.append(columns)
        for row in rows:
            ws.append([row.get(key) for key in columns])
            for cell in ws[ws.max_row]:
                if isinstance(cell.value, str):
                    cell.data_type = "s"
        ws.freeze_panes = "B2"
        ws.auto_filter.ref = ws.dimensions
        for col in ws.columns:
            first = col[0]
            first.fill = PatternFill("solid", fgColor="245748")
            first.font = Font(bold=True, color="FFFFFF")
            ws.column_dimensions[get_column_letter(first.column)].width = min(
                130, max(len(str(cell.value or "")) for cell in col) + 3
            )

    sheet("Inputs", list(Field.model_fields), [f.model_dump() for f in fields])
    cols = [
        "field_id",
        "year",
        "eligible",
        "reason",
        "season_days",
        "baseline_days",
        "project_days",
        "extension_days",
        "daily_ef",
        "baseline_ch4_kg",
        "project_ch4_kg",
        "reduction_ch4_kg",
        *METRICS,
    ]
    sheet(
        "Results", cols, [*result["fields"], dict(field_id="Total", **result["total"])]
    )
    sheet(
        "Monthly",
        ["field_id", "month", "reduction_tco2e"],
        [
            dict(field_id=r["field_id"], month=m, reduction_tco2e=v)
            for r in result["fields"]
            for m, v in r["monthly"].items()
        ],
    )
    sheet(
        "Constants",
        ["name", "value", "unit", "low", "high", "source"],
        [dict(name=k, **v) for k, v in config.items()]
        + [dict(name="Varying factors", value=", ".join(result["varying_factors"]))],
    )
    buffer = BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def pdf(result, year):
    buffer = BytesIO()
    font = "HeiseiKakuGo-W5"
    pdfmetrics.registerFont(UnicodeCIDFont(font))

    def paragraph(text, size=12):
        return Paragraph(
            escape(str(text)),
            ParagraphStyle(
                "body",
                fontName=font,
                fontSize=size,
                leading=size * 1.55,
                wordWrap="CJK",
            ),
        )

    total = result["total"]
    story = [
        paragraph("Green Carbon", 16),
        paragraph("水田メタン削減量 推計レポート", 23),
        Spacer(1, 30),
        paragraph(f"対象年　{year}　｜　圃場数　{len(result['fields'])}"),
        paragraph(f"{total['reduction_tco2e']:.4f} t CO2e", 30),
        paragraph(
            f"95% 推計区間　{total['low_tco2e']:.4f} – {total['high_tco2e']:.4f} t CO2e"
        ),
        paragraph("変動係数　" + ", ".join(result["varying_factors"])),
        Spacer(1, 24),
        paragraph("申告値による推計です。衛星観測による確認結果は反映していません。"),
        paragraph("教育用の簡易推計。J-クレジット公式算定とは異なります。"),
        paragraph("排出係数・適格条件は要確認。サンプル圃場は合成データです。"),
        PageBreak(),
        paragraph("圃場別の削減量（t CO2e）", 18),
        Spacer(1, 14),
    ]
    rows = [["圃場 ID", "適格", "推計値", "下限", "上限"]]
    for row in result["fields"]:
        rows.append(
            [
                paragraph(row["field_id"], 10),
                "○" if row["eligible"] else "対象外",
                *[f"{row[k]:.4f}" for k in METRICS],
            ]
        )
    table = Table(rows, colWidths=[130, 62, 82, 82, 82], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, -1), font),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#245748")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.white, colors.HexColor("#edf4ed")],
                ),
            ]
        )
    )
    SimpleDocTemplate(buffer, pagesize=A4, title="Green Carbon").build(story + [table])
    return buffer.getvalue()

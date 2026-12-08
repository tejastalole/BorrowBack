"""ReportLab PDF digital loan receipt generator."""

from __future__ import annotations

import os
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.models.loan import Loan
from app.utils.dates import utc_now
from app.utils.money import format_currency

DISCLAIMER_TEXT = (
    "This document is a record generated from information entered by the user. "
    "It does not independently verify payment or establish legal enforceability."
)

_DEJAVU_REGULAR = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
_DEJAVU_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def register_pdf_fonts() -> tuple[str, str, bool]:
    """Register Unicode DejaVuSans fonts if available so ₹ renders cleanly."""
    if os.path.exists(_DEJAVU_REGULAR) and os.path.exists(_DEJAVU_BOLD):
        registered = pdfmetrics.getRegisteredFontNames()
        if "DejaVuSans" not in registered:
            pdfmetrics.registerFont(TTFont("DejaVuSans", _DEJAVU_REGULAR))
        if "DejaVuSans-Bold" not in registered:
            pdfmetrics.registerFont(TTFont("DejaVuSans-Bold", _DEJAVU_BOLD))
        return "DejaVuSans", "DejaVuSans-Bold", True
    return "Helvetica", "Helvetica-Bold", False


def _fmt_pdf_money(paise: int, currency: str, unicode_ok: bool) -> str:
    text = format_currency(paise, currency)
    if not unicode_ok:
        return text.replace("₹", "INR ")
    return text


def generate_loan_receipt_pdf(loan: Loan) -> bytes:
    """Build a polished BorrowBack Digital Loan Receipt PDF and return raw bytes."""
    regular_font, bold_font, unicode_ok = register_pdf_fonts()

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"BorrowBack Receipt BB-RCPT-{loan.id:05d}",
    )

    styles = getSampleStyleSheet()
    brand_style = ParagraphStyle(
        "BrandTitle",
        parent=styles["Heading1"],
        fontName=bold_font,
        fontSize=20,
        textColor=colors.HexColor("#635BFF"),
        spaceAfter=2,
    )
    subtitle_style = ParagraphStyle(
        "BrandSubtitle",
        parent=styles["Normal"],
        fontName=regular_font,
        fontSize=9,
        textColor=colors.HexColor("#64748B"),
        spaceAfter=10,
    )
    section_style = ParagraphStyle(
        "SectionHeader",
        parent=styles["Heading2"],
        fontName=bold_font,
        fontSize=12,
        textColor=colors.HexColor("#172033"),
        spaceBefore=10,
        spaceAfter=6,
    )
    normal_style = ParagraphStyle(
        "BodyNormal",
        parent=styles["Normal"],
        fontName=regular_font,
        fontSize=9.5,
        textColor=colors.HexColor("#172033"),
        leading=14,
    )
    disclaimer_style = ParagraphStyle(
        "Disclaimer",
        parent=styles["Normal"],
        fontName=regular_font,
        fontSize=8.5,
        textColor=colors.HexColor("#64748B"),
        leading=12,
    )

    receipt_id = f"BB-RCPT-{loan.id:05d}"
    generated_str = utc_now().strftime("%d %b %Y, %H:%M UTC")
    lender_name = loan.user.full_name if loan.user else "Lender"
    borrower_name = loan.borrower.full_name if loan.borrower else "Borrower"

    story = [
        Paragraph("BorrowBack", brand_style),
        Paragraph(
            f"Digital Lending Record &bull; Never forget money you've lent.",
            subtitle_style,
        ),
        HRFlowable(
            width="100%", thickness=1, color=colors.HexColor("#E2E8F0"), spaceAfter=10
        ),
    ]

    meta_data = [
        ["Receipt ID", receipt_id, "Generated Date", generated_str],
        ["Lender Name", lender_name, "Borrower Name", borrower_name],
        [
            "Loan Status",
            loan.computed_status,
            "Confirmation Status",
            loan.confirmation_status,
        ],
    ]
    meta_table = Table(meta_data, colWidths=[34 * mm, 53 * mm, 36 * mm, 51 * mm])
    meta_table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, -1), regular_font),
                ("FONTNAME", (0, 0), (0, -1), bold_font),
                ("FONTNAME", (2, 0), (2, -1), bold_font),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#64748B")),
                ("TEXTCOLOR", (2, 0), (2, -1), colors.HexColor("#64748B")),
                ("TEXTCOLOR", (1, 0), (1, -1), colors.HexColor("#172033")),
                ("TEXTCOLOR", (3, 0), (3, -1), colors.HexColor("#172033")),
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("INNERGRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#E2E8F0")),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(meta_table)
    story.append(Spacer(1, 8))

    story.append(Paragraph("Loan Financial Summary", section_style))
    summary_data = [
        ["Original Loan Amount", _fmt_pdf_money(loan.principal_paise, loan.currency, unicode_ok)],
        ["Total Repaid", _fmt_pdf_money(loan.repaid_paise, loan.currency, unicode_ok)],
        ["Outstanding Balance", _fmt_pdf_money(loan.outstanding_paise, loan.currency, unicode_ok)],
        ["Loan Date", loan.loan_date.strftime("%d %b %Y")],
        ["Expected Repayment Date", loan.expected_repayment_date.strftime("%d %b %Y")],
        ["Category / Method", f"{loan.category} • {loan.payment_method}"],
        ["Description", loan.description],
    ]
    if loan.transaction_reference:
        summary_data.append(["Transaction Reference", loan.transaction_reference])

    summary_table = Table(summary_data, colWidths=[56 * mm, 118 * mm])
    summary_table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, -1), regular_font),
                ("FONTNAME", (0, 0), (0, -1), bold_font),
                ("FONTNAME", (1, 2), (1, 2), bold_font),
                ("FONTSIZE", (0, 0), (-1, -1), 9.5),
                ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#64748B")),
                ("TEXTCOLOR", (1, 0), (1, -1), colors.HexColor("#172033")),
                ("TEXTCOLOR", (1, 2), (1, 2), colors.HexColor("#635BFF")),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("INNERGRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#E2E8F0")),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(summary_table)
    story.append(Spacer(1, 10))

    story.append(Paragraph("Payment History", section_style))
    repayments = sorted(loan.repayments, key=lambda r: (r.repayment_date, r.id))
    if repayments:
        rep_rows = [["#", "Date", "Method", "Reference", "Amount", "Notes"]]
        for idx, rep in enumerate(repayments, start=1):
            note_text = rep.notes or ("Correction entry" if rep.is_correction else "-")
            rep_rows.append(
                [
                    str(idx),
                    rep.repayment_date.strftime("%d %b %Y"),
                    rep.payment_method,
                    rep.transaction_reference or "-",
                    _fmt_pdf_money(rep.amount_paise, loan.currency, unicode_ok),
                    note_text[:45],
                ]
            )
        rep_table = Table(
            rep_rows,
            colWidths=[10 * mm, 26 * mm, 26 * mm, 32 * mm, 30 * mm, 50 * mm],
        )
        rep_table.setStyle(
            TableStyle(
                [
                    ("FONTNAME", (0, 0), (-1, 0), bold_font),
                    ("FONTNAME", (0, 1), (-1, -1), regular_font),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#172033")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                    ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("INNERGRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#E2E8F0")),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(rep_table)
    else:
        story.append(
            Paragraph("No repayments have been recorded for this loan yet.", normal_style)
        )

    story.append(Spacer(1, 14))
    story.append(
        HRFlowable(
            width="100%", thickness=0.75, color=colors.HexColor("#E2E8F0"), spaceAfter=8
        )
    )
    story.append(Paragraph(f"<b>Disclaimer:</b> {DISCLAIMER_TEXT}", disclaimer_style))

    doc.build(story)
    return buffer.getvalue()

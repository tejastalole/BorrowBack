"""Reporting, analytics, CSV export, and PDF report generation service."""

from __future__ import annotations

import csv
from collections import defaultdict
from datetime import date, timedelta
from io import BytesIO, StringIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.models.loan import LOAN_STATUSES, Loan
from app.models.repayment import Repayment
from app.services.receipt_service import DISCLAIMER_TEXT, register_pdf_fonts
from app.utils.dates import parse_iso_date, utc_now
from app.utils.money import format_currency, paise_to_decimal_str, paise_to_rupees
from app.utils.validators import sanitize_csv_cell


def resolve_date_range(
    period: str | None = None,
    start_date_str: str | None = None,
    end_date_str: str | None = None,
) -> tuple[date | None, date | None, str]:
    """Resolve named filter presets or custom date range into (start, end, label)."""
    today = date.today()
    key = (period or "all").strip().lower()

    if key == "today":
        return today, today, "Today"
    if key == "this_week":
        start = today - timedelta(days=today.weekday())
        return start, today, "This Week"
    if key == "this_month":
        start = today.replace(day=1)
        return start, today, "This Month"
    if key == "last_month":
        first_this_month = today.replace(day=1)
        last_prev = first_this_month - timedelta(days=1)
        start_prev = last_prev.replace(day=1)
        return start_prev, last_prev, "Last Month"
    if key == "this_year":
        start = today.replace(month=1, day=1)
        return start, today, "This Year"
    if key == "custom":
        start = parse_iso_date(start_date_str, "start date") if start_date_str else None
        end = parse_iso_date(end_date_str, "end date") if end_date_str else None
        if start and end and end < start:
            raise ValueError("End date cannot be earlier than start date.")
        return start, end, "Custom Range"
    return None, None, "All Time"


def _filter_loans_by_date(
    loans: list[Loan], start_date: date | None, end_date: date | None
) -> list[Loan]:
    result = []
    for loan in loans:
        if start_date and loan.loan_date < start_date:
            continue
        if end_date and loan.loan_date > end_date:
            continue
        result.append(loan)
    return result


def get_report_summary(
    user_id: int,
    period: str | None = None,
    start_date_str: str | None = None,
    end_date_str: str | None = None,
    currency: str = "INR",
) -> dict:
    start_date, end_date, label = resolve_date_range(
        period, start_date_str, end_date_str
    )
    all_loans = Loan.query.filter_by(user_id=user_id).all()
    filtered_loans = _filter_loans_by_date(all_loans, start_date, end_date)

    total_lent_paise = sum(l.principal_paise for l in filtered_loans)
    # Repayments received within the date window (across user's loans)
    all_repayments = Repayment.query.filter_by(user_id=user_id).all()
    filtered_repayments = [
        r
        for r in all_repayments
        if (not start_date or r.repayment_date >= start_date)
        and (not end_date or r.repayment_date <= end_date)
    ]
    total_received_in_period_paise = sum(r.amount_paise for r in filtered_repayments)

    loan_repaid_paise = sum(l.repaid_paise for l in filtered_loans)
    outstanding_paise = max(0, total_lent_paise - loan_repaid_paise)

    status_counts = {s: 0 for s in LOAN_STATUSES}
    for loan in filtered_loans:
        st = loan.computed_status
        status_counts[st] = status_counts.get(st, 0) + 1

    overdue_loans = [
        l.to_dict() for l in filtered_loans if l.computed_status == "Overdue"
    ]
    completed_loans = [
        l.to_dict() for l in filtered_loans if l.computed_status == "Fully Paid"
    ]

    return {
        "period": period or "all",
        "period_label": label,
        "start_date": start_date.isoformat() if start_date else None,
        "end_date": end_date.isoformat() if end_date else None,
        "total_loans": len(filtered_loans),
        "total_lent_paise": total_lent_paise,
        "total_received_paise": total_received_in_period_paise,
        "outstanding_paise": outstanding_paise,
        "total_lent": paise_to_rupees(total_lent_paise),
        "total_received": paise_to_rupees(total_received_in_period_paise),
        "outstanding": paise_to_rupees(outstanding_paise),
        "total_lent_formatted": format_currency(total_lent_paise, currency),
        "total_received_formatted": format_currency(
            total_received_in_period_paise, currency
        ),
        "outstanding_formatted": format_currency(outstanding_paise, currency),
        "status_distribution": status_counts,
        "overdue_loans": overdue_loans,
        "completed_loans": completed_loans,
        "loans": [l.to_dict() for l in filtered_loans],
    }


def get_monthly_trends(
    user_id: int,
    period: str | None = None,
    start_date_str: str | None = None,
    end_date_str: str | None = None,
) -> list[dict]:
    start_date, end_date, _ = resolve_date_range(period, start_date_str, end_date_str)
    loans = _filter_loans_by_date(
        Loan.query.filter_by(user_id=user_id).all(), start_date, end_date
    )
    repayments = [
        r
        for r in Repayment.query.filter_by(user_id=user_id).all()
        if (not start_date or r.repayment_date >= start_date)
        and (not end_date or r.repayment_date <= end_date)
    ]

    monthly = defaultdict(lambda: {"lent_paise": 0, "repaid_paise": 0})
    for l in loans:
        key = l.loan_date.strftime("%Y-%m")
        monthly[key]["lent_paise"] += l.principal_paise
    for r in repayments:
        key = r.repayment_date.strftime("%Y-%m")
        monthly[key]["repaid_paise"] += r.amount_paise

    if not monthly:
        today = date.today()
        key = today.strftime("%Y-%m")
        monthly[key] = {"lent_paise": 0, "repaid_paise": 0}

    rows = []
    for ym in sorted(monthly.keys()):
        y, m = map(int, ym.split("-"))
        label = date(y, m, 1).strftime("%b %Y")
        data = monthly[ym]
        rows.append(
            {
                "month": ym,
                "label": label,
                "lent_paise": data["lent_paise"],
                "repaid_paise": data["repaid_paise"],
                "lent": paise_to_rupees(data["lent_paise"]),
                "repaid": paise_to_rupees(data["repaid_paise"]),
            }
        )
    return rows


def get_borrower_breakdown(
    user_id: int,
    period: str | None = None,
    start_date_str: str | None = None,
    end_date_str: str | None = None,
    currency: str = "INR",
) -> list[dict]:
    start_date, end_date, _ = resolve_date_range(period, start_date_str, end_date_str)
    loans = _filter_loans_by_date(
        Loan.query.filter_by(user_id=user_id).all(), start_date, end_date
    )

    by_borrower: dict[int, dict] = {}
    for loan in loans:
        bid = loan.borrower_id
        if bid not in by_borrower:
            by_borrower[bid] = {
                "borrower_id": bid,
                "borrower_name": loan.borrower.full_name if loan.borrower else "Unknown",
                "total_loans": 0,
                "active_loans": 0,
                "overdue_loans": 0,
                "lent_paise": 0,
                "repaid_paise": 0,
                "outstanding_paise": 0,
            }
        rec = by_borrower[bid]
        rec["total_loans"] += 1
        rec["lent_paise"] += loan.principal_paise
        rec["repaid_paise"] += loan.repaid_paise
        rec["outstanding_paise"] += loan.outstanding_paise
        if loan.computed_status != "Fully Paid":
            rec["active_loans"] += 1
        if loan.computed_status == "Overdue":
            rec["overdue_loans"] += 1

    results = []
    for rec in by_borrower.values():
        rec["lent"] = paise_to_rupees(rec["lent_paise"])
        rec["repaid"] = paise_to_rupees(rec["repaid_paise"])
        rec["outstanding"] = paise_to_rupees(rec["outstanding_paise"])
        rec["lent_formatted"] = format_currency(rec["lent_paise"], currency)
        rec["repaid_formatted"] = format_currency(rec["repaid_paise"], currency)
        rec["outstanding_formatted"] = format_currency(
            rec["outstanding_paise"], currency
        )
        results.append(rec)

    results.sort(key=lambda r: r["outstanding_paise"], reverse=True)
    return results


def export_report_csv(
    user_id: int,
    period: str | None = None,
    start_date_str: str | None = None,
    end_date_str: str | None = None,
) -> str:
    start_date, end_date, _ = resolve_date_range(period, start_date_str, end_date_str)
    loans = _filter_loans_by_date(
        Loan.query.filter_by(user_id=user_id)
        .order_by(Loan.loan_date.desc(), Loan.id.desc())
        .all(),
        start_date,
        end_date,
    )

    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "Loan ID",
            "Borrower",
            "Description",
            "Category",
            "Payment Method",
            "Currency",
            "Principal Amount",
            "Total Repaid",
            "Outstanding Amount",
            "Loan Date",
            "Expected Repayment Date",
            "Status",
            "Confirmation Status",
            "Transaction Reference",
        ]
    )
    for loan in loans:
        writer.writerow(
            [
                loan.id,
                sanitize_csv_cell(loan.borrower.full_name if loan.borrower else ""),
                sanitize_csv_cell(loan.description),
                sanitize_csv_cell(loan.category),
                sanitize_csv_cell(loan.payment_method),
                sanitize_csv_cell(loan.currency),
                paise_to_decimal_str(loan.principal_paise),
                paise_to_decimal_str(loan.repaid_paise),
                paise_to_decimal_str(loan.outstanding_paise),
                loan.loan_date.isoformat(),
                loan.expected_repayment_date.isoformat(),
                sanitize_csv_cell(loan.computed_status),
                sanitize_csv_cell(loan.confirmation_status),
                sanitize_csv_cell(loan.transaction_reference or ""),
            ]
        )
    return output.getvalue()


def export_report_pdf(
    user_id: int,
    lender_name: str,
    period: str | None = None,
    start_date_str: str | None = None,
    end_date_str: str | None = None,
    currency: str = "INR",
) -> bytes:
    regular_font, bold_font, unicode_ok = register_pdf_fonts()
    summary = get_report_summary(
        user_id, period=period, start_date_str=start_date_str, end_date_str=end_date_str, currency=currency
    )
    borrowers = get_borrower_breakdown(
        user_id, period=period, start_date_str=start_date_str, end_date_str=end_date_str, currency=currency
    )

    def _m(val_str: str) -> str:
        return val_str if unicode_ok else val_str.replace("₹", "INR ")

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title="BorrowBack Lending Report",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "RepTitle",
        parent=styles["Heading1"],
        fontName=bold_font,
        fontSize=18,
        textColor=colors.HexColor("#635BFF"),
    )
    sub_style = ParagraphStyle(
        "RepSub",
        parent=styles["Normal"],
        fontName=regular_font,
        fontSize=9,
        textColor=colors.HexColor("#64748B"),
        spaceAfter=10,
    )
    sec_style = ParagraphStyle(
        "RepSec",
        parent=styles["Heading2"],
        fontName=bold_font,
        fontSize=11,
        textColor=colors.HexColor("#172033"),
        spaceBefore=8,
        spaceAfter=4,
    )
    disc_style = ParagraphStyle(
        "RepDisc",
        parent=styles["Normal"],
        fontName=regular_font,
        fontSize=8,
        textColor=colors.HexColor("#64748B"),
    )

    story = [
        Paragraph("BorrowBack — Lending & Repayment Report", title_style),
        Paragraph(
            f"Prepared for {lender_name} &bull; Period: {summary['period_label']} &bull; Generated: {utc_now().strftime('%d %b %Y %H:%M UTC')}",
            sub_style,
        ),
    ]

    kpi_table = Table(
        [
            ["Total Lent", "Total Received", "Outstanding Balance", "Total Loans", "Overdue Loans"],
            [
                _m(summary["total_lent_formatted"]),
                _m(summary["total_received_formatted"]),
                _m(summary["outstanding_formatted"]),
                str(summary["total_loans"]),
                str(len(summary["overdue_loans"])),
            ],
        ],
        colWidths=[54 * mm, 54 * mm, 54 * mm, 45 * mm, 45 * mm],
    )
    kpi_table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, 0), bold_font),
                ("FONTNAME", (0, 1), (-1, 1), bold_font),
                ("FONTSIZE", (0, 0), (-1, 0), 8.5),
                ("FONTSIZE", (0, 1), (-1, 1), 11),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#64748B")),
                ("TEXTCOLOR", (0, 1), (-1, 1), colors.HexColor("#172033")),
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("INNERGRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#E2E8F0")),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(kpi_table)

    story.append(Paragraph("Borrower-wise Outstanding Summary", sec_style))
    if borrowers:
        b_rows = [["Borrower", "Total Loans", "Active", "Overdue", "Total Lent", "Repaid", "Outstanding"]]
        for b in borrowers:
            b_rows.append(
                [
                    b["borrower_name"],
                    str(b["total_loans"]),
                    str(b["active_loans"]),
                    str(b["overdue_loans"]),
                    _m(b["lent_formatted"]),
                    _m(b["repaid_formatted"]),
                    _m(b["outstanding_formatted"]),
                ]
            )
        b_table = Table(
            b_rows,
            colWidths=[60 * mm, 24 * mm, 22 * mm, 22 * mm, 42 * mm, 42 * mm, 40 * mm],
        )
        b_table.setStyle(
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
                ]
            )
        )
        story.append(b_table)
    else:
        story.append(Paragraph("No lending records found in the selected period.", sub_style))

    story.append(Paragraph("Loan Ledger", sec_style))
    loans = summary["loans"]
    if loans:
        l_rows = [["Borrower", "Description", "Loan Date", "Due Date", "Principal", "Repaid", "Outstanding", "Status"]]
        for l in loans:
            l_rows.append(
                [
                    l["borrower_name"][:22],
                    l["description"][:28],
                    l["loan_date"],
                    l["expected_repayment_date"],
                    _m(l["principal_formatted"]),
                    _m(l["repaid_formatted"]),
                    _m(l["outstanding_formatted"]),
                    l["status"],
                ]
            )
        l_table = Table(
            l_rows,
            colWidths=[38 * mm, 48 * mm, 24 * mm, 24 * mm, 30 * mm, 30 * mm, 32 * mm, 26 * mm],
        )
        l_table.setStyle(
            TableStyle(
                [
                    ("FONTNAME", (0, 0), (-1, 0), bold_font),
                    ("FONTNAME", (0, 1), (-1, -1), regular_font),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#635BFF")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                    ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("INNERGRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#E2E8F0")),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(l_table)

    story.append(Spacer(1, 10))
    story.append(Paragraph(f"<b>Disclaimer:</b> {DISCLAIMER_TEXT}", disc_style))

    doc.build(story)
    return buffer.getvalue()

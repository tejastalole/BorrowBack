"""Analytics, reporting, CSV export, and PDF export routes."""

from __future__ import annotations

from flask import Blueprint, Response, jsonify, render_template, request
from flask_login import current_user, login_required

from app.services.report_service import (
    export_report_csv,
    export_report_pdf,
    get_borrower_breakdown,
    get_monthly_trends,
    get_report_summary,
)
from app.services.subscription_service import get_usage_summary, premium_required

reports_bp = Blueprint("reports", __name__)


@reports_bp.route("/reports")
@login_required
def reports_page():
    period = request.args.get("period", "all")
    start_date = request.args.get("start_date", "")
    end_date = request.args.get("end_date", "")
    usage = get_usage_summary(current_user.id)
    summary = get_report_summary(
        current_user.id,
        period=period,
        start_date_str=start_date,
        end_date_str=end_date,
        currency=current_user.preferred_currency,
    )
    monthly = get_monthly_trends(
        current_user.id, period=period, start_date_str=start_date, end_date_str=end_date
    )
    borrowers = get_borrower_breakdown(
        current_user.id,
        period=period,
        start_date_str=start_date,
        end_date_str=end_date,
        currency=current_user.preferred_currency,
    )
    return render_template(
        "reports/index.html",
        usage=usage,
        summary=summary,
        monthly=monthly,
        borrowers=borrowers,
    )


@reports_bp.route("/api/reports/summary", methods=["GET"])
@login_required
def api_reports_summary():
    period = request.args.get("period", "all")
    start_date = request.args.get("start_date", "")
    end_date = request.args.get("end_date", "")
    try:
        summary = get_report_summary(
            current_user.id,
            period=period,
            start_date_str=start_date,
            end_date_str=end_date,
            currency=current_user.preferred_currency,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(summary)


@reports_bp.route("/api/reports/monthly", methods=["GET"])
@login_required
@premium_required
def api_reports_monthly():
    period = request.args.get("period", "all")
    start_date = request.args.get("start_date", "")
    end_date = request.args.get("end_date", "")
    try:
        data = get_monthly_trends(
            current_user.id,
            period=period,
            start_date_str=start_date,
            end_date_str=end_date,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"monthly": data})


@reports_bp.route("/api/reports/borrowers", methods=["GET"])
@login_required
@premium_required
def api_reports_borrowers():
    period = request.args.get("period", "all")
    start_date = request.args.get("start_date", "")
    end_date = request.args.get("end_date", "")
    try:
        data = get_borrower_breakdown(
            current_user.id,
            period=period,
            start_date_str=start_date,
            end_date_str=end_date,
            currency=current_user.preferred_currency,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"borrowers": data})


@reports_bp.route("/api/reports/export/csv", methods=["GET"])
@login_required
@premium_required
def api_export_csv():
    period = request.args.get("period", "all")
    start_date = request.args.get("start_date", "")
    end_date = request.args.get("end_date", "")
    try:
        csv_data = export_report_csv(
            current_user.id,
            period=period,
            start_date_str=start_date,
            end_date_str=end_date,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    return Response(
        csv_data,
        mimetype="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="borrowback-report.csv"'
        },
    )


@reports_bp.route("/api/reports/export/pdf", methods=["GET"])
@login_required
@premium_required
def api_export_pdf():
    period = request.args.get("period", "all")
    start_date = request.args.get("start_date", "")
    end_date = request.args.get("end_date", "")
    try:
        pdf_bytes = export_report_pdf(
            current_user.id,
            lender_name=current_user.full_name,
            period=period,
            start_date_str=start_date,
            end_date_str=end_date,
            currency=current_user.preferred_currency,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={
            "Content-Disposition": 'attachment; filename="borrowback-report.pdf"'
        },
    )

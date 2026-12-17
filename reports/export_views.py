"""Member/property/payment exports with the same underlying report rows."""
from decimal import Decimal
from io import BytesIO
from xml.sax.saxutils import escape

from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import render
from django.views.decorators.http import require_GET
from reportlab.lib.pagesizes import legal, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer

from .export_services import get_member_lot_payment_report
from .export_config import REPORT_TITLE, MEMBER_REPORT_COLUMNS, PAYMENT_REPORT_COLUMNS
from .export_utils import (staff_report_required, parse_report_dates, period_label,
                           new_workbook, workbook_formats, report_sheet, summary_sheet,
                           pdf_table, pdf_footer, display_value)


def get_report_data(request):
    try:
        start_date, end_date = parse_report_dates(request)
    except ValueError as error:
        return None, str(error)
    report = get_member_lot_payment_report(start_date, end_date)
    report['period_label'] = period_label('Payment date', start_date, end_date)
    summary = report['summary']
    report['summary_items'] = [
        {'label': 'Total members', 'value': summary['total_members']},
        {'label': 'Active assignments', 'value': summary['active_assignments']},
        {'label': 'Payment records', 'value': summary['total_payments']},
        {'label': 'Confirmed payments (PHP)', 'value': Decimal(summary['confirmed_total'])},
        {'label': 'Voided payments (PHP)', 'value': Decimal(summary['voided_total'])},
    ]
    return report, None


def sections(report):
    return [
        ('Members and Lots', 'Member and Lot Register', MEMBER_REPORT_COLUMNS, report['member_rows']),
        ('Payment History', 'Payment History', PAYMENT_REPORT_COLUMNS, report['payment_rows']),
    ]


@staff_report_required
@require_GET
def member_lot_payment_print(request):
    report, error = get_report_data(request)
    if error:
        return HttpResponseBadRequest(error)
    return render(request, 'reports/member_lot_payment_print.html', {'report': report})


@staff_report_required
@require_GET
def member_lot_payment_excel(request):
    report, error = get_report_data(request)
    if error:
        return HttpResponseBadRequest(error)
    output, book = new_workbook()
    formats = workbook_formats(book)
    for name, title, columns, records in sections(report):
        rows = [[record.get(key) for key, _, _ in columns] for record in records]
        period = report['period_label'] if name == 'Payment History' else 'Current member/lot assignments (not date filtered)'
        report_sheet(book, formats, name, title, period,
                     [(label, width) for _, label, width in columns], rows)
    summary_sheet(book, formats, REPORT_TITLE, report['period_label'], report['summary_items'])
    book.close()
    response = HttpResponse(output.getvalue(), content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = 'attachment; filename="hoa_member_lot_payment_register.xlsx"'
    return response


@staff_report_required
@require_GET
def member_lot_payment_pdf(request):
    report, error = get_report_data(request)
    if error:
        return HttpResponseBadRequest(error)
    output = BytesIO()
    document = SimpleDocTemplate(output, pagesize=landscape(legal),
                                 leftMargin=10*mm, rightMargin=10*mm,
                                 topMargin=12*mm, bottomMargin=12*mm)
    styles = getSampleStyleSheet()
    elements = [
        Paragraph(REPORT_TITLE, styles['Title']),
        Paragraph(escape(report['period_label']), styles['Normal']),
        Paragraph('Current member/lot assignments are not date filtered. Amounts in PHP.', styles['Normal']),
        Spacer(1, 3*mm),
    ]
    for item in report['summary_items']:
        elements.append(Paragraph(f"<b>{escape(item['label'])}:</b> {escape(display_value(item['value']))}", styles['Normal']))
    for _, title, columns, records in sections(report):
        elements.append(Spacer(1, 4*mm))
        elements.append(Paragraph(title, styles['Heading2']))
        rows = [[record.get(key) for key, _, _ in columns] for record in records]
        elements.append(pdf_table([label for _, label, _ in columns],
                                  [width for _, _, width in columns],
                                  rows, document.width - 12))
    document.build(elements, onFirstPage=pdf_footer, onLaterPages=pdf_footer)
    response = HttpResponse(output.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="hoa_member_lot_payment_register.pdf"'
    return response

"""Additional report export endpoints; no business-rule changes."""
from io import BytesIO
from xml.sax.saxutils import escape

from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import render
from django.views.decorators.http import require_GET
from reportlab.lib.pagesizes import landscape, legal
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer

from .additional_export_services import get_additional_report
from .export_utils import (staff_report_required, parse_report_dates, period_label,
                           new_workbook, workbook_formats, report_sheet, summary_sheet,
                           pdf_table, pdf_footer, display_value)

REPORT_TYPES = {
    'property-register': 'Property Register',
    'assessment-register': 'Assessment Register',
    'outstanding-balances': 'Outstanding Balances',
    'collection-register': 'Collection Register',
    'financial-ledger': 'Financial Ledger',
}


def prepare_report(request, report_type):
    if report_type not in REPORT_TYPES:
        return None, 'Unknown report type.'
    try:
        start_date, end_date = parse_report_dates(request)
        if report_type == 'financial-ledger' and not (start_date and end_date):
            return None, 'Financial ledger reports require both start and end dates.'
        report = get_additional_report(report_type, start_date, end_date)
    except ValueError as error:
        return None, str(error)
    report['period_label'] = (period_label(report['date_filter_label'], start_date, end_date)
                              if report['date_filter'] else 'Current property assignments (not date filtered)')
    if report_type == 'financial-ledger':
        report['notice'] = 'Recorded ledger entries only; historical reconciliation is pending.'
    return report, None


@staff_report_required
@require_GET
def report_index(request):
    return render(request, 'reports/report_index.html', {'report_types': REPORT_TYPES})


@staff_report_required
@require_GET
def additional_report_print(request, report_type):
    report, error = prepare_report(request, report_type)
    if error:
        return HttpResponseBadRequest(error)
    return render(request, 'reports/additional_report_print.html', {'report': report})


@staff_report_required
@require_GET
def additional_report_excel(request, report_type):
    report, error = prepare_report(request, report_type)
    if error:
        return HttpResponseBadRequest(error)
    output, book = new_workbook()
    formats = workbook_formats(book)
    columns = [(col['label'], col['width']) for col in report['columns']]
    sheet = report_sheet(book, formats, 'Report', report['title'], report['period_label'],
                         columns, [row['cells'] for row in report['rows']])
    if report.get('notice'):
        sheet.merge_range(2, 0, 2, len(columns)-1, report['notice'])
    summary_sheet(book, formats, report['title'], report['period_label'], report['summary'])
    book.close()
    response = HttpResponse(output.getvalue(), content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = f'attachment; filename="hoa_{report_type}.xlsx"'
    return response


@staff_report_required
@require_GET
def additional_report_pdf(request, report_type):
    report, error = prepare_report(request, report_type)
    if error:
        return HttpResponseBadRequest(error)
    output = BytesIO()
    document = SimpleDocTemplate(output, pagesize=landscape(legal),
                                 leftMargin=10*mm, rightMargin=10*mm,
                                 topMargin=12*mm, bottomMargin=12*mm)
    styles = getSampleStyleSheet()
    elements = [
        Paragraph(escape(report['title']), styles['Title']),
        Paragraph(escape(report['period_label']), styles['Normal']),
        Paragraph('Internal HOA administrative report. Financial amounts in PHP.', styles['Normal']),
        Spacer(1, 3*mm),
    ]
    if report.get('notice'):
        elements.append(Paragraph(escape(report['notice']), styles['Normal']))
    for item in report['summary']:
        elements.append(Paragraph(f"<b>{escape(item['label'])}:</b> {escape(display_value(item['value']))}", styles['Normal']))
    elements.append(Spacer(1, 4*mm))
    elements.append(pdf_table([col['label'] for col in report['columns']],
                              [col['width'] for col in report['columns']],
                              [row['cells'] for row in report['rows']],
                              document.width - 12))
    document.build(elements, onFirstPage=pdf_footer, onLaterPages=pdf_footer)
    response = HttpResponse(output.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="hoa_{report_type}.pdf"'
    return response

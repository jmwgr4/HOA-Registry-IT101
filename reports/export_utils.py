"""Shared presentation helpers; report services retain all financial logic."""
from datetime import date, datetime, time
from decimal import Decimal
from io import BytesIO
from xml.sax.saxutils import escape

import xlsxwriter
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from accounts.permissions import has_hoa_permission
from django.utils.dateparse import parse_date
from django.views.decorators.cache import never_cache
from functools import wraps
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, Table, TableStyle


def staff_report_required(view):
    @never_cache
    @login_required(login_url='login')
    @wraps(view)
    def guarded(request, *args, **kwargs):
        if not has_hoa_permission(request.user, 'reports.view_reports'):
            raise PermissionDenied('You do not have permission to view HOA reports.')
        return view(request, *args, **kwargs)
    return guarded


def parse_report_dates(request):
    dates = []
    for key, label in [('start_date', 'start'), ('end_date', 'end')]:
        raw = request.GET.get(key, '')
        try:
            value = parse_date(raw) if raw else None
            if raw and (value is None or value.isoformat() != raw):
                raise ValueError
        except (ValueError, OverflowError):
            raise ValueError(f'Invalid {label} date. Use YYYY-MM-DD.') from None
        dates.append(value)
    if all(dates) and dates[0] > dates[1]:
        raise ValueError('Start date cannot be later than end date.')
    return dates


def period_label(label, start=None, end=None):
    return f'{label}: {start or "Beginning"} to {end or "Present"}' if start or end else f'{label}: All dates'


def display_value(value):
    if value is None:
        return ''
    if isinstance(value, Decimal):
        return f'{value:,.2f}'
    if isinstance(value, (datetime, date)):
        return value.strftime('%d %b %Y')
    return str(value)


def new_workbook():
    output = BytesIO()
    book = xlsxwriter.Workbook(output, {
        'in_memory': True,
        'strings_to_formulas': False,
        'strings_to_urls': False,
    })
    return output, book


def write_value(sheet, row, col, value, formats):
    if value is None or value == '':
        sheet.write_blank(row, col, None, formats['text'])
    elif isinstance(value, datetime):
        sheet.write_datetime(row, col, value.replace(tzinfo=None), formats['date'])
    elif isinstance(value, date):
        sheet.write_datetime(row, col, datetime.combine(value, time.min), formats['date'])
    elif isinstance(value, Decimal):
        sheet.write_number(row, col, float(value), formats['amount'])
    elif isinstance(value, bool):
        sheet.write_boolean(row, col, value)
    elif isinstance(value, (int, float)):
        sheet.write_number(row, col, value)
    else:
        # Explicit string writing protects even array-formula syntax.
        sheet.write_string(row, col, str(value), formats['text'])


def workbook_formats(book):
    return {
        'title': book.add_format({'bold': True, 'font_size': 15}),
        'header': book.add_format({'bold': True, 'bg_color': '#D9EAF7', 'border': 1, 'text_wrap': True}),
        'date': book.add_format({'num_format': 'dd-mmm-yyyy'}),
        'amount': book.add_format({'num_format': '#,##0.00;[Red]-#,##0.00;0.00'}),
        'text': book.add_format({'text_wrap': True, 'valign': 'top'}),
    }


def report_sheet(book, formats, name, title, period, columns, rows):
    sheet = book.add_worksheet(name)
    sheet.merge_range(0, 0, 0, len(columns)-1, title, formats['title'])
    sheet.merge_range(1, 0, 1, len(columns)-1, period)
    sheet.write_string(2, 0, 'Internal HOA records')
    header = 3
    sheet.set_row(header, 32)
    for col, (label, width) in enumerate(columns):
        sheet.write_string(header, col, label, formats['header'])
        sheet.set_column(col, col, width)
    for row_number, row in enumerate(rows, header + 1):
        for col, value in enumerate(row):
            write_value(sheet, row_number, col, value, formats)
        # Excel has a limited maximum row height; wrap normal long values.
        lines = max((len(str(value or '')) // max(1, int(columns[c][1] * .85)) + 1
                     for c, value in enumerate(row)), default=1)
        if lines > 1:
            sheet.set_row(row_number, min(409, 15 * lines))
    if not rows:
        sheet.write_string(header + 1, 0, 'No records found.')
    sheet.autofilter(header, 0, header + len(rows), len(columns)-1)
    sheet.freeze_panes(header+1, 0)
    return sheet


def summary_sheet(book, formats, title, period, items):
    return report_sheet(book, formats, 'Summary', title, period,
                        [('Measure', 45), ('Value', 24)],
                        [(item['label'], item['value']) for item in items])


def pdf_table(labels, weights, rows, available_width):
    styles = getSampleStyleSheet()
    body = ParagraphStyle('ReportCell', parent=styles['Normal'], fontSize=8, leading=10,
                          splitLongWords=True)
    header = ParagraphStyle('ReportHead', parent=body, fontName='Helvetica-Bold',
                            textColor=colors.white)
    data = [[Paragraph(escape(label), header) for label in labels]]
    for row in rows:
        data.append([Paragraph(escape(display_value(value)).replace('\n', '<br/>'), body)
                     for value in row])
    if not rows:
        data.append([Paragraph('No records found.', body)] + [''] * (len(labels)-1))
    table = Table(data, colWidths=[available_width * w / sum(weights) for w in weights],
                  repeatRows=1, splitInRow=1)
    commands = [
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#142d42')),
        ('GRID', (0, 0), (-1, -1), .35, colors.lightgrey),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.whitesmoke]),
        ('LEFTPADDING', (0, 0), (-1, -1), 4),
        ('RIGHTPADDING', (0, 0), (-1, -1), 4),
    ]
    if not rows:
        commands.append(('SPAN', (0, 1), (-1, 1)))
    table.setStyle(TableStyle(commands))
    return table


def pdf_footer(canvas, doc):
    canvas.saveState()
    canvas.setFont('Helvetica', 8)
    canvas.setFillColor(colors.grey)
    canvas.drawString(doc.leftMargin, 18, 'Internal HOA records')
    canvas.drawRightString(doc.pagesize[0] - doc.rightMargin, 18, f'Page {doc.page}')
    canvas.restoreState()

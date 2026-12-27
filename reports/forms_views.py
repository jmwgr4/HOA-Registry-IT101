from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from django.conf import settings
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    KeepTogether,
)

from members.models import Member
from properties.models import Property, MembershipAssignment
from assessments.models import Assessment
from payments.models import Payment

from .forms_library import (
    FORM_DEFINITIONS,
    format_record_value,
    get_completed_record_sections,
)


from .export_utils import staff_report_required


RECORD_MODELS = {
    'member': Member,
    'property': Property,
    'assignment': MembershipAssignment,
    'assessment': Assessment,
    'payment': Payment,
}


def generate_form_pdf(title, sections, subtitle=''):
    """Create a compact, branded HOA form, fitting one A4 page when practical."""
    output = BytesIO()

    document = SimpleDocTemplate(
        output,
        pagesize=A4,
        rightMargin=12 * mm,
        leftMargin=12 * mm,
        topMargin=32 * mm,
        bottomMargin=13 * mm,
        title=f'{title} - Pinamanculan Home Owners Association, Inc.',
        author='Pinamanculan Home Owners Association, Inc.',
    )

    styles = getSampleStyleSheet()
    heading_style = ParagraphStyle(
        'HOAFormTitle',
        parent=styles['Title'],
        fontName='Helvetica-Bold',
        fontSize=15,
        leading=17,
        spaceAfter=1.5 * mm,
        textColor=colors.HexColor('#254D2B'),
        alignment=0,
    )
    section_style = ParagraphStyle(
        'HOAFormSection',
        parent=styles['Heading2'],
        fontName='Helvetica-Bold',
        fontSize=9.5,
        leading=11,
        spaceBefore=1.8 * mm,
        spaceAfter=1.2 * mm,
        textColor=colors.HexColor('#254D2B'),
    )
    normal_style = ParagraphStyle(
        'HOAFormNormal',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8.1,
        leading=9.6,
        spaceAfter=0,
    )
    small_style = ParagraphStyle(
        'HOAFormSmall',
        parent=normal_style,
        fontSize=7.3,
        leading=8.5,
        textColor=colors.HexColor('#555555'),
    )

    story = [
        Paragraph(escape(title), heading_style),
        Paragraph(
            'Internal HOA record. This document is not a government-issued form or tax invoice.',
            small_style,
        ),
        Spacer(1, 1.5 * mm),
    ]

    if subtitle:
        story.extend([
            Paragraph(escape(subtitle), normal_style),
            Spacer(1, 1.5 * mm),
        ])

    label_width = document.width * 0.31
    value_width = document.width - label_width

    for section_title, fields in sections:
        story.append(Paragraph(escape(section_title), section_style))

        table_data = []
        for field in fields:
            if isinstance(field, tuple):
                label, value = field
                display_value = format_record_value(value)
                value_markup = escape(display_value).replace('\n', '<br/>')
            else:
                label = field
                value_markup = '&nbsp;' if field not in (
                    'Notes', 'Remarks', 'Home Address', 'Property Address',
                    'Verification Notes',
                ) else '&nbsp;<br/>&nbsp;'

            table_data.append([
                Paragraph(f'<b>{escape(str(label))}</b>', normal_style),
                Paragraph(value_markup, normal_style),
            ])

        if table_data:
            table = Table(
                table_data,
                colWidths=[label_width, value_width],
                repeatRows=0,
                splitInRow=1,
            )
            table.setStyle(TableStyle([
                ('GRID', (0, 0), (-1, -1), 0.35, colors.HexColor('#AEB8AE')),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('LEFTPADDING', (0, 0), (-1, -1), 4),
                ('RIGHTPADDING', (0, 0), (-1, -1), 4),
                ('TOPPADDING', (0, 0), (-1, -1), 2.4),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 2.4),
                ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#F3F5F2')),
            ]))
            story.append(table)
            story.append(Spacer(1, 1.5 * mm))

    signature_data = [
        ['Prepared by:', 'Verified by:'],
        ['Signature: __________________________', 'Signature: __________________________'],
        ['Date: _______________________________', 'Date: _______________________________'],
    ]
    signature_table = Table(
        signature_data,
        colWidths=[document.width / 2] * 2,
        rowHeights=[6 * mm, 9 * mm, 6 * mm],
    )
    signature_table.setStyle(TableStyle([
        ('GRID', (0, 0), (-1, -1), 0.35, colors.HexColor('#AEB8AE')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 5),
        ('RIGHTPADDING', (0, 0), (-1, -1), 5),
        ('FONTSIZE', (0, 0), (-1, -1), 7.5),
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#F3F5F2')),
    ]))
    story.extend([
        Spacer(1, 1.5 * mm),
        KeepTogether([signature_table]),
    ])

    def draw_page_header_footer(canvas, doc):
        canvas.saveState()

        logo_path = (
            Path(settings.BASE_DIR)
            / 'static'
            / 'image'
            / 'pinamanculan_hoa_logo.png'
        )
        logo_size = 20 * mm
        logo_x = 12 * mm
        logo_y = A4[1] - 26 * mm

        if logo_path.exists():
            canvas.drawImage(
                str(logo_path),
                logo_x,
                logo_y,
                width=logo_size,
                height=logo_size,
                preserveAspectRatio=True,
                anchor='c',
                mask='auto',
            )

        header_text = 'PINAMANCULAN HOME OWNERS ASSOCIATION, INC.'
        text_left = 36 * mm
        text_right = A4[0] - 12 * mm
        available_width = text_right - text_left
        requested_size = 12.2
        measured_width = stringWidth(header_text, 'Helvetica-Bold', requested_size)
        font_size = min(requested_size, requested_size * available_width / measured_width)
        font_size = max(9.5, font_size)

        canvas.setFillColor(colors.HexColor('#254D2B'))
        canvas.setFont('Helvetica-Bold', font_size)
        canvas.drawCentredString(
            (text_left + text_right) / 2,
            A4[1] - 15 * mm,
            header_text,
        )
        canvas.setFont('Helvetica', 8.2)
        canvas.setFillColor(colors.HexColor('#4D5E4D'))
        canvas.drawCentredString(
            (text_left + text_right) / 2,
            A4[1] - 21 * mm,
            'PINAMANCULAN SUBDIVISION  |  OFFICIAL HOA RECORD',
        )

        canvas.setStrokeColor(colors.HexColor('#A7B7A5'))
        canvas.setLineWidth(0.7)
        canvas.line(12 * mm, A4[1] - 29 * mm, A4[0] - 12 * mm, A4[1] - 29 * mm)

        canvas.setFont('Helvetica', 7.2)
        canvas.setFillColor(colors.grey)
        canvas.drawString(
            12 * mm,
            7.5 * mm,
            'Pinamanculan Home Owners Association, Inc.  |  Internal HOA Record',
        )
        canvas.drawRightString(
            A4[0] - 12 * mm,
            7.5 * mm,
            f'Page {doc.page}',
        )
        canvas.restoreState()

    document.build(
        story,
        onFirstPage=draw_page_header_footer,
        onLaterPages=draw_page_header_footer,
    )

    output.seek(0)
    return output.read()


# ==========================================
# FORMS LIBRARY PAGE
# ==========================================

@staff_report_required
@require_GET
def forms_library(request):

    forms = []

    for slug, definition in FORM_DEFINITIONS.items():

        forms.append({
            'slug': slug,
            **definition,
        })

    return render(
        request,
        'reports/forms_library.html',
        {'forms': forms}
    )


# ==========================================
# DOWNLOAD BLANK FORM
# ==========================================

@staff_report_required
@require_GET
def blank_form_pdf(request, form_type):

    definition = FORM_DEFINITIONS.get(form_type)

    if not definition:
        return HttpResponseBadRequest('Unknown form type.')

    pdf_content = generate_form_pdf(
        definition['title'],
        definition['sections'],
        definition['description']
    )

    response = HttpResponse(
        pdf_content,
        content_type='application/pdf'
    )

    response['Content-Disposition'] = (
        f'attachment; filename="{form_type}_blank.pdf"'
    )

    return response


# ==========================================
# DOWNLOAD COMPLETED RECORD
# ==========================================

@staff_report_required
@require_GET
def completed_form_pdf(request, form_type):

    definition = FORM_DEFINITIONS.get(form_type)

    if not definition:
        return HttpResponseBadRequest('Unknown form type.')

    model_key = definition['model_key']

    model = RECORD_MODELS.get(model_key)

    if model is None:
        return HttpResponseBadRequest('Unsupported record type.')

    record_id = request.GET.get('record_id', '').strip()

    if (not record_id.isascii() or not record_id.isdigit() or len(record_id) > 19
            or not 0 < int(record_id) <= 9223372036854775807):
        return HttpResponseBadRequest(
            'Please provide a valid record ID.'
        )

    queryset = model.objects.all()

    if model_key == 'assignment':
        queryset = queryset.select_related(
            'member',
            'property'
        )

    elif model_key == 'assessment':
        queryset = queryset.select_related(
            'property',
            'category',
            'created_by',
            'verified_by'
        ).prefetch_related('property__member_assignments__member')

    elif model_key == 'payment':
        queryset = queryset.select_related(
            'payer',
            'property',
            'received_by',
            'voided_by',
            'paid_by_occupant',
        )

    record = get_object_or_404(
        queryset,
        pk=int(record_id)
    )

    sections = get_completed_record_sections(
        model_key,
        record
    )

    pdf_content = generate_form_pdf(
        f"{definition['title']} - Completed Record",
        sections,
        f"Record ID: {record.pk}"
    )

    response = HttpResponse(
        pdf_content,
        content_type='application/pdf'
    )

    response['Content-Disposition'] = (
        f'attachment; filename="{form_type}_{record.pk}.pdf"'
    )

    return response
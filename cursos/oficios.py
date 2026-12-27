from docx import Document
from docx.shared import Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.contrib.admin.views.decorators import staff_member_required
from cursos.models import EstudiantePerfil, ConfiguracionAcademica
from cursos.views_excel import _calcular_6_insumos_curso, _normalizar_texto

@staff_member_required(login_url="/admin/login/")
def generar_oficio_word(request, estudiante_id):
    estudiante = get_object_or_404(EstudiantePerfil, id=estudiante_id)
    curso = estudiante.curso
    config = ConfiguracionAcademica.obtener()
    
    insumos_dict = _calcular_6_insumos_curso(curso)
    insumos_est = insumos_dict.get(_normalizar_texto(estudiante.nombre_completo), [0,0,0,0,0,0])
    
    doc = Document()
    style = doc.styles['Normal']
    style.font.name = 'Calibri'
    style.font.size = Pt(11)

    header = doc.add_paragraph()
    header.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = header.add_run("UNIDAD EDUCATIVA DR. ENRIQUE NOBOA ARIZAGA\n")
    run.bold = True; run.font.size = Pt(14)
    run = header.add_run("INFORME ACADÉMICO DE INSUMOS - BGU\n")
    run.bold = True; run.font.size = Pt(12)
    run = header.add_run(f"Año Lectivo: {getattr(config, 'anio_lectivo', '')}")
    run.font.size = Pt(10)

    doc.add_paragraph()
    doc.add_paragraph(f"Estudiante: {estudiante.nombre_completo}", style='List Bullet')
    doc.add_paragraph(f"Curso: {getattr(curso, 'nombre', '')} - Paralelo: {getattr(curso, 'paralelo', '')}", style='List Bullet')
    doc.add_paragraph(f"Docente: Msc. Edwin Lliguipuma", style='List Bullet')
    doc.add_paragraph()

    tabla = doc.add_table(rows=1, cols=2)
    tabla.style = 'Light Grid Accent 1'
    hdr_cells = tabla.rows[0].cells
    hdr_cells[0].text = 'Insumo Académico'
    hdr_cells[1].text = 'Calificación (0-10)'
    for cell in hdr_cells:
        for paragraph in cell.paragraphs:
            for run in paragraph.runs: run.bold = True

    nombres_insumos = ["Tareas de Materia", "Deberes", "Talleres", "Asistencia y Puntualidad", "Lecciones / Pizarra", "Evaluaciones Online"]
    for nombre, valor in zip(nombres_insumos, insumos_est):
        row_cells = tabla.add_row().cells
        row_cells[0].text = nombre
        row_cells[1].text = f"{float(valor or 0):.2f}"

    doc.add_paragraph()
    doc.add_paragraph("Observaciones del Docente:", style='Heading 3')
    doc.add_paragraph("_________________________________________________________________________________")
    doc.add_paragraph("_________________________________________________________________________________")

    doc.add_paragraph(); doc.add_paragraph()
    firmas = doc.add_table(rows=1, cols=2)
    firmas.rows[0].cells[0].text = "\n\n_________________________\nMsc. Edwin Lliguipuma\nDOCENTE"
    firmas.rows[0].cells[1].text = "\n\n_________________________\nRepresentante Legal"

    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document')
    import re as _re, unicodedata as _ud
    _raw_ap = getattr(estudiante, 'apellidos', '') or getattr(estudiante, 'nombre_completo', '') or f'Est_{estudiante.id}'
    _raw_cu = getattr(curso, 'nombre', '') or 'curso'
    _slug = lambda s: _re.sub(r'[^A-Za-z0-9_-]+', '_', _ud.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode('ascii')).strip('_') or 'doc'
    response['Content-Disposition'] = f'attachment; filename="Oficio_{_slug(_raw_ap)}_{_slug(_raw_cu)}.docx"'
    doc.save(response)
    return response

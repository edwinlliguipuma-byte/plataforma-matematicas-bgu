import io
import unicodedata
import openpyxl
from openpyxl.workbook.protection import WorkbookProtection
from openpyxl.worksheet.protection import SheetProtection
from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import redirect
from .models import (
    CursoBGU,
    EstudiantePerfil,
    EntregaTarea,
    ResultadoEvaluacion,
    RegistroAsistencia,
    RegistroPizarra,
)

def _normalizar_texto(texto):
    txt = (texto or "").strip().upper()
    txt = "".join(
        c for c in unicodedata.normalize("NFD", txt) if unicodedata.category(c) != "Mn"
    )
    return " ".join(txt.split())

def _clave_alfabetica(est):
    return _normalizar_texto(est.nombre_completo)

def _calcular_6_insumos_curso(curso):
    """
    Calcula los 6 insumos oficiales del Panel Docente (sin EIS):
    [materia, deberes, talleres, asistencia_puntualidad, lecc_pizarra, eval_online]
    Aplica para todos los trimestres (I, II y III) del curso.
    """
    estudiantes = sorted(
        EstudiantePerfil.objects.filter(curso=curso, retirado=False),
        key=_clave_alfabetica,
    )
    est_ids = [e.id for e in estudiantes]

    # 1. Tareas (MATERIA, DEBER, TALLER)
    notas_tareas = {eid: {"MATERIA": [], "DEBER": [], "TALLER": []} for eid in est_ids}
    entregas = EntregaTarea.objects.select_related("tarea").filter(estudiante_id__in=est_ids)
    for ent in entregas:
        tipo = (ent.tarea.tipo_tarea or "").strip().upper()
        if tipo in notas_tareas.get(ent.estudiante_id, {}) and ent.nota_calculada is not None:
            notas_tareas[ent.estudiante_id][tipo].append(float(ent.nota_calculada))

    # 2. Asistencia y Puntualidad ponderada
    PESOS_ASISTENCIA = {
        "P": 1.0,
        "J": 0.9,
        "A": 0.7,
        "F": 0.0,
        "FG": 0.0,
        "FUGA": 0.0,
    }
    conteo_asist = {eid: [0.0, 0] for eid in est_ids}
    for reg in RegistroAsistencia.objects.filter(estudiante_id__in=est_ids):
        est_estado = (reg.estado or "").strip().upper()
        if est_estado in PESOS_ASISTENCIA:
            conteo_asist[reg.estudiante_id][1] += 1
            conteo_asist[reg.estudiante_id][0] += PESOS_ASISTENCIA[est_estado]

    # 3. Lección / Pizarra
    notas_pizarra = {eid: [] for eid in est_ids}
    for reg in RegistroPizarra.objects.filter(estudiante_id__in=est_ids):
        if reg.nota_cuanti is not None:
            notas_pizarra[reg.estudiante_id].append(float(reg.nota_cuanti))

    # 4. Evaluación Online (todas las evaluaciones no-EIS)
    filtro_eis = (
        Q(evaluacion__titulo__startswith="[EIS]")
        | Q(evaluacion__titulo__startswith="[Módulo IA]")
        | Q(evaluacion__titulo__startswith="[Modulo IA]")
        | Q(evaluacion__titulo__icontains="(EIS)")
    )
    notas_eval = {eid: [] for eid in est_ids}
    for reg in (
        ResultadoEvaluacion.objects.filter(estudiante_id__in=est_ids)
        .exclude(filtro_eis)
        .exclude(evaluacion__titulo__startswith="[Nota Manual")
    ):
        if reg.nota_obtenida is not None:
            notas_eval[reg.estudiante_id].append(float(reg.nota_obtenida))

    def _prom(lista):
        return round(sum(lista) / len(lista), 2) if lista else 0.0

    resultado = {}
    for est in estudiantes:
        eid = est.id
        mat = _prom(notas_tareas[eid]["MATERIA"])
        deb = _prom(notas_tareas[eid]["DEBER"])
        tal = _prom(notas_tareas[eid]["TALLER"])

        pts_a, tot_a = conteo_asist[eid]
        act = round((pts_a / tot_a) * 10.0, 2) if tot_a > 0 else 0.0  # Asistencia y Puntualidad

        piz = _prom(notas_pizarra[eid])
        evl = _prom(notas_eval[eid])

        # 6 Insumos: [Materia, Deberes, Talleres, Asist/Punt, Pizarra, Eval Online]
        resultado[_normalizar_texto(est.nombre_completo)] = [
            mat, deb, tal, act, piz, evl
        ]

    return resultado

def _detectar_curso_desde_hoja(ws):
    nombres_excel = set()
    for r in range(10, 50):
        val = ws.cell(row=r, column=2).value
        if val:
            nombres_excel.add(_normalizar_texto(str(val)))
    if not nombres_excel:
        return None
    
    mejor_curso = None
    mejor_coincidencias = 0
    for curso in CursoBGU.objects.all():
        estudiantes = EstudiantePerfil.objects.filter(curso=curso, retirado=False)
        coincidencias = sum(
            1 for e in estudiantes if _normalizar_texto(e.nombre_completo) in nombres_excel
        )
        if coincidencias > mejor_coincidencias:
            mejor_coincidencias = coincidencias
            mejor_curso = curso
    return mejor_curso if mejor_coincidencias >= 3 else None

@staff_member_required(login_url="/admin/login/")
def exportar_plantilla_xlsm(request):
    if request.method != "POST":
        return redirect("panel_docente")
    
    archivo = request.FILES.get("archivo_xlsm")
    if not archivo:
        return redirect("panel_docente")
    
    hoja_objetivo = (request.POST.get("trimestre") or "3er. Trim.").strip()
    curso_id = (request.POST.get("curso_id") or "").strip()
    omitir_sin_notas = request.POST.get("omitir_sin_notas") == "1"
    nombre_original = archivo.name or "Calificaciones_Actualizadas.xlsm"
    es_xlsm = nombre_original.lower().endswith(".xlsm")
    
    wb = openpyxl.load_workbook(archivo, keep_vba=es_xlsm)
    wb.security = WorkbookProtection()
    for hoja in wb.worksheets:
        hoja.protection = SheetProtection(sheet=False)
        
    if hoja_objetivo in wb.sheetnames:
        ws = wb[hoja_objetivo]
    elif "3er. Trim." in wb.sheetnames:
        ws = wb["3er. Trim."]
    else:
        ws = wb.active
        
    curso = None
    if curso_id.isdigit():
        curso = CursoBGU.objects.filter(id=int(curso_id)).first()
    if not curso:
        curso = _detectar_curso_desde_hoja(ws)
        
    if curso:
        mapa_notas = _calcular_6_insumos_curso(curso)
        for fila in range(10, 50):
            celda_nombre = ws.cell(row=fila, column=2).value
            if not celda_nombre:
                continue
            
            clave = _normalizar_texto(str(celda_nombre))
            insumos = mapa_notas.get(clave)
            if not insumos:
                continue
                
            def _escribir_solo_insumo(celda, val):
                actual = celda.value
                if isinstance(actual, str) and actual.strip().startswith("="):
                    return
                celda.value = val
                
            es_t3_hoja = ("3" in hoja_objetivo) or ("3" in str(getattr(ws, "title", "")))
            
            if es_t3_hoja:
                from cursos.tercer_trimestre import obtener_notas_manuales_t3 as _get_man_t3
                from cursos.models import EstudiantePerfil as _EstPerfXlsm
                
                _ests_curso = list(_EstPerfXlsm.objects.filter(curso=curso, retirado=False))
                _man_por_nombre = {}
                _mapa_id_man = _get_man_t3([e.id for e in _ests_curso])
                
                for _e in _ests_curso:
                    _nom_k = _normalizar_texto(getattr(_e, "apellidos_nombres", "") or getattr(_e, "nombre_completo", ""))
                    if _nom_k:
                        _man_por_nombre[_nom_k] = _mapa_id_man.get(str(_e.id), {})
                        
                _man_est = _man_por_nombre.get(clave, {})
                
                # Orden de los 6 insumos
                _orden_6 = ("MATERIA", "DEBER", "TALLER", "ASISTENCIA", "LECCION", "EVAL")
                insumos_final = list(insumos)
                
                for _i6, _k6 in enumerate(_orden_6):
                    if _k6 == "EVAL" and _k6 in _man_est and _i6 < len(insumos_final):
                        insumos_final[_i6] = max(float(insumos_final[_i6] or 0.0), float(_man_est[_k6] or 0.0))
                    elif _k6 in _man_est and _i6 < len(insumos_final):
                        insumos_final[_i6] = _man_est[_k6]
                        
                proy_v = _man_est.get("PROYECTO", 0.0)
                exam_v = _man_est.get("EXAMEN", 0.0)
                
                if omitir_sin_notas and all(v == 0.0 for v in insumos_final) and proy_v == 0.0 and exam_v == 0.0:
                    continue
                    
                # Escribir los 6 insumos directamente (columnas 6 a 11)
                for idx_col, valor in enumerate(insumos_final, start=6):
                    _escribir_solo_insumo(ws.cell(row=fila, column=idx_col), valor)
                    
                if "PROYECTO" in _man_est:
                    _escribir_solo_insumo(ws.cell(row=fila, column=17), proy_v)
                if "EXAMEN" in _man_est:
                    _escribir_solo_insumo(ws.cell(row=fila, column=22), exam_v)
            else:
                if omitir_sin_notas and all(v == 0.0 for v in insumos):
                    continue
                # Escribir los 6 insumos directamente (columnas 6 a 11)
                for idx_col, valor in enumerate(insumos, start=6):
                    _escribir_solo_insumo(ws.cell(row=fila, column=idx_col), valor)

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    
    content_type = (
        "application/vnd.ms-excel.sheet.macroEnabled.12"
        if es_xlsm
        else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    response = HttpResponse(buffer.getvalue(), content_type=content_type)
    response["Content-Disposition"] = f'attachment; filename="{nombre_original}"'
    return response
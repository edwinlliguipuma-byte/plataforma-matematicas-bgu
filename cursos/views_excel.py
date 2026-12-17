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


def _calcular_7_insumos_curso(curso):
    """
    Calcula exactamente los 7 insumos oficiales del Panel Docente:
    [materia, deberes, talleres, act_clase, lecc_pizarra, eis, eval_online]
    """
    estudiantes = sorted(
        EstudiantePerfil.objects.filter(curso=curso, retirado=False),
        key=_clave_alfabetica,
    )
    est_ids = [e.id for e in estudiantes]

    # 1. Tareas (MATERIA, DEBER, TALLER)
    notas_tareas = {eid: {"MATERIA": [], "DEBER": [], "TALLER": []} for eid in est_ids}
    entregas = EntregaTarea.objects.select_related("tarea").filter(estudiante_id__in=est_ids)
    entregadas_t_ve = set()
    for ent in entregas:
        tipo = (ent.tarea.tipo_tarea or "").strip().upper()
        if tipo in notas_tareas.get(ent.estudiante_id, {}) and ent.nota_calculada is not None:
            notas_tareas[ent.estudiante_id][tipo].append(float(ent.nota_calculada))
            entregadas_t_ve.add((ent.estudiante_id, ent.tarea_id))
    # Plazo vencido sin entrega -> 2.00 automatico (MATERIA, DEBER, TALLER)
    try:
        from cursos.views import _estado_acceso_portal as _eap_ve
        try:
            from cursos.desglose_insumos import _es_exclusivo_cabrera_nee2_txt as _nee_ve
        except Exception:
            _nee_ve = lambda _s: False
        _Tarea_ve = EntregaTarea._meta.get_field("tarea").related_model
        for _t_ve in _Tarea_ve.objects.filter(curso=curso):
            _tit_ve = str(getattr(_t_ve, "titulo", "") or "").strip()
            if not _tit_ve or _nee_ve(_tit_ve):
                continue
            _tipo_ve = (getattr(_t_ve, "tipo_tarea", "") or "").strip().upper()
            if _tipo_ve in ("MATERIA", "DEBER", "TALLER"):
                if _eap_ve(_t_ve).get("modo") in ("locked_expired", "open_rehab7"):
                    for _eid_ve in est_ids:
                        if (_eid_ve, _t_ve.id) not in entregadas_t_ve:
                            notas_tareas[_eid_ve][_tipo_ve].append(2.0)
    except Exception:
        pass

    # 2. Asistencia ponderada -> Actuación en clase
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

    # 4. EIS (Módulo trimestral único)
    filtro_eis = (
        Q(evaluacion__titulo__startswith="[EIS]")
        | Q(evaluacion__titulo__startswith="[Módulo IA]")
        | Q(evaluacion__titulo__startswith="[Modulo IA]")
        | Q(evaluacion__titulo__icontains="(EIS)")
    )
    eis_map = {}
    for reg in (
        ResultadoEvaluacion.objects.filter(estudiante_id__in=est_ids)
        .filter(filtro_eis)
        .order_by("fecha_registro", "id")
    ):
        if reg.nota_obtenida is not None:
            eis_map[reg.estudiante_id] = float(reg.nota_obtenida)

    # 5. Evaluación Online (todas las demás evaluaciones)
    notas_eval = {eid: [] for eid in est_ids}
    for reg in (
        ResultadoEvaluacion.objects.filter(estudiante_id__in=est_ids)
        .exclude(filtro_eis)
    ):
        if reg.nota_obtenida is not None:
            notas_eval[reg.estudiante_id].append(float(reg.nota_obtenida))
    # Plazo vencido sin entrega -> 2.00 automatico (EIS y Evaluacion Online)
    try:
        from cursos.views import _estado_acceso_portal as _eap_m_ve
        from cursos.models import ModuloInteractivo as _Mod_ve
        _res_pairs_ve = set(
            ResultadoEvaluacion.objects.filter(estudiante_id__in=est_ids)
            .exclude(nota_obtenida__isnull=True)
            .values_list("estudiante_id", "evaluacion_id")
        )
        for _m_ve in _Mod_ve.objects.filter(curso=curso).select_related("evaluacion_vinculada"):
            if getattr(_m_ve, "solo_supletorio", False):
                continue
            _tit_m_ve = (getattr(_m_ve, "titulo", "") or "").strip()
            if _tit_m_ve.upper().startswith("[NOTA MANUAL"):
                continue
            _ev_v_ve = getattr(_m_ve, "evaluacion_vinculada", None)
            if not _ev_v_ve:
                continue
            if _eap_m_ve(_m_ve, _ev_v_ve).get("modo") not in ("locked_expired", "open_rehab7"):
                continue
            _et_up_ve = (getattr(_ev_v_ve, "titulo", "") or "").strip().upper()
            _es_eis_ve = (
                _et_up_ve.startswith("[EIS]")
                or _et_up_ve.startswith("[M\u00d3DULO IA]")
                or _et_up_ve.startswith("[MODULO IA]")
                or "(EIS)" in _et_up_ve
            )
            for _eid_ve in est_ids:
                if (_eid_ve, _ev_v_ve.id) not in _res_pairs_ve:
                    if _es_eis_ve:
                        if _eid_ve not in eis_map:
                            eis_map[_eid_ve] = 2.0
                    else:
                        notas_eval[_eid_ve].append(2.0)
    except Exception:
        pass

    def _prom(lista):
        return round(sum(lista) / len(lista), 2) if lista else 0.0

    resultado = {}
    for est in estudiantes:
        eid = est.id
        mat = _prom(notas_tareas[eid]["MATERIA"])
        deb = _prom(notas_tareas[eid]["DEBER"])
        tal = _prom(notas_tareas[eid]["TALLER"])

        pts_a, tot_a = conteo_asist[eid]
        act = round((pts_a / tot_a) * 10.0, 2) if tot_a > 0 else 0.0

        piz = _prom(notas_pizarra[eid])
        eis = round(eis_map.get(eid, 0.0), 2)
        evl = _prom(notas_eval[eid])

        resultado[_normalizar_texto(est.nombre_completo)] = [
            mat,
            deb,
            tal,
            act,
            piz,
            eis,
            evl,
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

    # Desproteger la estructura del libro y TODAS las hojas automáticamente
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
        mapa_notas = _calcular_7_insumos_curso(curso)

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
                _orden_7 = ("MATERIA", "DEBER", "TALLER", "ACTUACION", "LECCION", "EIS", "EVAL")
                insumos_final = list(insumos)
                for _i7, _k7 in enumerate(_orden_7):
                    if _k7 in _man_est and _i7 < len(insumos_final):
                        insumos_final[_i7] = _man_est[_k7]
                proy_v = _man_est.get("PROYECTO", 0.0)
                exam_v = _man_est.get("EXAMEN", 0.0)
                if omitir_sin_notas and all(v == 0.0 for v in insumos_final) and proy_v == 0.0 and exam_v == 0.0:
                    continue
                for idx_col, valor in enumerate(insumos_final, start=6):
                    _escribir_solo_insumo(ws.cell(row=fila, column=idx_col), valor)
                if "PROYECTO" in _man_est:
                    _escribir_solo_insumo(ws.cell(row=fila, column=17), proy_v)
                if "EXAMEN" in _man_est:
                    _escribir_solo_insumo(ws.cell(row=fila, column=22), exam_v)
            else:
                if omitir_sin_notas and all(v == 0.0 for v in insumos):
                    continue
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

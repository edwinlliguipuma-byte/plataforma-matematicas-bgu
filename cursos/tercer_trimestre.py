import json

INSUMOS_7 = ("MATERIA", "DEBER", "TALLER", "ACTUACION", "LECCION", "EIS", "EVAL")
TODOS_INSUMOS_T3 = ("MATERIA", "DEBER", "TALLER", "ACTUACION", "LECCION", "EIS", "EVAL", "PROYECTO", "EXAMEN")

ALIASES_TIPO = {
    "MATERIA": "MATERIA",
    "MAT": "MATERIA",
    "DEBER": "DEBER",
    "DEBERES": "DEBER",
    "DEB": "DEBER",
    "TALLER": "TALLER",
    "TALLERES": "TALLER",
    "TAL": "TALLER",
    "ACTUACION": "ACTUACION",
    "ACT": "ACTUACION",
    "LECCION": "LECCION",
    "PIZARRA": "LECCION",
    "LECC": "LECCION",
    "EIS": "EIS",
    "EVAL": "EVAL",
    "EVALUACION": "EVAL",
    "PROYECTO": "PROYECTO",
    "PROY": "PROYECTO",
    "EXAMEN": "EXAMEN",
    "EXAM": "EXAMEN",
}

def normalizar_tipo_insumo(tipo):
    t = str(tipo or "").strip().upper()
    return ALIASES_TIPO.get(t, t)

def equivalencia_cualitativa_ecuador(nota):
    n = round(float(nota or 0.0), 2)
    if n >= 9.00:
        return "DAR"
    if n >= 7.00:
        return "AAR"
    if n > 4.00:
        return "PAAR"
    return "NAAR"

def calcular_trimestre_3(mat, deb, tal, act, lecc, eis, evl, proy=0.0, exam=0.0):
    vals_7 = [float(x or 0.0) for x in (mat, deb, tal, act, lecc, eis, evl)]
    prom_7 = round(sum(vals_7) / 7.0, 2)
    aporte_70 = round(prom_7 * 0.70, 2)
    aporte_proy = round(float(proy or 0.0) * 0.15, 2)
    aporte_exam = round(float(exam or 0.0) * 0.15, 2)
    total_100 = round(aporte_70 + aporte_proy + aporte_exam, 2)
    return {
        "prom_form_100": prom_7,
        "aporte_70": aporte_70,
        "aporte_proy_15": aporte_proy,
        "aporte_exam_15": aporte_exam,
        "prom_trim_100": total_100,
        "equiv_cuali": equivalencia_cualitativa_ecuador(total_100),
    }

def obtener_notas_manuales_t3(est_ids):
    from cursos.models import ResultadoEvaluacion
    mapa = {str(int(eid)): {} for eid in est_ids}
    if not mapa:
        return mapa
    qs = (
        ResultadoEvaluacion.objects
        .filter(estudiante_id__in=[int(k) for k in mapa.keys()], evaluacion__titulo__startswith="[Nota Manual T3] ")
        .select_related("evaluacion")
    )
    for r in qs:
        tipo_raw = r.evaluacion.titulo.replace("[Nota Manual T3] ", "", 1).strip()
        tipo = normalizar_tipo_insumo(tipo_raw)
        mapa[str(r.estudiante_id)][tipo] = round(float(r.nota_obtenida or 0.0), 2)
    return mapa

def guardar_nota_manual_t3_desde_request(request):
    from django.http import JsonResponse
    from cursos.models import EstudiantePerfil, Evaluacion, ResultadoEvaluacion
    try:
        data = json.loads(request.body or "{}")
    except Exception:
        return None
    est_id = data.get("estudiante_id")
    tipo = normalizar_tipo_insumo(data.get("tipo"))
    if not est_id or tipo not in TODOS_INSUMOS_T3:
        return None
    try:
        nota = float(str(data.get("nota", 0)).replace(",", "."))
    except Exception:
        nota = 0.0
    nota = max(0.0, min(10.0, round(nota, 2)))

    est = EstudiantePerfil.objects.select_related("curso").filter(id=est_id).first()
    if not est or not est.curso:
        return JsonResponse({"ok": False, "error": "Estudiante no encontrado"}, status=404)

    titulo_ev = f"[Nota Manual T3] {tipo}"
    ev_obj, _ = Evaluacion.objects.get_or_create(
        curso=est.curso,
        titulo=titulo_ev,
        defaults={
            "descripcion": f"Registro manual Tercer Trimestre ({tipo}) - habilitado para ingreso sin internet.",
            "enlace_externo": "",
        },
    )
    ResultadoEvaluacion.objects.update_or_create(
        evaluacion=ev_obj,
        estudiante=est,
        defaults={
            "nota_obtenida": nota,
            "nota_original": nota,
        },
    )
    return {
        "est_id": est.id,
        "tipo": tipo,
        "nota": nota,
        "es_nuevo_insumo": tipo not in ("EIS", "EVAL"),
    }

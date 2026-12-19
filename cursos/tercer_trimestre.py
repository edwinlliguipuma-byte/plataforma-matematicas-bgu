import json

INSUMOS_7 = ("MATERIA", "DEBER", "TALLER", "ACTUACION", "LECCION", "EIS", "EVAL")
TODOS_INSUMOS_T3 = ("MATERIA", "DEBER", "TALLER", "ACTUACION", "LECCION", "EVAL", "PROYECTO", "EXAMEN")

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

def calcular_trimestre_3(mat, deb, tal, act, lecc, eis=0.0, evl=0.0, proy=0.0, exam=0.0):
    vals_6 = [float(x or 0.0) for x in (mat, deb, tal, act, lecc, evl)]
    prom_7 = round(sum(vals_6) / 6.0, 2)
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
    ev_obj = Evaluacion.objects.filter(curso=est.curso, titulo=titulo_ev).order_by("id").first()
    if not ev_obj:
        ev_obj = Evaluacion.objects.create(
            curso=est.curso,
            titulo=titulo_ev,
            trimestre="III",
            descripcion=f"Registro manual Tercer Trimestre ({tipo}) - habilitado para ingreso sin internet.",
            enlace_externo="",
        )
    elif getattr(ev_obj, "trimestre", None) != "III":
        ev_obj.trimestre = "III"
        ev_obj.save(update_fields=["trimestre"])
    ResultadoEvaluacion.objects.update_or_create(
        evaluacion=ev_obj,
        estudiante=est,
        defaults={
            "nota_obtenida": nota,
            "nota_original": nota,
        },
    )
    try:
        from cursos.promedios_trimestrales import _sincronizar_t3_desde_plataforma
        _sincronizar_t3_desde_plataforma(est.curso)
    except Exception as _exc:
        print(f"[SYNC T3 ERROR] {est.curso_id}: {_exc}")
    return {
        "est_id": est.id,
        "tipo": tipo,
        "nota": nota,
        "es_nuevo_insumo": tipo != "EVAL",
    }


# === FILTRO ACTUALIZADO DE ESQUELA (EVAL ONLINE PLAZO/<7 + ACT-PIZARRA <7, SIN CABRERA NEE2 NI INSUMOS SIN SUBIR) ===
def _norm_esquela_txt(txt):
    import unicodedata as _ud
    s = str(txt or "").strip().upper()
    return "".join(c for c in _ud.normalize("NFD", s) if _ud.category(c) != "Mn")


def _es_exclusivo_cabrera_nee2(texto, estudiante=None):
    t = _norm_esquela_txt(texto)
    if any(k in t for k in ("CABRERA", "NEE2", "NEE 2", "NEE-2", "ADAPTACION", "DOUGLAS")):
        return True
    if estudiante is not None:
        nom_est = _norm_esquela_txt(
            getattr(estudiante, "apellidos_nombres", "")
            or getattr(estudiante, "nombre_completo", "")
            or f"{getattr(estudiante, 'apellidos', '')} {getattr(estudiante, 'nombres', '')}"
        )
        nee_info = _norm_esquela_txt(
            getattr(estudiante, "nee", "")
            or getattr(estudiante, "tipo_nee", "")
            or getattr(estudiante, "necesidad_educativa", "")
            or getattr(estudiante, "observacion", "")
        )
        if "CABRERA" in nom_est and ("NEE" in nee_info or "NEE" in t):
            return True
    return False


def _fecha_plazo_ya_vencio(fecha_obj, ahora=None):
    if fecha_obj is None:
        return True
    import datetime as _dt
    try:
        if isinstance(fecha_obj, _dt.date) and not isinstance(fecha_obj, _dt.datetime):
            fecha_obj = _dt.datetime.combine(fecha_obj, _dt.time.max)
        if getattr(fecha_obj, "tzinfo", None) is not None:
            if ahora is None:
                ahora = _dt.datetime.now(_dt.timezone.utc)
            elif getattr(ahora, "tzinfo", None) is None:
                ahora = ahora.replace(tzinfo=fecha_obj.tzinfo)
        else:
            if ahora is None:
                ahora = _dt.datetime.now()
            elif getattr(ahora, "tzinfo", None) is not None:
                ahora = ahora.replace(tzinfo=None)
        return fecha_obj <= ahora
    except Exception:
        return True


def filtrar_items_esquela_actualizada(items, estudiante=None, ahora=None):
    import re as _re_esq
    if not items:
        return []
    resultado = []
    for it in items:
        if isinstance(it, dict):
            tipo = str(it.get("tipo") or it.get("categoria") or "")
            titulo = str(it.get("actividad") or it.get("tema") or it.get("titulo") or it.get("nombre") or "")
            novedad = str(it.get("novedad") or it.get("estado") or it.get("detalle") or "")
            nota = it.get("nota", it.get("calificacion", it.get("puntaje", None)))
            fecha_lim = (
                it.get("fecha_limite")
                or it.get("fecha_fin")
                or it.get("fecha_cierre")
                or it.get("plazo")
            )
            plazo_vencido = it.get("plazo_vencido", None)
        else:
            tipo = str(getattr(it, "tipo", "") or getattr(it, "categoria", "") or "")
            titulo = str(getattr(it, "actividad", "") or getattr(it, "tema", "") or getattr(it, "titulo", "") or getattr(it, "nombre", "") or "")
            novedad = str(getattr(it, "novedad", "") or getattr(it, "estado", "") or getattr(it, "detalle", "") or "")
            nota = getattr(it, "nota", getattr(it, "calificacion", getattr(it, "puntaje", None)))
            fecha_lim = (
                getattr(it, "fecha_limite", None)
                or getattr(it, "fecha_fin", None)
                or getattr(it, "fecha_cierre", None)
                or getattr(it, "plazo", None)
            )
            plazo_vencido = getattr(it, "plazo_vencido", None)

        combinado = f"{tipo} {titulo} {novedad}"
        norm_comb = _norm_esquela_txt(combinado)
        norm_tit = _norm_esquela_txt(titulo)
        norm_nov = _norm_esquela_txt(novedad)

        if _es_exclusivo_cabrera_nee2(combinado, estudiante=estudiante):
            continue

        if "NOTA MANUAL T3" in norm_comb:
            continue
        if any(ins in norm_tit for ins in ("MATERIA", "DEBER", "TALLER", "EIS", "PROYECTO", "EXAMEN")):
            continue

        nota_num = None
        if nota is not None and str(nota).strip() != "":
            try:
                nota_num = float(str(nota).replace(",", "."))
            except Exception:
                nota_num = None
        if nota_num is None:
            m_n = _re_esq.search(r"\((\d+(?:[.,]\d+)?)\s*/\s*10\)", novedad)
            if m_n:
                try:
                    nota_num = float(m_n.group(1).replace(",", "."))
                except Exception:
                    nota_num = None

        es_act_pizarra = any(k in norm_comb for k in ("ACTUACION", "PIZARRA", "ACT-PIZARRA", "ACT PIZARRA"))
        if es_act_pizarra:
            if nota_num is not None and 0.0 < nota_num < 7.0:
                resultado.append(it)
            continue

        es_eval_online = any(k in norm_comb for k in ("EVALUACION", "MODULO IA", "EVALUACION IA", "ONLINE", "LECCION"))
        if es_eval_online:
            no_rendida = any(k in norm_nov for k in ("NO RENDIDA", "NO PRESENT", "PENDIENTE", "SIN RENDIR"))
            if no_rendida:
                if plazo_vencido is False:
                    continue
                if not _fecha_plazo_ya_vencio(fecha_lim, ahora=ahora):
                    continue
                resultado.append(it)
                continue
            if nota_num is not None and nota_num < 7.0:
                resultado.append(it)
                continue
            if any(k in norm_nov for k in ("INSUFICIENTE", "MENOR", "BAJO")):
                resultado.append(it)
                continue

    return resultado


def filtrar_html_esquela(html_str, estudiante=None):
    import re as _re_html

    def _reemplazar_tbody(m):
        tbody_inner = m.group(1)
        rows = _re_html.findall(r"<tr\b[^>]*>[\s\S]*?</tr>", tbody_inner, flags=_re_html.IGNORECASE)
        if not rows:
            return m.group(0)
        kept = []
        for r in rows:
            tds = _re_html.findall(r"<td\b[^>]*>([\s\S]*?)</td>", r, flags=_re_html.IGNORECASE)
            if len(tds) >= 3:
                clean = lambda s: _re_html.sub(r"<[^>]+>", " ", s).strip()
                item_dict = {"tipo": clean(tds[0]), "actividad": clean(tds[1]), "novedad": clean(tds[2])}
                if filtrar_items_esquela_actualizada([item_dict], estudiante=estudiante):
                    kept.append(r)
            else:
                kept.append(r)
        if not kept:
            kept.append(
                '<tr><td colspan="3" style="text-align:center;color:#047857;font-weight:bold;padding:14px;">'
                "El/la estudiante no registra evaluaciones online pendientes ni actuaciones menores a 7 en Matem&aacute;tica hasta la fecha."
                "</td></tr>"
            )
        return f"<tbody>{''.join(kept)}</tbody>"

    html_out = _re_html.sub(r"<tbody>([\s\S]*?)</tbody>", _reemplazar_tbody, html_str, count=1, flags=_re_html.IGNORECASE)

    # 1. Agregar cinta identificando Asignatura: MATEMATICA y Docente: Msc. Edwin Lliguipuma
    if "Msc. Edwin Lliguipuma" not in html_out:
        cinta_docente = (
            '<div style="margin: 10px 0 12px 0; padding: 8px 14px; '
            'background: #eff6ff; border: 1px solid #bfdbfe; border-left: 4px solid #1d4ed8; '
            'border-radius: 4px; font-size: 13.5px; color: #1e3a8a; '
            'display: flex; justify-content: space-between; flex-wrap: wrap; gap: 8px;">'
            "<span><strong>Asignatura:</strong> MATEM&Aacute;TICA</span>"
            "<span><strong>Docente:</strong> Msc. Edwin Lliguipuma</span>"
            "</div>"
        )
        if _re_html.search(r"Estimado/a", html_out, flags=_re_html.IGNORECASE):
            html_out = _re_html.sub(
                r"(<p\b[^>]*>[\s\S]*?Estimado/a)",
                cinta_docente + r"\n\1",
                html_out,
                count=1,
                flags=_re_html.IGNORECASE,
            )
        elif "<table" in html_out.lower():
            html_out = _re_html.sub(r"(<table\b)", cinta_docente + r"\n\1", html_out, count=1, flags=_re_html.IGNORECASE)

    # 2. Aclarar en el parrafo introductorio que corresponde exclusivamente a Matematica
    html_out = _re_html.sub(
        r"en las siguientes actividades acad(?:&eacute;|\xe9)micas evaluadas hasta la fecha:",
        "exclusivamente en la asignatura de <strong>MATEM&Aacute;TICA</strong> (Docente: <strong>Msc. Edwin Lliguipuma</strong>) en las siguientes actividades evaluadas hasta la fecha:",
        html_out,
        count=1,
        flags=_re_html.IGNORECASE,
    )

    # 3. Reemplazar firma generica por Msc. Edwin Lliguipuma - Docente de Matematica
    html_out = _re_html.sub(
        r"Docente de la Asignatura(\s*(?:</(?:strong|b|div|span|p)>\s*)?(?:<br\s*/?>\s*)?)U\.E\. T(?:&eacute;|\xe9)cnica [\x22\x27]Dr\. Enrique Noboa[\x22\x27]",
        r"Msc. Edwin Lliguipuma\1Docente de Matem&aacute;tica",
        html_out,
        flags=_re_html.IGNORECASE,
    )
    html_out = _re_html.sub(
        r"Docente de la Asignatura",
        "Msc. Edwin Lliguipuma &bull; Docente de Matem&aacute;tica",
        html_out,
        flags=_re_html.IGNORECASE,
    )

    # 4. Incluir horario de atencion a representantes: Martes de 13:30 a 14:30 p.m.
    if "13:30 a 14:30" not in html_out:
        aviso_horario = (
            '<div style="margin: 12px 0 14px 0; padding: 10px 14px; '
            'background: #f1f5f9; border-left: 4px solid #0f172a; '
            'border-radius: 4px; font-size: 13px; color: #0f172a;">'
            "<strong>Horario de Atenci&oacute;n a Representantes:</strong> "
            "Se atiende al Padre, Madre de Familia o Representante Legal "
            "<strong>&uacute;nicamente los d&iacute;as Martes de 13:30 a 14:30 p.m.</strong>"
            "</div>"
        )
        pat_p48 = _re_html.compile(r"(<p\b[^>]*>[\s\S]*?48\s*horas[\s\S]*?</p>)", flags=_re_html.IGNORECASE)
        if pat_p48.search(html_out):
            html_out = pat_p48.sub(r"\1\n" + aviso_horario, html_out, count=1)
        elif "</table>" in html_out.lower():
            html_out = _re_html.sub(r"(</table>)", r"\1\n" + aviso_horario, html_out, count=1, flags=_re_html.IGNORECASE)

    return html_out

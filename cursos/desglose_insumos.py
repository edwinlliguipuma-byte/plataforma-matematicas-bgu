from cursos.models import ConfiguracionAcademica
import base64
import csv
import datetime
import html as html_lib
import io
import json
import re
import traceback
import unicodedata
from urllib.parse import quote

from django.apps import apps
from django.http import HttpResponse, JsonResponse
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt


def _norm_txt(txt):
    s = str(txt or "").strip().upper()
    return "".join(
        c for c in unicodedata.normalize("NFD", s)
        if unicodedata.category(c) != "Mn"
    )


def _norm_curso(txt):
    s = _norm_txt(txt)
    s = s.replace("'", " ").replace('"', " ").replace("-", " ")
    return " ".join(s.split())


def _es_docente_autorizado(user):
    if not user or not getattr(user, "is_authenticated", False):
        return False
    return bool(
        getattr(user, "is_staff", False)
        or getattr(user, "is_superuser", False)
        or hasattr(user, "docente")
    )


def _obtener_url_panel_docente():
    for name in ("panel_docente", "docente", "vista_docente", "sabana_docente"):
        try:
            return reverse(name)
        except Exception:
            pass
    return "/docente/"


def _obtener_modelos_cursos():
    modelos = {}
    try:
        app_models = list(apps.get_app_config("cursos").get_models())
    except Exception:
        app_models = []

    by_name = {m.__name__: m for m in app_models}
    modelos["curso"] = by_name.get("CursoBGU")
    modelos["estudiante"] = by_name.get("EstudiantePerfil")
    modelos["tarea"] = by_name.get("Tarea")
    modelos["entrega_tarea"] = by_name.get("EntregaTarea")
    modelos["evaluacion"] = by_name.get("Evaluacion")
    modelos["resultado_evaluacion"] = by_name.get("ResultadoEvaluacion")
    modelos["modulo_interactivo"] = by_name.get("ModuloInteractivo")
    modelos["registro_pizarra"] = by_name.get("RegistroPizarra")
    modelos["registro_asistencia"] = by_name.get("RegistroAsistencia")
    return modelos


def _rellenar_campos_requeridos(model, kwargs):
    for f in model._meta.get_fields():
        if not getattr(f, "attname", None) or getattr(f, "primary_key", False):
            continue
        if f.name in kwargs or getattr(f, "attname", "") in kwargs:
            continue
        if getattr(f, "auto_now", False) or getattr(f, "auto_now_add", False):
            continue
        if not getattr(f, "null", True) and not f.has_default():
            internal = getattr(f, "get_internal_type", lambda: "")()
            if internal == "DateTimeField":
                kwargs[f.name] = timezone.now()
            elif internal == "DateField":
                kwargs[f.name] = timezone.localdate()
            elif internal in ("IntegerField", "PositiveIntegerField", "SmallIntegerField"):
                kwargs[f.name] = 1
            elif internal in ("FloatField", "DecimalField"):
                kwargs[f.name] = 0
            elif internal == "BooleanField":
                kwargs[f.name] = False
            elif internal in ("CharField", "TextField"):
                kwargs[f.name] = ""


def _listar_cursos(modelos):
    CursoModel = modelos.get("curso")
    cursos = []
    if CursoModel is not None:
        for c in CursoModel.objects.all():
            cursos.append({"id": str(c.pk), "nombre": str(c.nombre), "obj": c})
    cursos.sort(key=lambda x: _norm_curso(x["nombre"]))
    return cursos


def _estudiantes_de_curso(modelos, curso_info):
    EstModel = modelos.get("estudiante")
    if EstModel is None or not curso_info:
        return []
    c_obj = curso_info.get("obj")
    qs = EstModel.objects.select_related("user", "curso").filter(curso=c_obj, retirado=False)
    qs = qs.exclude(apellidos_nombres__icontains="PRUEBA DOCENTE")

    activos = []
    for est in qs:
        nombre = str(est.apellidos_nombres or "").strip()
        if not nombre and est.user_id:
            nombre = f"{est.user.last_name} {est.user.first_name}".strip() or est.user.username
        if not nombre:
            nombre = f"Estudiante {est.pk}"
        activos.append({
            "id": est.pk,
            "nombre": nombre,
            "cedula": str(est.cedula or "").strip(),
        })

    activos.sort(key=lambda x: _norm_txt(x["nombre"]))
    return activos


INSUMOS_CONFIG = [
    {"key": "EVALUACION", "label": "Evaluaciones Online / M&oacute;dulos IA", "plain": "Evaluaciones Online / Modulos IA"},
    {"key": "EIS", "label": "EIS", "plain": "EIS"},
    {"key": "LECCION", "label": "Lecci&oacute;n / Pizarra", "plain": "Leccion / Pizarra"},
    {"key": "ACTUACION", "label": "Actuaci&oacute;n en Clase (Asistencia)", "plain": "Actuacion en Clase (Asistencia)"},
    {"key": "MATERIA", "label": "Materia / Cuaderno", "plain": "Materia / Cuaderno"},
    {"key": "DEBERES", "label": "Deberes", "plain": "Deberes"},
    {"key": "TALLERES", "label": "Talleres", "plain": "Talleres"},
]


def _es_exclusivo_cabrera_nee2_txt(titulo):
    t = _norm_txt(titulo)
    return any(k in t for k in ("CABRERA", "NEE2", "NEE 2", "NEE-2", "ADAPTACION", "DOUGLAS"))


def _es_titulo_nota_manual_t3(titulo):
    return _norm_txt(titulo).startswith("[NOTA MANUAL T3]")


def _es_titulo_eis(titulo):
    t = _norm_txt(titulo)
    return bool(re.search(r"(^|[^A-Z0-9])EIS([^A-Z0-9]|$)", t))


def _coincide_tipo_tarea(tipo_raw, insumo_key):
    t = _norm_txt(tipo_raw)
    if insumo_key == "MATERIA":
        return "MATERIA" in t or "CUADERNO" in t
    if insumo_key == "DEBERES":
        return "DEBER" in t or (
            "TAREA" in t and not any(k in t for k in ("MATERIA", "TALLER", "ACTUACION", "LECCION", "PIZARRA", "EVAL", "EIS"))
        )
    if insumo_key == "TALLERES":
        return "TALLER" in t
    if insumo_key == "ACTUACION":
        return "ACTUACION" in t or "PARTICIPACION" in t
    if insumo_key == "LECCION":
        return "LECCION" in t or "PIZARRA" in t or "PRUEBA" in t
    if insumo_key == "EIS":
        return _es_titulo_eis(t)
    return False


def _nota_desde_estado_asistencia(estado):
    e = _norm_txt(estado)
    if e in ("A", "ASISTE", "P", "PRESENTE", "ASISTENCIA"):
        return 10.0
    if e in ("AT", "ATRASO", "T", "TARDANZA", "ATRASADO"):
        return 9.0
    if e in ("J", "FJ", "JUSTIFICADA", "JUSTIFICADO", "FALTA JUSTIFICADA"):
        return 7.0
    if e in ("F", "FI", "I", "FALTA", "INJUSTIFICADA", "FALTA INJUSTIFICADA", "AUSENTE"):
        return 0.0
    try:
        return max(0.0, min(10.0, round(float(str(estado).replace(",", ".")), 2)))
    except Exception:
        return 0.0


def _estado_desde_nota_asistencia(nota, AsistModel):
    usa_corto = False
    if AsistModel is not None:
        sample = AsistModel.objects.values_list("estado", flat=True).first()
        if sample and len(str(sample).strip()) <= 2:
            usa_corto = True
    if nota >= 9.5:
        return "P" if usa_corto else "ASISTE"
    if nota >= 8.0:
        return "AT" if usa_corto else "ATRASO"
    if nota >= 5.0:
        return "J" if usa_corto else "JUSTIFICADA"
    return "F" if usa_corto else "FALTA"


def _obtener_notas_manuales_sabana(est_ids):
    if not est_ids:
        return {}
    try:
        import cursos.tercer_trimestre as _t3
        if hasattr(_t3, "obtener_notas_manuales_t3"):
            return _t3.obtener_notas_manuales_t3(est_ids) or {}
    except Exception:
        pass
    return {}


def _extraer_nota_manual_insumo(mapa_t3, eid, insumo_key):
    row = mapa_t3.get(str(int(eid))) or mapa_t3.get(int(eid)) or {}
    if not isinstance(row, dict):
        return None
    key_candidates = {
        "MATERIA": ("MATERIA", "CUADERNO"),
        "DEBERES": ("DEBER", "DEBERES"),
        "TALLERES": ("TALLER", "TALLERES"),
        "ACTUACION": ("ACTUACION",),
        "LECCION": ("LECCION", "PIZARRA"),
        "EVALUACION": ("EVAL", "EVALUACION"),
        "EIS": ("EIS",),
    }.get(insumo_key, (insumo_key,))
    for kc in key_candidates:
        if kc in row and row[kc] is not None and str(row[kc]).strip() != "":
            try:
                return round(float(row[kc]), 2)
            except Exception:
                pass
    return None


def _listar_titulos_columnas_por_nivel(modelos, insumo_key):
    cursos = _listar_cursos(modelos)
    titulos_2do = []
    titulos_3ro = []
    vistos_2 = set()
    vistos_3 = set()

    for c in cursos:
        c_norm = _norm_curso(c["nombre"])
        es_2do = c_norm.startswith("2") or "2DO" in c_norm or "SEGUNDO" in c_norm
        es_3ro = c_norm.startswith("3") or "3RO" in c_norm or "3ERO" in c_norm or "TERCER" in c_norm
        mat = _construir_matriz_desglose(c["id"], insumo_key)
        for col in mat["columnas"]:
            t = str(col["titulo"] or "").strip()
            t_key = _norm_txt(t)
            if not t:
                continue
            if es_2do and t_key not in vistos_2:
                vistos_2.add(t_key)
                titulos_2do.append(t)
            if es_3ro and t_key not in vistos_3:
                vistos_3.add(t_key)
                titulos_3ro.append(t)

    return titulos_2do, titulos_3ro


def _construir_matriz_desglose(curso_id, insumo_key):
    modelos = _obtener_modelos_cursos()
    cursos = _listar_cursos(modelos)
    if not cursos:
        return {"cursos": [], "curso_sel": None, "insumo_sel": insumo_key, "columnas": [], "filas": []}

    curso_sel = next((c for c in cursos if c["id"] == str(curso_id)), cursos[0])
    c_obj = curso_sel["obj"]
    estudiantes = _estudiantes_de_curso(modelos, curso_sel)
    est_ids = [e["id"] for e in estudiantes]

    columnas = []
    notas_map = {}
    mapa_t3 = _obtener_notas_manuales_sabana(est_ids)

    if insumo_key in ("EVALUACION", "EIS"):
        EvalModel = modelos.get("evaluacion")
        ResEvalModel = modelos.get("resultado_evaluacion")
        ModIntModel = modelos.get("modulo_interactivo")

        evals_exclusivas_nee = set()
        evals_eis_ids = set()
        if ModIntModel is not None:
            for mi in ModIntModel.objects.filter(curso=c_obj):
                if (
                    mi.estudiante_nee_id is not None
                    or _es_exclusivo_cabrera_nee2_txt(mi.nivel_nee)
                    or _es_exclusivo_cabrera_nee2_txt(mi.titulo)
                ):
                    if mi.evaluacion_vinculada_id:
                        evals_exclusivas_nee.add(mi.evaluacion_vinculada_id)
                if _es_titulo_eis(mi.titulo) and mi.evaluacion_vinculada_id:
                    evals_eis_ids.add(mi.evaluacion_vinculada_id)

        eval_ids_curso = set()
        if EvalModel is not None:
            _cfg_trim = ConfiguracionAcademica.objects.first()
            _trim_act = getattr(_cfg_trim, 'trimestre_activo', None) or getattr(_cfg_trim, 'trimestre', None) or 'III'
            _qs_eval = EvalModel.objects.filter(curso=c_obj)
            if any(f.name == 'trimestre' for f in EvalModel._meta.get_fields()):
                _qs_eval = _qs_eval.filter(trimestre=_trim_act)
            for ev in _qs_eval:
                eval_ids_curso.add(ev.pk)
        if ResEvalModel is not None and est_ids:
            for evid in ResEvalModel.objects.filter(estudiante_id__in=est_ids).values_list("evaluacion_id", flat=True).distinct():
                if evid:
                    eval_ids_curso.add(evid)

        eval_ids_validos = []
        if EvalModel is not None and eval_ids_curso:
            _cfg_t = ConfiguracionAcademica.objects.first()
            _trim_v = getattr(_cfg_t, "trimestre_activo", None) or getattr(_cfg_t, "trimestre", None) or "III"
            qs_eval = EvalModel.objects.filter(pk__in=eval_ids_curso)
            if any(f.name == "trimestre" for f in EvalModel._meta.get_fields()):
                qs_eval = qs_eval.filter(trimestre=_trim_v)
            qs_eval = qs_eval.order_by("fecha_creacion", "id")
            col_por_titulo = {}
            eval_pk_to_col_id = {}
            for ev in qs_eval:
                tit = str(ev.titulo or f"Evaluacion {ev.pk}").strip()
                if _es_titulo_nota_manual_t3(tit):
                    continue
                if ev.pk in evals_exclusivas_nee or _es_exclusivo_cabrera_nee2_txt(tit):
                    continue
                es_eis = (ev.pk in evals_eis_ids) or _es_titulo_eis(tit)
                if insumo_key == "EIS" and not es_eis:
                    continue
                if insumo_key == "EVALUACION" and es_eis:
                    continue
                tit_norm = " ".join(tit.upper().split())
                eval_ids_validos.append(ev.pk)
                if tit_norm in col_por_titulo:
                    eval_pk_to_col_id[ev.pk] = col_por_titulo[tit_norm]
                else:
                    col_id = f"EVAL_{ev.pk}"
                    col_por_titulo[tit_norm] = col_id
                    eval_pk_to_col_id[ev.pk] = col_id
                    columnas.append({
                        "id": col_id,
                        "titulo": tit,
                    })

        if ResEvalModel is not None and eval_ids_validos and est_ids:
            qs_res = ResEvalModel.objects.filter(
                evaluacion_id__in=eval_ids_validos,
                estudiante_id__in=est_ids,
            ).values("estudiante_id", "evaluacion_id", "nota_obtenida").order_by("nota_obtenida")
            for r in qs_res:
                eid = r["estudiante_id"]
                evid = r["evaluacion_id"]
                val_raw = r["nota_obtenida"]
                if val_raw is not None:
                    try:
                        val_f = round(float(val_raw), 2)
                        key_m = (eid, f"EVAL_{evid}")
                        prev = notas_map.get(key_m)
                        if prev is None or val_f > prev:
                            notas_map[key_m] = val_f
                    except Exception:
                        pass

        notas_man_insumo = {}
        for eid in est_ids:
            vm = _extraer_nota_manual_insumo(mapa_t3, eid, insumo_key)
            if vm is not None:
                notas_man_insumo[eid] = vm

        if notas_man_insumo or not columnas:
            col_man_id = f"SABANA_{insumo_key}"
            columnas.append({
                "id": col_man_id,
                "titulo": f"Nota Manual Sabana ({insumo_key})",
            })
            for eid, val_m in notas_man_insumo.items():
                notas_map[(eid, col_man_id)] = val_m

    elif insumo_key == "ACTUACION":
        AsistModel = modelos.get("registro_asistencia")
        fechas_curso = []
        if AsistModel is not None and est_ids:
            qs_as = AsistModel.objects.filter(estudiante_id__in=est_ids).order_by("fecha", "id")
            fechas_set = set()
            for reg in qs_as:
                if reg.fecha and reg.fecha not in fechas_set:
                    fechas_set.add(reg.fecha)
                    fechas_curso.append(reg.fecha)
                if reg.fecha:
                    notas_map[(reg.estudiante_id, f"ASIST_{reg.fecha.isoformat()}")] = _nota_desde_estado_asistencia(reg.estado)

            for f_dt in fechas_curso:
                col_as_id = f"ASIST_{f_dt.isoformat()}"
                columnas.append({
                    "id": col_as_id,
                    "titulo": f"Asist. {f_dt.strftime('%d/%m/%Y')}",
                })
                for eid in est_ids:
                    if (eid, col_as_id) not in notas_map:
                        notas_map[(eid, col_as_id)] = 0.0

        TareaModel = modelos.get("tarea")
        EntregaModel = modelos.get("entrega_tarea")
        if TareaModel is not None:
            tareas_act_ids = []
            _cols_venc_act = []
            for t in TareaModel.objects.filter(curso=c_obj).order_by("fecha_limite", "id"):
                tit = str(t.titulo or "").strip()
                if not tit or _es_exclusivo_cabrera_nee2_txt(tit):
                    continue
                if _coincide_tipo_tarea(t.tipo_tarea, "ACTUACION") or _coincide_tipo_tarea(tit, "ACTUACION"):
                    tareas_act_ids.append(t.pk)
                    columnas.append({"id": f"TAREA_{t.pk}", "titulo": tit})
                    if _tarea_plazo_vencido_2pts(t):
                        _cols_venc_act.append(f"TAREA_{t.pk}")
            if EntregaModel is not None and tareas_act_ids and est_ids:
                for ent in EntregaModel.objects.filter(tarea_id__in=tareas_act_ids, estudiante_id__in=est_ids).values("estudiante_id", "tarea_id", "nota_calculada"):
                    if ent["nota_calculada"] is not None:
                        try:
                            notas_map[(ent["estudiante_id"], f"TAREA_{ent['tarea_id']}")] = round(float(ent["nota_calculada"]), 2)
                        except Exception:
                            pass
            for _cid_v in _cols_venc_act:
                for _eid_v in est_ids:
                    if (_eid_v, _cid_v) not in notas_map:
                        notas_map[(_eid_v, _cid_v)] = 2.0
                        notas_map[("__AUTO_VENC__", _eid_v, _cid_v)] = True

        notas_man_act = {eid: _extraer_nota_manual_insumo(mapa_t3, eid, "ACTUACION") for eid in est_ids}
        notas_man_act = {k: v for k, v in notas_man_act.items() if v is not None}
        if notas_man_act or not columnas:
            col_man_id = "SABANA_ACTUACION"
            columnas.append({"id": col_man_id, "titulo": "Nota Manual Sabana (Actuacion)"})
            for eid, val_m in notas_man_act.items():
                notas_map[(eid, col_man_id)] = val_m

    else:
        TareaModel = modelos.get("tarea")
        EntregaModel = modelos.get("entrega_tarea")

        if TareaModel is not None:
            tareas_ids = []
            _cols_venc_t = []
            qs_t = TareaModel.objects.filter(curso=c_obj).order_by("fecha_limite", "id")
            for t in qs_t:
                tit = str(t.titulo or "").strip()
                if not tit or _es_exclusivo_cabrera_nee2_txt(tit):
                    continue
                if _coincide_tipo_tarea(t.tipo_tarea, insumo_key) or _coincide_tipo_tarea(tit, insumo_key):
                    tareas_ids.append(t.pk)
                    columnas.append({
                        "id": f"TAREA_{t.pk}",
                        "titulo": tit,
                    })
                    if _tarea_plazo_vencido_2pts(t):
                        _cols_venc_t.append(f"TAREA_{t.pk}")

            if EntregaModel is not None and tareas_ids and est_ids:
                qs_ent = EntregaModel.objects.filter(
                    tarea_id__in=tareas_ids,
                    estudiante_id__in=est_ids,
                ).values("estudiante_id", "tarea_id", "nota_calculada")
                for ent in qs_ent:
                    eid = ent["estudiante_id"]
                    tid = ent["tarea_id"]
                    val_raw = ent["nota_calculada"]
                    if val_raw is not None:
                        try:
                            val_f = round(float(val_raw), 2)
                            key_m = (eid, f"TAREA_{tid}")
                            prev = notas_map.get(key_m)
                            if prev is None or val_f > prev:
                                notas_map[key_m] = val_f
                        except Exception:
                            pass
            for _cid_v in _cols_venc_t:
                for _eid_v in est_ids:
                    if (_eid_v, _cid_v) not in notas_map:
                        notas_map[(_eid_v, _cid_v)] = 2.0
                        notas_map[("__AUTO_VENC__", _eid_v, _cid_v)] = True

        if insumo_key == "LECCION":
            PizarraModel = modelos.get("registro_pizarra")
            if PizarraModel is not None and est_ids:
                qs_piz = PizarraModel.objects.filter(estudiante_id__in=est_ids).order_by("fecha", "id")
                fechas_vistas = []
                fechas_set = set()
                for pz in qs_piz:
                    if pz.fecha and pz.fecha not in fechas_set:
                        fechas_set.add(pz.fecha)
                        fechas_vistas.append(pz.fecha)
                    if pz.fecha and pz.nota_cuanti is not None:
                        try:
                            notas_map[(pz.estudiante_id, f"PIZARRA_{pz.fecha.isoformat()}")] = round(float(pz.nota_cuanti), 2)
                        except Exception:
                            pass
                for f_dt in fechas_vistas:
                    columnas.append({
                        "id": f"PIZARRA_{f_dt.isoformat()}",
                        "titulo": f"Pizarra {f_dt.strftime('%d/%m/%Y')}",
                    })

        notas_man_ins = {eid: _extraer_nota_manual_insumo(mapa_t3, eid, insumo_key) for eid in est_ids}
        notas_man_ins = {k: v for k, v in notas_man_ins.items() if v is not None}
        if notas_man_ins or not columnas:
            col_man_id = f"SABANA_{insumo_key}"
            etiqueta_man = {
                "MATERIA": "Materia",
                "DEBERES": "Deberes",
                "TALLERES": "Talleres",
                "LECCION": "Leccion",
            }.get(insumo_key, insumo_key)
            columnas.append({
                "id": col_man_id,
                "titulo": f"Nota Manual Sabana ({etiqueta_man})",
            })
            for eid, val_m in notas_man_ins.items():
                notas_map[(eid, col_man_id)] = val_m

    filas = []
    for idx, est in enumerate(estudiantes, start=1):
        celdas = []
        vals_calificados = []
        for col in columnas:
            val = notas_map.get((est["id"], col["id"]), None)
            if val is not None:
                vals_calificados.append(float(val))
            celdas.append({
                "col_id": col["id"],
                "titulo": col["titulo"],
                "valor": val,
                "valor_str": f"{val:.2f}".rstrip("0").rstrip(".") if val is not None else "",
                "es_vencida_auto": bool(notas_map.get(("__AUTO_VENC__", est["id"], col["id"]), False)),
            })
        promedio = round(sum(vals_calificados) / len(vals_calificados), 2) if vals_calificados else 0.0
        filas.append({
            "num": idx,
            "estudiante_id": est["id"],
            "cedula": est["cedula"],
            "nombre": est["nombre"],
            "celdas": celdas,
            "promedio": promedio,
            "promedio_str": f"{promedio:.2f}".replace(".", ","),
        })

    return {
        "cursos": cursos,
        "curso_sel": curso_sel,
        "insumo_sel": insumo_key,
        "columnas": columnas,
        "filas": filas,
    }


def _tarea_plazo_vencido_2pts(t_obj):
    try:
        from cursos.views import _estado_acceso_portal as _eap_di
        return _eap_di(t_obj).get("modo") in ("locked_expired", "open_rehab7")
    except Exception:
        from django.utils import timezone as _tz_di
        _fl_di = getattr(t_obj, "fecha_limite", None)
        if not _fl_di:
            return False
        if _tz_di.is_naive(_fl_di):
            _fl_di = _tz_di.make_aware(_fl_di, _tz_di.get_current_timezone())
        return _fl_di < _tz_di.now()


def _sincronizar_promedio_sabana(est_pk, insumo_key, nuevo_prom, forzar=False):
    try:
        import cursos.tercer_trimestre as _t3
        t3_key_map = {
            "MATERIA": "MATERIA",
            "DEBERES": "DEBER",
            "TALLERES": "TALLER",
            "ACTUACION": "ACTUACION",
            "LECCION": "LECCION",
            "EVALUACION": "EVAL",
            "EIS": "EIS",
        }
        k_t3 = t3_key_map.get(insumo_key, insumo_key)
        mapa_t3 = _t3.obtener_notas_manuales_t3([est_pk]) if hasattr(_t3, "obtener_notas_manuales_t3") else {}
        notas_est = mapa_t3.get(str(int(est_pk))) or mapa_t3.get(int(est_pk)) or {}

        if forzar or k_t3 in notas_est or insumo_key in notas_est or k_t3 in ("MATERIA", "DEBER", "TALLER"):
            for fn_name in ("guardar_nota_t3", "actualizar_nota_t3", "registrar_nota_t3"):
                fn_save = getattr(_t3, fn_name, None)
                if callable(fn_save):
                    fn_save(est_pk, k_t3, nuevo_prom)
                    return

            modelos = _obtener_modelos_cursos()
            EstModel = modelos.get("estudiante")
            EvalModel = modelos.get("evaluacion")
            ResEvalModel = modelos.get("resultado_evaluacion")
            if EstModel and EvalModel and ResEvalModel:
                est = EstModel.objects.select_related("curso").filter(pk=est_pk).first()
                if est and est.curso:
                    titulo_ev = f"[Nota Manual T3] {k_t3}"
                    ev_obj, _ = EvalModel.objects.get_or_create(
                        curso=est.curso,
                        titulo=titulo_ev,
                        defaults={
                            "descripcion": f"Registro manual Tercer Trimestre ({k_t3}) - habilitado para ingreso sin internet.",
                            "enlace_externo": "",
                        },
                    )
                    ResEvalModel.objects.update_or_create(
                        evaluacion=ev_obj,
                        estudiante=est,
                        defaults={
                            "nota_obtenida": nuevo_prom,
                            "nota_original": nuevo_prom,
                        },
                    )
    except Exception:
        pass


def _escribir_nota_en_columna_bd(modelos, est, col_id, nota_limpia):
    if str(col_id).startswith("SABANA_"):
        return True

    if str(col_id).startswith("EVAL_"):
        EvalModel = modelos.get("evaluacion")
        ResEvalModel = modelos.get("resultado_evaluacion")
        if EvalModel is None or ResEvalModel is None:
            return False

        eval_pk = str(col_id).replace("EVAL_", "")
        ev_obj = EvalModel.objects.filter(pk=eval_pk).first()
        if ev_obj is None:
            return False

        qs_reg = ResEvalModel.objects.filter(estudiante=est, evaluacion=ev_obj).order_by("-nota_obtenida", "-id")
        registro = qs_reg.first()
        if nota_limpia is None:
            qs_reg.delete()
        else:
            if registro is not None:
                registro.nota_obtenida = nota_limpia
                registro.save()
            else:
                kwargs_c = {
                    "estudiante": est,
                    "evaluacion": ev_obj,
                    "nota_obtenida": nota_limpia,
                    "entregado_atrasado": False,
                }
                _rellenar_campos_requeridos(ResEvalModel, kwargs_c)
                ResEvalModel.objects.create(**kwargs_c)
        return True

    if str(col_id).startswith("ASIST_"):
        AsistModel = modelos.get("registro_asistencia")
        if AsistModel is None:
            return False
        fecha_iso = str(col_id).replace("ASIST_", "")
        try:
            fecha_obj = datetime.date.fromisoformat(fecha_iso)
        except Exception:
            return False

        val_asist = 0.0 if nota_limpia is None else nota_limpia
        estado_str = _estado_desde_nota_asistencia(val_asist, AsistModel)
        registro = AsistModel.objects.filter(estudiante=est, fecha=fecha_obj).first()
        if registro is not None:
            registro.estado = estado_str
            registro.save()
        else:
            kwargs_a = {
                "estudiante": est,
                "fecha": fecha_obj,
                "estado": estado_str,
            }
            _rellenar_campos_requeridos(AsistModel, kwargs_a)
            AsistModel.objects.create(**kwargs_a)
        return True

    if str(col_id).startswith("PIZARRA_"):
        PizarraModel = modelos.get("registro_pizarra")
        if PizarraModel is None:
            return False
        fecha_iso = str(col_id).replace("PIZARRA_", "")
        try:
            fecha_obj = datetime.date.fromisoformat(fecha_iso)
        except Exception:
            return False

        registro = PizarraModel.objects.filter(estudiante=est, fecha=fecha_obj).first()
        if nota_limpia is None:
            if registro is not None:
                registro.delete()
        else:
            cuali = "A" if nota_limpia >= 9.0 else ("B" if nota_limpia >= 7.0 else "C")
            if registro is not None:
                registro.nota_cuanti = nota_limpia
                if hasattr(registro, "codigo_cuali") and not registro.codigo_cuali:
                    registro.codigo_cuali = cuali
                registro.save()
            else:
                kwargs_p = {
                    "estudiante": est,
                    "fecha": fecha_obj,
                    "nota_cuanti": nota_limpia,
                    "codigo_cuali": cuali,
                }
                _rellenar_campos_requeridos(PizarraModel, kwargs_p)
                PizarraModel.objects.create(**kwargs_p)
        return True

    if str(col_id).startswith("TAREA_"):
        TareaModel = modelos.get("tarea")
        EntregaModel = modelos.get("entrega_tarea")
        if TareaModel is None or EntregaModel is None:
            return False

        tarea_pk = str(col_id).replace("TAREA_", "")
        tarea = TareaModel.objects.filter(pk=tarea_pk).first()
        if tarea is None:
            return False

        qs_ent = EntregaModel.objects.filter(estudiante=est, tarea=tarea).order_by("-nota_calculada", "-id")
        registro = qs_ent.first()
        if nota_limpia is None:
            qs_ent.delete()
        else:
            if registro is not None:
                registro.nota_calculada = nota_limpia
                registro.save()
            else:
                kwargs_t = {
                    "estudiante": est,
                    "tarea": tarea,
                    "nota_calculada": nota_limpia,
                }
                _rellenar_campos_requeridos(EntregaModel, kwargs_t)
                EntregaModel.objects.create(**kwargs_t)
        return True

    return False


def _guardar_celda_individual(curso_id, insumo_key, estudiante_id, col_id, col_titulo, nota_val):
    modelos = _obtener_modelos_cursos()
    EstModel = modelos.get("estudiante")
    if EstModel is None:
        return False, "Modelo EstudiantePerfil no encontrado", 0.0

    est = EstModel.objects.filter(pk=estudiante_id).first()
    if est is None:
        return False, "Estudiante no encontrado", 0.0

    nota_limpia = None if nota_val is None else max(0.0, min(10.0, round(float(nota_val), 2)))

    if str(col_id).startswith("SABANA_"):
        val_sync = 0.0 if nota_limpia is None else nota_limpia
        _sincronizar_promedio_sabana(est.pk, insumo_key, val_sync, forzar=True)
        matriz = _construir_matriz_desglose(curso_id, insumo_key)
        nuevo_prom = val_sync
        for f in matriz["filas"]:
            if str(f["estudiante_id"]) == str(estudiante_id):
                nuevo_prom = f["promedio"]
                break
        return True, "Guardado en Sabana", nuevo_prom

    ok_bd = _escribir_nota_en_columna_bd(modelos, est, col_id, nota_limpia)
    if not ok_bd:
        return False, "No se pudo guardar en la actividad seleccionada", 0.0

    matriz = _construir_matriz_desglose(curso_id, insumo_key)
    nuevo_prom = 0.0
    for f in matriz["filas"]:
        if str(f["estudiante_id"]) == str(estudiante_id):
            nuevo_prom = f["promedio"]
            break

    _sincronizar_promedio_sabana(est.pk, insumo_key, nuevo_prom, forzar=False)
    return True, "Guardado", nuevo_prom


def _parsear_filas_tabular(raw_bytes, filename):
    fname = str(filename or "").lower()
    rows = []
    if fname.endswith(".xlsx") and raw_bytes:
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=True)
        ws = wb.active
        for r in ws.iter_rows(values_only=True):
            rows.append(["" if v is None else str(v).strip() for v in r])
        return rows

    txt = ""
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            txt = raw_bytes.decode(enc)
            break
        except Exception:
            pass
    if not txt:
        return []

    lines = [l for l in txt.splitlines() if l.strip()]
    if not lines:
        return []

    sample = "\n".join(lines[:10])
    delim = "\t" if "\t" in sample else (";" if sample.count(";") > sample.count(",") else ",")
    reader = csv.reader(lines, delimiter=delim)
    for r in reader:
        rows.append([str(c or "").strip() for c in r])
    return rows


def _extraer_nota_sobre_10(celda_raw):
    s = str(celda_raw or "").strip()
    if not s:
        return None
    m_frac = re.search(r"(\d+(?:[.,]\d+)?)\s*/\s*(\d+(?:[.,]\d+)?)", s)
    if m_frac:
        try:
            num = float(m_frac.group(1).replace(",", "."))
            den = float(m_frac.group(2).replace(",", "."))
            if den > 0:
                val10 = (num / den) * 10.0
                return max(0.0, min(10.0, round(val10, 2)))
        except Exception:
            return None
    s_clean = re.sub(r"[^0-9.,]", "", s)
    if not s_clean:
        return None
    try:
        val = float(s_clean.replace(",", "."))
        if val > 10.0 and val <= 20.0:
            val = (val / 20.0) * 10.0
        return max(0.0, min(10.0, round(val, 2)))
    except Exception:
        return None


def _extraer_cedula_y_nombre(celda_raw):
    s = str(celda_raw or "").strip()
    if not s:
        return "", ""
    m_ced = re.search(r"\b(\d{9,10})\b", s)
    ced = ""
    if m_ced:
        ced = m_ced.group(1)
        if len(ced) == 9:
            ced = "0" + ced
    nom = re.sub(r"\b\d{9,10}\b\s*[-:|]?\s*", "", s).strip()
    return ced, nom


def _importar_lote_sheets(insumo_key, titulo_2do, titulo_3ro, modo_intentos, fuentes):
    modelos = _obtener_modelos_cursos()
    EstModel = modelos.get("estudiante")
    if EstModel is None:
        return False, "Modelo EstudiantePerfil no encontrado", {}

    if not titulo_2do and not titulo_3ro:
        return False, "Selecciona al menos una evaluacion destino (para 2do BGU o 3ro BGU).", {}

    qs_est = EstModel.objects.select_related("user", "curso").filter(retirado=False).exclude(apellidos_nombres__icontains="PRUEBA DOCENTE")
    by_cedula = {}
    by_exact_name = {}
    all_ests = []

    for est in qs_est:
        nom = str(est.apellidos_nombres or "").strip()
        if not nom and est.user_id:
            nom = f"{est.user.last_name} {est.user.first_name}".strip() or est.user.username
        ced = re.sub(r"\D", "", str(est.cedula or ""))
        if len(ced) == 9:
            ced = "0" + ced
        c_nombre = str(getattr(est.curso, "nombre", "") or "")
        c_norm = _norm_curso(c_nombre)
        nivel = "2DO" if (c_norm.startswith("2") or "2DO" in c_norm or "SEGUNDO" in c_norm) else (
            "3RO" if (c_norm.startswith("3") or "3RO" in c_norm or "3ERO" in c_norm or "TERCER" in c_norm) else "OTRO"
        )
        info = {
            "obj": est,
            "id": est.pk,
            "curso_id": str(est.curso_id or ""),
            "curso_nombre": c_nombre,
            "curso_norm": c_norm,
            "nivel": nivel,
            "nombre": nom,
            "nombre_norm": _norm_txt(nom),
            "tokens": set(_norm_txt(nom).split()),
        }
        all_ests.append(info)
        if ced:
            by_cedula[ced] = info
        if info["nombre_norm"]:
            by_exact_name[info["nombre_norm"]] = info

    def _filtrar_por_curso_hint(candidatos, curso_hint):
        if not curso_hint:
            return candidatos
        c_hint = _norm_curso(curso_hint)
        sub = list(candidatos)
        if any(k in c_hint for k in ("2DO", "SEGUNDO")):
            sub2 = [c for c in sub if c["nivel"] == "2DO"]
            if sub2:
                sub = sub2
        elif any(k in c_hint for k in ("3RO", "3ER", "TERCER")):
            sub3 = [c for c in sub if c["nivel"] == "3RO"]
            if sub3:
                sub = sub3
        if "INFORMATICA" in c_hint:
            sub_i = [c for c in sub if "INFORMATICA" in c["curso_norm"]]
            if sub_i:
                sub = sub_i
        elif "CONTABILIDAD" in c_hint:
            sub_c = [c for c in sub if "CONTABILIDAD" in c["curso_norm"]]
            if sub_c:
                sub = sub_c
        for letra in ("A", "B", "C", "D"):
            if re.search(rf"(^|\s){letra}(\s|$)", c_hint):
                sub_l = [c for c in sub if re.search(rf"(^|\s){letra}(\s|$)", c["curso_norm"])]
                if sub_l:
                    sub = sub_l
                break
        return sub

    def _buscar_est(ced_row, nom_row, curso_hint):
        if ced_row and ced_row in by_cedula:
            return by_cedula[ced_row]
        n_norm = _norm_txt(nom_row)
        if not n_norm:
            return None
        if n_norm in by_exact_name:
            return by_exact_name[n_norm]
        toks = set(n_norm.split())
        if len(toks) < 2:
            return None

        candidatos = [
            e_info for e_info in all_ests
            if toks.issubset(e_info["tokens"]) or e_info["tokens"].issubset(toks)
        ]
        if len(candidatos) == 1:
            return candidatos[0]
        if len(candidatos) > 1:
            filtrados = _filtrar_por_curso_hint(candidatos, curso_hint)
            if len(filtrados) == 1:
                return filtrados[0]

        if curso_hint:
            pool = _filtrar_por_curso_hint(all_ests, curso_hint)
            min_match = 3 if len(toks) >= 3 else 2
            parciales = [e_info for e_info in pool if len(toks.intersection(e_info["tokens"])) >= min_match]
            if len(parciales) == 1:
                return parciales[0]

        return None

    notas_por_est = {}
    no_encontrados = []
    filas_leidas = 0

    for fuente in fuentes:
        raw_bytes = fuente.get("raw_bytes", b"")
        filename = fuente.get("filename", "datos.csv")
        rows = _parsear_filas_tabular(raw_bytes, filename)
        if not rows:
            continue

        idx_nombre = None
        idx_cedula = None
        idx_nota = None
        idx_curso = None
        idx_esp = None
        start_row = 0

        first_norm = [_norm_txt(c) for c in rows[0]]
        has_header = any(
            any(k in cell for k in ("APELLIDO", "NOMBRE", "ESTUDIANTE", "NOTA", "CEDULA", "PUNTAJE"))
            for cell in first_norm
        )
        if has_header:
            start_row = 1
            for i, h in enumerate(first_norm):
                if "CEDULA" in h:
                    idx_cedula = i
                elif any(k in h for k in ("APELLIDO", "NOMBRE", "ESTUDIANTE")):
                    idx_nombre = i
                elif any(k in h for k in ("NOTA", "CALIFICACION", "PUNTAJE", "SCORE")):
                    idx_nota = i
                elif "CURSO" in h or "PARALELO" in h:
                    idx_curso = i
                elif "ESPECIALIDAD" in h or "FIGURA" in h:
                    idx_esp = i

        if idx_nombre is None or idx_nota is None:
            for r in rows[start_row:start_row + 15]:
                for i, val in enumerate(r):
                    v_str = str(val or "").strip()
                    if not v_str:
                        continue
                    if idx_nota is None and re.search(r"^\d+(?:[.,]\d+)?\s*/\s*\d+(?:[.,]\d+)?$", v_str):
                        idx_nota = i
                    elif idx_nombre is None and re.search(r"[A-Za-z\u00C0-\u017F]{3,}", v_str):
                        v_up = _norm_txt(v_str)
                        if not any(d in v_up for d in ("LUNES", "MARTES", "MIERCOLES", "JUEVES", "VIERNES", "SABADO", "DOMINGO", "BACHILLERATO", "INFORMATICA", "CONTABILIDAD", "CIENCIAS")):
                            idx_nombre = i

        if (idx_nombre is None and idx_cedula is None) or idx_nota is None:
            continue

        for r in rows[start_row:]:
            if len(r) <= idx_nota:
                continue
            nota_val = _extraer_nota_sobre_10(r[idx_nota])
            if nota_val is None:
                continue

            raw_ced = r[idx_cedula] if (idx_cedula is not None and len(r) > idx_cedula) else ""
            raw_nom = r[idx_nombre] if (idx_nombre is not None and len(r) > idx_nombre) else ""
            ced_1, nom_1 = _extraer_cedula_y_nombre(raw_ced)
            ced_2, nom_2 = _extraer_cedula_y_nombre(raw_nom)
            ced_final = ced_1 or ced_2
            nom_final = nom_2 or nom_1

            if not ced_final and not nom_final:
                continue
            filas_leidas += 1

            curso_hint = ""
            if idx_esp is not None and len(r) > idx_esp:
                curso_hint += f" {r[idx_esp]}"
            if idx_curso is not None and len(r) > idx_curso:
                curso_hint += f" {r[idx_curso]}"

            est_match = _buscar_est(ced_final, nom_final, curso_hint)
            if not est_match:
                etiqueta = f"{ced_final} - {nom_final}".strip(" -")
                if etiqueta and etiqueta not in no_encontrados:
                    no_encontrados.append(etiqueta)
                continue

            eid = est_match["id"]
            if eid not in notas_por_est:
                notas_por_est[eid] = {"est_info": est_match, "nota": nota_val}
            else:
                if modo_intentos == "last":
                    notas_por_est[eid]["nota"] = nota_val
                else:
                    if nota_val > notas_por_est[eid]["nota"]:
                        notas_por_est[eid]["nota"] = nota_val

    if not notas_por_est:
        return False, f"Se leyeron {filas_leidas} registros con nota, pero ninguno coincidio con estudiantes activos.", {
            "no_encontrados": no_encontrados[:15],
        }

    tit_2_norm = _norm_txt(titulo_2do)
    tit_3_norm = _norm_txt(titulo_3ro)
    col_por_curso = {}
    cursos_involucrados = {v["est_info"]["curso_id"] for v in notas_por_est.values() if v["est_info"]["curso_id"]}

    for cid in cursos_involucrados:
        mat_c = _construir_matriz_desglose(cid, insumo_key)
        c_nombre = mat_c["curso_sel"]["nombre"] if mat_c["curso_sel"] else ""
        c_norm = _norm_curso(c_nombre)
        es_2do = c_norm.startswith("2") or "2DO" in c_norm or "SEGUNDO" in c_norm
        es_3ro = c_norm.startswith("3") or "3RO" in c_norm or "3ERO" in c_norm or "TERCER" in c_norm

        objetivo = tit_2_norm if es_2do else (tit_3_norm if es_3ro else (tit_3_norm or tit_2_norm))
        if not objetivo:
            continue
        solo_cid = next((f.get("_solo_curso_id") for f in fuentes if f.get("_solo_curso_id")), "")
        if solo_cid and str(cid) != str(solo_cid):
            continue
        col_match = next((c["id"] for c in mat_c["columnas"] if _norm_txt(c["titulo"]) == objetivo), None)
        if col_match:
            col_por_curso[cid] = col_match

    actualizados = 0
    cursos_actualizados = set()
    sin_columna_en_curso = set()

    for eid, item in notas_por_est.items():
        est_info = item["est_info"]
        est_obj = est_info["obj"]
        cid = est_info["curso_id"]
        target_col_id = col_por_curso.get(cid)
        if not target_col_id:
            sin_columna_en_curso.add(est_info["curso_nombre"] or cid)
            continue

        nota_f = item["nota"]
        if str(target_col_id).startswith("SABANA_"):
            _sincronizar_promedio_sabana(est_obj.pk, insumo_key, nota_f, forzar=True)
            actualizados += 1
            cursos_actualizados.add(est_info["curso_nombre"])
        else:
            if _escribir_nota_en_columna_bd(modelos, est_obj, target_col_id, nota_f):
                actualizados += 1
                cursos_actualizados.add(est_info["curso_nombre"])

    for cid in cursos_involucrados:
        if cid not in col_por_curso:
            continue
        mat_upd = _construir_matriz_desglose(cid, insumo_key)
        for f in mat_upd["filas"]:
            if int(f["estudiante_id"]) in notas_por_est:
                _sincronizar_promedio_sabana(int(f["estudiante_id"]), insumo_key, f["promedio"], forzar=False)

    return True, f"Se subieron {actualizados} notas automaticamente a sus cursos.", {
        "actualizados": actualizados,
        "cursos_actualizados": sorted(cursos_actualizados),
        "sin_columna_en_curso": sorted(sin_columna_en_curso),
        "no_encontrados": no_encontrados[:15],
    }


def _crear_nueva_columna_actividad(curso_id, insumo_key, titulo_nuevo):
    modelos = _obtener_modelos_cursos()
    cursos = _listar_cursos(modelos)
    curso_sel = next((c for c in cursos if c["id"] == str(curso_id)), None)
    if not curso_sel:
        return False, "Curso no encontrado"

    titulo = str(titulo_nuevo or "").strip()
    if not titulo:
        return False, "Escribe un nombre para la actividad"

    c_obj = curso_sel["obj"]

    if insumo_key in ("EVALUACION", "EIS"):
        EvalModel = modelos.get("evaluacion")
        if EvalModel is None:
            return False, "Modelo Evaluacion no encontrado"
        tit_final = titulo if (insumo_key != "EIS" or _es_titulo_eis(titulo)) else f"{titulo} (EIS)"
        kwargs = {
            "titulo": tit_final,
            "curso": c_obj,
        }
        _rellenar_campos_requeridos(EvalModel, kwargs)
        EvalModel.objects.create(**kwargs)
        return True, "Evaluacion creada"
    else:
        TareaModel = modelos.get("tarea")
        if TareaModel is None:
            return False, "Modelo Tarea no encontrado"
        tipo_label_map = {
            "MATERIA": "MATERIA",
            "DEBERES": "DEBER",
            "TALLERES": "TALLER",
            "ACTUACION": "ACTUACION",
            "LECCION": "LECCION",
        }
        kwargs = {
            "titulo": titulo,
            "curso": c_obj,
            "tipo_tarea": tipo_label_map.get(insumo_key, insumo_key),
        }
        _rellenar_campos_requeridos(TareaModel, kwargs)
        TareaModel.objects.create(**kwargs)
        return True, "Actividad creada"


@csrf_exempt
def api_guardar_nota_desglose(request):
    if not _es_docente_autorizado(getattr(request, "user", None)):
        return JsonResponse({"ok": False, "error": "No autorizado"}, status=403)
    try:
        raw = request.body.decode("utf-8") if request.body else ""
        data = json.loads(raw) if raw.strip().startswith("{") else request.POST.dict()
    except Exception:
        data = {}

    accion = data.get("accion", "guardar_nota")
    curso_id = data.get("curso_id", "")
    insumo_key = str(data.get("insumo", "EVALUACION")).strip().upper()

    if accion == "crear_columna":
        ok, msg = _crear_nueva_columna_actividad(curso_id, insumo_key, data.get("titulo", ""))
        return JsonResponse({"ok": ok, "error": "" if ok else msg})

    if accion == "importar_notas":
        titulo_2do = data.get("titulo_2do", "")
        titulo_3ro = data.get("titulo_3ro", "")
        modo_intentos = data.get("modo_intentos", "max")
        archivos = data.get("archivos") or []
        texto_pegado = data.get("texto_pegado", "")

        fuentes = []
        for a in archivos:
            b64 = a.get("file_b64", "")
            if b64:
                try:
                    fuentes.append({
                        "filename": a.get("filename", "archivo.csv"),
                        "raw_bytes": base64.b64decode(b64),
                    })
                except Exception:
                    pass
        if str(texto_pegado or "").strip():
            fuentes.append({
                "filename": "pegado.tsv",
                "raw_bytes": str(texto_pegado).encode("utf-8"),
            })

        if not fuentes:
            return JsonResponse({"ok": False, "error": "Sube al menos un archivo (.csv o .xlsx) o pega las filas."}, status=400)

        if not str(titulo_2do or "").strip() and not str(titulo_3ro or "").strip():
            return JsonResponse(
                {"ok": False, "error": "Debes seleccionar el módulo exacto antes de importar el archivo Excel."},
                status=400,
            )
        solo_curso_id = data.get("solo_curso_id") or ""
        if solo_curso_id:
            fuentes = [{**f, "_solo_curso_id": str(solo_curso_id)} for f in fuentes]
        ok, msg, detalle = _importar_lote_sheets(
            insumo_key, titulo_2do, titulo_3ro, modo_intentos, fuentes
        )
        return JsonResponse({
            "ok": ok,
            "mensaje": msg,
            "error": "" if ok else msg,
            "detalle": detalle,
        })

    est_id = data.get("estudiante_id")
    col_id = data.get("col_id", "")
    col_titulo = data.get("col_titulo", "")
    nota_raw = str(data.get("nota", "")).strip()

    if nota_raw == "":
        nota_val = None
    else:
        try:
            nota_val = float(nota_raw.replace(",", "."))
        except Exception:
            return JsonResponse({"ok": False, "error": "Nota invalida"}, status=400)

    ok, msg, nuevo_prom = _guardar_celda_individual(
        curso_id, insumo_key, est_id, col_id, col_titulo, nota_val
    )
    if not ok:
        return JsonResponse({"ok": False, "error": msg}, status=400)

    return JsonResponse({
        "ok": True,
        "promedio": nuevo_prom,
        "promedio_str": f"{nuevo_prom:.2f}".replace(".", ","),
    })


def exportar_desglose_curso(request):
    if not _es_docente_autorizado(getattr(request, "user", None)):
        return HttpResponse("No autorizado", status=403)

    curso_id = request.GET.get("curso", "")
    insumo_key = str(request.GET.get("insumo", "EVALUACION")).strip().upper()
    matriz = _construir_matriz_desglose(curso_id, insumo_key)
    curso_nombre = matriz["curso_sel"]["nombre"] if matriz["curso_sel"] else "Curso"
    insumo_plain = next((i["plain"] for i in INSUMOS_CONFIG if i["key"] == insumo_key), insumo_key)
    safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", _norm_txt(f"{curso_nombre}_{insumo_key}"))

    try:
        import openpyxl
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = insumo_key[:30]

        thin = Side(border_style="thin", color="CBD5E1")
        border_cell = Border(left=thin, right=thin, top=thin, bottom=thin)

        max_c = max(4, 3 + len(matriz["columnas"]))
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max_c)
        ws["A1"] = 'UNIDAD EDUCATIVA TECNICA "DR. ENRIQUE NOBOA" - ASIGNATURA: MATEMATICA'
        ws["A1"].font = Font(bold=True, size=12, color="0F172A")
        ws["A1"].alignment = Alignment(horizontal="center")

        ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=max_c)
        ws["A2"] = f"Curso: {curso_nombre}  |  Insumo: {insumo_plain}  |  Docente: Msc. Edwin Lliguipuma"
        ws["A2"].font = Font(bold=True, size=10, color="1E3A8A")
        ws["A2"].alignment = Alignment(horizontal="center")

        headers = ["#", "APELLIDOS Y NOMBRES"] + [c["titulo"] for c in matriz["columnas"]] + ["PROMEDIO"]
        ws.append([])
        ws.append(headers)
        header_row = 4
        fill_hdr = PatternFill("solid", fgColor="0F172A")
        font_hdr = Font(bold=True, color="FFFFFF", size=10)
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=header_row, column=col_idx)
            cell.fill = fill_hdr
            cell.font = font_hdr
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = border_cell
        ws.row_dimensions[header_row].height = 30

        fill_green = PatternFill("solid", fgColor="DCFCE7")
        fill_yellow = PatternFill("solid", fgColor="FEF9C3")
        fill_red = PatternFill("solid", fgColor="FEE2E2")
        fill_gray = PatternFill("solid", fgColor="F1F5F9")

        for fila in matriz["filas"]:
            row_vals = [fila["num"], fila["nombre"]]
            for c in fila["celdas"]:
                row_vals.append(c["valor"] if c["valor"] is not None else "Sin rendir")
            row_vals.append(fila["promedio"])
            ws.append(row_vals)
            r_idx = ws.max_row

            for c_idx in range(1, len(headers) + 1):
                cell = ws.cell(row=r_idx, column=c_idx)
                cell.border = border_cell
                if c_idx == 2:
                    cell.alignment = Alignment(horizontal="left", vertical="center")
                    cell.font = Font(bold=True, size=10)
                else:
                    cell.alignment = Alignment(horizontal="center", vertical="center")
                    val_c = cell.value
                    if isinstance(val_c, (int, float)) and c_idx >= 3:
                        cell.number_format = "0.00"
                        cell.font = Font(bold=(c_idx == len(headers)), size=10)
                        if val_c >= 9.0:
                            cell.fill = fill_green
                        elif val_c >= 7.0:
                            cell.fill = fill_yellow
                        elif val_c > 0:
                            cell.fill = fill_red
                        else:
                            cell.fill = fill_gray
                    elif val_c == "Sin rendir":
                        cell.fill = fill_gray
                        cell.font = Font(italic=True, color="64748B", size=9)

        ws.column_dimensions["A"].width = 5
        ws.column_dimensions["B"].width = 38
        for idx_c in range(3, len(headers) + 1):
            col_letter = openpyxl.utils.get_column_letter(idx_c)
            ws.column_dimensions[col_letter].width = 18

        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        resp = HttpResponse(
            buf.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        resp["Content-Disposition"] = f'attachment; filename="Reporte_{safe_name}.xlsx"'
        return resp
    except Exception:
        buf = io.StringIO()
        buf.write("\ufeff")
        writer = csv.writer(buf, delimiter=";")
        writer.writerow(["#", "APELLIDOS Y NOMBRES"] + [c["titulo"] for c in matriz["columnas"]] + ["PROMEDIO"])
        for fila in matriz["filas"]:
            writer.writerow(
                [fila["num"], fila["nombre"]]
                + [c["valor"] if c["valor"] is not None else "Sin rendir" for c in fila["celdas"]]
                + [fila["promedio_str"]]
            )
        resp = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="Reporte_{safe_name}.csv"'
        return resp


def vista_desglose_insumos(request):
    if not _es_docente_autorizado(getattr(request, "user", None)):
        return HttpResponse("Acceso exclusivo para docentes.", status=403)

    url_panel = _obtener_url_panel_docente()
    try:
        curso_id = request.GET.get("curso", "")
        insumo_key = str(request.GET.get("insumo", "EVALUACION")).strip().upper()
        if insumo_key not in {i["key"] for i in INSUMOS_CONFIG}:
            insumo_key = "EVALUACION"

        matriz = _construir_matriz_desglose(curso_id, insumo_key)
        modelos = _obtener_modelos_cursos()
        titulos_2do, titulos_3ro = _listar_titulos_columnas_por_nivel(modelos, insumo_key)
    except Exception:
        err_txt = html_lib.escape(traceback.format_exc())
        return HttpResponse(
            f'<!DOCTYPE html><html><body style="background:#070b14;color:#f8fafc;font-family:sans-serif;padding:24px;">'
            f'<h2 style="color:#f87171;">Detalle tecnico al cargar desglose</h2>'
            f'<a href="{html_lib.escape(url_panel, quote=True)}" style="color:#38bdf8;font-weight:bold;">&larr; Volver a Sabana</a>'
            f'<pre style="background:#0f172a;padding:16px;border-radius:10px;overflow:auto;color:#fde047;margin-top:14px;">{err_txt}</pre>'
            f'</body></html>',
            status=200,
        )

    curso_sel_id = matriz["curso_sel"]["id"] if matriz["curso_sel"] else ""
    curso_sel_q = quote(str(curso_sel_id), safe="")
    curso_sel_nombre = matriz["curso_sel"]["nombre"] if matriz["curso_sel"] else "Sin cursos"
    curso_sel_esc = html_lib.escape(curso_sel_nombre, quote=True)
    insumo_label = next((i["label"] for i in INSUMOS_CONFIG if i["key"] == insumo_key), insumo_key)

    options_cursos = "".join(
        f'<option value="{html_lib.escape(str(c["id"]), quote=True)}" '
        f'{"selected" if str(c["id"]) == str(curso_sel_id) else ""}>'
        f'{html_lib.escape(str(c["nombre"]))}</option>'
        for c in matriz["cursos"]
    )
    options_2do = '<option value="">-- No subir 2do BGU --</option>' + "".join(
        f'<option value="{html_lib.escape(t, quote=True)}">{html_lib.escape(t)}</option>'
        for t in titulos_2do
    )
    options_3ro = '<option value="">-- No subir 3ro BGU --</option>' + "".join(
        f'<option value="{html_lib.escape(t, quote=True)}" '
        f'{"selected" if "MONOMIOS-1" in _norm_txt(t) else ""}>'
        f'{html_lib.escape(t)}</option>'
        for t in titulos_3ro
    )
    tabs_insumos = "".join(
        f'<a href="?curso={curso_sel_q}&insumo={ins["key"]}" '
        f'class="tab-insumo js-nav-desglose {"activo" if ins["key"] == insumo_key else ""}">{ins["label"]}</a>'
        for ins in INSUMOS_CONFIG
    )

    ths_cols = "".join(
        f'<th class="col-act" title="{html_lib.escape(c["titulo"], quote=True)}">{html_lib.escape(c["titulo"])}</th>'
        for c in matriz["columnas"]
    )

    trs_html = []
    for fila in matriz["filas"]:
        tds_celdas = []
        for c in fila["celdas"]:
            val = c["valor"]
            cls_color = "nota-sin"
            if val is not None:
                if val <= 0:
                    cls_color = "nota-cero"
                elif val < 7.0:
                    cls_color = "nota-baja"
                elif val < 9.0:
                    cls_color = "nota-media"
                else:
                    cls_color = "nota-excelente"
            tds_celdas.append(
                f'<td><input type="text" inputmode="decimal" class="inp-desglose {cls_color}" '
                f'data-est-id="{html_lib.escape(str(fila["estudiante_id"]), quote=True)}" '
                f'data-col-id="{html_lib.escape(str(c["col_id"]), quote=True)}" '
                f'data-col-titulo="{html_lib.escape(str(c["titulo"]), quote=True)}" '
                f'value="{html_lib.escape(str(c["valor_str"]), quote=True)}" '
                f'placeholder="-" readonly></td>'
            )
        prom = fila["promedio"]
        cls_prom = "prom-bajo" if prom < 7.0 else ("prom-medio" if prom < 9.0 else "prom-alto")
        trs_html.append(
            f'<tr data-row-est="{html_lib.escape(str(fila["estudiante_id"]), quote=True)}">'
            f'<td class="col-num">{fila["num"]}</td>'
            f'<td class="col-nom">{html_lib.escape(fila["nombre"])}</td>'
            f'{"".join(tds_celdas)}'
            f'<td class="col-prom"><span class="badge-prom {cls_prom}">{fila["promedio_str"]}</span></td>'
            f'</tr>'
        )

    cuerpo_tabla = "".join(trs_html) if trs_html else (
        f'<tr><td colspan="{3 + len(matriz["columnas"])}" style="text-align:center;padding:24px;color:#94a3b8;">'
        'No hay estudiantes activos registrados en este curso.</td></tr>'
    )

    aviso_sin_cols = ""
    if not matriz["columnas"]:
        aviso_sin_cols = (
            '<div class="aviso-vacio">'
            f'A&uacute;n no hay actividades ni m&oacute;dulos registrados en <strong>{insumo_label}</strong> para <strong>{curso_sel_esc}</strong>. '
            'Usa el bot&oacute;n <strong>+ Nueva Columna / Actividad</strong> para crear uno y empezar a calificar.'
            '</div>'
        )

    curso_id_js = json.dumps(str(curso_sel_id))

    html = f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Desglose por Insumo | {curso_sel_esc}</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 18px;
    background: #070b14; color: #f8fafc;
    font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
  }}
  .top-bar {{
    display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center;
    gap: 12px; background: #0f172a; border: 1px solid #1e293b;
    padding: 14px 18px; border-radius: 14px; margin-bottom: 14px;
  }}
  .titulo-box h1 {{ margin: 0; font-size: 18px; color: #38bdf8; }}
  .titulo-box p {{ margin: 3px 0 0 0; font-size: 12.5px; color: #94a3b8; }}
  .acciones-top {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }}
  .btn {{
    padding: 8px 14px; border-radius: 9px; font-weight: 700; font-size: 13px;
    border: 1px solid transparent; cursor: pointer; text-decoration: none;
    display: inline-flex; align-items: center; gap: 6px; transition: all 0.15s;
  }}
  .btn-volver {{ background: #1e293b; color: #e2e8f0; border-color: #334155; }}
  .btn-volver:hover {{ background: #334155; }}
  .btn-lock {{ background: rgba(245, 158, 11, 0.16); color: #fbbf24; border-color: rgba(245, 158, 11, 0.5); }}
  .btn-lock.abierto {{ background: rgba(16, 185, 129, 0.2); color: #6ee7b7; border-color: #10b981; }}
  .btn-nueva {{ background: #2563eb; color: #fff; }}
  .btn-import {{ background: #7c3aed; color: #fff; box-shadow: 0 0 0 2px rgba(167, 139, 250, 0.35); }}
  .btn-import:hover {{ background: #6d28d9; }}
  .btn-excel {{ background: #059669; color: #fff; }}
  .btn-print {{ background: #0284c7; color: #fff; }}
  .filtros-card {{
    background: #0f172a; border: 1px solid #1e293b; border-radius: 14px;
    padding: 14px 18px; margin-bottom: 14px;
  }}
  .fila-select {{
    display: flex; flex-wrap: wrap; gap: 14px; align-items: center; margin-bottom: 12px;
  }}
  .fila-select label {{ font-weight: 700; color: #38bdf8; font-size: 13px; }}
  .fila-select select, .fila-select input {{
    background: #020617; color: #f8fafc; border: 1px solid #334155;
    padding: 8px 12px; border-radius: 9px; font-size: 14px; font-weight: 600;
  }}
  .tabs-insumos {{ display: flex; flex-wrap: wrap; gap: 8px; }}
  .tab-insumo {{
    padding: 7px 13px; border-radius: 9px; font-size: 13px; font-weight: 700;
    text-decoration: none; color: #cbd5e1; background: #1e293b; border: 1px solid #334155;
    cursor: pointer;
  }}
  .tab-insumo:hover {{ background: #334155; color: #fff; }}
  .tab-insumo.activo {{
    background: #0284c7; color: #ffffff; border-color: #38bdf8;
  }}
  .aviso-vacio {{
    background: rgba(234, 179, 8, 0.14); border: 1px solid rgba(250, 204, 21, 0.45);
    color: #fde047; padding: 12px 16px; border-radius: 10px; margin-bottom: 14px; font-size: 13.5px;
  }}
  .tabla-wrap {{
    overflow-x: auto; background: #0f172a; border: 1px solid #1e293b; border-radius: 14px;
  }}
  table {{ width: 100%; border-collapse: collapse; }}
  thead th {{
    background: #020617; color: #38bdf8; font-size: 12px; text-transform: uppercase;
    padding: 10px 8px; border-bottom: 1px solid #1e293b; text-align: center;
  }}
  thead th.col-nom-h {{ text-align: left; min-width: 255px; }}
  thead th.col-act {{ min-width: 125px; max-width: 185px; line-height: 1.25; }}
  tbody tr {{ border-bottom: 1px solid #1e293b; }}
  tbody tr:hover {{ background: rgba(30, 41, 59, 0.45); }}
  tbody td {{ padding: 6px 8px; text-align: center; }}
  td.col-num {{ color: #64748b; font-weight: 700; font-size: 13px; width: 38px; }}
  td.col-nom {{
    text-align: left; font-size: 15px; font-weight: 700; color: #f8fafc;
    min-width: 255px; max-width: 295px; line-height: 1.18;
  }}
  .inp-desglose {{
    width: 64px; text-align: center; padding: 5px 4px; border-radius: 8px;
    font-weight: 700; font-size: 13.5px; border: 1px solid #334155;
    background: rgba(15, 23, 42, 0.65); color: #94a3b8; transition: all 0.15s;
  }}
  .inp-desglose[readonly] {{ cursor: not-allowed; }}
  .inp-desglose:not([readonly]):focus {{
    outline: none; border-color: #38bdf8 !important; background: #020617 !important;
    color: #fff !important; box-shadow: 0 0 0 2px rgba(56, 189, 248, 0.4);
  }}
  .inp-desglose.nota-sin, .inp-desglose.nota-cero {{
    background: rgba(15, 23, 42, 0.45); border-color: rgba(100, 116, 139, 0.28); color: #64748b;
  }}
  .inp-desglose.nota-baja {{
    background: rgba(244, 63, 94, 0.20); border-color: rgba(251, 113, 133, 0.62); color: #fda4af;
  }}
  .inp-desglose.nota-media {{
    background: rgba(234, 179, 8, 0.18); border-color: rgba(250, 204, 21, 0.60); color: #fde047;
  }}
  .inp-desglose.nota-excelente {{
    background: rgba(16, 185, 129, 0.22); border-color: rgba(52, 211, 153, 0.64); color: #6ee7b7;
  }}
  .badge-prom {{
    display: inline-block; min-width: 58px; padding: 5px 10px; border-radius: 999px;
    font-weight: 800; font-size: 13.5px;
  }}
  .prom-bajo {{ background: rgba(244, 63, 94, 0.22); color: #fda4af; border: 1px solid rgba(251, 113, 133, 0.5); }}
  .prom-medio {{ background: rgba(234, 179, 8, 0.20); color: #fde047; border: 1px solid rgba(250, 204, 21, 0.5); }}
  .prom-alto {{ background: rgba(16, 185, 129, 0.24); color: #6ee7b7; border: 1px solid rgba(52, 211, 153, 0.5); }}
  .estado-guardado {{ font-size: 12.5px; font-weight: 700; color: #34d399; }}
  .solo-impresion {{ display: none; }}

  .modal-bg {{
    display: none; position: fixed; inset: 0; background: rgba(2, 6, 23, 0.84);
    z-index: 9999; align-items: center; justify-content: center; padding: 16px;
  }}
  .modal-bg.abierto {{ display: flex; }}
  .modal-card {{
    background: #0f172a; border: 1px solid #334155; border-radius: 16px;
    width: 100%; max-width: 650px; padding: 20px 24px; color: #f8fafc;
    box-shadow: 0 20px 45px rgba(0, 0, 0, 0.65); max-height: 92vh; overflow-y: auto;
  }}
  .modal-card h2 {{ margin: 0 0 6px 0; font-size: 18px; color: #a78bfa; }}
  .modal-card p {{ margin: 0 0 14px 0; font-size: 13px; color: #cbd5e1; line-height: 1.45; }}
  .bloque-nivel {{
    background: #020617; border: 1px solid #1e293b; border-radius: 12px;
    padding: 12px 14px; margin-bottom: 12px;
  }}
  .bloque-nivel h3 {{ margin: 0 0 8px 0; font-size: 14px; color: #38bdf8; }}
  .campo-modal {{ margin-bottom: 10px; }}
  .campo-modal label {{ display: block; font-size: 12.5px; font-weight: 700; color: #cbd5e1; margin-bottom: 4px; }}
  .campo-modal select, .campo-modal input[type="file"], .campo-modal textarea {{
    width: 100%; background: #0f172a; color: #f8fafc; border: 1px solid #334155;
    border-radius: 9px; padding: 8px 10px; font-size: 13px;
  }}
  .modal-btns {{ display: flex; justify-content: flex-end; gap: 10px; margin-top: 14px; }}

  @media print {{
    body {{ background: #fff !important; color: #000 !important; padding: 0; }}
    .no-print {{ display: none !important; }}
    .solo-impresion {{ display: block !important; text-align: center; margin-bottom: 12px; }}
    .tabla-wrap {{ border: 1px solid #94a3b8; background: #fff; }}
    thead th {{ background: #e2e8f0 !important; color: #000 !important; border: 1px solid #94a3b8; }}
    tbody td, td.col-nom {{ color: #000 !important; border: 1px solid #cbd5e1; font-size: 11px; }}
    .inp-desglose {{ border: none !important; background: transparent !important; color: #000 !important; width: auto; }}
    .badge-prom {{ border: 1px solid #64748b; color: #000 !important; background: transparent !important; }}
  }}
</style>
</head>
<body>
  <div class="solo-impresion">
    <h2 style="margin:0;font-size:15px;">UNIDAD EDUCATIVA T&Eacute;CNICA &ldquo;DR. ENRIQUE NOBOA&rdquo;</h2>
    <p style="margin:2px 0;font-size:12px;"><strong>Asignatura:</strong> MATEM&Aacute;TICA &bull; <strong>Docente:</strong> Msc. Edwin Lliguipuma</p>
    <p style="margin:2px 0;font-size:12px;"><strong>Curso:</strong> {curso_sel_esc} &bull; <strong>Insumo:</strong> {insumo_label}</p>
  </div>

  <div class="top-bar no-print">
    <div class="titulo-box">
      <h1>&#128202; Desglose Detallado por Insumo y Curso</h1>
      <p>Visualiza cada m&oacute;dulo, asistencia o actividad en columnas, carga notas de 2dos y 3eros BGU y sincroniza con la S&aacute;bana.</p>
    </div>
    <div class="acciones-top">
      <span id="status-sync-desglose" class="estado-guardado">&#128994; Listo</span>
      <button type="button" id="btn-abrir-import-desglose" onclick="document.getElementById('modal-import-sheets').classList.add('abierto')" class="btn btn-import">&#128229; Cargar Notas (2dos y 3eros BGU)</button>
      <button type="button" id="btn-toggle-lock-desglose" class="btn btn-lock">&#128274; Edici&oacute;n bloqueada</button>
      <button type="button" id="btn-nueva-col-desglose" class="btn btn-nueva">+ Nueva Columna</button>
      <a href="/docente/desglose-insumos/exportar/?curso={curso_sel_q}&insumo={insumo_key}" class="btn btn-excel">&#128190; Excel</a>
      <button type="button" onclick="window.print()" class="btn btn-print">&#128424; Imprimir / PDF</button>
      <a href="{html_lib.escape(url_panel, quote=True)}" class="btn btn-volver">&larr; Volver a S&aacute;bana</a>
    </div>
  </div>

  <div class="filtros-card no-print">
    <div class="fila-select">
      <label for="sel-curso-desglose">CURSO:</label>
      <select id="sel-curso-desglose">
        {options_cursos}
      </select>
      <input type="text" id="buscar-est-desglose" placeholder="Buscar estudiante..." style="min-width:250px;">
    </div>
    <div class="tabs-insumos">
      {tabs_insumos}
    </div>
  </div>

  {aviso_sin_cols}

  <div class="tabla-wrap">
    <table id="tabla-desglose">
      <thead>
        <tr>
          <th>#</th>
          <th class="col-nom-h">APELLIDOS Y NOMBRES</th>
          {ths_cols}
          <th>PROMEDIO</th>
        </tr>
      </thead>
      <tbody>
        {cuerpo_tabla}
      </tbody>
    </table>
  </div>

  <div id="modal-import-sheets" class="modal-bg no-print">
    <div class="modal-card">
      <h2>&#128229; Cargar Evaluaciones de 2dos y 3eros BGU</h2>
      <p>Sube los archivos descargados de Google Sheets (<code>ACTIV-3ERO BGU</code> y <code>actividades-2do-BGU</code>). El sistema reconoce autom&aacute;ticamente a cada estudiante, convierte las notas de <strong>/20 a /10</strong> en 2do BGU y las coloca en su curso y paralelo exacto.</p>

      <div class="bloque-nivel">
        <h3>&#128313; 3RO BGU (Contabilidad e Inform&aacute;tica A, B, C)</h3>
        <div class="campo-modal">
          <label for="imp-col-3ro">Evaluaci&oacute;n de 3ro BGU donde se guardar&aacute;n:</label>
          <select id="imp-col-3ro">
            {options_3ro}
          </select>
        </div>
        <div class="campo-modal" style="margin-bottom:0;">
          <label for="imp-file-3ro">Archivo de Google Sheets de 3ro BGU (.csv o .xlsx):</label>
          <input type="file" id="imp-file-3ro" accept=".csv,.xlsx,.txt,.tsv">
        </div>
      </div>

      <div class="bloque-nivel">
        <h3>&#128312; 2DO BGU (Contabilidad e Inform&aacute;tica A, B, C &mdash; convierte /20 a /10 autom&aacute;tico)</h3>
        <div class="campo-modal">
          <label for="imp-col-2do">Evaluaci&oacute;n de 2do BGU donde se guardar&aacute;n:</label>
          <select id="imp-col-2do">
            {options_2do}
          </select>
        </div>
        <div class="campo-modal" style="margin-bottom:0;">
          <label for="imp-file-2do">Archivo de Google Sheets de 2do BGU (.csv o .xlsx):</label>
          <input type="file" id="imp-file-2do" accept=".csv,.xlsx,.txt,.tsv">
        </div>
      </div>

      <div class="campo-modal">
        <div class="campo-modal" style="background:#fef3c7;border:1px solid #f59e0b;padding:8px 10px;border-radius:6px;">
          <label style="display:flex;align-items:center;gap:8px;color:#92400e;font-weight:700;cursor:pointer;margin:0;">
            <input type="checkbox" id="imp-solo-curso-actual">
            Importar &uacute;nicamente en el curso/paralelo seleccionado arriba (evita llenar otros paralelos)
          </label>
        </div>
        <label for="imp-modo">Si un estudiante rindi&oacute; varias veces:</label>
        <select id="imp-modo">
          <option value="max" selected>Guardar su nota m&aacute;s alta (Recomendado)</option>
          <option value="last">Guardar su &uacute;ltimo intento</option>
        </select>
      </div>

      <div class="campo-modal">
        <label for="imp-texto">Opcional: pegar filas copiadas directo de Google Sheets (Ctrl+V):</label>
        <textarea id="imp-texto" rows="3" placeholder="Pega aqui si copiaste filas directo de la hoja..."></textarea>
      </div>

      <div class="modal-btns">
        <button type="button" id="btn-cerrar-import" onclick="document.getElementById('modal-import-sheets').classList.remove('abierto')" class="btn btn-volver">Cancelar</button>
        <button type="button" id="btn-procesar-import" class="btn btn-import">&#9989; Subir y Repartir Notas Autom&aacute;tico</button>
      </div>
    </div>
  </div>

<script>
(function() {{
  const CURSO_ID = {curso_id_js};
  const INSUMO_KEY = "{insumo_key}";
  let edicionActiva = false;

  document.querySelectorAll("select[id^='imp-']").forEach(function(el) {{
    if (el.id === "imp-modo") return;
    if (!Array.from(el.options).some(o => o.value === "")) {{
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = "-- Selecciona el módulo exacto --";
      opt.selected = true;
      el.insertBefore(opt, el.firstChild);
      el.value = "";
    }}
  }});
  const btnLock = document.getElementById("btn-toggle-lock-desglose");
  const inputs = Array.from(document.querySelectorAll(".inp-desglose"));
  const statusEl = document.getElementById("status-sync-desglose");
  const selCurso = document.getElementById("sel-curso-desglose");

  function setStatus(txt, color) {{
    if (!statusEl) return;
    statusEl.textContent = txt;
    statusEl.style.color = color || "#34d399";
  }}

  if (selCurso) {{
    selCurso.addEventListener("change", function() {{
      setStatus("Cargando curso...", "#fbbf24");
      window.location.href = "?curso=" + encodeURIComponent(this.value) + "&insumo=" + INSUMO_KEY;
    }});
  }}

  document.querySelectorAll(".js-nav-desglose").forEach(a => {{
    a.addEventListener("click", function() {{
      setStatus("Cargando insumo...", "#fbbf24");
    }});
  }});

  function colorearInput(inp) {{
    const raw = String(inp.value || "").trim();
    inp.classList.remove("nota-sin", "nota-cero", "nota-baja", "nota-media", "nota-excelente");
    if (raw === "") {{
      inp.classList.add("nota-sin");
      return;
    }}
    const v = parseFloat(raw.replace(",", "."));
    if (isNaN(v) || v <= 0) inp.classList.add("nota-cero");
    else if (v < 7.0) inp.classList.add("nota-baja");
    else if (v < 9.0) inp.classList.add("nota-media");
    else inp.classList.add("nota-excelente");
  }}

  if (btnLock) {{
    btnLock.addEventListener("click", function() {{
      edicionActiva = !edicionActiva;
      inputs.forEach(inp => {{
        if (edicionActiva) inp.removeAttribute("readonly");
        else inp.setAttribute("readonly", "readonly");
      }});
      if (edicionActiva) {{
        btnLock.classList.add("abierto");
        btnLock.innerHTML = "&#128275; Edici&oacute;n ACTIVA";
      }} else {{
        btnLock.classList.remove("abierto");
        btnLock.innerHTML = "&#128274; Edici&oacute;n bloqueada";
      }}
    }});
  }}

  async function guardarCelda(inp) {{
    const estId = inp.dataset.estId;
    const colId = inp.dataset.colId;
    const colTitulo = inp.dataset.colTitulo;
    let raw = String(inp.value || "").trim().replace(",", ".");
    if (raw !== "") {{
      let num = parseFloat(raw);
      if (isNaN(num)) {{
        inp.value = inp.dataset.prevVal || "";
        colorearInput(inp);
        return;
      }}
      num = Math.max(0, Math.min(10, Math.round(num * 100) / 100));
      raw = String(num);
      inp.value = raw;
    }}
    if (raw === (inp.dataset.prevVal || "")) return;
    inp.dataset.prevVal = raw;
    colorearInput(inp);
    setStatus("Guardando...", "#fbbf24");

    try {{
      const resp = await fetch("/docente/desglose-insumos/guardar/", {{
        method: "POST",
        headers: {{ "Content-Type": "application/json" }},
        body: JSON.stringify({{
          accion: "guardar_nota",
          curso_id: CURSO_ID,
          insumo: INSUMO_KEY,
          estudiante_id: estId,
          col_id: colId,
          col_titulo: colTitulo,
          nota: raw
        }})
      }});
      const data = await resp.json();
      if (data && data.ok) {{
        const tr = inp.closest("tr");
        const badge = tr ? tr.querySelector(".badge-prom") : null;
        if (badge) {{
          badge.textContent = data.promedio_str;
          badge.classList.remove("prom-bajo", "prom-medio", "prom-alto");
          if (data.promedio < 7.0) badge.classList.add("prom-bajo");
          else if (data.promedio < 9.0) badge.classList.add("prom-medio");
          else badge.classList.add("prom-alto");
        }}
        setStatus("Guardado y sincronizado", "#34d399");
      }} else {{
        setStatus("Error al guardar", "#f87171");
      }}
    }} catch (e) {{
      setStatus("Sin conexion", "#f87171");
    }}
  }}

  inputs.forEach(inp => {{
    inp.dataset.prevVal = inp.value || "";
    inp.addEventListener("focus", function() {{
      if (!edicionActiva) return;
      this.select();
    }});
    inp.addEventListener("input", function() {{ colorearInput(this); }});
    inp.addEventListener("change", function() {{ if (edicionActiva) guardarCelda(this); }});
    inp.addEventListener("blur", function() {{ if (edicionActiva) guardarCelda(this); }});
    inp.addEventListener("keydown", function(e) {{
      if (!edicionActiva) return;
      const td = this.closest("td");
      const tr = this.closest("tr");
      if (!td || !tr) return;
      const colIdx = Array.from(tr.children).indexOf(td);
      if (e.key === "Enter" || e.key === "ArrowDown") {{
        e.preventDefault();
        guardarCelda(this);
        let nextTr = tr.nextElementSibling;
        while (nextTr && nextTr.style.display === "none") nextTr = nextTr.nextElementSibling;
        const nextInp = nextTr && nextTr.children[colIdx] ? nextTr.children[colIdx].querySelector(".inp-desglose") : null;
        if (nextInp) nextInp.focus();
      }} else if (e.key === "ArrowUp") {{
        e.preventDefault();
        guardarCelda(this);
        let prevTr = tr.previousElementSibling;
        while (prevTr && prevTr.style.display === "none") prevTr = prevTr.previousElementSibling;
        const prevInp = prevTr && prevTr.children[colIdx] ? prevTr.children[colIdx].querySelector(".inp-desglose") : null;
        if (prevInp) prevInp.focus();
      }}
    }});
  }});

  const inpBuscar = document.getElementById("buscar-est-desglose");
  if (inpBuscar) {{
    inpBuscar.addEventListener("input", function() {{
      const q = this.value.trim().toUpperCase();
      document.querySelectorAll("#tabla-desglose tbody tr").forEach(tr => {{
        const nom = (tr.querySelector(".col-nom")?.textContent || "").toUpperCase();
        tr.style.display = (!q || nom.includes(q)) ? "" : "none";
      }});
    }});
  }}

  const btnNueva = document.getElementById("btn-nueva-col-desglose");
  if (btnNueva) {{
    btnNueva.addEventListener("click", async function() {{
      const titulo = window.prompt("Nombre de la nueva actividad o modulo para este curso:");
      if (!titulo || !titulo.trim()) return;
      setStatus("Creando columna...", "#fbbf24");
      try {{
        const resp = await fetch("/docente/desglose-insumos/guardar/", {{
          method: "POST",
          headers: {{ "Content-Type": "application/json" }},
          body: JSON.stringify({{
            accion: "crear_columna",
            curso_id: CURSO_ID,
            insumo: INSUMO_KEY,
            titulo: titulo.trim()
          }})
        }});
        const data = await resp.json();
        if (data && data.ok) {{
          window.location.reload();
        }} else {{
          alert(data.error || "No se pudo crear la actividad.");
        }}
      }} catch (e) {{
        alert("Error de conexion al crear la columna.");
      }}
    }});
  }}

  const modalImp = document.getElementById("modal-import-sheets");
  const btnAbrirImp = document.getElementById("btn-abrir-import-desglose");
  const btnCerrarImp = document.getElementById("btn-cerrar-import");
  const btnProcImp = document.getElementById("btn-procesar-import");

  if (btnAbrirImp && modalImp) {{
    btnAbrirImp.addEventListener("click", () => modalImp.classList.add("abierto"));
  }}
  if (btnCerrarImp && modalImp) {{
    btnCerrarImp.addEventListener("click", () => modalImp.classList.remove("abierto"));
  }}

  function leerArchivoB64(fileObj) {{
    return new Promise((resolve) => {{
      if (!fileObj) return resolve(null);
      const reader = new FileReader();
      reader.onload = () => {{
        const res = String(reader.result || "");
        const idx = res.indexOf(",");
        resolve({{
          filename: fileObj.name,
          file_b64: idx >= 0 ? res.slice(idx + 1) : ""
        }});
      }};
      reader.readAsDataURL(fileObj);
    }});
  }}

  if (btnProcImp) {{
    btnProcImp.addEventListener("click", async function() {{
      const titulo3ro = document.getElementById("imp-col-3ro").value;
      const titulo2do = document.getElementById("imp-col-2do").value;
      const modo = document.getElementById("imp-modo").value;
      const f3Input = document.getElementById("imp-file-3ro");
      const f2Input = document.getElementById("imp-file-2do");
      const textoPegado = document.getElementById("imp-texto").value;

      const f3Obj = f3Input && f3Input.files && f3Input.files[0] ? f3Input.files[0] : null;
      const f2Obj = f2Input && f2Input.files && f2Input.files[0] ? f2Input.files[0] : null;

      if (!titulo3ro && !titulo2do) {{
        alert("Selecciona al menos una evaluacion (de 3ro BGU o de 2do BGU).");
        return;
      }}
      if (!f3Obj && !f2Obj && !textoPegado.trim()) {{
        alert("Sube el archivo de 3ro BGU, el de 2do BGU, o pega las filas.");
        return;
      }}

      if (f3Obj && !titulo3ro) {{
            setStatus("Selecciona el módulo exacto de 3ro BGU antes de subir.", "#f87171");
        return;
      }}
        if (f2Obj && !titulo2do) {{
            setStatus("Selecciona el módulo exacto de 2do BGU antes de subir.", "#f87171");
        return;
      }}
        if (!titulo3ro && !titulo2do) {{
        setStatus("Selecciona al menos un módulo exacto antes de importar.", "#f87171");
        return;
      }}
        btnProcImp.disabled = true;
      btnProcImp.textContent = "Subiendo y repartiendo notas...";
      setStatus("Subiendo notas...", "#fbbf24");

      const archivos = [];
      const a3 = await leerArchivoB64(f3Obj);
      if (a3) archivos.push(a3);
      const a2 = await leerArchivoB64(f2Obj);
      if (a2) archivos.push(a2);

      try {{
        const resp = await fetch("/docente/desglose-insumos/guardar/", {{
          method: "POST",
          headers: {{ "Content-Type": "application/json" }},
          body: JSON.stringify({{
            accion: "importar_notas",
            curso_id: CURSO_ID,
            insumo: INSUMO_KEY,
            titulo_3ro: titulo3ro,
            titulo_2do: titulo2do,
            solo_curso_id: (document.getElementById("imp-solo-curso-actual") && document.getElementById("imp-solo-curso-actual").checked) ? CURSO_ID : "", 
            modo_intentos: modo,
            archivos: archivos,
            texto_pegado: textoPegado
          }})
        }});
        const data = await resp.json();
        if (data && data.ok) {{
          const det = data.detalle || {{}};
          const NL = String.fromCharCode(10);
          const cursosTxt = (det.cursos_actualizados || []).join(NL + "- ");
          const noEnc = (det.no_encontrados || []);
          let resumen = data.mensaje;
          if (cursosTxt) resumen += NL + NL + "Cursos actualizados:" + NL + "- " + cursosTxt;
          if (noEnc.length > 0) resumen += NL + NL + "Nombres no encontrados (" + noEnc.length + "):" + NL + noEnc.slice(0, 8).join(NL);
          alert(resumen);
          window.location.reload();
        }} else {{
          alert(data.error || "No se pudieron subir las notas.");
          btnProcImp.disabled = false;
          btnProcImp.innerHTML = "&#9989; Subir y Repartir Notas Autom&aacute;tico";
        }}
      }} catch (e) {{
        alert("Error de conexion al subir.");
        btnProcImp.disabled = false;
        btnProcImp.innerHTML = "&#9989; Subir y Repartir Notas Autom&aacute;tico";
      }}
    }});
  }}
}})();
</script>
</body>
</html>"""
    return HttpResponse(html)

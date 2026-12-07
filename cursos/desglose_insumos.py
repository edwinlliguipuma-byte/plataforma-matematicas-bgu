import csv
import html as html_lib
import io
import json
import re
import traceback
import unicodedata
from urllib.parse import quote

from django.apps import apps
from django.db.models import Q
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


def _get_field_names(model):
    if not model:
        return set()
    return {f.name for f in model._meta.get_fields() if hasattr(f, "attname")}


def _fk_field_to(model, target_model):
    if not model or not target_model:
        return None
    for f in model._meta.get_fields():
        if getattr(f, "many_to_one", False) and getattr(f, "related_model", None) == target_model:
            return f.name
    return None


def _m2m_field_to(model, target_model):
    if not model or not target_model:
        return None
    for f in model._meta.get_fields():
        if getattr(f, "many_to_many", False) and getattr(f, "related_model", None) == target_model:
            return f.name
    return None


def _find_score_field(model):
    fnames = _get_field_names(model)
    for p in ("nota", "nota_obtenida", "calificacion", "puntaje", "valor", "score"):
        if p in fnames:
            return p
    if model:
        for f in model._meta.get_fields():
            internal = getattr(f, "get_internal_type", lambda: "")()
            if internal in ("DecimalField", "FloatField") and not getattr(f, "primary_key", False):
                return f.name
    return None


def _find_title_field(model):
    fnames = _get_field_names(model)
    for p in ("titulo", "tema", "nombre", "evaluacion", "evaluacion_online", "actividad", "descripcion"):
        if p in fnames:
            f = model._meta.get_field(p)
            if not getattr(f, "is_relation", False):
                return p
    if model:
        for f in model._meta.get_fields():
            internal = getattr(f, "get_internal_type", lambda: "")()
            if (
                internal in ("CharField", "TextField")
                and not getattr(f, "primary_key", False)
                and f.name not in ("cedula", "estado", "tipo", "categoria", "curso", "insumo")
            ):
                return f.name
    return None


def _find_tipo_field(model):
    fnames = _get_field_names(model)
    for p in ("tipo", "insumo", "categoria", "tipo_actividad", "tipo_tarea", "componente"):
        if p in fnames:
            return p
    return None


def _obtener_modelos_cursos():
    modelos = {"modulos_ia": [], "otros_modelos": []}
    try:
        app_models = list(apps.get_app_config("cursos").get_models())
    except Exception:
        app_models = []

    modelos["otros_modelos"] = app_models

    for m in app_models:
        mname = m.__name__.lower()
        if "estudiante" in mname or "alumno" in mname:
            modelos["estudiante"] = m
        elif mname in ("curso", "cursomateria", "paralelo"):
            modelos.setdefault("curso", m)
        elif "evaluaciononline" in mname or "resultadoevaluacion" in mname:
            modelos["eval_online"] = m
        elif "moduloia" in mname or "evaluacionia" in mname:
            modelos["modulos_ia"].append(m)
        elif "notatarea" in mname or "entregatarea" in mname or "calificaciontarea" in mname or "notaactividad" in mname:
            modelos["nota_tarea"] = m
        elif "tarea" in mname or "actividad" in mname:
            modelos.setdefault("tarea", m)

    EstModel = modelos.get("estudiante")
    if EstModel is not None and "curso" in _get_field_names(EstModel):
        f_curso = EstModel._meta.get_field("curso")
        if getattr(f_curso, "is_relation", False) and getattr(f_curso, "related_model", None):
            modelos["curso"] = f_curso.related_model

    if EstModel is not None:
        for m in app_models:
            fk_e = _fk_field_to(m, EstModel)
            sc_f = _find_score_field(m)
            if not fk_e or not sc_f:
                continue
            mname = m.__name__.lower()
            if "eval" in mname or "modulo" in mname or "prueba" in mname:
                modelos.setdefault("eval_online", m)
            else:
                parent_act = None
                for f in m._meta.get_fields():
                    if getattr(f, "many_to_one", False):
                        rel_m = getattr(f, "related_model", None)
                        if rel_m and rel_m != EstModel and rel_m != modelos.get("curso"):
                            parent_act = rel_m
                            break
                if parent_act is not None:
                    modelos.setdefault("nota_tarea", m)
                    modelos.setdefault("tarea", parent_act)

    return modelos


def _listar_cursos(modelos):
    EstModel = modelos.get("estudiante")
    CursoModel = modelos.get("curso")
    cursos = []
    if CursoModel is not None:
        for c in CursoModel.objects.all():
            cursos.append({"id": str(c.pk), "nombre": str(c), "obj": c})
    elif EstModel is not None:
        fnames = _get_field_names(EstModel)
        if "curso" in fnames:
            f_curso = EstModel._meta.get_field("curso")
            if getattr(f_curso, "is_relation", False) and getattr(f_curso, "related_model", None):
                RelCurso = f_curso.related_model
                for c in RelCurso.objects.all():
                    cursos.append({"id": str(c.pk), "nombre": str(c), "obj": c})
            else:
                vals = (
                    EstModel.objects.exclude(curso__isnull=True)
                    .values_list("curso", flat=True)
                    .distinct()
                )
                seen = set()
                for v in vals:
                    s = str(v or "").strip()
                    if s and s not in seen:
                        seen.add(s)
                        cursos.append({"id": s, "nombre": s, "obj": s})
    cursos.sort(key=lambda x: _norm_curso(x["nombre"]))
    return cursos


def _extraer_nombre_estudiante(est_obj):
    for k in ("apellidos_nombres", "nombre_completo", "nombres_completos", "nombre"):
        val = getattr(est_obj, k, None)
        if val and str(val).strip() and not str(val).strip().lower().startswith("estudiante "):
            return str(val).strip()

    ap = str(getattr(est_obj, "apellidos", "") or getattr(est_obj, "apellido", "") or "").strip()
    nom = str(getattr(est_obj, "nombres", "") or "").strip()
    if ap or nom:
        return f"{ap} {nom}".strip()

    user_obj = getattr(est_obj, "user", None) or getattr(est_obj, "usuario", None)
    if user_obj is not None:
        u_last = str(getattr(user_obj, "last_name", "") or "").strip()
        u_first = str(getattr(user_obj, "first_name", "") or "").strip()
        if u_last or u_first:
            return f"{u_last} {u_first}".strip()
        u_name = str(getattr(user_obj, "username", "") or "").strip()
        if u_name:
            return u_name

    s_obj = str(est_obj).strip()
    if s_obj and s_obj != f"{est_obj.__class__.__name__} object ({est_obj.pk})":
        return s_obj

    return f"Estudiante {est_obj.pk}"


def _estudiantes_de_curso(modelos, curso_info):
    EstModel = modelos.get("estudiante")
    if EstModel is None or not curso_info:
        return []
    fnames = _get_field_names(EstModel)
    c_obj = curso_info.get("obj")
    cid = curso_info.get("id")

    qs = EstModel.objects.all()
    if "user" in fnames:
        qs = qs.select_related("user")
    elif "usuario" in fnames:
        qs = qs.select_related("usuario")

    if hasattr(c_obj, "pk"):
        qs = qs.filter(curso=c_obj)
    elif "curso" in fnames:
        qs = qs.filter(curso=cid)

    activos = []
    for est_obj in qs:
        if any(bool(getattr(est_obj, flag, False)) for flag in ("retirado", "es_retirado", "esta_retirado", "inactivo")):
            continue
        if "RETIRAD" in _norm_txt(getattr(est_obj, "estado", "")):
            continue

        nombre = _extraer_nombre_estudiante(est_obj)
        cedula = str(getattr(est_obj, "cedula", "") or getattr(est_obj, "identificacion", "") or "").strip()
        activos.append({"id": est_obj.pk, "nombre": nombre, "cedula": cedula})

    activos.sort(key=lambda x: _norm_txt(x["nombre"]))
    return activos


INSUMOS_CONFIG = [
    {"key": "EVALUACION", "label": "Evaluaciones Online / M&oacute;dulos IA", "plain": "Evaluaciones Online / Modulos IA"},
    {"key": "LECCION", "label": "Lecci&oacute;n / Pizarra", "plain": "Leccion / Pizarra"},
    {"key": "ACTUACION", "label": "Actuaci&oacute;n en Clase", "plain": "Actuacion en Clase"},
    {"key": "MATERIA", "label": "Materia / Cuaderno", "plain": "Materia / Cuaderno"},
    {"key": "DEBERES", "label": "Deberes", "plain": "Deberes"},
    {"key": "TALLERES", "label": "Talleres", "plain": "Talleres"},
]


def _coincide_tipo_tarea(tipo_raw, insumo_key):
    t = _norm_txt(tipo_raw)
    if insumo_key == "MATERIA":
        return "MATERIA" in t or "CUADERNO" in t
    if insumo_key == "DEBERES":
        return "DEBER" in t or (
            "TAREA" in t and not any(k in t for k in ("MATERIA", "TALLER", "ACTUACION", "LECCION", "PIZARRA", "EVAL"))
        )
    if insumo_key == "TALLERES":
        return "TALLER" in t
    if insumo_key == "ACTUACION":
        return "ACTUACION" in t or "PARTICIPACION" in t
    if insumo_key == "LECCION":
        return "LECCION" in t or "PIZARRA" in t or "PRUEBA" in t
    return False


def _es_exclusivo_cabrera_nee2_txt(titulo):
    t = _norm_txt(titulo)
    return any(k in t for k in ("CABRERA", "NEE2", "NEE 2", "NEE-2", "DOUGLAS"))


def _pertenece_a_curso_texto(curso_reg, titulo_reg, curso_sel_nombre, todos_cursos_nombres):
    target_norm = _norm_curso(curso_sel_nombre)
    if not target_norm:
        return True

    c_reg_norm = _norm_curso(curso_reg)
    if c_reg_norm:
        if c_reg_norm == target_norm:
            return True
        otros_norm = [_norm_curso(o) for o in todos_cursos_nombres if _norm_curso(o) != target_norm]
        if target_norm in c_reg_norm and not any(o and o in c_reg_norm for o in otros_norm):
            return True
        return False

    t_norm = _norm_curso(titulo_reg)
    if not t_norm:
        return False
    otros_norm = [_norm_curso(o) for o in todos_cursos_nombres if _norm_curso(o) != target_norm]
    for otro in otros_norm:
        if otro and otro in t_norm and target_norm not in t_norm:
            return False
    return True


def _filtrar_qs_por_curso(qs, model, curso_sel, CursoModel):
    c_obj = curso_sel.get("obj")
    fk_curso = _fk_field_to(model, CursoModel)
    m2m_curso = _m2m_field_to(model, CursoModel)

    if fk_curso and hasattr(c_obj, "pk"):
        return qs.filter(**{fk_curso: c_obj}), True
    if m2m_curso and hasattr(c_obj, "pk"):
        return qs.filter(Q(**{m2m_curso: c_obj}) | Q(**{f"{m2m_curso}__isnull": True})).distinct(), False
    return qs, False


def _obtener_notas_sabana_fallback(est_ids, insumo_key):
    notas_est = {}
    if not est_ids:
        return notas_est
    try:
        import cursos.tercer_trimestre as _t3
        if hasattr(_t3, "obtener_notas_manuales_t3"):
            mapa = _t3.obtener_notas_manuales_t3(est_ids) or {}
            key_candidates = {
                "MATERIA": ("MATERIA", "CUADERNO"),
                "DEBERES": ("DEBER", "DEBERES"),
                "TALLERES": ("TALLER", "TALLERES"),
                "ACTUACION": ("ACTUACION",),
                "LECCION": ("LECCION", "PIZARRA"),
                "EVALUACION": ("EVAL", "EVALUACION"),
            }.get(insumo_key, (insumo_key,))

            for eid in est_ids:
                row = mapa.get(eid) or mapa.get(str(eid)) or {}
                if not isinstance(row, dict):
                    continue
                for kc in key_candidates:
                    if kc in row and row[kc] is not None and str(row[kc]).strip() != "":
                        try:
                            notas_est[eid] = round(float(row[kc]), 2)
                            break
                        except Exception:
                            pass
    except Exception:
        pass
    return notas_est


def _construir_matriz_desglose(curso_id, insumo_key):
    modelos = _obtener_modelos_cursos()
    cursos = _listar_cursos(modelos)
    if not cursos:
        return {"cursos": [], "curso_sel": None, "insumo_sel": insumo_key, "columnas": [], "filas": []}

    curso_sel = next((c for c in cursos if c["id"] == str(curso_id)), cursos[0])
    todos_cursos_nombres = [c["nombre"] for c in cursos]
    estudiantes = _estudiantes_de_curso(modelos, curso_sel)
    est_ids = [e["id"] for e in estudiantes]

    columnas = []
    notas_map = {}
    CursoModel = modelos.get("curso")
    EstModel = modelos.get("estudiante")

    if insumo_key == "EVALUACION":
        EvalOnline = modelos.get("eval_online")
        modulos_models = modelos.get("modulos_ia", [])
        cols_by_key = {}

        for MModel in modulos_models:
            t_field = _find_title_field(MModel)
            if not t_field:
                continue
            fnames_m = _get_field_names(MModel)
            wanted_m = ["pk", t_field]
            has_text_curso = False
            if "curso" in fnames_m:
                f_c = MModel._meta.get_field("curso")
                if not getattr(f_c, "is_relation", False):
                    wanted_m.append("curso")
                    has_text_curso = True

            qs_m, ya_filtrado = _filtrar_qs_por_curso(MModel.objects.all(), MModel, curso_sel, CursoModel)
            for row_m in qs_m.values(*wanted_m):
                tit = str(row_m.get(t_field) or "").strip()
                if not tit or _es_exclusivo_cabrera_nee2_txt(tit):
                    continue
                if not ya_filtrado:
                    c_txt = row_m.get("curso", "") if has_text_curso else ""
                    if not _pertenece_a_curso_texto(c_txt, tit, curso_sel["nombre"], todos_cursos_nombres):
                        continue
                t_norm = _norm_txt(tit)
                if t_norm not in cols_by_key:
                    cols_by_key[t_norm] = {
                        "id": f"MOD_{MModel.__name__}_{row_m['pk']}",
                        "titulo": tit,
                    }

        if EvalOnline is not None and est_ids:
            fk_est = _fk_field_to(EvalOnline, EstModel) or "estudiante"
            score_f = _find_score_field(EvalOnline) or "nota"
            title_f = _find_title_field(EvalOnline)
            fnames_eo = _get_field_names(EvalOnline)

            fk_mod_field = None
            m_tf = None
            for MModel in modulos_models:
                fk_cand = _fk_field_to(EvalOnline, MModel)
                if fk_cand:
                    fk_mod_field = fk_cand
                    m_tf = _find_title_field(MModel)
                    break

            wanted_eo = [f"{fk_est}_id", score_f]
            if title_f and title_f in fnames_eo and title_f not in wanted_eo:
                wanted_eo.append(title_f)
            if fk_mod_field and m_tf:
                wanted_eo.append(f"{fk_mod_field}__{m_tf}")

            qs_eo = EvalOnline.objects.filter(**{f"{fk_est}_id__in": est_ids}).values(*wanted_eo)
            for row_eo in qs_eo:
                eid = row_eo.get(f"{fk_est}_id")
                if eid is None:
                    continue
                tit = ""
                if fk_mod_field and m_tf:
                    tit = str(row_eo.get(f"{fk_mod_field}__{m_tf}") or "").strip()
                if not tit and title_f:
                    tit = str(row_eo.get(title_f) or "").strip()
                if not tit or _es_exclusivo_cabrera_nee2_txt(tit):
                    continue
                if not _pertenece_a_curso_texto("", tit, curso_sel["nombre"], todos_cursos_nombres):
                    continue

                t_norm = _norm_txt(tit)
                if t_norm not in cols_by_key:
                    cols_by_key[t_norm] = {
                        "id": f"EO_TXT_{abs(hash(t_norm))}",
                        "titulo": tit,
                    }
                col_id = cols_by_key[t_norm]["id"]
                val_raw = row_eo.get(score_f)
                if val_raw is not None:
                    try:
                        val_f = round(float(val_raw), 2)
                        prev = notas_map.get((eid, col_id))
                        if prev is None or val_f > prev:
                            notas_map[(eid, col_id)] = val_f
                    except Exception:
                        pass

        columnas = list(cols_by_key.values())

    else:
        TareaModel = modelos.get("tarea")
        NotaTareaModel = modelos.get("nota_tarea")

        if TareaModel is not None:
            t_field = _find_title_field(TareaModel) or "titulo"
            tipo_f = _find_tipo_field(TareaModel)
            fnames_t = _get_field_names(TareaModel)

            wanted_t = ["pk", t_field]
            if tipo_f and tipo_f in fnames_t and tipo_f not in wanted_t:
                wanted_t.append(tipo_f)
            has_text_curso = False
            if "curso" in fnames_t:
                f_c = TareaModel._meta.get_field("curso")
                if not getattr(f_c, "is_relation", False):
                    wanted_t.append("curso")
                    has_text_curso = True

            qs_t, ya_filtrado = _filtrar_qs_por_curso(TareaModel.objects.all(), TareaModel, curso_sel, CursoModel)
            tareas_ids = []
            for row_t in qs_t.values(*wanted_t):
                tit = str(row_t.get(t_field) or "").strip()
                if not tit or _es_exclusivo_cabrera_nee2_txt(tit):
                    continue
                if not ya_filtrado:
                    c_txt = row_t.get("curso", "") if has_text_curso else ""
                    if not _pertenece_a_curso_texto(c_txt, tit, curso_sel["nombre"], todos_cursos_nombres):
                        continue
                tipo_val = row_t.get(tipo_f, "") if tipo_f else ""
                if _coincide_tipo_tarea(tipo_val, insumo_key) or _coincide_tipo_tarea(tit, insumo_key):
                    tid = row_t["pk"]
                    tareas_ids.append(tid)
                    columnas.append({
                        "id": f"TAREA_{tid}",
                        "titulo": tit,
                    })

            if NotaTareaModel is not None and tareas_ids and est_ids:
                fk_est = _fk_field_to(NotaTareaModel, EstModel) or "estudiante"
                fk_tar = _fk_field_to(NotaTareaModel, TareaModel) or "tarea"
                score_f = _find_score_field(NotaTareaModel) or "nota"

                qs_nt = NotaTareaModel.objects.filter(
                    **{f"{fk_est}_id__in": est_ids, f"{fk_tar}_id__in": tareas_ids}
                ).values(f"{fk_est}_id", f"{fk_tar}_id", score_f)

                for row_nt in qs_nt:
                    eid = row_nt.get(f"{fk_est}_id")
                    tid = row_nt.get(f"{fk_tar}_id")
                    val_raw = row_nt.get(score_f)
                    if eid is not None and tid is not None and val_raw is not None:
                        try:
                            notas_map[(eid, f"TAREA_{tid}")] = round(float(val_raw), 2)
                        except Exception:
                            pass

    notas_sabana = _obtener_notas_sabana_fallback(est_ids, insumo_key)
    if not columnas and notas_sabana:
        col_fb_id = f"SABANA_{insumo_key}"
        columnas.append({
            "id": col_fb_id,
            "titulo": "Nota Actual en Sabana",
        })
        for eid, val_s in notas_sabana.items():
            notas_map[(eid, col_fb_id)] = val_s

    filas = []
    num_cols = len(columnas)
    for idx, est in enumerate(estudiantes, start=1):
        celdas = []
        suma = 0.0
        for col in columnas:
            val = notas_map.get((est["id"], col["id"]), None)
            if val is not None:
                suma += float(val)
            celdas.append({
                "col_id": col["id"],
                "titulo": col["titulo"],
                "valor": val,
                "valor_str": f"{val:.2f}".rstrip("0").rstrip(".") if val is not None else "",
            })
        promedio = round(suma / num_cols, 2) if num_cols > 0 else 0.0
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


def _sincronizar_promedio_sabana(est_pk, insumo_key, nuevo_prom):
    try:
        import cursos.tercer_trimestre as _t3
        if hasattr(_t3, "obtener_notas_manuales_t3"):
            mapa_t3 = _t3.obtener_notas_manuales_t3([est_pk]) or {}
            notas_est = mapa_t3.get(est_pk) or mapa_t3.get(str(est_pk)) or {}
            t3_key_map = {
                "MATERIA": "MATERIA",
                "DEBERES": "DEBER",
                "TALLERES": "TALLER",
                "ACTUACION": "ACTUACION",
                "LECCION": "LECCION",
                "EVALUACION": "EVAL",
            }
            k_t3 = t3_key_map.get(insumo_key, insumo_key)
            if k_t3 in ("MATERIA", "DEBER", "TALLER") or k_t3 in notas_est or insumo_key in notas_est:
                for fn_name in ("guardar_nota_t3", "actualizar_nota_t3", "registrar_nota_t3"):
                    fn_save = getattr(_t3, fn_name, None)
                    if callable(fn_save):
                        fn_save(
                            est_pk,
                            k_t3 if (k_t3 in notas_est or k_t3 in ("MATERIA", "DEBER", "TALLER")) else insumo_key,
                            nuevo_prom,
                        )
                        break
    except Exception:
        pass


def _guardar_celda_individual(curso_id, insumo_key, estudiante_id, col_id, col_titulo, nota_val):
    modelos = _obtener_modelos_cursos()
    EstModel = modelos.get("estudiante")
    if EstModel is None:
        return False, "Modelo de estudiante no encontrado", 0.0

    est = EstModel.objects.filter(pk=estudiante_id).first()
    if est is None:
        return False, "Estudiante no encontrado", 0.0

    nota_limpia = None if nota_val is None else max(0.0, min(10.0, round(float(nota_val), 2)))

    if str(col_id).startswith("SABANA_"):
        val_sync = 0.0 if nota_limpia is None else nota_limpia
        _sincronizar_promedio_sabana(est.pk, insumo_key, val_sync)
        return True, "Guardado en Sabana", val_sync

    if insumo_key == "EVALUACION":
        EvalOnline = modelos.get("eval_online")
        if EvalOnline is None:
            return False, "Modelo EvaluacionOnline no encontrado", 0.0
        fk_est = _fk_field_to(EvalOnline, EstModel) or "estudiante"
        score_f = _find_score_field(EvalOnline) or "nota"
        title_f = _find_title_field(EvalOnline)

        modulos_models = modelos.get("modulos_ia", [])
        fk_mod_field = None
        target_mod_obj = None
        if str(col_id).startswith("MOD_"):
            parts = str(col_id).split("_", 2)
            if len(parts) == 3:
                m_name, m_pk = parts[1], parts[2]
                for MModel in modulos_models:
                    if MModel.__name__ == m_name:
                        target_mod_obj = MModel.objects.filter(pk=m_pk).first()
                        fk_mod_field = _fk_field_to(EvalOnline, MModel)
                        break

        qs_exist = EvalOnline.objects.filter(**{fk_est: est})
        registro = None
        t_norm_obj = _norm_txt(col_titulo)
        for eo in qs_exist:
            if fk_mod_field and target_mod_obj is not None:
                if getattr(eo, f"{fk_mod_field}_id", None) == target_mod_obj.pk:
                    registro = eo
                    break
            if title_f:
                t_eo = _norm_txt(getattr(eo, title_f, ""))
                if t_eo and t_eo == t_norm_obj:
                    registro = eo
                    break

        if nota_limpia is None:
            if registro is not None:
                registro.delete()
        else:
            if registro is not None:
                setattr(registro, score_f, nota_limpia)
                registro.save()
            else:
                kwargs_create = {fk_est: est, score_f: nota_limpia}
                if fk_mod_field and target_mod_obj is not None:
                    kwargs_create[fk_mod_field] = target_mod_obj
                if title_f and col_titulo:
                    kwargs_create[title_f] = col_titulo
                fnames_eo = _get_field_names(EvalOnline)
                if "fuera_de_fecha" in fnames_eo:
                    kwargs_create["fuera_de_fecha"] = False
                if "entregado_fuera_fecha" in fnames_eo:
                    kwargs_create["entregado_fuera_fecha"] = False
                if "fecha_registro" in fnames_eo:
                    kwargs_create["fecha_registro"] = timezone.now()
                EvalOnline.objects.create(**kwargs_create)

    else:
        TareaModel = modelos.get("tarea")
        NotaTareaModel = modelos.get("nota_tarea")
        if TareaModel is None or NotaTareaModel is None:
            return False, "Modelos de Tarea/NotaTarea no encontrados", 0.0

        tarea_id = str(col_id).replace("TAREA_", "")
        tarea = TareaModel.objects.filter(pk=tarea_id).first()
        if tarea is None:
            return False, "Actividad/Tarea no encontrada", 0.0

        fk_est = _fk_field_to(NotaTareaModel, EstModel) or "estudiante"
        fk_tar = _fk_field_to(NotaTareaModel, TareaModel) or "tarea"
        score_f = _find_score_field(NotaTareaModel) or "nota"

        registro = NotaTareaModel.objects.filter(**{fk_est: est, fk_tar: tarea}).first()
        if nota_limpia is None:
            if registro is not None:
                registro.delete()
        else:
            if registro is not None:
                setattr(registro, score_f, nota_limpia)
                registro.save()
            else:
                NotaTareaModel.objects.create(**{fk_est: est, fk_tar: tarea, score_f: nota_limpia})

    matriz = _construir_matriz_desglose(curso_id, insumo_key)
    nuevo_prom = 0.0
    for f in matriz["filas"]:
        if str(f["estudiante_id"]) == str(estudiante_id):
            nuevo_prom = f["promedio"]
            break

    _sincronizar_promedio_sabana(est.pk, insumo_key, nuevo_prom)
    return True, "Guardado", nuevo_prom


def _crear_nueva_columna_actividad(curso_id, insumo_key, titulo_nuevo):
    modelos = _obtener_modelos_cursos()
    cursos = _listar_cursos(modelos)
    curso_sel = next((c for c in cursos if c["id"] == str(curso_id)), None)
    if not curso_sel:
        return False, "Curso no encontrado"

    titulo = str(titulo_nuevo or "").strip()
    if not titulo:
        return False, "Escribe un nombre para la actividad"

    CursoModel = modelos.get("curso")
    c_obj = curso_sel.get("obj")

    if insumo_key == "EVALUACION":
        modulos_models = modelos.get("modulos_ia", [])
        MModel = modulos_models[0] if modulos_models else None
        if MModel is None:
            return False, "No se encontro el modelo de Evaluacion/Modulo IA"
        t_field = _find_title_field(MModel) or "titulo"
        fnames_m = _get_field_names(MModel)
        fk_curso = _fk_field_to(MModel, CursoModel)
        m2m_curso = _m2m_field_to(MModel, CursoModel)
        kwargs = {t_field: titulo}
        if fk_curso and hasattr(c_obj, "pk"):
            kwargs[fk_curso] = c_obj
        elif "curso" in fnames_m and not getattr(MModel._meta.get_field("curso"), "is_relation", False):
            kwargs["curso"] = curso_sel["nombre"]
        obj = MModel.objects.create(**kwargs)
        if m2m_curso and hasattr(c_obj, "pk"):
            getattr(obj, m2m_curso).add(c_obj)
        return True, "Evaluacion creada"
    else:
        TareaModel = modelos.get("tarea")
        if TareaModel is None:
            return False, "No se encontro el modelo de Tarea"
        t_field = _find_title_field(TareaModel) or "titulo"
        tipo_f = _find_tipo_field(TareaModel)
        fnames_t = _get_field_names(TareaModel)
        fk_curso = _fk_field_to(TareaModel, CursoModel)
        m2m_curso = _m2m_field_to(TareaModel, CursoModel)
        tipo_label_map = {
            "MATERIA": "MATERIA",
            "DEBERES": "DEBER",
            "TALLERES": "TALLER",
            "ACTUACION": "ACTUACION",
            "LECCION": "LECCION",
        }
        kwargs = {t_field: titulo}
        if tipo_f:
            kwargs[tipo_f] = tipo_label_map.get(insumo_key, insumo_key)
        if fk_curso and hasattr(c_obj, "pk"):
            kwargs[fk_curso] = c_obj
        elif "curso" in fnames_t and not getattr(TareaModel._meta.get_field("curso"), "is_relation", False):
            kwargs["curso"] = curso_sel["nombre"]
        obj = TareaModel.objects.create(**kwargs)
        if m2m_curso and hasattr(c_obj, "pk"):
            getattr(obj, m2m_curso).add(c_obj)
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
      <p>Visualiza cada m&oacute;dulo o actividad en columnas, edita notas pendientes (sin internet) y descarga el reporte para informar al estudiante.</p>
    </div>
    <div class="acciones-top">
      <span id="status-sync-desglose" class="estado-guardado">&#128994; Listo</span>
      <button type="button" id="btn-toggle-lock-desglose" class="btn btn-lock">&#128274; Edici&oacute;n bloqueada (Clic para ingresar notas)</button>
      <button type="button" id="btn-nueva-col-desglose" class="btn btn-nueva">+ Nueva Columna / Actividad</button>
      <a href="/docente/desglose-insumos/exportar/?curso={curso_sel_q}&insumo={insumo_key}" class="btn btn-excel">&#128190; Guardar Excel del Curso</a>
      <button type="button" onclick="window.print()" class="btn btn-print">&#128424; Imprimir / PDF Estudiantes</button>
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

<script>
(function() {{
  const CURSO_ID = {curso_id_js};
  const INSUMO_KEY = "{insumo_key}";
  let edicionActiva = false;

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
        btnLock.innerHTML = "&#128275; Edici&oacute;n ACTIVA (Clic para bloquear)";
      }} else {{
        btnLock.classList.remove("abierto");
        btnLock.innerHTML = "&#128274; Edici&oacute;n bloqueada (Clic para ingresar notas)";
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
}})();
</script>
</body>
</html>"""
    return HttpResponse(html)

import re
import unicodedata
from datetime import timedelta
from urllib.parse import urlparse

from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from docx.shared import Cm, Pt, RGBColor

from cursos.models import (
    ConfiguracionAcademica, EntregaTarea, EsquelaIncumplimiento,
    EstudiantePerfil, Evaluacion, RegistroAsistencia, ResultadoEvaluacion, Tarea,
)
from cursos.views_excel import _calcular_6_insumos_curso, _normalizar_texto

try:
    from cursos.modulo_ia import _detectar_especialidad_paralelo
except Exception:
    _detectar_especialidad_paralelo = None

REFUERZO_HORARIO = "los martes de 13:30 a 14:10"
REFUERZO_AULA = "Aula de Matem\u00e1tica (Instituci\u00f3n)"
DOCENTE_FIRMA = "Msc. Edwin Lliguipuma"
COLEGIO = 'UNIDAD EDUCATIVA T\u00c9CNICA "DR. ENRIQUE NOBOA"'
MESES_ES = ("", "enero", "febrero", "marzo", "abril", "mayo", "junio",
            "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")
PERIODOS = {"I": "I Trimestre", "II": "II Trimestre", "III": "III Trimestre", "TODOS": "Todo el a\u00f1o"}


def _hoy():
    t = timezone.now()
    try:
        return timezone.localtime(t)
    except Exception:
        return t


def _nombre_archivo(s):
    limpio = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^A-Za-z0-9_-]+", "_", limpio).strip("_") or "doc"


def _celular_ec(raw):
    nums = re.sub(r"\D", "", str(raw or ""))
    if nums.startswith("00593"):
        nums = nums[2:]
    if nums.startswith("593"):
        resto = nums[3:]
        if resto.startswith("0") and len(resto) == 10:
            nums = "593" + resto[1:]
        return nums if len(nums) >= 11 else ""
    if nums.startswith("0") and len(nums) == 10:
        return "593" + nums[1:]
    if len(nums) == 9 and nums[0] in "2345679":
        return "593" + nums
    return nums if len(nums) >= 10 else ""


def _posee_campo(cls, campo):
    return any(getattr(f, "name", None) == campo for f in cls._meta.get_fields())


def _ruta_retorno(request):
    ref = (request.META.get("HTTP_REFERER") or "").strip()
    if ref:
        p = urlparse(ref)
        if p.path and "oficio" not in p.path.lower() and (not p.netloc or p.netloc == request.get_host()):
            return p.path + ("?" + p.query if p.query else "")
    return "/docente/"


def _detectar_ep(nombre_curso):
    txt = str(nombre_curso or "").strip()
    if _detectar_especialidad_paralelo:
        try:
            esp, par = _detectar_especialidad_paralelo(txt)
            if esp or par:
                return esp or "BGU", par or ""
        except Exception:
            pass
    m = re.search(r"\b([A-F])\b['\"\u201c\u201d]?\s*$", txt)
    par = m.group(1) if m else ""
    esp = next((k for k in ("Contabilidad", "Inform\u00e1tica", "Ciencias", "Electro", "Mec\u00e1nica")
                if k.lower() in txt.lower()), "BGU")
    return esp, par


def _fecha_plazo():
    f, habiles = _hoy().date(), 0
    while habiles < 2:
        f += timedelta(days=1)
        if f.weekday() < 5:
            habiles += 1
    return f"hasta el {f.day} de {MESES_ES[f.month]} de {f.year}"


def _armar_contexto_academico(est, periodo_req=None):
    cfg_a = ConfiguracionAcademica.obtener()
    periodo = (periodo_req or getattr(cfg_a, "trimestre_activo", "III") or "III").strip().upper()
    if periodo not in PERIODOS:
        periodo = "III"
    anio = getattr(cfg_a, "anio_lectivo", "") or "2026-2027"
    curso = est.curso
    curso_txt = getattr(curso, "nombre", "") or "Sin curso asignado"
    esp, par = _detectar_ep(curso_txt)

    lista_pend = []
    if curso is not None:
        tareas = Tarea.objects.filter(curso=curso)
        if periodo != "TODOS" and _posee_campo(Tarea, "trimestre"):
            tareas = tareas.filter(trimestre=periodo)
        tareas = tareas.order_by("tipo_tarea", "fecha_limite", "id")
        entregas = {e.tarea_id: e for e in EntregaTarea.objects.filter(estudiante=est, tarea__in=tareas).order_by("id")}
        # ALERTAS_ESTRICTO_OFI_V1
        from datetime import date as _date_ofi, datetime as _dt_ofi
        from django.utils import timezone as _tz_ofi
        _ahora_ofi = _tz_ofi.now()
        def _ofi_vencida(_obj):
            _fl = getattr(_obj, "fecha_limite", None)
            if _fl is None:
                return True
            if isinstance(_fl, _dt_ofi):
                if _tz_ofi.is_naive(_fl) and not _tz_ofi.is_naive(_ahora_ofi):
                    _fl = _tz_ofi.make_aware(_fl, _tz_ofi.get_current_timezone())
                elif not _tz_ofi.is_naive(_fl) and _tz_ofi.is_naive(_ahora_ofi):
                    _fl = _tz_ofi.make_naive(_fl)
                return _fl <= _ahora_ofi
            if isinstance(_fl, _date_ofi):
                return _fl <= _ahora_ofi.date()
            return True
        for t in tareas:
            ent = entregas.get(t.id)
            nota = float(ent.nota_calculada) if (ent and ent.nota_calculada is not None) else None
            if (ent is None and _ofi_vencida(t)) or (ent is not None and nota is not None and nota < 6.0):
                lista_pend.append({
                    "tipo": t.get_tipo_tarea_display(),
                    "titulo": t.titulo,
                    "estado": "Sin entrega" if ent is None else f"Nota baja ({nota:.2f}/10)",
                    "nota": "S/N" if ent is None else f"{nota:.2f}",
                })

        filtro_excl = (Q(titulo__startswith="[EIS]") | Q(titulo__startswith="[M\u00f3dulo IA]")
                       | Q(titulo__startswith="[Modulo IA]") | Q(titulo__icontains="(EIS)")
                       | Q(titulo__startswith="[Nota Manual"))
        evals = Evaluacion.objects.filter(curso=curso).exclude(filtro_excl)
        for _fn_s in [getattr(_f, "name", "") for _f in Evaluacion._meta.fields]:
            if _fn_s.startswith("solo_suplet"):
                evals = evals.exclude(**{_fn_s: True})
        if periodo != "TODOS" and _posee_campo(Evaluacion, "trimestre"):
            evals = evals.filter(trimestre=periodo)
        mejor = {}
        for res in ResultadoEvaluacion.objects.filter(estudiante=est, evaluacion__in=evals).order_by("id"):
            val = float(res.nota_obtenida) if res.nota_obtenida is not None else None
            if res.evaluacion_id not in mejor or (val is not None and (mejor[res.evaluacion_id] is None or val > mejor[res.evaluacion_id])):
                mejor[res.evaluacion_id] = val
        for ev in evals.order_by("id"):
            nota = mejor.get(ev.id)
            if (ev.id not in mejor and _ofi_vencida(ev)) or (ev.id in mejor and nota is not None and nota < 6.0):
                ausente = ev.id not in mejor
                lista_pend.append({
                    "tipo": "Evaluaci\u00f3n",
                    "titulo": ev.titulo,
                    "estado": "No rendida" if ausente else f"Nota baja ({(nota or 0):.2f}/10)",
                    "nota": "S/N" if ausente else f"{(nota or 0):.2f}",
                })

    qs_asist = RegistroAsistencia.objects.filter(estudiante=est)
    if periodo != "TODOS" and _posee_campo(RegistroAsistencia, "trimestre"):
        qs_asist = qs_asist.filter(trimestre=periodo)
    asist = {"total": 0, "P": 0, "F": 0, "FG": 0, "A": 0, "J": 0, "dF": [], "dFG": [], "dA": []}
    for reg in qs_asist.order_by("-fecha"):
        cod = (reg.estado or "").strip().upper()
        asist["total"] += 1
        if cod in ("P", "F", "FG", "A", "J"):
            asist[cod] += 1
            if cod in ("F", "FG", "A") and len(asist["d" + cod]) < 15 and reg.fecha:
                asist["d" + cod].append(reg.fecha.strftime("%d/%m/%Y"))

    injust = asist["F"] + asist["FG"]
    notas_6 = [0.0] * 6
    if curso is not None:
        try:
            fila = _calcular_6_insumos_curso(curso).get(_normalizar_texto(est.nombre_completo))
            if fila and len(fila) == 6:
                notas_6 = [round(float(x or 0.0), 2) for x in fila]
        except Exception:
            pass
    etq_6 = ("Tareas de Materia", "Deberes", "Talleres", "Asistencia y Puntualidad*",
             "Lecciones / Pizarra", "Evaluaciones Online")
    insumos = [{"nombre": k, "nota": v} for k, v in zip(etq_6, notas_6)]
    prom = round(sum(notas_6) / 6.0, 2)

    try:
        seq = EsquelaIncumplimiento.objects.count() + 1
    except Exception:
        seq = 1
    hoy = _hoy()
    hay_act, hay_inas = bool(lista_pend), (injust > 0)
    hay_ref = hay_act or (0 < prom < 6.0) or any(0 < v < 6.0 for v in notas_6)
    hay_cit = injust >= 2 or (0 < prom < 6.0) or len(lista_pend) >= 4
    motivos = [lbl for flag, lbl in (
        (hay_inas, "inasistencias/atrasos"), (hay_act, "actividades pendientes"),
        (hay_ref, "refuerzo pedag\u00f3gico"), (hay_cit, "citaci\u00f3n al representante"),
    ) if flag]
    if not motivos:
        asunto = "Seguimiento acad\u00e9mico"
    elif len(motivos) == 1:
        asunto = "Notificaci\u00f3n de " + motivos[0]
    else:
        asunto = "Notificaci\u00f3n de " + ", ".join(motivos[:-1]) + " y " + motivos[-1]

    return {
        "anio": anio, "periodo": periodo, "periodo_lbl": PERIODOS[periodo],
        "curso": curso_txt, "esp": esp, "par": par, "pend": lista_pend, "n_pend": len(lista_pend),
        "asist": asist, "injust": injust, "insumos": insumos, "prom": prom,
        "folio": f"UETEN-MAT-{hoy.year}-{seq:04d}", "asunto_def": asunto,
        "plazo_def": _fecha_plazo(), "fecha_txt": f"{hoy.day} de {MESES_ES[hoy.month]} de {hoy.year}",
        "s_act": hay_act, "s_inas": hay_inas, "s_ins": True, "s_ref": hay_ref, "s_cit": hay_cit,
        "tel_est": (est.telefono_representante or "").strip(),
        "historial": list(EsquelaIncumplimiento.objects.filter(estudiante=est)[:5]),
    }


def _leer_opciones(src_data, ctx):
    enviado = bool(src_data) and "form_enviado" in src_data

    def flag(clave, def_get):
        if clave in src_data:
            return str(src_data.get(clave)).lower() in ("1", "true", "on", "si")
        return False if enviado else def_get

    return {
        "folio": (src_data.get("numero_oficio") or ctx["folio"]).strip(),
        "asunto": (src_data.get("asunto") or ctx["asunto_def"]).strip(),
        "docente": (src_data.get("docente_nombre") or DOCENTE_FIRMA).strip(),
        "plazo": (src_data.get("plazo_entrega") or ctx["plazo_def"]).strip(),
        "horario": (src_data.get("horario_refuerzo") or REFUERZO_HORARIO).strip(),
        "aula": (src_data.get("lugar_refuerzo") or REFUERZO_AULA).strip(),
        "citacion": (src_data.get("fecha_citacion") or "").strip(),
        "telefono": (src_data.get("telefono_representante") if "telefono_representante" in src_data else ctx["tel_est"]).strip(),
        "obs": (src_data.get("observaciones") or "").strip(),
        "act": flag("incluir_actividades", ctx["s_act"]),
        "inas": flag("incluir_inasistencias", ctx["s_inas"]),
        "ins": flag("incluir_insumos", ctx["s_ins"]),
        "ref": flag("incluir_refuerzo", ctx["s_ref"]),
        "cit": flag("incluir_citacion", ctx["s_cit"]),
        "copia": flag("copia_autoridades", True),
        "save_tel": flag("guardar_telefono", True),
        "save_hist": flag("registrar_historial", True),
    }


def _redactar_wa(est, ctx, op):
    lineas = [f"*{COLEGIO} - MATEM\u00c1TICA*", f"Oficio N.\u00ba {op['folio']} | {ctx['periodo_lbl']}", "",
              f"Estimado/a representante de *{est.nombre_completo}* ({ctx['curso']}):", ""]
    nov = []
    a = ctx["asist"]
    if op["inas"] and (ctx["injust"] > 0 or a["A"] > 0):
        partes = []
        if a["F"]:
            det = " (" + ", ".join(a["dF"][:5]) + ")" if a["dF"] else ""
            partes.append(str(a["F"]) + " falta(s)" + det)
        if a["FG"]:
            det = " (" + ", ".join(a["dFG"][:5]) + ")" if a["dFG"] else ""
            partes.append(str(a["FG"]) + " fuga(s)" + det)
        if a["A"]:
            partes.append(str(a["A"]) + " atraso(s)")
        nov.append("- *Asistencia:* " + ", ".join(partes) + ". Favor justificar.")
    if op["act"] and ctx["pend"]:
        muestra = "; ".join(f"{x['tipo']}: {x['titulo']} ({x['nota']})" for x in ctx["pend"][:6])
        if ctx["n_pend"] > 6:
            muestra += f" y {ctx['n_pend'] - 6} m\u00e1s"
        nov.append(f"- *Pendientes/bajas ({ctx['n_pend']}):* {muestra}.")
    if op["ins"]:
        bajas = [f"{x['nombre'].replace('*', '')}: {x['nota']:.2f}" for x in ctx["insumos"] if x["nota"] < 7.0]
        if bajas:
            nov.append("- *Insumos bajo 7.00:* " + ", ".join(bajas) + f" (Prom. ref.: {ctx['prom']:.2f}/10).")
        else:
            nov.append(f"- *Promedio ref. (6 insumos):* {ctx['prom']:.2f}/10.")
    if nov:
        lineas.extend(["Se comunica la siguiente novedad acad\u00e9mica:"] + nov + [""])
    if op["ref"] and op["horario"]:
        donde = (" en " + op["aula"]) if op["aula"] else ""
        lineas.append(f"*Refuerzo pedag\u00f3gico:* asistir *{op['horario']}*{donde}.")
    if op["act"] and op["plazo"]:
        lineas.append(f"*Regularizaci\u00f3n:* presentar actividades {op['plazo']}.")
    if op["cit"]:
        cuando = op["citacion"] or "coordinar d\u00eda y hora por este medio"
        lineas.append(f"*Citaci\u00f3n:* {cuando}.")
    if op["obs"]:
        lineas.append(f"*Observaciones:* {op['obs']}")
    lineas.extend(["", "Favor confirmar recepci\u00f3n.", f"Atentamente,\n{op['docente']}\nDocente de Matem\u00e1tica"])
    return "\n".join(lineas)


def _fondo_celda(celda, hex_color):
    celda._tc.get_or_add_tcPr().append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>'))


def _poner_texto(par, texto, tam=9, negrita=False, cursiva=False, color=(15, 23, 42)):
    r = par.add_run(texto)
    r.font.name = "Calibri"
    r.font.size = Pt(tam)
    r.bold = negrita
    r.italic = cursiva
    r.font.color.rgb = RGBColor(*color)
    return r


def _titulo_sec(doc, num, nombre):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(7)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True
    _poner_texto(p, f"{num}. {nombre}", 9.5, True, color=(30, 58, 138))


def _generar_docx(est, ctx, op):
    doc = Document()
    s = doc.sections[0]
    s.page_width, s.page_height = Cm(21.0), Cm(29.7)
    s.top_margin = s.bottom_margin = Cm(1.3)
    s.left_margin = s.right_margin = Cm(1.7)
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(9)

    for txt, sz, bld, clr in (
        ("MINISTERIO DE EDUCACI\u00d3N - DISTRITO EDUCATIVO LA TRONCAL", 8, True, (71, 85, 105)),
        (COLEGIO, 12.5, True, (15, 23, 42)),
        (f"La Troncal, Ca\u00f1ar | A\u00f1o Lectivo {ctx['anio']} | {ctx['periodo_lbl']}", 8.2, False, (71, 85, 105)),
    ):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(1)
        _poner_texto(p, txt, sz, bld, color=clr)

    franja = doc.add_table(rows=1, cols=1)
    franja.alignment = WD_TABLE_ALIGNMENT.CENTER
    _fondo_celda(franja.rows[0].cells[0], "0F172A")
    pf = franja.rows[0].cells[0].paragraphs[0]
    pf.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _poner_texto(pf, "OFICIO DE NOTIFICACI\u00d3N ACAD\u00c9MICA Y COMPROMISO FAMILIAR", 10, True, color=(255, 255, 255))

    pm = doc.add_paragraph()
    pm.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    pm.paragraph_format.space_before = Pt(5)
    _poner_texto(pm, f"Oficio N.\u00ba {op['folio']}  |  La Troncal, {ctx['fecha_txt']}", 8.5, True, color=(30, 58, 138))

    pa = doc.add_paragraph()
    _poner_texto(pa, "ASUNTO: ", 9, True)
    _poner_texto(pa, op["asunto"], 9, True, color=(185, 28, 28))

    ficha = doc.add_table(rows=3, cols=2)
    ficha.style = "Table Grid"
    ficha.alignment = WD_TABLE_ALIGNMENT.CENTER
    ep_txt = ctx["esp"] + (f' - Paralelo "{ctx["par"]}"' if ctx["par"] else "")
    datos_ficha = (
        (("Estudiante: ", est.nombre_completo), ("C.I.: ", est.cedula or "N/R")),
        (("Curso: ", ctx["curso"]), ("Esp. / Paralelo: ", ep_txt)),
        (("Docente: ", op["docente"]), ("Tel. Rep.: ", op["telefono"] or ctx["tel_est"] or "No registrado")),
    )
    for ri, fila in enumerate(datos_ficha):
        for ci, (k, v) in enumerate(fila):
            cel = ficha.rows[ri].cells[ci]
            _fondo_celda(cel, "F8FAFC")
            p = cel.paragraphs[0]
            p.paragraph_format.space_after = Pt(1)
            _poner_texto(p, k, 8.4, True)
            _poner_texto(p, str(v), 8.4)

    pi = doc.add_paragraph()
    pi.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pi.paragraph_format.space_before = Pt(6)
    _poner_texto(pi, "Estimado/a representante legal: ", 8.9, True)
    _poner_texto(pi, "en el marco del acompa\u00f1amiento familiar y refuerzo pedag\u00f3gico dispuesto por el Ministerio de Educaci\u00f3n, informo las novedades de su representado/a en ", 8.8)
    _poner_texto(pi, "MATEM\u00c1TICA", 8.8, True)
    _poner_texto(pi, f" ({ctx['periodo_lbl']}):", 8.8)

    n_sec = 1
    if op["act"]:
        _titulo_sec(doc, n_sec, f"Actividades pendientes o bajo 7.00 ({ctx['n_pend']})")
        n_sec += 1
        if ctx["pend"]:
            t_pend = doc.add_table(rows=1, cols=3)
            t_pend.style = "Table Grid"
            for i, col_h in enumerate(("Tipo", "Actividad / Evaluaci\u00f3n", "Estado")):
                cel = t_pend.rows[0].cells[i]
                _fondo_celda(cel, "1E3A8A")
                _poner_texto(cel.paragraphs[0], col_h, 8.2, True, color=(255, 255, 255))
            for idx, item in enumerate(ctx["pend"][:18]):
                row = t_pend.add_row()
                bg = "FFFFFF" if idx % 2 == 0 else "F8FAFC"
                for ci, val in enumerate((item["tipo"], item["titulo"], item["estado"])):
                    _fondo_celda(row.cells[ci], bg)
                    _poner_texto(row.cells[ci].paragraphs[0], val, 8.0, ci == 2,
                                 color=(185, 28, 28) if ci == 2 else (15, 23, 42))
            if ctx["n_pend"] > 18:
                row = t_pend.add_row()
                m = row.cells[0].merge(row.cells[2])
                _fondo_celda(m, "FEF2F2")
                _poner_texto(m.paragraphs[0], f"... y {ctx['n_pend'] - 18} actividad(es) adicional(es) en plataforma.", 8, cursiva=True, color=(153, 27, 27))
        else:
            _poner_texto(doc.add_paragraph(), "Sin actividades pendientes en este periodo.", 8.5, cursiva=True, color=(21, 128, 61))

    if op["inas"]:
        _titulo_sec(doc, n_sec, "Registro de asistencia e inasistencias")
        n_sec += 1
        a = ctx["asist"]
        if a["total"] == 0:
            _poner_texto(doc.add_paragraph(), "Sin registros de asistencia cargados en este periodo.", 8.5, cursiva=True, color=(71, 85, 105))
        else:
            ta = doc.add_table(rows=2, cols=5)
            ta.style = "Table Grid"
            cab = ("Presentes (P)", "Faltas (F)", "Fugas (FG)", "Atrasos (A)", "Justif. (J)")
            vals = (a["P"], a["F"], a["FG"], a["A"], a["J"])
            for i in range(5):
                _fondo_celda(ta.rows[0].cells[i], "E2E8F0")
                p0 = ta.rows[0].cells[i].paragraphs[0]
                p0.alignment = WD_ALIGN_PARAGRAPH.CENTER
                _poner_texto(p0, cab[i], 8, True)
                alerta = i in (1, 2, 3) and vals[i] > 0
                _fondo_celda(ta.rows[1].cells[i], "FEF2F2" if alerta else "FFFFFF")
                p1 = ta.rows[1].cells[i].paragraphs[0]
                p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
                _poner_texto(p1, str(vals[i]), 9, True, color=(185, 28, 28) if alerta else (15, 23, 42))
            detalles = [f"{lbl}: {', '.join(a[k])}" for lbl, k in (("Faltas", "dF"), ("Fugas", "dFG"), ("Atrasos", "dA")) if a[k]]
            if detalles:
                pd = doc.add_paragraph()
                pd.paragraph_format.space_before = Pt(2)
                _poner_texto(pd, "Fechas: ", 8, True)
                _poner_texto(pd, " | ".join(detalles), 8, color=(51, 65, 85))

    if op["ins"]:
        _titulo_sec(doc, n_sec, "Resumen por insumo (escala 0-10)")
        n_sec += 1
        ti = doc.add_table(rows=1, cols=3)
        ti.style = "Table Grid"
        for i, h in enumerate(("Insumo", "Nota", "Situaci\u00f3n")):
            _fondo_celda(ti.rows[0].cells[i], "1E3A8A")
            ph = ti.rows[0].cells[i].paragraphs[0]
            ph.alignment = WD_ALIGN_PARAGRAPH.CENTER if i == 1 else WD_ALIGN_PARAGRAPH.LEFT
            _poner_texto(ph, h, 8.1, True, color=(255, 255, 255))
        for idx, it in enumerate(ctx["insumos"]):
            v = it["nota"]
            if v >= 7.0:
                sit, clr, bg = "Alcanza aprendizajes", (21, 128, 61), ("FFFFFF" if idx % 2 == 0 else "F8FAFC")
            elif v > 0:
                sit, clr, bg = "Requiere refuerzo", (185, 28, 28), "FEF2F2"
            else:
                sit, clr, bg = "Sin registros", (146, 64, 14), "FFFBEB"
            r = ti.add_row()
            for ci in range(3):
                _fondo_celda(r.cells[ci], bg)
            _poner_texto(r.cells[0].paragraphs[0], it["nombre"], 8)
            p1 = r.cells[1].paragraphs[0]
            p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
            _poner_texto(p1, f"{v:.2f}", 8, True, color=clr)
            _poner_texto(r.cells[2].paragraphs[0], sit, 8, v < 7.0, color=clr)
        rf = ti.add_row()
        bajo = ctx["prom"] < 7.0
        for ci in range(3):
            _fondo_celda(rf.cells[ci], "E2E8F0")
        _poner_texto(rf.cells[0].paragraphs[0], "Promedio referencial (6 insumos)", 8.1, True)
        pr1 = rf.cells[1].paragraphs[0]
        pr1.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _poner_texto(pr1, f"{ctx['prom']:.2f}", 8.1, True, color=(185, 28, 28) if bajo else (15, 23, 42))
        _poner_texto(rf.cells[2].paragraphs[0], "En riesgo (< 7.00)" if bajo else "Favorable", 8.1, True,
                     color=(185, 28, 28) if bajo else (21, 128, 61))
        _poner_texto(doc.add_paragraph(), "*Asistencia ponderada: P=100%, J=90%, A=70%, F/FG=0%. Se completa con Proyecto (15%) y Examen (15%).", 7.3, cursiva=True, color=(100, 116, 139))

    _titulo_sec(doc, n_sec, "Disposiciones, refuerzo y citaci\u00f3n")
    acuerdos = []
    if op["act"] and op["plazo"]:
        acuerdos.append(("Regularizaci\u00f3n", f"Presentar actividades pendientes {op['plazo']}."))
    if op["ref"] and op["horario"]:
        lug = (" en " + op["aula"] + ".") if op["aula"] else "."
        acuerdos.append(("Refuerzo pedag\u00f3gico", f"Asistir obligatoriamente {op['horario']}{lug}"))
    if op["inas"]:
        acuerdos.append(("Justificaci\u00f3n", "Presentar justificativos de faltas/atrasos en inspecci\u00f3n o tutor\u00eda."))
    if op["cit"]:
        cnd = op["citacion"] or "coordinar d\u00eda y hora con el docente"
        acuerdos.append(("Citaci\u00f3n presencial", f"Acudir a la instituci\u00f3n: {cnd}."))
    if not acuerdos:
        acuerdos.append(("Seguimiento", "Mantener supervisi\u00f3n diaria de tareas y asistencia."))
    box = doc.add_table(rows=1, cols=1)
    _fondo_celda(box.rows[0].cells[0], "EFF6FF")
    for idx, (k, v) in enumerate(acuerdos):
        p = box.rows[0].cells[0].paragraphs[0] if idx == 0 else box.rows[0].cells[0].add_paragraph()
        p.paragraph_format.space_after = Pt(1)
        _poner_texto(p, f"- {k}: ", 8.6, True, color=(30, 58, 138))
        _poner_texto(p, v, 8.6)

    if op["obs"]:
        po = doc.add_paragraph()
        po.paragraph_format.space_before = Pt(4)
        _poner_texto(po, "Observaciones: ", 8.5, True, color=(30, 58, 138))
        _poner_texto(po, op["obs"], 8.5)

    p_c = doc.add_paragraph()
    p_c.paragraph_format.space_before = Pt(6)
    _poner_texto(p_c, "Constancia de recepci\u00f3n: ", 7.9, True)
    _poner_texto(p_c, "El/la representante firma en constancia de lectura y compromiso.", 7.8, cursiva=True, color=(51, 65, 85))

    fg = doc.add_table(rows=1, cols=2)
    for col_i, (l1, l2) in enumerate(((op["docente"], "DOCENTE DE MATEM\u00c1TICA"), ("REPRESENTANTE LEGAL", "C.I.: ___________  Fecha: ___/___/20__"))):
        p = fg.rows[0].cells[col_i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(18)
        _poner_texto(p, "__________________________\n", 8, color=(100, 116, 139))
        _poner_texto(p, l1 + "\n", 8.3, True)
        _poner_texto(p, l2, 7.5, color=(71, 85, 105))

    if op["copia"]:
        fg2 = doc.add_table(rows=1, cols=2)
        for col_i, (l1, l2) in enumerate((("ESTUDIANTE", est.nombre_completo), ("V.\u00b0 B.\u00b0 TUTOR / DECE", "C.c. Archivo"))):
            p = fg2.rows[0].cells[col_i].paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(14)
            _poner_texto(p, "__________________________\n", 8, color=(100, 116, 139))
            _poner_texto(p, l1 + "\n", 7.8, True)
            _poner_texto(p, l2, 7.2, color=(100, 116, 139))
    return doc


def _registrar_esquela(est, ctx, op, via_wa=False):
    partes = []
    if op["act"] and ctx["pend"]:
        partes.append("Actividades: " + "; ".join(f"{x['tipo']}: {x['titulo']}" for x in ctx["pend"][:10]))
    if op["inas"] and (ctx["injust"] > 0 or ctx["asist"]["A"] > 0):
        a = ctx["asist"]
        partes.append(f"Asistencia: F={a['F']}, FG={a['FG']}, A={a['A']}")
    if op["ref"]:
        partes.append(f"Refuerzo: {op['horario']}")
    if op["cit"] and op["citacion"]:
        partes.append(f"Citacion: {op['citacion']}")
    obs = f"Oficio {op['folio']} ({ctx['periodo_lbl']})" + (f" - {op['obs']}" if op["obs"] else "")
    return EsquelaIncumplimiento.objects.create(
        estudiante=est,
        motivo_principal=op["asunto"][:200],
        detalle_incumplimiento=" | ".join(partes) or "Oficio de seguimiento academico",
        plazo_entrega=(op["plazo"] or "48 horas habiles")[:100],
        enviada_whatsapp=via_wa,
        observacion_docente=obs,
    )


@staff_member_required(login_url="/admin/login/")
def generar_oficio_word(request, estudiante_id):
    est = get_object_or_404(EstudiantePerfil.objects.select_related("curso"), id=estudiante_id)
    trim = request.POST.get("trimestre") if request.method == "POST" else request.GET.get("trimestre")
    ctx = _armar_contexto_academico(est, trim)

    if request.method == "POST":
        op = _leer_opciones(request.POST, ctx)
        tel = op["telefono"].strip()
        if op["save_tel"] and tel and tel != (est.telefono_representante or "").strip():
            est.telefono_representante = tel[:20]
            est.save(update_fields=["telefono_representante"])
            ctx["tel_est"] = est.telefono_representante
        if (request.POST.get("accion") or "").lower() == "registrar_wa":
            reg = _registrar_esquela(est, ctx, op, via_wa=True)
            fecha_r = reg.fecha_emision.strftime("%d/%m/%Y") if reg.fecha_emision else ""
            return JsonResponse({"ok": True, "tel_wa": _celular_ec(tel or ctx["tel_est"]), "fecha": fecha_r})
        if op["save_hist"]:
            try:
                _registrar_esquela(est, ctx, op, via_wa=False)
            except Exception:
                pass
        doc = _generar_docx(est, ctx, op)
        resp = HttpResponse(content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        archivo = f"Oficio_{_nombre_archivo(est.nombre_completo)}_{_nombre_archivo(ctx['curso'])}_{_hoy().strftime('%Y%m%d')}.docx"
        resp["Content-Disposition"] = f'attachment; filename="{archivo}"'
        doc.save(resp)
        return resp

    op = _leer_opciones(request.GET, ctx)
    if request.GET.get("descargar") == "1":
        doc = _generar_docx(est, ctx, op)
        resp = HttpResponse(content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        archivo = f"Oficio_{_nombre_archivo(est.nombre_completo)}_{_nombre_archivo(ctx['curso'])}.docx"
        resp["Content-Disposition"] = f'attachment; filename="{archivo}"'
        doc.save(resp)
        return resp

    datos_wa = {
        "colegio": f"*{COLEGIO} - MATEM\u00c1TICA*", "est": est.nombre_completo,
        "curso": ctx["curso"], "periodo": ctx["periodo_lbl"], "n_pend": ctx["n_pend"],
        "pend": [f"{x['tipo']}: {x['titulo']} ({x['nota']})" for x in ctx["pend"][:6]],
        "extra": max(0, ctx["n_pend"] - 6),
        "F": ctx["asist"]["F"], "FG": ctx["asist"]["FG"], "A": ctx["asist"]["A"],
        "dF": ctx["asist"]["dF"][:5], "dFG": ctx["asist"]["dFG"][:5],
        "bajas": [f"{x['nombre'].replace('*', '')}: {x['nota']:.2f}" for x in ctx["insumos"] if x["nota"] < 7.0],
        "prom": f"{ctx['prom']:.2f}",
    }
    return render(request, "cursos/oficio_configurar.html", {
        "est": est, "ctx": ctx, "op": op, "volver": _ruta_retorno(request),
        "wa_texto": _redactar_wa(est, ctx, op), "datos_wa": datos_wa,
        "periodos": (("I", "I Trim."), ("II", "II Trim."), ("III", "III Trim."), ("TODOS", "Todo")),
    })

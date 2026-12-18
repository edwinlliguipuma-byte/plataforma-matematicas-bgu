import math
import re
import unicodedata
from decimal import Decimal, InvalidOperation
import openpyxl
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import redirect, render
from .models import CursoBGU, EstudiantePerfil, PromedioTrimestralMatematica


CURSOS_CANONICOS_BGU = [
    ("2_CONTABILIDAD_A", '2do BGU Contabilidad "A"'),
    ("2_CONTABILIDAD_B", '2do BGU Contabilidad "B"'),
    ("2_INFORMATICA_A", '2do BGU Inform\u00e1tica "A"'),
    ("2_INFORMATICA_B", '2do BGU Inform\u00e1tica "B"'),
    ("2_INFORMATICA_C", '2do BGU Inform\u00e1tica "C"'),
    ("3_CONTABILIDAD_A", '3ro BGU Contabilidad "A"'),
    ("3_CONTABILIDAD_B", '3ro BGU Contabilidad "B"'),
    ("3_INFORMATICA_A", '3ro BGU Inform\u00e1tica "A"'),
    ("3_INFORMATICA_B", '3ro BGU Inform\u00e1tica "B"'),
    ("3_INFORMATICA_C", '3ro BGU Inform\u00e1tica "C"'),
]


def _normalizar_texto(txt):
    if not txt:
        return ""
    s = unicodedata.normalize("NFD", str(txt).strip().upper())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _clave_curso_bgu(nombre_curso):
    norm = _normalizar_texto(nombre_curso)
    if not norm:
        return ""
    nivel = ""
    if any(k in norm for k in ("SEGUNDO", "2DO", "2ERO")):
        nivel = "2"
    elif any(k in norm for k in ("TERCERO", "3ERO", "3RO")):
        nivel = "3"

    esp = ""
    if "CONTAB" in norm:
        esp = "CONTABILIDAD"
    elif "INFORM" in norm:
        esp = "INFORMATICA"

    par = ""
    for tok in reversed(norm.split()):
        if tok in ("A", "B", "C"):
            par = tok
            break

    if nivel and esp and par:
        return f"{nivel}_{esp}_{par}"
    return norm


def _a_decimal(val):
    if val is None:
        return None
    if isinstance(val, str):
        v = val.strip().replace(",", ".")
        if not v or v in ("-", "N/A", "#N/A", "#VALUE!", "#REF!"):
            return None
        val = v
    try:
        num = float(val)
        if math.isnan(num) or math.isinf(num) or num <= 0:
            return None
        truncado = math.floor(num * 100 + 1e-9) / 100.0
        return Decimal(f"{truncado:.2f}")
    except (ValueError, TypeError, InvalidOperation):
        return None


def _calcular_cualitativa(prom):
    if prom is None:
        return ""
    v = float(prom)
    if v >= 9.0:
        return "DAR"
    if v >= 7.0:
        return "AAR"
    if v >= 4.01:
        return "PAAR"
    return "NAAR"


def _calcular_observacion(prom):
    if prom is None:
        return ""
    v = float(prom)
    if v >= 7.0:
        return "APROBADO"
    if v >= 4.01:
        return "SUPLETORIO"
    return "REPROBADO"


def _leer_excel_consolidado(archivo_subido):
    wb = openpyxl.load_workbook(archivo_subido, data_only=True, read_only=True)
    hoja_obj = None
    for name in wb.sheetnames:
        if "consolidado" in _normalizar_texto(name).lower():
            hoja_obj = wb[name]
            break
    if hoja_obj is None:
        raise ValueError("El archivo Excel no contiene la hoja 'Consolidado - Supletorio'.")

    curso_excel = str(hoja_obj["D4"].value or "").strip()
    asignatura_excel = str(hoja_obj["D5"].value or "MATEMATICA").strip()
    anio_excel = str(hoja_obj["J5"].value or "2026-2027").strip()

    if asignatura_excel and "MATEMAT" not in _normalizar_texto(asignatura_excel):
        raise ValueError(
            f"Este m\u00f3dulo acepta \u00fanicamente Matem\u00e1tica (el archivo indica: {asignatura_excel})."
        )

    filas = []
    orden = 0
    for r in range(10, 90):
        nom_raw = hoja_obj.cell(r, 2).value
        if not nom_raw or not str(nom_raw).strip():
            continue
        nombre_limpio = re.sub(r"\s+", " ", str(nom_raw).strip().upper())
        if nombre_limpio in ("APELLIDOS/NOMBRES", "APELLIDOS Y NOMBRES", "PROMEDIO"):
            continue

        orden += 1
        t1 = _a_decimal(hoja_obj.cell(r, 6).value)
        t2 = _a_decimal(hoja_obj.cell(r, 7).value)
        t3 = _a_decimal(hoja_obj.cell(r, 8).value)
        pf = _a_decimal(hoja_obj.cell(r, 9).value)
        cuali = str(hoja_obj.cell(r, 10).value or "").strip()
        obs = str(hoja_obj.cell(r, 11).value or "").strip().upper()
        sup = _a_decimal(hoja_obj.cell(r, 12).value)
        pa = _a_decimal(hoja_obj.cell(r, 13).value)
        obs_a = str(hoja_obj.cell(r, 14).value or "").strip().upper()

        if pf is None and t1 is not None and t2 is not None and t3 is not None:
            prom_calc = math.floor(((float(t1) + float(t2) + float(t3)) / 3.0) * 100 + 1e-9) / 100.0
            pf = Decimal(f"{prom_calc:.2f}")

        if pf is not None:
            if not cuali:
                cuali = _calcular_cualitativa(pf)
            if not obs:
                obs = _calcular_observacion(pf)

        if sup is not None and pa is not None and not obs_a:
            obs_a = "APROBADO" if float(pa) >= 7.0 else "REPROBADO"

        filas.append({
            "orden": orden,
            "apellidos_nombres": nombre_limpio,
            "t1": t1,
            "t2": t2,
            "t3": t3,
            "pf": pf,
            "cuali": cuali,
            "obs": obs,
            "sup": sup,
            "pa": pa,
            "obs_a": obs_a,
        })

    wb.close()
    if not filas:
        raise ValueError("No se encontraron estudiantes en la hoja 'Consolidado - Supletorio'.")

    return {
        "curso_excel": curso_excel,
        "clave_excel": _clave_curso_bgu(curso_excel),
        "asignatura": asignatura_excel or "MATEMATICA",
        "anio_lectivo": anio_excel or "2026-2027",
        "filas": filas,
    }


@staff_member_required

def _parsear_nota_supletorio(raw_val):
    if raw_val is None:
        return None
    s = str(raw_val).strip().replace(",", ".")
    if not s:
        return None
    try:
        num = float(s)
        if math.isnan(num) or math.isinf(num) or num < 0 or num > 10:
            return None
        truncado = math.floor(num * 100 + 1e-9) / 100.0
        return Decimal(f"{truncado:.2f}")
    except (ValueError, TypeError, InvalidOperation):
        return None


def _recalcular_registro_consolidado(reg):
    t1, t2, t3 = reg.trimestre_1, reg.trimestre_2, reg.trimestre_3
    if t1 is not None and t2 is not None and t3 is not None:
        pf = _a_decimal((t1 + t2 + t3) / Decimal("3"))
        if pf is None and (t1 + t2 + t3) == Decimal("0.00"):
            pf = Decimal("0.00")
        reg.promedio_final = pf
        reg.nota_cualitativa = _calcular_cualitativa(pf)
        reg.observacion = _calcular_observacion(pf)
    pf = reg.promedio_final
    if pf is not None and Decimal("4.01") <= pf <= Decimal("6.99"):
        if reg.supletorio is not None:
            if reg.supletorio >= Decimal("7.00"):
                reg.promedio_anual = Decimal("7.00")
                reg.observacion_anual = "APROBADO"
            else:
                reg.promedio_anual = pf
                reg.observacion_anual = "REPROBADO"
        else:
            reg.promedio_anual = None
            reg.observacion_anual = ""
    else:
        reg.supletorio = None
        reg.promedio_anual = None
        reg.observacion_anual = ""


def _sincronizar_t3_desde_plataforma(curso):
    from cursos.views_excel import _calcular_7_insumos_curso
    from cursos.tercer_trimestre import obtener_notas_manuales_t3, calcular_trimestre_3

    estudiantes = list(
        EstudiantePerfil.objects.filter(curso=curso, retirado=False).order_by("apellidos_nombres")
    )
    mapa_7 = _calcular_7_insumos_curso(curso)
    mapa_man = obtener_notas_manuales_t3([e.id for e in estudiantes])
    existentes = list(PromedioTrimestralMatematica.objects.filter(curso=curso))
    por_est_id = {r.estudiante_id: r for r in existentes if r.estudiante_id}
    por_nombre = {_normalizar_texto(r.apellidos_nombres): r for r in existentes}
    orden_7 = ("MATERIA", "DEBER", "TALLER", "ACTUACION", "LECCION", "EIS", "EVAL")

    procesados = 0
    with transaction.atomic():
        for idx, est in enumerate(estudiantes, start=1):
            nom_est = getattr(est, "apellidos_nombres", "") or getattr(est, "nombre_completo", "")
            clave = _normalizar_texto(nom_est)
            raw_7 = mapa_7.get(est.id)
            if raw_7 is None:
                raw_7 = mapa_7.get(str(est.id)) or mapa_7.get(clave)
            if isinstance(raw_7, dict):
                if "insumos" in raw_7:
                    insumos = [float(x or 0.0) for x in raw_7["insumos"]][:7]
                else:
                    insumos = [float(raw_7.get(k, 0.0) or 0.0) for k in ("MATERIA", "DEBER", "TALLER", "ACTUACION", "LECCION", "EIS", "EVAL")]
            elif raw_7 is not None:
                insumos = [float(x or 0.0) for x in list(raw_7)][:7]
            else:
                insumos = [0.0] * 7
            while len(insumos) < 7:
                insumos.append(0.0)
            man = mapa_man.get(str(est.id), {})
            for i7, k7 in enumerate(orden_7):
                if k7 == "EIS":
                    insumos[i7] = 0.0
                elif k7 == "EVAL" and k7 in man and i7 < len(insumos):
                    insumos[i7] = max(float(insumos[i7] or 0.0), float(man[k7] or 0.0))
                elif k7 in man and i7 < len(insumos):
                    insumos[i7] = man[k7]
            proy_v = float(man.get("PROYECTO", 0.0) or 0.0)
            exam_v = float(man.get("EXAMEN", 0.0) or 0.0)

            tiene_datos = any(float(v or 0) > 0 for i, v in enumerate(insumos) if i != 5) or proy_v > 0 or exam_v > 0
            t3_res = calcular_trimestre_3(*insumos, proy=proy_v, exam=exam_v) if tiene_datos else None
            t3_val = t3_res.get("prom_trim_100") if isinstance(t3_res, dict) else t3_res
            t3_dec = _a_decimal(t3_val) if tiene_datos else None

            reg = por_est_id.get(est.id) or por_nombre.get(clave)
            if reg is None:
                reg = PromedioTrimestralMatematica(
                    curso=curso,
                    estudiante=est,
                    orden_excel=idx,
                    apellidos_nombres=nom_est,
                    asignatura="Matem?tica",
                )
            else:
                if reg.estudiante_id is None:
                    reg.estudiante = est
                if nom_est:
                    reg.apellidos_nombres = nom_est

            reg.trimestre_3 = t3_dec
            if not reg.archivo_origen:
                reg.archivo_origen = "Sincronizado en vivo (Plataforma)"
            _recalcular_registro_consolidado(reg)
            reg.save()
            procesados += 1
    return procesados




def _dir_plantillas_xlsm():
    import tempfile
    from pathlib import Path
    from django.conf import settings

    media_root = getattr(settings, "MEDIA_ROOT", "") or ""
    base_dir = getattr(settings, "BASE_DIR", "") or "."
    candidatos = []
    if media_root:
        candidatos.append(Path(media_root) / "plantillas_xlsm")
    candidatos.append(Path(base_dir) / "media" / "plantillas_xlsm")
    candidatos.append(Path(tempfile.gettempdir()) / "plantillas_xlsm")

    for d in candidatos:
        try:
            d.mkdir(parents=True, exist_ok=True)
            return d
        except OSError:
            continue
    return Path(tempfile.gettempdir())


def _ruta_plantilla_curso(clave_curso):
    from pathlib import Path
    from django.conf import settings

    carpetas = [_dir_plantillas_xlsm()]
    repo_dir = Path(getattr(settings, "BASE_DIR", ".") or ".") / "cursos" / "plantillas_xlsm"
    if repo_dir.exists():
        carpetas.append(repo_dir)
    for carpeta in carpetas:
        for ext in (".xlsm", ".xlsx"):
            cand = carpeta / f"{clave_curso}{ext}"
            if cand.exists() and cand.is_file():
                return cand
    return None


def _guardar_plantilla_curso(clave_curso, nombre_archivo, raw_bytes):
    if not clave_curso or not raw_bytes:
        return None
    d = _dir_plantillas_xlsm()
    ext = ".xlsm" if str(nombre_archivo or "").lower().endswith(".xlsm") else ".xlsx"
    for old_ext in (".xlsm", ".xlsx"):
        old_p = d / f"{clave_curso}{old_ext}"
        if old_p.exists() and old_ext != ext:
            try:
                old_p.unlink()
            except OSError:
                pass
    destino = d / f"{clave_curso}{ext}"
    destino.write_bytes(raw_bytes)
    return destino


def _tokens_nombre(texto):
    norm = _normalizar_texto(texto)
    return tuple(sorted(t for t in norm.split() if t))


def _rellenar_plantilla_oficial_xlsm(raw_bytes, nombre_archivo, curso_activo, registros):
    import io
    import openpyxl
    from cursos.views_excel import _calcular_7_insumos_curso
    from cursos.tercer_trimestre import obtener_notas_manuales_t3

    es_xlsm = str(nombre_archivo or "").lower().endswith(".xlsm")
    wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), keep_vba=es_xlsm)

    ws_t3 = None
    ws_cons = None
    for sname in wb.sheetnames:
        low = sname.lower()
        if "3" in low and "trim" in low:
            ws_t3 = wb[sname]
        if "consolidado" in low:
            ws_cons = wb[sname]

    estudiantes = list(
        EstudiantePerfil.objects.filter(curso=curso_activo, retirado=False).order_by("apellidos_nombres")
    )
    mapa_7 = _calcular_7_insumos_curso(curso_activo)
    mapa_man = obtener_notas_manuales_t3([e.id for e in estudiantes])
    orden_7 = ("MATERIA", "DEBER", "TALLER", "ACTUACION", "LECCION", "EIS", "EVAL")

    datos_t3_nombre = {}
    datos_t3_tokens = {}
    for est in estudiantes:
        nom_est = getattr(est, "apellidos_nombres", "") or getattr(est, "nombre_completo", "")
        clave = _normalizar_texto(nom_est)
        toks = _tokens_nombre(nom_est)
        raw_7 = mapa_7.get(est.id)
        if raw_7 is None:
            raw_7 = mapa_7.get(str(est.id)) or mapa_7.get(clave)
        if isinstance(raw_7, dict):
            if "insumos" in raw_7:
                ins = [float(x or 0.0) for x in raw_7["insumos"]][:7]
            else:
                ins = [float(raw_7.get(k, 0.0) or 0.0) for k in orden_7]
        elif raw_7 is not None:
            ins = [float(x or 0.0) for x in list(raw_7)][:7]
        else:
            ins = [0.0] * 7
        while len(ins) < 7:
            ins.append(0.0)

        man = mapa_man.get(str(est.id), {})
        for i7, k7 in enumerate(orden_7):
            if k7 == "EIS":
                ins[i7] = 0.0
            elif k7 == "EVAL" and k7 in man and i7 < 7:
                ins[i7] = max(float(ins[i7] or 0.0), float(man[k7] or 0.0))
            elif k7 in man and i7 < 7:
                ins[i7] = float(man[k7] or 0.0)
        proy_v = float(man.get("PROYECTO", 0.0) or 0.0)
        exam_v = float(man.get("EXAMEN", 0.0) or 0.0)
        tiene = any(v > 0 for i, v in enumerate(ins) if i != 5) or ("PROYECTO" in man) or ("EXAMEN" in man) or proy_v > 0 or exam_v > 0
        payload = {
            "insumos": ins,
            "proy": proy_v,
            "has_proy": ("PROYECTO" in man) or proy_v > 0,
            "exam": exam_v,
            "has_exam": ("EXAMEN" in man) or exam_v > 0,
            "tiene": tiene,
        }
        if clave:
            datos_t3_nombre[clave] = payload
        if toks:
            datos_t3_tokens[toks] = payload

    def _set_safe(cell, val):
        cur = cell.value
        if isinstance(cur, str) and cur.strip().startswith("="):
            return
        cell.value = val

    nombres_por_fila = {}
    if ws_t3 is not None:
        for fila in range(10, 53):
            celda_nom = ws_t3.cell(row=fila, column=2).value
            if not celda_nom or str(celda_nom).strip().startswith("="):
                continue
            nom_str = str(celda_nom).strip()
            nombres_por_fila[fila] = nom_str
            clave = _normalizar_texto(nom_str)
            info = datos_t3_nombre.get(clave) or datos_t3_tokens.get(_tokens_nombre(nom_str))
            if not info or not info["tiene"]:
                continue
            for idx_col, v in enumerate([x for i, x in enumerate(info["insumos"]) if i != 5], start=6):
                _set_safe(ws_t3.cell(row=fila, column=idx_col), round(float(v), 2))
            if info["has_proy"]:
                _set_safe(ws_t3.cell(row=fila, column=17), round(float(info["proy"]), 2))
            if info["has_exam"]:
                _set_safe(ws_t3.cell(row=fila, column=22), round(float(info["exam"]), 2))

    if ws_cons is not None:
        regs_nombre = {}
        regs_tokens = {}
        regs_orden = {}
        for r in registros:
            if r.orden_excel:
                regs_orden[int(r.orden_excel)] = r
            c_r = _normalizar_texto(r.apellidos_nombres)
            if c_r:
                regs_nombre[c_r] = r
            t_r = _tokens_nombre(r.apellidos_nombres)
            if t_r:
                regs_tokens[t_r] = r

        for fila in range(10, 53):
            val_b = ws_cons.cell(row=fila, column=2).value
            nom_fila = ""
            if val_b and not str(val_b).strip().startswith("="):
                nom_fila = str(val_b).strip()
            elif fila in nombres_por_fila:
                nom_fila = nombres_por_fila[fila]

            reg = None
            if nom_fila:
                reg = regs_nombre.get(_normalizar_texto(nom_fila)) or regs_tokens.get(_tokens_nombre(nom_fila))
            if reg is None:
                reg = regs_orden.get(fila - 9)

            if reg is not None and reg.supletorio is not None:
                _set_safe(ws_cons.cell(row=fila, column=12), round(float(reg.supletorio), 2))

    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    return out.getvalue(), es_xlsm


def _generar_pdf_consolidado(titulo_curso, registros, es_global_sup=False):
    import io
    from django.utils import timezone
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.enums import TA_CENTER, TA_LEFT
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=22,
        rightMargin=22,
        topMargin=20,
        bottomMargin=22,
    )
    styles = getSampleStyleSheet()
    st_inst = ParagraphStyle("inst", parent=styles["Heading2"], alignment=TA_CENTER, fontSize=12, spaceAfter=2, textColor=colors.HexColor("#0f172a"))
    st_sub = ParagraphStyle("sub", parent=styles["Normal"], alignment=TA_CENTER, fontSize=9.5, spaceAfter=6, textColor=colors.HexColor("#334155"))
    st_meta = ParagraphStyle("meta", parent=styles["Normal"], alignment=TA_LEFT, fontSize=8.5, spaceAfter=8, textColor=colors.HexColor("#1e293b"))
    st_cell = ParagraphStyle("cell", parent=styles["Normal"], fontSize=7.8, leading=9.5)

    def _fmt(v):
        if v is None:
            return "-"
        return f"{float(v):.2f}".replace(".", ",")

    fecha_hoy = timezone.localtime(timezone.now()).strftime("%d/%m/%Y %H:%M")
    subtitulo = "ACTA GLOBAL DE ESTUDIANTES EN SUPLETORIO" if es_global_sup else "INFORME CONSOLIDADO DE CALIFICACIONES TRIMESTRALES Y SUPLETORIO"

    story = [
        Paragraph('UNIDAD EDUCATIVA "DR. ENRIQUE NOBOA AR\u00cdZAGA"', st_inst),
        Paragraph(subtitulo, st_sub),
        Paragraph(
            f"<b>CURSO:</b> {titulo_curso} &nbsp;&nbsp;|&nbsp;&nbsp; "
            f"<b>ASIGNATURA:</b> MATEM\u00c1TICA &nbsp;&nbsp;|&nbsp;&nbsp; "
            f"<b>DOCENTE:</b> MSc. Edwin Lliguipuma Enr\u00edquez &nbsp;&nbsp;|&nbsp;&nbsp; "
            f"<b>EMISI\u00d3N:</b> {fecha_hoy}",
            st_meta,
        ),
    ]

    if es_global_sup:
        headers = ["N.\u00b0", "CURSO", "APELLIDOS Y NOMBRES", "I TRIM.", "II TRIM.", "III TRIM.", "PROM. ANUAL", "SUPLETORIO", "NOTA FINAL", "RESULTADO"]
        col_widths = [24, 115, 195, 48, 48, 48, 58, 58, 58, 86]
    else:
        headers = ["N.\u00b0", "APELLIDOS Y NOMBRES", "I TRIM.", "II TRIM.", "III TRIM.", "PROM. ANUAL", "ESCALA", "ESTADO", "SUPLETORIO", "NOTA FINAL", "RESULTADO"]
        col_widths = [24, 215, 48, 48, 48, 58, 42, 72, 56, 56, 75]

    data = [headers]
    aprobados = supletorios = reprobados = 0
    for idx, r in enumerate(registros, start=1):
        obs_ini = (r.observacion or "").upper()
        obs_fin = (r.observacion_anual or "").upper()
        if "SUPLETORIO" in obs_ini:
            supletorios += 1
        elif "APROBADO" in obs_ini:
            aprobados += 1
        elif "REPROBADO" in obs_ini:
            reprobados += 1

        nom_p = Paragraph(str(r.apellidos_nombres or ""), st_cell)
        if es_global_sup:
            cur_p = Paragraph(str(getattr(r.curso, "nombre", "") or ""), st_cell)
            row = [
                str(idx),
                cur_p,
                nom_p,
                _fmt(r.trimestre_1),
                _fmt(r.trimestre_2),
                _fmt(r.trimestre_3),
                _fmt(r.promedio_final),
                _fmt(r.supletorio),
                _fmt(r.promedio_anual),
                obs_fin or "PENDIENTE",
            ]
        else:
            row = [
                str(idx),
                nom_p,
                _fmt(r.trimestre_1),
                _fmt(r.trimestre_2),
                _fmt(r.trimestre_3),
                _fmt(r.promedio_final),
                str(r.escala_cualitativa or "-"),
                obs_ini or "EN CURSO",
                _fmt(r.supletorio),
                _fmt(r.promedio_anual),
                obs_fin or ("APROBADO" if "APROBADO" in obs_ini else ("REPROBADO" if "REPROBADO" in obs_ini else "-")),
            ]
        data.append(row)

    tbl = Table(data, colWidths=col_widths, repeatRows=1)
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 7.5),
        ("ALIGN", (0, 0), (-1, 0), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
        ("FONTSIZE", (0, 1), (-1, -1), 7.8),
        ("ALIGN", (0, 1), (0, -1), "CENTER"),
        ("ALIGN", (2 if not es_global_sup else 3, 1), (-1, -1), "CENTER"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(tbl)
    story.append(Spacer(1, 10))
    story.append(Paragraph(
        f"<b>Resumen:</b> Total: {len(registros)} &nbsp;|&nbsp; Aprobados directos: {aprobados} &nbsp;|&nbsp; "
        f"En Supletorio: {supletorios} &nbsp;|&nbsp; Reprobados directos: {reprobados}",
        st_meta,
    ))
    story.append(Spacer(1, 22))
    firmas = Table(
        [
            ["_________________________________________", "_________________________________________"],
            ["MSc. Edwin Lliguipuma Enr\u00edquez\nDOCENTE DE MATEM\u00c1TICA", "Vicerrectorado / Secretar\u00eda\nUNIDAD EDUCATIVA"],
        ],
        colWidths=[360, 360],
    )
    firmas.setStyle(TableStyle([
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#1e293b")),
    ]))
    story.append(firmas)
    doc.build(story)
    buf.seek(0)
    return buf.getvalue()


def vista_promedios_trimestrales(request):
    cursos_db = list(CursoBGU.objects.all().order_by("nombre"))
    mapa_cursos_db = {}
    for c in cursos_db:
        cl = _clave_curso_bgu(c.nombre)
        if cl:
            mapa_cursos_db[cl] = c

    conteos = dict(
        PromedioTrimestralMatematica.objects.values("curso_id")
        .annotate(total=Count("id"))
        .values_list("curso_id", "total")
    )

    modo_global_sup = (request.GET.get("vista") == "supletorios")
    clave_param = (request.GET.get("curso") or request.POST.get("curso_clave") or "").strip()
    if not clave_param or clave_param not in mapa_cursos_db:
        clave_param = "3_INFORMATICA_C" if "3_INFORMATICA_C" in mapa_cursos_db else (
            next(iter(mapa_cursos_db.keys()), "3_INFORMATICA_C")
        )

    curso_activo = mapa_cursos_db.get(clave_param)

    if request.method == "GET":
        if modo_global_sup:
            for _c_db in mapa_cursos_db.values():
                _sincronizar_t3_desde_plataforma(_c_db)
        elif curso_activo is not None:
            _sincronizar_t3_desde_plataforma(curso_activo)
    if request.method == "POST":
        accion = (request.POST.get("accion") or "").strip()
        if accion == "exportar_xlsm_directo":
            from django.http import HttpResponse
            arch_dir = request.FILES.get("archivo_xlsm_exportar")
            curso_exp = mapa_cursos_db.get(clave_param) or curso_activo
            if not arch_dir or curso_exp is None:
                messages.error(request, "Selecciona la plantilla oficial (.xlsm) del curso para llenarla y descargarla.")
                return redirect(f"{request.path}?curso={clave_param}")
            raw_b = arch_dir.read()
            _guardar_plantilla_curso(clave_param, arch_dir.name, raw_b)
            _sincronizar_t3_desde_plataforma(curso_exp)
            regs_exp = list(PromedioTrimestralMatematica.objects.filter(curso=curso_exp).order_by("orden_excel", "apellidos_nombres"))
            bytes_out, es_xlsm = _rellenar_plantilla_oficial_xlsm(raw_b, arch_dir.name, curso_exp, regs_exp)
            ctype = "application/vnd.ms-excel.sheet.macroEnabled.12" if es_xlsm else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            resp = HttpResponse(bytes_out, content_type=ctype)
            resp["Content-Disposition"] = f'attachment; filename="{arch_dir.name}"'
            return resp
        if accion == "sincronizar_t3":
            curso_sync = mapa_cursos_db.get(clave_param) or curso_activo
            if curso_sync is None:
                nombre_def = dict(CURSOS_CANONICOS_BGU).get(clave_param, "Curso BGU")
                curso_sync, _ = CursoBGU.objects.get_or_create(nombre=nombre_def)
            total_sync = _sincronizar_t3_desde_plataforma(curso_sync)
            messages.success(
                request,
                f"III Trimestre sincronizado en vivo para {curso_sync.nombre}: {total_sync} estudiantes actualizados."
            )
            return redirect(f"/docente/promedios-trimestrales/?curso={clave_param or '3ro_inf_c'}")

        if accion == "guardar_supletorios":
            ids_post = []
            for k in request.POST.keys():
                if k.startswith("sup_") and k[4:].isdigit():
                    ids_post.append(int(k[4:]))
            actualizados_sup = 0
            with transaction.atomic():
                for reg in PromedioTrimestralMatematica.objects.filter(id__in=ids_post):
                    raw_sup = request.POST.get(f"sup_{reg.id}", "")
                    reg.supletorio = _parsear_nota_supletorio(raw_sup)
                    _recalcular_registro_consolidado(reg)
                    reg.save()
                    actualizados_sup += 1
            messages.success(
                request,
                f"Notas de supletorio y promedios anuales actualizados ({actualizados_sup} registros)."
            )
            qs_redir = "?vista=supletorios" if modo_global_sup else f"?curso={clave_param or '3ro_inf_c'}"
            return redirect(f"/docente/promedios-trimestrales/{qs_redir}")

        archivo = request.FILES.get("archivo_xlsm")
        if not archivo:
            messages.error(request, "Selecciona el archivo Excel (.xlsm o .xlsx) del curso.")
            return redirect(f"/docente/promedios-trimestrales/?curso={clave_param}")

        try:
            datos = _leer_excel_consolidado(archivo)
            clave_destino = datos["clave_excel"] or clave_param
            curso_destino = mapa_cursos_db.get(clave_destino) or curso_activo

            if curso_destino is None:
                nombre_def = dict(CURSOS_CANONICOS_BGU).get(clave_destino, datos["curso_excel"] or '3ro BGU Inform\u00e1tica "C"')
                curso_destino, _ = CursoBGU.objects.get_or_create(nombre=nombre_def)
                clave_destino = _clave_curso_bgu(curso_destino.nombre)

            estudiantes_curso = list(
                EstudiantePerfil.objects.filter(curso=curso_destino).only(
                    "id", "apellidos_nombres", "cedula", "user_id"
                )
            )
            mapa_est = {_normalizar_texto(e.nombre_completo): e for e in estudiantes_curso}

            vinculados = 0
            nombres_vigentes = []

            with transaction.atomic():
                for item in datos["filas"]:
                    norm_nom = _normalizar_texto(item["apellidos_nombres"])
                    est_obj = mapa_est.get(norm_nom)
                    if est_obj:
                        vinculados += 1
                    nombres_vigentes.append(item["apellidos_nombres"])

                    PromedioTrimestralMatematica.objects.update_or_create(
                        curso=curso_destino,
                        apellidos_nombres=item["apellidos_nombres"],
                        defaults={
                            "estudiante": est_obj,
                            "orden_excel": item["orden"],
                            "asignatura": datos["asignatura"],
                            "anio_lectivo": datos["anio_lectivo"],
                            "trimestre_1": item["t1"],
                            "trimestre_2": item["t2"],
                            "trimestre_3": item["t3"],
                            "promedio_final": item["pf"],
                            "nota_cualitativa": item["cuali"],
                            "observacion": item["obs"],
                            "supletorio": item["sup"],
                            "promedio_anual": item["pa"],
                            "observacion_anual": item["obs_a"],
                            "archivo_origen": archivo.name,
                        },
                    )

                PromedioTrimestralMatematica.objects.filter(curso=curso_destino).exclude(
                    apellidos_nombres__in=nombres_vigentes
                ).delete()

            _sincronizar_t3_desde_plataforma(curso_destino)
            messages.success(
                request,
                f"Matriz cargada correctamente para {curso_destino.nombre}: "
                f"{len(datos['filas'])} estudiantes procesados ({vinculados} vinculados al Panel del Estudiante)."
            )
            return redirect(f"/docente/promedios-trimestrales/?curso={clave_destino}")
        except Exception as exc:
            messages.error(request, f"No se pudo procesar el archivo: {exc}")
            return redirect(f"/docente/promedios-trimestrales/?curso={clave_param}")

    tarjetas_cursos = []
    claves_vistas = set()
    for cl_can, nom_can in CURSOS_CANONICOS_BGU:
        c_obj = mapa_cursos_db.get(cl_can)
        claves_vistas.add(cl_can)
        total_reg = conteos.get(c_obj.id, 0) if c_obj else 0
        tarjetas_cursos.append({
            "clave": cl_can,
            "nombre": c_obj.nombre if c_obj else nom_can,
            "seleccionado": (cl_can == clave_param and not modo_global_sup),
            "total_registros": total_reg,
            "cargado": total_reg > 0,
        })

    for c in cursos_db:
        cl = _clave_curso_bgu(c.nombre)
        if cl and cl not in claves_vistas:
            claves_vistas.add(cl)
            total_reg = conteos.get(c.id, 0)
            tarjetas_cursos.append({
                "clave": cl,
                "nombre": c.nombre,
                "seleccionado": (cl == clave_param and not modo_global_sup),
                "total_registros": total_reg,
                "cargado": total_reg > 0,
            })

    total_cursos_cargados = sum(1 for t in tarjetas_cursos if t["cargado"])

    supletorios_globales = list(
        PromedioTrimestralMatematica.objects.filter(
            Q(observacion__icontains="SUPLETORIO") | Q(supletorio__isnull=False)
        )
        .select_related("curso", "estudiante")
        .order_by("curso__nombre", "apellidos_nombres")
    )

    registros = []
    if curso_activo:
        registros = list(
            PromedioTrimestralMatematica.objects.filter(curso=curso_activo)
            .select_related("estudiante")
            .order_by("orden_excel", "apellidos_nombres")
        )

    total_aprobados = 0
    total_supletorio = 0
    total_reprobados = 0
    for r in registros:
        est_fin = (r.observacion_anual or r.observacion or "").strip().upper()
        if est_fin == "APROBADO":
            total_aprobados += 1
        elif "SUPLETORIO" in est_fin:
            total_supletorio += 1
        elif "REPROBADO" in est_fin:
            total_reprobados += 1

    mostrar_cols_sup = any(
        ("SUPLETORIO" in (r.observacion or "").upper()) or (r.supletorio is not None)
        for r in registros
    )

    vals_t1 = [float(r.trimestre_1) for r in registros if r.trimestre_1 is not None]
    vals_t2 = [float(r.trimestre_2) for r in registros if r.trimestre_2 is not None]
    vals_t3 = [float(r.trimestre_3) for r in registros if r.trimestre_3 is not None]
    vals_pf = [float(r.promedio_final) for r in registros if r.promedio_final is not None]

    prom_general_t1 = round(sum(vals_t1) / len(vals_t1), 2) if vals_t1 else None
    prom_general_t2 = round(sum(vals_t2) / len(vals_t2), 2) if vals_t2 else None
    prom_general_t3 = round(sum(vals_t3) / len(vals_t3), 2) if vals_t3 else None
    prom_general_pf = round(sum(vals_pf) / len(vals_pf), 2) if vals_pf else None
    total_vinculados = sum(1 for r in registros if r.estudiante_id is not None)
    ultima_actualizacion = registros[0].actualizado_en if registros else None
    archivo_actual = registros[0].archivo_origen if registros else ""

    ruta_plantilla_actual = _ruta_plantilla_curso(clave_param) if not modo_global_sup else None
    descargar = (request.GET.get("descargar") or "").strip().lower()
    if descargar == "xlsm" and curso_activo is not None:
        from django.http import HttpResponse
        if ruta_plantilla_actual is None:
            messages.error(request, "Sube una vez la plantilla oficial (.xlsm) de este curso para habilitar la descarga directa.")
            return redirect(f"{request.path}?curso={clave_param}")
        nombre_desc = archivo_actual if (archivo_actual and archivo_actual.lower().endswith((".xlsm", ".xlsx"))) else ruta_plantilla_actual.name
        bytes_out, es_xlsm = _rellenar_plantilla_oficial_xlsm(ruta_plantilla_actual.read_bytes(), nombre_desc, curso_activo, registros)
        ctype = "application/vnd.ms-excel.sheet.macroEnabled.12" if es_xlsm else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        resp = HttpResponse(bytes_out, content_type=ctype)
        resp["Content-Disposition"] = f'attachment; filename="{nombre_desc}"'
        return resp
    if descargar == "pdf":
        from django.http import HttpResponse
        tit_pdf = "TODOS LOS CURSOS BGU (SUPLETORIOS)" if modo_global_sup else (curso_activo.nombre if curso_activo else clave_param)
        pdf_bytes = _generar_pdf_consolidado(tit_pdf, registros, es_global_sup=modo_global_sup)
        nom_pdf = f"Consolidado_Supletorio_{clave_param}.pdf" if not modo_global_sup else "Acta_Global_Supletorios_BGU.pdf"
        resp = HttpResponse(pdf_bytes, content_type="application/pdf")
        resp["Content-Disposition"] = f'attachment; filename="{nom_pdf}"'
        return resp
    import json as _json_acad
    _est_ids_acad = [r.estudiante_id for r in registros if getattr(r, "estudiante_id", None)]
    _ced_por_id = dict(EstudiantePerfil.objects.filter(id__in=_est_ids_acad).values_list("id", "cedula")) if _est_ids_acad else {}
    _ced_por_nom = {}
    if curso_activo is not None and not modo_global_sup:
        for _ep_a in EstudiantePerfil.objects.filter(curso=curso_activo).only("apellidos_nombres", "cedula"):
            _kn_a = _normalizar_texto(getattr(_ep_a, "apellidos_nombres", "") or "")
            if _kn_a and getattr(_ep_a, "cedula", None):
                _ced_por_nom[_kn_a] = str(_ep_a.cedula).strip()
    _lista_acad = []
    for _r_a in registros:
        _ced_a = (_ced_por_id.get(_r_a.estudiante_id) or _ced_por_nom.get(_normalizar_texto(_r_a.apellidos_nombres)) or "").strip()
        _lista_acad.append({
            "c": _ced_a,
            "n": str(_r_a.apellidos_nombres or "").strip(),
            "t3": round(float(_r_a.trimestre_3), 2) if _r_a.trimestre_3 is not None else None,
            "sup": round(float(_r_a.supletorio), 2) if _r_a.supletorio is not None else None,
        })
    academico_json = _json_acad.dumps(_lista_acad, ensure_ascii=False)
    contexto = {
        "tarjetas_cursos": tarjetas_cursos,
        "total_cursos_cargados": total_cursos_cargados,
        "total_cursos_bgu": len(tarjetas_cursos),
        "modo_global_sup": modo_global_sup,
        "supletorios_globales": supletorios_globales,
        "total_sup_global": len(supletorios_globales),
        "curso_activo": curso_activo,
        "clave_activa": clave_param,
        "registros": registros,
        "total_estudiantes": len(registros),
        "total_vinculados": total_vinculados,
        "total_aprobados": total_aprobados,
        "total_supletorio": total_supletorio,
        "total_reprobados": total_reprobados,
        "mostrar_cols_sup": mostrar_cols_sup,
        "prom_general_t1": prom_general_t1,
        "prom_general_t2": prom_general_t2,
        "prom_general_t3": prom_general_t3,
        "prom_general_pf": prom_general_pf,
        "ultima_actualizacion": ultima_actualizacion,
        "archivo_actual": archivo_actual,
        "academico_json": academico_json,
        "tiene_plantilla_xlsm": bool(ruta_plantilla_actual),
    }
    return render(request, "cursos/promedios_trimestrales.html", contexto)


def contexto_promedio_estudiante(request):
    ruta = getattr(request, "path", "") or ""
    if "/portal/" not in ruta and "/aula/" not in ruta and "/estudiante/" not in ruta:
        return {}
    cedula = (request.GET.get("cedula") or request.POST.get("cedula") or "").strip()
    if not cedula:
        return {}
    prom = (
        PromedioTrimestralMatematica.objects.filter(estudiante__cedula=cedula)
        .select_related("curso")
        .order_by("-actualizado_en")
        .first()
    )
    if not prom:
        return {}

    obs_ini = (prom.observacion or "").strip().upper()
    obs_fin = (prom.observacion_anual or "").strip().upper()
    estado_efectivo = obs_fin or obs_ini

    en_supletorio = (obs_ini == "SUPLETORIO" and obs_fin != "APROBADO" and obs_fin != "REPROBADO")
    aprobado_final = (estado_efectivo == "APROBADO")
    reprobado_final = (estado_efectivo == "REPROBADO")

    return {
        "promedio_matematica": prom,
        "mat_en_supletorio": en_supletorio,
        "mat_aprobado_final": aprobado_final,
        "mat_reprobado_final": reprobado_final,
        "mat_estado_efectivo": estado_efectivo,
    }

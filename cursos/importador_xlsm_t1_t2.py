import io
import json
import re
import unicodedata
import openpyxl
from decimal import Decimal
from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.middleware.csrf import get_token
from django.utils.html import escape

from .models import (
    ConfiguracionAcademica,
    CursoBGU,
    EstudiantePerfil,
    Evaluacion,
    PromedioTrimestralMatematica,
    ResultadoEvaluacion,
)


def _norm_txt(txt):
    s = str(txt or "").strip().upper()
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    s = re.sub(r"[^A-Z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _clave_curso_canonica(nombre):
    s = _norm_txt(nombre)
    # Unificar niveles: PRIMERO/1ERO/1RO -> 1, SEGUNDO/2DO -> 2, TERCERO/3ERO/3RO -> 3
    s = re.sub(r"\b(PRIMERO|1ERO|1RO|1)\b", "1", s)
    s = re.sub(r"\b(SEGUNDO|2DO|2)\b", "2", s)
    s = re.sub(r"\b(TERCERO|3ERO|3RO|3)\b", "3", s)
    # Quitar palabras de relleno institucional
    for w in ("BACHILLERATO", "BACH", "BGU", "TECNICO", "BT", "DE", "Y"):
        s = re.sub(rf"\b{w}\b", " ", s)
    # Normalizar especialidades abreviadas
    s = s.replace("CONTABILIDAD", "CONT").replace("INFORMATICA", "INF").replace("INFORM", "INF")
    s = s.replace("AGROPECUARIA", "AGROP").replace("COMERCIALIZACION VENTAS", "COMVTAS").replace("COM VTAS", "COMVTAS")
    return re.sub(r"\s+", "", s)


def _buscar_curso_por_excel(nombre_excel, nombres_estudiantes_excel):
    cursos = list(CursoBGU.objects.exclude(nombre__icontains="GRADUADOS"))
    if nombre_excel:
        clave_xl = _clave_curso_canonica(nombre_excel)
        for c in cursos:
            if _clave_curso_canonica(c.nombre) == clave_xl:
                return c
        # Coincidencia parcial por nivel + paralelo + primeras letras especialidad
        for c in cursos:
            cc = _clave_curso_canonica(c.nombre)
            if clave_xl and cc and (clave_xl in cc or cc in clave_xl):
                return c

    # Respaldo: detectar curso por coincidencia de estudiantes de la nomina
    if nombres_estudiantes_excel:
        set_xl = {_norm_txt(n) for n in nombres_estudiantes_excel if _norm_txt(n)}
        mejor_curso = None
        mejor_hits = 0
        for c in cursos:
            ests = EstudiantePerfil.objects.filter(curso=c, retirado=False)
            hits = 0
            for e in ests:
                nom_db = _norm_txt(getattr(e, "apellidos_nombres", "") or e.nombre_completo)
                if nom_db in set_xl:
                    hits += 1
            if hits > mejor_hits:
                mejor_hits = hits
                mejor_curso = c
        if mejor_hits >= 3:
            return mejor_curso
    return None


def _to_float_nota(val):
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        v = float(val)
        if 0.0 <= v <= 10.0:
            return round(v, 2)
        return None
    s = str(val).strip().replace(",", ".")
    if not s or s.startswith("#") or s.startswith("="):
        return None
    try:
        v = float(s)
        if 0.0 <= v <= 10.0:
            return round(v, 2)
    except Exception:
        pass
    return None


def _encontrar_hoja_trimestre(wb, trim_cod):
    for name in wb.sheetnames:
        n = _norm_txt(name)
        if trim_cod == "I" and ("1ER" in n or "PRIMER" in n or n == "I TRIM"):
            return wb[name]
        if trim_cod == "II" and ("2DO" in n or "SEGUNDO" in n or n == "II TRIM"):
            return wb[name]
    return None


def _extraer_datos_hoja_trimestre(ws):
    curso_excel = ""
    try:
        c3_val = ws.cell(row=4, column=3).value
        if c3_val:
            curso_excel = str(c3_val).strip()
        else:
            for col_i in range(2, 8):
                v = ws.cell(row=4, column=col_i).value
                if v and any(k in _norm_txt(v) for k in ("BACH", "BGU", "PRIMERO", "SEGUNDO", "TERCERO")):
                    curso_excel = str(v).strip()
                    break
    except Exception:
        pass

    registros = []
    for r in range(10, ws.max_row + 1):
        nom_raw = ws.cell(row=r, column=2).value
        if not nom_raw:
            continue
        nom_str = str(nom_raw).strip()
        if not nom_str or nom_str.isdigit():
            continue
        nom_norm = _norm_txt(nom_str)
        if any(stop in nom_norm for stop in ("PROMEDIO", "FIRMA", "DOCENTE", "RECTOR", "VICERRECTOR", "TOTAL")):
            break

        # Columnas oficiales de la plantilla institucional:
        # C15 (O): Promedio Parcial (100%) -> PROM_FORM
        # C20 (T): PROY. INTERD. (FASE 1) FINAL -> PROYECTO
        # C25 (Y): EVALUACION TRIMESTRAL FINAL -> EXAMEN
        # C28 (AB): PROM. TRIM. (100%) -> PROM_TRIM
        prom_form = _to_float_nota(ws.cell(row=r, column=15).value)
        proyecto = _to_float_nota(ws.cell(row=r, column=20).value)
        examen = _to_float_nota(ws.cell(row=r, column=25).value)
        prom_trim = _to_float_nota(ws.cell(row=r, column=28).value)

        if any(v is not None for v in (prom_form, proyecto, examen, prom_trim)):
            if prom_trim is None and prom_form is not None:
                p_val = proyecto or 0.0
                e_val = examen or 0.0
                prom_trim = round((prom_form * 0.70) + (p_val * 0.15) + (e_val * 0.15), 2)
            registros.append({
                "nombre_raw": nom_str,
                "nombre_norm": nom_norm,
                "prom_form": prom_form if prom_form is not None else 0.0,
                "proyecto": proyecto if proyecto is not None else 0.0,
                "examen": examen if examen is not None else 0.0,
                "prom_trim": prom_trim if prom_trim is not None else 0.0,
            })
    return curso_excel, registros


def _emparejar_estudiante(nom_norm, mapa_exacto, lista_curso):
    if nom_norm in mapa_exacto:
        return mapa_exacto[nom_norm]
    tokens_xl = set(nom_norm.split())
    if len(tokens_xl) < 2:
        return None
    mejor = None
    mejor_score = 0
    for est, nom_db in lista_curso:
        tokens_db = set(nom_db.split())
        comunes = len(tokens_xl & tokens_db)
        if comunes >= 3 and comunes > mejor_score:
            mejor_score = comunes
            mejor = est
    return mejor


def guardar_notas_importadas_trimestre(curso, trim_cod, registros):
    prefijo = f"[Nota Manual T{1 if trim_cod == 'I' else 2}] "
    evs = {}
    for campo in ("PROM_FORM", "PROYECTO", "EXAMEN", "PROM_TRIM"):
        ev_obj, _ = Evaluacion.objects.get_or_create(
            curso=curso,
            trimestre=trim_cod,
            titulo=f"{prefijo}{campo}",
            defaults={
                "descripcion": f"Importado desde Excel Institucional ({trim_cod} Trimestre - {campo}).",
                "enlace_externo": "",
            },
        )
        evs[campo] = ev_obj

    ests_curso = list(EstudiantePerfil.objects.filter(curso=curso))
    mapa_exacto = {}
    lista_curso = []
    for e in ests_curso:
        n_db = _norm_txt(getattr(e, "apellidos_nombres", "") or e.nombre_completo)
        if n_db:
            mapa_exacto[n_db] = e
            lista_curso.append((e, n_db))

    importados = 0
    no_encontrados = []

    with transaction.atomic():
        for reg in registros:
            est = _emparejar_estudiante(reg["nombre_norm"], mapa_exacto, lista_curso)
            if not est:
                no_encontrados.append(reg["nombre_raw"])
                continue

            valores = {
                "PROM_FORM": reg["prom_form"],
                "PROYECTO": reg["proyecto"],
                "EXAMEN": reg["examen"],
                "PROM_TRIM": reg["prom_trim"],
            }
            for campo, val in valores.items():
                ResultadoEvaluacion.objects.update_or_create(
                    evaluacion=evs[campo],
                    estudiante=est,
                    defaults={
                        "nota_obtenida": val,
                        "nota_original": val,
                    },
                )

            # Actualizar tambien PromedioTrimestralMatematica para consolidado anual
            ptm, _ = PromedioTrimestralMatematica.objects.get_or_create(estudiante=est)
            dec_trim = Decimal(str(round(reg["prom_trim"], 2)))
            if trim_cod == "I":
                ptm.trimestre_1 = dec_trim
            elif trim_cod == "II":
                ptm.trimestre_2 = dec_trim
            ptm.save()
            importados += 1

    return importados, no_encontrados


def obtener_notas_manuales_por_trimestre(est_ids, trim_cod):
    if trim_cod == "III":
        from .tercer_trimestre import obtener_notas_manuales_t3
        return obtener_notas_manuales_t3(est_ids)

    mapa = {str(int(eid)): {} for eid in est_ids}
    if not mapa or trim_cod not in ("I", "II"):
        return mapa

    prefijo = f"[Nota Manual T{1 if trim_cod == 'I' else 2}] "
    qs = (
        ResultadoEvaluacion.objects.filter(
            estudiante_id__in=[int(k) for k in mapa.keys()],
            evaluacion__trimestre=trim_cod,
            evaluacion__titulo__startswith=prefijo,
        )
        .select_related("evaluacion")
    )
    for r in qs:
        campo = r.evaluacion.titulo.replace(prefijo, "", 1).strip().upper()
        mapa[str(r.estudiante_id)][campo] = round(float(r.nota_obtenida or 0.0), 2)
    return mapa


def guardar_nota_manual_t12_desde_request(request):
    try:
        data = json.loads(request.body or "{}")
    except Exception:
        return None

    trim_cod = str(data.get("trimestre") or request.session.get("trimestre_vista") or request.session.get("trimestre") or "").strip().upper()
    if trim_cod not in ("I", "II"):
        return None

    est_id = data.get("estudiante_id")
    tipo = str(data.get("tipo") or "").strip().upper()
    if tipo == "PROY":
        tipo = "PROYECTO"
    elif tipo == "EXAM":
        tipo = "EXAMEN"
    if not est_id or tipo not in ("PROM_FORM", "PROYECTO", "EXAMEN", "PROM_TRIM"):
        return None

    try:
        nota = float(str(data.get("nota", 0)).replace(",", "."))
    except Exception:
        nota = 0.0
    nota = max(0.0, min(10.0, round(nota, 2)))

    est = EstudiantePerfil.objects.select_related("curso").filter(id=est_id).first()
    if not est or not est.curso:
        return JsonResponse({"ok": False, "error": "Estudiante no encontrado"}, status=404)

    prefijo = f"[Nota Manual T{1 if trim_cod == 'I' else 2}] "
    ev_obj, _ = Evaluacion.objects.get_or_create(
        curso=est.curso,
        trimestre=trim_cod,
        titulo=f"{prefijo}{tipo}",
        defaults={"descripcion": f"Edicion manual {trim_cod} Trimestre ({tipo})."},
    )
    ResultadoEvaluacion.objects.update_or_create(
        evaluacion=ev_obj,
        estudiante=est,
        defaults={"nota_obtenida": nota, "nota_original": nota},
    )

    # Recalcular PROM_TRIM y sincronizar PromedioTrimestralMatematica
    notas_est = obtener_notas_manuales_por_trimestre([est.id], trim_cod).get(str(est.id), {})
    pf = float(notas_est.get("PROM_FORM", 0.0))
    pr = float(notas_est.get("PROYECTO", 0.0))
    ex = float(notas_est.get("EXAMEN", 0.0))
    pt_nuevo = round((pf * 0.70) + (pr * 0.15) + (ex * 0.15), 2)

    ev_pt, _ = Evaluacion.objects.get_or_create(
        curso=est.curso,
        trimestre=trim_cod,
        titulo=f"{prefijo}PROM_TRIM",
        defaults={"descripcion": f"Promedio Trimestral {trim_cod}"},
    )
    ResultadoEvaluacion.objects.update_or_create(
        evaluacion=ev_pt,
        estudiante=est,
        defaults={"nota_obtenida": pt_nuevo, "nota_original": pt_nuevo},
    )
    ptm, _ = PromedioTrimestralMatematica.objects.get_or_create(estudiante=est)
    if trim_cod == "I":
        ptm.trimestre_1 = Decimal(str(pt_nuevo))
    else:
        ptm.trimestre_2 = Decimal(str(pt_nuevo))
    ptm.save()

    return JsonResponse({"ok": True, "nota": nota, "tipo": tipo, "promedio": pt_nuevo})


@staff_member_required(login_url="/admin/login/")
def vista_importar_excel_t1_t2(request):
    resultados_html = []

    if request.method == "POST":
        archivos = request.FILES.getlist("archivos_xlsm")
        modo_trim = (request.POST.get("trimestres_importar") or "AMBOS").strip().upper()
        trims_a_procesar = ["I", "II"] if modo_trim == "AMBOS" else ([modo_trim] if modo_trim in ("I", "II") else ["I", "II"])

        if not archivos:
            resultados_html.append(
                '<div style="padding:14px;border-radius:12px;background:#fee2e2;color:#991b1b;font-weight:700;">'
                'Selecciona al menos un archivo .xlsm o .xlsx de tu instituci&oacute;n.'
                '</div>'
            )
        else:
            for f_obj in archivos:
                nombre_arch = escape(f_obj.name)
                try:
                    wb = openpyxl.load_workbook(io.BytesIO(f_obj.read()), data_only=True, read_only=True)
                    detalles_archivo = []
                    for t_cod in trims_a_procesar:
                        ws = _encontrar_hoja_trimestre(wb, t_cod)
                        if ws is None:
                            detalles_archivo.append(f"<li><strong>{t_cod} Trimestre:</strong> No se encontr&oacute; la hoja correspondiente.</li>")
                            continue
                        curso_xl, registros = _extraer_datos_hoja_trimestre(ws)
                        curso_db = _buscar_curso_por_excel(curso_xl, [r["nombre_raw"] for r in registros])
                        if not curso_db:
                            detalles_archivo.append(
                                f"<li><strong>{t_cod} Trimestre:</strong> No se pudo identificar el curso (<code>{escape(curso_xl or 'Sin encabezado')}</code>).</li>"
                            )
                            continue
                        imp_cnt, no_enc = guardar_notas_importadas_trimestre(curso_db, t_cod, registros)
                        extra_no = ""
                        if no_enc:
                            muestra_no = ", ".join(escape(x) for x in no_enc[:5])
                            extra_no = f" <span style='color:#b45309;'>({len(no_enc)} no coincidieron en n&oacute;mina: {muestra_no})</span>"
                        detalles_archivo.append(
                            f"<li><strong>{t_cod} Trimestre &rarr; {escape(curso_db.nombre)}:</strong> "
                            f"<span style='color:#059669;font-weight:800;'>{imp_cnt} estudiantes importados</span> "
                            f"(Prom. Form., Proy. Int., Examen y Prom. Trim.).{extra_no}</li>"
                        )
                    wb.close()
                    resultados_html.append(
                        f'<div style="padding:14px 16px;border-radius:12px;background:#f0fdf4;border:1px solid #86efac;margin-bottom:10px;">'
                        f'<div style="font-weight:800;color:#065f46;margin-bottom:6px;">&#128196; {nombre_arch}</div>'
                        f'<ul style="margin:0;padding-left:20px;font-size:13.5px;color:#0f172a;line-height:1.55;">{"".join(detalles_archivo)}</ul>'
                        f'</div>'
                    )
                except Exception as exc:
                    resultados_html.append(
                        f'<div style="padding:14px 16px;border-radius:12px;background:#fef2f2;border:1px solid #fca5a5;margin-bottom:10px;color:#991b1b;">'
                        f'<strong>Error leyendo {nombre_arch}:</strong> {escape(str(exc))}'
                        f'</div>'
                    )

    csrf_tok = get_token(request)
    html = f"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Importar Excel Institucional (I y II Trimestre)</title>
  <style>
    body{{margin:0;font-family:"Segoe UI",system-ui,sans-serif;background:#f1f5f9;color:#0f172a;padding:24px 16px;}}
    .wrap{{max-width:920px;margin:0 auto;}}
    .top{{background:linear-gradient(135deg,#0f172a,#1e3a8a);color:#fff;padding:22px 26px;border-radius:18px;display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:14px;margin-bottom:18px;}}
    .card{{background:#fff;border-radius:16px;padding:22px;box-shadow:0 8px 24px rgba(15,23,42,.06);border:1px solid #e2e8f0;margin-bottom:18px;}}
    .btn{{padding:11px 20px;border-radius:10px;border:none;font-weight:800;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center;gap:8px;font-size:14px;}}
    .btn-back{{background:rgba(255,255,255,.15);color:#fff;border:1px solid rgba(255,255,255,.3);}}
    .btn-up{{background:linear-gradient(135deg,#0284c7,#2563eb);color:#fff;box-shadow:0 6px 16px rgba(37,99,235,.28);}}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="top">
      <div>
        <div style="font-size:12px;font-weight:800;color:#7dd3fc;text-transform:uppercase;">U.E. Dr. Enrique Noboa &bull; Matem&aacute;tica</div>
        <h1 style="margin:4px 0;font-size:23px;">&#128229; Importar Excel Institucional (I y II Trimestre)</h1>
        <p style="margin:0;font-size:13px;color:#cbd5e1;">Carga uno o varios archivos <strong>.xlsm</strong> de tus cursos para llenar autom&aacute;ticamente las 4 columnas finales.</p>
      </div>
      <a href="/docente/" class="btn btn-back">&larr; Volver al Panel Docente</a>
    </div>

    {"".join(resultados_html)}

    <div class="card">
      <form method="post" enctype="multipart/form-data">
        <input type="hidden" name="csrfmiddlewaretoken" value="{csrf_tok}">

        <div style="margin-bottom:16px;">
          <label style="display:block;font-weight:800;font-size:14px;margin-bottom:6px;">1. Selecciona los archivos .xlsm de tus cursos (puedes marcar varios a la vez):</label>
          <input type="file" name="archivos_xlsm" accept=".xlsm,.xlsx" multiple required style="padding:12px;border:2px dashed #94a3b8;border-radius:12px;width:100%;box-sizing:border-box;background:#f8fafc;font-weight:700;">
        </div>

        <div style="margin-bottom:18px;">
          <label style="display:block;font-weight:800;font-size:14px;margin-bottom:6px;">2. Trimestres a importar desde cada archivo:</label>
          <select name="trimestres_importar" style="padding:10px 14px;border-radius:10px;border:1.5px solid #cbd5e1;font-weight:700;font-size:14px;">
            <option value="AMBOS" selected>I Trimestre y II Trimestre (Hojas "1er. Trim." y "2do. Trim.")</option>
            <option value="I">Solo I Trimestre (Hoja "1er. Trim.")</option>
            <option value="II">Solo II Trimestre (Hoja "2do. Trim.")</option>
          </select>
        </div>

        <div style="padding:12px 14px;border-radius:10px;background:#eff6ff;border:1px solid #bfdbfe;font-size:13px;color:#1e3a8a;margin-bottom:18px;">
          <strong>Columnas que se importar&aacute;n autom&aacute;ticamente:</strong><br>
          &bull; Columna O (<code>Promedio Parcial 100%</code>) &rarr; <strong>PROM. FORM. (100%)</strong><br>
          &bull; Columna T (<code>PROY. INTERD. FINAL</code>) &rarr; <strong>PROY. INT. (MANUAL)</strong><br>
          &bull; Columna Y (<code>EVALUACI&Oacute;N TRIMESTRAL FINAL</code>) &rarr; <strong>EXAMEN (MANUAL)</strong><br>
          &bull; Columna AB (<code>PROM. TRIM. 100%</code>) &rarr; <strong>PROM. TRIM. (100%)</strong><br>
          <em>Tu III Trimestre actual permanece 100% intacto.</em>
        </div>

        <button type="submit" class="btn btn-up">&#128640; Subir e Importar Calificaciones</button>
      </form>
    </div>
  </div>
</body>
</html>"""
    return HttpResponse(html)

import json
import os
import re
from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction
from django.db.models import Avg
from django.http import HttpResponse
from django.middleware.csrf import get_token
from django.shortcuts import redirect
from django.utils import timezone
from django.utils.html import escape

from .models import (
    ConfiguracionAcademica,
    CursoBGU,
    EntregaTarea,
    EstudiantePerfil,
    PromedioTrimestralMatematica,
    RegistroPizarra,
    ResultadoEvaluacion,
)


def _obtener_cfg_request(request):
    cfg = getattr(request, "_cfg_academica_cache", None)
    if cfg is None:
        cfg = ConfiguracionAcademica.obtener()
        try:
            request._cfg_academica_cache = cfg
        except Exception:
            pass
    return cfg


def obtener_trimestre_vista(request, permitir_todos=False):
    raw = (request.GET.get("trimestre") or "").strip().upper()
    mapa = {
        "1": "I", "I": "I", "1ER": "I", "T1": "I",
        "2": "II", "II": "II", "2DO": "II", "T2": "II",
        "3": "III", "III": "III", "3ER": "III", "T3": "III",
    }
    if raw in mapa:
        return mapa[raw]
    if raw in ("TODOS", "ALL", "ANUAL") and permitir_todos:
        return "TODOS"
    try:
        cfg = _obtener_cfg_request(request)
        if cfg and cfg.trimestre_activo in ("I", "II", "III"):
            return cfg.trimestre_activo
    except Exception:
        pass
    return "III"


def _parsear_curso_siguiente(nombre_curso):
    txt = (nombre_curso or "").strip()
    m = re.match(r"^\s*(1|2|3)\s*(ro|do|ero)?\s*(BGU|BACHILLERATO)?\s*(.*)$", txt, re.IGNORECASE)
    if not m:
        return None, txt
    nivel = int(m.group(1))
    resto = (m.group(4) or "").strip()
    if nivel == 1:
        return 2, f"2do BGU {resto}".strip()
    if nivel == 2:
        return 3, f"3ro BGU {resto}".strip()
    if nivel == 3:
        return 4, "3ro BGU - GRADUADOS (Hist\u00f3rico)"
    return None, txt


def _buscar_o_crear_curso_destino(nombre_destino):
    if "GRADUADOS" in nombre_destino.upper():
        c, _ = CursoBGU.objects.get_or_create(nombre="3ro BGU - GRADUADOS (Hist\u00f3rico)")
        return c
    norm_dest = re.sub(r"[^A-Z0-9]", "", nombre_destino.upper())
    for c in CursoBGU.objects.all():
        norm_c = re.sub(r"[^A-Z0-9]", "", (c.nombre or "").upper())
        if norm_c == norm_dest:
            return c
    return CursoBGU.objects.create(nombre=nombre_destino)


def _precargar_notas_anuales(estudiantes, prom_map):
    sin_prom = []
    for est in estudiantes:
        ptm = prom_map.get(est.id)
        if ptm:
            if ptm.promedio_anual is not None or ptm.promedio_final is not None:
                continue
            if any(v is not None for v in (ptm.trimestre_1, ptm.trimestre_2, ptm.trimestre_3)):
                continue
        sin_prom.append(est.id)
    cache = {}
    if not sin_prom:
        return cache
    for eid in sin_prom:
        cache[eid] = []
    for eid, val in EntregaTarea.objects.filter(estudiante_id__in=sin_prom).values_list("estudiante_id", "nota_calculada"):
        if val is not None:
            cache[eid].append(float(val))
    for eid, val in ResultadoEvaluacion.objects.filter(estudiante_id__in=sin_prom).exclude(evaluacion__titulo__startswith="[Nota Manual").values_list("estudiante_id", "nota_obtenida"):
        if val is not None:
            cache[eid].append(float(val))
    for row in RegistroPizarra.objects.filter(estudiante_id__in=sin_prom).order_by().values("estudiante_id").annotate(p=Avg("nota_cuanti")):
        if row["p"] is not None:
            cache[row["estudiante_id"]].append(float(row["p"]))
    return cache


def _calcular_promedio_anual_estudiante(est, prom_map, notas_cache=None):
    ptm = prom_map.get(est.id)
    if ptm:
        if ptm.promedio_anual is not None:
            return float(ptm.promedio_anual), (ptm.observacion_anual or ptm.observacion or "")
        if ptm.promedio_final is not None:
            return float(ptm.promedio_final), (ptm.observacion or "")
        vals = [float(v) for v in (ptm.trimestre_1, ptm.trimestre_2, ptm.trimestre_3) if v is not None]
        if vals:
            return round(sum(vals) / len(vals), 2), ""

    if notas_cache is not None:
        notas = notas_cache.get(est.id) or []
    else:
        notas = []
        for r in EntregaTarea.objects.filter(estudiante=est).values_list("nota_calculada", flat=True):
            if r is not None:
                notas.append(float(r))
        for r in ResultadoEvaluacion.objects.filter(estudiante=est).exclude(evaluacion__titulo__startswith="[Nota Manual").values_list("nota_obtenida", flat=True):
            if r is not None:
                notas.append(float(r))
        p_piz = RegistroPizarra.objects.filter(estudiante=est).aggregate(p=Avg("nota_cuanti"))["p"]
        if p_piz is not None:
            notas.append(float(p_piz))
    if notas:
        return round(sum(notas) / len(notas), 2), "Calculado de actividades"
    return 0.0, "Sin calificaciones"


@staff_member_required(login_url="/admin/login/")
def vista_cambiar_trimestre(request):
    cfg = ConfiguracionAcademica.obtener()
    nuevo_t = (request.POST.get("trimestre") or request.GET.get("trimestre") or "").strip().upper()
    nuevo_anio = (request.POST.get("anio_lectivo") or request.GET.get("anio_lectivo") or "").strip()
    next_url = (request.POST.get("next") or request.GET.get("next") or "/docente/").strip()

    cambios = []
    if nuevo_t in ("I", "II", "III"):
        cfg.trimestre_activo = nuevo_t
        cambios.append("trimestre_activo")
    if nuevo_anio:
        cfg.anio_lectivo = nuevo_anio[:30]
        cambios.append("anio_lectivo")
    if cambios:
        cfg.save(update_fields=cambios + ["actualizado_en"])

    sep = "&" if "?" in next_url else "?"
    if "trimestre=" in next_url:
        next_url = re.sub(r"trimestre=[A-Za-z0-9]+", f"trimestre={cfg.trimestre_activo}", next_url)
    else:
        next_url = f"{next_url}{sep}trimestre={cfg.trimestre_activo}"
    resp = redirect(next_url)
    resp["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    resp["Pragma"] = "no-cache"
    return resp


@staff_member_required(login_url="/admin/login/")
def vista_promocion_cursos(request):
    cfg = ConfiguracionAcademica.obtener()
    cursos = list(CursoBGU.objects.exclude(nombre__icontains="GRADUADOS").order_by("nombre"))
    curso_id = (request.GET.get("curso_id") or request.POST.get("curso_id") or "").strip()

    m_anio = re.match(r"^(\d{4})-(\d{4})$", cfg.anio_lectivo.strip())
    anio_siguiente_sug = f"{int(m_anio.group(1))+1}-{int(m_anio.group(2))+1}" if m_anio else "2027-2028"

    estudiantes_qs = EstudiantePerfil.objects.select_related("curso").filter(retirado=False).exclude(
        cedula="0912457215"
    ).exclude(apellidos_nombres__icontains="PRUEBA DOCENTE").exclude(curso__nombre__icontains="GRADUADOS")

    if curso_id.isdigit():
        estudiantes_qs = estudiantes_qs.filter(curso_id=int(curso_id))

    estudiantes = list(estudiantes_qs.order_by("curso__nombre", "apellidos_nombres"))
    est_ids_prom = [e.id for e in estudiantes]
    prom_map = {
        p.estudiante_id: p
        for p in PromedioTrimestralMatematica.objects.filter(estudiante_id__in=est_ids_prom)
    }
    notas_cache = _precargar_notas_anuales(estudiantes, prom_map)

    if request.method == "POST" and request.POST.get("accion") == "ejecutar_promocion":
        ids_promover = set(int(x) for x in request.POST.getlist("promover_ids") if x.isdigit())
        nuevo_anio = (request.POST.get("nuevo_anio_lectivo") or anio_siguiente_sug).strip()
        reiniciar_t1 = request.POST.get("reiniciar_trimestre_1") == "1"

        respaldo_dir = os.path.join(settings.MEDIA_ROOT, "respaldos_promocion")
        os.makedirs(respaldo_dir, exist_ok=True)
        ts = timezone.localtime(timezone.now()).strftime("%Y%m%d_%H%M%S")
        respaldo_path = os.path.join(respaldo_dir, f"respaldo_promocion_{cfg.anio_lectivo}_{ts}.json")

        snapshot = []
        promovidos_cnt = 0
        graduados_cnt = 0
        reprobados_cnt = 0

        with transaction.atomic():
            for est in estudiantes:
                prom_val, obs_txt = _calcular_promedio_anual_estudiante(est, prom_map, notas_cache)
                nivel_dest, nombre_dest = _parsear_curso_siguiente(est.curso.nombre)
                seleccionado = est.id in ids_promover

                snapshot.append({
                    "estudiante_id": est.id,
                    "cedula": est.cedula,
                    "apellidos_nombres": est.nombre_completo,
                    "curso_origen": est.curso.nombre,
                    "promedio_anual": prom_val,
                    "observacion": obs_txt,
                    "promovido": seleccionado,
                    "curso_destino": nombre_dest if seleccionado else est.curso.nombre,
                })

                if seleccionado and nivel_dest is not None:
                    curso_dest = _buscar_o_crear_curso_destino(nombre_dest)
                    est.curso = curso_dest
                    if nivel_dest == 4:
                        est.retirado = True
                        est.save(update_fields=["curso", "retirado"])
                        graduados_cnt += 1
                    else:
                        est.save(update_fields=["curso"])
                        promovidos_cnt += 1
                else:
                    reprobados_cnt += 1

            with open(respaldo_path, "w", encoding="utf-8") as rf:
                json.dump({
                    "fecha": ts,
                    "anio_cerrado": cfg.anio_lectivo,
                    "nuevo_anio": nuevo_anio,
                    "registros": snapshot,
                }, rf, ensure_ascii=False, indent=2)

            if nuevo_anio:
                cfg.anio_lectivo = nuevo_anio
            if reiniciar_t1:
                cfg.trimestre_activo = "I"
            cfg.save()

        messages.success(
            request,
            f"Promoci\u00f3n ejecutada: {promovidos_cnt} promovidos, {graduados_cnt} graduados (3ro BGU) y {reprobados_cnt} permanecen en su curso. Respaldo guardado."
        )
        return redirect("/docente/promocion-cursos/")

    filas_html = []
    tot_prom = 0
    tot_grad = 0
    tot_rep = 0

    for idx, est in enumerate(estudiantes, 1):
        prom_val, obs_txt = _calcular_promedio_anual_estudiante(est, prom_map, notas_cache)
        nivel_dest, nombre_dest = _parsear_curso_siguiente(est.curso.nombre)
        aprobado = prom_val >= 7.0 and "REPROB" not in obs_txt.upper()
        if aprobado:
            if nivel_dest == 4:
                tot_grad += 1
                badge = '<span style="background:#dbeafe;color:#1e40af;padding:3px 9px;border-radius:999px;font-weight:800;font-size:11px;">&#127891; GRADUADO</span>'
            else:
                tot_prom += 1
                badge = '<span style="background:#dcfce7;color:#166534;padding:3px 9px;border-radius:999px;font-weight:800;font-size:11px;">&#9989; PROMOVIDO</span>'
        else:
            tot_rep += 1
            badge = '<span style="background:#fee2e2;color:#991b1b;padding:3px 9px;border-radius:999px;font-weight:800;font-size:11px;">&#9888; REPITE CURSO</span>'

        chk = "checked" if aprobado else ""
        color_p = "#059669" if prom_val >= 7 else "#dc2626"
        destino_txt = escape(nombre_dest) if aprobado else f"Permanece en {escape(est.curso.nombre)}"
        filas_html.append(f"""
        <tr style="border-bottom:1px solid #e2e8f0;">
          <td style="padding:10px;text-align:center;"><input type="checkbox" name="promover_ids" value="{est.id}" {chk} style="width:17px;height:17px;cursor:pointer;"></td>
          <td style="padding:10px;font-weight:700;color:#475569;">{idx}</td>
          <td style="padding:10px;font-weight:700;color:#0f172a;">{escape(est.nombre_completo)}<br><span style="font-size:11px;color:#64748b;">C.I. {escape(est.cedula)}</span></td>
          <td style="padding:10px;font-size:13px;color:#334155;">{escape(est.curso.nombre)}</td>
          <td style="padding:10px;text-align:center;font-weight:900;font-size:15px;color:{color_p};">{prom_val:.2f}</td>
          <td style="padding:10px;text-align:center;">{badge}</td>
          <td style="padding:10px;font-size:13px;font-weight:700;color:#1e3a8a;">{destino_txt}</td>
        </tr>
        """)

    opts_cursos = ['<option value="">-- Todos los cursos activos --</option>']
    for c in cursos:
        sel = "selected" if str(c.id) == curso_id else ""
        opts_cursos.append(f'<option value="{c.id}" {sel}>{escape(c.nombre)}</option>')

    csrf_tok = get_token(request)
    tbody_str = "".join(filas_html) if filas_html else '<tr><td colspan="7" style="padding:24px;text-align:center;color:#64748b;">No hay estudiantes activos en este filtro.</td></tr>'

    html = f"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Promoci&oacute;n de A&ntilde;o Lectivo - U.E. Dr. Enrique Noboa</title>
  <style>
    body{{margin:0;font-family:"Segoe UI",system-ui,sans-serif;background:#f1f5f9;color:#0f172a;padding:24px 16px;}}
    .wrap{{max-width:1180px;margin:0 auto;}}
    .top{{background:linear-gradient(135deg,#0f172a,#1e3a8a);color:#fff;padding:22px 26px;border-radius:18px;display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:14px;margin-bottom:18px;}}
    .card{{background:#fff;border-radius:16px;padding:20px;box-shadow:0 8px 24px rgba(15,23,42,.06);border:1px solid #e2e8f0;margin-bottom:18px;}}
    .kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin-bottom:18px;}}
    .kpi{{background:#fff;padding:14px 16px;border-radius:14px;border:1px solid #e2e8f0;}}
    .kpi strong{{display:block;font-size:24px;margin-top:4px;}}
    .btn{{padding:10px 18px;border-radius:10px;border:none;font-weight:800;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center;gap:8px;font-size:13.5px;}}
    .btn-back{{background:rgba(255,255,255,.15);color:#fff;border:1px solid rgba(255,255,255,.3);}}
    .btn-exec{{background:linear-gradient(135deg,#059669,#10b981);color:#fff;box-shadow:0 6px 16px rgba(5,150,105,.28);}}
    table{{width:100%;border-collapse:collapse;}}
    th{{background:#0f172a;color:#fff;padding:11px 10px;text-align:left;font-size:12px;text-transform:uppercase;}}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="top">
      <div>
        <div style="font-size:12px;font-weight:800;color:#7dd3fc;text-transform:uppercase;">Cierre de A&ntilde;o Lectivo &bull; U.E. Dr. Enrique Noboa</div>
        <h1 style="margin:4px 0;font-size:24px;">&#127891; Promoci&oacute;n Autom&aacute;tica de Estudiantes</h1>
        <p style="margin:0;font-size:13px;color:#cbd5e1;">A&ntilde;o lectivo vigente: <strong>{escape(cfg.anio_lectivo)}</strong> &bull; Revisa la vista previa antes de confirmar.</p>
      </div>
      <a href="/docente/" class="btn btn-back">&larr; Volver al Panel Docente</a>
    </div>

    <div class="kpis">
      <div class="kpi"><span style="font-size:12px;color:#64748b;font-weight:700;">Total N&oacute;mina Revisada</span><strong>{len(estudiantes)}</strong></div>
      <div class="kpi"><span style="font-size:12px;color:#059669;font-weight:700;">&#9989; Promovidos (1ro&rarr;2do / 2do&rarr;3ro)</span><strong style="color:#059669;">{tot_prom}</strong></div>
      <div class="kpi"><span style="font-size:12px;color:#1d4ed8;font-weight:700;">&#127891; Graduados (3ro BGU)</span><strong style="color:#1d4ed8;">{tot_grad}</strong></div>
      <div class="kpi"><span style="font-size:12px;color:#dc2626;font-weight:700;">&#9888; Repiten Curso (&lt; 7.00)</span><strong style="color:#dc2626;">{tot_rep}</strong></div>
    </div>

    <div class="card">
      <form method="get" style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;">
        <label style="font-weight:800;font-size:13px;">Filtrar Curso:</label>
        <select name="curso_id" onchange="this.form.submit()" style="padding:9px 12px;border-radius:10px;border:1.5px solid #cbd5e1;font-weight:700;">
          {"".join(opts_cursos)}
        </select>
      </form>
    </div>

    <form method="post" onsubmit="return confirm('Confirmas ejecutar la promocion de los estudiantes seleccionados? Se creara un respaldo automatico previo.');">
      <input type="hidden" name="csrfmiddlewaretoken" value="{csrf_tok}">
      <input type="hidden" name="accion" value="ejecutar_promocion">
      <input type="hidden" name="curso_id" value="{escape(curso_id)}">

      <div class="card" style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:14px;background:#f8fafc;">
        <div style="display:flex;flex-wrap:wrap;gap:14px;align-items:center;">
          <div>
            <label style="display:block;font-size:11px;font-weight:800;color:#475569;text-transform:uppercase;">Nuevo A&ntilde;o Lectivo</label>
            <input type="text" name="nuevo_anio_lectivo" value="{escape(anio_siguiente_sug)}" style="padding:8px 12px;border-radius:8px;border:1.5px solid #94a3b8;font-weight:800;width:130px;">
          </div>
          <label style="display:flex;align-items:center;gap:8px;font-size:13px;font-weight:700;cursor:pointer;">
            <input type="checkbox" name="reiniciar_trimestre_1" value="1" checked style="width:17px;height:17px;">
            Iniciar el nuevo a&ntilde;o en <strong>I Trimestre</strong> autom&aacute;ticamente
          </label>
        </div>
        <button type="submit" class="btn btn-exec">&#128640; Ejecutar Promoci&oacute;n y Guardar Respaldo</button>
      </div>

      <div class="card" style="padding:0;overflow:hidden;">
        <div style="overflow-x:auto;">
          <table>
            <thead>
              <tr>
                <th style="text-align:center;width:44px;">Sel.</th>
                <th style="width:44px;">N&deg;</th>
                <th>Estudiante</th>
                <th>Curso Actual</th>
                <th style="text-align:center;">Prom. Anual</th>
                <th style="text-align:center;">Estado</th>
                <th>Curso Destino (Siguiente A&ntilde;o)</th>
              </tr>
            </thead>
            <tbody>
              {tbody_str}
            </tbody>
          </table>
        </div>
      </div>
    </form>
  </div>
</body>
</html>"""
    return HttpResponse(html)


def _reemplazar_json_notas_manuales(html_str, json_nuevo):
    marcador = 'id="notas-manuales-t3-data"'
    pos_id = html_str.find(marcador)
    if pos_id == -1:
        return html_str
    pos_gt = html_str.find(">", pos_id)
    if pos_gt == -1:
        return html_str
    pos_end = html_str.find("</script>", pos_gt)
    if pos_end == -1:
        return html_str
    return html_str[: pos_gt + 1] + json_nuevo + html_str[pos_end:]


def inyectar_barra_trimestres_docente(html_str, request):
    cfg = _obtener_cfg_request(request)
    t_vista = obtener_trimestre_vista(request, permitir_todos=True)
    ruta_actual = escape(request.get_full_path())

    if t_vista in ("I", "II") and 'id="notas-manuales-t3-data"' in html_str:
        try:
            from .importador_xlsm_t1_t2 import obtener_notas_manuales_por_trimestre
            est_ids_panel = [int(x) for x in set(re.findall(r'data-est-id="(\d+)"', html_str))]
            if not est_ids_panel:
                est_ids_panel = list(EstudiantePerfil.objects.values_list("id", flat=True))
            mapa_t12 = obtener_notas_manuales_por_trimestre(est_ids_panel, t_vista)
            json_t12 = json.dumps(mapa_t12)
            html_str = _reemplazar_json_notas_manuales(html_str, json_t12)
        except Exception:
            pass
    elif t_vista in ("III", "TODOS") and 'id="notas-manuales-t3-data"' in html_str:
        try:
            _m_vacio = re.search(r'id="notas-manuales-t3-data"[^>]*>(.*?)</script>', html_str, re.S)
            if _m_vacio and _m_vacio.group(1).strip() in ("", '""', "null"):
                from .tercer_trimestre import obtener_notas_manuales_t3
                _est_ids_t3 = [int(x) for x in set(re.findall(r'data-est-id="(\d+)"', html_str))]
                if not _est_ids_t3:
                    _est_ids_t3 = list(EstudiantePerfil.objects.values_list("id", flat=True))
                html_str = _reemplazar_json_notas_manuales(html_str, json.dumps(obtener_notas_manuales_t3(_est_ids_t3) or {}))
        except Exception:
            pass

    def _pill(cod, label):
        activo_vista = (t_vista == cod)
        es_default = (cfg.trimestre_activo == cod)
        bg = "#0284c7" if activo_vista else "rgba(255,255,255,0.08)"
        brd = "#38bdf8" if activo_vista else "rgba(148,163,184,0.35)"
        star = " &#9733; ACTIVO" if es_default else ""
        base_path = request.path
        q = request.GET.copy()
        q["trimestre"] = cod
        href = escape(f"{base_path}?{q.urlencode()}")
        return f'<a href="{href}" style="padding:6px 12px;border-radius:999px;background:{bg};border:1px solid {brd};color:#fff;text-decoration:none;font-size:12px;font-weight:800;">{label}{star}</a>'

    sel_i = "selected" if cfg.trimestre_activo == "I" else ""
    sel_ii = "selected" if cfg.trimestre_activo == "II" else ""
    sel_iii = "selected" if cfg.trimestre_activo == "III" else ""
    try:
        from django.middleware.csrf import get_token as _pd_get_csrf
        _csrf_tok = escape(_pd_get_csrf(request))
        _csrf_input = f'<input type="hidden" name="csrfmiddlewaretoken" value="{_csrf_tok}">'
    except Exception:
        _csrf_input = ""
    if t_vista in ("I", "II", "III") and t_vista != cfg.trimestre_activo:
        _btn_activar_vista = (
            '<form method="post" action="/docente/cambiar-trimestre/" style="display:inline-flex;margin:0;">'
            f"{_csrf_input}"
            f'<input type="hidden" name="next" value="{ruta_actual}">'
            f'<input type="hidden" name="trimestre" value="{t_vista}">'
            f'<button type="submit" title="Dejar {t_vista} Trimestre como ACTIVO en la base de datos" '
            'style="padding:5px 10px;border-radius:8px;border:none;background:#059669;color:#ffffff;'
            f'font-weight:800;font-size:12px;cursor:pointer;">&#9733; Activar {t_vista} Trimestre</button></form>'
        )
    else:
        _btn_activar_vista = ""

    barra = f"""
<div id="barra-etapa2-trimestres" style="position:fixed;top:0;left:0;right:0;z-index:9999;background:linear-gradient(90deg,#090d16,#172554);color:#f8fafc;padding:10px 16px;border-bottom:2px solid #38bdf8;box-shadow:0 4px 16px rgba(0,0,0,0.45);display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px;font-family:'Segoe UI',system-ui,sans-serif;font-size:12.5px;">
  <div style="display:flex;flex-wrap:wrap;align-items:center;gap:8px;">
    <span style="font-weight:800;color:#7dd3fc;">&#128197; A&ntilde;o {escape(cfg.anio_lectivo)} &bull; Ver Trimestre:</span>
    {_pill("I", "I Trimestre")}
    {_pill("II", "II Trimestre")}
    {_pill("III", "III Trimestre")}
    {_pill("TODOS", "Todo el A&ntilde;o")}
  </div>
  <div style="display:flex;flex-wrap:wrap;align-items:center;gap:8px;">
    <form method="post" action="/docente/cambiar-trimestre/" style="display:inline-flex;align-items:center;gap:6px;margin:0;">
      {_csrf_input}
      <input type="hidden" name="next" value="{ruta_actual}">
      <label title="Trimestre activo guardado en base de datos" style="color:#cbd5e1;font-weight:700;">Trimestre activo:</label>
      <select name="trimestre" onchange="this.form.submit()" style="padding:4px 8px;border-radius:8px;border:1px solid #38bdf8;background:#0f172a;color:#fff;font-weight:800;font-size:12px;cursor:pointer;">
        <option value="I" {sel_i}>I Trimestre</option>
        <option value="II" {sel_ii}>II Trimestre</option>
        <option value="III" {sel_iii}>III Trimestre</option>
      </select>
    </form>
    {_btn_activar_vista}
    <a href="/docente/importar-excel-trimestres/" style="padding:6px 12px;border-radius:8px;background:#d97706;color:#fff;text-decoration:none;font-weight:800;font-size:12px;">&#128229; Importar Excel (I y II Trim.)</a>
    <a href="/docente/promocion-cursos/" style="padding:6px 12px;border-radius:8px;background:#059669;color:#fff;text-decoration:none;font-weight:800;font-size:12px;">&#127891; Promoci&oacute;n de A&ntilde;o</a>
    <a href="/docente/nivelacion-3ero/" style="padding:6px 12px;border-radius:8px;background:#7c3aed;color:#fff;text-decoration:none;font-weight:800;font-size:12px;">&#127919; Nivelaci&oacute;n 3.&ordm;</a>
  </div>
</div>
<div id="barra-etapa2-spacer" style="height:54px;"></div>
<script>(function(){{function aj(){{var b=document.getElementById("barra-etapa2-trimestres"),s=document.getElementById("barra-etapa2-spacer");if(b&&s)s.style.height=b.offsetHeight+"px";}}aj();window.addEventListener("resize",aj);}})();</script>
"""
    _js_sync = """
<script>
(function () {
  var tv = "__TV__";
  var mapaNum = { I: "1", II: "2", III: "3" };
  var mapaTxt = { I: "1er", II: "2do", III: "3er" };
  var cal = String.fromCodePoint(0x1F4C5);
  var enye = String.fromCharCode(209);
  var mapaBadge = {
    I: [cal + " I TRIMESTRE", "linear-gradient(90deg,#0284c7,#0ea5e9)", "#ffffff"],
    II: [cal + " II TRIMESTRE", "linear-gradient(90deg,#059669,#10b981)", "#ffffff"],
    III: [cal + " III TRIMESTRE", "linear-gradient(90deg,#f59e0b,#d97706)", "#0f172a"],
    TODOS: [cal + " TODO EL A" + enye + "O", "linear-gradient(90deg,#7c3aed,#a855f7)", "#ffffff"]
  };
  function aplicarUI() {
    var rib = document.querySelector(".iii-trimestre-top-ribbon span");
    if (rib && mapaBadge[tv]) {
      rib.textContent = mapaBadge[tv][0];
      rib.style.background = mapaBadge[tv][1];
      rib.style.color = mapaBadge[tv][2];
    }
    var sel = document.getElementById("selector-trimestre-sabana");
    if (sel && mapaNum[tv]) {
      sel.value = mapaNum[tv];
      document.body.classList.toggle("modo-t12", tv !== "III");
    }
    var selModal = Array.from(document.querySelectorAll('select[name="trimestre"]')).find(function (el) {
      return !el.closest("#barra-etapa2-trimestres");
    });
    if (selModal && mapaTxt[tv]) {
      var opt = Array.from(selModal.options).find(function (o) {
        return (o.value || "").indexOf(mapaTxt[tv]) !== -1;
      });
      if (opt) selModal.value = opt.value;
    }
  }
  document.addEventListener("change", function (e) {
    if (e.target && e.target.id === "selector-trimestre-sabana") {
      var rev = { "1": "I", "2": "II", "3": "III" };
      var cod = rev[e.target.value];
      if (cod && cod !== tv) {
        e.stopImmediatePropagation();
        var u = new URL(window.location.href);
        u.searchParams.set("trimestre", cod);
        window.location.href = u.toString();
      }
    }
  }, true);
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", function () {
      aplicarUI();
      setTimeout(aplicarUI, 150);
      setTimeout(aplicarUI, 600);
    });
  } else {
    aplicarUI();
    setTimeout(aplicarUI, 150);
    setTimeout(aplicarUI, 600);
  }
})();
</script>
""".replace("__TV__", t_vista)
    barra = barra + _js_sync
    m_body = re.search(r"<body[^>]*>", html_str, flags=re.IGNORECASE)
    if m_body:
        idx_ins = m_body.end()
        return html_str[:idx_ins] + "\n" + barra + html_str[idx_ins:]
    return barra + html_str

import csv
import json
import re
import unicodedata
from datetime import datetime
from decimal import Decimal
from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from .models import (
    CursoBGU,
    EstudiantePerfil,
    RegistroAsistencia,
    RegistroPizarra,
    EsquelaIncumplimiento,
    RegistroDeberOffline,
    RegistroTallerIndividualOffline,
    RegistroTallerGrupalOffline,
    trimestre_actual_default,
    ESCALA_DEBERES,
    ESCALA_TALLER_IND,
)

TRIMESTRES_VALIDOS = ("I", "II", "III")
PARCIALES_VALIDOS = ("P1", "P2", "P3")
TRIMESTRE_LABELS = {"I": "I Trimestre", "II": "II Trimestre", "III": "III Trimestre"}


def _clave_orden(est):
    txt = (est.nombre_completo or "").strip().upper()
    return "".join(c for c in unicodedata.normalize("NFD", txt) if unicodedata.category(c) != "Mn")


def _trimestre_default_seguro():
    try:
        val = str(trimestre_actual_default() or "III").strip().upper()
        return val if val in TRIMESTRES_VALIDOS else "III"
    except Exception:
        return "III"


def _norm_trimestre(val):
    v = str(val or "").strip().upper()
    return v if v in TRIMESTRES_VALIDOS else _trimestre_default_seguro()


def _norm_parcial(val, permitir_todos=False):
    v = str(val or "").strip().upper()
    if permitir_todos and v in ("", "TODOS", "ALL"):
        return "TODOS"
    if v in PARCIALES_VALIDOS:
        return v
    return "TODOS" if permitir_todos else "P1"


def _fmt_num(val):
    num = float(val)
    if abs(num) < 1e-9:
        return "0"
    if abs(num - round(num)) < 1e-9:
        return str(int(round(num)))
    return f"{num:.2f}".rstrip("0").rstrip(".")


def _fmt_grupo(raw):
    txt = str(raw or "").strip()
    m = re.match(r"^(?:G|GRUPO\s*)?(\d+)$", txt, flags=re.IGNORECASE)
    return m.group(1) if m else (txt or "?")


def _slug_corto(txt):
    sin_ac = "".join(
        c for c in unicodedata.normalize("NFD", str(txt or "").strip().lower())
        if unicodedata.category(c) != "Mn"
    )
    return re.sub(r"[^a-z0-9]+", "-", sin_ac).strip("-") or "act"


def _construir_clave(trimestre, parcial, fecha_obj, titulo, raw_clave=""):
    rc = str(raw_clave or "").strip()
    if rc:
        return rc[:64]
    return f"{trimestre}|{parcial}|{fecha_obj.isoformat()}|{_slug_corto(titulo)}"[:64]


def _col_key_registro(reg):
    ck = (reg.clave or "").strip()
    return ck if ck else f"{reg.parcial}|{reg.fecha.isoformat()}|{_slug_corto(reg.titulo)}"


def _obtener_trimestre_sabana(request):
    tri_get = (request.GET.get("trimestre") or "").strip().upper()
    if tri_get in TRIMESTRES_VALIDOS:
        return tri_get
    try:
        from .etapa2_trimestres import obtener_trimestre_vista
        return _norm_trimestre(obtener_trimestre_vista(request, permitir_todos=False))
    except Exception:
        return _trimestre_default_seguro()


@staff_member_required(login_url="/admin/login/")
def app_asistencia_offline(request):
    cursos = CursoBGU.objects.all().order_by("nombre")
    cursos_data = []
    for c in cursos:
        estudiantes = sorted(
            EstudiantePerfil.objects.filter(curso=c, retirado=False),
            key=_clave_orden,
        )
        cursos_data.append({
            "id": c.id,
            "nombre": c.nombre,
            "estudiantes": [
                {
                    "id": e.id,
                    "nombre": e.nombre_completo,
                    "cedula": e.cedula,
                    "telefono": (e.telefono_representante or "").strip(),
                }
                for e in estudiantes
            ],
        })
    return render(request, "cursos/asistencia_offline.html", {
        "cursos": cursos,
        "cursos_json": json.dumps(cursos_data, ensure_ascii=False),
        "trimestre_activo": _trimestre_default_seguro(),
        "hoy": timezone.localdate().isoformat(),
    })


def service_worker_asistencia(request):
    sw_code = """
const CACHE_NAME = 'control-clase-bgu-v11';
const URLS_TO_CACHE = ['/docente/asistencia-offline/'];

self.addEventListener('install', event => {
  event.waitUntil(
    caches.open(CACHE_NAME).then(cache => cache.addAll(URLS_TO_CACHE))
  );
  self.skipWaiting();
});

self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys().then(keys =>
      Promise.all(keys.filter(k => k !== CACHE_NAME).map(k => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', event => {
  if (event.request.method !== 'GET') return;
  event.respondWith(
    fetch(event.request)
      .then(response => {
        const clone = response.clone();
        caches.open(CACHE_NAME).then(cache => cache.put(event.request, clone));
        return response;
      })
      .catch(() => caches.match(event.request))
  );
});
"""
    return HttpResponse(sw_code, content_type="application/javascript")


def _codigo_cuali_desde_nota(nota_num):
    entero = int(round(nota_num))
    if abs(nota_num - entero) < 0.01 and str(entero) in ("10", "9", "8", "7", "6", "5", "2"):
        return str(entero)
    if nota_num >= 9.0:
        return "EP"
    if nota_num >= 7.5:
        return "BP"
    if nota_num >= 5.5:
        return "DP"
    return "NP"


@csrf_exempt
def api_sincronizar_asistencia(request):
    if request.method != "POST":
        return JsonResponse({"ok": False, "mensaje": "M\u00e9todo no permitido"}, status=405)

    try:
        data = json.loads(request.body.decode("utf-8"))
        tri_global = _norm_trimestre(data.get("trimestre"))
        parcial_global = _norm_parcial(data.get("parcial"), permitir_todos=False)

        asistencias = data.get("asistencias", []) or []
        pizarras = data.get("pizarras", []) or []
        deberes = data.get("deberes", []) or []
        talleres_ind = data.get("talleres_ind", []) or []
        talleres_grp = data.get("talleres_grp", []) or []

        total_asist = total_piz = total_deb = total_tind = total_tgrp = total_fugas_esquela = 0

        for item in asistencias:
            est_id = item.get("estudiante_id")
            fecha_str = (item.get("fecha") or "").strip()
            estado = (item.get("estado") or "").strip().upper()
            tri_item = _norm_trimestre(item.get("trimestre") or tri_global)
            if est_id and fecha_str and estado in ("P", "F", "A", "J", "FG"):
                fecha_obj = datetime.strptime(fecha_str[:10], "%Y-%m-%d").date()
                RegistroAsistencia.objects.update_or_create(
                    estudiante_id=int(est_id),
                    fecha=fecha_obj,
                    defaults={"estado": estado, "trimestre": tri_item},
                )
                total_asist += 1
                if estado == "FG":
                    detalle_fuga = (
                        f"El estudiante registr\u00f3 FUGA de clases en la fecha "
                        f"{fecha_obj.strftime('%d/%m/%Y')}."
                    )
                    esquela_obj, creada = EsquelaIncumplimiento.objects.get_or_create(
                        estudiante_id=int(est_id),
                        motivo_principal="Fuga de Clases / Abandono de Hora Clase",
                        detalle_incumplimiento=detalle_fuga,
                        defaults={
                            "plazo_entrega": "Inmediato (24 horas h\u00e1biles)",
                            "enviada_whatsapp": bool(item.get("esquela_enviada", False)),
                        },
                    )
                    if not creada and item.get("esquela_enviada") and not esquela_obj.enviada_whatsapp:
                        esquela_obj.enviada_whatsapp = True
                        esquela_obj.save(update_fields=["enviada_whatsapp"])
                    total_fugas_esquela += 1

        for item in pizarras:
            est_id = item.get("estudiante_id")
            fecha_str = (item.get("fecha") or "").strip()
            tri_item = _norm_trimestre(item.get("trimestre") or tri_global)
            notas_lista = item.get("notas")
            nota_raw = item.get("nota_cuanti")
            nota_num = None
            if isinstance(notas_lista, list) and len(notas_lista) > 0:
                validas = [float(n) for n in notas_lista if n is not None and str(n).strip() != ""]
                if validas:
                    nota_num = round(sum(validas) / len(validas), 2)
            elif nota_raw is not None and str(nota_raw).strip() != "":
                nota_num = round(float(nota_raw), 2)
            if est_id and fecha_str and nota_num is not None:
                nota_num = max(0.0, min(10.0, nota_num))
                fecha_obj = datetime.strptime(fecha_str[:10], "%Y-%m-%d").date()
                RegistroPizarra.objects.update_or_create(
                    estudiante_id=int(est_id),
                    fecha=fecha_obj,
                    defaults={
                        "codigo_cuali": _codigo_cuali_desde_nota(nota_num),
                        "nota_cuanti": Decimal(f"{nota_num:.2f}"),
                        "trimestre": tri_item,
                    },
                )
                total_piz += 1

        for item in deberes:
            est_id = item.get("estudiante_id")
            fecha_str = (item.get("fecha") or "").strip()
            letra = (item.get("letra") or "").strip().upper()
            if est_id and fecha_str and letra in ESCALA_DEBERES:
                fecha_obj = datetime.strptime(fecha_str[:10], "%Y-%m-%d").date()
                tri_item = _norm_trimestre(item.get("trimestre") or tri_global)
                par_item = _norm_parcial(item.get("parcial") or parcial_global, permitir_todos=False)
                titulo = (item.get("titulo") or f"Deber {fecha_obj.strftime('%d/%m')}").strip()[:200]
                clave = _construir_clave(tri_item, par_item, fecha_obj, titulo, item.get("clave") or item.get("referencia"))
                RegistroDeberOffline.objects.update_or_create(
                    estudiante_id=int(est_id),
                    trimestre=tri_item,
                    clave=clave,
                    defaults={
                        "parcial": par_item,
                        "fecha": fecha_obj,
                        "titulo": titulo,
                        "letra": letra,
                        "nota": Decimal(f"{ESCALA_DEBERES[letra]:.2f}"),
                        "observacion": (item.get("observacion") or "").strip(),
                    },
                )
                total_deb += 1

        for item in talleres_ind:
            est_id = item.get("estudiante_id")
            fecha_str = (item.get("fecha") or "").strip()
            estado = (item.get("estado") or "").strip().upper()
            if est_id and fecha_str and estado in ESCALA_TALLER_IND:
                fecha_obj = datetime.strptime(fecha_str[:10], "%Y-%m-%d").date()
                tri_item = _norm_trimestre(item.get("trimestre") or tri_global)
                par_item = _norm_parcial(item.get("parcial") or parcial_global, permitir_todos=False)
                titulo = (item.get("titulo") or f"Taller Ind. {fecha_obj.strftime('%d/%m')}").strip()[:200]
                clave = _construir_clave(tri_item, par_item, fecha_obj, titulo, item.get("clave") or item.get("referencia"))
                RegistroTallerIndividualOffline.objects.update_or_create(
                    estudiante_id=int(est_id),
                    trimestre=tri_item,
                    clave=clave,
                    defaults={
                        "parcial": par_item,
                        "fecha": fecha_obj,
                        "titulo": titulo,
                        "estado": estado,
                        "nota": Decimal(f"{ESCALA_TALLER_IND[estado]:.2f}"),
                        "observacion": (item.get("observacion") or "").strip(),
                    },
                )
                total_tind += 1

        for item in talleres_grp:
            est_id = item.get("estudiante_id")
            fecha_str = (item.get("fecha") or "").strip()
            nota_raw = item.get("nota")
            if nota_raw is None:
                nota_raw = item.get("nota_cuanti")
            if est_id and fecha_str and nota_raw is not None and str(nota_raw).strip() != "":
                fecha_obj = datetime.strptime(fecha_str[:10], "%Y-%m-%d").date()
                tri_item = _norm_trimestre(item.get("trimestre") or tri_global)
                par_item = _norm_parcial(item.get("parcial") or parcial_global, permitir_todos=False)
                titulo = (item.get("titulo") or f"T. Grupal {fecha_obj.strftime('%d/%m')}").strip()[:200]
                clave = _construir_clave(tri_item, par_item, fecha_obj, titulo, item.get("clave") or item.get("referencia"))
                grupo_txt = _fmt_grupo(item.get("grupo") or item.get("grupo_num"))
                nota_num = max(0.0, min(10.0, round(float(nota_raw), 2)))
                ng_raw = item.get("nota_grupal")
                if ng_raw is not None and str(ng_raw).strip() != "":
                    nota_grp_num = max(0.0, min(10.0, round(float(ng_raw), 2)))
                else:
                    nota_grp_num = nota_num
                if "editada_individual" in item:
                    editada = bool(item.get("editada_individual"))
                elif "es_excepcion_individual" in item:
                    editada = bool(item.get("es_excepcion_individual"))
                else:
                    editada = abs(nota_num - nota_grp_num) > 0.001
                RegistroTallerGrupalOffline.objects.update_or_create(
                    estudiante_id=int(est_id),
                    trimestre=tri_item,
                    clave=clave,
                    defaults={
                        "parcial": par_item,
                        "fecha": fecha_obj,
                        "titulo": titulo,
                        "grupo": grupo_txt,
                        "nota_grupal": Decimal(f"{nota_grp_num:.2f}"),
                        "nota": Decimal(f"{nota_num:.2f}"),
                        "editada_individual": editada,
                        "observacion": (item.get("observacion") or "").strip(),
                    },
                )
                total_tgrp += 1

        partes = []
        if total_asist:
            partes.append(f"{total_asist} asistencias")
        if total_piz:
            partes.append(f"{total_piz} pizarra(s)")
        if total_deb:
            partes.append(f"{total_deb} deber(es)")
        if total_tind:
            partes.append(f"{total_tind} taller(es) ind.")
        if total_tgrp:
            partes.append(f"{total_tgrp} taller(es) grup.")
        if total_fugas_esquela:
            partes.append(f"{total_fugas_esquela} esquela(s) de fuga")
        resumen = ", ".join(partes) if partes else "0 registros"
        return JsonResponse({"ok": True, "mensaje": f"Sincronizado correctamente: {resumen}."})
    except Exception as e:
        return JsonResponse({"ok": False, "mensaje": f"Error al sincronizar: {str(e)}"}, status=400)


def _construir_datos_offline_curso(curso_actual, estudiantes, trimestre_sel, parcial_sel):
    deb_all = list(
        RegistroDeberOffline.objects.filter(
            estudiante__curso=curso_actual, trimestre=trimestre_sel
        ).order_by("fecha", "parcial", "titulo", "id")
    )
    deb_cols, deb_vals, deb_par = {}, {}, {}
    for r in deb_all:
        ck = _col_key_registro(r)
        val_n = float(r.nota)
        deb_par.setdefault((r.estudiante_id, r.parcial), []).append(val_n)
        if parcial_sel != "TODOS" and r.parcial != parcial_sel:
            continue
        deb_cols.setdefault(ck, {
            "clave": ck,
            "fecha": r.fecha,
            "titulo": r.titulo or f"Deber {r.fecha.strftime('%d/%m')}",
            "parcial": r.parcial,
        })
        deb_vals[(r.estudiante_id, ck)] = {
            "letra": (r.letra or "").strip().upper(),
            "nota": _fmt_num(val_n),
            "nota_num": val_n,
        }
    columnas_deberes = sorted(deb_cols.values(), key=lambda c: (c["fecha"], c["parcial"], c["titulo"].lower(), c["clave"]))
    filas_deberes, proms_d = [], []
    for idx, est in enumerate(estudiantes, 1):
        celdas, notas = [], []
        for col in columnas_deberes:
            cel = deb_vals.get((est.id, col["clave"]))
            if cel:
                notas.append(cel["nota_num"])
                celdas.append({"letra": cel["letra"], "nota": cel["nota"]})
            else:
                celdas.append(None)
        tiene = bool(notas)
        prom = round(sum(notas) / len(notas), 2) if tiene else 0.0
        if tiene:
            proms_d.append(prom)
        pv = {
            p: (f"{round(sum(deb_par[(est.id, p)]) / len(deb_par[(est.id, p)]), 2):.2f}" if deb_par.get((est.id, p)) else "-")
            for p in PARCIALES_VALIDOS
        }
        filas_deberes.append({
            "num": idx, "estudiante": est, "celdas": celdas,
            "prom_p1": pv["P1"], "prom_p2": pv["P2"], "prom_p3": pv["P3"],
            "cantidad": len(notas), "tiene_notas": tiene,
            "promedio": f"{prom:.2f}" if tiene else "-", "promedio_num": prom,
        })
    pg_deb = round(sum(proms_d) / len(proms_d), 2) if proms_d else 0.0

    ti_qs = RegistroTallerIndividualOffline.objects.filter(
        estudiante__curso=curso_actual, trimestre=trimestre_sel
    )
    if parcial_sel != "TODOS":
        ti_qs = ti_qs.filter(parcial=parcial_sel)
    ti_cols, ti_vals = {}, {}
    for r in ti_qs.order_by("fecha", "parcial", "titulo", "id"):
        ck = _col_key_registro(r)
        val_n = float(r.nota)
        ti_cols.setdefault(ck, {
            "clave": ck,
            "fecha": r.fecha,
            "titulo": r.titulo or f"Taller Ind. {r.fecha.strftime('%d/%m')}",
            "parcial": r.parcial,
        })
        ti_vals[(r.estudiante_id, ck)] = {
            "estado": (r.estado or "").strip().upper(),
            "nota": _fmt_num(val_n),
            "nota_num": val_n,
        }
    columnas_taller_ind = sorted(ti_cols.values(), key=lambda c: (c["fecha"], c["parcial"], c["titulo"].lower(), c["clave"]))
    filas_taller_ind, proms_ti = [], []
    for idx, est in enumerate(estudiantes, 1):
        celdas, notas = [], []
        cnt = {"HA": 0, "AT": 0, "NA": 0, "NH": 0}
        suma = 0.0
        for col in columnas_taller_ind:
            cel = ti_vals.get((est.id, col["clave"]))
            if cel:
                notas.append(cel["nota_num"])
                suma += cel["nota_num"]
                if cel["estado"] in cnt:
                    cnt[cel["estado"]] += 1
                celdas.append({"estado": cel["estado"], "nota": cel["nota"]})
            else:
                celdas.append(None)
        tiene = bool(notas)
        prom = round(sum(notas) / len(notas), 2) if tiene else 0.0
        if tiene:
            proms_ti.append(prom)
        filas_taller_ind.append({
            "num": idx, "estudiante": est, "celdas": celdas,
            "cnt_ha": cnt["HA"], "cnt_at": cnt["AT"], "cnt_na": cnt["NA"], "cnt_nh": cnt["NH"],
            "suma_puntos": _fmt_num(suma), "cantidad": len(notas), "tiene_notas": tiene,
            "promedio": f"{prom:.2f}" if tiene else "-", "promedio_num": prom,
        })
    pg_ti = round(sum(proms_ti) / len(proms_ti), 2) if proms_ti else 0.0

    tg_qs = RegistroTallerGrupalOffline.objects.filter(
        estudiante__curso=curso_actual, trimestre=trimestre_sel
    )
    if parcial_sel != "TODOS":
        tg_qs = tg_qs.filter(parcial=parcial_sel)
    tg_cols, tg_vals = {}, {}
    for r in tg_qs.order_by("fecha", "parcial", "titulo", "id"):
        ck = _col_key_registro(r)
        val_n = float(r.nota)
        ng_n = float(r.nota_grupal) if r.nota_grupal is not None else val_n
        editada = bool(r.editada_individual) or (abs(val_n - ng_n) > 0.001)
        tg_cols.setdefault(ck, {
            "clave": ck,
            "fecha": r.fecha,
            "titulo": r.titulo or f"T. Grupal {r.fecha.strftime('%d/%m')}",
            "parcial": r.parcial,
        })
        tg_vals[(r.estudiante_id, ck)] = {
            "grupo": _fmt_grupo(r.grupo),
            "nota": _fmt_num(val_n),
            "nota_num": val_n,
            "nota_grupal": _fmt_num(ng_n),
            "editada": editada,
        }
    columnas_taller_grup = sorted(tg_cols.values(), key=lambda c: (c["fecha"], c["parcial"], c["titulo"].lower(), c["clave"]))
    filas_taller_grup, proms_tg = [], []
    for idx, est in enumerate(estudiantes, 1):
        celdas, notas = [], []
        for col in columnas_taller_grup:
            cel = tg_vals.get((est.id, col["clave"]))
            if cel:
                notas.append(cel["nota_num"])
                celdas.append(cel)
            else:
                celdas.append(None)
        tiene = bool(notas)
        prom = round(sum(notas) / len(notas), 2) if tiene else 0.0
        if tiene:
            proms_tg.append(prom)
        filas_taller_grup.append({
            "num": idx, "estudiante": est, "celdas": celdas,
            "cantidad": len(notas), "tiene_notas": tiene,
            "promedio": f"{prom:.2f}" if tiene else "-", "promedio_num": prom,
        })
    pg_tg = round(sum(proms_tg) / len(proms_tg), 2) if proms_tg else 0.0

    return {
        "columnas_deberes": columnas_deberes, "filas_deberes": filas_deberes,
        "promedio_general_deberes": f"{pg_deb:.2f}",
        "columnas_taller_ind": columnas_taller_ind, "filas_taller_ind": filas_taller_ind,
        "promedio_general_taller_ind": f"{pg_ti:.2f}",
        "columnas_taller_grup": columnas_taller_grup, "filas_taller_grup": filas_taller_grup,
        "promedio_general_taller_grup": f"{pg_tg:.2f}",
    }


@staff_member_required(login_url="/admin/login/")
def sabana_asistencia_pizarra(request):
    cursos = CursoBGU.objects.all().order_by("nombre")
    curso_id = request.GET.get("curso", "").strip()
    trimestre_sel = _obtener_trimestre_sabana(request)
    parcial_sel = _norm_parcial(request.GET.get("parcial", "TODOS"), permitir_todos=True)

    curso_actual = cursos.filter(id=int(curso_id)).first() if curso_id.isdigit() else None
    if not curso_actual and cursos.exists():
        curso_actual = cursos.first()

    fechas_asistencia = []
    fechas_pizarra = []
    filas_asistencia = []
    filas_pizarra = []
    promedio_general_asistencia = 0.0
    promedio_general_pizarra = 0.0
    extra_offline = {
        "columnas_deberes": [], "filas_deberes": [], "promedio_general_deberes": "0.00",
        "columnas_taller_ind": [], "filas_taller_ind": [], "promedio_general_taller_ind": "0.00",
        "columnas_taller_grup": [], "filas_taller_grup": [], "promedio_general_taller_grup": "0.00",
    }

    if curso_actual:
        estudiantes = sorted(EstudiantePerfil.objects.filter(curso=curso_actual, retirado=False), key=_clave_orden)
        fechas_asistencia = list(
            RegistroAsistencia.objects.filter(estudiante__curso=curso_actual, trimestre=trimestre_sel)
            .values_list("fecha", flat=True).distinct().order_by("fecha")
        )
        mapa_asist = {
            (a.estudiante_id, a.fecha): a.estado
            for a in RegistroAsistencia.objects.filter(estudiante__curso=curso_actual, trimestre=trimestre_sel)
        }
        porcentajes_curso = []
        for idx, est in enumerate(estudiantes, 1):
            celdas = []
            cnt_p = cnt_f = cnt_a = cnt_j = cnt_fg = 0
            for f in fechas_asistencia:
                val = mapa_asist.get((est.id, f), "-")
                celdas.append(val)
                if val == "P":
                    cnt_p += 1
                elif val == "F":
                    cnt_f += 1
                elif val == "A":
                    cnt_a += 1
                elif val == "J":
                    cnt_j += 1
                elif val == "FG":
                    cnt_fg += 1
            marcadas = cnt_p + cnt_f + cnt_a + cnt_j + cnt_fg
            asistidas = cnt_p * 1.0 + cnt_j * 0.9 + cnt_a * 0.7
            pct = round((asistidas / marcadas) * 100, 1) if marcadas > 0 else 0.0
            if marcadas > 0:
                porcentajes_curso.append(pct)
            filas_asistencia.append({
                "num": idx, "estudiante": est, "retirado": est.retirado, "celdas": celdas,
                "cnt_p": cnt_p, "cnt_f": cnt_f, "cnt_a": cnt_a, "cnt_j": cnt_j, "cnt_fg": cnt_fg,
                "marcadas": marcadas, "porcentaje": pct,
            })
        if porcentajes_curso:
            promedio_general_asistencia = round(sum(porcentajes_curso) / len(porcentajes_curso), 1)

        fechas_pizarra = list(
            RegistroPizarra.objects.filter(estudiante__curso=curso_actual, trimestre=trimestre_sel)
            .values_list("fecha", flat=True).distinct().order_by("fecha")
        )
        mapa_piz = {
            (p.estudiante_id, p.fecha): p
            for p in RegistroPizarra.objects.filter(estudiante__curso=curso_actual, trimestre=trimestre_sel)
        }
        promedios_curso = []
        for idx, est in enumerate(estudiantes, 1):
            celdas, notas = [], []
            for f in fechas_pizarra:
                reg = mapa_piz.get((est.id, f))
                if reg:
                    val = float(reg.nota_cuanti)
                    notas.append(val)
                    celdas.append(_fmt_num(val))
                else:
                    celdas.append(None)
            tiene = bool(notas)
            prom = round(sum(notas) / len(notas), 2) if tiene else 0.0
            if tiene:
                promedios_curso.append(prom)
            filas_pizarra.append({
                "num": idx, "estudiante": est, "retirado": est.retirado, "celdas": celdas,
                "cantidad_notas": len(notas), "tiene_notas": tiene,
                "promedio": f"{prom:.2f}" if tiene else "-", "promedio_num": prom,
            })
        if promedios_curso:
            promedio_general_pizarra = round(sum(promedios_curso) / len(promedios_curso), 2)

        extra_offline = _construir_datos_offline_curso(curso_actual, estudiantes, trimestre_sel, parcial_sel)

    context = {
        "cursos": cursos,
        "curso_actual": curso_actual,
        "trimestre_sel": trimestre_sel,
        "trimestre_label": TRIMESTRE_LABELS.get(trimestre_sel, f"{trimestre_sel} Trimestre"),
        "parcial_sel": parcial_sel,
        "fechas_asistencia": fechas_asistencia,
        "filas_asistencia": filas_asistencia,
        "fechas_pizarra": fechas_pizarra,
        "filas_pizarra": filas_pizarra,
        "promedio_general_asistencia": promedio_general_asistencia,
        "promedio_general_pizarra": f"{promedio_general_pizarra:.2f}",
    }
    context.update(extra_offline)
    return render(request, "cursos/sabana_asistencia.html", context)


@staff_member_required(login_url="/admin/login/")
def exportar_sabana_csv(request):
    curso_id = request.GET.get("curso", "").strip()
    tipo = request.GET.get("tipo", "consolidado").strip().lower()
    curso = CursoBGU.objects.filter(id=int(curso_id)).first() if curso_id.isdigit() else None
    trimestre_sel = _obtener_trimestre_sabana(request)
    parcial_sel = _norm_parcial(request.GET.get("parcial", "TODOS"), permitir_todos=True)

    response = HttpResponse(content_type="text/csv; charset=utf-8-sig")
    nombre_curso = curso.nombre.replace(" ", "_").replace('"', "") if curso else "Curso"
    suf_par = f"_{parcial_sel}" if parcial_sel != "TODOS" and tipo in ("deberes", "talleres_ind", "talleres_grup", "consolidado") else ""
    response["Content-Disposition"] = f'attachment; filename="{trimestre_sel}_Trimestre{suf_par}_{tipo.upper()}_{nombre_curso}.csv"'
    writer = csv.writer(response, delimiter=";")
    if not curso:
        return response

    estudiantes = sorted(EstudiantePerfil.objects.filter(curso=curso, retirado=False), key=_clave_orden)
    fechas_asist = list(
        RegistroAsistencia.objects.filter(estudiante__curso=curso, trimestre=trimestre_sel)
        .values_list("fecha", flat=True).distinct().order_by("fecha")
    )
    mapa_asist = {
        (a.estudiante_id, a.fecha): a.estado
        for a in RegistroAsistencia.objects.filter(estudiante__curso=curso, trimestre=trimestre_sel)
    }
    fechas_piz = list(
        RegistroPizarra.objects.filter(estudiante__curso=curso, trimestre=trimestre_sel)
        .values_list("fecha", flat=True).distinct().order_by("fecha")
    )
    mapa_piz = {
        (p.estudiante_id, p.fecha): float(p.nota_cuanti)
        for p in RegistroPizarra.objects.filter(estudiante__curso=curso, trimestre=trimestre_sel)
    }

    if tipo == "asistencia":
        writer.writerow(
            ["N\u00b0", "Apellidos y Nombres", "C\u00e9dula"]
            + [f.strftime("%d/%m/%Y") for f in fechas_asist]
            + ["P", "F", "A", "J", "FG (Fuga)", "% Asistencia Trimestral"]
        )
        for idx, est in enumerate(estudiantes, 1):
            fila = [idx, est.nombre_completo, est.cedula]
            cnt_p = cnt_f = cnt_a = cnt_j = cnt_fg = 0
            for f in fechas_asist:
                val = mapa_asist.get((est.id, f), "-")
                fila.append(val)
                if val == "P":
                    cnt_p += 1
                elif val == "F":
                    cnt_f += 1
                elif val == "A":
                    cnt_a += 1
                elif val == "J":
                    cnt_j += 1
                elif val == "FG":
                    cnt_fg += 1
            marcadas = cnt_p + cnt_f + cnt_a + cnt_j + cnt_fg
            asistidas = cnt_p * 1.0 + cnt_j * 0.9 + cnt_a * 0.7
            pct = round((asistidas / marcadas) * 100, 1) if marcadas > 0 else 0.0
            fila.extend([cnt_p, cnt_f, cnt_a, cnt_j, cnt_fg, f"{pct}%".replace(".", ",")])
            writer.writerow(fila)

    elif tipo == "pizarra":
        writer.writerow(
            ["N\u00b0", "Apellidos y Nombres", "C\u00e9dula"]
            + [f.strftime("%d/%m/%Y") for f in fechas_piz]
            + ["N\u00b0 Lecciones", "Promedio Pizarra Trimestral"]
        )
        for idx, est in enumerate(estudiantes, 1):
            fila = [idx, est.nombre_completo, est.cedula]
            notas = []
            for f in fechas_piz:
                if (est.id, f) in mapa_piz:
                    n = mapa_piz[(est.id, f)]
                    notas.append(n)
                    fila.append(f"{n:.2f}".replace(".", ","))
                else:
                    fila.append("-")
            prom = round(sum(notas) / len(notas), 2) if notas else 0.0
            fila.extend([len(notas), f"{prom:.2f}".replace(".", ",") if notas else "-"])
            writer.writerow(fila)

    elif tipo == "deberes":
        datos = _construir_datos_offline_curso(curso, estudiantes, trimestre_sel, parcial_sel)
        cols = datos["columnas_deberes"]
        enc = ["N\u00b0", "Apellidos y Nombres", "C\u00e9dula"]
        enc += [f"{c['fecha'].strftime('%d/%m/%Y')} - {c['titulo']} ({c['parcial']})" for c in cols]
        if parcial_sel == "TODOS":
            enc += ["Prom P1", "Prom P2", "Prom P3"]
        enc += ["N\u00b0 Deberes", f"Promedio ({trimestre_sel if parcial_sel == 'TODOS' else parcial_sel})"]
        writer.writerow(enc)
        for f in datos["filas_deberes"]:
            row = [f["num"], f["estudiante"].nombre_completo, f["estudiante"].cedula]
            row += [f"{c['letra']} ({c['nota']})" if c else "-" for c in f["celdas"]]
            if parcial_sel == "TODOS":
                row += [f["prom_p1"].replace(".", ","), f["prom_p2"].replace(".", ","), f["prom_p3"].replace(".", ",")]
            row += [f["cantidad"], f["promedio"].replace(".", ",")]
            writer.writerow(row)

    elif tipo == "talleres_ind":
        datos = _construir_datos_offline_curso(curso, estudiantes, trimestre_sel, parcial_sel)
        cols = datos["columnas_taller_ind"]
        enc = ["N\u00b0", "Apellidos y Nombres", "C\u00e9dula"]
        enc += [f"{c['fecha'].strftime('%d/%m/%Y')} - {c['titulo']} ({c['parcial']})" for c in cols]
        enc += ["HA", "AT", "NA", "NH", "Suma", f"Promedio ({trimestre_sel if parcial_sel == 'TODOS' else parcial_sel})"]
        writer.writerow(enc)
        for f in datos["filas_taller_ind"]:
            row = [f["num"], f["estudiante"].nombre_completo, f["estudiante"].cedula]
            row += [f"{c['estado']} ({c['nota']})" if c else "-" for c in f["celdas"]]
            row += [f["cnt_ha"], f["cnt_at"], f["cnt_na"], f["cnt_nh"], f["suma_puntos"].replace(".", ","), f["promedio"].replace(".", ",")]
            writer.writerow(row)

    elif tipo == "talleres_grup":
        datos = _construir_datos_offline_curso(curso, estudiantes, trimestre_sel, parcial_sel)
        cols = datos["columnas_taller_grup"]
        enc = ["N\u00b0", "Apellidos y Nombres", "C\u00e9dula"]
        enc += [f"{c['fecha'].strftime('%d/%m/%Y')} - {c['titulo']} ({c['parcial']})" for c in cols]
        enc += ["N\u00b0 Talleres", f"Promedio ({trimestre_sel if parcial_sel == 'TODOS' else parcial_sel})"]
        writer.writerow(enc)
        for f in datos["filas_taller_grup"]:
            row = [f["num"], f["estudiante"].nombre_completo, f["estudiante"].cedula]
            for c in f["celdas"]:
                if c:
                    row.append(f"G{c['grupo']} {c['nota'].replace('.', ',')}{'*' if c['editada'] else ''}")
                else:
                    row.append("-")
            row += [f["cantidad"], f["promedio"].replace(".", ",")]
            writer.writerow(row)

    else:
        datos = _construir_datos_offline_curso(curso, estudiantes, trimestre_sel, parcial_sel)
        deb_by_est = {f["estudiante"].id: f for f in datos["filas_deberes"]}
        ti_by_est = {f["estudiante"].id: f for f in datos["filas_taller_ind"]}
        tg_by_est = {f["estudiante"].id: f for f in datos["filas_taller_grup"]}
        eti = trimestre_sel if parcial_sel == "TODOS" else f"{trimestre_sel}-{parcial_sel}"
        writer.writerow([
            "N\u00b0", "Apellidos y Nombres", "C\u00e9dula",
            "P", "F", "A", "J", "FG", "% Asistencia Trimestral",
            "N\u00b0 Pizarras", "Promedio Pizarra Trimestral",
            f"N\u00b0 Deberes ({eti})", f"Promedio Deberes ({eti})",
            f"T. Ind HA/AT/NA/NH ({eti})", f"Promedio T. Ind ({eti})",
            f"N\u00b0 T. Grupales ({eti})", f"Promedio T. Grup ({eti})",
        ])
        for idx, est in enumerate(estudiantes, 1):
            cnt_p = cnt_f = cnt_a = cnt_j = cnt_fg = 0
            for f in fechas_asist:
                val = mapa_asist.get((est.id, f))
                if val == "P":
                    cnt_p += 1
                elif val == "F":
                    cnt_f += 1
                elif val == "A":
                    cnt_a += 1
                elif val == "J":
                    cnt_j += 1
                elif val == "FG":
                    cnt_fg += 1
            marcadas = cnt_p + cnt_f + cnt_a + cnt_j + cnt_fg
            asistidas = cnt_p * 1.0 + cnt_j * 0.9 + cnt_a * 0.7
            pct = round((asistidas / marcadas) * 100, 1) if marcadas > 0 else 0.0
            notas = [mapa_piz[(est.id, f)] for f in fechas_piz if (est.id, f) in mapa_piz]
            prom_piz = round(sum(notas) / len(notas), 2) if notas else 0.0
            fd = deb_by_est[est.id]
            ft = ti_by_est[est.id]
            fg = tg_by_est[est.id]
            writer.writerow([
                idx, est.nombre_completo, est.cedula,
                cnt_p, cnt_f, cnt_a, cnt_j, cnt_fg, f"{pct}%".replace(".", ","),
                len(notas), f"{prom_piz:.2f}".replace(".", ",") if notas else "-",
                fd["cantidad"], fd["promedio"].replace(".", ","),
                f"{ft['cnt_ha']}/{ft['cnt_at']}/{ft['cnt_na']}/{ft['cnt_nh']}",
                ft["promedio"].replace(".", ","),
                fg["cantidad"], fg["promedio"].replace(".", ","),
            ])

    return response


def obtener_mapas_offline_panel_seguro(estudiantes, trimestre_sel):
    from django.db.models import Q
    from cursos.models import (
        RegistroDeberOffline,
        RegistroTallerGrupalOffline,
        RegistroTallerIndividualOffline,
    )

    est_ids = [
        getattr(e, "id", None)
        for e in (estudiantes or [])
        if getattr(e, "id", None) is not None
    ]
    if not est_ids:
        return {}, {}, {}

    t = str(trimestre_sel or "I").strip().upper()
    if "III" in t or t == "3":
        rom = "III"
    elif "II" in t or t == "2":
        rom = "II"
    else:
        rom = "I"

    def _mapa(modelo, campos):
        mapa = {}
        try:
            qs = modelo.objects.filter(estudiante_id__in=est_ids)
            q_tri = (
                Q(trimestre__iexact=rom)
                | Q(trimestre__istartswith=f"{rom} ")
                | Q(trimestre__icontains=rom)
            )
            qs_tri = qs.filter(q_tri)
            if qs_tri.exists():
                qs = qs_tri

            acum = {}
            for row in qs.values("estudiante_id", *campos):
                val = None
                for c in campos:
                    v = row.get(c)
                    if v is not None:
                        val = float(v)
                        break
                if val is not None:
                    acum.setdefault(row["estudiante_id"], []).append(val)

            for eid, vals in acum.items():
                if vals:
                    mapa[eid] = round(sum(vals) / len(vals), 2)
        except Exception:
            pass
        return mapa

    return (
        _mapa(RegistroTallerIndividualOffline, ("nota",)),
        _mapa(RegistroDeberOffline, ("nota",)),
        _mapa(RegistroTallerGrupalOffline, ("nota", "nota_grupal")),
    )

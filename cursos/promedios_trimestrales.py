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

    if request.method == "POST":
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

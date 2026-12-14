import math
import re
import unicodedata
from decimal import Decimal, InvalidOperation
import openpyxl
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction
from django.db.models import Count
from django.shortcuts import redirect, render
from .models import CursoBGU, EstudiantePerfil, PromedioTrimestralMatematica


CURSOS_CANONICOS_BGU = [
    'SEGUNDO BACH. CONTABILIDAD "A"',
    'SEGUNDO BACH. CONTABILIDAD "B"',
    'SEGUNDO BACH. INFORM\u00c1TICA "A"',
    'SEGUNDO BACH. INFORM\u00c1TICA "B"',
    'SEGUNDO BACH. INFORM\u00c1TICA "C"',
    'TERCERO BACH. CONTABILIDAD "A"',
    'TERCERO BACH. CONTABILIDAD "B"',
    'TERCERO BACH. INFORM\u00c1TICA "A"',
    'TERCERO BACH. INFORM\u00c1TICA "B"',
    'TERCERO BACH. INFORM\u00c1TICA "C"',
]


def _normalizar_texto(txt):
    if not txt:
        return ""
    s = unicodedata.normalize("NFD", str(txt).strip().upper())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _es_tercero_informatica_c(nombre_curso):
    norm = _normalizar_texto(nombre_curso)
    tiene_tercero = any(k in norm for k in ("TERCERO", "3ERO", "3RO"))
    tiene_inform = "INFORM" in norm
    tokens = norm.split()
    tiene_c = "C" in tokens or norm.endswith(" C")
    return tiene_tercero and tiene_inform and tiene_c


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
        raise ValueError(f"Este m\u00f3dulo acepta \u00fanicamente Matem\u00e1tica (el archivo indica: {asignatura_excel}).")

    if curso_excel and not _es_tercero_informatica_c(curso_excel):
        raise ValueError(
            f"Por ahora solo est\u00e1 habilitado TERCERO BACH. INFORM\u00c1TICA 'C'. El archivo corresponde a: {curso_excel}."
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
        obs = str(hoja_obj.cell(r, 11).value or "").strip()
        sup = _a_decimal(hoja_obj.cell(r, 12).value)
        pa = _a_decimal(hoja_obj.cell(r, 13).value)
        obs_a = str(hoja_obj.cell(r, 14).value or "").strip()

        if pf is None and t1 is not None and t2 is not None and t3 is not None:
            prom_calc = math.floor(((float(t1) + float(t2) + float(t3)) / 3.0) * 100 + 1e-9) / 100.0
            pf = Decimal(f"{prom_calc:.2f}")

        if pf is not None:
            if not cuali:
                cuali = _calcular_cualitativa(pf)
            if not obs:
                obs = _calcular_observacion(pf)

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
        "curso_excel": curso_excel or 'TERCERO BACH. INFORM\u00c1TICA "C"',
        "asignatura": asignatura_excel or "MATEMATICA",
        "anio_lectivo": anio_excel or "2026-2027",
        "filas": filas,
    }


@staff_member_required
def vista_promedios_trimestrales(request):
    cursos_db = list(CursoBGU.objects.all().order_by("nombre"))
    curso_piloto = next((c for c in cursos_db if _es_tercero_informatica_c(c.nombre)), None)

    conteos = dict(
        PromedioTrimestralMatematica.objects.values("curso_id")
        .annotate(total=Count("id"))
        .values_list("curso_id", "total")
    )

    tarjetas_cursos = []
    if cursos_db:
        for c in cursos_db:
            habilitado = bool(curso_piloto and c.id == curso_piloto.id)
            tarjetas_cursos.append({
                "id": c.id,
                "nombre": c.nombre,
                "habilitado": habilitado,
                "total_registros": conteos.get(c.id, 0) if habilitado else 0,
            })
    else:
        for nom in CURSOS_CANONICOS_BGU:
            tarjetas_cursos.append({
                "id": None,
                "nombre": nom,
                "habilitado": _es_tercero_informatica_c(nom),
                "total_registros": 0,
            })

    if request.method == "POST":
        archivo = request.FILES.get("archivo_xlsm")
        if not archivo:
            messages.error(request, "Selecciona el archivo Excel (.xlsm o .xlsx) del curso.")
            return redirect("vista_promedios_trimestrales")

        if curso_piloto is None:
            curso_piloto, _ = CursoBGU.objects.get_or_create(nombre='TERCERO BACH. INFORM\u00c1TICA "C"')

        try:
            datos = _leer_excel_consolidado(archivo)
            estudiantes_curso = list(
                EstudiantePerfil.objects.filter(curso=curso_piloto).only(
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
                        curso=curso_piloto,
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

                PromedioTrimestralMatematica.objects.filter(curso=curso_piloto).exclude(
                    apellidos_nombres__in=nombres_vigentes
                ).delete()

            messages.success(
                request,
                f"Matriz cargada correctamente para {curso_piloto.nombre}: "
                f"{len(datos['filas'])} estudiantes procesados ({vinculados} vinculados al Panel del Estudiante)."
            )
        except Exception as exc:
            messages.error(request, f"No se pudo procesar el archivo: {exc}")

        return redirect("vista_promedios_trimestrales")

    registros = []
    if curso_piloto:
        registros = list(
            PromedioTrimestralMatematica.objects.filter(curso=curso_piloto)
            .select_related("estudiante")
            .order_by("orden_excel", "apellidos_nombres")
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
        "curso_piloto": curso_piloto,
        "registros": registros,
        "total_estudiantes": len(registros),
        "total_vinculados": total_vinculados,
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
        .first()
    )
    return {"promedio_matematica": prom}

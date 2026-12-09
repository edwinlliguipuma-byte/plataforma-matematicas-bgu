# Generated automatically to purge cross-imported and duplicate evaluation grades
import re
import unicodedata
from django.db import migrations


def _norm(txt):
    s = unicodedata.normalize("NFD", str(txt or ""))
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    s = re.sub(r"[^A-Z0-9]+", " ", s.upper()).strip()
    return s


def limpiar_notas_cruzadas_y_duplicadas(apps, schema_editor):
    ResultadoEvaluacion = apps.get_model("cursos", "ResultadoEvaluacion")

    # Paso 1: Eliminar duplicados exactos (estudiante_id, evaluacion_id), conservando la nota mas alta
    vistos = {}
    ids_borrar_dup = []
    for r in ResultadoEvaluacion.objects.all().order_by("-nota_obtenida", "-id"):
        key = (r.estudiante_id, r.evaluacion_id)
        if key in vistos:
            ids_borrar_dup.append(r.id)
        else:
            vistos[key] = r.id

    if ids_borrar_dup:
        ResultadoEvaluacion.objects.filter(id__in=ids_borrar_dup).delete()

    # Paso 2: Purgar notas cruzadas en 2do BGU y 3ro BGU
    ids_borrar_cruzados = []
    qs = ResultadoEvaluacion.objects.select_related("evaluacion", "evaluacion__curso", "estudiante__curso")
    for r in qs:
        ev = r.evaluacion
        if not ev:
            continue
        tit_norm = _norm(getattr(ev, "titulo", ""))
        if (
            tit_norm.startswith("NOTA MANUAL")
            or "RECUPERACION" in tit_norm
            or tit_norm.startswith("EXAMEN")
            or tit_norm.startswith("SUPLETORIO")
        ):
            continue

        curso_obj = getattr(ev, "curso", None) or getattr(r.estudiante, "curso", None)
        c_norm = _norm(getattr(curso_obj, "nombre", ""))

        es_2do = bool(re.search(r"(^|\s)(2|2DO|SEGUNDO)(\s|$)", c_norm))
        es_3ro = bool(re.search(r"(^|\s)(3|3RO|3ERO|TERCER|TERCERO)(\s|$)", c_norm))

        if es_2do:
            es_sucesiones_1 = (
                tit_norm in ("SUCESIONES NUMERICAS REALES 1", "SUCESIONES NUMERICAS REALES")
                or ("SUCESIONES" in tit_norm and "REALES" in tit_norm and "1" in tit_norm.split())
            )
            if not es_sucesiones_1:
                ids_borrar_cruzados.append(r.id)

        elif es_3ro:
            c_sin_bgu = re.sub(r"\b(BGU|BACHILLERATO|TECNICO)\b", " ", c_norm)
            es_contab_b = (
                "CONTABILIDAD" in c_sin_bgu
                and bool(re.search(r"(^|\s)B(\s|$)", c_sin_bgu))
            )

            es_monomios = (tit_norm == "MONOMIOS")
            es_polinomios = (tit_norm == "POLINOMIOS")

            if es_contab_b:
                if not (es_monomios or es_polinomios):
                    ids_borrar_cruzados.append(r.id)
            else:
                if not es_monomios:
                    ids_borrar_cruzados.append(r.id)

    if ids_borrar_cruzados:
        ResultadoEvaluacion.objects.filter(id__in=ids_borrar_cruzados).delete()

    print(
        f"[LIMPIEZA NOTAS] Duplicados eliminados: {len(ids_borrar_dup)} | "
        f"Cruzados eliminados: {len(ids_borrar_cruzados)}"
    )


class Migration(migrations.Migration):
    dependencies = [
        ("cursos", "0023_entregatarea_archivos_adicionales_and_more"),
    ]

    operations = [
        migrations.RunPython(limpiar_notas_cruzadas_y_duplicadas, migrations.RunPython.noop),
    ]

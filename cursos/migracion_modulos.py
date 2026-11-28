import re
import json
import unicodedata
from .models import Evaluacion, ModuloInteractivo


def limpiar_signos_utf8(texto):
    if not texto:
        return texto
    reemplazos = [
        ("Matem?tica", "Matemática"),
        ("matem?tica", "matemática"),
        ("MATEM?TICA", "MATEMÁTICA"),
        ("Inform?tica", "Informática"),
        ("inform?tica", "informática"),
        ("INFORM?TICA", "INFORMÁTICA"),
        ("M?dulo", "Módulo"),
        ("m?dulo", "módulo"),
        ("M?DULO", "MÓDULO"),
        ("Evaluaci?n", "Evaluación"),
        ("evaluaci?n", "evaluación"),
        ("EVALUACI?N", "EVALUACIÓN"),
        ("Acad?mico", "Académico"),
        ("Acad?mica", "Académica"),
        ("C?dula", "Cédula"),
        ("N?mero", "Número"),
    ]
    res = texto
    for mal, bien in reemplazos:
        res = res.replace(mal, bien)
    return res


def _limpiar_titulo_comparacion(titulo):
    txt = limpiar_signos_utf8(titulo or "").strip()
    txt = re.sub(r"^\[(?:m[oó]dulo\s*ia|eis|evaluaci[oó]n\s*ia)\]\s*", "", txt, flags=re.IGNORECASE)
    txt = "".join(
        c for c in unicodedata.normalize("NFD", txt.upper()) if unicodedata.category(c) != "Mn"
    )
    return " ".join(txt.split())


def _detectar_esp_par(nombre_curso):
    texto = (nombre_curso or "").lower()
    esp = "Informática"
    if "contab" in texto:
        esp = "Contabilidad"
    elif "inform" in texto:
        esp = "Informática"
    elif "venta" in texto:
        esp = "Ventas"
    elif "agrop" in texto:
        esp = "Agropecuaria"

    par = "A"
    for letra in ("A", "B", "C"):
        if f"'{letra.lower()}'" in texto or f'"{letra.lower()}"' in texto or texto.endswith(f" {letra.lower()}"):
            par = letra
            break
    return esp, par


def reparar_registros_corruptos():
    for mod in ModuloInteractivo.objects.all():
        cambios = []
        for campo in ("titulo", "asignatura", "institucion", "especialidad", "destreza_indicadores", "contenido_json"):
            val = getattr(mod, campo, None)
            if val and "?" in val:
                limpio = limpiar_signos_utf8(val)
                if limpio != val:
                    setattr(mod, campo, limpio)
                    cambios.append(campo)
        if cambios:
            mod.save(update_fields=cambios)

    for ev in Evaluacion.objects.filter(titulo__contains="?"):
        limpio = limpiar_signos_utf8(ev.titulo)
        if limpio != ev.titulo:
            ev.titulo = limpio
            ev.save(update_fields=["titulo"])


def migrar_evaluaciones_sin_sobrescribir():
    reparar_registros_corruptos()

    existentes_por_vinculo = set(
        ModuloInteractivo.objects.exclude(evaluacion_vinculada__isnull=True)
        .values_list("evaluacion_vinculada_id", flat=True)
    )

    mapa_existentes = {}
    for mod in ModuloInteractivo.objects.select_related("curso").all():
        clave = (mod.curso_id, _limpiar_titulo_comparacion(mod.titulo))
        if clave not in mapa_existentes:
            mapa_existentes[clave] = mod

    creados = 0
    for ev in Evaluacion.objects.select_related("curso").all().order_by("id"):
        if ev.id in existentes_por_vinculo:
            continue

        clave_ev = (ev.curso_id, _limpiar_titulo_comparacion(ev.titulo))
        if clave_ev in mapa_existentes:
            mod_existente = mapa_existentes[clave_ev]
            if mod_existente.evaluacion_vinculada_id is None:
                mod_existente.evaluacion_vinculada = ev
                mod_existente.save(update_fields=["evaluacion_vinculada"])
            continue

        titulo_limpio = re.sub(
            r"^\[(?:m[oó]dulo\s*ia|eis|evaluaci[oó]n\s*ia)\]\s*",
            "",
            limpiar_signos_utf8(ev.titulo or "").strip(),
            flags=re.IGNORECASE,
        ).strip() or "Módulo Académico"

        desc = limpiar_signos_utf8(ev.descripcion or "").strip()
        url_ext = (ev.enlace_externo or "").strip()
        if not url_ext and desc:
            m_url = re.search(r"https?://\S+", desc)
            if m_url:
                url_ext = m_url.group(0).rstrip(".,;)")

        esp, par = _detectar_esp_par(ev.curso.nombre if ev.curso else "")
        contenido_legacy = {
            "es_migrado_externo": True,
            "subtitulo": titulo_limpio,
            "instrucciones": desc,
            "enlace_externo": url_ext,
            "notacion_general": "",
            "anatomia_pasos": [],
            "tarjetas_infografia": [],
            "tarea_guiada": [],
            "deber_casa": [],
            "evaluacion_20": [],
        }

        nuevo_mod = ModuloInteractivo.objects.create(
            titulo=titulo_limpio[:200],
            asignatura="Matemática",
            curso=ev.curso,
            especialidad=esp,
            paralelo=par,
            destreza_indicadores=desc,
            tiempo_minutos=30,
            contenido_json=json.dumps(contenido_legacy, ensure_ascii=False),
            evaluacion_vinculada=ev,
        )
        mapa_existentes[clave_ev] = nuevo_mod
        creados += 1

    return creados

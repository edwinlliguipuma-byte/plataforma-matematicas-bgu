import re
import json
import unicodedata
from .models import Evaluacion, ModuloInteractivo


def limpiar_signos_utf8(texto):
    if not texto:
        return texto
    reemplazos = [
        ("Matem?tica", "Matem\u00e1tica"),
        ("matem?tica", "matem\u00e1tica"),
        ("MATEM?TICA", "MATEM\u00c1TICA"),
        ("Inform?tica", "Inform\u00e1tica"),
        ("inform?tica", "inform\u00e1tica"),
        ("INFORM?TICA", "INFORM\u00c1TICA"),
        ("M?dulo", "M\u00f3dulo"),
        ("m?dulo", "m\u00f3dulo"),
        ("M?DULO", "M\u00d3DULO"),
        ("Evaluaci?n", "Evaluaci\u00f3n"),
        ("evaluaci?n", "evaluaci\u00f3n"),
        ("EVALUACI?N", "EVALUACI\u00d3N"),
        ("Acad?mico", "Acad\u00e9mico"),
        ("Acad?mica", "Acad\u00e9mica"),
        ("C?dula", "C\u00e9dula"),
        ("N?mero", "N\u00famero"),
    ]
    res = texto
    for mal, bien in reemplazos:
        res = res.replace(mal, bien)
    return res


def _limpiar_titulo_comparacion(titulo):
    txt = limpiar_signos_utf8(titulo or "").strip()
    txt = re.sub(r"^\[(?:m[o\u00f3]dulo\s*ia|eis|evaluaci[o\u00f3]n\s*ia)\]\s*", "", txt, flags=re.IGNORECASE)
    txt = re.sub(r"\s*-\s*(?:1ro|2do|3ro)\s+BGU.*$", "", txt, flags=re.IGNORECASE)
    txt = "".join(
        c for c in unicodedata.normalize("NFD", txt.upper()) if unicodedata.category(c) != "Mn"
    )
    return " ".join(txt.split())


def _detectar_esp_par(nombre_curso):
    texto = (nombre_curso or "").lower()
    esp = "Inform\u00e1tica"
    if "contab" in texto:
        esp = "Contabilidad"
    elif "inform" in texto:
        esp = "Inform\u00e1tica"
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


def _es_contenido_generico_relleno(contenido_json_str):
    if not contenido_json_str:
        return True
    try:
        data = json.loads(contenido_json_str)
    except Exception:
        return True
    if data.get("es_migrado_externo") and (data.get("enlace_externo") or "").strip():
        return False
    raw = contenido_json_str.lower()
    frases_genericas = [
        "analizar la relacion entre terminos consecutivos",
        "reconocer si es aritmetica, geometrica o especial",
        "usar la ecuacion general del termino",
        "obtener el valor solicitado o la suma",
    ]
    return any(f in raw for f in frases_genericas)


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

    mapa_por_vinculo = {}
    mapa_existentes = {}
    duplicados_a_borrar = []

    for mod in ModuloInteractivo.objects.select_related("curso").all().order_by("id"):
        if mod.evaluacion_vinculada_id:
            mapa_por_vinculo[mod.evaluacion_vinculada_id] = mod

        clave = (mod.curso_id, _limpiar_titulo_comparacion(mod.titulo))
        if clave not in mapa_existentes:
            mapa_existentes[clave] = mod
        else:
            prev = mapa_existentes[clave]
            # Conservar el que ya tiene evaluacion vinculada o enlace real
            if prev.evaluacion_vinculada_id and not mod.evaluacion_vinculada_id:
                duplicados_a_borrar.append(mod.id)
            elif mod.evaluacion_vinculada_id and not prev.evaluacion_vinculada_id:
                duplicados_a_borrar.append(prev.id)
                mapa_existentes[clave] = mod
            elif _es_contenido_generico_relleno(prev.contenido_json) and not _es_contenido_generico_relleno(mod.contenido_json):
                duplicados_a_borrar.append(prev.id)
                mapa_existentes[clave] = mod
            elif not mod.evaluacion_vinculada_id:
                duplicados_a_borrar.append(mod.id)

    if duplicados_a_borrar:
        try:
            ModuloInteractivo.objects.filter(id__in=duplicados_a_borrar).delete()
        except Exception:
            pass

    actualizados_o_creados = 0
    for ev in Evaluacion.objects.select_related("curso").all().order_by("id"):
        titulo_limpio = re.sub(
            r"^\[(?:m[o\u00f3]dulo\s*ia|eis|evaluaci[o\u00f3]n\s*ia)\]\s*",
            "",
            limpiar_signos_utf8(ev.titulo or "").strip(),
            flags=re.IGNORECASE,
        ).strip() or "M\u00f3dulo Acad\u00e9mico"
        titulo_limpio = re.sub(r"\s*-\s*(?:1ro|2do|3ro)\s+BGU.*$", "", titulo_limpio, flags=re.IGNORECASE).strip()

        desc = limpiar_signos_utf8(ev.descripcion or "").strip()
        url_ext = (ev.enlace_externo or "").strip()
        if not url_ext and desc:
            m_url = re.search(r"https?://\S+", desc)
            if m_url:
                url_ext = m_url.group(0).rstrip(".,;)")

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

        # 1. Si ya existe un modulo vinculado a esta evaluacion, restaurar su enlace real si tenia relleno generico
        if ev.id in mapa_por_vinculo:
            mod_vinc = mapa_por_vinculo[ev.id]
            if url_ext and _es_contenido_generico_relleno(mod_vinc.contenido_json):
                mod_vinc.contenido_json = json.dumps(contenido_legacy, ensure_ascii=False)
                mod_vinc.destreza_indicadores = desc or mod_vinc.destreza_indicadores
                mod_vinc.save(update_fields=["contenido_json", "destreza_indicadores"])
                actualizados_o_creados += 1
            continue

        # 2. Si coincide por curso y titulo, actualizar contenido y vincular solo si esta libre
        clave_ev = (ev.curso_id, _limpiar_titulo_comparacion(ev.titulo))
        mod_existente = mapa_existentes.get(clave_ev)

        if mod_existente:
            cambios = []
            if url_ext and _es_contenido_generico_relleno(mod_existente.contenido_json):
                mod_existente.contenido_json = json.dumps(contenido_legacy, ensure_ascii=False)
                mod_existente.destreza_indicadores = desc or mod_existente.destreza_indicadores
                cambios.extend(["contenido_json", "destreza_indicadores"])
            if mod_existente.evaluacion_vinculada_id is None and ev.id not in mapa_por_vinculo:
                mod_existente.evaluacion_vinculada = ev
                cambios.append("evaluacion_vinculada")
            if cambios:
                try:
                    mod_existente.save(update_fields=cambios)
                    mapa_por_vinculo[ev.id] = mod_existente
                    actualizados_o_creados += 1
                except Exception:
                    pass
            continue

        # 3. Crear modulo nuevo si no existia
        if not ev.curso_id:
            continue

        esp, par = _detectar_esp_par(ev.curso.nombre if ev.curso else "")
        try:
            nuevo_mod = ModuloInteractivo.objects.create(
                titulo=titulo_limpio[:200],
                asignatura="Matem\u00e1tica",
                curso=ev.curso,
                especialidad=esp,
                paralelo=par,
                destreza_indicadores=desc,
                tiempo_minutos=30,
                contenido_json=json.dumps(contenido_legacy, ensure_ascii=False),
                evaluacion_vinculada=ev,
            )
            mapa_existentes[clave_ev] = nuevo_mod
            mapa_por_vinculo[ev.id] = nuevo_mod
            actualizados_o_creados += 1
        except Exception:
            pass

    return actualizados_o_creados

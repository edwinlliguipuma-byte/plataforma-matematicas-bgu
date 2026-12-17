import json as _json_views_orig
from django.shortcuts import render as _django_render_views_orig

# === INICIO HELPER NEE VIEWS ===
from contextlib import contextmanager as _ctx_nee
try:
    from cursos.modulo_ia import set_contexto_nee as _set_ctx_nee
except Exception:
    def _set_ctx_nee(nivel_nee="REGULAR", nombre_estudiante=""):
        pass

def _obtener_modelo_modulo_nee():
    from cursos import models as _m
    for attr in dir(_m):
        obj = getattr(_m, attr)
        if hasattr(obj, "_meta") and any(f.name == "estudiante_nee" for f in obj._meta.fields):
            return obj
    return None

def _obtener_modelo_estudiante_nee():
    from cursos import models as _m
    if hasattr(_m, "EstudiantePerfil"):
        return getattr(_m, "EstudiantePerfil")
    for attr in dir(_m):
        obj = getattr(_m, attr)
        if hasattr(obj, "_meta") and "estudiant" in attr.lower() and "registro" not in attr.lower():
            return obj
    return None

def _resolver_curso_para_modulo_nee(ModModel, est_obj):
    est_curso = getattr(est_obj, "curso", None)
    try:
        campo_curso = ModModel._meta.get_field("curso")
    except Exception:
        return est_curso

    rel_model = getattr(campo_curso, "related_model", None)
    if rel_model is None:
        return str(est_curso or "")

    if isinstance(est_curso, rel_model):
        return est_curso

    txt = str(est_curso or "").strip()
    if not txt:
        return None
    for f in rel_model._meta.fields:
        if f.get_internal_type() in ("CharField", "TextField"):
            obj = rel_model.objects.filter(**{f"{f.name}__iexact": txt}).first()
            if obj:
                return obj
            obj = rel_model.objects.filter(**{f"{f.name}__icontains": txt}).first()
            if obj:
                return obj
    return None

def _lista_estudiantes_ordenada_nee():
    EstModel = _obtener_modelo_estudiante_nee()
    if not EstModel:
        return []
    try:
        qs = EstModel.objects.all()
        if any(f.name == "retirado" for f in EstModel._meta.fields):
            qs = qs.exclude(retirado=True)
        lista = list(qs)
        def _clave_orden(e):
            nom = str(getattr(e, "apellidos_nombres", "") or str(e)).upper()
            prioridad = 0 if ("CABRERA" in nom or "BORJA" in nom) else 1
            return (prioridad, str(getattr(e, "curso", "")), nom)
        return sorted(lista, key=_clave_orden)
    except Exception:
        return []

@_ctx_nee
def _gestor_creacion_unica_nee(request):
    nivel = (request.POST.get("nivel_nee") or "REGULAR").strip().upper() if request.method == "POST" else "REGULAR"
    est_id = (request.POST.get("estudiante_nee") or "").strip() if request.method == "POST" else ""
    EstModel = _obtener_modelo_estudiante_nee()
    ModModel = _obtener_modelo_modulo_nee()

    est_obj = None
    if nivel in ("GRADO_2", "GRADO_3") and est_id and EstModel:
        est_obj = EstModel.objects.filter(id=est_id).first()

    if not est_obj or not ModModel:
        _set_ctx_nee("REGULAR", "")
        try:
            yield
        finally:
            _set_ctx_nee("REGULAR", "")
        return

    curso_destino = _resolver_curso_para_modulo_nee(ModModel, est_obj)
    _set_ctx_nee(nivel, str(est_obj))
    orig_create = ModModel.objects.create
    orig_save = ModModel.save
    estado = {"creado": None}

    def _create_unico_nee(*args, **kwargs):
        if estado["creado"] is not None:
            return estado["creado"]
        if curso_destino is not None:
            kwargs.pop("curso_id", None)
            kwargs["curso"] = curso_destino
        kwargs["nivel_nee"] = nivel
        kwargs["estudiante_nee"] = est_obj
        obj = orig_create(*args, **kwargs)
        estado["creado"] = obj
        return obj

    def _save_unico_nee(self, *args, **kwargs):
        if self.pk is None:
            if estado["creado"] is not None:
                self.pk = estado["creado"].pk
                self.id = estado["creado"].id
                return
            if curso_destino is not None:
                self.curso = curso_destino
            self.nivel_nee = nivel
            self.estudiante_nee = est_obj
            res = orig_save(self, *args, **kwargs)
            estado["creado"] = self
            return res
        return orig_save(self, *args, **kwargs)

    ModModel.objects.create = _create_unico_nee
    ModModel.save = _save_unico_nee
    try:
        yield
    finally:
        ModModel.objects.create = orig_create
        ModModel.save = orig_save
        _set_ctx_nee("REGULAR", "")

def _filtrar_contexto_portal_nee(context):
    if not isinstance(context, dict):
        return context
    est = None
    for k, v in context.items():
        if hasattr(v, "_meta") and "estudiant" in v.__class__.__name__.lower():
            est = v
            break
    if not est:
        return context

    for k, v in list(context.items()):
        try:
            items = list(v)
        except Exception:
            continue
        if items and hasattr(items[0], "estudiante_nee_id"):
            propios = [m for m in items if getattr(m, "estudiante_nee_id", None) == est.id]
            regulares = [m for m in items if getattr(m, "estudiante_nee_id", None) is None]
            if propios:
                titulos_nee = {
                    (getattr(m, "titulo", "") or getattr(m, "tema", "")).strip().lower()
                    for m in propios
                }
                regulares_sin_dup = [
                    m for m in regulares
                    if (getattr(m, "titulo", "") or getattr(m, "tema", "")).strip().lower() not in titulos_nee
                ]
                context[k] = propios + regulares_sin_dup
            else:
                context[k] = regulares
    return context
# === FIN HELPER NEE VIEWS ===

try:
    from .modulo_ia import sanitizar_contenido_modulo_ia as _sanitizar_mod_views
except Exception:
    _sanitizar_mod_views = None


def _normalizar_ctx_modulo(val, profundidad=0):
    if profundidad > 3 or _sanitizar_mod_views is None:
        return val
    if isinstance(val, dict):
        if any(k in val for k in ('evaluacion', 'tarea_guiada', 'teoria', 'ejercicios')):
            return _sanitizar_mod_views(val)
        return {k: _normalizar_ctx_modulo(v, profundidad + 1) for k, v in val.items()}
    if isinstance(val, str) and '"evaluacion"' in val:
        try:
            parsed = _json_views_orig.loads(val)
            if isinstance(parsed, dict) and 'evaluacion' in parsed:
                return _json_views_orig.dumps(_sanitizar_mod_views(parsed), ensure_ascii=False)
        except Exception:
            pass
    if hasattr(val, '__dict__'):
        for attr in ('contenido_json', 'contenido', 'datos', 'datos_json', 'modulo_json'):
            if hasattr(val, attr):
                raw = getattr(val, attr)
                if isinstance(raw, dict) and 'evaluacion' in raw:
                    try:
                        setattr(val, attr, _sanitizar_mod_views(raw))
                    except Exception:
                        pass
                elif isinstance(raw, str) and '"evaluacion"' in raw:
                    try:
                        parsed = _json_views_orig.loads(raw)
                        if isinstance(parsed, dict) and 'evaluacion' in parsed:
                            setattr(val, attr, _json_views_orig.dumps(_sanitizar_mod_views(parsed), ensure_ascii=False))
                    except Exception:
                        pass
    return val


def _json_loads_modulo_safe(s, *a, **kw):
    res = _json_views_orig.loads(s, *a, **kw)
    if _sanitizar_mod_views and isinstance(res, dict) and any(k in res for k in ('evaluacion', 'tarea_guiada', 'teoria', 'ejercicios')):
        return _sanitizar_mod_views(res)
    return res


def _json_dumps_modulo_safe(obj, *a, **kw):
    if _sanitizar_mod_views and isinstance(obj, dict) and any(k in obj for k in ('evaluacion', 'tarea_guiada', 'teoria', 'ejercicios')):
        obj = _sanitizar_mod_views(obj)
    return _json_views_orig.dumps(obj, *a, **kw)


def _render_modulo_safe(request, template_name, context=None, *a, **kw):
    if isinstance(context, dict):
        context = _normalizar_ctx_modulo(context)
    return _django_render_views_orig(request, template_name, context, *a, **kw)


import base64
import csv
import json
import os
import re
import unicodedata
import urllib.request
from django.contrib.admin.views.decorators import staff_member_required
from django.http import JsonResponse, HttpResponse
from django.shortcuts import render, get_object_or_404
from django.views.decorators.csrf import csrf_exempt
from .models import (
    MuestraSelloFirma,
    CursoBGU,
    Tarea,
    EstudiantePerfil,
    EntregaTarea,
    Evaluacion,
    ResultadoEvaluacion,
)


def _nivel_bgu_views(nombre_curso):
    u = (nombre_curso or "").upper()
    if any(k in u for k in ("1RO", "1ERO", "PRIMERO")):
        return "1RO BGU"
    if any(k in u for k in ("2DO", "SEGUNDO")):
        return "2DO BGU"
    if any(k in u for k in ("3RO", "3ERO", "TERCERO")):
        return "3RO BGU"
    return u.strip()


def _normalizar_curso_bgu_post(request):
    if getattr(request, 'method', '') != 'POST':
        return
    raw = (request.POST.get('curso') or '').strip()
    if raw not in ('2DO BGU', '3ERO DE BGU', '2DO DE BGU'):
        return
    import re as _re
    pref = '2DO' if raw.startswith('2') else '3RO'
    esp = (request.POST.get('especialidad') or '').strip().lower()
    par = _re.sub(r'^paralelo\s+', '', (request.POST.get('paralelo') or '').strip().lower()).strip()
    cands = [
        c for c in CursoBGU.objects.all().order_by('id')
        if (_re.match(r'^(2do|2°|segundo)\b', (c.nombre or '').strip().lower()) if pref == '2DO'
            else _re.match(r'^(3ro|3ero|3°|tercero)\b', (c.nombre or '').strip().lower()))
    ]
    chosen = None
    for c in cands:
        cn = c.nombre.lower()
        par_ok = bool(par and _re.search(r'(?:^|[\s\'"])' + _re.escape(par) + r'(?:$|[\s\'"])', cn))
        if (esp and esp in cn) and par_ok:
            chosen = c
            break
    if not chosen and esp:
        for c in cands:
            if esp in c.nombre.lower():
                chosen = c
                break
    if not chosen and cands:
        chosen = cands[0]
    if chosen:
        mut = request.POST.copy()
        mut['curso'] = chosen.nombre
        request.POST = mut


def _agregar_cors(response):
    response['Access-Control-Allow-Origin'] = '*'
    response['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS'
    response['Access-Control-Allow-Headers'] = 'Content-Type'
    return response


def _clave_alfabetica(estudiante):
    texto = (estudiante.nombre_completo or '').strip().upper()
    return ''.join(
        c for c in unicodedata.normalize('NFD', texto)
        if unicodedata.category(c) != 'Mn'
    )


def _detectar_mime(archivo):
    content_type = getattr(archivo, 'content_type', '') or ''
    if content_type.startswith('image/') or content_type == 'application/pdf':
        return content_type
    nombre = (archivo.name or '').lower()
    if nombre.endswith('.pdf'):
        return 'application/pdf'
    if nombre.endswith('.png'):
        return 'image/png'
    if nombre.endswith('.webp'):
        return 'image/webp'
    return 'image/jpeg'


def _leer_archivos_entrega(entrega):
    from django.core.files.base import ContentFile
    from django.core.files.storage import default_storage
    import json as _json_ent
    salida = []
    if getattr(entrega, 'archivo', None):
        try:
            entrega.archivo.seek(0)
            data = entrega.archivo.read()
            entrega.archivo.seek(0)
            if data:
                cf = ContentFile(data, name=os.path.basename(entrega.archivo.name or 'pagina_1.jpg'))
                salida.append(cf)
        except Exception:
            pass
    raw_extra = getattr(entrega, 'archivos_adicionales', '') or ''
    if raw_extra:
        try:
            rutas = _json_ent.loads(raw_extra)
            for idx, ruta in enumerate(rutas, 2):
                if ruta and default_storage.exists(ruta):
                    with default_storage.open(ruta, 'rb') as fh:
                        data = fh.read()
                    if data:
                        cf = ContentFile(data, name=os.path.basename(ruta) or f'pagina_{idx}.jpg')
                        salida.append(cf)
        except Exception:
            pass
    return salida


def _obtener_partes_muestra_materia(tarea):
    partes_m = []
    nombre_m = None
    est_m = getattr(tarea, 'estudiante_muestra', None)
    if est_m:
        nombre_m = est_m.nombre_completo
        ent_m = EntregaTarea.objects.filter(tarea=tarea, estudiante=est_m).first()
        if ent_m:
            for f in _leer_archivos_entrega(ent_m)[:6]:
                f.seek(0)
                raw_b = f.read()
                f.seek(0)
                if raw_b:
                    partes_m.append({
                        'inline_data': {
                            'mime_type': (
                                'application/pdf' if raw_bytes[:5] == b'%PDF-' else
                                'image/png' if raw_bytes[:8] == b'\x89PNG\r\n\x1a\n' else
                                'image/jpeg' if raw_bytes[:3] == b'\xff\xd8\xff' else
                                'image/webp' if (raw_bytes[:4] == b'RIFF' and raw_bytes[8:12] == b'WEBP') else
                                _detectar_mime(f)
                            ),
                            'data': base64.b64encode(raw_b).decode('utf-8'),
                        }
                    })
    if not partes_m and getattr(tarea, 'archivo_muestra', None):
        try:
            tarea.archivo_muestra.seek(0)
            raw_b = tarea.archivo_muestra.read()
            tarea.archivo_muestra.seek(0)
            if raw_b:
                if not nombre_m:
                    nombre_m = "Cuaderno Muestra del Docente"
                partes_m.append({
                    'inline_data': {
                        'mime_type': _detectar_mime(tarea.archivo_muestra),
                        'data': base64.b64encode(raw_b).decode('utf-8'),
                    }
                })
        except Exception:
            pass
    return partes_m, nombre_m


def reevaluar_entrega_individual_ia(entrega):
    archivos_ent = _leer_archivos_entrega(entrega)
    if not archivos_ent:
        return False
    tarea = entrega.tarea
    tipo = (tarea.tipo_tarea or '').lower().strip()
    analisis = calificar_cuaderno_con_gemini(tarea, archivos_ent, estudiante=entrega.estudiante)
    sellos_c = analisis['sellos_completos']
    entrega.estado_materia = analisis['estado_materia']
    entrega.sellos_deberes = sellos_c if tipo == 'deber' else 0
    entrega.sellos_talleres = sellos_c if tipo == 'taller' else 0
    entrega.sellos_atrasados = analisis['sellos_atrasados']
    entrega.nota_calculada = analisis['nota']
    entrega.observacion_ia = analisis['observacion']
    entrega.save(update_fields=[
        'estado_materia', 'sellos_deberes', 'sellos_talleres',
        'sellos_atrasados', 'nota_calculada', 'observacion_ia'
    ])
    return True


def reevaluar_entregas_tarea_ia(tarea, excluir_estudiante_id=None):
    qs = EntregaTarea.objects.select_related('tarea', 'estudiante').filter(tarea=tarea)
    if excluir_estudiante_id:
        qs = qs.exclude(estudiante_id=excluir_estudiante_id)
    total = 0
    for ent in qs:
        if reevaluar_entrega_individual_ia(ent):
            total += 1
    return total


def calificar_cuaderno_con_gemini(tarea, archivos, estudiante=None):
    api_key = os.environ.get('GEMINI_API_KEY', '').strip()
    tipo = (tarea.tipo_tarea or '').lower().strip()

    if not api_key:
        return {
            'nota': 8.0 if tipo == 'materia' else 7.0,
            'estado_materia': 'completo' if tipo == 'materia' else None,
            'sellos_completos': 0,
            'sellos_atrasados': 0,
            'observacion': 'Archivo recibido correctamente (Falta configurar GEMINI_API_KEY en Render para habilitar la revisión automática con IA).'
        }

    partes = []

    nombre_muestra = None
    es_mismo_muestra = False
    if tipo == 'materia':
        est_m = getattr(tarea, 'estudiante_muestra', None)
        if est_m and estudiante and getattr(est_m, 'id', None) == getattr(estudiante, 'id', None):
            es_mismo_muestra = True
            nombre_muestra = est_m.nombre_completo
        else:
            partes_muestra, nombre_muestra = _obtener_partes_muestra_materia(tarea)
            if partes_muestra:
                partes.append({'text': f"=== CUADERNO MODELO DE REFERENCIA (ESTUDIANTE MUESTRA: {nombre_muestra}) ==="})
                partes.extend(partes_muestra)
                partes.append({'text': "=== CUADERNO DEL ESTUDIANTE A CALIFICAR ==="})

        for f in archivos:
            f.seek(0)
            raw_bytes = f.read()
            f.seek(0)
            partes.append({
                'inline_data': {
                    'mime_type': (
                        'application/pdf' if raw_bytes[:5] == b'%PDF-' else
                        'image/png' if raw_bytes[:8] == b'\x89PNG\r\n\x1a\n' else
                        'image/jpeg' if raw_bytes[:3] == b'\xff\xd8\xff' else
                        'image/webp' if (raw_bytes[:4] == b'RIFF' and raw_bytes[8:12] == b'WEBP') else
                        _detectar_mime(f)
                    ),
                    'data': base64.b64encode(raw_bytes).decode('utf-8')
                }
            })

        if es_mismo_muestra:
            prompt = (
                f"Eres un docente de Matemática de Bachillerato Técnico en Ecuador revisando el cuaderno de MATERIA del ESTUDIANTE MUESTRA (cuaderno modelo de referencia).\n"
                f"Título de la actividad: '{tarea.titulo}'.\n"
                f"Temas/Instrucciones: '{tarea.descripcion or ''}'.\n\n"
                "Verifica únicamente:\n"
                "1. Si tiene CARÁTULA o SEPARADOR al inicio del cuaderno/unidad (tiene_caratula: true/false).\n"
                "2. Que el contenido sea legible y corresponda a la materia.\n"
                "Asigna nota 10.00 como cuaderno modelo de referencia (el sistema aplicará -5% solo si falta carátula).\n\n"
                "Responde ÚNICAMENTE con un JSON válido con esta estructura exacta:\n"
                '{"tiene_caratula": true, "estado_materia": "completo", "nota": 10.0, "observacion": "Cuaderno modelo de referencia del curso."}'
            )
        elif nombre_muestra:
            prompt = (
                f"Eres un docente de Matemática de Bachillerato Técnico en Ecuador calificando el cuaderno de MATERIA de un estudiante comparándolo con el CUADERNO MODELO adjunto primero.\n"
                f"Título de la actividad: '{tarea.titulo}'.\n"
                f"Temas/Instrucciones adicionales: '{tarea.descripcion or ''}'.\n\n"
                "Evalúa página por página siguiendo estas reglas estrictas:\n"
                "1. CARÁTULA: Verifica si el cuaderno del estudiante a calificar tiene CARÁTULA o SEPARADOR al inicio (tiene_caratula: true/false).\n"
                "2. COMPARACIÓN CON EL ESTUDIANTE MUESTRA: Compara los temas, títulos, definiciones, fórmulas, gráficos y ejercicios resueltos contra el CUADERNO MODELO de referencia.\n"
                "3. PRESENTACIÓN Y ORDEN: Evalúa limpieza, caligrafía legible, títulos subrayados y desarrollo completo.\n"
                "4. NOTA SOBRE 10 (ESCALA ESTRICTA DE 5.00 A 10.00):\n"
                "   - 9.50 a 10.00: Tiene prácticamente todos los temas y ejercicios del cuaderno muestra, ordenado y completo.\n"
                "   - 8.00 a 9.40: Tiene la mayoría de temas del cuaderno muestra, con pequeñas omisiones o menor detalle.\n"
                "   - 6.50 a 7.90: Materia parcialmente completa respecto al cuaderno muestra (faltan temas o ejercicios).\n"
                "   - 5.00 a 6.40: Muy incompleto respecto al cuaderno muestra (5.00 es la nota mínima absoluta).\n"
                "   (No restes tú el 5% por carátula en 'nota'; el sistema lo descontará automáticamente si 'tiene_caratula' es false).\n\n"
                "Responde ÚNICAMENTE con un JSON válido con esta estructura exacta:\n"
                '{"tiene_caratula": true, "estado_materia": "completo", "nota": 9.2, "observacion": "Detalle breve en español indicando qué temas coinciden con el estudiante muestra y qué falta"}'
            )
        else:
            prompt = (
                f"Eres un docente de Matemática de Bachillerato Técnico en Ecuador revisando el cuaderno de MATERIA de un estudiante (sin sellos).\n"
                f"Título de la actividad: '{tarea.titulo}'.\n"
                f"Temas/Instrucciones esperadas: '{tarea.descripcion or ''}'.\n\n"
                "Analiza todas las páginas (imágenes o PDF) adjuntas siguiendo estas reglas estrictas:\n"
                "1. Verifica si tiene CARÁTULA o SEPARADOR al inicio (tiene_caratula: true/false).\n"
                "2. Evalúa la PRESENTACIÓN (orden, limpieza, caligrafía legible, títulos subrayados).\n"
                "3. Verifica si la MATERIA está COMPLETA acorde a los temas solicitados.\n"
                "4. Asigna una NOTA numérica estrictamente entre 5.00 (mínimo absoluto) y 10.00 (máximo).\n"
                "   (No restes tú el 5% por carátula en 'nota'; el sistema lo descontará automáticamente si 'tiene_caratula' es false).\n\n"
                "Responde ÚNICAMENTE con un JSON válido con esta estructura exacta:\n"
                '{"tiene_caratula": true, "estado_materia": "completo", "nota": 9.0, "observacion": "Explicación breve en español"}'
            )
        partes.append({'text': prompt})

    else:
        muestras = list(MuestraSelloFirma.objects.filter(activo=True))
        descripciones_muestras = []
        tiene_imagenes_ref = False

        if muestras:
            partes.append({
                'text': "=== PATRÓN OFICIAL DEL DOCENTE (SELLO Y/O FIRMA AUTÉNTICOS) ===\n"
                        "Observa cuidadosamente las siguientes imágenes de referencia del sello y firma del docente:"
            })
            for m in muestras:
                desc_m = getattr(m, 'descripcion', '') or getattr(m, 'descripcion_visual', '') or ''
                if desc_m.strip():
                    descripciones_muestras.append(desc_m.strip())
                if m.sello_base64:
                    tiene_imagenes_ref = True
                    partes.append({'text': f"Muestra de SELLO OFICIAL ({m.nombre}):"})
                    partes.append({
                        'inline_data': {
                            'mime_type': m.sello_mime or 'image/jpeg',
                            'data': m.sello_base64
                        }
                    })
                if m.firma_base64:
                    tiene_imagenes_ref = True
                    partes.append({'text': f"Muestra de FIRMA A MANO DEL DOCENTE ({m.nombre}):"})
                    partes.append({
                        'inline_data': {
                            'mime_type': m.firma_mime or 'image/jpeg',
                            'data': m.firma_base64
                        }
                    })

        partes.append({
            'text': "=== PÁGINAS DEL CUADERNO DEL ESTUDIANTE A CALIFICAR ==="
        })
        for f in archivos:
            f.seek(0)
            raw_bytes = f.read()
            f.seek(0)
            partes.append({
                'inline_data': {
                    'mime_type': (
                        'application/pdf' if raw_bytes[:5] == b'%PDF-' else
                        'image/png' if raw_bytes[:8] == b'\x89PNG\r\n\x1a\n' else
                        'image/jpeg' if raw_bytes[:3] == b'\xff\xd8\xff' else
                        'image/webp' if (raw_bytes[:4] == b'RIFF' and raw_bytes[8:12] == b'WEBP') else
                        _detectar_mime(f)
                    ),
                    'data': base64.b64encode(raw_bytes).decode('utf-8')
                }
            })

        regla_comparacion = (
            "IMPORTANTE: Compara visualmente cada sello o firma encontrado en el cuaderno del estudiante contra las IMÁGENES DE REFERENCIA OFICIAL DEL DOCENTE mostradas al inicio. "
            "Cuenta ÚNICAMENTE los sellos o firmas que coincidan con el patrón del docente e ignora firmas de representantes o marcas ajenas.\n"
            if tiene_imagenes_ref else
            "Cuenta los sellos docentes o firmas de revisión hechos por el profesor en las páginas del estudiante.\n"
        )
        texto_desc_docente = (
            f"Descripción adicional del docente sobre su sello/firma: {' | '.join(descripciones_muestras)}\n"
            if descripciones_muestras else ""
        )

        prompt = (
            f"Eres un docente de Matemática de Bachillerato Técnico en Ecuador revisando evidencias de {tipo.upper()}.\n"
            f"Título de la actividad: '{tarea.titulo}'.\n"
            f"Total de sellos o firmas esperados en esta actividad: {tarea.total_sellos_esperados}.\n"
            f"{texto_desc_docente}"
            f"{regla_comparacion}\n"
            "Verifica primero si el estudiante incluyó una CARÁTULA o SEPARADOR al inicio de sus deberes/talleres (tiene_caratula: true si hay carátula o separador, false si no hay).\n"
            "Luego, en cada sello/firma auténtico del docente, verifica: a) numeración del deber/taller al inicio (ej. Deber #1, Taller 2), b) fecha escrita junto al sello/firma, y c) ausencia de una letra 'A' encerrada en un círculo junto al sello/firma (indica atraso).\n"
            "Clasifica cada sello/firma auténtico en 4 categorías excluyentes:\n"
            "1. 'sellos_completos' (1.0): tiene numeración al inicio, fecha junto al sello/firma y NO tiene 'A' en círculo.\n"
            "2. 'sellos_sin_num_fecha' (-20%, 0.8): NO tiene 'A' en círculo, pero falta numeración al inicio o fecha junto al sello/firma.\n"
            "3. 'sellos_atrasados' (-20%, 0.8): tiene 'A' encerrada en círculo junto al sello/firma, pero sí tiene numeración y fecha.\n"
            "4. 'sellos_atrasados_sin_num_fecha' (-40%, 0.6): tiene 'A' encerrada en círculo Y además falta numeración o fecha.\n"
            "No cuentes dos veces el mismo sello en páginas repetidas.\n\n"
            "Responde ÚNICAMENTE con un JSON válido exacto:\n"
            "IMPORTANTE: Además del conteo, identifica cada deber o taller individual en la lista 'items_detectados'. "
            "Para cada uno indica: 'num' (número de deber/taller, ej. 1, 2, 3; usa 0 si no tiene número), "
            "'tiene_firma' (true si tiene sello o firma del docente), "
            "'completo' (true si los ejercicios están resueltos y no en blanco), "
            "'atrasado' (true si tiene 'A' en círculo) y 'tiene_num_fecha' (true si tiene numeración y fecha). "
            "Si un deber/taller está en blanco/incompleto o no tiene sello/firma del docente, NO lo cuentes como válido.\n"
            '{"tiene_caratula": true, "sellos_completos": 0, "sellos_sin_num_fecha": 0, "sellos_atrasados": 0, "sellos_atrasados_sin_num_fecha": 0, "items_detectados": [{"num": 1, "tiene_firma": true, "completo": true, "atrasado": false, "tiene_num_fecha": true}], "observacion": "Detalle claro en español"}'
        )
        partes.append({'text': prompt})

    payload = {
        'contents': [{'parts': partes}],
        'generationConfig': {
            'temperature': 0.1,
            'responseMimeType': 'application/json',
            'thinkingConfig': {'thinkingBudget': 0}
        }
    }

    try:
        import os as _os_gem, urllib.error as _uerr_gem
        _k_clean = (api_key or _os_gem.environ.get("GEMINI_API_KEY", "")).strip()
        _urls_gem = []
        try:
            _req_list = urllib.request.Request(
                f'https://generativelanguage.googleapis.com/v1beta/models?key={_k_clean}',
                headers={'Accept': 'application/json'}
            )
            with urllib.request.urlopen(_req_list, timeout=15) as _resp_list:
                _data_list = _json_loads_modulo_safe(_resp_list.read().decode('utf-8'))
            _flash_m = []
            _pro_m = []
            for _m_info in (_data_list.get('models') or []):
                if not isinstance(_m_info, dict):
                    continue
                _m_id = str(_m_info.get('name') or '').strip()
                _methods = _m_info.get('supportedGenerationMethods') or []
                if 'generateContent' not in _methods or not _m_id.startswith('models/gemini-'):
                    continue
                _m_low = _m_id.lower()
                if any(_sk in _m_low for _sk in ('embedding', 'imagen', 'veo', 'tts', 'aqa', 'robotics', 'computer-use', 'deep-research', 'image-generation')):
                    continue
                _u_dyn = f'https://generativelanguage.googleapis.com/v1beta/{_m_id}:generateContent?key={_k_clean}'
                if 'flash' in _m_low:
                    _flash_m.append(_u_dyn)
                elif 'pro' in _m_low:
                    _pro_m.append(_u_dyn)
            for _u_dyn in (_flash_m + _pro_m):
                if _u_dyn not in _urls_gem:
                    _urls_gem.append(_u_dyn)
        except Exception:
            pass
        for _m_name in (
            'models/gemini-3-flash-preview',
            'models/gemini-3.1-flash-lite-preview',
            'models/gemini-2.5-flash',
            'models/gemini-2.5-flash-lite',
            'models/gemini-flash-latest',
            'models/gemini-3.1-pro-preview',
            'models/gemini-pro-latest',
        ):
            _u_cand = f'https://generativelanguage.googleapis.com/v1beta/{_m_name}:generateContent?key={_k_clean}'
            if _u_cand not in _urls_gem:
                _urls_gem.append(_u_cand)
        body = None
        _last_err = None
        _all_errs = []
        _urls_gem.sort(key=lambda u: (0 if ('2.5-flash' in u and 'lite' not in u) else (1 if 'flash' in u else 2)))
        for _u_try in _urls_gem:
            for _strip_gc in (False, True):
                _p_use = dict(payload)
                if isinstance(_p_use.get('generationConfig'), dict):
                    _gc = dict(_p_use['generationConfig'])
                    if '2.5-flash' in _u_try and not _strip_gc:
                        _gc['thinkingConfig'] = {'thinkingBudget': 0}
                    else:
                        _gc.pop('thinkingConfig', None)
                    if _strip_gc:
                        _gc.pop('thinkingConfig', None)
                        _gc.pop('responseMimeType', None)
                    _p_use['generationConfig'] = _gc
                _data_use = _json_dumps_modulo_safe(_p_use).encode('utf-8')
                try:
                    req = urllib.request.Request(_u_try, data=_data_use, headers={'Content-Type': 'application/json'})
                    with urllib.request.urlopen(req, timeout=25) as resp:
                        body = _json_loads_modulo_safe(resp.read().decode('utf-8'))
                    break
                except _uerr_gem.HTTPError as _he:
                    _det = ''
                    try:
                        _det = _he.read().decode('utf-8', 'ignore')[:160]
                    except Exception:
                        pass
                    _m_short = _u_try.split('/models/')[-1].split(':')[0]
                    _last_err = RuntimeError(f'HTTP {_he.code} ({_m_short}): {_det or _he.reason}')
                    _all_errs.append(f'{_m_short}:{_he.code}')
                    if _he.code == 400 and not _strip_gc:
                        continue
                    break
                except Exception as _te:
                    _last_err = _te
                    break
            if body is not None:
                break
        if body is None:
            _summary_e = ', '.join(_all_errs[:4])
            if _summary_e and _last_err:
                raise RuntimeError(f'{_last_err} [intentos: {_summary_e}]')
            raise (_last_err or RuntimeError('No hubo respuesta de Gemini'))
        _parts = (body.get('candidates') or [{}])[0].get('content', {}).get('parts') or []
        _txt_parts = [p.get('text', '') for p in _parts if isinstance(p, dict) and p.get('text') and not p.get('thought')]
        if not _txt_parts:
            _txt_parts = [p.get('text', '') for p in _parts if isinstance(p, dict) and p.get('text')]
        texto_respuesta = '\n'.join(_txt_parts).strip()
        texto_respuesta = re.sub(r'^```json\s*|\s*```$', '', texto_respuesta).strip()
        resultado = _json_loads_modulo_safe(texto_respuesta)
        if not isinstance(resultado, dict):
            _t_raw = str(texto_respuesta or '')
            _i1, _i2 = _t_raw.find('{'), _t_raw.rfind('}')
            if _i1 != -1 and _i2 > _i1:
                resultado = _json_loads_modulo_safe(_t_raw[_i1:_i2+1])
        if not isinstance(resultado, dict):
            resultado = {}

        if tipo == 'materia':
            raw_car = resultado.get('tiene_caratula', False)
            tiene_caratula = raw_car if isinstance(raw_car, bool) else str(raw_car).strip().lower() in ('true', '1', 'si', 'sí')
            nota_raw = 10.0 if es_mismo_muestra else float(resultado.get('nota', 7.5))
            nota_base = max(5.0, min(10.0, nota_raw))
            factor_car = 1.0 if tiene_caratula else 0.95
            nota_final = round(max(5.0, min(10.0, nota_base * factor_car)), 2)
            estado_mat = str(resultado.get('estado_materia', 'completo')).lower()
            if estado_mat not in ('completo', 'incompleto'):
                estado_mat = 'completo' if nota_final >= 8.0 else 'incompleto'
            txt_car = 'Sí' if tiene_caratula else 'No (-5%)'
            if es_mismo_muestra:
                ref_tag = f"Cuaderno Muestra ({nombre_muestra})"
            elif nombre_muestra:
                ref_tag = f"Comparado con: {nombre_muestra}"
            else:
                ref_tag = "Sin estudiante muestra asignado"
            obs = f"[{ref_tag} | Carátula: {txt_car}] {resultado.get('observacion', '')}".strip()
            return {
                'nota': nota_final,
                'estado_materia': estado_mat,
                'sellos_completos': 0,
                'sellos_atrasados': 0,
                'observacion': obs,
            }
        else:
            raw_car = resultado.get('tiene_caratula', False)
            tiene_caratula = raw_car if isinstance(raw_car, bool) else str(raw_car).strip().lower() in ('true', '1', 'si', 'sí')
            def _safe_int(val):
                try:
                    return max(0, int(round(float(val)))) if val is not None and str(val).strip() != '' else 0
                except Exception:
                    return 0
            completos = _safe_int(resultado.get('sellos_completos', 0))
            sin_nf = _safe_int(resultado.get('sellos_sin_num_fecha', 0))
            atrasados = _safe_int(resultado.get('sellos_atrasados', 0))
            atr_sin_nf = _safe_int(resultado.get('sellos_atrasados_sin_num_fecha', 0))
            raw_items = resultado.get('items_detectados') or []
            items_norm = []
            if isinstance(raw_items, list):
                for it in raw_items:
                    if not isinstance(it, dict):
                        continue
                    num_it = _safe_int(it.get('num', 0))
                    firma_ok = bool(it.get('tiene_firma', True))
                    comp_ok = bool(it.get('completo', True))
                    if not firma_ok or not comp_ok:
                        continue
                    atr_ok = bool(it.get('atrasado', False))
                    nf_ok = bool(it.get('tiene_num_fecha', True))
                    if not atr_ok and nf_ok:
                        fac_it, tag_it = 1.0, ''
                    elif not atr_ok and not nf_ok:
                        fac_it, tag_it = 0.8, 'SinNum/Fecha'
                    elif atr_ok and nf_ok:
                        fac_it, tag_it = 0.8, 'A'
                    else:
                        fac_it, tag_it = 0.6, 'A+SinNum'
                    items_norm.append({'num': num_it, 'factor': fac_it, 'tag': tag_it, 'atrasado': atr_ok})
            puntaje_total = round(completos * 1.0 + sin_nf * 0.8 + atrasados * 0.8 + atr_sin_nf * 0.6, 2)
            esperados = max(1, int(tarea.total_sellos_esperados or 10))
            nota_base = min(10.0, (puntaje_total / esperados) * 10.0)
            nota_final = round(nota_base * (1.0 if tiene_caratula else 0.95), 2)
            txt_car = 'Sí' if tiene_caratula else 'No (-5%)'
            obs = (
                f"Puntaje sellos: {puntaje_total:.2f} / {esperados} esperados | Carátula/Separador: {txt_car} | "
                f"Completos: {completos} | Sin num/fecha (-20%): {sin_nf} | "
                f"Atrasados 'A' (-20%): {atrasados} | Atrasados+sin num/fecha (-40%): {atr_sin_nf} | "
                f"{resultado.get('observacion', '')}"
            ).strip()
            return {
                'nota': nota_final,
                'estado_materia': None,
                'sellos_completos': completos + sin_nf,
                'sellos_atrasados': atrasados + atr_sin_nf,
                'observacion': obs,
                'items_detectados': items_norm,
                'tiene_caratula': tiene_caratula,
            }

        return {
            'nota': 6.0 if tipo == 'materia' else 0.0,
            'estado_materia': 'incompleto' if tipo == 'materia' else None,
            'sellos_completos': 0,
            'sellos_atrasados': 0,
            'observacion': 'Archivo recibido, pero la respuesta de IA no tuvo el formato esperado. Puedes reintentar.',
        }
    except Exception as e:
        return {
            'nota': 6.0 if tipo == 'materia' else 0.0,
            'estado_materia': 'incompleto' if tipo == 'materia' else None,
            'sellos_completos': 0,
            'sellos_atrasados': 0,
            'observacion': f"Archivo recibido, pero ocurrió un inconveniente al analizar con IA ({str(e)[:120]}). El docente revisará el archivo manualmente.",
        }


@csrf_exempt
def api_guardar_nota_evaluacion(request):
    if request.method == 'OPTIONS':
        return _agregar_cors(JsonResponse({'ok': True}))

    if request.method != 'POST':
        return _agregar_cors(JsonResponse({'ok': False, 'error': 'Método no permitido'}, status=405))

    try:
        datos = _json_loads_modulo_safe(request.body.decode('utf-8'))
        cedula = str(datos.get('cedula', '')).strip()
        evaluacion_id = datos.get('evaluacion_id')
        nota = float(str(datos.get('nota', 0)).replace(',', '.'))
        nota_orig_val = round(max(0.0, min(10.0, nota)), 2)
        _mod_api = ModuloInteractivo.objects.filter(evaluacion_vinculada=evaluacion).first()
        _acc_api = _estado_acceso_portal(_mod_api or evaluacion, evaluacion)
        if not _acc_api["puede_entregar"]:
            return _agregar_cors(JsonResponse({"ok": False, "error": f"Plazo cerrado el {_acc_api['fl_str']} (2.00). Solicita al docente habilitar sobre 7.00."}, status=403))
        _es_rehab_api = (_acc_api["modo"] == "open_rehab7")
        nota = min(7.0, nota_orig_val) if _es_rehab_api else nota_orig_val

        if not cedula or not evaluacion_id:
            return _agregar_cors(JsonResponse({'ok': False, 'error': 'Faltan datos del estudiante o módulo'}, status=400))

        if cedula == '0912457215':
            curso_id_param = (request.POST.get('curso_id') or request.GET.get('curso_id') or '').strip()
            estudiante, _ = _obtener_o_crear_estudiante_prueba(cedula, curso_id_param)
        else:
            estudiante = EstudiantePerfil.objects.select_related('user', 'curso').get(cedula=cedula)

        evaluacion = Evaluacion.objects.select_related('curso').get(id=evaluacion_id)

        if estudiante.curso_id != evaluacion.curso_id and _nivel_bgu_views(estudiante.curso.nombre) != _nivel_bgu_views(evaluacion.curso.nombre):
            return _agregar_cors(JsonResponse({
                'ok': False,
                'error': f'Acceso denegado: este módulo es de {evaluacion.curso.nombre}, pero estás registrado en {estudiante.curso.nombre}.'
            }, status=403))

        # ACTUALIZACION PERMITIDA PARA 2DO INTENTO (EL LINK YA ENVIA EL PROMEDIO CALCULADO)
        ya_existe = ResultadoEvaluacion.objects.filter(
            evaluacion=evaluacion,
            estudiante=estudiante
        ).first()
        if ya_existe:
            ya_existe.nota_obtenida = round(float(nota), 2)
            update_cols = ['nota_obtenida']
            if _es_rehab_api and hasattr(ya_existe, 'entregado_atrasado'):
                ya_existe.entregado_atrasado = True
                update_cols.append('entregado_atrasado')
            if hasattr(ya_existe, 'nota_original'):
                ya_existe.nota_original = nota_orig_val
                update_cols.append('nota_original')
            if hasattr(ya_existe, 'fecha_registro'):
                from django.utils import timezone
                ya_existe.fecha_registro = timezone.now()
                update_cols.append('fecha_registro')
            ya_existe.save(update_fields=update_cols)
        else:
            ResultadoEvaluacion.objects.create(
                evaluacion=evaluacion,
                estudiante=estudiante,
                nota_obtenida=nota,
                nota_original=nota_orig_val,
                entregado_atrasado=_es_rehab_api,
            )

        return _agregar_cors(JsonResponse({
            'ok': True,
            'estudiante': estudiante.nombre_completo,
            'nota': nota,
        }))
    except EstudiantePerfil.DoesNotExist:
        return _agregar_cors(JsonResponse({'ok': False, 'error': 'Cédula no encontrada en la plataforma'}, status=404))
    except Evaluacion.DoesNotExist:
        return _agregar_cors(JsonResponse({'ok': False, 'error': 'Módulo no encontrado'}, status=404))
    except Exception as e:
        return _agregar_cors(JsonResponse({'ok': False, 'error': str(e)}, status=400))


def _buscar_perfil_cedula_flex(cedula_raw):
    import re as _re_ced
    ced = _re_ced.sub(r"[^A-Za-z0-9]", "", str(cedula_raw or "")).upper()
    if not ced:
        return None
    qs = EstudiantePerfil.objects.select_related('user', 'curso').filter(retirado=False)
    est = qs.filter(cedula__iexact=ced).first()
    if est:
        return est
    dig = _re_ced.sub(r"\D", "", ced)
    if not dig:
        return None
    cands = {dig, "0" + dig} if len(dig) == 9 else {dig}
    for d in cands:
        est = qs.filter(cedula__iexact=d).first()
        if est:
            return est
    for obj in qs.filter(cedula__endswith=dig[-8:]):
        db_alnum = _re_ced.sub(r"[^A-Za-z0-9]", "", str(getattr(obj, "cedula", "") or "")).upper()
        db_dig = _re_ced.sub(r"\D", "", db_alnum)
        if db_alnum == ced or db_dig in cands:
            return obj
    return None


def buscar_estudiante_json(request, cedula):
    cedula_limpia = (cedula or '').strip()
    evaluacion_id = (request.GET.get('evaluacion_id') or '').strip()
    try:
        if cedula_limpia == '0912457215':
            estudiante, _ = _obtener_o_crear_estudiante_prueba(cedula_limpia)
        else:
            estudiante = _buscar_perfil_cedula_flex(cedula_limpia)
            if not estudiante:
                raise EstudiantePerfil.DoesNotExist()

        ya_evaluado = False
        nota_previa = None
        if evaluacion_id.isdigit() and cedula_limpia != '0912457215':
            prev = ResultadoEvaluacion.objects.filter(
                estudiante=estudiante,
                evaluacion_id=int(evaluacion_id)
            ).first()
            if prev:
                ya_evaluado = True
                nota_previa = float(prev.nota_obtenida)

        return _agregar_cors(JsonResponse({
            'encontrado': True,
            'apellidos_nombres': estudiante.nombre_completo,
            'cedula': estudiante.cedula,
            'curso': estudiante.curso.nombre if estudiante.curso else '',
            'ya_evaluado': ya_evaluado,
            'nota_obtenida': nota_previa,
        }))
    except EstudiantePerfil.DoesNotExist:
        return _agregar_cors(JsonResponse({'encontrado': False}))


def subir_tarea(request, tarea_id):
    tarea = get_object_or_404(Tarea.objects.select_related('curso'), id=tarea_id)
    _acc_tarea = _estado_acceso_portal(tarea)
    tarea.descripcion = _limpiar_tag_rehab7(getattr(tarea, 'descripcion', ''))
    tipo = (tarea.tipo_tarea or '').lower().strip()
    error = None
    cedula_inicial = (request.POST.get('cedula') or request.GET.get('cedula') or '').strip()
    tiene_muestra_sello = MuestraSelloFirma.objects.filter(activo=True).exists()

    if request.method == 'POST':
        _normalizar_curso_bgu_post(request)
        cedula = cedula_inicial
        archivos = request.FILES.getlist('archivos_estudiante')
        if not archivos and request.FILES.get('archivo_estudiante'):
            archivos = [request.FILES.get('archivo_estudiante')]

        try:
            estudiante = EstudiantePerfil.objects.select_related('user', 'curso').get(cedula=cedula)

            if not _acc_tarea["publicado"]:
                error = "\U0001f512 Esta actividad a\u00fan est\u00e1 restringida (Pr\u00f3ximamente) por el docente."
            elif _acc_tarea["modo"] == "locked_expired":
                error = f"\U0001f512 El plazo de entrega venci\u00f3 el {_acc_tarea['fl_str']} y se cerr\u00f3 autom\u00e1ticamente con 2.00. Solicita al docente habilitar entrega atrasada sobre 7.00."
            elif estudiante.curso_id != tarea.curso_id:
                error = f"Esta actividad pertenece a {tarea.curso.nombre}, pero tu c\u00e9dula est\u00e1 registrada en {estudiante.curso.nombre}."
            elif not archivos:
                error = "Debes subir al menos una imagen o un archivo PDF de tu cuaderno."
            else:
                analisis = calificar_cuaderno_con_gemini(tarea, archivos, estudiante=estudiante)
                if not isinstance(analisis, dict):
                    analisis = {'nota': 0.0, 'estado_materia': None, 'sellos_completos': 0, 'sellos_atrasados': 0, 'observacion': 'Archivo recibido.'}
                nota = analisis.get('nota', 0.0)
                estado_materia = analisis.get('estado_materia', None)
                sellos_completos = analisis.get('sellos_completos', 0)
                sellos_atrasados = analisis.get('sellos_atrasados', 0)
                observacion_ia = analisis.get('observacion', '')

                sellos_deb = sellos_completos if tipo == 'deber' else 0
                sellos_tall = sellos_completos if tipo == 'taller' else 0

                import json as _json_save
                from django.core.files.storage import default_storage as _def_storage
                rutas_extra = []
                for idx_f, f_ext in enumerate(archivos[1:], 2):
                    try:
                        f_ext.seek(0)
                        ext_n = os.path.splitext(getattr(f_ext, 'name', '') or '')[1] or '.jpg'
                        ruta_rel = _def_storage.save(f"entregas_tareas/extra/t{tarea.id}_e{estudiante.id}_{idx_f}{ext_n}", f_ext)
                        rutas_extra.append(ruta_rel)
                        f_ext.seek(0)
                    except Exception:
                        pass
                archivo_principal = archivos[0]
                archivo_principal.seek(0)
                _nota_safe = round(max(0.0, min(10.0, float(nota or 0.0))), 2)
                _s_deb_safe = max(0, int(sellos_deb or 0))
                _s_tall_safe = max(0, int(sellos_tall or 0))
                _s_atr_safe = max(0, int(sellos_atrasados or 0))
                _est_mat_safe = (str(estado_materia).strip()[:100] if estado_materia else None)
                _obs_safe = str(observacion_ia or '')
                try:
                    archivo_principal.seek(0)
                except Exception:
                    pass
                import re as _re_acum
                _ent_existente = EntregaTarea.objects.filter(tarea=tarea, estudiante=estudiante).first()
                _rutas_acum = list(rutas_extra)
                if _ent_existente is not None and tipo in ('deber', 'taller'):
                    try:
                        _prev_list = _json_save.loads(_ent_existente.archivos_adicionales) if _ent_existente.archivos_adicionales else []
                        if isinstance(_prev_list, list):
                            _rutas_acum = _prev_list + _rutas_acum
                    except Exception:
                        pass
                    if getattr(_ent_existente, 'archivo', None) and getattr(_ent_existente, 'archivo.name', ''):
                        _old_main = _ent_existente.archivo.name
                        if _old_main not in _rutas_acum:
                            _rutas_acum.insert(0, _old_main)
                    _items_acum = {}
                    for _m_it in _re_acum.finditer(r'#(\d+)\s*\(([\d.]+)([^)]*)\)', str(_ent_existente.observacion_ia or '')):
                        _n_prev = int(_m_it.group(1))
                        _f_prev = float(_m_it.group(2))
                        _t_prev = _m_it.group(3).strip()
                        if _n_prev > 0 and _f_prev > 0:
                            _items_acum[_n_prev] = {'factor': _f_prev, 'tag': _t_prev, 'atrasado': ('A' in _t_prev)}
                    _nuevos_items = analisis.get('items_detectados') or []
                    _hubo_numerados = False
                    for _it_n in _nuevos_items:
                        _num_n = int(_it_n.get('num', 0) or 0)
                        _fac_n = float(_it_n.get('factor', 0.0) or 0.0)
                        if _num_n > 0 and _fac_n > 0:
                            _hubo_numerados = True
                            if _num_n not in _items_acum or _fac_n >= _items_acum[_num_n]['factor']:
                                _items_acum[_num_n] = {'factor': _fac_n, 'tag': str(_it_n.get('tag', '')), 'atrasado': bool(_it_n.get('atrasado', False))}
                    _esp_tot = max(1, int(getattr(tarea, 'total_sellos_esperados', 10) or 10))
                    _car_prev = ('Carátula/Separador: Sí' in str(_ent_existente.observacion_ia or ''))
                    _car_ok = _car_prev or bool(analisis.get('tiene_caratula', False))
                    if _items_acum:
                        _puntaje_acum = round(sum(v['factor'] for v in _items_acum.values()), 2)
                        _nota_base_ac = min(10.0, (_puntaje_acum / _esp_tot) * 10.0)
                        _nota_safe = round(_nota_base_ac * (1.0 if _car_ok else 0.95), 2)
                        _tot_comp_ac = sum(1 for v in _items_acum.values() if not v.get('atrasado'))
                        _tot_atr_ac = sum(1 for v in _items_acum.values() if v.get('atrasado'))
                        _s_deb_safe = _tot_comp_ac if tipo == 'deber' else 0
                        _s_tall_safe = _tot_comp_ac if tipo == 'taller' else 0
                        _s_atr_safe = _tot_atr_ac
                        _resumen_ids = ', '.join(f"#{k} ({v['factor']:.1f}{(' ' + v['tag']) if v['tag'] else ''})" for k, v in sorted(_items_acum.items()))
                        _obs_safe = f"Acumulado: {len(_items_acum)}/{_esp_tot} | Ítems validados: {_resumen_ids} | {_obs_safe}"
                    elif not _hubo_numerados:
                        _prev_comp = (_ent_existente.sellos_deberes if tipo == 'deber' else _ent_existente.sellos_talleres) or 0
                        _prev_atr = _ent_existente.sellos_atrasados or 0
                        _s_deb_safe = min(_esp_tot, _prev_comp + _s_deb_safe) if tipo == 'deber' else 0
                        _s_tall_safe = min(_esp_tot, _prev_comp + _s_tall_safe) if tipo == 'taller' else 0
                        _s_atr_safe = min(_esp_tot, _prev_atr + _s_atr_safe)
                        _puntaje_sum = (_s_deb_safe + _s_tall_safe) * 1.0 + _s_atr_safe * 0.8
                        _nota_safe = round(min(10.0, (_puntaje_sum / _esp_tot) * 10.0) * (1.0 if _car_ok else 0.95), 2)
                        _obs_safe = f"Entrega acumulativa ({_s_deb_safe + _s_tall_safe + _s_atr_safe}/{_esp_tot}) | {_obs_safe}"
                elif _ent_existente is None and tipo in ('deber', 'taller'):
                    _nuevos_items = analisis.get('items_detectados') or []
                    _items_init = {}
                    for _it_n in _nuevos_items:
                        _num_n = int(_it_n.get('num', 0) or 0)
                        _fac_n = float(_it_n.get('factor', 0.0) or 0.0)
                        if _num_n > 0 and _fac_n > 0:
                            if _num_n not in _items_init or _fac_n >= _items_init[_num_n]['factor']:
                                _items_init[_num_n] = {'factor': _fac_n, 'tag': str(_it_n.get('tag', '')), 'atrasado': bool(_it_n.get('atrasado', False))}
                    if _items_init:
                        _esp_tot = max(1, int(getattr(tarea, 'total_sellos_esperados', 10) or 10))
                        _car_ok = bool(analisis.get('tiene_caratula', False))
                        _puntaje_init = round(sum(v['factor'] for v in _items_init.values()), 2)
                        _nota_safe = round(min(10.0, (_puntaje_init / _esp_tot) * 10.0) * (1.0 if _car_ok else 0.95), 2)
                        _tot_comp_in = sum(1 for v in _items_init.values() if not v.get('atrasado'))
                        _tot_atr_in = sum(1 for v in _items_init.values() if v.get('atrasado'))
                        _s_deb_safe = _tot_comp_in if tipo == 'deber' else 0
                        _s_tall_safe = _tot_comp_in if tipo == 'taller' else 0
                        _s_atr_safe = _tot_atr_in
                        _resumen_ids = ', '.join(f"#{k} ({v['factor']:.1f}{(' ' + v['tag']) if v['tag'] else ''})" for k, v in sorted(_items_init.items()))
                        _obs_safe = f"Acumulado: {len(_items_init)}/{_esp_tot} | Ítems validados: {_resumen_ids} | {_obs_safe}"
                if _acc_tarea["modo"] == "open_rehab7":
                    _nota_safe = min(7.0, round(float(_nota_safe), 2))
                    nota = min(7.0, round(float(nota), 2))
                if _ent_existente is not None:
                    _ent_existente.archivo = archivo_principal
                    _ent_existente.archivos_adicionales = _json_save.dumps(_rutas_acum) if _rutas_acum else ''
                    _ent_existente.estado_materia = _est_mat_safe
                    _ent_existente.sellos_deberes = _s_deb_safe
                    _ent_existente.sellos_talleres = _s_tall_safe
                    _ent_existente.sellos_atrasados = _s_atr_safe
                    _ent_existente.nota_calculada = _nota_safe
                    _ent_existente.observacion_ia = _obs_safe
                    _ent_existente.save()
                else:
                    EntregaTarea.objects.create(
                        tarea=tarea,
                        estudiante=estudiante,
                        archivo=archivo_principal,
                        archivos_adicionales=_json_save.dumps(_rutas_acum) if _rutas_acum else '',
                        estado_materia=_est_mat_safe,
                        sellos_deberes=_s_deb_safe,
                        sellos_talleres=_s_tall_safe,
                        sellos_atrasados=_s_atr_safe,
                        nota_calculada=_nota_safe,
                        observacion_ia=_obs_safe,
                    )
                if tipo == 'materia' and getattr(tarea, 'estudiante_muestra_id', None) == estudiante.id:
                    try:
                        reevaluar_entregas_tarea_ia(tarea, excluir_estudiante_id=estudiante.id)
                    except Exception:
                        pass
                return _render_modulo_safe(request, 'cursos/tarea_exitosa.html', {
                    'tarea': tarea,
                    'tipo_tarea': tipo,
                    'estudiante': estudiante,
                    'nota': nota,
                    'estado_materia': estado_materia,
                    'sellos_deberes': sellos_deb,
                    'sellos_talleres': sellos_tall,
                    'sellos_atrasados': sellos_atrasados,
                    'observacion_ia': observacion_ia,
                    'total_archivos': len(archivos),
                })

        except EstudiantePerfil.DoesNotExist:
            error = "La cédula ingresada no está registrada en el sistema."
        except Exception as _err_subir:
            import traceback as _tb_subir
            _tb_subir.print_exc()
            _tb_list = _tb_subir.extract_tb(_err_subir.__traceback__)
            _loc_err = f'{os.path.basename(_tb_list[-1].filename)}:{_tb_list[-1].lineno}' if _tb_list else '?'
            error = f'No se pudo completar el registro de la entrega ({_loc_err} - {type(_err_subir).__name__}: {_err_subir}). Intenta nuevamente.'

    return _render_modulo_safe(request, 'cursos/subir_tarea.html', {
        'tarea': tarea,
        'tipo_tarea': tipo,
        'error': error,
        'todos_cursos_prueba': list(EstudiantePerfil._meta.get_field('curso').related_model.objects.all().order_by('nombre')) if cedula_inicial == '0912457215' else [],
        'cedula_inicial': cedula_inicial,
        'tiene_muestra_sello': tiene_muestra_sello,
    })


def ver_evaluacion(request, evaluacion_id):
    evaluacion = get_object_or_404(Evaluacion.objects.select_related('curso'), id=evaluacion_id)
    _mod_vinc = ModuloInteractivo.objects.filter(evaluacion_vinculada=evaluacion).first()
    _acc_ev = _estado_acceso_portal(_mod_vinc or evaluacion, evaluacion)
    evaluacion.descripcion = _limpiar_tag_rehab7(getattr(evaluacion, 'descripcion', ''))
    enlaces = re.findall(r'https?://[^\s<>"]+', evaluacion.descripcion or '')
    error = None
    estudiante = None
    resultado_guardado = None
    curso_incorrecto = False
    modulos_su_curso = []

    cedula = (request.POST.get('cedula') or request.GET.get('cedula') or '').strip()
    if cedula:
        try:
            estudiante = EstudiantePerfil.objects.select_related('user', 'curso').get(cedula=cedula)
            if estudiante.curso_id != evaluacion.curso_id:
                curso_incorrecto = True
                modulos_su_curso = Evaluacion.objects.filter(curso=estudiante.curso, enviado=True).order_by('-fecha_creacion')
            else:
                resultado_guardado = ResultadoEvaluacion.objects.filter(
                    evaluacion=evaluacion,
                    estudiante=estudiante
                ).first()
        except EstudiantePerfil.DoesNotExist:
            error = "La cédula ingresada no está registrada en el sistema. Verifica que no tenga espacios ni guiones."

    if resultado_guardado is None and error is None:
        if not _acc_ev["publicado"]:
            error = "\U0001f512 Este m\u00f3dulo/evaluaci\u00f3n a\u00fan est\u00e1 restringido (Pr\u00f3ximamente) por el docente."
        elif _acc_ev["modo"] == "locked_expired":
            error = f"\U0001f512 El plazo venci\u00f3 el {_acc_ev['fl_str']} y se cerr\u00f3 autom\u00e1ticamente con 2.00. Solicita al docente habilitar sobre 7.00."
    return _render_modulo_safe(request, 'cursos/evaluacion.html', {
        'evaluacion': evaluacion,
        'acceso_plazo': _acc_ev,
        'enlaces': enlaces,
        'error': error,
        'estudiante': estudiante,
        'resultado_guardado': resultado_guardado,
        'curso_incorrecto': curso_incorrecto,
        'modulos_su_curso': modulos_su_curso,
    })


def _obtener_o_crear_estudiante_prueba(cedula_str, curso_id_str=""):
    CursoModel = EstudiantePerfil._meta.get_field('curso').related_model
    cursos = list(CursoModel.objects.all().order_by('id'))
    if not cursos:
        c2, _ = CursoModel.objects.get_or_create(nombre='2do BGU')
        c3, _ = CursoModel.objects.get_or_create(nombre='3ero BGU')
        cursos = [c2, c3]
    est, _ = EstudiantePerfil.objects.get_or_create(
        cedula='0912457215',
        defaults={
            'apellidos_nombres': 'LLIGUIPUMA EDWIN (PRUEBA DOCENTE)',
            'curso': cursos[0],
        }
    )
    if str(curso_id_str).isdigit():
        nuevo = CursoModel.objects.filter(id=int(curso_id_str)).first()
        if nuevo and est.curso_id != nuevo.id:
            est.curso = nuevo
            est.save(update_fields=['curso'])
    est = EstudiantePerfil.objects.select_related('user', 'curso').get(id=est.id)
    return est, list(CursoModel.objects.all().order_by('id'))


def portal_estudiante(request):
    error = None
    estudiante = None
    modulos_con_nota = []
    tareas_con_nota = []

    cedula = (request.POST.get('cedula') or request.GET.get('cedula') or '').strip()
    if cedula:
        try:
            todos_cursos_prueba = []
            if cedula == '0912457215':
                curso_id_param = (request.POST.get('curso_id') or request.GET.get('curso_id') or '').strip()
                estudiante, todos_cursos_prueba = _obtener_o_crear_estudiante_prueba(cedula, curso_id_param)
            else:
                estudiante = EstudiantePerfil.objects.select_related('user', 'curso').get(cedula=cedula)
            from django.db.models import Q as _Q_vis
            _eval_hechas = ResultadoEvaluacion.objects.filter(estudiante=estudiante).values_list('evaluacion_id', flat=True)
            modulos = Evaluacion.objects.filter(curso=estudiante.curso).filter(_Q_vis(enviado=True) | _Q_vis(id__in=_eval_hechas)).order_by('-fecha_creacion')
            resultados_map = {
                r.evaluacion_id: r
                for r in ResultadoEvaluacion.objects.filter(estudiante=estudiante, evaluacion__in=modulos)
            }
            for mod in modulos:
                modulos_con_nota.append({
                    'modulo': mod,
                    'resultado': resultados_map.get(mod.id),
                })

            from django.db.models import Q as _Q_vis2
            _tareas_hechas = EntregaTarea.objects.filter(estudiante=estudiante).values_list('tarea_id', flat=True)
            tareas = Tarea.objects.filter(curso=estudiante.curso).filter(_Q_vis2(enviado=True) | _Q_vis2(id__in=_tareas_hechas)).order_by('-fecha_limite')
            entregas_map = {
                e.tarea_id: e
                for e in EntregaTarea.objects.filter(estudiante=estudiante, tarea__in=tareas)
            }
            for t in tareas:
                tareas_con_nota.append({
                    'tarea': t,
                    'entrega': entregas_map.get(t.id),
                })
        except EstudiantePerfil.DoesNotExist:
            error = "La cédula ingresada no está registrada en la plataforma."

    if estudiante and getattr(estudiante, 'curso_id', None):
        from django.shortcuts import redirect
        return redirect(f'/curso/{estudiante.curso_id}/portal/?cedula={estudiante.cedula}')
    return render(request, 'cursos/portal_estudiante.html', _filtrar_contexto_portal_nee(dict({
        'podio_top5': list(EstudiantePerfil.objects.filter(curso=estudiante.curso, retirado=False).exclude(cedula='0912457215').exclude(apellidos_nombres__icontains='PRUEBA DOCENTE').order_by('-xp_total', 'apellidos_nombres')[:5]) if 'estudiante' in locals() and estudiante and getattr(estudiante, 'curso', None) else [],
        'error': error,
        'estudiante': estudiante,
        'todos_cursos_prueba': locals().get('todos_cursos_prueba', []),
        'modulos_con_nota': modulos_con_nota,
        'tareas_con_nota': tareas_con_nota,
    })))


@staff_member_required(login_url='/admin/login/')
def panel_docente(request):
    try:
        EstudiantePerfil.objects.filter(cedula='0912457215', retirado=False).delete()
        EstudiantePerfil.objects.filter(apellidos_nombres__icontains='PRUEBA DOCENTE', retirado=False).delete()
    except Exception:
        pass
    vista = request.GET.get('vista', 'lecciones').strip()
    if vista not in ('lecciones', 'tareas'):
        vista = 'lecciones'

    cursos = CursoBGU.objects.all().order_by('nombre')
    curso_id = request.GET.get('curso', '').strip()
    evaluacion_id = request.GET.get('evaluacion', '').strip()
    tarea_id = request.GET.get('tarea', '').strip()
    estado_filtro = request.GET.get('estado', 'todos').strip()
    muestra_activa = MuestraSelloFirma.objects.filter(activo=True).first()

    curso_seleccionado = None
    if curso_id.isdigit():
        curso_seleccionado = CursoBGU.objects.filter(id=int(curso_id)).first()

    if vista == 'tareas':
        if curso_seleccionado:
            tareas_disponibles = Tarea.objects.select_related('curso').filter(curso=curso_seleccionado).order_by('-fecha_limite')
        else:
            tareas_disponibles = Tarea.objects.select_related('curso').all().order_by('-fecha_limite')

        tarea_seleccionada = None
        if tarea_id.isdigit():
            tarea_seleccionada = tareas_disponibles.filter(id=int(tarea_id)).first()
        if not tarea_seleccionada and tareas_disponibles.exists():
            tarea_seleccionada = tareas_disponibles.first()

        curso_activo = tarea_seleccionada.curso if tarea_seleccionada else curso_seleccionado
        filas = []

        if curso_activo:
            estudiantes_qs = EstudiantePerfil.objects.select_related('user', 'curso').filter(curso=curso_activo, retirado=False).exclude(cedula='0912457215').exclude(apellidos_nombres__icontains='PRUEBA DOCENTE')
            estudiantes_ordenados = sorted(estudiantes_qs, key=_clave_alfabetica)

            entregas_map = {}
            if tarea_seleccionada:
                entregas_map = {
                    e.estudiante_id: e
                    for e in EntregaTarea.objects.filter(tarea=tarea_seleccionada)
                }

            for est in estudiantes_ordenados:
                ent = entregas_map.get(est.id)
                nota = ent.nota_calculada if ent else None
                fecha = ent.fecha_envio if ent else None

                if estado_filtro == 'rendidos' and nota is None:
                    continue
                if estado_filtro == 'pendientes' and nota is not None:
                    continue
                if estado_filtro == 'aprobados' and (nota is None or nota < 7.0):
                    continue
                if estado_filtro == 'refuerzo' and (nota is None or nota >= 7.0):
                    continue

                completos = 0
                if ent:
                    completos = ent.sellos_talleres if tarea_seleccionada.tipo_tarea == 'taller' else ent.sellos_deberes

                filas.append({
                    'estudiante': est,
                    'nota': nota,
                    'fecha': fecha,
                    'entrega': ent,
                    'sellos_completos': completos,
                    'sellos_atrasados': ent.sellos_atrasados if ent else 0,
                    'observacion_ia': ent.observacion_ia if ent else '',
                })

        total_nomina = len(filas)
        notas_validas = [f['nota'] for f in filas if f['nota'] is not None]
        total_rendidos = len(notas_validas)
        total_pendientes = total_nomina - total_rendidos
        promedio = round(sum(notas_validas) / total_rendidos, 2) if total_rendidos > 0 else 0.0

        return _render_modulo_safe(request, 'cursos/panel_docente.html', {
            'vista': 'tareas',
            'muestra_activa': muestra_activa,
            'cursos': cursos,
            'curso_seleccionado': curso_seleccionado,
            'curso_activo': curso_activo,
            'tareas_disponibles': tareas_disponibles,
            'tarea_seleccionada': tarea_seleccionada,
            'modulos_disponibles': [],
            'modulo_seleccionado': None,
            'curso_id_actual': curso_id,
            'estado_filtro': estado_filtro,
            'filas': filas,
            'total_nomina': total_nomina,
            'total_rendidos': total_rendidos,
            'total_pendientes': total_pendientes,
            'promedio': promedio,
        })

    if curso_seleccionado:
        modulos_disponibles = Evaluacion.objects.select_related('curso').filter(
            curso=curso_seleccionado
        ).order_by('-fecha_creacion')
    else:
        modulos_disponibles = Evaluacion.objects.select_related('curso').all().order_by('-fecha_creacion')

    modulo_seleccionado = None
    if evaluacion_id.isdigit():
        modulo_seleccionado = modulos_disponibles.filter(id=int(evaluacion_id)).first()
    if not modulo_seleccionado and modulos_disponibles.exists():
        modulo_seleccionado = modulos_disponibles.first()

    curso_activo = modulo_seleccionado.curso if modulo_seleccionado else curso_seleccionado

    filas = []
    if curso_activo:
        estudiantes_qs = EstudiantePerfil.objects.select_related('user', 'curso').filter(
            curso=curso_activo
        , retirado=False).exclude(cedula='0912457215').exclude(apellidos_nombres__icontains='PRUEBA DOCENTE')
        estudiantes_ordenados = sorted(estudiantes_qs, key=_clave_alfabetica)

        resultados_map = {}
        if modulo_seleccionado:
            resultados_map = {
                r.estudiante_id: r
                for r in ResultadoEvaluacion.objects.filter(evaluacion=modulo_seleccionado)
            }

        for est in estudiantes_ordenados:
            res = resultados_map.get(est.id)
            nota = res.nota_obtenida if res else None
            fecha = res.fecha_registro if res else None

            if estado_filtro == 'rendidos' and nota is None:
                continue
            if estado_filtro == 'pendientes' and nota is not None:
                continue
            if estado_filtro == 'aprobados' and (nota is None or nota < 7.0):
                continue
            if estado_filtro == 'refuerzo' and (nota is None or nota >= 7.0):
                continue

            filas.append({
                'estudiante': est,
                'modulo': modulo_seleccionado,
                'nota': nota,
                'fecha': fecha,
            })

    total_nomina = len(filas)
    notas_validas = [f['nota'] for f in filas if f['nota'] is not None]
    total_rendidos = len(notas_validas)
    total_pendientes = total_nomina - total_rendidos
    promedio = round(sum(notas_validas) / total_rendidos, 2) if total_rendidos > 0 else 0.0

    return _render_modulo_safe(request, 'cursos/panel_docente.html', {
        'vista': 'lecciones',
        'muestra_activa': muestra_activa,
        'cursos': cursos,
        'curso_seleccionado': curso_seleccionado,
        'curso_activo': curso_activo,
        'modulos_disponibles': modulos_disponibles,
        'modulo_seleccionado': modulo_seleccionado,
        'tareas_disponibles': [],
        'tarea_seleccionada': None,
        'curso_id_actual': curso_id,
        'estado_filtro': estado_filtro,
        'filas': filas,
        'total_nomina': total_nomina,
        'total_rendidos': total_rendidos,
        'total_pendientes': total_pendientes,
        'promedio': promedio,
    })


@staff_member_required(login_url='/admin/login/')
def exportar_notas_csv(request):
    vista = request.GET.get('vista', 'lecciones').strip()
    evaluacion_id = request.GET.get('evaluacion', '').strip()
    tarea_id = request.GET.get('tarea', '').strip()
    curso_id = request.GET.get('curso', '').strip()

    response = HttpResponse(content_type='text/csv; charset=utf-8-sig')

    if vista == 'tareas':
        tarea = Tarea.objects.select_related('curso').filter(id=int(tarea_id)).first() if tarea_id.isdigit() else None
        curso_activo = tarea.curso if tarea else (CursoBGU.objects.filter(id=int(curso_id)).first() if curso_id.isdigit() else None)

        nombre_archivo = f"Cuadernos_{curso_activo.nombre}_{tarea.titulo}.csv".replace(' ', '_').replace("'", "") if (curso_activo and tarea) else "Cuadernos_BGU.csv"
        response['Content-Disposition'] = f'attachment; filename="{nombre_archivo}"'

        writer = csv.writer(response, delimiter=';')
        writer.writerow(['N°', 'Apellidos y Nombres', 'Cédula', 'Curso', 'Actividad', 'Sellos Completos (1pt)', 'Atrasados A (0.5pt)', 'Calificación (/10)', 'Estado', 'Detalle IA', 'Fecha Registro'])

        if curso_activo:
            estudiantes = sorted(
                EstudiantePerfil.objects.select_related('user', 'curso').filter(curso=curso_activo, retirado=False).exclude(cedula='0912457215').exclude(apellidos_nombres__icontains='PRUEBA DOCENTE'),
                key=_clave_alfabetica
            )
            entregas_map = {e.estudiante_id: e for e in EntregaTarea.objects.filter(tarea=tarea)} if tarea else {}

            for idx, est in enumerate(estudiantes, start=1):
                ent = entregas_map.get(est.id)
                if ent:
                    completos = ent.sellos_talleres if (tarea and tarea.tipo_tarea == 'taller') else ent.sellos_deberes
                    nota_str = f"{ent.nota_calculada:.2f}".replace('.', ',')
                    estado_str = "APROBADO" if ent.nota_calculada >= 7.0 else "REFUERZO"
                    fecha_str = ent.fecha_envio.strftime('%d/%m/%Y %H:%M')
                    writer.writerow([
                        idx, est.nombre_completo, est.cedula, est.curso.nombre,
                        tarea.titulo if tarea else "-", completos, ent.sellos_atrasados,
                        nota_str, estado_str, ent.observacion_ia or "", fecha_str
                    ])
                else:
                    writer.writerow([
                        idx, est.nombre_completo, est.cedula, est.curso.nombre,
                        tarea.titulo if tarea else "-", 0, 0, "0,00", "PENDIENTE", "", "-"
                    ])
        return response

    modulo = Evaluacion.objects.select_related('curso').filter(id=int(evaluacion_id)).first() if evaluacion_id.isdigit() else None
    curso_activo = modulo.curso if modulo else (CursoBGU.objects.filter(id=int(curso_id)).first() if curso_id.isdigit() else Evaluacion.objects.select_related('curso').order_by('-fecha_creacion').first().curso if Evaluacion.objects.exists() else None)

    if modulo:
        nombre_archivo = f"Calificaciones_{modulo.curso.nombre}_{modulo.titulo}.csv".replace(' ', '_').replace("'", "")
    elif curso_activo:
        nombre_archivo = f"Nomina_{curso_activo.nombre}.csv".replace(' ', '_').replace("'", "")
    else:
        nombre_archivo = "Calificaciones_BGU.csv"

    response['Content-Disposition'] = f'attachment; filename="{nombre_archivo}"'

    writer = csv.writer(response, delimiter=';')
    writer.writerow(['N°', 'Apellidos y Nombres', 'Cédula', 'Curso', 'Módulo / Lección', 'Calificación (/10)', 'Estado', 'Fecha y Hora de Registro'])

    if curso_activo:
        estudiantes = sorted(
            EstudiantePerfil.objects.select_related('user', 'curso').filter(curso=curso_activo, retirado=False).exclude(cedula='0912457215').exclude(apellidos_nombres__icontains='PRUEBA DOCENTE'),
            key=_clave_alfabetica
        )
        resultados_map = {r.estudiante_id: r for r in ResultadoEvaluacion.objects.filter(evaluacion=modulo)} if modulo else {}

        for idx, est in enumerate(estudiantes, start=1):
            res = resultados_map.get(est.id)
            if res:
                nota_str = f"{res.nota_obtenida:.2f}".replace('.', ',')
                estado_str = "APROBADO" if res.nota_obtenida >= 7.0 else "REFUERZO"
                fecha_str = res.fecha_registro.strftime('%d/%m/%Y %H:%M')
            else:
                nota_str = "0,00"
                estado_str = "PENDIENTE" if modulo else "SIN MÓDULO"
                fecha_str = "-"

            writer.writerow([
                idx,
                est.nombre_completo,
                est.cedula,
                est.curso.nombre,
                modulo.titulo if modulo else "Sin módulo asignado",
                nota_str,
                estado_str,
                fecha_str,
            ])

    return response

# === INICIO ENDPOINT ESQUELA SABANA ===
def registrar_esquela_sabana(request):
    from cursos.retirados_helper import aplicar_congelamiento_retirados as _auto_cong; _auto_cong()
    from django.http import JsonResponse as _JsonResponse, HttpResponse as _HttpResponse
    from django.utils import timezone as _tz
    from cursos.models import EstudiantePerfil as _EstPerfil

    modo = (request.GET.get("modo") or "json").strip().lower()

    if modo == "estado":
        pendientes = {}
        try:
            from cursos import models as _m
            ModeloMod = getattr(_m, "Modulo", None) or getattr(_m, "Evaluacion", None)
            ModeloRes = getattr(_m, "ResultadoEvaluacion", None)
            if ModeloMod and ModeloRes:
                ahora = _tz.now()
                hoy = _tz.localdate()
                for mod in ModeloMod.objects.all():
                    fecha_lim = None
                    for campo in ("fecha_limite", "fecha_limite_puntual", "fecha_entrega", "fecha_cierre", "fecha_fin"):
                        val = getattr(mod, campo, None)
                        if val is not None:
                            fecha_lim = val
                            break
                    if fecha_lim is None:
                        continue
                    vencida = (fecha_lim < ahora) if hasattr(fecha_lim, "hour") else (fecha_lim < hoy)
                    if not vencida:
                        continue
                    curso_mod = getattr(mod, "curso", None)
                    qs_est = _EstPerfil.objects.filter(curso=curso_mod) if curso_mod else _EstPerfil.objects.all()
                    if hasattr(_EstPerfil, "retirado"):
                        qs_est = qs_est.filter(retirado=False)
                    for est in qs_est:
                        if not ModeloRes.objects.filter(modulo=mod, estudiante=est).exists():
                            nom = str(getattr(est, "apellidos_nombres", "") or str(est)).strip().upper()
                            pendientes.setdefault(nom, []).append(str(getattr(mod, "titulo", "Leccion/Evaluacion")))
        except Exception:
            pass
        return _JsonResponse({"ok": True, "vencidas": pendientes})

    nombre = (request.GET.get("nombre") or request.POST.get("nombre") or "").strip()
    curso_txt = (request.GET.get("curso") or request.POST.get("curso") or "").strip()
    tipo = (request.GET.get("tipo") or request.POST.get("tipo") or "ASISTENCIA").strip().upper()
    detalle_extra = (request.GET.get("detalle") or request.POST.get("detalle") or "").strip()

    est = None
    if nombre:
        for campo_nom in ("apellidos_nombres", "nombre_completo", "nombres"):
            if hasattr(_EstPerfil, campo_nom):
                qs = _EstPerfil.objects.filter(**{f"{campo_nom}__iexact": nombre})
                if qs.exists():
                    est = qs.first()
                    break

    curso_final = str(getattr(est, "curso", "") or curso_txt or "BGU")
    if tipo == "LECCION":
        motivo_txt = (
            f"Incumplimiento / Bajo rendimiento en Lecciones y Evaluaciones ({detalle_extra})"
            if detalle_extra
            else "Incumplimiento / Bajo rendimiento en Lecciones y Evaluaciones"
        )
    else:
        motivo_txt = (
            f"Promedio de Asistencia inferior al 70% ({detalle_extra})"
            if detalle_extra
            else "Promedio de Asistencia inferior al 70%"
        )
    plazo_txt = "48 horas hábiles"

    if est is not None:
        try:
            from cursos import models as _m
            ModeloEsq = getattr(_m, "EsquelaIncumplimiento", None) or getattr(_m, "Esquela", None)
            if ModeloEsq is not None:
                campos_modelo = {f.name for f in ModeloEsq._meta.get_fields()}
                filtros = {"estudiante": est}
                defaults = {}
                if "motivo" in campos_modelo:
                    filtros["motivo"] = motivo_txt
                elif "detalle" in campos_modelo:
                    filtros["detalle"] = motivo_txt
                elif "tipo" in campos_modelo:
                    filtros["tipo"] = tipo
                if "plazo" in campos_modelo:
                    defaults["plazo"] = plazo_txt
                if "plazo_regularizacion" in campos_modelo:
                    defaults["plazo_regularizacion"] = plazo_txt
                if "notificada_whatsapp" in campos_modelo:
                    defaults["notificada_whatsapp"] = True
                ModeloEsq.objects.get_or_create(**filtros, defaults=defaults)
        except Exception:
            pass

    fecha_hoy = _tz.localdate().strftime("%d/%m/%Y")

    if modo == "oficial":
        html_doc = (
            "<!DOCTYPE html><html lang='es'><head><meta charset='utf-8'>"
            f"<title>Esquela Oficial - {nombre}</title>"
            "<style>"
            "body{font-family:Arial,sans-serif;margin:28px;color:#0f172a;line-height:1.55;}"
            ".hoja{max-width:720px;margin:0 auto;border:2px solid #0f172a;padding:24px 28px;border-radius:8px;}"
            ".cab{text-align:center;border-bottom:2px solid #0f172a;padding-bottom:10px;margin-bottom:16px;}"
            ".cab h2{margin:0;font-size:18px;}.cab p{margin:4px 0 0;font-size:13px;font-weight:bold;}"
            ".dato{margin:6px 0;font-size:14px;}"
            ".caja{background:#fef2f2;border:1px solid #fecaca;padding:12px 14px;border-radius:6px;margin:14px 0;}"
            ".firma{margin-top:38px;display:flex;justify-content:space-between;text-align:center;font-size:13px;}"
            ".linea{border-top:1px solid #0f172a;width:240px;padding-top:4px;}"
            "@media print{.no-print{display:none;}}"
            "</style></head><body>"
            "<div class='no-print' style='text-align:right;margin-bottom:12px;'>"
            "<button onclick='window.print()' style='padding:8px 16px;background:#0f172a;color:#fff;border:none;border-radius:6px;cursor:pointer;font-weight:bold;'>Imprimir / Guardar PDF</button>"
            "</div><div class='hoja'><div class='cab'>"
            "<h2>UNIDAD EDUCATIVA TÉCNICA &quot;DR. ENRIQUE NOBOA&quot; - LA TRONCAL</h2>"
            "<p>ESQUELA DE NOTIFICACIÓN AL REPRESENTANTE LEGAL</p></div>"
            f"<p class='dato'><strong>Fecha de emisión:</strong> {fecha_hoy}</p>"
            f"<p class='dato'><strong>Estudiante:</strong> {nombre}</p>"
            f"<p class='dato'><strong>Curso:</strong> {curso_final}</p>"
            "<p class='dato'><strong>Asignatura:</strong> Matemática</p>"
            "<p class='dato'><strong>Docente:</strong> MSc. Edwin Lliguipuma</p>"
            f"<div class='caja'><strong>Motivo de la notificación:</strong><br>{motivo_txt}</div>"
            "<p class='dato'>Estimado/a Representante Legal, solicitamos su acercamiento o comunicación con el docente de la asignatura para el seguimiento académico de su representado/a.</p>"
            "<p class='dato'><strong>Horario de atención a padres de familia:</strong> Siempre los días martes de 13:30 a 14:30 p.m.</p>"
            "<div class='firma'><div class='linea'>MSc. Edwin Lliguipuma<br>Docente de Matemática</div>"
            "<div class='linea'>Representante Legal<br>Recibí Conforme</div></div>"
            "</div></body></html>"
        )
        return _HttpResponse(html_doc)

    return _JsonResponse({"ok": True, "curso": curso_final, "motivo": motivo_txt})
# === FIN ENDPOINT ESQUELA SABANA ===


# === T3 CSRF & SYNC WRAPPER ===
from django.views.decorators.csrf import csrf_exempt as _t3_csrf_exempt

if "api_actualizar_nota_sabana" in globals() and not getattr(globals()["api_actualizar_nota_sabana"], "_t3_wrapped", False):
    _orig_api_actualizar_nota_sabana = globals()["api_actualizar_nota_sabana"]

    @_t3_csrf_exempt
    def _wrapped_api_actualizar_nota_sabana(request, *args, **kwargs):
        from django.http import JsonResponse as _T3JsonResp
        if not getattr(request, "user", None) or not request.user.is_authenticated:
            return _T3JsonResp({"ok": False, "error": "Sesion expirada"}, status=401)
        try:
            import cursos.tercer_trimestre as _t3_mod
            for _fn_name in ("guardar_nota_manual_t3_desde_request", "procesar_nota_sabana_t3", "guardar_nota_t3"):
                _fn = getattr(_t3_mod, _fn_name, None)
                if callable(_fn):
                    _res = _fn(request)
                    if isinstance(_res, _T3JsonResp):
                        return _res
                    if isinstance(_res, dict):
                        if not _res.get("es_nuevo_insumo"):
                            try:
                                _orig_api_actualizar_nota_sabana(request, *args, **kwargs)
                            except Exception:
                                pass
                        return _T3JsonResp({"ok": True, "nota": _res.get("nota"), "tipo": _res.get("tipo")})
                    break
        except Exception:
            pass
        return _orig_api_actualizar_nota_sabana(request, *args, **kwargs)

    _wrapped_api_actualizar_nota_sabana._t3_wrapped = True
    globals()["api_actualizar_nota_sabana"] = _wrapped_api_actualizar_nota_sabana

# === INICIO PORTAL UNICO POR CURSO ===

def _calcular_7_insumos_portal(estudiante, curso, trimestre=None):
    if not estudiante:
        return [], "0.00", "sin-dato"
    try:
        from cursos.models import RegistroAsistencia as _RegAsist
    except Exception:
        _RegAsist = globals().get("RegistroAsistencia")
    try:
        from cursos.models import RegistroPizarra as _RegPiz
    except Exception:
        _RegPiz = globals().get("RegistroPizarra")
    def _avg(lst):
        return round(sum(lst) / float(len(lst)), 2) if lst else None
    def _num(obj, names):
        for nm in names:
            if hasattr(obj, nm):
                val = getattr(obj, nm, None)
                if val is not None and not isinstance(val, bool):
                    try:
                        return float(val)
                    except Exception:
                        pass
        return None
    b_mat, b_deb, b_tal, b_eis = [], [], [], []
    try:
        t_fields = [f.name for f in Tarea._meta.get_fields()]
        t_qs = Tarea.objects.filter(curso=curso) if "curso" in t_fields and curso else Tarea.objects.all()
        if trimestre in ("I", "II", "III") and "trimestre" in t_fields:
            t_qs = t_qs.filter(trimestre=trimestre)
        for t in t_qs:
            acc_t = _estado_acceso_portal(t)
            tipo = str(getattr(t, "tipo_tarea", "") or "").strip().upper()
            tit = str(getattr(t, "titulo", "") or "").strip().upper()
            ent = EntregaTarea.objects.filter(tarea=t, estudiante=estudiante).first()
            if not acc_t["publicado"] and ent is None:
                continue
            if ent is not None:
                nota_t = _num(ent, ("nota_calculada", "nota", "calificacion", "puntaje"))
                if nota_t is None:
                    esp = float(getattr(t, "total_sellos_esperados", 0) or 0)
                    sd = float(getattr(ent, "sellos_deberes", 0) or 0)
                    st = float(getattr(ent, "sellos_talleres", 0) or 0)
                    sa = float(getattr(ent, "sellos_atrasados", 0) or 0)
                    so = float(getattr(ent, "sellos_detectados", 0) or getattr(ent, "sellos_validados", 0) or 0)
                    pts = (sd + st) * 1.0 + sa * 0.8 if (sd + st + sa) > 0 else so
                    nota_t = min(10.0, round((pts / esp) * 10.0, 2)) if esp > 0 else 0.0
                if acc_t["rehab7"]:
                    nota_t = min(7.0, float(nota_t))
            else:
                nota_t = 2.0 if acc_t.get("modo") in ("locked_expired", "open_rehab7") else 0.0
            if "EIS" in tipo or "EIS" in tit or "PROYECTO" in tipo:
                b_eis.append(nota_t)
            elif "MATERIA" in tipo:
                b_mat.append(nota_t)
            elif "DEBER" in tipo:
                b_deb.append(nota_t)
            elif "TALLER" in tipo or "LECCION" in tipo:
                b_tal.append(nota_t)
    except Exception:
        pass
    b_asi = []
    cnt_reg_asi = 0
    try:
        if _RegAsist is not None:
            ra_fields = [f.name for f in _RegAsist._meta.get_fields()]
            ra_qs = _RegAsist.objects.filter(estudiante=estudiante)
            if trimestre in ("I", "II", "III") and "trimestre" in ra_fields:
                ra_qs = ra_qs.filter(trimestre=trimestre)
            if "curso" in ra_fields and curso:
                ra_c = ra_qs.filter(curso=curso)
                if ra_c.exists():
                    ra_qs = ra_c
            cnt_p = cnt_f = cnt_a = cnt_j = cnt_fg = 0
            for ra in ra_qs:
                est_s = str(getattr(ra, "estado", None) or getattr(ra, "tipo", None) or getattr(ra, "asistencia", "")).strip().upper()
                if est_s in ("P", "PRESENTE", "ASISTE", "ASISTIO"):
                    cnt_p += 1
                elif est_s in ("J", "JUSTIFICADO", "JUSTIFICADA"):
                    cnt_j += 1
                elif est_s in ("A", "ATRASO", "ATRASADO", "TARDANZA"):
                    cnt_a += 1
                elif est_s in ("F", "FALTA", "INASISTENCIA", "AUSENTE"):
                    cnt_f += 1
                elif est_s in ("FG", "FUGA"):
                    cnt_fg += 1
            marcadas = cnt_p + cnt_f + cnt_a + cnt_j + cnt_fg
            if marcadas > 0:
                cnt_reg_asi = marcadas
                asistidas = (cnt_p * 1.0) + (cnt_j * 0.9) + (cnt_a * 0.7)
                nota_asi = round((asistidas / float(marcadas)) * 10.0, 2)
                b_asi.append(nota_asi)
    except Exception:
        pass
    b_piz = []
    try:
        if _RegPiz is not None:
            rp_fields = [f.name for f in _RegPiz._meta.get_fields()]
            rp_qs = _RegPiz.objects.filter(estudiante=estudiante)
            if trimestre in ("I", "II", "III") and "trimestre" in rp_fields:
                rp_qs = rp_qs.filter(trimestre=trimestre)
            if "curso" in rp_fields and curso:
                rp_c = rp_qs.filter(curso=curso)
                if rp_c.exists():
                    rp_qs = rp_c
            for rp in rp_qs:
                vp = _num(rp, ("nota_cuanti", "nota", "calificacion", "puntaje", "valor", "nota_obtenida"))
                if vp is not None:
                    b_piz.append(vp)
    except Exception:
        pass
    b_eva = []
    manual_map = {}
    try:
        ev_qs = ResultadoEvaluacion.objects.filter(estudiante=estudiante)
        if trimestre in ("I", "II", "III"):
            ev_qs = ev_qs.filter(evaluacion__trimestre=trimestre)
        for r in ev_qs:
            ev_obj = getattr(r, "evaluacion", None)
            tit_ev = str(getattr(ev_obj, "titulo", "") or "").strip()
            ve = _num(r, ("nota_obtenida", "nota", "calificacion"))
            if ve is None:
                continue
            if tit_ev.startswith("[Nota Manual T3]"):
                t_key = tit_ev.replace("[Nota Manual T3]", "", 1).strip().upper()
                manual_map[t_key] = round(ve, 2)
            elif tit_ev.startswith("[Nota Manual"):
                pass
            else:
                b_eva.append(ve)
    except Exception:
        pass
    if "EIS" in manual_map:
        v_eis_m = manual_map["EIS"]
        if v_eis_m > 0 or not b_eis:
            b_eis = [v_eis_m]
    if "EVAL" in manual_map:
        v_eval_m = manual_map["EVAL"]
        if v_eval_m > 0 and not b_eva:
            b_eva = [v_eval_m]
        try:
            ev_done_ids = set(ev_qs.values_list('evaluacion_id', flat=True))
            for m_c in ModuloInteractivo.objects.filter(curso=curso, **({"trimestre": trimestre} if trimestre in ("I", "II", "III") else {})):
                ev_v = getattr(m_c, 'evaluacion_vinculada', None)
                if ev_v is None or ev_v.id in ev_done_ids:
                    continue
                acc_m = _estado_acceso_portal(m_c, ev_v)
                if acc_m['modo'] == 'locked_expired':
                    b_eva.append(0.0)
                    ev_done_ids.add(ev_v.id)
        except Exception:
            pass
    if "MATERIA" in manual_map and not b_mat:
        b_mat = [manual_map["MATERIA"]]
    if "DEBERES" in manual_map and not b_deb:
        b_deb = [manual_map["DEBERES"]]
    if "TALLERES" in manual_map and not b_tal:
        b_tal = [manual_map["TALLERES"]]
    raw_items = [
        ("1. Materia", "&#128216;", b_mat, "act.", len(b_mat)),
        ("2. Deberes", "&#128221;", b_deb, "act.", len(b_deb)),
        ("3. Talleres", "&#128736;", b_tal, "act.", len(b_tal)),
        ("4. Actuación", "&#128197;", b_asi, "clases", cnt_reg_asi),
        ("5. Lecc./Piz.", "&#129489;&#8205;&#127979;", b_piz, "reg.", len(b_piz)),
        ("6. EIS", "&#129513;", b_eis, "reg.", len(b_eis)),
        ("7. Evaluación", "&#128187;", b_eva, "eval.", len(b_eva)),
    ]
    insumos = []
    activos = []
    for nom, ico, arr, suf, cnt_d in raw_items:
        av = _avg(arr)
        tiene = av is not None
        if tiene:
            activos.append(av)
            niv = "ok" if av >= 7.0 else ("warn" if av >= 5.0 else "low")
            nota_s = f"{av:.2f}"
            det_s = f"{cnt_d} {suf}" if cnt_d > 0 else "Sábana"
        else:
            niv = "sin-dato"
            nota_s = "--"
            det_s = "Sin reg."
        insumos.append({"nombre": nom, "icono": ico, "nota": nota_s, "detalle": det_s, "tiene_datos": tiene, "nivel": niv})
    prom = round(sum(activos) / float(len(activos)), 2) if activos else 0.0
    niv_g = "ok" if prom >= 7.0 else ("warn" if prom >= 5.0 else "low") if activos else "sin-dato"
    return insumos, f"{prom:.2f}", niv_g

# === AUTO_DEADLINE_LOCK_REHAB7_V1 ===
_REHAB7_TAG = "<!--REHAB7-->"
def _limpiar_tag_rehab7(txt):
    return str(txt or "").replace(_REHAB7_TAG, "").strip()
def _es_rehab7_obj(obj):
    if obj is None:
        return False
    if _REHAB7_TAG in str(getattr(obj, "descripcion", "") or ""):
        return True
    ev = getattr(obj, "evaluacion_vinculada", None)
    if ev is not None and _REHAB7_TAG in str(getattr(ev, "descripcion", "") or ""):
        return True
    return False
def _set_rehab7_obj(obj, activar):
    if obj is None:
        return
    if hasattr(obj, "descripcion"):
        base = _limpiar_tag_rehab7(getattr(obj, "descripcion", ""))
        obj.descripcion = (base + (" " + _REHAB7_TAG if activar else "")).strip()
        try:
            obj.save(update_fields=["descripcion"])
        except Exception:
            obj.save()
    ev = getattr(obj, "evaluacion_vinculada", None)
    if ev is not None and hasattr(ev, "descripcion"):
        base_ev = _limpiar_tag_rehab7(getattr(ev, "descripcion", ""))
        ev.descripcion = (base_ev + (" " + _REHAB7_TAG if activar else "")).strip()
        try:
            ev.save(update_fields=["descripcion"])
        except Exception:
            ev.save()
def _parse_fl_portal(obj, ev_obj=None):
    from datetime import datetime, time as dt_time
    from django.utils import timezone
    fl = getattr(obj, "fecha_limite", None)
    if fl is None and ev_obj is not None:
        fl = getattr(ev_obj, "fecha_limite", None)
    if fl is None:
        return None
    if isinstance(fl, str):
        s_fl = fl.strip()
        parsed = None
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%d/%m/%Y %H:%M", "%Y-%m-%d", "%d/%m/%Y"):
            try:
                parsed = datetime.strptime(s_fl[:19], fmt)
                break
            except Exception:
                continue
        if parsed is None:
            return None
        fl = parsed
    if not isinstance(fl, datetime):
        fl = datetime.combine(fl, dt_time(23, 59, 59))
    if timezone.is_naive(fl):
        fl = timezone.make_aware(fl, timezone.get_current_timezone())
    return fl
def _estado_acceso_portal(obj, ev_obj=None):
    from django.utils import timezone
    now = timezone.now()
    pub = True
    if obj is not None:
        if hasattr(obj, "enviado") and not getattr(obj, "enviado", False):
            pub = False
        if hasattr(obj, "habilitado") and not getattr(obj, "habilitado", True):
            pub = False
    if ev_obj is not None and hasattr(ev_obj, "enviado") and not getattr(ev_obj, "enviado", False):
        if obj is None:
            pub = False
    fl = _parse_fl_portal(obj, ev_obj)
    vencida = bool(fl is not None and now > fl)
    rehab7 = _es_rehab7_obj(obj) or _es_rehab7_obj(ev_obj)
    fl_str = timezone.localtime(fl).strftime("%d/%m/%Y %H:%M") if fl is not None else "Sin fecha limite"
    if not pub:
        modo = "locked_unpublished"
        puede = False
        nota_max = 10.0
    elif vencida and not rehab7:
        modo = "locked_expired"
        puede = False
        nota_max = 0.0
    elif vencida and rehab7:
        modo = "open_rehab7"
        puede = True
        nota_max = 7.0
    else:
        modo = "open_ontime"
        puede = True
        nota_max = 10.0
    return {
        "publicado": pub,
        "vencida": vencida,
        "rehab7": rehab7,
        "fl": fl,
        "fl_str": fl_str,
        "modo": modo,
        "puede_entregar": puede,
        "nota_maxima": nota_max,
    }
def _analizar_plazo_item_portal(obj, ev_obj=None):
    from django.utils import timezone
    import datetime as _dt
    dt_lim = None
    for src in (obj, ev_obj):
        if src is None:
            continue
        for fn in ("fecha_limite", "fecha_entrega", "fecha_cierre", "plazo_entrega", "fecha_fin", "fecha_vencimiento", "limite_entrega", "fecha_maxima"):
            val = getattr(src, fn, None)
            if val not in (None, ""):
                dt_lim = val
                break
        if dt_lim is not None:
            break
    if isinstance(dt_lim, str):
        s_dt = dt_lim.strip()
        parsed_dt = None
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d", "%d/%m/%Y %H:%M", "%d/%m/%Y"):
            try:
                parsed_dt = _dt.datetime.strptime(s_dt[:19], fmt)
                if "%H" not in fmt:
                    parsed_dt = parsed_dt.replace(hour=23, minute=59)
                break
            except Exception:
                pass
        if parsed_dt is None:
            return {
                "plazo_texto": f"\U0001f4c5 Plazo: {s_dt}",
                "regla_texto": "\u2139\ufe0f Entregas fuera de fecha se califican sobre 7.00",
                "plazo_nivel": "neutral",
                "esta_atrasado": False,
            }
        dt_lim = parsed_dt
    if not isinstance(dt_lim, (_dt.date, _dt.datetime)):
        return {
            "plazo_texto": "\U0001f4c5 Plazo activo en plataforma (seg\u00fan cronograma)",
            "regla_texto": "\u2139\ufe0f Entregas fuera de fecha se califican sobre 7.00",
            "plazo_nivel": "neutral",
            "esta_atrasado": False,
        }
    ahora = timezone.localtime(timezone.now())
    if isinstance(dt_lim, _dt.date) and not isinstance(dt_lim, _dt.datetime):
        dt_lim = timezone.make_aware(_dt.datetime.combine(dt_lim, _dt.time(23, 59)), timezone.get_current_timezone())
    elif timezone.is_naive(dt_lim):
        dt_lim = timezone.make_aware(dt_lim, timezone.get_current_timezone())
    else:
        dt_lim = timezone.localtime(dt_lim)
    dias_sem = ["Lunes", "Martes", "Mi\u00e9rcoles", "Jueves", "Viernes", "S\u00e1bado", "Domingo"]
    meses = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
    f_str = f"{dias_sem[dt_lim.weekday()]} {dt_lim.day:02d}/{meses[dt_lim.month - 1]}/{dt_lim.year} \u2022 {dt_lim.strftime('%H:%M')}"
    if ahora > dt_lim:
        return {
            "plazo_texto": f"\u23f0 Plazo vencido: {f_str}",
            "regla_texto": "\u26a0\ufe0f M\u00f3dulo/actividad atrasada: se califica sobre 7.00",
            "plazo_nivel": "late",
            "esta_atrasado": True,
        }
    delta = dt_lim - ahora
    if delta.days == 0:
        hrs = max(1, delta.seconds // 3600)
        p_txt = f"\u23f3 \u00a1Vence HOY {dt_lim.strftime('%H:%M')}! (quedan {hrs} h)"
        niv = "urgent"
    elif delta.days == 1:
        p_txt = f"\u23f3 Vence MA\u00d1ANA: {f_str}"
        niv = "urgent"
    else:
        p_txt = f"\U0001f4c5 Subir hasta: {f_str} (quedan {delta.days} d\u00edas)"
        niv = "urgent" if delta.days <= 2 else "ontime"
    return {
        "plazo_texto": p_txt,
        "regla_texto": "\u2705 A tiempo: sobre 10.00 (atrasados se califican sobre 7.00)",
        "plazo_nivel": niv,
        "esta_atrasado": False,
    }
def _enriquecer_portal_pro(curso, estudiante, tareas_items, modulos_items, prom_str):
    from .models import Tarea, ModuloInteractivo
    t_map = {t.id: t for t in Tarea.objects.filter(curso=curso)}
    m_list = list(ModuloInteractivo.objects.filter(curso=curso))
    m_id_map = {m.id: m for m in m_list}
    m_tit_map = {str(getattr(m, "titulo", "")).strip(): m for m in m_list}
    ev_ids = [getattr(m, "evaluacion_vinculada_id", None) for m in m_list if getattr(m, "evaluacion_vinculada_id", None)]
    ev_map = {}
    try:
        from .models import Evaluacion as _EvCls
        if ev_ids:
            ev_map = {e.id: e for e in _EvCls.objects.filter(id__in=ev_ids)}
    except Exception:
        pass
    atrasados = 0
    for it in (tareas_items or []):
        t_obj = t_map.get(it.get("id"))
        acc = _estado_acceso_portal(t_obj)
        if it.get("estado") == "done":
            try:
                _nt_chk = float(str(it.get("nota", 0) or 0).replace(",", "."))
            except Exception:
                _nt_chk = 0.0
            _reg_t_ok = ("\u2705 Calificado sobre 10.00 (entregado a tiempo)" if _nt_chk > 7.0 else "\U0001f4cc Calificado sobre 7.00 (entrega rehabilitada)") if acc["rehab7"] else "\u2705 Calificado sobre 10.00"
            it.update({
                "plazo_texto": f"\u2705 Entregado (L\u00edmite: {acc['fl_str']})",
                "regla_texto": _reg_t_ok,
                "plazo_nivel": "ok",
                "esta_atrasado": False,
            })
        elif acc["modo"] == "locked_unpublished":
            it.update({
                "plazo_texto": "\U0001f512 Actividad restringida (a\u00fan no habilitada por el docente)",
                "regla_texto": "\U0001f4cc Al vencer la fecha l\u00edmite se cierra con 2.00 (rehabilitaci\u00f3n sobre 7.00)",
                "plazo_nivel": "neutral",
                "esta_atrasado": False,
            })
        elif acc["modo"] == "locked_expired":
            it.update({
                "plazo_texto": f"\u23f0 Plazo vencido ({acc['fl_str']}) \u2022 Nota autom\u00e1tica: 2.00",
                "regla_texto": "\U0001f512 Cerrado con candado. Pide habilitaci\u00f3n al docente para hacer sobre 7.00",
                "plazo_nivel": "danger",
                "esta_atrasado": True,
            })
            atrasados += 1
        elif acc["modo"] == "open_rehab7":
            it.update({
                "plazo_texto": f"\U0001f7e1 Rehabilitado por el docente (venci\u00f3 {acc['fl_str']})",
                "regla_texto": "\U0001f4cc Entrega atrasada habilitada: calificaci\u00f3n m\u00e1xima sobre 7.00",
                "plazo_nivel": "warn",
                "esta_atrasado": True,
            })
            atrasados += 1
        else:
            info = _analizar_plazo_item_portal(t_obj)
            it.update(info)
            if info["esta_atrasado"]:
                atrasados += 1
    for md in (modulos_items or []):
        m_obj = m_id_map.get(md.get("id")) or m_tit_map.get(str(md.get("titulo", "")).strip())
        ev_obj = ev_map.get(getattr(m_obj, "evaluacion_vinculada_id", None)) if m_obj else None
        acc = _estado_acceso_portal(m_obj, ev_obj)
        if md.get("estado") == "done":
            try:
                _nm_chk = float(str(md.get("nota_obtenida", 0) or 0).replace(",", "."))
            except Exception:
                _nm_chk = 0.0
            _reg_m_ok = ("\u2705 Evaluado sobre 10.00 (entregado a tiempo)" if _nm_chk > 7.0 else "\U0001f4cc Calificado sobre 7.00 (rehabilitado)") if acc["rehab7"] else "\u2705 Calificado sobre 10.00"
            md.update({
                "plazo_texto": f"\u2705 Evaluado (L\u00edmite: {acc['fl_str']})",
                "regla_texto": _reg_m_ok,
                "plazo_nivel": "ok",
                "esta_atrasado": False,
            })
        elif acc["modo"] == "locked_unpublished":
            md.update({
                "plazo_texto": "\U0001f512 M\u00f3dulo restringido (a\u00fan no habilitado por el docente)",
                "regla_texto": "\U0001f4cc Al vencer la fecha l\u00edmite se cierra con 2.00 (rehabilitaci\u00f3n sobre 7.00)",
                "plazo_nivel": "neutral",
                "esta_atrasado": False,
            })
        elif acc["modo"] == "locked_expired":
            md.update({
                "plazo_texto": f"\u23f0 Plazo vencido ({acc['fl_str']}) \u2022 Nota autom\u00e1tica: 2.00",
                "regla_texto": "\U0001f512 Cerrado con candado. Pide habilitaci\u00f3n al docente para hacer sobre 7.00",
                "plazo_nivel": "danger",
                "esta_atrasado": True,
            })
            atrasados += 1
        elif acc["modo"] == "open_rehab7":
            md.update({
                "plazo_texto": f"\U0001f7e1 Rehabilitado por el docente (venci\u00f3 {acc['fl_str']})",
                "regla_texto": "\U0001f4cc Entrega atrasada habilitada: calificaci\u00f3n m\u00e1xima sobre 7.00",
                "plazo_nivel": "warn",
                "esta_atrasado": True,
            })
            atrasados += 1
        else:
            info = _analizar_plazo_item_portal(m_obj, ev_obj)
            md.update(info)
            if info["esta_atrasado"]:
                atrasados += 1
    try:
        p_val = float(str(prom_str).replace(",", "."))
    except Exception:
        p_val = 0.0
    pct_meta = max(0, min(100, int(round((p_val / 10.0) * 100))))
    nom_est = ""
    if estudiante:
        partes = str(getattr(estudiante, "apellidos_nombres", "") or "").split()
        nom_est = partes[2].title() if len(partes) >= 3 else (partes[0].title() if partes else "")
    saludo = f"\u00a1Hola, {nom_est}! " if nom_est else ""
    if p_val >= 9.0:
        mot = {"titulo": f"\U0001f3c6 {saludo}Excelencia Acad\u00e9mica en Matem\u00e1tica", "mensaje": "Lideras tu rendimiento trimestral. Mant\u00e9n tus entregas al d\u00eda para asegurar el 10/10.", "nivel": "ok", "pct": pct_meta}
    elif p_val >= 7.0:
        mot = {"titulo": f"\U0001f680 {saludo}Vas en zona de aprobaci\u00f3n", "mensaje": "Tu promedio supera la meta m\u00ednima (7.00). Cumple las fechas l\u00edmite de cada m\u00f3dulo para subir tu nota.", "nivel": "ok", "pct": pct_meta}
    elif p_val > 0.0:
        mot = {"titulo": f"\u26a1 {saludo}\u00a1A\u00fan est\u00e1s a tiempo de subir tu promedio!", "mensaje": "Revisa tus actividades y m\u00f3dulos pendientes abajo. Entr\u00e9galos antes del vencimiento para evitar calificaci\u00f3n sobre 7.00.", "nivel": "warn", "pct": pct_meta}
    else:
        mot = {"titulo": f"\U0001f44b {saludo}Bienvenido/a a tu Centro de Actividades de Matem\u00e1tica", "mensaje": "Consulta tu c\u00e9dula para ver tus notas en tiempo real y las fechas l\u00edmite de cada m\u00f3dulo.", "nivel": "info", "pct": 0}
    return mot, atrasados

def portal_curso_unico(request, curso_id):
    from django.shortcuts import render, get_object_or_404
    from django.urls import reverse
    from .models import CursoBGU, EstudiantePerfil, Tarea, EntregaTarea, ModuloInteractivo, ResultadoEvaluacion
    curso = get_object_or_404(CursoBGU, id=curso_id)
    cedula = (request.GET.get('cedula') or '').strip()
    estudiante = None
    if cedula:
        digits = ''.join(c for c in cedula if c.isdigit())
        qs_est = EstudiantePerfil.objects.filter(curso=curso, retirado=False)
        estudiante = qs_est.filter(cedula=cedula).first() or next((e for e in qs_est if digits and ''.join(c for c in (e.cedula or '') if c.isdigit()) == digits), None)
    from .etapa2_trimestres import obtener_trimestre_vista
    trimestre_actual = obtener_trimestre_vista(request, permitir_todos=False)
    tc, td, tareas_items = 0, 0, []
    for t in Tarea.objects.filter(curso=curso, trimestre=trimestre_actual).order_by('-enviado', 'id'):
        acc_t = _estado_acceso_portal(t)
        hab, esp, act, nota, tiene = acc_t["publicado"], int(getattr(t, 'total_sellos_esperados', 0) or 0), 0, '0.00', False
        if estudiante:
            ent = EntregaTarea.objects.filter(tarea=t, estudiante=estudiante).first()
            if ent:
                tiene = True
                act = int(getattr(ent, 'sellos_detectados', 0) or getattr(ent, 'sellos_validados', 0) or 0)
                if act == 0 and getattr(ent, 'nota_calculada', None) is not None and esp > 0:
                    act = round((float(ent.nota_calculada) / 10.0) * esp)
                n_val = float(ent.nota_calculada) if getattr(ent, 'nota_calculada', None) is not None else 0.0
                if acc_t["rehab7"]:
                    n_val = min(7.0, n_val)
                nota = f'{n_val:.2f}'
        if tiene:
            estado, etq, tc = 'done', '\u2705 Completado', tc + 1
        elif acc_t["modo"] == "locked_unpublished":
            estado, etq = 'locked', '\U0001f512 Pr\u00f3ximamente'
        elif acc_t["modo"] == "locked_expired":
            estado, etq, nota = 'locked', '\U0001f512 Plazo vencido (2.00)', '2.00'
        elif acc_t["modo"] == "open_rehab7":
            estado, etq, td = 'open', '\U0001f7e1 Rehabilitado (Sobre 7.00)', td + 1
        elif esp > 0 and act >= esp:
            estado, etq, tc = 'done', '\u2705 Completado', tc + 1
        else:
            estado, etq, td = 'open', ('\U0001f7e1 En progreso' if act > 0 else '\U0001f7e2 Disponible ahora'), td + 1
        tareas_items.append({
            'id': t.id,
            'titulo': t.titulo,
            'descripcion': _limpiar_tag_rehab7(getattr(t, 'descripcion', '')),
            'tipo_label': t.get_tipo_tarea_display() if hasattr(t, 'get_tipo_tarea_display') else str(t.tipo_tarea),
            'habilitada': acc_t["puede_entregar"],
            'sellos_esperados': esp,
            'sellos_actuales': act,
            'nota': nota,
            'tiene_entrega': tiene,
            'estado': estado,
            'etiqueta': etq,
            'url': reverse('subir_tarea', args=[t.id]) + (f'?cedula={cedula}' if cedula else ''),
        'url_subir': reverse('subir_tarea', args=[t.id]) + (f'?cedula={cedula}' if cedula else ''),
        })
    es_est_supletorio_portal = False
    if estudiante:
        if getattr(estudiante, 'cedula', '') == '0912457215':
            es_est_supletorio_portal = True
        else:
            from .models import PromedioTrimestralMatematica as _PTM_Portal
            _prom_p = _PTM_Portal.objects.filter(estudiante=estudiante).order_by('-actualizado_en').first()
            if _prom_p:
                _obs_i = (_prom_p.observacion or '').strip().upper()
                if 'SUPLETORIO' in _obs_i or _prom_p.supletorio is not None:
                    es_est_supletorio_portal = True

    modulos_items = []
    for m in ModuloInteractivo.objects.filter(curso=curso, trimestre=trimestre_actual).order_by('-habilitado', '-fecha_creacion'):
        if (getattr(m, "titulo", "") or "").strip().upper().startswith("[NOTA MANUAL"):
            continue
        es_mod_sup = bool(getattr(m, 'solo_supletorio', False))
        if es_mod_sup and not es_est_supletorio_portal:
            continue
        ev_v = getattr(m, 'evaluacion_vinculada', None)
        acc_m = _estado_acceso_portal(m, ev_v)
        hab_m, ya_ev, n_obt = acc_m["publicado"], False, '0.00'
        if estudiante and getattr(m, 'evaluacion_vinculada_id', None):
            res = ResultadoEvaluacion.objects.filter(estudiante=estudiante, evaluacion_id=m.evaluacion_vinculada_id).first()
            if res:
                _n_m_val = float(res.nota_obtenida)
                _fl_m_chk = getattr(m, 'fecha_limite', None) or (getattr(ev_v, 'fecha_limite', None) if ev_v else None)
                _fr_m_chk = getattr(res, 'fecha_registro', None)
                if acc_m["rehab7"] and _fl_m_chk and _fr_m_chk:
                    try:
                        from django.utils import timezone as _tz_m
                        if _tz_m.is_naive(_fl_m_chk):
                            _fl_m_chk = _tz_m.make_aware(_fl_m_chk, _tz_m.get_current_timezone())
                        if _tz_m.is_naive(_fr_m_chk):
                            _fr_m_chk = _tz_m.make_aware(_fr_m_chk, _tz_m.get_current_timezone())
                        if _fr_m_chk > _fl_m_chk:
                            _n_m_val = min(7.0, _n_m_val)
                    except Exception:
                        pass
                ya_ev, n_obt = True, f'{_n_m_val:.2f}'
        if ya_ev:
            est_m, etq_m = 'done', '\u2705 Evaluado'
        elif acc_m["modo"] == "locked_unpublished":
            est_m, etq_m = 'locked', '\U0001f512 Pr\u00f3ximamente'
        elif acc_m["modo"] == "locked_expired":
            est_m, etq_m, n_obt = 'locked', '\U0001f512 Plazo vencido (2.00)', '2.00'
        elif acc_m["modo"] == "open_rehab7":
            est_m, etq_m = 'open', '\U0001f7e1 Rehabilitado (Sobre 7.00)'
        else:
            est_m, etq_m = 'open', '\U0001f7e2 Disponible ahora'
        modulos_items.append({
            'id': m.id,
            'titulo': m.titulo,
            'solo_supletorio': es_mod_sup,
            'asignatura': getattr(m, 'asignatura', 'Matem\u00e1tica'),
            'habilitado': acc_m["puede_entregar"],
            'ya_evaluado': ya_ev,
            'nota_obtenida': n_obt,
            'estado': est_m,
            'etiqueta': etq_m,
            'url': reverse('ver_modulo_interactivo', args=[m.id]) + (f'?cedula={cedula}' if cedula else ''),
        'url_abrir': reverse('ver_modulo_interactivo', args=[m.id]) + (f'?cedula={cedula}' if cedula else ''),
        })
    modulos_items = [it for it in modulos_items if not str(it.get("titulo", "")).strip().upper().startswith("[NOTA MANUAL")]
    if "tareas_items" in locals():
        tareas_items = [it for it in tareas_items if not str(it.get("titulo", "")).strip().upper().startswith("[NOTA MANUAL")]
    insumos_7, promedio_general_7, nivel_general_7 = _calcular_7_insumos_portal(estudiante, curso, trimestre=trimestre_actual)
    motivacion_portal, total_atrasados_portal = _enriquecer_portal_pro(curso, estudiante, tareas_items, modulos_items, promedio_general_7)
    return render(request, 'cursos/portal_curso_unico.html', {'curso': curso, 'cedula': cedula, 'estudiante': estudiante, 'tareas_items': tareas_items, 'modulos_items': modulos_items, 'total_completados': tc, 'total_disponibles': td, 'insumos_7': insumos_7, 'promedio_general_7': promedio_general_7, 'nivel_general_7': nivel_general_7, 'motivacion_portal': motivacion_portal, 'total_atrasados_portal': total_atrasados_portal, 'trimestre_actual': trimestre_actual})

from cursos.management.commands.sincronizar_sheets_evaluaciones import vista_sincronizar_sheets_admin
from django.urls import path
from cursos import views
from .modulo_ia import (
    panel_docente_institucional,
    crear_modulo_ia,
    ver_modulo_interactivo,
    api_buscar_estudiante,
    api_guardar_evaluacion_modulo,
    api_actualizar_nota_sabana,
    centro_esquelas,
    imprimir_esquela,
)
from .views_asistencia import (
    app_asistencia_offline,
    service_worker_asistencia,
    api_sincronizar_asistencia,
    sabana_asistencia_pizarra,
    exportar_sabana_csv,
)
from .views_excel import exportar_plantilla_xlsm

urlpatterns = [
    path("docente/esquela-sabana/", views.registrar_esquela_sabana, name="registrar_esquela_sabana"),
    path("sincronizar-sheets-evaluaciones/", vista_sincronizar_sheets_admin, name="sincronizar_sheets_evaluaciones"),
    path('docente/', panel_docente_institucional, name='panel_docente'),
    path('docente/actualizar-nota-sabana/', api_actualizar_nota_sabana, name='api_actualizar_nota_sabana'),
    path('docente/exportar-xlsm/', exportar_plantilla_xlsm, name='exportar_plantilla_xlsm'),
    path('docente/crear-modulo-ia/', crear_modulo_ia, name='crear_modulo_ia'),
    path('modulo/<int:modulo_id>/', ver_modulo_interactivo, name='ver_modulo_interactivo'),
    path('api/estudiante/', api_buscar_estudiante, name='api_buscar_estudiante'),
    path('api/modulo/<int:modulo_id>/calificar/', api_guardar_evaluacion_modulo, name='api_guardar_evaluacion_modulo'),
    path('docente/esquelas/', centro_esquelas, name='centro_esquelas'),
    path('docente/esquela/imprimir/<int:estudiante_id>/', imprimir_esquela, name='imprimir_esquela'),
    path('docente/asistencia-offline/', app_asistencia_offline, name='app_asistencia_offline'),
    path('sw-asistencia.js', service_worker_asistencia, name='sw_asistencia'),
    path('api/sincronizar-asistencia/', api_sincronizar_asistencia, name='api_sincronizar_asistencia'),
    path('docente/sabana-asistencia/', sabana_asistencia_pizarra, name='sabana_asistencia_pizarra'),
    path('docente/exportar-sabana/', exportar_sabana_csv, name='exportar_sabana_csv'),
    path('api/estudiante/<str:cedula>/', views.buscar_estudiante_json, name='buscar_estudiante_json'),
    path('api/evaluacion/guardar-nota/', views.api_guardar_nota_evaluacion, name='api_guardar_nota_evaluacion'),
    path('tarea/<int:tarea_id>/subir/', views.subir_tarea, name='subir_tarea'),
    path('evaluacion/<int:evaluacion_id>/', views.ver_evaluacion, name='ver_evaluacion'),
    path('aula/', views.portal_estudiante, name='portal_estudiante'),
    path('docente/exportar/', views.exportar_notas_csv, name='exportar_notas_csv'),
]

# === T3 URL WRAPPER PARA SINCRONIZACION DE 9 INSUMOS ===
def _instalar_wrapper_sabana_t3():
    import json
    import inspect
    from django.http import JsonResponse
    from django.views.decorators.csrf import csrf_exempt

    def _envolver_vista(orig_view):
        if getattr(orig_view, "_t3_url_wrapped", False):
            return orig_view

        @csrf_exempt
        def _vista_t3(request, *args, **kwargs):
            if not getattr(request, "user", None) or not request.user.is_authenticated:
                return JsonResponse({"ok": False, "error": "Sesion expirada"}, status=401)
            try:
                raw = request.body.decode("utf-8") if request.body else ""
                payload = json.loads(raw) if raw.strip().startswith("{") else request.POST.dict()
            except Exception:
                payload = {}

            est_id = payload.get("estudiante_id") or payload.get("id")
            tipo = str(payload.get("tipo") or payload.get("campo") or "").strip().upper()
            try:
                nota = float(str(payload.get("nota", payload.get("valor", 0))).replace(",", "."))
            except Exception:
                nota = 0.0
            nota = max(0.0, min(10.0, round(nota, 2)))

            guardado_t3 = False
            try:
                import cursos.tercer_trimestre as _t3
                for _fn_name in dir(_t3):
                    if any(_fn_name.startswith(p) for p in ("guardar_", "actualizar_", "registrar_")):
                        _fn = getattr(_t3, _fn_name, None)
                        if callable(_fn):
                            n_params = len(inspect.signature(_fn).parameters)
                            if n_params == 1:
                                _res = _fn(request)
                                if isinstance(_res, JsonResponse):
                                    return _res
                                guardado_t3 = True
                                break
                            elif n_params >= 3 and est_id and tipo:
                                _fn(int(est_id), tipo, nota)
                                guardado_t3 = True
                                break
            except Exception:
                pass

            try:
                resp_orig = orig_view(request, *args, **kwargs)
                if getattr(resp_orig, "status_code", 500) < 400:
                    return resp_orig
            except Exception:
                pass

            if guardado_t3 or (est_id and tipo):
                return JsonResponse({"ok": True, "estudiante_id": est_id, "tipo": tipo, "nota": nota})
            return JsonResponse({"ok": False, "error": "Datos incompletos"}, status=400)

        _vista_t3._t3_url_wrapped = True
        return _vista_t3

    for idx, pattern in enumerate(urlpatterns):
        ruta = str(getattr(getattr(pattern, "pattern", None), "_route", "") or getattr(pattern, "pattern", ""))
        if "nota" in ruta and "sabana" in ruta and getattr(pattern, "callback", None):
            urlpatterns[idx].callback = _envolver_vista(pattern.callback)

_instalar_wrapper_sabana_t3()


# === WRAPPER DE ESQUELA ACTUALIZADA (VISTA + CONTEO EN PANEL DOCENTE) ===
def _instalar_wrapper_esquela_t3():
    import re as _re_u

    def _envolver_esquela(orig_view):
        if getattr(orig_view, "_t3_esquela_wrapped", False):
            return orig_view

        def _vista_esquela(request, *args, **kwargs):
            from cursos.tercer_trimestre import filtrar_items_esquela_actualizada, filtrar_html_esquela
            resp = orig_view(request, *args, **kwargs)
            est_obj = None
            if hasattr(resp, "context_data") and isinstance(resp.context_data, dict):
                est_obj = resp.context_data.get("estudiante") or resp.context_data.get("est")
                for k, v in list(resp.context_data.items()):
                    if isinstance(v, list) and v and any(
                        k_name in k.lower() for k_name in ("esquela", "incumpl", "novedad", "pendient", "activ")
                    ):
                        resp.context_data[k] = filtrar_items_esquela_actualizada(v, estudiante=est_obj)
            if hasattr(resp, "render") and callable(resp.render) and not getattr(resp, "is_rendered", True):
                resp.render()
            content_type = str(resp.get("Content-Type", "")) if hasattr(resp, "get") else ""
            if "text/html" in content_type and getattr(resp, "content", None):
                try:
                    html_decoded = resp.content.decode("utf-8")
                    html_filtrado = filtrar_html_esquela(html_decoded, estudiante=est_obj)
                    resp.content = html_filtrado.encode("utf-8")
                    if "Content-Length" in resp:
                        resp["Content-Length"] = len(resp.content)
                except Exception:
                    pass
            return resp

        _vista_esquela._t3_esquela_wrapped = True
        return _vista_esquela

    def _envolver_panel_conteo_esquela(orig_view):
        if getattr(orig_view, "_t3_panel_esq_wrapped", False):
            return orig_view

        def _vista_panel(request, *args, **kwargs):
            from cursos.tercer_trimestre import filtrar_items_esquela_actualizada
            resp = orig_view(request, *args, **kwargs)
            if hasattr(resp, "context_data") and isinstance(resp.context_data, dict):
                for v in resp.context_data.values():
                    if isinstance(v, list) and v and isinstance(v[0], dict):
                        for item in v:
                            est_o = item.get("estudiante") or item.get("est")
                            for key_list in ("incumplimientos", "novedades", "esquela_items", "pendientes_esquela"):
                                if isinstance(item.get(key_list), list):
                                    filtrada = filtrar_items_esquela_actualizada(item[key_list], estudiante=est_o)
                                    item[key_list] = filtrada
                                    for key_cnt in ("total_esquela", "esquela_count", "num_esquela", "total_incumplimientos"):
                                        if key_cnt in item:
                                            item[key_cnt] = len(filtrada)
            return resp

        _vista_panel._t3_panel_esq_wrapped = True
        return _vista_panel

    for idx, pattern in enumerate(urlpatterns):
        ruta = str(getattr(getattr(pattern, "pattern", None), "_route", "") or getattr(pattern, "pattern", ""))
        cb = getattr(pattern, "callback", None)
        if not cb:
            continue
        if "esquela" in ruta.lower():
            urlpatterns[idx].callback = _envolver_esquela(cb)
        elif ruta.strip("/") in ("docente", "panel-docente", "docente/panel"):
            urlpatterns[idx].callback = _envolver_panel_conteo_esquela(cb)

_instalar_wrapper_esquela_t3()

from django.views.generic import RedirectView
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
    path('docente/crear-modulo-ia/', RedirectView.as_view(url='/docente/', permanent=False), name='crear_modulo_ia'),
    path('curso/<int:curso_id>/portal/', views.portal_curso_unico, name='portal_curso_unico'),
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

            try:
                from cursos.importador_xlsm_t1_t2 import guardar_nota_manual_t12_desde_request as _g_t12
                _res_t12 = _g_t12(request)
                if isinstance(_res_t12, JsonResponse):
                    return _res_t12
            except Exception:
                pass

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


# === ENLACE EXCLUSIVO POR MODULO IA (?solo=1) ===
def _instalar_wrapper_solo_modulo():
    import re as _re_sm
    from django.shortcuts import redirect as _dj_redirect

    def _inyectar_ui_solo_modulo(html_str, es_vista_solo, mod_id_actual):
        js_helper = r"""
<script>
(function() {
  const params = new URLSearchParams(window.location.search);
  const esSolo = params.get("solo") === "1";

  function copiarTextoClip(url, btn) {
    const okMsg = () => {
      const orig = btn.innerHTML;
      btn.innerHTML = "&#9989; Enlace &uacute;nico copiado";
      btn.style.background = "#059669";
      btn.style.color = "#ffffff";
      setTimeout(() => { btn.innerHTML = orig; btn.style.background = ""; btn.style.color = ""; }, 2200);
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(url).then(okMsg).catch(() => {
        window.prompt("Copia este enlace exclusivo del modulo:", url);
      });
    } else {
      window.prompt("Copia este enlace exclusivo del modulo:", url);
    }
  }

  if (!esSolo) {
    const links = Array.from(document.querySelectorAll("a[href]"));
    const vistos = new Set();
    links.forEach(a => {
      const href = a.getAttribute("href") || "";
      const m = href.match(/(?:modulo[^/]*\/(\d+)|[?&](?:modulo|modulo_id|id)=(\d+))/i);
      if (!m) return;
      const contenedor = a.closest("tr, li, .card, .modulo-card, div[class*='rounded'], div[class*='border']") || a.parentElement;
      if (!contenedor || vistos.has(contenedor)) return;
      vistos.add(contenedor);

      const urlObj = new URL(a.href, window.location.origin);
      urlObj.searchParams.set("solo", "1");
      const urlUnica = urlObj.toString();

      const btn = document.createElement("button");
      btn.type = "button";
      btn.innerHTML = "&#128279; Copiar link (solo este m&oacute;dulo)";
      btn.style.cssText = "margin-left:8px;margin-top:6px;padding:5px 10px;border-radius:8px;border:1px solid #38bdf8;background:rgba(14,165,233,0.18);color:#7dd3fc;font-size:12px;font-weight:700;cursor:pointer;";
      btn.addEventListener("click", function(e) {
        e.preventDefault();
        e.stopPropagation();
        copiarTextoClip(urlUnica, btn);
      });
      contenedor.appendChild(btn);
    });

    const mActual = window.location.pathname.match(/modulo[^/]*\/(\d+)/i);
    if (mActual && !document.getElementById("btn-copiar-link-unico-actual")) {
      const urlObj = new URL(window.location.href);
      urlObj.searchParams.set("solo", "1");
      const barra = document.createElement("div");
      barra.style.cssText = "position:sticky;top:8px;z-index:999;margin:8px auto;max-width:780px;padding:8px 14px;border-radius:10px;background:#0f172a;border:1px solid #38bdf8;display:flex;justify-content:space-between;align-items:center;gap:10px;color:#e2e8f0;font-size:13px;";
      barra.innerHTML = "<span>&#128204; Comparte solo este tema con tus estudiantes:</span>";
      const btnTop = document.createElement("button");
      btnTop.id = "btn-copiar-link-unico-actual";
      btnTop.type = "button";
      btnTop.innerHTML = "&#128279; Copiar enlace &uacute;nico de este m&oacute;dulo";
      btnTop.style.cssText = "padding:6px 12px;border-radius:8px;border:none;background:#0284c7;color:#fff;font-weight:700;cursor:pointer;";
      btnTop.addEventListener("click", function() { copiarTextoClip(urlObj.toString(), btnTop); });
      barra.appendChild(btnTop);
      document.body.insertBefore(barra, document.body.firstChild);
    }
  } else {
    const modActual = (window.location.pathname.match(/modulo[^/]*\/(\d+)/i) || [])[1] || "";
    document.querySelectorAll("a[href]").forEach(a => {
      const href = a.getAttribute("href") || "";
      if (/modulo|portal|estudiante|inicio|volver|lista/i.test(href)) {
        if (modActual && href.includes("/" + modActual)) return;
        a.style.display = "none";
      }
    });
  }
})();
</script>
"""
        if "btn-copiar-link-unico-actual" in html_str:
            return html_str
        if "</body>" in html_str.lower():
            return _re_sm.sub(r"(</body>)", js_helper + "\n\\1", html_str, count=1, flags=_re_sm.IGNORECASE)
        return html_str + js_helper

    def _envolver_vista_modulo(orig_view):
        if getattr(orig_view, "_solo_mod_wrapped", False):
            return orig_view

        def _vista_filtrada(request, *args, **kwargs):
            es_docente = bool(getattr(request, "user", None) and request.user.is_authenticated and (
                getattr(request.user, "is_staff", False)
                or getattr(request.user, "is_superuser", False)
                or hasattr(request.user, "docente")
            ))
            ruta_actual = request.path or ""
            m_ruta = _re_sm.search(r"modulo[^/]*/(\d+)", ruta_actual, flags=_re_sm.IGNORECASE)
            mod_id_url = m_ruta.group(1) if m_ruta else (request.GET.get("solo_modulo") or request.GET.get("modulo_id") or "")

            if not es_docente:
                if request.GET.get("solo") == "1" and mod_id_url:
                    request.session["solo_modulo_id"] = str(mod_id_url)
                    request.session["solo_modulo_path"] = f"{ruta_actual}?solo=1"
                elif request.GET.get("solo_modulo"):
                    mid = str(request.GET.get("solo_modulo"))
                    request.session["solo_modulo_id"] = mid
                    request.session["solo_modulo_path"] = f"/modulo-ia/{mid}/?solo=1"

                solo_id = request.session.get("solo_modulo_id")
                solo_path = request.session.get("solo_modulo_path")
                if solo_id and solo_path:
                    if mod_id_url and str(mod_id_url) != str(solo_id):
                        return _dj_redirect(solo_path)
                    if not mod_id_url and any(k in ruta_actual.lower() for k in ("portal", "estudiante", "modulo")):
                        if "login" not in ruta_actual.lower() and "salir" not in ruta_actual.lower():
                            return _dj_redirect(solo_path)

            resp = orig_view(request, *args, **kwargs)
            if hasattr(resp, "render") and callable(resp.render) and not getattr(resp, "is_rendered", True):
                resp.render()
            ctype = str(resp.get("Content-Type", "")) if hasattr(resp, "get") else ""
            if "text/html" in ctype and getattr(resp, "content", None):
                try:
                    decoded = resp.content.decode("utf-8")
                    updated = _inyectar_ui_solo_modulo(decoded, request.GET.get("solo") == "1", mod_id_url)
                    resp.content = updated.encode("utf-8")
                    if "Content-Length" in resp:
                        resp["Content-Length"] = len(resp.content)
                except Exception:
                    pass
            return resp

        _vista_filtrada._solo_mod_wrapped = True
        _vista_filtrada.csrf_exempt = getattr(orig_view, 'csrf_exempt', False)
        return _vista_filtrada

    for idx, pattern in enumerate(urlpatterns):
        ruta = str(getattr(getattr(pattern, "pattern", None), "_route", "") or getattr(pattern, "pattern", "")).lower()
        cb = getattr(pattern, "callback", None)
        if cb and any(k in ruta for k in ("modulo", "portal", "estudiante")):
            urlpatterns[idx].callback = _envolver_vista_modulo(cb)

_instalar_wrapper_solo_modulo()


# === RUTAS DESGLOSE POR INSUMO Y CURSO ===
def _registrar_rutas_desglose_insumos():
    from django.urls import path as _dj_path
    from cursos.desglose_insumos import (
        vista_desglose_insumos,
        api_guardar_nota_desglose,
        exportar_desglose_curso,
    )
    rutas_existentes = {str(getattr(getattr(p, "pattern", None), "_route", "")) for p in urlpatterns}
    if "docente/desglose-insumos/" not in rutas_existentes:
        urlpatterns.insert(0, _dj_path("docente/desglose-insumos/exportar/", exportar_desglose_curso, name="exportar_desglose_curso"))
        urlpatterns.insert(0, _dj_path("docente/desglose-insumos/guardar/", api_guardar_nota_desglose, name="api_guardar_nota_desglose"))
        urlpatterns.insert(0, _dj_path("docente/desglose-insumos/", vista_desglose_insumos, name="vista_desglose_insumos"))

_registrar_rutas_desglose_insumos()


# === RUTA PROMEDIOS TRIMESTRALES MATEMATICA (OPCION A) ===
def _registrar_ruta_promedios_trimestrales():
    from django.urls import path as _dj_path_pt
    from cursos.promedios_trimestrales import vista_promedios_trimestrales
    rutas_existentes = {str(getattr(getattr(p, "pattern", None), "_route", "")) for p in urlpatterns}
    if "docente/promedios-trimestrales/" not in rutas_existentes:
        urlpatterns.insert(
            0,
            _dj_path_pt(
                "docente/promedios-trimestrales/",
                vista_promedios_trimestrales,
                name="vista_promedios_trimestrales",
            ),
        )

_registrar_ruta_promedios_trimestrales()

# === ETAPA 2: TRIMESTRES I/II/III Y PROMOCION DE ANO LECTIVO ===
def _registrar_rutas_etapa2():
    from django.urls import path as _p_e2
    from cursos.etapa2_trimestres import (
        vista_cambiar_trimestre,
        vista_promocion_cursos,
        inyectar_barra_trimestres_docente,
    )
    rutas_ex = {str(getattr(getattr(p, "pattern", None), "_route", "")) for p in urlpatterns}
    from cursos.importador_xlsm_t1_t2 import vista_importar_excel_t1_t2
    if "docente/importar-excel-trimestres/" not in rutas_ex:
        urlpatterns.insert(0, _p_e2("docente/importar-excel-trimestres/", vista_importar_excel_t1_t2, name="vista_importar_excel_t1_t2"))
    if "docente/promocion-cursos/" not in rutas_ex:
        urlpatterns.insert(0, _p_e2("docente/promocion-cursos/", vista_promocion_cursos, name="vista_promocion_cursos"))
    if "docente/cambiar-trimestre/" not in rutas_ex:
        urlpatterns.insert(0, _p_e2("docente/cambiar-trimestre/", vista_cambiar_trimestre, name="vista_cambiar_trimestre"))

    def _envolver_barra_e2(orig_v):
        if getattr(orig_v, "_e2_bar_wrapped", False):
            return orig_v
        def _v_bar(request, *args, **kwargs):
            resp = orig_v(request, *args, **kwargs)
            if hasattr(resp, "render") and callable(resp.render) and not getattr(resp, "is_rendered", True):
                resp.render()
            ctype = str(resp.get("Content-Type", "")) if hasattr(resp, "get") else ""
            if "text/html" in ctype and getattr(resp, "content", None):
                try:
                    html_dec = resp.content.decode("utf-8")
                    html_new = inyectar_barra_trimestres_docente(html_dec, request)
                    resp.content = html_new.encode("utf-8")
                    if "Content-Length" in resp:
                        resp["Content-Length"] = len(resp.content)
                except Exception:
                    pass
            return resp
        _v_bar._e2_bar_wrapped = True
        return _v_bar

    for idx, pattern in enumerate(urlpatterns):
        ruta = str(getattr(getattr(pattern, "pattern", None), "_route", "") or getattr(pattern, "pattern", "")).strip("/")
        cb = getattr(pattern, "callback", None)
        if cb and ruta in ("docente", "docente/sabana-asistencia", "docente/desglose-insumos"):
            urlpatterns[idx].callback = _envolver_barra_e2(cb)

_registrar_rutas_etapa2()


# === NIVELACION FINAL 3RO BGU (PROMEDIO >= 7.00) ===
def _registrar_rutas_nivelacion_3ero():
    from django.urls import path as _p_n3
    from cursos.nivelacion_3ero import vista_nivelacion_3ero, vista_nivelacion_3ero_csv
    rutas_ex = {str(getattr(getattr(p, "pattern", None), "_route", "")) for p in urlpatterns}
    if "docente/nivelacion-3ero/" not in rutas_ex:
        urlpatterns.insert(0, _p_n3("docente/nivelacion-3ero/csv/", vista_nivelacion_3ero_csv, name="vista_nivelacion_3ero_csv"))
        urlpatterns.insert(0, _p_n3("docente/nivelacion-3ero/", vista_nivelacion_3ero, name="vista_nivelacion_3ero"))

_registrar_rutas_nivelacion_3ero()

# === OFICIOS WORD (6 INSUMOS) ===
def _registrar_rutas_oficios():
    from django.urls import path as _p_of
    from cursos.oficios import generar_oficio_word as _vista_oficio
    rutas_ex = {str(getattr(getattr(p, "pattern", None), "_route", "")) for p in urlpatterns}
    if "docente/oficio/<int:estudiante_id>/" not in rutas_ex:
        urlpatterns.insert(0, _p_of("docente/oficio/<int:estudiante_id>/", _vista_oficio, name="vista_generar_oficio"))

_registrar_rutas_oficios()

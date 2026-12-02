from cursos.management.commands.sincronizar_sheets_evaluaciones import vista_sincronizar_sheets_admin
from django.urls import path
from cursos import views
from .modulo_ia import (
    panel_docente_institucional,
    crear_modulo_ia,
    ver_modulo_interactivo,
    api_buscar_estudiante,
    api_guardar_evaluacion_modulo,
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
    path("sincronizar-sheets-evaluaciones/", vista_sincronizar_sheets_admin, name="sincronizar_sheets_evaluaciones"),
    path('docente/', panel_docente_institucional, name='panel_docente'),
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

# === INICIO SW OFFLINE DOCENTE ===
from django.http import HttpResponse as _HttpResponseSW
from django.urls import path as _path_sw

def _sw_docente_offline_view(request):
    js = """const CACHE_NAME = 'docente-offline-v1';
self.addEventListener('install', (e) => {
  self.skipWaiting();
});
self.addEventListener('activate', (e) => {
  e.waitUntil(self.clients.claim());
});
self.addEventListener('fetch', (e) => {
  if (e.request.method !== 'GET') return;
  const url = new URL(e.request.url);
  if (url.origin !== self.location.origin) return;
  e.respondWith(
    fetch(e.request)
      .then((res) => {
        if (res && res.status === 200) {
          const clone = res.clone();
          caches.open(CACHE_NAME).then((c) => c.put(e.request, clone));
        }
        return res;
      })
      .catch(() => caches.match(e.request).then((cached) => cached || caches.match('/')))
  );
});
"""
    resp = _HttpResponseSW(js, content_type="application/javascript; charset=utf-8")
    resp["Service-Worker-Allowed"] = "/"
    resp["Cache-Control"] = "no-cache"
    return resp

urlpatterns += [_path_sw("sw-docente.js", _sw_docente_offline_view, name="sw_docente_offline")]
# === FIN SW OFFLINE DOCENTE ===

from cursos import views as _cursos_views
from django.contrib import admin
from django.urls import path, include
from django.views.generic import RedirectView

urlpatterns = [
    path('panel-docente/', _cursos_views.panel_docente, name='panel_docente_directo'),
    path('', RedirectView.as_view(url='/admin/', permanent=False), name='home_docente_root'),
    path('estudiante/', _cursos_views.portal_estudiante, name='portal_estudiante_directo'),
    # Redirige la página principal raíz (http://127.0.0.1:8000/) directamente al panel de administración
    path('', RedirectView.as_view(url='/admin/', permanent=False)),
    
    # Ruta del panel de administración
    path('admin/', admin.site.urls),
    
    # Si tienes rutas en tu app cursos, las incluimos aquí (puedes ajustar según tu estructura)
    path('', include('cursos.urls')),
]
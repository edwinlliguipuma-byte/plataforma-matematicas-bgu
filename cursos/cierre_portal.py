import os
from datetime import datetime, timedelta, timezone
from django.http import HttpResponse, JsonResponse

TZ_ECUADOR = timezone(timedelta(hours=-5))

# Medianoche de hoy: domingo 20 -> lunes 21 de diciembre de 2026, 00:00 (Ecuador UTC-5)
FECHA_CIERRE_DEFAULT = "2026-12-21T00:00:00-05:00"

PREFIJOS_ESTUDIANTE_HTML = (
    "/aula",
    "/curso/",
    "/modulo/",
    "/tarea/",
    "/evaluacion/",
    "/portal/",
    "/estudiante/",
)

PREFIJOS_ESTUDIANTE_API = (
    "/api/estudiante",
    "/api/evaluacion/",
    "/api/modulo/",
)

PREFIJOS_SIEMPRE_ABIERTOS = (
    "/docente",
    "/admin",
    "/static/",
    "/media/",
    "/sw-asistencia.js",
    "/api/sincronizar-asistencia/",
    "/sincronizar-sheets-evaluaciones/",
    "/favicon.ico",
    "/robots.txt",
)

HTML_PORTAL_CERRADO = (
    "<!DOCTYPE html>"
    '<html lang="es"><head><meta charset="utf-8">'
    '<meta name="viewport" content="width=device-width,initial-scale=1">'
    "<title>Plazo de Entrega Finalizado</title>"
    "<style>"
    "*{box-sizing:border-box;margin:0;padding:0}"
    "body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;"
    "background:#f4f7f5;color:#10231c;min-height:100vh;display:flex;"
    "align-items:center;justify-content:center;padding:20px}"
    ".card{background:#fff;max-width:460px;width:100%;border-radius:18px;"
    "padding:32px 26px;text-align:center;border:1px solid #e1eae5;"
    "border-top:5px solid #0b3d2e;box-shadow:0 12px 32px rgba(7,41,31,.08)}"
    ".badge{display:inline-block;background:#fdf6e2;color:#9a7112;"
    "border:1px solid #eab93b;border-radius:999px;padding:5px 14px;"
    "font-size:12px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;"
    "margin-bottom:16px}"
    ".icon{width:54px;height:54px;margin:0 auto 14px;border-radius:50%;"
    "background:#e6f4ef;color:#0b3d2e;display:flex;align-items:center;"
    "justify-content:center;font-size:24px;font-weight:700}"
    "h1{font-size:22px;font-weight:800;color:#0b3d2e;margin-bottom:12px;line-height:1.25}"
    "p{font-size:15px;line-height:1.58;color:#334e44;margin-bottom:12px}"
    ".note{background:#f2faf7;border-radius:12px;padding:12px 14px;"
    "font-size:13.5px;color:#15533f;margin:18px 0 20px}"
    ".foot{font-size:12.5px;color:#5a6e66;border-top:1px solid #e8efeb;padding-top:14px}"
    ".foot strong{color:#0b3d2e;display:block;margin-bottom:2px}"
    "</style></head><body>"
    '<main class="card">'
    '<div class="icon">&#128274;</div>'
    '<span class="badge">Periodo cerrado</span>'
    "<h1>Plazo de entrega finalizado</h1>"
    "<p>Estimado/a estudiante: el tiempo establecido para el env&iacute;o de tareas "
    "y evaluaciones ha concluido exitosamente.</p>"
    "<p>Gracias por tu esfuerzo, puntualidad y responsabilidad durante este periodo "
    "acad&eacute;mico.</p>"
    '<div class="note">Si tienes una situaci&oacute;n debidamente justificada, '
    "comun&iacute;cate directamente con tu docente de Matem&aacute;tica.</div>"
    '<div class="foot">'
    "<strong>Unidad Educativa T&eacute;cnica &ldquo;Dr. Enrique Noboa&rdquo;</strong>"
    "La Troncal &bull; MSc. Edwin Lliguipuma &bull; Matem&aacute;tica"
    "</div></main></body></html>"
)

_MSG_API_CERRADO = (
    "El plazo de entrega ha finalizado. La plataforma estudiantil se encuentra cerrada."
)


def _ahora_ecuador():
    return datetime.now(TZ_ECUADOR)


def _fecha_cierre():
    raw = (os.environ.get("PORTAL_ESTUDIANTE_CIERRE") or FECHA_CIERRE_DEFAULT).strip()
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=TZ_ECUADOR)
        return dt.astimezone(TZ_ECUADOR)
    except Exception:
        return datetime.fromisoformat(FECHA_CIERRE_DEFAULT)


def portal_estudiante_cerrado(ahora=None):
    modo = (os.environ.get("PORTAL_ESTUDIANTE_CERRADO") or "auto").strip().lower()
    if modo in ("1", "true", "si", "yes", "on"):
        return True
    if modo in ("0", "false", "no", "off"):
        return False
    ref = ahora if ahora is not None else _ahora_ecuador()
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=TZ_ECUADOR)
    return ref.astimezone(TZ_ECUADOR) >= _fecha_cierre()


def es_ruta_api_estudiante(ruta):
    r = (ruta or "").lower()
    return any(r == p or r.startswith(p) for p in PREFIJOS_ESTUDIANTE_API)


def es_ruta_estudiante(ruta):
    r = (ruta or "").lower()
    if any(r == p or r.startswith(p) for p in PREFIJOS_SIEMPRE_ABIERTOS):
        return False
    if r == "/aula" or r.startswith("/aula/"):
        return True
    for p in PREFIJOS_ESTUDIANTE_HTML:
        if p != "/aula" and r.startswith(p):
            return True
    return es_ruta_api_estudiante(r)


class CierrePortalEstudianteMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        ruta = request.path or ""
        if es_ruta_estudiante(ruta) and portal_estudiante_cerrado():
            if es_ruta_api_estudiante(ruta):
                resp = JsonResponse(
                    {"ok": False, "cerrado": True, "error": _MSG_API_CERRADO},
                    status=403,
                )
                resp["Cache-Control"] = "no-store"
                return resp

            es_escritura = request.method.upper() not in ("GET", "HEAD")
            resp = HttpResponse(
                HTML_PORTAL_CERRADO,
                content_type="text/html; charset=utf-8",
                status=403 if es_escritura else 503,
            )
            if es_escritura:
                resp["Cache-Control"] = "no-store"
            else:
                resp["Cache-Control"] = "public, max-age=120"
            return resp

        return self.get_response(request)

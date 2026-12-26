import re
import shutil
import py_compile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ARCHIVOS_MODIFICADOS = []

def rel(p: Path) -> str:
    try:
        return p.relative_to(ROOT).as_posix()
    except ValueError:
        return str(p)

def backup_once(p: Path) -> None:
    bak = p.with_name(p.name + ".bak_diseno")
    if not bak.exists():
        shutil.copy2(p, bak)

def write_utf8(p: Path, txt: str) -> None:
    backup_once(p)
    p.write_text(txt, encoding="utf-8", newline="\n")
    r = rel(p)
    if r not in ARCHIVOS_MODIFICADOS:
        ARCHIVOS_MODIFICADOS.append(r)

def step_settings():
    p = ROOT / "core_matematicas" / "settings.py"
    if not p.exists():
        print(f"[AVISO] No se encontro {rel(p)}")
        return
    orig = p.read_text(encoding="utf-8")
    txt = orig

    new_topmenu = '''"topmenu_links": [
        {"name": "📱 Control de Clase Offline", "url": "/docente/asistencia-offline/", "new_window": False},
        {"name": "📊 Panel Docente (Notas)", "url": "/docente/", "new_window": False},
        {"name": "📋 Sábana Trimestral", "url": "/docente/sabana-asistencia/", "new_window": False},
        {"name": "✨ Crear Módulo IA", "url": "/docente/crear-modulo-ia/", "new_window": False},
        {"name": "🎓 Aula Virtual", "url": "/aula/", "new_window": True},
    ],'''

    new_custom = '''"custom_links": {
        "cursos": [
            {
                "name": "📱 Control de Clase Offline",
                "url": "/docente/asistencia-offline/",
                "icon": "fas fa-mobile-alt",
            },
            {
                "name": "📋 Sábana Trimestral",
                "url": "/docente/sabana-asistencia/",
                "icon": "fas fa-table",
            },
            {
                "name": "📊 Panel Docente (Notas y Excel)",
                "url": "/docente/",
                "icon": "fas fa-chart-line",
            },
            {
                "name": "✨ Crear Módulo IA",
                "url": "/docente/crear-modulo-ia/",
                "icon": "fas fa-magic",
            },
            {
                "name": "📨 Centro de Esquelas",
                "url": "/docente/esquelas/",
                "icon": "fas fa-envelope-open-text",
            },
            {
                "name": "🎓 Aula Virtual Estudiantes",
                "url": "/aula/",
                "icon": "fas fa-graduation-cap",
                "new_window": True,
            },
        ]
    },'''

    txt, n1 = re.subn(r'"topmenu_links"\s*:\s*\[.*?\]\s*,', new_topmenu, txt, count=1, flags=re.DOTALL)
    txt, n2 = re.subn(r'"custom_links"\s*:\s*\{\s*"cursos"\s*:\s*\[.*?\]\s*\}\s*,', new_custom, txt, count=1, flags=re.DOTALL)

    if n1 != 1 or n2 != 1:
        print(f"[AVISO] settings.py: topmenu={n1}, custom_links={n2}. Revisa manualmente.")
        if n1 == 0 and n2 == 0:
            return

    write_utf8(p, txt)
    try:
        py_compile.compile(str(p), doraise=True)
        print(f"[OK] {rel(p)} actualizado y verificado.")
    except Exception as e:
        p.write_text(orig, encoding="utf-8", newline="\n")
        if rel(p) in ARCHIVOS_MODIFICADOS:
            ARCHIVOS_MODIFICADOS.remove(rel(p))
        raise RuntimeError(f"Error de sintaxis en settings.py (restaurado): {e}")

def step_urls():
    p = ROOT / "core_matematicas" / "urls.py"
    if not p.exists():
        print(f"[AVISO] No se encontro {rel(p)}")
        return
    orig = p.read_text(encoding="utf-8")
    pat = r'^[ \t]*path\(\s*[\'"]{2}\s*,\s*RedirectView\.as_view\(url=[\'"]/admin/[\'"]\s*,\s*permanent=False\)\s*\)\s*,\s*\r?\n?'
    txt, n = re.subn(pat, '', orig, count=1, flags=re.MULTILINE)
    if n == 0:
        print(f"[INFO] {rel(p)}: ruta raiz duplicada ya no estaba presente.")
        return
    write_utf8(p, txt)
    try:
        py_compile.compile(str(p), doraise=True)
        print(f"[OK] {rel(p)}: ruta duplicada eliminada y verificada.")
    except Exception as e:
        p.write_text(orig, encoding="utf-8", newline="\n")
        if rel(p) in ARCHIVOS_MODIFICADOS:
            ARCHIVOS_MODIFICADOS.remove(rel(p))
        raise RuntimeError(f"Error de sintaxis en urls.py (restaurado): {e}")

MENU_CSS_RULES = '''/* === AJUSTE CONTROL DE CLASE OFFLINE === */
@media (min-width: 992px) {
  .main-header .navbar-nav .nav-link {
    white-space: nowrap !important;
    font-size: 0.81rem !important;
    padding-left: 0.52rem !important;
    padding-right: 0.52rem !important;
    display: inline-flex !important;
    align-items: center !important;
    gap: 0.2rem;
  }
}
.main-sidebar .nav-sidebar .nav-item > .nav-link {
  padding: 0.42rem 0.62rem !important;
}
body:not(.sidebar-collapse) .main-sidebar .nav-sidebar .nav-link p,
.main-sidebar:hover .nav-sidebar .nav-link p {
  white-space: normal !important;
  overflow: visible !important;
  text-overflow: unset !important;
  line-height: 1.2 !important;
  font-size: 0.83rem !important;
  margin: 0 !important;
}
.main-sidebar .nav-sidebar .nav-link .nav-icon {
  margin-right: 0.25rem !important;
}
/* === FIN AJUSTE CONTROL DE CLASE OFFLINE === */'''

def step_admin_css_and_base():
    encontrado_css = False
    for css_p in ROOT.rglob("admin_pro.css"):
        parts = set(css_p.parts)
        if parts & {"venv", ".venv", ".git", "staticfiles", "__pycache__"}:
            continue
        if "cursos" in parts and "css" in parts:
            encontrado_css = True
            txt = css_p.read_text(encoding="utf-8")
            marker = r"/\* === AJUSTE CONTROL DE CLASE OFFLINE === \*/.*?/\* === FIN AJUSTE CONTROL DE CLASE OFFLINE === \*/"
            if re.search(marker, txt, flags=re.DOTALL):
                txt = re.sub(marker, MENU_CSS_RULES, txt, count=1, flags=re.DOTALL)
            else:
                txt = txt.rstrip() + "\n\n" + MENU_CSS_RULES + "\n"
            write_utf8(css_p, txt)
            print(f"[OK] {rel(css_p)} actualizado con reglas de menu.")
    if not encontrado_css:
        print("[INFO] No se encontro cursos/css/admin_pro.css (se aplicara via templates).")

    base_p = ROOT / "templates" / "admin" / "base_site.html"
    if not base_p.exists():
        return
    txt = base_p.read_text(encoding="utf-8")
    style_tag = '<style id="fix-menu-control-clase">\n' + MENU_CSS_RULES + '\n</style>'
    tag_pat = r'<style id="fix-menu-control-clase">.*?</style>'
    if re.search(tag_pat, txt, flags=re.DOTALL):
        txt = re.sub(tag_pat, style_tag, txt, count=1, flags=re.DOTALL)
        write_utf8(base_p, txt)
        print(f"[OK] {rel(base_p)} estilo de menu actualizado.")
        return

    inyectado = False
    m = re.search(r'(\{%\s*block\s+extrastyle\s*%\})(.*?)(\{%\s*endblock(?:\s+extrastyle)?\s*%\})', txt, flags=re.DOTALL)
    if m and "{% block" not in m.group(2):
        nuevo_bloque = m.group(1) + m.group(2) + "\n" + style_tag + "\n" + m.group(3)
        txt = txt[:m.start()] + nuevo_bloque + txt[m.end():]
        inyectado = True
    elif not re.search(r'\{%\s*block\s+extrastyle\s*%\}', txt) and re.search(r'\{%\s*extends\s+', txt):
        txt = txt.rstrip() + "\n{% block extrastyle %}{{ block.super }}\n" + style_tag + "\n{% endblock %}\n"
        inyectado = True

    if inyectado:
        write_utf8(base_p, txt)
        print(f"[OK] {rel(base_p)} actualizado (evita cache antiguo en Render).")
    else:
        print(f"[INFO] {rel(base_p)}: se dejo intacto por estructura de bloques compleja.")

def step_panel_docente_label():
    p = ROOT / "cursos" / "templates" / "cursos" / "panel_docente.html"
    if not p.exists():
        return
    txt = p.read_text(encoding="utf-8")
    nuevo = txt.replace(">📋 Sábana Asistencia</a>", ">📋 Sábana Trimestral</a>")
    if nuevo != txt:
        write_utf8(p, nuevo)
        print(f"[OK] {rel(p)}: etiqueta unificada a '📋 Sábana Trimestral'.")

INDEX_HTML = r'''{% extends "admin/base_site.html" %}
{% load i18n static log %}
{% block extrastyle %}{{ block.super }}
<style>
  body.dashboard .main-sidebar, body.dashboard .main-footer, body.dashboard #content-related, body.dashboard .content-header { display: none !important; }
  body.dashboard .content-wrapper { margin-left: 0 !important; background: #f1f5f9 !important; min-height: calc(100vh - 57px) !important; }
  body.dashboard .main-header { margin-left: 0 !important; background: #ffffff !important; border-bottom: 1px solid #e2e8f0 !important; box-shadow: 0 1px 6px rgba(15,23,42,0.04) !important; }
  body.dashboard .main-header [data-widget="pushmenu"] { display: none !important; }
  body.dashboard .main-header .nav-link { font-family: "Inter", sans-serif !important; font-weight: 600 !important; color: #334155 !important; }
  @media (min-width: 992px) {
    body.dashboard .main-header .navbar-nav .nav-link {
      white-space: nowrap !important;
      font-size: 0.81rem !important;
      padding-left: 0.52rem !important;
      padding-right: 0.52rem !important;
    }
  }
  .pro-shell { max-width: 1320px; margin: 0 auto; padding: 24px 20px 44px; font-family: "Inter", -apple-system, BlinkMacSystemFont, sans-serif; color: #0f172a; }
  .pro-topbar { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 16px; margin-bottom: 22px; }
  .pro-brand-kicker { display: inline-flex; align-items: center; gap: 6px; font-size: 11px; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase; color: #0369a1; background: #e0f2fe; border: 1px solid #bae6fd; padding: 5px 12px; border-radius: 999px; margin-bottom: 8px; }
  .pro-title { font-family: "Plus Jakarta Sans", sans-serif; font-size: 26px; font-weight: 800; color: #0f172a; margin: 0 0 4px; letter-spacing: -0.025em; }
  .pro-subtitle { font-size: 14px; color: #64748b; margin: 0; }
  .pro-drawer-trigger { background: #0f172a; color: #ffffff; border: 1px solid #1e293b; border-radius: 12px; padding: 11px 18px; font-size: 13.5px; font-weight: 600; cursor: pointer; display: inline-flex; align-items: center; gap: 10px; box-shadow: 0 6px 18px rgba(15, 23, 42, 0.14); transition: all 0.2s ease; }
  .pro-drawer-trigger:hover { background: #0e7490; border-color: #0e7490; transform: translateY(-1px); }
  .flagship-card { background: linear-gradient(135deg, #020617 0%, #0f172a 48%, #0e7490 100%); border: 1px solid rgba(56, 189, 248, 0.38); border-radius: 22px; padding: 28px 32px; color: #ffffff; display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 22px; text-decoration: none !important; box-shadow: 0 20px 42px -10px rgba(8, 145, 178, 0.42); margin-bottom: 26px; position: relative; overflow: hidden; transition: transform 0.22s ease, box-shadow 0.22s ease; }
  .flagship-card::after { content: ""; position: absolute; right: -70px; top: -70px; width: 240px; height: 240px; background: radial-gradient(circle, rgba(34, 211, 238, 0.22) 0%, rgba(34, 211, 238, 0) 70%); pointer-events: none; }
  .flagship-card:hover { transform: translateY(-3px); box-shadow: 0 26px 48px -10px rgba(8, 145, 178, 0.55); }
  .flagship-left { display: flex; align-items: center; gap: 22px; flex: 1; min-width: 280px; position: relative; z-index: 1; }
  .flagship-icon { width: 78px; height: 78px; border-radius: 22px; background: rgba(14, 165, 233, 0.16); border: 1px solid rgba(103, 232, 249, 0.38); display: flex; align-items: center; justify-content: center; flex-shrink: 0; font-size: 38px; box-shadow: inset 0 1px 0 rgba(255,255,255,0.22), 0 8px 22px rgba(2,6,23,0.45); }
  .flagship-pill { display: inline-flex; align-items: center; gap: 6px; background: rgba(16, 185, 129, 0.2); border: 1px solid rgba(52, 211, 153, 0.45); color: #a7f3d0; font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em; padding: 3px 11px; border-radius: 999px; margin-bottom: 8px; }
  .flagship-card h2 { font-family: "Plus Jakarta Sans", sans-serif; font-size: 25px; font-weight: 800; color: #ffffff !important; margin: 0 0 6px; letter-spacing: -0.02em; }
  .flagship-card p { font-size: 13.5px; color: #cbd5e1; margin: 0; line-height: 1.48; max-width: 680px; }
  .flagship-chips { display: flex; flex-wrap: wrap; gap: 7px; margin-top: 12px; }
  .flagship-chip { font-size: 11.5px; font-weight: 700; color: #e0f2fe; background: rgba(15, 23, 42, 0.55); border: 1px solid rgba(125, 211, 252, 0.35); padding: 4px 10px; border-radius: 999px; }
  .flagship-cta { position: relative; z-index: 1; background: #ffffff; color: #0f172a; font-family: "Plus Jakarta Sans", sans-serif; font-size: 14px; font-weight: 800; padding: 14px 24px; border-radius: 14px; display: inline-flex; align-items: center; gap: 8px; box-shadow: 0 10px 24px rgba(0,0,0,0.28); flex-shrink: 0; transition: background 0.2s ease; }
  .flagship-card:hover .flagship-cta { background: #ecfeff; color: #0e7490; }
  .sec-label { font-family: "Plus Jakarta Sans", sans-serif; font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.08em; color: #64748b; margin: 0 0 14px 2px; }
  .pro-grid { display: grid; grid-template-columns: 1fr; gap: 16px; }
  @media (min-width: 640px) { .pro-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
  @media (min-width: 992px) { .pro-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 18px; } }
  .pro-card { background: #ffffff; border: 1px solid #e2e8f0; border-radius: 16px; padding: 20px 22px; display: flex; flex-direction: column; justify-content: space-between; text-decoration: none !important; color: #0f172a !important; box-shadow: 0 4px 16px rgba(15, 23, 42, 0.04); transition: transform 0.2s ease, box-shadow 0.2s ease, border-color 0.2s ease; }
  .pro-card-featured { border: 1.5px solid #93c5fd; background: linear-gradient(180deg, #ffffff 0%, #f8fbff 100%); }
  .pro-card:hover { transform: translateY(-4px); box-shadow: 0 14px 28px rgba(15, 23, 42, 0.09); border-color: #38bdf8; }
  .pro-card-top { display: flex; align-items: center; justify-content: space-between; margin-bottom: 14px; }
  .pro-ico-box { width: 50px; height: 50px; border-radius: 14px; display: flex; align-items: center; justify-content: center; background: var(--bg, #eff6ff); font-size: 25px; line-height: 1; border: 1px solid rgba(15, 23, 42, 0.05); }
  .pro-tag { font-size: 11px; font-weight: 700; padding: 4px 10px; border-radius: 999px; background: #f8fafc; color: #475569; border: 1px solid #e2e8f0; white-space: nowrap; }
  .pro-card h3 { font-family: "Plus Jakarta Sans", sans-serif; font-size: 16.5px; font-weight: 800; color: #0f172a; margin: 0 0 6px; }
  .pro-card p { font-size: 13px; color: #64748b; margin: 0 0 16px; line-height: 1.45; }
  .pro-card-foot { display: flex; align-items: center; justify-content: space-between; font-size: 13px; font-weight: 700; color: #0369a1; padding-top: 12px; border-top: 1px solid #f1f5f9; }
  .b-backdrop { position: fixed; inset: 0; background: rgba(15, 23, 42, 0.48); opacity: 0; pointer-events: none; transition: opacity 0.25s ease; z-index: 9998; }
  .b-backdrop.open { opacity: 1; pointer-events: auto; }
  .b-drawer { position: fixed; top: 0; right: 0; width: 400px; max-width: 92vw; height: 100vh; background: #ffffff; box-shadow: -16px 0 40px rgba(15, 23, 42, 0.18); transform: translateX(102%); transition: transform 0.28s cubic-bezier(0.22, 1, 0.36, 1); z-index: 9999; display: flex; flex-direction: column; font-family: "Inter", sans-serif; }
  .b-drawer.open { transform: translateX(0); }
  .b-head { padding: 20px 24px; background: #0f172a; color: #ffffff; display: flex; align-items: center; justify-content: space-between; }
  .b-head h3 { font-family: "Plus Jakarta Sans", sans-serif; margin: 0; font-size: 16px; font-weight: 700; color: #ffffff !important; }
  .b-close { background: rgba(255,255,255,0.12); border: none; color: #ffffff; width: 34px; height: 34px; border-radius: 10px; font-size: 18px; cursor: pointer; }
  .b-body { padding: 20px 24px; overflow-y: auto; flex: 1; }
  .b-search { width: 100%; box-sizing: border-box; padding: 10px 14px; border: 1px solid #cbd5e1; border-radius: 10px; font-size: 13px; margin-bottom: 18px; outline: none; }
  .b-search:focus { border-color: #0284c7; box-shadow: 0 0 0 3px rgba(2,132,199,0.14); }
  .b-sec { font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.07em; color: #64748b; margin: 14px 0 8px; }
  .b-row { display: flex; align-items: center; justify-content: space-between; padding: 10px 12px; border-radius: 10px; border: 1px solid #f1f5f9; background: #f8fafc; margin-bottom: 6px; gap: 8px; }
  .b-row a.b-name { font-size: 13px; font-weight: 600; color: #1e293b; text-decoration: none; }
  .b-row a.b-name:hover { color: #0284c7; }
  .b-row a.b-plus, .b-row span.b-plus { font-size: 11px; font-weight: 600; color: #0369a1; background: #e0f2fe; padding: 4px 9px; border-radius: 6px; text-decoration: none; white-space: nowrap; }
  .b-log { list-style: none; padding: 0; margin: 0; }
  .b-log li { font-size: 12px; color: #475569; padding: 8px 0; border-bottom: 1px solid #f1f5f9; }
</style>
{% endblock %}
{% block content %}
<div class="pro-shell">
  <div class="pro-topbar">
    <div>
      <div class="pro-brand-kicker">U.E.T. &ldquo;Dr. Enrique Noboa&rdquo; &bull; Matem&aacute;tica BGU</div>
      <h1 class="pro-title">Centro de Operaciones Docente</h1>
      <p class="pro-subtitle">Accede en un clic a <strong>Control de Clase Offline</strong> y tus herramientas diarias. Las tablas secundarias est&aacute;n en el men&uacute; lateral.</p>
    </div>
    <button type="button" class="pro-drawer-trigger" id="proOpenDrawer">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><line x1="3" y1="6" x2="21" y2="6"/><line x1="3" y1="12" x2="21" y2="12"/><line x1="3" y1="18" x2="21" y2="18"/></svg>
      <span>Otras Tablas y Opciones</span>
    </button>
  </div>

  <a href="/docente/asistencia-offline/" id="flagshipControlLink" class="flagship-card">
    <div class="flagship-left">
      <div class="flagship-icon" aria-hidden="true">&#128241;</div>
      <div>
        <span class="flagship-pill">&#128994; Acceso Principal &bull; Msc. Edwin Lliguipuma</span>
        <h2>Control de Clase Offline</h2>
        <p>Toma asistencia diaria (P, A, J, F y FG con Esquela de Fuga), pizarra multi-nota, deberes, talleres individuales y grupales por parcial con sincronizaci&oacute;n autom&aacute;tica a la s&aacute;bana.</p>
        <div class="flagship-chips">
          <span class="flagship-chip">&#128203; Asistencia</span>
          <span class="flagship-chip">&#9999;&#65039; Pizarra</span>
          <span class="flagship-chip">&#128218; Deberes</span>
          <span class="flagship-chip">&#128221; T. Individual</span>
          <span class="flagship-chip">&#128101; T. Grupal</span>
        </div>
      </div>
    </div>
    <span class="flagship-cta">Abrir Control de Clase &rarr;</span>
  </a>

  <div class="sec-label">Accesos R&aacute;pidos de Uso Diario</div>
  <div class="pro-grid" id="proCardsGrid"></div>
</div>

<div class="b-backdrop" id="proBackdrop"></div>
<aside class="b-drawer" id="proDrawer" aria-label="Otras Tablas y Opciones">
  <div class="b-head">
    <h3>Tablas y Configuraci&oacute;n</h3>
    <button type="button" class="b-close" id="proCloseDrawer">&times;</button>
  </div>
  <div class="b-body">
    <input type="text" class="b-search" id="proDrawerSearch" placeholder="Buscar tabla, usuarios o reporte...">
    <div class="b-sec">Herramientas Principales</div>
    <div id="proExtraNav"></div>
    {% for app in app_list %}
    <div class="b-sec">{{ app.name }}</div>
      {% for model in app.models %}
      <div class="b-row js-brow" data-name="{{ model.name|lower }}">
        {% if model.admin_url %}<a href="{{ model.admin_url }}" class="b-name">{{ model.name }}</a>{% else %}<span class="b-name">{{ model.name }}</span>{% endif %}
        {% if model.add_url %}<a href="{{ model.add_url }}" class="b-plus">+ A&ntilde;adir</a>{% endif %}
      </div>
      {% endfor %}
    {% endfor %}
    <div class="b-sec">Acciones Recientes</div>
    {% get_admin_log 6 as admin_log for_user user %}
    {% if admin_log %}
    <ul class="b-log">
      {% for entry in admin_log %}
      <li><strong>{{ entry.object_repr }}</strong> &mdash; {{ entry.content_type }}</li>
      {% endfor %}
    </ul>
    {% else %}
    <p style="font-size:12px;color:#94a3b8;">Sin movimientos recientes.</p>
    {% endif %}
  </div>
</aside>

<script>
(function(){
  var navLinks = Array.from(document.querySelectorAll(".b-name, .main-header a[href], nav a[href]"));
  function findExactHref(keywords, fallback){
    for (var j = 0; j < keywords.length; j++){
      for (var i = 0; i < navLinks.length; i++){
        var t = navLinks[i].textContent.trim().toLowerCase();
        if (t.indexOf(keywords[j]) !== -1) return navLinks[i].getAttribute("href");
      }
    }
    return fallback;
  }
  var cards = [
    { featured: true, emoji: "📊", title: "Panel Docente (Notas)", tag: "Control Integral", desc: "Notas, cuadernos sellados, asistencia ponderada, pizarra, evaluaciones y Excel de los 10 paralelos.", href: "/docente/", bg: "#eff6ff" },
    { emoji: "📋", title: "Sábana Trimestral", tag: "Reporte General", desc: "Resumen consolidado de asistencia, pizarra, deberes y talleres por curso y trimestre.", href: "/docente/sabana-asistencia/", bg: "#ecfeff" },
    { emoji: "🎓", title: "Mis 10 Cursos BGU", tag: "Enlaces Fijos", desc: "Abrir portales de estudiantes y copiar enlaces directos para compartir por WhatsApp.", href: findExactHref(["cursos bgu", "curso"], "/admin/cursos/cursobgu/"), bg: "#eff6ff" },
    { emoji: "📈", title: "Promedios Trimestrales", tag: "I, II y III Trim.", desc: "Cargar promedios oficiales de Matemática (10 cursos BGU) para el Panel del Estudiante.", href: "/docente/promedios-trimestrales/", bg: "#ecfdf5" },
    { emoji: "✨", title: "Crear Módulo IA", tag: "Generador", desc: "Crear nuevas clases y evaluaciones interactivas asistidas por inteligencia artificial.", href: "/docente/crear-modulo-ia/", bg: "#f5f3ff" },
    { emoji: "🔒", title: "Módulos Interactivos IA", tag: "Semáforo", desc: "Activar o poner candado (Próximamente) y replicar módulos a los 10 paralelos.", href: findExactHref(["módulos interactivos", "modulos interactivos"], "/admin/cursos/modulointeractivo/"), bg: "#fdf2f8" },
    { emoji: "✍️", title: "Sello y Firma", tag: "Cuaderno", desc: "Gestionar muestras de sello, firma, deberes y talleres del trimestre actual.", href: findExactHref(["muestras de sello", "sello y firma"], "/admin/cursos/muestrasellofirma/"), bg: "#fffbeb" },
    { emoji: "📨", title: "Centro de Esquelas", tag: "Notificaciones", desc: "Revisar incumplimientos, fugas registradas e imprimir esquelas oficiales para el Tutor.", href: "/docente/esquelas/", bg: "#fff1f2" },
    { emoji: "💻", title: "Aula Virtual", tag: "Vista Alumno", desc: "Comprobar cómo visualizan los estudiantes sus módulos interactivos y notas.", href: "/aula/", bg: "#f0f9ff" }
  ];
  var grid = document.getElementById("proCardsGrid");
  cards.forEach(function(c){
    var el = document.createElement("a");
    el.className = "pro-card" + (c.featured ? " pro-card-featured" : "");
    el.href = c.href;
    el.innerHTML =
      "<div>" +
        "<div class=\"pro-card-top\">" +
          "<div class=\"pro-ico-box\" style=\"--bg:" + c.bg + "\">" + c.emoji + "</div>" +
          "<span class=\"pro-tag\">" + c.tag + "</span>" +
        "</div>" +
        "<h3>" + c.title + "</h3>" +
        "<p>" + c.desc + "</p>" +
      "</div>" +
      "<div class=\"pro-card-foot\"><span>Ingresar</span><span>&rarr;</span></div>";
    grid.appendChild(el);
  });

  var extraBox = document.getElementById("proExtraNav");
  if (extraBox){
    var extras = [
      { label: "📱 Control de Clase Offline", href: "/docente/asistencia-offline/", tag: "Principal" },
      { label: "📋 Sábana Trimestral", href: "/docente/sabana-asistencia/", tag: "Reporte" },
      { label: "📊 Panel Docente (Notas)", href: "/docente/", tag: "Notas" },
      { label: "📨 Centro de Esquelas", href: "/docente/esquelas/", tag: "Esquelas" }
    ];
    extras.forEach(function(it){
      var row = document.createElement("div");
      row.className = "b-row";
      row.innerHTML = "<a href=\"" + it.href + "\" class=\"b-name\">" + it.label + "</a><span class=\"b-plus\">" + it.tag + "</span>";
      extraBox.appendChild(row);
    });
  }

  var dr = document.getElementById("proDrawer");
  var bg = document.getElementById("proBackdrop");
  var op = document.getElementById("proOpenDrawer");
  var cl = document.getElementById("proCloseDrawer");
  function toggleDr(st){ dr.classList.toggle("open", st); bg.classList.toggle("open", st); }
  if (op) op.addEventListener("click", function(){ toggleDr(true); });
  if (cl) cl.addEventListener("click", function(){ toggleDr(false); });
  if (bg) bg.addEventListener("click", function(){ toggleDr(false); });
  document.addEventListener("keydown", function(e){ if (e.key === "Escape") toggleDr(false); });
  var srch = document.getElementById("proDrawerSearch");
  if (srch) srch.addEventListener("input", function(){
    var q = srch.value.trim().toLowerCase();
    document.querySelectorAll(".js-brow").forEach(function(r){
      r.style.display = (!q || r.dataset.name.indexOf(q) !== -1) ? "flex" : "none";
    });
  });
})();
</script>
{% endblock %}
'''

def step_admin_index():
    p = ROOT / "templates" / "admin" / "index.html"
    if not p.exists():
        print(f"[AVISO] No se encontro {rel(p)}")
        return
    write_utf8(p, INDEX_HTML)
    print(f"[OK] {rel(p)} rediseñado con '📱 Control de Clase Offline' como principal.")

NEW_OFFLINE_STYLE = '''<style>
  html, body { max-width: 100vw; overflow-x: hidden; -webkit-text-size-adjust: 100%; font-size: 16px; }
  html, body, input, select, textarea, button { touch-action: manipulation; }
  button { min-height: 44px; }
  select, input[type="text"], input[type="date"], input[type="number"] { min-height: 42px; transition: none !important; }
  .tab-btn { min-height: 52px; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px; line-height: 1.05; }
  .asist-grid { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 0.45rem; }
  .asist-grid > button:nth-child(1),
  .asist-grid > button:nth-child(2),
  .asist-grid > button:nth-child(3) { grid-column: span 2 / span 2; }
  .asist-grid > button:nth-child(4),
  .asist-grid > button:nth-child(5) { grid-column: span 3 / span 3; }
  @media (min-width: 640px) {
    .asist-grid { grid-template-columns: repeat(5, minmax(0, 1fr)); }
    .asist-grid > button:nth-child(n) { grid-column: auto; }
  }
  .btn-touch-lg { min-height: 50px; display: inline-flex; flex-direction: column; align-items: center; justify-content: center; line-height: 1.1; }
  .nom-1fila { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  @media (max-width: 768px) {
    [class*="backdrop-blur"] { -webkit-backdrop-filter: none !important; backdrop-filter: none !important; }
  }
  @media (min-width: 1024px) {
    .ctrl-grid { grid-template-columns: minmax(290px, 2.3fr) minmax(165px, 1.05fr) minmax(125px, 0.85fr) minmax(165px, 1fr) !important; gap: 0.65rem !important; }
    .tab-btn { flex-direction: row !important; gap: 0.45rem !important; min-height: 44px !important; font-size: 0.85rem !important; }
    .pc-row { display: flex !important; align-items: center !important; justify-content: space-between !important; gap: 1rem !important; }
    .pc-info { flex: 1 1 auto !important; min-width: 0 !important; display: flex !important; align-items: center !important; justify-content: space-between !important; gap: 0.75rem !important; }
    .pc-actions { flex: 0 0 auto !important; margin-top: 0 !important; padding-top: 0 !important; border-top: none !important; }
    .asist-grid { grid-template-columns: repeat(5, minmax(66px, 76px)) !important; gap: 0.35rem !important; }
    .deb-grid { grid-template-columns: repeat(6, minmax(54px, 60px)) !important; gap: 0.35rem !important; }
    .ti-grid { grid-template-columns: repeat(4, minmax(76px, 88px)) !important; gap: 0.35rem !important; }
    .btn-touch-lg { min-height: 42px !important; padding: 0.2rem 0.35rem !important; }
    .piz-actions-wrap { display: flex !important; align-items: center !important; gap: 0.5rem !important; flex-wrap: nowrap !important; }
    .piz-quick-grid { display: grid !important; grid-template-columns: repeat(7, 38px) !important; gap: 0.28rem !important; }
    .piz-quick-grid button { min-height: 38px !important; height: 38px !important; padding: 0 !important; font-size: 0.85rem !important; }
    .piz-input-wrap { margin-top: 0 !important; width: 162px !important; flex-shrink: 0 !important; }
    .piz-input-wrap input, .piz-input-wrap button { min-height: 38px !important; height: 38px !important; }
    .tg-grid { display: grid !important; grid-template-columns: repeat(2, minmax(0, 1fr)) !important; gap: 0.75rem !important; }
  }
</style>'''

NEW_RENDER_BLOCK = r'''  const etiqAsist = {
    'P': { txt: 'Presente', badge: 'bg-emerald-950 text-emerald-300 border-emerald-600' },
    'A': { txt: 'Atraso', badge: 'bg-amber-950 text-amber-300 border-amber-600' },
    'J': { txt: 'Justif.', badge: 'bg-blue-950 text-blue-300 border-blue-600' },
    'F': { txt: 'Falta', badge: 'bg-red-950 text-red-300 border-red-600' },
    'FG': { txt: 'FUGA', badge: 'bg-rose-950 text-rose-200 border-rose-500 animate-pulse' },
  };

  if (modoActual === 'asistencia') {
    const cnt = { P: 0, A: 0, J: 0, F: 0, FG: 0 };
    curso.estudiantes.forEach(e => {
      const st = (colaAsistencia[`${e.id}_${fecha}`] || {}).estado;
      if (st && st in cnt) cnt[st]++;
    });
    const resEl = document.getElementById('resumenAsistPC');
    if (resEl) {
      resEl.innerHTML =
        `<span class="px-1.5 py-0.5 rounded bg-emerald-950 text-emerald-300 border border-emerald-700">P:${cnt.P}</span>` +
        `<span class="px-1.5 py-0.5 rounded bg-amber-950 text-amber-300 border border-amber-700">A:${cnt.A}</span>` +
        `<span class="px-1.5 py-0.5 rounded bg-blue-950 text-blue-300 border border-blue-700">J:${cnt.J}</span>` +
        `<span class="px-1.5 py-0.5 rounded bg-red-950 text-red-300 border border-red-700">F:${cnt.F}</span>` +
        `<span class="px-1.5 py-0.5 rounded bg-rose-950 text-rose-200 border border-rose-600">FG:${cnt.FG}</span>`;
    }
  }

  curso.estudiantes.forEach((est, idx) => {
    if (filtro && !est.nombre.toLowerCase().includes(filtro) && !String(est.cedula || '').includes(filtro)) return;
    const card = document.createElement('div');
    card.className = 'pc-card bg-slate-900 border border-slate-800 hover:border-slate-700 rounded-2xl p-3 lg:px-4 lg:py-2.5 transition-colors';

    if (modoActual === 'asistencia') {
      const actual = (colaAsistencia[`${est.id}_${fecha}`] || {}).estado || '';
      const infoB = etiqAsist[actual];
      const botones = [
        { cod: 'P', sub: 'Pres.', color: 'bg-emerald-600 text-white border-emerald-300' },
        { cod: 'A', sub: 'Atraso', color: 'bg-amber-500 text-slate-950 border-amber-300' },
        { cod: 'J', sub: 'Just.', color: 'bg-blue-600 text-white border-blue-300' },
        { cod: 'F', sub: 'Falta', color: 'bg-red-600 text-white border-red-300' },
        { cod: 'FG', sub: 'Fuga', color: 'bg-rose-600 text-white border-rose-300' },
      ].map(b => `<button type="button" onclick="setAsistencia(${est.id}, '${b.cod}')" class="btn-touch-lg rounded-xl border text-center cursor-pointer ${actual === b.cod ? b.color + ' font-black shadow-lg' : 'bg-slate-950 text-slate-200 border-slate-700 hover:bg-slate-800'}"><div class="text-sm lg:text-[13px] font-black">${b.cod}</div><div class="text-[10px] opacity-85 mt-0.5">${b.sub}</div></button>`).join('');
      const fugaHtml = actual === 'FG'
        ? `<div class="mt-2.5 p-2.5 rounded-xl bg-rose-950/60 border border-rose-600/80 space-y-2">
            <div class="flex flex-wrap items-center justify-between gap-1"><span class="text-xs font-black text-rose-200">&#128680; ESQUELA ACTIVADA POR FUGA</span><span class="text-[10px] text-rose-300">${est.telefono ? 'Rep: ' + escHtml(est.telefono) : 'Enviar al Tutor'}</span></div>
            <div class="grid grid-cols-2 gap-2">
              <a href="${construirUrlWhatsappFuga(est, curso.nombre, fecha)}" target="_blank" onclick="marcarEsquelaEnviada(${est.id})" class="text-center bg-emerald-600 hover:bg-emerald-500 text-white font-extrabold py-2 px-2 rounded-xl text-xs shadow">&#128242; Enviar WhatsApp</a>
              <a href="/docente/esquela/imprimir/${est.id}/" target="_blank" onclick="marcarEsquelaEnviada(${est.id})" class="text-center bg-slate-800 hover:bg-slate-700 text-white font-bold py-2 px-2 rounded-xl text-xs border border-slate-600">&#128424; Esquela Oficial</a>
            </div></div>` : '';
      card.innerHTML = `<div class="pc-row"><div class="pc-info min-w-0 flex-1 flex items-center justify-between gap-2"><div class="min-w-0 flex-1"><p class="text-sm sm:text-base lg:text-[15px] font-black text-white nom-1fila" title="${escHtml(est.nombre)}">${idx + 1}. ${escHtml(est.nombre)}</p><p class="hidden sm:block text-[11px] font-mono text-slate-400 leading-tight">${escHtml(est.cedula)}</p></div>${infoB ? `<span class="px-2 py-0.5 rounded-full border text-[11px] font-black shrink-0 ${infoB.badge}">${infoB.txt}</span>` : '<span class="text-[11px] text-slate-500 shrink-0">--</span>'}</div><div class="pc-actions asist-grid mt-2.5 pt-2 border-t border-slate-800/80 lg:mt-0 lg:pt-0 lg:border-t-0">${botones}</div></div>${fugaHtml}`;
    } else if (modoActual === 'pizarra') {
      const regP = colaPizarra[`${est.id}_${fecha}`];
      const notas = regP ? regP.notas : [];
      const prom = notas.length ? (notas.reduce((a, b) => a + b, 0) / notas.length).toFixed(2) : null;
      const chips = notas.map((n, i) => `<button type="button" onclick="quitarNotaPizarra(${est.id}, ${i})" class="px-2 py-0.5 rounded-lg bg-amber-950 text-amber-200 border border-amber-600 text-xs font-extrabold cursor-pointer" style="min-height:30px;">${n} &times;</button>`).join('');
      const btnsN = [10, 9, 8, 7, 6, 5, 2].map(n => `<button type="button" onclick="agregarNotaPizarra(${est.id}, ${n})" class="py-2 lg:py-0 rounded-xl bg-slate-950 hover:bg-amber-500 hover:text-slate-950 border border-slate-700 text-sm font-black text-slate-100 cursor-pointer">${n}</button>`).join('');
      card.innerHTML = `<div class="pc-row"><div class="pc-info flex items-start lg:items-center justify-between gap-2 min-w-0 flex-1"><div class="min-w-0 flex-1"><p class="text-sm sm:text-base lg:text-[15px] font-black text-white nom-1fila" title="${escHtml(est.nombre)}">${idx + 1}. ${escHtml(est.nombre)}</p><div class="flex flex-wrap items-center gap-1.5 mt-1">${chips || '<span class="text-[11px] text-slate-500">Sin notas hoy</span>'}</div></div>${prom !== null ? `<span class="px-2.5 py-1 rounded-full bg-emerald-950 text-emerald-300 border border-emerald-600 text-xs font-black shrink-0">${prom}</span>` : ''}</div><div class="pc-actions piz-actions-wrap mt-2.5 pt-2 border-t border-slate-800/80 lg:mt-0 lg:pt-0 lg:border-t-0"><div class="piz-quick-grid grid grid-cols-4 sm:grid-cols-7 gap-1.5">${btnsN}</div><div class="piz-input-wrap flex items-center gap-2 mt-2 lg:mt-0"><input type="number" inputmode="decimal" id="inpNota_${est.id}" step="0.1" min="0" max="10" placeholder="0-10" onkeydown="if(event.key==='Enter'){ event.preventDefault(); agregarNotaDigitada(${est.id}); }" class="flex-1 lg:w-20 min-w-0 px-2.5 py-1.5 lg:py-0 rounded-xl bg-slate-950 border border-amber-700/70 text-sm font-bold text-white text-center focus:border-amber-400 focus:outline-none"><button type="button" onclick="agregarNotaDigitada(${est.id})" class="px-5 lg:px-3.5 py-1.5 lg:py-0 rounded-xl bg-amber-400 hover:bg-amber-300 text-slate-950 font-black text-sm cursor-pointer border-2 border-yellow-200 shrink-0">OK</button></div></div></div>`;
    } else if (modoActual === 'deberes') {
      const actual = (colaDeberes[`${est.id}_${infoDeb.clave}`] || {}).letra || '';
      const btns = ORDEN_DEBERES.map(l => `<button type="button" onclick="setDeber(${est.id}, '${l}')" class="btn-touch-lg rounded-xl border text-center cursor-pointer ${actual === l ? CLS_DEBER_ACT[l] + ' font-black shadow-lg' : 'bg-slate-950 text-slate-200 border-slate-700 hover:bg-slate-800'}"><div class="text-sm lg:text-[13px] font-black">${l}</div><div class="text-[10px] opacity-85 mt-0.5">${ESCALA_DEBERES[l]}</div></button>`).join('');
      card.innerHTML = `<div class="pc-row"><div class="pc-info flex items-center justify-between gap-2 min-w-0 flex-1"><p class="text-sm sm:text-base lg:text-[15px] font-black text-white nom-1fila flex-1 min-w-0" title="${escHtml(est.nombre)}">${idx + 1}. ${escHtml(est.nombre)}</p><span class="px-2 py-0.5 rounded-full text-[11px] font-black shrink-0 ${actual ? 'bg-indigo-950 text-indigo-200 border border-indigo-500' : 'text-slate-500'}">${actual ? `${actual} (${ESCALA_DEBERES[actual]})` : '--'}</span></div><div class="pc-actions deb-grid grid grid-cols-6 gap-1.5 mt-2.5 pt-2 border-t border-slate-800/80 lg:mt-0 lg:pt-0 lg:border-t-0">${btns}</div></div>`;
    } else if (modoActual === 'taller_ind') {
      const actual = (colaTI[`${est.id}_${infoTI.clave}`] || {}).estado || '';
      const btns = DEFS_TI.map(b => `<button type="button" onclick="setTallerInd(${est.id}, '${b.cod}')" class="btn-touch-lg rounded-xl border text-center cursor-pointer ${actual === b.cod ? b.act + ' font-black shadow-lg' : 'bg-slate-950 text-slate-200 border-slate-700 hover:bg-slate-800'}"><div class="text-sm lg:text-[13px] font-black">${b.cod}</div><div class="text-[10px] opacity-85 mt-0.5">${b.sub}</div></button>`).join('');
      card.innerHTML = `<div class="pc-row"><div class="pc-info flex items-center justify-between gap-2 min-w-0 flex-1"><p class="text-sm sm:text-base lg:text-[15px] font-black text-white nom-1fila flex-1 min-w-0" title="${escHtml(est.nombre)}">${idx + 1}. ${escHtml(est.nombre)}</p><span class="px-2 py-0.5 rounded-full text-[11px] font-black shrink-0 ${actual ? 'bg-teal-950 text-teal-200 border border-teal-500' : 'text-slate-500'}">${actual ? `${actual} (${ESCALA_TI[actual]})` : '--'}</span></div><div class="pc-actions ti-grid grid grid-cols-4 gap-1.5 mt-2.5 pt-2 border-t border-slate-800/80 lg:mt-0 lg:pt-0 lg:border-t-0">${btns}</div></div>`;
    }
    cont.appendChild(card);
  });
}

'''

def step_offline_html():
    p = ROOT / "cursos" / "templates" / "cursos" / "asistencia_offline.html"
    if not p.exists():
        print(f"[AVISO] No se encontro {rel(p)}")
        return
    txt = p.read_text(encoding="utf-8")

    # 1) Estilos responsivos para computadora
    txt, n = re.subn(r'<style>.*?</style>', NEW_OFFLINE_STYLE, txt, count=1, flags=re.DOTALL)
    assert n == 1, "No se encontro bloque <style> en asistencia_offline.html"

    # 2) Contenedor principal a ancho adaptable
    reemplazos = [
        (
            '<div class="max-w-3xl mx-auto px-2.5 sm:px-4 py-3 sm:py-4">',
            '<div class="w-full max-w-[1440px] mx-auto px-2.5 sm:px-4 lg:px-6 py-3 sm:py-3.5">',
        ),
        (
            '<div class="grid grid-cols-2 sm:grid-cols-4 gap-2 mt-3">',
            '<div class="ctrl-grid grid grid-cols-2 sm:grid-cols-4 gap-2 mt-3">',
        ),
        (
            '<span id="badgeConexion" class="shrink-0 px-2.5 py-1 rounded-full text-[11px] font-extrabold bg-emerald-950 text-emerald-300 border border-emerald-700 whitespace-nowrap">&#128994; En l&iacute;nea</span>',
            '<div class="flex items-center gap-2 shrink-0"><a href="/admin/" class="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-extrabold bg-slate-900 hover:bg-slate-800 text-slate-200 border border-slate-700 whitespace-nowrap" style="min-height:32px;">&#127968; <span class="hidden sm:inline">Inicio</span></a><span id="badgeConexion" class="shrink-0 px-2.5 py-1 rounded-full text-[11px] font-extrabold bg-emerald-950 text-emerald-300 border border-emerald-700 whitespace-nowrap">&#128994; En l&iacute;nea</span></div>',
        ),
        ('<span>Asist.</span>', '<span class="lg:hidden">Asist.</span><span class="hidden lg:inline">Asistencia</span>'),
        ('<span>T. Ind.</span>', '<span class="lg:hidden">T. Ind.</span><span class="hidden lg:inline">Taller Ind.</span>'),
        ('<span>T. Grup.</span>', '<span class="lg:hidden">T. Grup.</span><span class="hidden lg:inline">Taller Grup.</span>'),
        (
            '<div class="max-w-3xl mx-auto flex flex-wrap items-center justify-between gap-2">',
            '<div class="w-full max-w-[1440px] mx-auto px-0 lg:px-3 flex flex-wrap items-center justify-between gap-2">',
        ),
        ('>S&aacute;bana</a>', '>&#128203; S&aacute;bana</a>'),
        ('>Panel</a>', '>&#128202; Panel</a>'),
    ]
    for old, new in reemplazos:
        if old in txt:
            txt = txt.replace(old, new, 1)
        elif new not in txt:
            print(f"[AVISO] No se encontro fragmento en asistencia_offline.html: {old[:60]}")

    # 3) Contador en vivo en ayuda_asistencia
    ayuda_pat = r'<div id="ayuda_asistencia"[^>]*>.*?</div>'
    ayuda_new = '''<div id="ayuda_asistencia" class="bg-cyan-950/35 border border-cyan-800/60 rounded-xl px-3 py-2 mb-3 text-xs text-cyan-200 leading-snug flex flex-wrap items-center justify-between gap-2">
      <span>&#128161; Toca <strong>P</strong> (Presente), <strong>A</strong> (Atraso), <strong>J</strong> (Justificado), <strong>F</strong> (Falta) o <strong>FG</strong> (Fuga). Al marcar <strong>FG</strong> se activa la <strong>Esquela de Fuga</strong> para enviar al Tutor.</span>
      <span id="resumenAsistPC" class="flex flex-wrap gap-1 font-extrabold shrink-0"></span>
    </div>'''
    txt, n_ay = re.subn(ayuda_pat, ayuda_new, txt, count=1, flags=re.DOTALL)
    if n_ay != 1:
        print("[AVISO] No se actualizo bloque ayuda_asistencia.")

    # 4) Talleres grupales en 2 columnas en PC + reset de clase en renderLista
    if "cont.className = 'space-y-2.5 lg:space-y-1.5';" not in txt:
        txt = txt.replace(
            "cont.innerHTML = '';\n  if (!curso)",
            "cont.innerHTML = '';\n  cont.className = 'space-y-2.5 lg:space-y-1.5';\n  if (!curso)",
            1,
        )
    if "cont.className = 'tg-grid space-y-2.5 lg:space-y-0';" not in txt:
        txt = txt.replace(
            "ses.grupos.forEach((g, gIdx) => {",
            "cont.className = 'tg-grid space-y-2.5 lg:space-y-0';\n  ses.grupos.forEach((g, gIdx) => {",
            1,
        )

    # 5) Filas compactas horizontales en PC
    pat_render = r"  const etiqAsist = \{.*?async function sincronizarTodo\(\)"
    m_r = re.search(pat_render, txt, flags=re.DOTALL)
    if not m_r:
        raise RuntimeError("No se encontro el bloque renderLista() -> sincronizarTodo() en asistencia_offline.html")
    txt = txt[:m_r.start()] + NEW_RENDER_BLOCK + "async function sincronizarTodo()" + txt[m_r.end():]

    write_utf8(p, txt)
    print(f"[OK] {rel(p)} adaptado a pantalla ancha en PC (celular intacto).")

def main():
    step_settings()
    step_urls()
    step_admin_css_and_base()
    step_panel_docente_label()
    step_admin_index()
    step_offline_html()
    print("\n=== LISTO ===")
    print("Archivos modificados:")
    for a in ARCHIVOS_MODIFICADOS:
        print("  -", a)
    if ARCHIVOS_MODIFICADOS:
        files_cmd = " ".join(f'"{a}"' for a in ARCHIVOS_MODIFICADOS)
        print("\nCuando compruebes que todo se ve bien, sube a GitHub/Render con:")
        print(f'git add {files_cmd}')
        print('git commit -m "Control de Clase Offline principal, nombres con emojis y diseno PC"')
        print('git push')

if __name__ == "__main__":
    main()
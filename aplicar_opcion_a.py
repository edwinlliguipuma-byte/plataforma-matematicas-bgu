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
    bak = p.with_name(p.name + ".bak_opcA")
    if not bak.exists():
        shutil.copy2(p, bak)


def write_utf8(p: Path, txt: str) -> None:
    backup_once(p)
    p.write_text(txt, encoding="utf-8", newline="\n")
    r = rel(p)
    if r not in ARCHIVOS_MODIFICADOS:
        ARCHIVOS_MODIFICADOS.append(r)


def step_diagnose():
    ignorar = {"venv", ".venv", ".git", "staticfiles", "__pycache__"}
    indices = [
        rel(p) for p in ROOT.rglob("index.html")
        if not (set(p.parts) & ignorar) and p.parent.name == "admin"
    ]
    if len(indices) > 1:
        print("[AVISO] Hay multiples admin/index.html:", ", ".join(indices))
    css_hits = []
    for p in ROOT.rglob("*.css"):
        if set(p.parts) & ignorar:
            continue
        t = p.read_text(encoding="utf-8", errors="ignore")
        if "main-sidebar" in t or "main-header" in t or "jazzy-sidebar" in t:
            css_hits.append(rel(p))
    if css_hits:
        print("[INFO] CSS externos que mencionan sidebar/header:", ", ".join(css_hits))


def step_settings():
    p = ROOT / "core_matematicas" / "settings.py"
    if not p.exists():
        print(f"[AVISO] No se encontro {rel(p)}")
        return
    orig = p.read_text(encoding="utf-8")
    txt = orig

    # Garantizar tema claro nitido en tablas internas de Jazzmin
    txt = re.sub(
        r'([\'" ]brand_colour[\'"]\s*:\s*)[\'"][^\'"]+[\'"]'.replace('" ', '"'),
        r'\1"navbar-white"',
        txt,
        count=1,
    )
    txt = re.sub(
        r'([\'"]navbar[\'"]\s*:\s*)[\'"][^\'"]+[\'"]',
        r'\1"navbar-white navbar-light"',
        txt,
        count=1,
    )
    txt = re.sub(
        r'([\'"]sidebar[\'"]\s*:\s*)[\'"][^\'"]+[\'"]',
        r'\1"sidebar-light-primary"',
        txt,
        count=1,
    )

    if '"custom_css": "cursos/css/admin_pro.css"' in txt or "'custom_css': 'cursos/css/admin_pro.css'" in txt:
        txt = re.sub(
            r'^[ \t]*[\'"]custom_css[\'"]\s*:\s*[\'"]css/pro_admin_theme\.css[\'"]\s*,\s*\r?\n',
            '',
            txt,
            count=1,
            flags=re.MULTILINE,
        )

    if txt == orig:
        print(f"[INFO] {rel(p)}: sin cambios necesarios.")
        return

    write_utf8(p, txt)
    try:
        py_compile.compile(str(p), doraise=True)
        print(f"[OK] {rel(p)} actualizado a barra y menu claros (sintaxis verificada).")
    except Exception as e:
        p.write_text(orig, encoding="utf-8", newline="\n")
        if rel(p) in ARCHIVOS_MODIFICADOS:
            ARCHIVOS_MODIFICADOS.remove(rel(p))
        raise RuntimeError(f"Error de sintaxis en settings.py (restaurado): {e}")


BASE_LIGHT_BLOCK = r'''<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Plus+Jakarta+Sans:wght@600;700;800&display=swap" rel="stylesheet">
<style id="tema-nitido-admin">
  html, body {
    font-family: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif !important;
    -webkit-font-smoothing: antialiased !important;
    -moz-osx-font-smoothing: grayscale !important;
    text-rendering: optimizeLegibility !important;
  }
  /* Tablas internas del Admin (cuando NO esta activo el Inicio blanco) */
  html body:not(.nb-home) .main-sidebar,
  html body:not(.nb-home) #jazzy-sidebar,
  html body:not(.nb-home) .main-sidebar .sidebar {
    background: #ffffff !important;
    background-color: #ffffff !important;
    background-image: none !important;
    border-right: 1px solid #e2e8f0 !important;
    box-shadow: none !important;
  }
  html body:not(.nb-home) .main-sidebar .brand-link,
  html body:not(.nb-home) a.brand-link {
    background: #ffffff !important;
    background-color: #ffffff !important;
    color: #0a0f1c !important;
    border-bottom: 1px solid #e2e8f0 !important;
    font-family: "Plus Jakarta Sans", "Inter", sans-serif !important;
    font-weight: 800 !important;
    box-shadow: none !important;
  }
  html body:not(.nb-home) .brand-link .brand-text {
    color: #0a0f1c !important;
    font-weight: 800 !important;
    white-space: normal !important;
    line-height: 1.15 !important;
    font-size: 0.92rem !important;
  }
  html body:not(.nb-home) .main-sidebar .user-panel {
    border-bottom: 1px solid #f1f5f9 !important;
  }
  html body:not(.nb-home) .main-sidebar .user-panel .info a {
    color: #0f172a !important;
    font-weight: 700 !important;
  }
  html body:not(.nb-home) .main-sidebar .nav-header {
    color: #64748b !important;
    font-weight: 700 !important;
    font-size: 0.7rem !important;
    letter-spacing: 0.06em !important;
    padding: 0.6rem 0.75rem 0.25rem !important;
  }
  html body:not(.nb-home) .main-sidebar .nav-sidebar .nav-item > .nav-link {
    color: #1e293b !important;
    border-radius: 10px !important;
    margin: 2px 8px !important;
    padding: 0.44rem 0.62rem !important;
    font-weight: 500 !important;
    background: transparent !important;
  }
  html body:not(.nb-home) .main-sidebar .nav-sidebar .nav-item > .nav-link:hover {
    background: #f1f5f9 !important;
    color: #0a0f1c !important;
  }
  html body:not(.nb-home) .main-sidebar .nav-sidebar .nav-item > .nav-link.active {
    background: #eaf4fb !important;
    color: #1d4ed8 !important;
    font-weight: 700 !important;
    box-shadow: none !important;
  }
  html body:not(.nb-home) .main-sidebar .nav-sidebar .nav-link .nav-icon {
    color: #475569 !important;
    margin-right: 0.35rem !important;
  }
  html body:not(.nb-home) .main-sidebar .nav-sidebar .nav-link.active .nav-icon {
    color: #1d4ed8 !important;
  }
  html body:not(.nb-home):not(.sidebar-collapse) .main-sidebar .nav-sidebar .nav-link p,
  html body:not(.nb-home) .main-sidebar:hover .nav-sidebar .nav-link p {
    white-space: normal !important;
    overflow: visible !important;
    text-overflow: unset !important;
    line-height: 1.24 !important;
    font-size: 0.83rem !important;
    margin: 0 !important;
  }
  html body:not(.nb-home) .main-header,
  html body:not(.nb-home) #jazzy-navbar {
    background: #ffffff !important;
    border-bottom: 1px solid #e2e8f0 !important;
    box-shadow: none !important;
  }
  @media (min-width: 992px) {
    html body:not(.nb-home) .main-header .navbar-nav .nav-link {
      white-space: nowrap !important;
      font-size: 0.8rem !important;
      font-weight: 600 !important;
      color: #334155 !important;
      padding-left: 0.45rem !important;
      padding-right: 0.45rem !important;
    }
  }
  html body:not(.nb-home) .content-wrapper {
    background: #f8fafc !important;
  }
</style>'''


def step_base_site():
    p = ROOT / "templates" / "admin" / "base_site.html"
    if not p.exists():
        print(f"[INFO] No se encontro {rel(p)}")
        return
    orig = p.read_text(encoding="utf-8")
    txt = orig

    # Limpiar inyecciones previas para evitar duplicados
    txt = re.sub(r'<style id="fix-menu-control-clase">.*?</style>\s*', '', txt, flags=re.DOTALL)
    txt = re.sub(
        r'<link rel="preconnect" href="https://fonts\.googleapis\.com">\s*'
        r'<link rel="preconnect" href="https://fonts\.gstatic\.com" crossorigin>\s*'
        r'<link href="https://fonts\.googleapis\.com/css2\?family=Inter.*?stylesheet">\s*'
        r'<style id="tema-nitido-admin">.*?</style>\s*',
        '',
        txt,
        flags=re.DOTALL,
    )
    txt = re.sub(r'<style id="tema-nitido-admin">.*?</style>\s*', '', txt, flags=re.DOTALL)

    inyectado = False
    m = re.search(r'(\{%\s*block\s+extrastyle\s*%\})(.*?)(\{%\s*endblock(?:\s+extrastyle)?\s*%\})', txt, flags=re.DOTALL)
    if m and "{% block" not in m.group(2):
        nuevo = m.group(1) + m.group(2).rstrip() + "\n" + BASE_LIGHT_BLOCK + "\n" + m.group(3)
        txt = txt[:m.start()] + nuevo + txt[m.end():]
        inyectado = True
    elif not re.search(r'\{%\s*block\s+extrastyle\s*%\}', txt) and re.search(r'\{%\s*extends\s+', txt):
        txt = txt.rstrip() + "\n\n{% block extrastyle %}{{ block.super }}\n" + BASE_LIGHT_BLOCK + "\n{% endblock %}\n"
        inyectado = True

    if not inyectado:
        print(f"[INFO] {rel(p)}: estructura personalizada; no se sobrescribio.")
    elif txt == orig:
        print(f"[INFO] {rel(p)}: sin cambios necesarios.")
    else:
        write_utf8(p, txt)
        print(f"[OK] {rel(p)} actualizado (tablas internas claras y menu superior en 1 linea).")


INDEX_HTML = r'''{% extends "admin/base_site.html" %}
{% load i18n static log %}

{% block bodyclass %}{{ block.super }} dashboard nb-home{% endblock %}
{% block content_title %}{% endblock %}
{% block breadcrumbs %}{% endblock %}

{% block extrastyle %}{{ block.super }}
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Plus+Jakarta+Sans:wght@600;700;800&display=swap" rel="stylesheet">
<style id="nb-opcion-a-css">
  :root {
    --nb-bg: #ffffff;
    --nb-surface: #f8fafc;
    --nb-hero: #eaf4fb;
    --nb-hero-edge: #bcd7ea;
    --nb-border: #e5e7eb;
    --nb-ink: #0a0f1c;
    --nb-body: #475569;
    --nb-muted: #64748b;
    --nb-blue: #1d4ed8;
    --nb-blue-hover: #1e40af;
  }

  /* === OCULTA BARRA OSCURA Y BARRA SUPERIOR DE JAZZMIN SOLO EN /admin/ === */
  html body aside.main-sidebar,
  html body .main-sidebar,
  html body #jazzy-sidebar,
  html body .wrapper > aside,
  html body nav.main-header,
  html body .main-header,
  html body #jazzy-navbar,
  html body .wrapper > nav,
  html body footer.main-footer,
  html body .main-footer,
  html body #jazzy-footer,
  html body .wrapper > footer,
  html body .content-header,
  html body #content-related,
  html body .breadcrumbs,
  html body #sidebar-overlay,
  html body .sidebar-overlay {
    display: none !important;
    visibility: hidden !important;
    width: 0 !important;
    height: 0 !important;
    min-width: 0 !important;
    min-height: 0 !important;
    max-width: 0 !important;
    max-height: 0 !important;
    margin: 0 !important;
    padding: 0 !important;
    border: 0 !important;
    overflow: hidden !important;
    opacity: 0 !important;
    pointer-events: none !important;
  }

  html, body {
    background: #ffffff !important;
    margin: 0 !important;
    padding: 0 !important;
    width: 100% !important;
    min-height: 100vh !important;
    overflow-x: clip !important;
    font-family: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif !important;
    color: var(--nb-ink) !important;
    -webkit-font-smoothing: antialiased !important;
    -moz-osx-font-smoothing: grayscale !important;
    text-rendering: optimizeLegibility !important;
  }

  html body .wrapper,
  html body .wrapper > .content-wrapper,
  html body .content-wrapper,
  html body.layout-fixed .wrapper .content-wrapper,
  html body.sidebar-mini .wrapper .content-wrapper,
  html body.sidebar-mini.sidebar-collapse .wrapper .content-wrapper,
  html body.layout-navbar-fixed .wrapper .content-wrapper,
  html body.layout-footer-fixed .wrapper .content-wrapper,
  html body .content-wrapper > .content,
  html body .content-wrapper > .content > .container-fluid,
  html body #content {
    margin: 0 !important;
    margin-left: 0 !important;
    margin-right: 0 !important;
    margin-top: 0 !important;
    margin-bottom: 0 !important;
    padding: 0 !important;
    padding-left: 0 !important;
    padding-right: 0 !important;
    padding-top: 0 !important;
    padding-bottom: 0 !important;
    width: 100% !important;
    max-width: 100% !important;
    min-height: 100vh !important;
    background: #ffffff !important;
    border: none !important;
    box-shadow: none !important;
    transform: none !important;
  }
  html body .content-wrapper > .content > .container-fluid > .row {
    margin: 0 !important;
  }
  html body .content-wrapper > .content > .container-fluid > .row > [class*="col-"] {
    padding: 0 !important;
    max-width: 100% !important;
    flex: 0 0 100% !important;
  }

  /* === LAYOUT PRINCIPAL FULL-WIDTH === */
  .nb-shell {
    display: flex;
    min-height: 100vh;
    width: 100%;
    background: #ffffff;
    color: var(--nb-ink);
    position: relative;
  }
  .nb-shell *, .nb-shell *::before, .nb-shell *::after {
    box-sizing: border-box;
  }

  /* === BARRA LATERAL BLANCA, COMPACTA Y PLEGABLE === */
  .nb-sidebar {
    width: 264px;
    flex: 0 0 264px;
    height: 100vh;
    position: sticky;
    top: 0;
    background: #ffffff;
    border-right: 1px solid var(--nb-border);
    display: flex;
    flex-direction: column;
    z-index: 40;
    transition: width 0.2s ease, flex-basis 0.2s ease, transform 0.22s ease;
    overflow: hidden;
  }
  .nb-shell.is-collapsed .nb-sidebar {
    width: 0;
    flex-basis: 0;
    border-right: none;
  }

  .nb-brand {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    padding: 13px 14px 12px;
    border-bottom: 1px solid #f1f5f9;
    flex-shrink: 0;
  }
  .nb-brand-left {
    display: flex;
    align-items: center;
    gap: 9px;
    min-width: 0;
    text-decoration: none !important;
  }
  .nb-logo {
    width: 36px;
    height: 36px;
    border-radius: 11px;
    background: var(--nb-hero);
    border: 1px solid var(--nb-hero-edge);
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 19px;
    flex-shrink: 0;
  }
  .nb-brand-name {
    font-family: "Plus Jakarta Sans", "Inter", sans-serif;
    font-size: 14.5px;
    font-weight: 800;
    color: var(--nb-ink);
    line-height: 1.15;
    white-space: nowrap;
  }
  .nb-brand-sub {
    font-size: 10.8px;
    font-weight: 600;
    color: var(--nb-muted);
    line-height: 1.2;
    white-space: nowrap;
  }
  .nb-collapse-btn {
    width: 30px;
    height: 30px;
    border-radius: 999px;
    border: 1px solid transparent;
    background: transparent;
    color: #475569;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    cursor: pointer;
    flex-shrink: 0;
    transition: background 0.14s ease, color 0.14s ease;
  }
  .nb-collapse-btn:hover {
    background: #f1f5f9;
    color: var(--nb-ink);
  }

  .nb-status-box {
    padding: 11px 14px 12px;
    border-bottom: 1px solid #f1f5f9;
    flex-shrink: 0;
  }
  .nb-status-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 3px;
  }
  .nb-net-pill {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: 11.5px;
    font-weight: 700;
    color: #047857;
  }
  .nb-net-pill.is-offline { color: #b45309; }
  .nb-user-tag {
    font-size: 11.2px;
    font-weight: 600;
    color: #475569;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .nb-status-sub {
    font-size: 11px;
    color: var(--nb-muted);
    margin: 0 0 9px;
  }
  .nb-btn-blue-full {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
    width: 100%;
    padding: 9px 12px;
    border-radius: 999px;
    background: var(--nb-blue);
    color: #ffffff !important;
    font-family: "Plus Jakarta Sans", "Inter", sans-serif;
    font-size: 12.8px;
    font-weight: 700;
    text-decoration: none !important;
    border: 1px solid #1e40af;
    box-shadow: 0 2px 8px rgba(29, 78, 216, 0.2);
    transition: background 0.14s ease, transform 0.14s ease;
  }
  .nb-btn-blue-full:hover {
    background: var(--nb-blue-hover);
    color: #ffffff !important;
    transform: translateY(-1px);
  }

  .nb-nav {
    flex: 1 1 auto;
    min-height: 0;
    overflow-y: auto;
    padding: 8px 10px 10px;
  }
  .nb-nav::-webkit-scrollbar { width: 5px; }
  .nb-nav::-webkit-scrollbar-thumb { background: #cbd5e1; border-radius: 999px; }
  .nb-nav-sec {
    font-size: 10px;
    font-weight: 800;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: #94a3b8;
    padding: 6px 10px 4px;
    margin: 0;
  }
  .nb-nav-item {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 6.5px 10px;
    border-radius: 9px;
    font-size: 13px;
    font-weight: 500;
    line-height: 1.24;
    color: #1e293b !important;
    text-decoration: none !important;
    margin-bottom: 1.5px;
    transition: background 0.13s ease, color 0.13s ease;
  }
  .nb-nav-item:hover {
    background: #f1f5f9;
    color: var(--nb-ink) !important;
  }
  .nb-nav-item.is-active {
    background: var(--nb-hero);
    color: var(--nb-blue) !important;
    font-weight: 700;
  }
  .nb-nav-ico {
    font-size: 14px;
    line-height: 1.1;
    flex-shrink: 0;
    width: 19px;
    text-align: center;
  }
  .nb-nav-txt {
    white-space: normal;
    word-break: break-word;
  }
  .nb-sys-toggle {
    width: 100%;
    background: transparent;
    border: none;
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 10px;
    font-weight: 800;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: #64748b;
    padding: 10px 10px 5px;
    cursor: pointer;
  }
  .nb-sys-toggle:hover { color: var(--nb-ink); }
  .nb-sys-list.is-hidden { display: none; }

  .nb-side-foot {
    padding: 10px 14px 10px;
    border-top: 1px solid #f1f5f9;
    background: #ffffff;
    display: flex;
    flex-direction: column;
    gap: 7px;
    flex-shrink: 0;
  }
  .nb-pill-outline {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
    width: 100%;
    padding: 7.5px 10px;
    border-radius: 999px;
    border: 1.5px solid #cbd5e1;
    background: #ffffff;
    color: var(--nb-ink) !important;
    font-size: 12px;
    font-weight: 700;
    cursor: pointer;
    text-decoration: none !important;
    transition: background 0.13s ease, border-color 0.13s ease;
  }
  .nb-pill-outline:hover {
    background: #f8fafc;
    border-color: #94a3b8;
  }
  .nb-logout-form {
    margin: 0;
    display: flex;
    justify-content: center;
  }
  .nb-logout-btn {
    border: none;
    background: transparent;
    color: #64748b;
    font-size: 11.2px;
    font-weight: 600;
    cursor: pointer;
    padding: 2px 8px;
  }
  .nb-logout-btn:hover { color: #dc2626; }

  /* === AREA PRINCIPAL ULTRA AMPLIA === */
  .nb-mobile-bar {
    display: none;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 10px 14px;
    border-bottom: 1px solid var(--nb-border);
    background: #ffffff;
    position: sticky;
    top: 0;
    z-index: 30;
  }
  .nb-menu-btn {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    border: 1.5px solid #cbd5e1;
    background: #ffffff;
    color: var(--nb-ink);
    border-radius: 999px;
    padding: 6px 12px;
    font-size: 12.5px;
    font-weight: 700;
    cursor: pointer;
  }

  .nb-main {
    flex: 1 1 auto;
    min-width: 0;
    background: #ffffff;
    display: flex;
    flex-direction: column;
  }

  /* Barra superior minimalista con Buscar Estudiante integrado */
  .nb-topbar {
    position: sticky;
    top: 0;
    z-index: 20;
    background: rgba(255, 255, 255, 0.94);
    backdrop-filter: blur(8px);
    -webkit-backdrop-filter: blur(8px);
    border-bottom: 1px solid #f1f5f9;
    padding: 11px 32px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
    flex-wrap: wrap;
  }
  .nb-topbar-left {
    display: flex;
    align-items: center;
    gap: 10px;
    min-width: 0;
  }
  .nb-expand-fab {
    display: none;
    align-items: center;
    gap: 6px;
    border: 1.5px solid #cbd5e1;
    background: #ffffff;
    color: var(--nb-ink);
    border-radius: 999px;
    padding: 6px 12px;
    font-size: 12.2px;
    font-weight: 700;
    cursor: pointer;
  }
  .nb-shell.is-collapsed .nb-expand-fab {
    display: inline-flex;
  }
  .nb-kicker {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.055em;
    text-transform: uppercase;
    color: #0369a1;
    background: var(--nb-hero);
    border: 1px solid #c7dff0;
    padding: 4px 11px;
    border-radius: 999px;
    white-space: nowrap;
  }
  .nb-date-pill {
    font-size: 12px;
    font-weight: 600;
    color: var(--nb-muted);
    white-space: nowrap;
  }

  .nb-topbar-right {
    display: flex;
    align-items: center;
    gap: 9px;
    flex: 1 1 auto;
    justify-content: flex-end;
    min-width: 240px;
  }
  .nb-stu-search {
    display: flex;
    align-items: center;
    background: #f8fafc;
    border: 1.5px solid #dbe2ea;
    border-radius: 999px;
    padding: 4px 6px 4px 13px;
    gap: 6px;
    width: 100%;
    max-width: 340px;
    transition: border-color 0.14s ease, box-shadow 0.14s ease, background 0.14s ease;
  }
  .nb-stu-search:focus-within {
    background: #ffffff;
    border-color: var(--nb-blue);
    box-shadow: 0 0 0 3px rgba(29, 78, 216, 0.11);
  }
  .nb-stu-search input {
    border: none;
    background: transparent;
    outline: none;
    font-size: 13px;
    color: var(--nb-ink);
    width: 100%;
    min-width: 0;
    padding: 3px 0;
  }
  .nb-stu-search input::placeholder { color: #94a3b8; }
  .nb-kbd {
    font-size: 10.5px;
    font-weight: 700;
    color: #64748b;
    background: #e2e8f0;
    border-radius: 6px;
    padding: 1.5px 6px;
    flex-shrink: 0;
    line-height: 1.3;
  }
  .nb-stu-go {
    border: none;
    background: #0f172a;
    color: #ffffff;
    border-radius: 999px;
    padding: 5.5px 12px;
    font-size: 12px;
    font-weight: 700;
    cursor: pointer;
    flex-shrink: 0;
    transition: background 0.14s ease;
  }
  .nb-stu-go:hover { background: var(--nb-blue); }

  .nb-action-pill {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 7px 14px;
    border-radius: 999px;
    border: 1.5px solid #0a0f1c;
    background: #ffffff;
    color: #0a0f1c !important;
    font-size: 12.5px;
    font-weight: 700;
    cursor: pointer;
    text-decoration: none !important;
    white-space: nowrap;
    transition: background 0.13s ease, transform 0.13s ease;
  }
  .nb-action-pill:hover {
    background: #f1f5f9;
    transform: translateY(-1px);
  }

  .nb-inner {
    width: 100%;
    max-width: 1380px;
    margin: 0 auto;
    padding: 22px 32px 40px;
  }

  .nb-head-row {
    display: flex;
    flex-wrap: wrap;
    align-items: flex-end;
    justify-content: space-between;
    gap: 12px;
    margin-bottom: 18px;
  }
  .nb-title {
    font-family: "Plus Jakarta Sans", "Inter", sans-serif;
    font-size: 32px;
    font-weight: 800;
    color: var(--nb-ink);
    letter-spacing: -0.03em;
    line-height: 1.1;
    margin: 0 0 5px;
  }
  .nb-subtitle {
    font-size: 14.5px;
    color: var(--nb-body);
    line-height: 1.4;
    margin: 0;
  }
  .nb-quick-links {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }
  .nb-soft-pill {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 6.5px 13px;
    border-radius: 999px;
    border: 1.5px solid #dbe2ea;
    background: #ffffff;
    color: #334155 !important;
    font-size: 12.5px;
    font-weight: 600;
    text-decoration: none !important;
    white-space: nowrap;
    transition: border-color 0.13s ease, color 0.13s ease, background 0.13s ease;
  }
  .nb-soft-pill:hover {
    border-color: #94a3b8;
    background: #f8fafc;
    color: var(--nb-ink) !important;
  }

  /* Hero celeste suave */
  .nb-hero {
    background: linear-gradient(135deg, #eaf4fb 0%, #f2f8fd 60%, #e4f1fb 100%);
    border: 1.5px solid var(--nb-hero-edge);
    border-radius: 22px;
    padding: 24px 28px;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 22px;
    margin-bottom: 24px;
    box-shadow: 0 6px 22px -12px rgba(29, 78, 216, 0.16);
  }
  .nb-hero-copy {
    flex: 1 1 420px;
    min-width: 0;
  }
  .nb-hero-badge {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 10.8px;
    font-weight: 800;
    letter-spacing: 0.05em;
    text-transform: uppercase;
    color: #047857;
    background: #ffffff;
    border: 1px solid #a7f3d0;
    padding: 3px 10px;
    border-radius: 999px;
    margin-bottom: 9px;
  }
  .nb-hero h2 {
    font-family: "Plus Jakarta Sans", "Inter", sans-serif;
    font-size: 28px;
    font-weight: 800;
    color: var(--nb-ink);
    letter-spacing: -0.025em;
    line-height: 1.12;
    margin: 0 0 7px;
  }
  .nb-hero p {
    font-size: 14.2px;
    color: #334155;
    line-height: 1.48;
    margin: 0 0 12px;
    max-width: 680px;
  }
  .nb-hero-chips {
    display: flex;
    flex-wrap: wrap;
    gap: 7px;
  }
  .nb-chip {
    font-size: 11.8px;
    font-weight: 700;
    color: #0f172a;
    background: rgba(255, 255, 255, 0.92);
    border: 1px solid #c7dff0;
    padding: 4px 11px;
    border-radius: 999px;
    white-space: nowrap;
  }
  .nb-hero-btns {
    display: flex;
    flex-direction: column;
    gap: 10px;
    min-width: 268px;
    flex-shrink: 0;
  }
  .nb-btn-primary {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
    padding: 13px 24px;
    border-radius: 999px;
    background: var(--nb-blue);
    color: #ffffff !important;
    font-family: "Plus Jakarta Sans", "Inter", sans-serif;
    font-size: 14.5px;
    font-weight: 700;
    text-decoration: none !important;
    border: none;
    box-shadow: 0 5px 14px rgba(29, 78, 216, 0.28);
    transition: background 0.14s ease, transform 0.14s ease;
  }
  .nb-btn-primary:hover {
    background: var(--nb-blue-hover);
    transform: translateY(-1px);
  }
  .nb-btn-dark {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
    padding: 12px 24px;
    border-radius: 999px;
    background: #111827;
    color: #ffffff !important;
    font-family: "Plus Jakarta Sans", "Inter", sans-serif;
    font-size: 13.8px;
    font-weight: 700;
    text-decoration: none !important;
    border: none;
    transition: background 0.14s ease, transform 0.14s ease;
  }
  .nb-btn-dark:hover {
    background: #000000;
    transform: translateY(-1px);
  }

  /* Cuadricula 3x3 ultra nitida */
  .nb-sec-head {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    margin-bottom: 13px;
  }
  .nb-sec-title {
    font-family: "Plus Jakarta Sans", "Inter", sans-serif;
    font-size: 20px;
    font-weight: 800;
    color: var(--nb-ink);
    letter-spacing: -0.02em;
    margin: 0;
  }
  .nb-filter {
    width: 240px;
    max-width: 100%;
    padding: 7px 14px;
    border-radius: 999px;
    border: 1.5px solid #dbe2ea;
    font-size: 12.8px;
    color: var(--nb-ink);
    background: #f8fafc;
    outline: none;
  }
  .nb-filter:focus {
    background: #ffffff;
    border-color: var(--nb-blue);
    box-shadow: 0 0 0 3px rgba(29, 78, 216, 0.11);
  }

  .nb-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 14px;
  }
  .nb-card {
    background: #ffffff;
    border: 1.5px solid var(--nb-border);
    border-radius: 16px;
    padding: 16px 18px;
    text-decoration: none !important;
    color: var(--nb-ink) !important;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    gap: 10px;
    transition: border-color 0.15s ease, box-shadow 0.15s ease, transform 0.15s ease;
  }
  .nb-card:hover {
    border-color: #60a5fa;
    box-shadow: 0 12px 26px -6px rgba(15, 23, 42, 0.08);
    transform: translateY(-2px);
  }
  .nb-card-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }
  .nb-card-ico {
    width: 42px;
    height: 42px;
    border-radius: 12px;
    background: var(--c-bg, #f1f5f9);
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 21px;
    border: 1px solid rgba(15, 23, 42, 0.05);
  }
  .nb-card-tag {
    font-size: 10.8px;
    font-weight: 700;
    color: #475569;
    background: #f8fafc;
    border: 1px solid #e2e8f0;
    padding: 3px 9px;
    border-radius: 999px;
    white-space: nowrap;
  }
  .nb-card h3 {
    font-family: "Plus Jakarta Sans", "Inter", sans-serif;
    font-size: 15.5px;
    font-weight: 800;
    color: var(--nb-ink);
    margin: 9px 0 3px;
    line-height: 1.25;
  }
  .nb-card p {
    font-size: 12.8px;
    color: var(--nb-body);
    line-height: 1.42;
    margin: 0;
  }
  .nb-card-foot {
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 12.5px;
    font-weight: 700;
    color: var(--nb-blue);
    padding-top: 8px;
    border-top: 1px solid #f1f5f9;
  }

  /* Cajon lateral derecho + Modal instalar */
  .nb-backdrop {
    position: fixed;
    inset: 0;
    background: rgba(10, 15, 28, 0.42);
    opacity: 0;
    pointer-events: none;
    transition: opacity 0.2s ease;
    z-index: 1040;
  }
  .nb-backdrop.is-open { opacity: 1; pointer-events: auto; }
  .nb-drawer {
    position: fixed;
    top: 0;
    right: 0;
    width: 400px;
    max-width: 92vw;
    height: 100vh;
    background: #ffffff;
    box-shadow: -14px 0 36px rgba(15, 23, 42, 0.16);
    transform: translateX(102%);
    transition: transform 0.24s ease;
    z-index: 1060;
    display: flex;
    flex-direction: column;
  }
  .nb-drawer.is-open { transform: translateX(0); }
  .nb-drawer-head {
    padding: 18px 22px;
    border-bottom: 1px solid #e2e8f0;
    display: flex;
    align-items: center;
    justify-content: space-between;
  }
  .nb-drawer-head h3 {
    font-family: "Plus Jakarta Sans", "Inter", sans-serif;
    font-size: 16px;
    font-weight: 800;
    color: var(--nb-ink);
    margin: 0;
  }
  .nb-x-btn {
    width: 34px;
    height: 34px;
    border-radius: 999px;
    border: 1px solid #e2e8f0;
    background: #f8fafc;
    color: var(--nb-ink);
    font-size: 19px;
    line-height: 1;
    cursor: pointer;
  }
  .nb-drawer-body {
    padding: 18px 22px;
    overflow-y: auto;
    flex: 1;
  }
  .nb-search-in {
    width: 100%;
    padding: 10px 14px;
    border: 1.5px solid #cbd5e1;
    border-radius: 10px;
    font-size: 13px;
    margin-bottom: 14px;
    outline: none;
  }
  .nb-search-in:focus { border-color: var(--nb-blue); }
  .nb-dsec {
    font-size: 10.8px;
    font-weight: 800;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: #64748b;
    margin: 14px 0 8px;
  }
  .nb-drow {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    padding: 9px 11px;
    border-radius: 10px;
    border: 1px solid #f1f5f9;
    background: #f8fafc;
    margin-bottom: 6px;
  }
  .nb-drow a.nb-dname { font-size: 13px; font-weight: 600; color: #1e293b; text-decoration: none; }
  .nb-drow a.nb-dname:hover { color: var(--nb-blue); }
  .nb-drow a.nb-dplus {
    font-size: 11px;
    font-weight: 700;
    color: var(--nb-blue);
    background: #eaf4fb;
    padding: 3px 9px;
    border-radius: 999px;
    text-decoration: none;
    white-space: nowrap;
  }
  .nb-log { list-style: none; padding: 0; margin: 0; }
  .nb-log li { font-size: 12.2px; color: #475569; padding: 8px 0; border-bottom: 1px solid #f1f5f9; }

  .nb-modal {
    position: fixed;
    inset: 0;
    display: none;
    align-items: center;
    justify-content: center;
    padding: 18px;
    z-index: 1080;
  }
  .nb-modal.is-open { display: flex; }
  .nb-modal-card {
    background: #ffffff;
    border: 1.5px solid #e2e8f0;
    border-radius: 20px;
    max-width: 440px;
    width: 100%;
    padding: 22px 24px;
    box-shadow: 0 24px 60px rgba(15, 23, 42, 0.22);
    position: relative;
    z-index: 2;
  }
  .nb-modal-card h3 {
    font-family: "Plus Jakarta Sans", "Inter", sans-serif;
    font-size: 19px;
    font-weight: 800;
    color: var(--nb-ink);
    margin: 0 0 8px;
  }
  .nb-modal-card ol {
    margin: 10px 0 16px;
    padding-left: 18px;
    font-size: 13.5px;
    color: #334155;
    line-height: 1.55;
  }

  /* Responsive */
  @media (max-width: 1120px) {
    .nb-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .nb-topbar, .nb-inner { padding-left: 20px; padding-right: 20px; }
    .nb-date-pill { display: none; }
  }
  @media (max-width: 991px) {
    .nb-mobile-bar { display: flex; }
    .nb-topbar { position: static; padding: 12px 16px; }
    .nb-kicker, .nb-kbd { display: none; }
    .nb-topbar-right { width: 100%; justify-content: space-between; }
    .nb-stu-search { max-width: none; flex: 1 1 auto; }
    .nb-sidebar {
      position: fixed;
      left: 0;
      top: 0;
      bottom: 0;
      width: 280px;
      max-width: 86vw;
      transform: translateX(-105%);
      box-shadow: 0 20px 50px rgba(15, 23, 42, 0.24);
      z-index: 1050;
    }
    .nb-shell.is-mobile-open .nb-sidebar { transform: translateX(0); }
    .nb-shell.is-collapsed .nb-sidebar { width: 280px; flex-basis: 280px; }
    .nb-shell.is-collapsed .nb-expand-fab { display: none; }
    .nb-title { font-size: 26px; }
    .nb-hero { padding: 20px; }
    .nb-hero h2 { font-size: 23px; }
    .nb-hero-btns { width: 100%; min-width: 0; }
  }
  @media (max-width: 600px) {
    .nb-grid { grid-template-columns: 1fr; }
    .nb-inner { padding: 16px 14px 32px; }
    .nb-topbar-right { flex-wrap: wrap; }
    .nb-action-pill { width: 100%; justify-content: center; }
  }
</style>
{% endblock %}

{% block content %}
<style id="nb-opcion-a-fallback">
  html body aside.main-sidebar,
  html body .main-sidebar,
  html body #jazzy-sidebar,
  html body .wrapper > aside,
  html body nav.main-header,
  html body .main-header,
  html body #jazzy-navbar,
  html body .wrapper > nav,
  html body footer.main-footer,
  html body .main-footer,
  html body .content-header,
  html body #content-related,
  html body .breadcrumbs,
  html body #sidebar-overlay { display: none !important; width: 0 !important; height: 0 !important; overflow: hidden !important; visibility: hidden !important; }
  html body .content-wrapper,
  html body .wrapper > .content-wrapper,
  html body .content-wrapper > .content,
  html body .content-wrapper > .content > .container-fluid { margin: 0 !important; padding: 0 !important; width: 100% !important; max-width: 100% !important; background: #ffffff !important; }
</style>

<script>
(function () {
  function limpiarChromeJazzmin() {
    if (document.body) {
      document.body.classList.add('nb-home', 'dashboard');
    }
    var sels = [
      'aside.main-sidebar', '.main-sidebar', '#jazzy-sidebar',
      'nav.main-header', '.main-header', '#jazzy-navbar',
      'footer.main-footer', '.main-footer', '#jazzy-footer',
      '.content-header', '#content-related', '.breadcrumbs', '#sidebar-overlay'
    ];
    for (var i = 0; i < sels.length; i++) {
      var list = document.querySelectorAll(sels[i]);
      for (var j = 0; j < list.length; j++) {
        list[j].style.setProperty('display', 'none', 'important');
      }
    }
    var cws = document.querySelectorAll('.content-wrapper, .content-wrapper > .content, .content-wrapper > .content > .container-fluid');
    for (var k = 0; k < cws.length; k++) {
      cws[k].style.setProperty('margin-left', '0', 'important');
      cws[k].style.setProperty('margin-top', '0', 'important');
      cws[k].style.setProperty('padding', '0', 'important');
      cws[k].style.setProperty('max-width', '100%', 'important');
      cws[k].style.setProperty('background', '#ffffff', 'important');
    }
  }
  limpiarChromeJazzmin();
  document.addEventListener('DOMContentLoaded', limpiarChromeJazzmin);
  window.addEventListener('load', limpiarChromeJazzmin);
})();
</script>

<div class="nb-shell" id="nbShell">
  <aside class="nb-sidebar" id="nbSidebar" aria-label="Menú principal">
    <div class="nb-brand">
      <a href="/admin/" class="nb-brand-left">
        <span class="nb-logo" aria-hidden="true">&#128208;</span>
        <div>
          <div class="nb-brand-name">Matem&aacute;tica BGU</div>
          <div class="nb-brand-sub">U.E. Dr. Enrique Noboa</div>
        </div>
      </a>
      <button type="button" class="nb-collapse-btn" id="nbCollapseBtn" title="Ocultar / mostrar men&uacute;" aria-label="Contraer men&uacute;">
        <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M15 18l-6-6 6-6"/></svg>
      </button>
    </div>

    <div class="nb-status-box">
      <div class="nb-status-top">
        <span class="nb-net-pill" id="nbNetPill">&#128994; En l&iacute;nea</span>
        <span class="nb-user-tag">@{{ user.username }}</span>
      </div>
      <p class="nb-status-sub">10 paralelos &bull; Modo Offline listo</p>
      <a href="/docente/asistencia-offline/" class="nb-btn-blue-full">&#128241; Control de Clase</a>
    </div>

    <nav class="nb-nav">
      <div class="nb-nav-sec">Herramientas</div>
      <a href="/admin/" class="nb-nav-item is-active"><span class="nb-nav-ico">&#127968;</span><span class="nb-nav-txt">Inicio</span></a>
      <a href="/docente/asistencia-offline/" class="nb-nav-item"><span class="nb-nav-ico">&#128241;</span><span class="nb-nav-txt">Control de Clase Offline</span></a>
      <a href="/docente/" class="nb-nav-item"><span class="nb-nav-ico">&#128202;</span><span class="nb-nav-txt">Panel Docente (Notas)</span></a>
      <a href="/docente/sabana-asistencia/" class="nb-nav-item"><span class="nb-nav-ico">&#128203;</span><span class="nb-nav-txt">S&aacute;bana Trimestral</span></a>
      <a href="/docente/promedios-trimestrales/" class="nb-nav-item"><span class="nb-nav-ico">&#128200;</span><span class="nb-nav-txt">Promedios Trimestrales</span></a>
      <a href="/docente/crear-modulo-ia/" class="nb-nav-item"><span class="nb-nav-ico">&#10024;</span><span class="nb-nav-txt">Crear M&oacute;dulo IA</span></a>
      <a href="/docente/esquelas/" class="nb-nav-item"><span class="nb-nav-ico">&#128232;</span><span class="nb-nav-txt">Centro de Esquelas</span></a>
      <a href="/aula/" target="_blank" rel="noopener" class="nb-nav-item"><span class="nb-nav-ico">&#127891;</span><span class="nb-nav-txt">Aula Virtual</span></a>

      <button type="button" class="nb-sys-toggle" id="nbSysToggle" aria-expanded="false">
        <span>Tablas del sistema</span>
        <span id="nbSysArrow">&#9656;</span>
      </button>
      <div class="nb-sys-list is-hidden" id="nbSysList">
        {% for app in app_list %}
          {% for model in app.models %}
            {% if model.admin_url %}
              <a href="{{ model.admin_url }}" class="nb-nav-item" data-model-name="{{ model.name|lower }}"><span class="nb-nav-ico">&#128193;</span><span class="nb-nav-txt">{{ model.name }}</span></a>
            {% endif %}
          {% endfor %}
        {% endfor %}
      </div>
    </nav>

    <div class="nb-side-foot">
      <button type="button" class="nb-pill-outline" id="nbShareWa">&#128242; Compartir por WhatsApp</button>
      <button type="button" class="nb-pill-outline" id="nbInstallBtn">&#11015;&#65039; Instalar app</button>
      <form method="post" action="{% url 'admin:logout' %}" class="nb-logout-form">
        {% csrf_token %}
        <button type="submit" class="nb-logout-btn">Cerrar sesi&oacute;n</button>
      </form>
    </div>
  </aside>

  <main class="nb-main">
    <div class="nb-mobile-bar">
      <button type="button" class="nb-menu-btn" id="nbMobileMenuBtn">&#9776; Men&uacute;</button>
      <span style="font-family:'Plus Jakarta Sans',sans-serif;font-weight:800;font-size:14px;color:#0a0f1c;">Matem&aacute;tica BGU</span>
      <a href="/docente/asistencia-offline/" style="font-size:12px;font-weight:700;color:#1d4ed8;text-decoration:none;">&#128241; Clase</a>
    </div>

    <div class="nb-topbar">
      <div class="nb-topbar-left">
        <button type="button" class="nb-expand-fab" id="nbExpandBtn">&#9776; Men&uacute;</button>
        <span class="nb-kicker">U.E.T. &ldquo;Dr. Enrique Noboa&rdquo; &bull; Matem&aacute;tica BGU</span>
        <span class="nb-date-pill" id="nbDatePill"></span>
      </div>
      <div class="nb-topbar-right">
        <form action="/admin/cursos/estudiante/" method="get" class="nb-stu-search" id="nbStuSearchForm" role="search">
          <span aria-hidden="true" style="font-size:14px;opacity:0.65;">&#128269;</span>
          <input type="search" name="q" id="nbStuSearchInput" placeholder="Buscar estudiante (nombre o c&eacute;dula)..." autocomplete="off">
          <span class="nb-kbd" title="Atajo de teclado">/</span>
          <button type="submit" class="nb-stu-go">Buscar</button>
        </form>
        <button type="button" class="nb-action-pill" id="nbOpenDrawer">&#128340; Tablas y Movimientos</button>
      </div>
    </div>

    <div class="nb-inner">
      <div class="nb-head-row">
        <div>
          <h1 class="nb-title">Centro Docente Matem&aacute;tica BGU</h1>
          <p class="nb-subtitle">Asistencia, pizarra, deberes, talleres, notas y m&oacute;dulos IA con vista n&iacute;tida y pantalla completa en tu computadora o celular.</p>
        </div>
        <div class="nb-quick-links">
          <a href="/docente/sabana-asistencia/" class="nb-soft-pill">&#128203; S&aacute;bana Trimestral</a>
          <a href="/aula/" target="_blank" rel="noopener" class="nb-soft-pill">&#127891; Aula Virtual &nearr;</a>
        </div>
      </div>

      <section class="nb-hero" aria-label="Acceso principal">
        <div class="nb-hero-copy">
          <span class="nb-hero-badge">&#128994; Principal &bull; Msc. Edwin Lliguipuma</span>
          <h2>Control de Clase Offline</h2>
          <p>Registra asistencia diaria (P, A, J, F y FG con Esquela de Fuga), pizarra multi-nota, deberes y talleres por parcial con sincronizaci&oacute;n autom&aacute;tica a la s&aacute;bana.</p>
          <div class="nb-hero-chips">
            <span class="nb-chip">&#128203; Asistencia</span>
            <span class="nb-chip">&#9999;&#65039; Pizarra</span>
            <span class="nb-chip">&#128218; Deberes</span>
            <span class="nb-chip">&#128221; T. Ind.</span>
            <span class="nb-chip">&#128101; T. Grup.</span>
          </div>
        </div>
        <div class="nb-hero-btns">
          <a href="/docente/asistencia-offline/" class="nb-btn-primary">&#128241; Abrir Control de Clase &rarr;</a>
          <a href="/docente/" class="nb-btn-dark">&#128202; Panel Docente (Notas)</a>
        </div>
      </section>

      <div class="nb-sec-head">
        <h2 class="nb-sec-title">Accesos r&aacute;pidos</h2>
        <input type="search" class="nb-filter" id="nbCardSearch" placeholder="Filtrar herramienta...">
      </div>

      <div class="nb-grid" id="nbCardsGrid"></div>
    </div>
  </main>
</div>

<div class="nb-backdrop" id="nbBackdrop"></div>

<aside class="nb-drawer" id="nbDrawer" aria-label="Tablas y Movimientos">
  <div class="nb-drawer-head">
    <h3>Tablas y Movimientos</h3>
    <button type="button" class="nb-x-btn" id="nbCloseDrawer" aria-label="Cerrar">&times;</button>
  </div>
  <div class="nb-drawer-body">
    <input type="text" class="nb-search-in" id="nbDrawerSearch" placeholder="Buscar tabla, usuarios o reporte...">
    {% for app in app_list %}
      <div class="nb-dsec">{{ app.name }}</div>
      {% for model in app.models %}
        <div class="nb-drow js-nb-drow" data-name="{{ model.name|lower }}">
          {% if model.admin_url %}<a href="{{ model.admin_url }}" class="nb-dname">{{ model.name }}</a>{% else %}<span class="nb-dname">{{ model.name }}</span>{% endif %}
          {% if model.add_url %}<a href="{{ model.add_url }}" class="nb-dplus">+ A&ntilde;adir</a>{% endif %}
        </div>
      {% endfor %}
    {% endfor %}
    <div class="nb-dsec">Acciones Recientes</div>
    {% get_admin_log 8 as admin_log for_user user %}
    {% if admin_log %}
      <ul class="nb-log">
        {% for entry in admin_log %}
          <li><strong>{{ entry.object_repr }}</strong> &mdash; {{ entry.content_type }}</li>
        {% endfor %}
      </ul>
    {% else %}
      <p style="font-size:12.5px;color:#94a3b8;">Sin movimientos recientes.</p>
    {% endif %}
  </div>
</aside>

<div class="nb-modal" id="nbInstallModal" aria-hidden="true">
  <div class="nb-backdrop is-open" id="nbInstallBg" style="position:fixed;"></div>
  <div class="nb-modal-card">
    <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:4px;">
      <h3>&#11015;&#65039; Instalar como app</h3>
      <button type="button" class="nb-x-btn" id="nbCloseInstall">&times;</button>
    </div>
    <p style="font-size:13.5px;color:#475569;margin:0;">Abre <strong>Control de Clase Offline</strong> como ventana aparte sin barras del navegador:</p>
    <ol>
      <li><strong>En PC (Chrome o Edge):</strong> abre <em>Control de Clase Offline</em>, toca el men&uacute; <strong>&#8942;</strong> &rarr; <strong>Guardar y compartir</strong> / <strong>Aplicaciones</strong> &rarr; <strong>Instalar p&aacute;gina como aplicaci&oacute;n</strong>.</li>
      <li><strong>En Android:</strong> abre la p&aacute;gina en Chrome &rarr; men&uacute; <strong>&#8942;</strong> &rarr; <strong>Agregar a la pantalla principal</strong>.</li>
      <li><strong>En iPhone:</strong> abre en Safari &rarr; <strong>Compartir</strong> &rarr; <strong>Agregar a inicio</strong>.</li>
    </ol>
    <a href="/docente/asistencia-offline/" class="nb-btn-primary" style="width:100%;">&#128241; Ir a Control de Clase Offline &rarr;</a>
  </div>
</div>

<script>
(function () {
  var shell = document.getElementById('nbShell');
  var collapseBtn = document.getElementById('nbCollapseBtn');
  var expandBtn = document.getElementById('nbExpandBtn');
  var mobileMenuBtn = document.getElementById('nbMobileMenuBtn');
  var backdrop = document.getElementById('nbBackdrop');
  var drawer = document.getElementById('nbDrawer');
  var openDrawerBtn = document.getElementById('nbOpenDrawer');
  var closeDrawerBtn = document.getElementById('nbCloseDrawer');

  function isMobile() { return window.innerWidth <= 991; }

  try {
    if (!isMobile() && localStorage.getItem('nb_sidebar_collapsed') === '1') {
      shell.classList.add('is-collapsed');
    }
  } catch (e) {}

  if (collapseBtn) collapseBtn.addEventListener('click', function () {
    if (isMobile()) {
      shell.classList.remove('is-mobile-open');
      backdrop.classList.remove('is-open');
    } else {
      shell.classList.add('is-collapsed');
      try { localStorage.setItem('nb_sidebar_collapsed', '1'); } catch (e) {}
    }
  });
  if (expandBtn) expandBtn.addEventListener('click', function () {
    shell.classList.remove('is-collapsed');
    try { localStorage.setItem('nb_sidebar_collapsed', '0'); } catch (e) {}
  });
  if (mobileMenuBtn) mobileMenuBtn.addEventListener('click', function () {
    shell.classList.add('is-mobile-open');
    backdrop.classList.add('is-open');
  });

  // Fecha actual en espanol
  var datePill = document.getElementById('nbDatePill');
  if (datePill) {
    try {
      var hoy = new Date().toLocaleDateString('es-EC', { weekday: 'long', day: 'numeric', month: 'short', year: 'numeric' });
      datePill.textContent = hoy.charAt(0).toUpperCase() + hoy.slice(1);
    } catch (e) {}
  }

  // Seccion colapsable de tablas del sistema
  var sysToggle = document.getElementById('nbSysToggle');
  var sysList = document.getElementById('nbSysList');
  var sysArrow = document.getElementById('nbSysArrow');
  if (sysToggle && sysList) sysToggle.addEventListener('click', function () {
    var hidden = sysList.classList.toggle('is-hidden');
    sysToggle.setAttribute('aria-expanded', hidden ? 'false' : 'true');
    if (sysArrow) sysArrow.innerHTML = hidden ? '&#9656;' : '&#9662;';
  });

  // Estado real de conexion
  function updNet() {
    var p = document.getElementById('nbNetPill');
    if (!p) return;
    if (navigator.onLine) {
      p.classList.remove('is-offline');
      p.innerHTML = '&#128994; En l&iacute;nea';
    } else {
      p.classList.add('is-offline');
      p.innerHTML = '&#128244; Sin conexi&oacute;n';
    }
  }
  updNet();
  window.addEventListener('online', updNet);
  window.addEventListener('offline', updNet);

  // Resolver rutas reales del admin (primero coincidencia exacta, luego parcial)
  var sysLinks = Array.from(document.querySelectorAll('#nbSysList a[href]'));
  function findModelHref(keywords, fallback) {
    for (var j = 0; j < keywords.length; j++) {
      var kw = keywords[j].toLowerCase();
      for (var i = 0; i < sysLinks.length; i++) {
        var t = (sysLinks[i].dataset.modelName || sysLinks[i].textContent || '').trim().toLowerCase();
        if (t === kw || t === kw + 's') return sysLinks[i].getAttribute('href');
      }
    }
    for (var j2 = 0; j2 < keywords.length; j2++) {
      var kw2 = keywords[j2].toLowerCase();
      for (var i2 = 0; i2 < sysLinks.length; i2++) {
        var t2 = (sysLinks[i2].dataset.modelName || sysLinks[i2].textContent || '').trim().toLowerCase();
        if (t2.indexOf(kw2) !== -1) return sysLinks[i2].getAttribute('href');
      }
    }
    return fallback;
  }

  // Enlazar Buscar Estudiante a la URL real del modelo Estudiante
  var stuForm = document.getElementById('nbStuSearchForm');
  var stuHref = findModelHref(['estudiantes', 'estudiante'], '/admin/cursos/estudiante/');
  if (stuForm && stuHref) stuForm.setAttribute('action', stuHref);

  // Atajo "/" para enfocar Buscar Estudiante y "Esc" para cerrar paneles
  var stuInput = document.getElementById('nbStuSearchInput');
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') {
      toggleDrawer(false);
      shell.classList.remove('is-mobile-open');
      if (installModal) installModal.classList.remove('is-open');
      if (document.activeElement === stuInput) stuInput.blur();
    } else if (e.key === '/' && stuInput) {
      var tag = (document.activeElement && document.activeElement.tagName || '').toLowerCase();
      if (tag !== 'input' && tag !== 'textarea' && tag !== 'select') {
        e.preventDefault();
        stuInput.focus();
      }
    }
  });

  // 9 accesos unicos (sin repetir los botones principales del Hero)
  var cards = [
    { emoji: '&#128203;', title: 'S\u00e1bana Trimestral', tag: 'Reporte', desc: 'Asistencia, pizarra, deberes y talleres consolidados por curso y trimestre.', href: '/docente/sabana-asistencia/', bg: '#eaf4fb' },
    { emoji: '&#128101;', title: 'N\u00f3mina de Estudiantes', tag: 'B\u00fasqueda', desc: 'Consulta, edita o agrega estudiantes por nombre, c\u00e9dula o paralelo.', href: stuHref, bg: '#eef2ff' },
    { emoji: '&#127891;', title: 'Mis 10 Cursos BGU', tag: 'Portales', desc: 'Enlaces fijos de estudiantes y mensajes listos para compartir por WhatsApp.', href: findModelHref(['cursos bgu', 'curso'], '/admin/cursos/cursobgu/'), bg: '#eff6ff' },
    { emoji: '&#128200;', title: 'Promedios Trimestrales', tag: 'I, II y III Trim.', desc: 'Promedios oficiales de Matem\u00e1tica para el Portal del Estudiante.', href: '/docente/promedios-trimestrales/', bg: '#ecfdf5' },
    { emoji: '&#10024;', title: 'Crear M\u00f3dulo IA', tag: 'Generador', desc: 'Crea nuevas clases y evaluaciones interactivas asistidas por IA.', href: '/docente/crear-modulo-ia/', bg: '#f5f3ff' },
    { emoji: '&#128274;', title: 'M\u00f3dulos Interactivos IA', tag: 'Sem\u00e1foro', desc: 'Activa, bloquea y replica m\u00f3dulos a los 10 paralelos.', href: findModelHref(['m\u00f3dulos interactivos ia', 'm\u00f3dulos interactivos', 'modulos interactivos'], '/admin/cursos/modulointeractivo/'), bg: '#fdf2f8' },
    { emoji: '&#9997;&#65039;', title: 'Sello y Firma', tag: 'Cuaderno', desc: 'Gestiona muestras de sello, firma, deberes y talleres del trimestre.', href: findModelHref(['muestras de sello y firma', 'muestras de sello', 'sello y firma'], '/admin/cursos/muestrasellofirma/'), bg: '#fffbeb' },
    { emoji: '&#128232;', title: 'Centro de Esquelas', tag: 'Notificaciones', desc: 'Revisa fugas e incumplimientos e imprime esquelas oficiales para el Tutor.', href: '/docente/esquelas/', bg: '#fff1f2' },
    { emoji: '&#128187;', title: 'Aula Virtual', tag: 'Vista Alumno', desc: 'Comprueba c\u00f3mo visualizan tus estudiantes sus m\u00f3dulos y calificaciones.', href: '/aula/', bg: '#f0f9ff', target: '_blank' }
  ];

  var grid = document.getElementById('nbCardsGrid');
  function renderCards(q) {
    if (!grid) return;
    grid.innerHTML = '';
    var needle = (q || '').trim().toLowerCase();
    cards.forEach(function (c) {
      if (needle && (c.title + ' ' + c.desc + ' ' + c.tag).toLowerCase().indexOf(needle) === -1) return;
      var a = document.createElement('a');
      a.className = 'nb-card';
      a.href = c.href;
      if (c.target) { a.target = c.target; a.rel = 'noopener'; }
      a.innerHTML =
        '<div>' +
          '<div class="nb-card-top">' +
            '<div class="nb-card-ico" style="--c-bg:' + c.bg + '">' + c.emoji + '</div>' +
            '<span class="nb-card-tag">' + c.tag + '</span>' +
          '</div>' +
          '<h3>' + c.title + '</h3>' +
          '<p>' + c.desc + '</p>' +
        '</div>' +
        '<div class="nb-card-foot"><span>Abrir</span><span>&rarr;</span></div>';
      grid.appendChild(a);
    });
  }
  renderCards('');
  var cardSearch = document.getElementById('nbCardSearch');
  if (cardSearch) cardSearch.addEventListener('input', function () { renderCards(cardSearch.value); });

  // Cajon lateral derecho
  function toggleDrawer(open) {
    drawer.classList.toggle('is-open', open);
    backdrop.classList.toggle('is-open', open);
  }
  if (openDrawerBtn) openDrawerBtn.addEventListener('click', function () { toggleDrawer(true); });
  if (closeDrawerBtn) closeDrawerBtn.addEventListener('click', function () { toggleDrawer(false); });
  if (backdrop) backdrop.addEventListener('click', function () {
    toggleDrawer(false);
    shell.classList.remove('is-mobile-open');
  });
  var dSearch = document.getElementById('nbDrawerSearch');
  if (dSearch) dSearch.addEventListener('input', function () {
    var q = dSearch.value.trim().toLowerCase();
    document.querySelectorAll('.js-nb-drow').forEach(function (r) {
      r.style.display = (!q || (r.dataset.name || '').indexOf(q) !== -1) ? 'flex' : 'none';
    });
  });

  // Compartir por WhatsApp
  var shareBtn = document.getElementById('nbShareWa');
  if (shareBtn) shareBtn.addEventListener('click', function () {
    var urlAula = window.location.origin + '/aula/';
    var msg = 'Plataforma Acad\u00e9mica Matem\u00e1tica BGU \u2014 U.E. T\u00e9cnica "Dr. Enrique Noboa"\n'
      + 'Ingresa al Aula Virtual de Estudiantes aqu\u00ed:\n' + urlAula;
    window.open('https://api.whatsapp.com/send?text=' + encodeURIComponent(msg), '_blank', 'noopener');
  });

  // Instalar app (PWA)
  var deferredPrompt = null;
  window.addEventListener('beforeinstallprompt', function (e) {
    e.preventDefault();
    deferredPrompt = e;
  });
  var installBtn = document.getElementById('nbInstallBtn');
  var installModal = document.getElementById('nbInstallModal');
  var closeInstall = document.getElementById('nbCloseInstall');
  var installBg = document.getElementById('nbInstallBg');
  if (installBtn) installBtn.addEventListener('click', function () {
    if (deferredPrompt) {
      deferredPrompt.prompt();
      deferredPrompt.userChoice.finally(function () { deferredPrompt = null; });
    } else if (installModal) {
      installModal.classList.add('is-open');
    }
  });
  if (closeInstall) closeInstall.addEventListener('click', function () { installModal.classList.remove('is-open'); });
  if (installBg) installBg.addEventListener('click', function () { installModal.classList.remove('is-open'); });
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
    print(f"[OK] {rel(p)} actualizado (Opcion A: pantalla completa, sin barras duplicadas + Buscar Estudiante).")


def main():
    step_diagnose()
    step_settings()
    step_base_site()
    step_admin_index()
    print("\n=== LISTO ===")
    print("Archivos modificados:")
    for a in ARCHIVOS_MODIFICADOS:
        print("  -", a)
    if ARCHIVOS_MODIFICADOS:
        files_cmd = " ".join(f'"{a}"' for a in ARCHIVOS_MODIFICADOS)
        print("\nPara subir a GitHub / Render ejecuta:")
        print(f"git add -- {files_cmd}")
        print('git commit -m "Opcion A: Inicio amplio sin barras duplicadas y Buscar Estudiante"')
        print("git push origin main")


if __name__ == "__main__":
    main()
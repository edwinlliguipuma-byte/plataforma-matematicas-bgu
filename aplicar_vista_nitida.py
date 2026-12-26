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
    bak = p.with_name(p.name + ".bak_nitido")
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

    if '"custom_css": "cursos/css/admin_pro.css"' in txt or "'custom_css': 'cursos/css/admin_pro.css'" in txt:
        txt = re.sub(
            r'^[ \t]*[\'"]custom_css[\'"]\s*:\s*[\'"]css/pro_admin_theme\.css[\'"]\s*,\s*\r?\n',
            '',
            txt,
            count=1,
            flags=re.MULTILINE,
        )

    txt = re.sub(
        r'([\'"]brand_colour[\'"]\s*:\s*)[\'"][^\'"]+[\'"]',
        r'\1"navbar-white"',
        txt,
        count=1,
    )
    txt = re.sub(
        r'([\'"]sidebar[\'"]\s*:\s*)[\'"][^\'"]+[\'"]',
        r'\1"sidebar-light-primary"',
        txt,
        count=1,
    )

    new_topmenu = '''"topmenu_links": [
        {"name": "📱 Control de Clase Offline", "url": "/docente/asistencia-offline/", "new_window": False},
        {"name": "📊 Panel Docente (Notas)", "url": "/docente/", "new_window": False},
        {"name": "📋 Sábana Trimestral", "url": "/docente/sabana-asistencia/", "new_window": False},
        {"name": "✨ Crear Módulo IA", "url": "/docente/crear-modulo-ia/", "new_window": False},
        {"name": "🎓 Aula Virtual", "url": "/aula/", "new_window": True},
    ],'''
    txt, _ = re.subn(
        r'"topmenu_links"\s*:\s*\[.*?\]\s*,',
        lambda _: new_topmenu,
        txt,
        count=1,
        flags=re.DOTALL,
    )

    if txt == orig:
        print(f"[INFO] {rel(p)}: ya estaba actualizado.")
        return

    write_utf8(p, txt)
    try:
        py_compile.compile(str(p), doraise=True)
        print(f"[OK] {rel(p)} actualizado a tema claro nitido y verificado.")
    except Exception as e:
        p.write_text(orig, encoding="utf-8", newline="\n")
        if rel(p) in ARCHIVOS_MODIFICADOS:
            ARCHIVOS_MODIFICADOS.remove(rel(p))
        raise RuntimeError(f"Error de sintaxis en settings.py (restaurado): {e}")


ADMIN_LIGHT_HEAD = r'''<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Plus+Jakarta+Sans:wght@600;700;800&display=swap" rel="stylesheet">
<style id="tema-nitido-admin">
  html, body {
    font-family: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif !important;
    -webkit-font-smoothing: antialiased !important;
    -moz-osx-font-smoothing: grayscale !important;
    text-rendering: optimizeLegibility !important;
  }
  html body:not(.dashboard):not(.nb-home) .main-sidebar,
  html body:not(.dashboard):not(.nb-home) .main-sidebar .sidebar {
    background: #ffffff !important;
    background-image: none !important;
    border-right: 1px solid #e2e8f0 !important;
    box-shadow: none !important;
  }
  html body:not(.dashboard):not(.nb-home) .brand-link {
    background: #ffffff !important;
    color: #0a0f1c !important;
    border-bottom: 1px solid #e2e8f0 !important;
    font-family: "Plus Jakarta Sans", "Inter", sans-serif !important;
    font-weight: 800 !important;
  }
  html body:not(.dashboard):not(.nb-home) .brand-link .brand-text {
    color: #0a0f1c !important;
    font-weight: 800 !important;
  }
  html body:not(.dashboard):not(.nb-home) .main-sidebar .user-panel {
    border-bottom: 1px solid #e2e8f0 !important;
  }
  html body:not(.dashboard):not(.nb-home) .main-sidebar .user-panel .info a {
    color: #0f172a !important;
    font-weight: 700 !important;
  }
  html body:not(.dashboard):not(.nb-home) .main-sidebar .nav-header {
    color: #64748b !important;
    font-weight: 700 !important;
    font-size: 0.72rem !important;
    letter-spacing: 0.06em !important;
    padding: 0.65rem 0.75rem 0.3rem !important;
  }
  html body:not(.dashboard):not(.nb-home) .main-sidebar .nav-sidebar .nav-item > .nav-link {
    color: #1e293b !important;
    border-radius: 10px !important;
    margin: 2px 8px !important;
    padding: 0.45rem 0.65rem !important;
    font-weight: 500 !important;
    transition: background 0.15s ease, color 0.15s ease !important;
  }
  html body:not(.dashboard):not(.nb-home) .main-sidebar .nav-sidebar .nav-item > .nav-link:hover {
    background: #f1f5f9 !important;
    color: #0a0f1c !important;
  }
  html body:not(.dashboard):not(.nb-home) .main-sidebar .nav-sidebar .nav-item > .nav-link.active {
    background: #eaf4fb !important;
    color: #1d4ed8 !important;
    font-weight: 700 !important;
    box-shadow: none !important;
  }
  html body:not(.dashboard):not(.nb-home) .main-sidebar .nav-sidebar .nav-link .nav-icon {
    color: #475569 !important;
    margin-right: 0.35rem !important;
  }
  html body:not(.dashboard):not(.nb-home) .main-sidebar .nav-sidebar .nav-link.active .nav-icon {
    color: #1d4ed8 !important;
  }
  body:not(.sidebar-collapse) .main-sidebar .nav-sidebar .nav-link p,
  .main-sidebar:hover .nav-sidebar .nav-link p {
    white-space: normal !important;
    overflow: visible !important;
    text-overflow: unset !important;
    line-height: 1.25 !important;
    font-size: 0.84rem !important;
    margin: 0 !important;
  }
  html body:not(.dashboard):not(.nb-home) .main-header {
    background: #ffffff !important;
    border-bottom: 1px solid #e2e8f0 !important;
    box-shadow: none !important;
  }
  @media (min-width: 992px) {
    html body .main-header .navbar-nav .nav-link {
      white-space: nowrap !important;
      font-size: 0.82rem !important;
      font-weight: 600 !important;
      color: #334155 !important;
      padding-left: 0.55rem !important;
      padding-right: 0.55rem !important;
    }
  }
  html body:not(.dashboard):not(.nb-home) .content-wrapper {
    background: #f8fafc !important;
  }
  html body.dashboard .main-sidebar,
  html body.dashboard aside.main-sidebar,
  html body.dashboard .main-header,
  html body.dashboard .main-footer,
  html body.dashboard .content-header,
  html body.dashboard #content-related,
  html body.dashboard .breadcrumbs,
  html body.dashboard #sidebar-overlay,
  html body.nb-home .main-sidebar,
  html body.nb-home aside.main-sidebar,
  html body.nb-home .main-header,
  html body.nb-home .main-footer,
  html body.nb-home .content-header,
  html body.nb-home #content-related,
  html body.nb-home .breadcrumbs,
  html body.nb-home #sidebar-overlay {
    display: none !important;
    width: 0 !important;
    visibility: hidden !important;
  }
  html body.dashboard .content-wrapper,
  html body.nb-home .content-wrapper {
    margin-left: 0 !important;
    margin-top: 0 !important;
    padding: 0 !important;
    background: #ffffff !important;
    min-height: 100vh !important;
  }
</style>'''


def step_base_site():
    p = ROOT / "templates" / "admin" / "base_site.html"
    if not p.exists():
        print(f"[INFO] No se encontro {rel(p)}")
        return
    txt = p.read_text(encoding="utf-8")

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
        nuevo = m.group(1) + m.group(2) + "\n" + ADMIN_LIGHT_HEAD + "\n" + m.group(3)
        txt = txt[:m.start()] + nuevo + txt[m.end():]
        inyectado = True
    elif not re.search(r'\{%\s*block\s+extrastyle\s*%\}', txt) and re.search(r'\{%\s*extends\s+', txt):
        txt = txt.rstrip() + "\n\n{% block extrastyle %}{{ block.super }}\n" + ADMIN_LIGHT_HEAD + "\n{% endblock %}\n"
        inyectado = True

    if inyectado:
        write_utf8(p, txt)
        print(f"[OK] {rel(p)} actualizado con tipografia nitida y menu claro sin recortes.")
    else:
        print(f"[INFO] {rel(p)}: se dejo intacto por estructura de bloques personalizada.")


INDEX_HTML = r'''{% extends "admin/base_site.html" %}
{% load i18n static log %}
{% block extrastyle %}{{ block.super }}
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Plus+Jakarta+Sans:wght@600;700;800&display=swap" rel="stylesheet">
<style>
  :root {
    --nb-bg: #ffffff;
    --nb-soft: #f8fafc;
    --nb-hero: #eaf4fb;
    --nb-hero-border: #bfd9eb;
    --nb-border: #e5e7eb;
    --nb-border-strong: #cbd5e1;
    --nb-ink: #0a0f1c;
    --nb-body: #475569;
    --nb-muted: #64748b;
    --nb-blue: #1d4ed8;
    --nb-blue-hover: #1e40af;
  }

  html, body {
    background: #ffffff !important;
    margin: 0 !important;
    padding: 0 !important;
    font-family: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif !important;
    color: var(--nb-ink) !important;
    -webkit-font-smoothing: antialiased !important;
    -moz-osx-font-smoothing: grayscale !important;
    text-rendering: optimizeLegibility !important;
  }
  html body.dashboard .main-sidebar,
  html body.dashboard aside.main-sidebar,
  html body.dashboard .main-header,
  html body.dashboard .main-footer,
  html body.dashboard .content-header,
  html body.dashboard #content-related,
  html body.dashboard .breadcrumbs,
  html body.dashboard #sidebar-overlay,
  html body.nb-home .main-sidebar,
  html body.nb-home aside.main-sidebar,
  html body.nb-home .main-header,
  html body.nb-home .main-footer,
  html body.nb-home .content-header,
  html body.nb-home #content-related,
  html body.nb-home .breadcrumbs,
  html body.nb-home #sidebar-overlay {
    display: none !important;
    visibility: hidden !important;
    width: 0 !important;
    height: 0 !important;
    pointer-events: none !important;
  }
  html body.dashboard .wrapper,
  html body.nb-home .wrapper {
    background: #ffffff !important;
    min-height: 100vh !important;
  }
  html body.dashboard .wrapper > .content-wrapper,
  html body.nb-home .wrapper > .content-wrapper {
    margin-left: 0 !important;
    margin-top: 0 !important;
    margin-bottom: 0 !important;
    padding: 0 !important;
    background: #ffffff !important;
    min-height: 100vh !important;
    border: none !important;
  }
  html body.dashboard .content-wrapper > .content,
  html body.dashboard .content > .container-fluid,
  html body.dashboard #content,
  html body.nb-home .content-wrapper > .content,
  html body.nb-home .content > .container-fluid,
  html body.nb-home #content {
    padding: 0 !important;
    margin: 0 !important;
    max-width: 100% !important;
    width: 100% !important;
  }
  html body.dashboard .content > .container-fluid > .row,
  html body.nb-home .content > .container-fluid > .row {
    margin: 0 !important;
  }
  html body.dashboard .content > .container-fluid > .row > [class*="col-"],
  html body.nb-home .content > .container-fluid > .row > [class*="col-"] {
    padding: 0 !important;
    max-width: 100% !important;
    flex: 0 0 100% !important;
  }

  .nb-shell {
    display: flex;
    min-height: 100vh;
    width: 100%;
    background: #ffffff;
    color: var(--nb-ink);
    position: relative;
  }

  .nb-sidebar {
    width: 272px;
    flex: 0 0 272px;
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
    gap: 10px;
    padding: 16px 16px 14px;
    border-bottom: 1px solid #f1f5f9;
    flex-shrink: 0;
  }
  .nb-brand-left {
    display: flex;
    align-items: center;
    gap: 10px;
    min-width: 0;
    text-decoration: none !important;
  }
  .nb-logo {
    width: 38px;
    height: 38px;
    border-radius: 12px;
    background: #eaf4fb;
    border: 1px solid #bfd9eb;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 20px;
    flex-shrink: 0;
  }
  .nb-brand-name {
    font-family: "Plus Jakarta Sans", "Inter", sans-serif;
    font-size: 15px;
    font-weight: 800;
    color: var(--nb-ink);
    line-height: 1.15;
    white-space: nowrap;
  }
  .nb-brand-sub {
    font-size: 11px;
    font-weight: 600;
    color: var(--nb-muted);
    line-height: 1.2;
    white-space: nowrap;
  }
  .nb-collapse-btn {
    width: 32px;
    height: 32px;
    border-radius: 999px;
    border: 1px solid transparent;
    background: transparent;
    color: #475569;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    cursor: pointer;
    flex-shrink: 0;
    transition: background 0.15s ease, color 0.15s ease;
  }
  .nb-collapse-btn:hover {
    background: #f1f5f9;
    color: var(--nb-ink);
  }

  .nb-status-box {
    padding: 12px 14px 14px;
    border-bottom: 1px solid #f1f5f9;
    flex-shrink: 0;
  }
  .nb-status-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 4px;
  }
  .nb-net-pill {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: 12px;
    font-weight: 700;
    color: #047857;
  }
  .nb-net-pill.is-offline { color: #b45309; }
  .nb-user-tag {
    font-size: 11.5px;
    font-weight: 600;
    color: #475569;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .nb-status-sub {
    font-size: 11.5px;
    color: var(--nb-muted);
    margin: 0 0 11px;
  }
  .nb-btn-blue-full {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 7px;
    width: 100%;
    padding: 10px 14px;
    border-radius: 999px;
    background: var(--nb-blue);
    color: #ffffff !important;
    font-family: "Plus Jakarta Sans", "Inter", sans-serif;
    font-size: 13px;
    font-weight: 700;
    text-decoration: none !important;
    border: 1px solid #1e40af;
    box-shadow: 0 2px 6px rgba(29, 78, 216, 0.22);
    transition: background 0.15s ease, transform 0.15s ease;
  }
  .nb-btn-blue-full:hover {
    background: var(--nb-blue-hover);
    color: #ffffff !important;
    transform: translateY(-1px);
  }

  .nb-nav {
    flex: 1 1 auto;
    overflow-y: auto;
    padding: 10px 10px 14px;
  }
  .nb-nav::-webkit-scrollbar { width: 6px; }
  .nb-nav::-webkit-scrollbar-thumb { background: #cbd5e1; border-radius: 999px; }
  .nb-nav-sec {
    font-size: 10.5px;
    font-weight: 800;
    letter-spacing: 0.07em;
    text-transform: uppercase;
    color: #94a3b8;
    padding: 10px 10px 5px;
    margin: 0;
  }
  .nb-nav-item {
    display: flex;
    align-items: flex-start;
    gap: 9px;
    padding: 8px 11px;
    border-radius: 10px;
    font-size: 13.5px;
    font-weight: 500;
    line-height: 1.28;
    color: #1e293b !important;
    text-decoration: none !important;
    margin-bottom: 2px;
    transition: background 0.14s ease, color 0.14s ease;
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
    font-size: 15px;
    line-height: 1.2;
    flex-shrink: 0;
    width: 20px;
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
    font-size: 10.5px;
    font-weight: 800;
    letter-spacing: 0.07em;
    text-transform: uppercase;
    color: #64748b;
    padding: 12px 10px 6px;
    cursor: pointer;
  }
  .nb-sys-toggle:hover { color: var(--nb-ink); }
  .nb-sys-list.is-hidden { display: none; }

  .nb-side-foot {
    padding: 12px 14px 14px;
    border-top: 1px solid #f1f5f9;
    background: #ffffff;
    display: flex;
    flex-direction: column;
    gap: 8px;
    flex-shrink: 0;
  }
  .nb-pill-outline {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 7px;
    width: 100%;
    padding: 8.5px 12px;
    border-radius: 999px;
    border: 1.5px solid #cbd5e1;
    background: #ffffff;
    color: var(--nb-ink) !important;
    font-size: 12.5px;
    font-weight: 700;
    cursor: pointer;
    text-decoration: none !important;
    transition: background 0.14s ease, border-color 0.14s ease;
  }
  .nb-pill-outline:hover {
    background: #f8fafc;
    border-color: #94a3b8;
  }
  .nb-logout-form {
    margin: 2px 0 0;
    display: flex;
    justify-content: center;
  }
  .nb-logout-btn {
    border: none;
    background: transparent;
    color: #64748b;
    font-size: 11.5px;
    font-weight: 600;
    cursor: pointer;
    padding: 2px 8px;
  }
  .nb-logout-btn:hover { color: #dc2626; }

  .nb-mobile-bar {
    display: none;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 11px 16px;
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
  .nb-expand-fab {
    display: none;
    align-items: center;
    gap: 6px;
    border: 1.5px solid #cbd5e1;
    background: #ffffff;
    color: var(--nb-ink);
    border-radius: 999px;
    padding: 6px 13px;
    font-size: 12.5px;
    font-weight: 700;
    cursor: pointer;
    margin-bottom: 14px;
  }
  .nb-shell.is-collapsed .nb-expand-fab {
    display: inline-flex;
  }

  .nb-main {
    flex: 1 1 auto;
    min-width: 0;
    background: #ffffff;
  }
  .nb-inner {
    max-width: 1160px;
    margin: 0 auto;
    padding: 28px 34px 44px;
  }
  .nb-kicker {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: #0369a1;
    background: #eaf4fb;
    border: 1px solid #c7dff0;
    padding: 4px 11px;
    border-radius: 999px;
    margin-bottom: 10px;
  }
  .nb-title {
    font-family: "Plus Jakarta Sans", "Inter", sans-serif;
    font-size: 36px;
    font-weight: 800;
    color: var(--nb-ink);
    letter-spacing: -0.03em;
    line-height: 1.08;
    margin: 0 0 8px;
  }
  .nb-subtitle {
    font-size: 15.5px;
    color: var(--nb-body);
    line-height: 1.45;
    margin: 0 0 18px;
    max-width: 720px;
  }
  .nb-top-actions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
    margin-bottom: 22px;
  }
  .nb-action-pill {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    padding: 8.5px 16px;
    border-radius: 999px;
    border: 1.5px solid #0a0f1c;
    background: #ffffff;
    color: #0a0f1c !important;
    font-size: 13.5px;
    font-weight: 700;
    cursor: pointer;
    text-decoration: none !important;
    transition: background 0.14s ease, transform 0.14s ease;
  }
  .nb-action-pill:hover {
    background: #f1f5f9;
    transform: translateY(-1px);
  }
  .nb-action-pill.is-soft {
    border-color: #cbd5e1;
    color: #334155 !important;
    font-weight: 600;
  }

  .nb-hero {
    background: var(--nb-hero);
    border: 1.5px solid var(--nb-hero-border);
    border-radius: 22px;
    padding: 28px 30px;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 24px;
    margin-bottom: 28px;
  }
  .nb-hero-copy {
    flex: 1 1 360px;
    min-width: 0;
  }
  .nb-hero-badge {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 11px;
    font-weight: 800;
    letter-spacing: 0.05em;
    text-transform: uppercase;
    color: #047857;
    background: #ffffff;
    border: 1px solid #a7f3d0;
    padding: 3.5px 10px;
    border-radius: 999px;
    margin-bottom: 10px;
  }
  .nb-hero h2 {
    font-family: "Plus Jakarta Sans", "Inter", sans-serif;
    font-size: 29px;
    font-weight: 800;
    color: var(--nb-ink);
    letter-spacing: -0.025em;
    line-height: 1.12;
    margin: 0 0 8px;
  }
  .nb-hero p {
    font-size: 14.5px;
    color: #334155;
    line-height: 1.5;
    margin: 0 0 12px;
    max-width: 560px;
  }
  .nb-hero-chips {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .nb-chip {
    font-size: 11.5px;
    font-weight: 700;
    color: #0f172a;
    background: rgba(255, 255, 255, 0.88);
    border: 1px solid #c7dff0;
    padding: 4px 10px;
    border-radius: 999px;
  }
  .nb-hero-btns {
    display: flex;
    flex-direction: column;
    gap: 10px;
    min-width: 252px;
    flex-shrink: 0;
  }
  .nb-btn-primary {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
    padding: 13px 22px;
    border-radius: 999px;
    background: var(--nb-blue);
    color: #ffffff !important;
    font-family: "Plus Jakarta Sans", "Inter", sans-serif;
    font-size: 14.5px;
    font-weight: 700;
    text-decoration: none !important;
    border: none;
    box-shadow: 0 4px 12px rgba(29, 78, 216, 0.25);
    transition: background 0.15s ease, transform 0.15s ease;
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
    padding: 12.5px 22px;
    border-radius: 999px;
    background: #111827;
    color: #ffffff !important;
    font-family: "Plus Jakarta Sans", "Inter", sans-serif;
    font-size: 14px;
    font-weight: 700;
    text-decoration: none !important;
    border: none;
    transition: background 0.15s ease, transform 0.15s ease;
  }
  .nb-btn-dark:hover {
    background: #000000;
    transform: translateY(-1px);
  }

  .nb-sec-head {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    margin-bottom: 14px;
  }
  .nb-sec-title {
    font-family: "Plus Jakarta Sans", "Inter", sans-serif;
    font-size: 23px;
    font-weight: 800;
    color: var(--nb-ink);
    letter-spacing: -0.02em;
    margin: 0;
  }
  .nb-filter {
    width: 240px;
    max-width: 100%;
    padding: 8px 14px;
    border-radius: 999px;
    border: 1.5px solid #cbd5e1;
    font-size: 13px;
    color: var(--nb-ink);
    background: #ffffff;
    outline: none;
  }
  .nb-filter:focus {
    border-color: var(--nb-blue);
    box-shadow: 0 0 0 3px rgba(29, 78, 216, 0.12);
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
    transition: border-color 0.16s ease, box-shadow 0.16s ease, transform 0.16s ease;
  }
  .nb-card:hover {
    border-color: #60a5fa;
    box-shadow: 0 10px 24px rgba(15, 23, 42, 0.06);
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
    font-size: 11px;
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
    margin: 0 0 3px;
    line-height: 1.25;
  }
  .nb-card p {
    font-size: 12.8px;
    color: var(--nb-body);
    line-height: 1.4;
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

  .nb-backdrop {
    position: fixed;
    inset: 0;
    background: rgba(10, 15, 28, 0.42);
    opacity: 0;
    pointer-events: none;
    transition: opacity 0.2s ease;
    z-index: 1040;
  }
  .nb-backdrop.is-open {
    opacity: 1;
    pointer-events: auto;
  }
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
    box-sizing: border-box;
    padding: 10px 14px;
    border: 1.5px solid #cbd5e1;
    border-radius: 10px;
    font-size: 13px;
    margin-bottom: 14px;
    outline: none;
  }
  .nb-search-in:focus { border-color: var(--nb-blue); }
  .nb-dsec {
    font-size: 11px;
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
  .nb-drow a.nb-dname {
    font-size: 13px;
    font-weight: 600;
    color: #1e293b;
    text-decoration: none;
  }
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

  @media (max-width: 1120px) {
    .nb-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .nb-inner { padding: 24px 22px 38px; }
  }
  @media (max-width: 991px) {
    .nb-mobile-bar { display: flex; }
    .nb-sidebar {
      position: fixed;
      left: 0;
      top: 0;
      bottom: 0;
      width: 284px;
      max-width: 86vw;
      transform: translateX(-105%);
      box-shadow: 0 20px 50px rgba(15, 23, 42, 0.24);
      z-index: 1050;
    }
    .nb-shell.is-mobile-open .nb-sidebar { transform: translateX(0); }
    .nb-shell.is-collapsed .nb-sidebar { width: 284px; flex-basis: 284px; }
    .nb-shell.is-collapsed .nb-expand-fab { display: none; }
    .nb-title { font-size: 28px; }
    .nb-hero { padding: 22px; }
    .nb-hero h2 { font-size: 24px; }
    .nb-hero-btns { width: 100%; min-width: 0; }
  }
  @media (max-width: 600px) {
    .nb-grid { grid-template-columns: 1fr; }
    .nb-inner { padding: 18px 14px 34px; }
  }
</style>
{% endblock %}

{% block content %}
<script>
  (function () {
    document.body.classList.add('nb-home');
    function ocultarChromeAdmin() {
      var sels = ['.main-sidebar', 'aside.main-sidebar', '.main-header', '.main-footer', '.content-header', '#content-related', '.breadcrumbs', '#sidebar-overlay'];
      sels.forEach(function (s) {
        document.querySelectorAll(s).forEach(function (el) {
          el.style.setProperty('display', 'none', 'important');
        });
      });
      var cw = document.querySelector('.content-wrapper');
      if (cw) {
        cw.style.setProperty('margin-left', '0', 'important');
        cw.style.setProperty('margin-top', '0', 'important');
        cw.style.setProperty('padding', '0', 'important');
        cw.style.setProperty('background', '#ffffff', 'important');
      }
    }
    ocultarChromeAdmin();
    document.addEventListener('DOMContentLoaded', ocultarChromeAdmin);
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
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M15 18l-6-6 6-6"/></svg>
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

      <button type="button" class="nb-sys-toggle" id="nbSysToggle" aria-expanded="true">
        <span>Tablas del sistema</span>
        <span id="nbSysArrow">&#9662;</span>
      </button>
      <div class="nb-sys-list" id="nbSysList">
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

    <div class="nb-inner">
      <button type="button" class="nb-expand-fab" id="nbExpandBtn">&#9776; Mostrar men&uacute;</button>

      <div class="nb-kicker">U.E.T. &ldquo;Dr. Enrique Noboa&rdquo; &bull; Matem&aacute;tica BGU</div>
      <h1 class="nb-title">Centro Docente Matem&aacute;tica BGU</h1>
      <p class="nb-subtitle">Asistencia, pizarra, deberes, talleres, notas y m&oacute;dulos IA con vista n&iacute;tida y acceso directo desde tu computadora o celular.</p>

      <div class="nb-top-actions">
        <button type="button" class="nb-action-pill" id="nbOpenDrawer">&#128340; Tablas y Movimientos</button>
        <a href="/docente/sabana-asistencia/" class="nb-action-pill is-soft">&#128203; S&aacute;bana Trimestral</a>
        <a href="/aula/" target="_blank" rel="noopener" class="nb-action-pill is-soft">&#127891; Aula Virtual &nearr;</a>
      </div>

      <section class="nb-hero" aria-label="Acceso principal">
        <div class="nb-hero-copy">
          <span class="nb-hero-badge">&#128994; Principal &bull; Msc. Edwin Lliguipuma</span>
          <h2>Control de Clase Offline</h2>
          <p>Registra asistencia diaria (P, A, J, F y FG con Esquela de Fuga), pizarra multi-nota, deberes y talleres por parcial con sincronizaci&oacute;n autom&aacute;tica.</p>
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
    <a href="/docente/asistencia-offline/" class="nb-btn-primary" style="width:100%;box-sizing:border-box;">&#128241; Ir a Control de Clase Offline &rarr;</a>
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

  var sysToggle = document.getElementById('nbSysToggle');
  var sysList = document.getElementById('nbSysList');
  var sysArrow = document.getElementById('nbSysArrow');
  if (sysToggle && sysList) sysToggle.addEventListener('click', function () {
    var hidden = sysList.classList.toggle('is-hidden');
    sysToggle.setAttribute('aria-expanded', hidden ? 'false' : 'true');
    if (sysArrow) sysArrow.innerHTML = hidden ? '&#9656;' : '&#9662;';
  });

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

  var sysLinks = Array.from(document.querySelectorAll('#nbSysList a[href]'));
  function findModelHref(keywords, fallback) {
    for (var j = 0; j < keywords.length; j++) {
      for (var i = 0; i < sysLinks.length; i++) {
        var t = (sysLinks[i].dataset.modelName || sysLinks[i].textContent || '').toLowerCase();
        if (t.indexOf(keywords[j]) !== -1) return sysLinks[i].getAttribute('href');
      }
    }
    return fallback;
  }

  var cards = [
    { emoji: '📋', title: 'Sábana Trimestral', tag: 'Reporte', desc: 'Asistencia, pizarra, deberes y talleres consolidados por curso.', href: '/docente/sabana-asistencia/', bg: '#eaf4fb' },
    { emoji: '🎓', title: 'Mis 10 Cursos BGU', tag: 'Portales', desc: 'Enlaces fijos de estudiantes y mensajes rápidos para WhatsApp.', href: findModelHref(['cursos bgu', 'curso'], '/admin/cursos/cursobgu/'), bg: '#eff6ff' },
    { emoji: '📈', title: 'Promedios Trimestrales', tag: 'I, II y III Trim.', desc: 'Promedios oficiales de Matemática para el Portal Estudiantil.', href: '/docente/promedios-trimestrales/', bg: '#ecfdf5' },
    { emoji: '✨', title: 'Crear Módulo IA', tag: 'Generador', desc: 'Crea nuevas clases y evaluaciones interactivas con IA.', href: '/docente/crear-modulo-ia/', bg: '#f5f3ff' },
    { emoji: '🔒', title: 'Módulos Interactivos IA', tag: 'Semáforo', desc: 'Activa, bloquea y replica módulos a los 10 paralelos.', href: findModelHref(['módulos interactivos', 'modulos interactivos'], '/admin/cursos/modulointeractivo/'), bg: '#fdf2f8' },
    { emoji: '✍️', title: 'Sello y Firma', tag: 'Cuaderno', desc: 'Muestras de sellos, firmas, deberes y talleres del trimestre.', href: findModelHref(['muestras de sello', 'sello y firma'], '/admin/cursos/muestrasellofirma/'), bg: '#fffbeb' },
    { emoji: '📨', title: 'Centro de Esquelas', tag: 'Notificaciones', desc: 'Revisa fugas e incumplimientos e imprime esquelas oficiales.', href: '/docente/esquelas/', bg: '#fff1f2' },
    { emoji: '📊', title: 'Panel Docente (Notas)', tag: 'Integral', desc: 'Notas, cuadernos sellados, asistencia ponderada y Excel.', href: '/docente/', bg: '#eff6ff' },
    { emoji: '💻', title: 'Aula Virtual', tag: 'Vista Alumno', desc: 'Comprueba cómo ven tus estudiantes sus módulos y notas.', href: '/aula/', bg: '#f0f9ff', target: '_blank' }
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
          '<h3 style="margin-top:10px;">' + c.title + '</h3>' +
          '<p>' + c.desc + '</p>' +
        '</div>' +
        '<div class="nb-card-foot"><span>Abrir</span><span>&rarr;</span></div>';
      grid.appendChild(a);
    });
  }
  renderCards('');
  var cardSearch = document.getElementById('nbCardSearch');
  if (cardSearch) cardSearch.addEventListener('input', function () { renderCards(cardSearch.value); });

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
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') {
      toggleDrawer(false);
      shell.classList.remove('is-mobile-open');
      installModal.classList.remove('is-open');
    }
  });
  var dSearch = document.getElementById('nbDrawerSearch');
  if (dSearch) dSearch.addEventListener('input', function () {
    var q = dSearch.value.trim().toLowerCase();
    document.querySelectorAll('.js-nb-drow').forEach(function (r) {
      r.style.display = (!q || (r.dataset.name || '').indexOf(q) !== -1) ? 'flex' : 'none';
    });
  });

  var shareBtn = document.getElementById('nbShareWa');
  if (shareBtn) shareBtn.addEventListener('click', function () {
    var urlAula = window.location.origin + '/aula/';
    var msg = 'Plataforma Académica Matemática BGU — U.E. Técnica "Dr. Enrique Noboa"\n'
      + 'Ingresa al Aula Virtual de Estudiantes aquí:\n' + urlAula;
    window.open('https://api.whatsapp.com/send?text=' + encodeURIComponent(msg), '_blank', 'noopener');
  });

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
    print(f"[OK] {rel(p)} rediseñado con vista blanca nitida, menu plegable y hero celeste.")


OFFLINE_LIGHT_STYLE = r'''<style id="tema-claro-offline">
  html.theme-light { color-scheme: light; }
  html:not(.theme-light) { color-scheme: dark; }
  html.theme-light body {
    background: #f8fafc !important;
    color: #0f172a !important;
    -webkit-font-smoothing: antialiased;
  }
  html.theme-light .bg-gradient-to-r.from-slate-900 {
    background: #eaf4fb !important;
    border-color: #bfd9eb !important;
    box-shadow: 0 2px 10px rgba(15, 23, 42, 0.05) !important;
  }
  html.theme-light .bg-gradient-to-r.from-slate-900 h1 { color: #0a0f1c !important; }
  html.theme-light .bg-gradient-to-r.from-slate-900 .text-amber-400 { color: #0369a1 !important; }
  html.theme-light .bg-gradient-to-r.from-slate-900 .text-cyan-300 { color: #1d4ed8 !important; }
  html.theme-light .bg-gradient-to-r.from-slate-900 label { color: #475569 !important; }

  html.theme-light #badgeConexion.bg-emerald-950 { background: #ecfdf5 !important; color: #047857 !important; border-color: #6ee7b7 !important; }
  html.theme-light #badgeConexion.bg-amber-950 { background: #fffbeb !important; color: #b45309 !important; border-color: #fcd34d !important; }
  html.theme-light a.bg-slate-900,
  html.theme-light button#btnTemaOffline {
    background: #ffffff !important;
    color: #0f172a !important;
    border-color: #cbd5e1 !important;
  }
  html.theme-light a.bg-slate-900:hover,
  html.theme-light button#btnTemaOffline:hover { background: #f1f5f9 !important; }

  html.theme-light select,
  html.theme-light input[type="text"],
  html.theme-light input[type="date"],
  html.theme-light input[type="number"] {
    background: #ffffff !important;
    color: #0a0f1c !important;
    border-color: #cbd5e1 !important;
  }
  html.theme-light select:focus,
  html.theme-light input:focus {
    border-color: #1d4ed8 !important;
    outline: none !important;
    box-shadow: 0 0 0 2px rgba(29, 78, 216, 0.14) !important;
  }
  html.theme-light input::placeholder { color: #94a3b8 !important; }

  html.theme-light button.tab-btn.bg-slate-800 {
    background: #ffffff !important;
    color: #334155 !important;
    border-color: #c7dff0 !important;
  }
  html.theme-light button.tab-btn.bg-slate-800:hover {
    background: #f1f5f9 !important;
    color: #0f172a !important;
  }

  html.theme-light #contenedorEstudiantes > div.bg-slate-900 {
    background: #ffffff !important;
    border-color: #e2e8f0 !important;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04) !important;
  }
  html.theme-light #contenedorEstudiantes > div.bg-slate-900:hover { border-color: #cbd5e1 !important; }
  html.theme-light #contenedorEstudiantes p.text-white,
  html.theme-light #contenedorEstudiantes span.text-white { color: #0a0f1c !important; }
  html.theme-light #contenedorEstudiantes .text-slate-400,
  html.theme-light #contenedorEstudiantes .text-slate-500 { color: #64748b !important; }
  html.theme-light #contenedorEstudiantes .border-slate-800,
  html.theme-light #contenedorEstudiantes .border-slate-800\/80 { border-color: #e2e8f0 !important; }

  html.theme-light #contenedorEstudiantes .bg-slate-950\/75 {
    background: #f8fafc !important;
    border-color: #e2e8f0 !important;
  }
  html.theme-light #contenedorEstudiantes .border-pink-800\/70 { border-color: #f9a8d4 !important; }
  html.theme-light #contenedorEstudiantes .border-dashed { color: #475569 !important; }

  html.theme-light #contenedorEstudiantes button.bg-slate-950 {
    background: #f8fafc !important;
    color: #1e293b !important;
    border-color: #cbd5e1 !important;
  }
  html.theme-light #contenedorEstudiantes button.bg-slate-950:hover {
    background: #e2e8f0 !important;
    color: #0a0f1c !important;
  }
  html.theme-light #contenedorEstudiantes button.bg-slate-800,
  html.theme-light #contenedorEstudiantes a.bg-slate-800 {
    background: #ffffff !important;
    color: #0f172a !important;
    border-color: #cbd5e1 !important;
  }
  html.theme-light button.bg-slate-900.border-pink-700 {
    background: #ffffff !important;
    color: #9d174d !important;
    border-color: #f472b6 !important;
  }

  html.theme-light .bg-emerald-950 { background: #ecfdf5 !important; color: #047857 !important; border-color: #6ee7b7 !important; }
  html.theme-light .bg-amber-950 { background: #fffbeb !important; color: #b45309 !important; border-color: #fcd34d !important; }
  html.theme-light .bg-blue-950 { background: #eff6ff !important; color: #1d4ed8 !important; border-color: #93c5fd !important; }
  html.theme-light .bg-red-950 { background: #fef2f2 !important; color: #b91c1c !important; border-color: #fca5a5 !important; }
  html.theme-light .bg-rose-950 { background: #fff1f2 !important; color: #be123c !important; border-color: #fda4af !important; }
  html.theme-light .bg-indigo-950 { background: #eef2ff !important; color: #4338ca !important; border-color: #a5b4fc !important; }
  html.theme-light .bg-teal-950 { background: #f0fdfa !important; color: #0f766e !important; border-color: #5eead4 !important; }
  html.theme-light .bg-emerald-900 { background: #d1fae5 !important; color: #065f46 !important; border-color: #6ee7b7 !important; }
  html.theme-light .bg-amber-900 { background: #fef3c7 !important; color: #92400e !important; border-color: #fcd34d !important; }
  html.theme-light .bg-orange-900 { background: #ffedd5 !important; color: #9a3412 !important; border-color: #fdba74 !important; }
  html.theme-light .bg-red-900 { background: #fee2e2 !important; color: #991b1b !important; border-color: #fca5a5 !important; }
  html.theme-light #contenedorEstudiantes .bg-slate-800.text-slate-400 {
    background: #f1f5f9 !important;
    color: #475569 !important;
    border-color: #cbd5e1 !important;
  }

  html.theme-light #ayuda_asistencia { background: #eaf4fb !important; border-color: #bfd9eb !important; color: #0c4a6e !important; }
  html.theme-light #ayuda_pizarra { background: #fffbeb !important; border-color: #fde68a !important; color: #78350f !important; }
  html.theme-light #ayuda_deberes { background: #eef2ff !important; border-color: #c7d2fe !important; color: #312e81 !important; }
  html.theme-light #ayuda_deberes .text-indigo-200 { color: #3730a3 !important; }
  html.theme-light #ayuda_deberes .bg-indigo-900\/60 { background: #e0e7ff !important; color: #312e81 !important; }
  html.theme-light #ayuda_taller_ind { background: #f0fdfa !important; border-color: #99f6e4 !important; color: #134e4a !important; }
  html.theme-light #ayuda_taller_ind .text-teal-200 { color: #0f766e !important; }
  html.theme-light #ayuda_taller_grp { background: #fdf2f8 !important; border-color: #fbcfe8 !important; color: #831843 !important; }
  html.theme-light #ayuda_taller_grp .text-pink-100,
  html.theme-light #ayuda_taller_grp .text-pink-200,
  html.theme-light #ayuda_taller_grp .text-pink-200\/90 { color: #9d174d !important; }

  html.theme-light .bg-rose-950\/60 { background: #fff1f2 !important; border-color: #fb7185 !important; }
  html.theme-light .bg-rose-950\/60 .text-rose-200 { color: #9f1239 !important; }
  html.theme-light .bg-rose-950\/60 .text-rose-300 { color: #be123c !important; }

  html.theme-light #bloque-institucional-esquela {
    background: #f1f5f9 !important;
    border-color: #e2e8f0 !important;
    color: #334155 !important;
  }
  html.theme-light #bloque-institucional-esquela .text-slate-100 { color: #0a0f1c !important; }
  html.theme-light .fixed.bottom-0 {
    background: rgba(255, 255, 255, 0.96) !important;
    border-top-color: #e2e8f0 !important;
    box-shadow: 0 -4px 16px rgba(15, 23, 42, 0.06) !important;
  }
  html.theme-light .fixed.bottom-0 .text-slate-400 { color: #475569 !important; }
  html.theme-light .fixed.bottom-0 #contadorPendientes { color: #b45309 !important; }
  html.theme-light .fixed.bottom-0 a.bg-slate-800 {
    background: #f1f5f9 !important;
    color: #0f172a !important;
    border-color: #cbd5e1 !important;
  }
  html.theme-light .fixed.bottom-0 a#linkControlTrimestral { color: #0369a1 !important; }
</style>'''

OFFLINE_EARLY_THEME_JS = (
    '<script id="js-tema-offline-init">'
    '(function(){try{'
    'if(localStorage.getItem("bgu_offline_theme")!=="dark"){document.documentElement.classList.add("theme-light");}'
    '}catch(e){document.documentElement.classList.add("theme-light");}})();'
    '</script>'
)

OFFLINE_TOGGLE_JS = r'''<script id="js-tema-offline">
(function () {
  function syncBtnTema() {
    var b = document.getElementById('btnTemaOffline');
    if (!b) return;
    var claro = document.documentElement.classList.contains('theme-light');
    b.innerHTML = claro ? '&#127769; <span class="hidden sm:inline">Oscuro</span>' : '&#9728;&#65039; <span class="hidden sm:inline">Claro</span>';
    b.title = claro ? 'Cambiar a modo oscuro' : 'Cambiar a modo claro';
  }
  window.alternarTemaOffline = function () {
    var claro = document.documentElement.classList.toggle('theme-light');
    try { localStorage.setItem('bgu_offline_theme', claro ? 'light' : 'dark'); } catch (e) {}
    syncBtnTema();
  };
  syncBtnTema();
})();
</script>'''


def step_offline_html():
    p = ROOT / "cursos" / "templates" / "cursos" / "asistencia_offline.html"
    if not p.exists():
        print(f"[AVISO] No se encontro {rel(p)}")
        return
    txt = p.read_text(encoding="utf-8")

    txt = re.sub(r'<style id="tema-claro-offline">.*?</style>\s*', '', txt, flags=re.DOTALL)
    txt = re.sub(r'<script id="js-tema-offline-init">.*?</script>\s*', '', txt, flags=re.DOTALL)
    txt = re.sub(r'<script id="js-tema-offline">.*?</script>\s*', '', txt, flags=re.DOTALL)
    txt = re.sub(r'<button type="button" id="btnTemaOffline".*?</button>', '', txt, flags=re.DOTALL)

    if "</head>" not in txt:
        raise RuntimeError("No se encontro </head> en asistencia_offline.html")
    txt = txt.replace("</head>", OFFLINE_LIGHT_STYLE + "\n" + OFFLINE_EARLY_THEME_JS + "\n</head>", 1)

    btn_tema = (
        '<button type="button" id="btnTemaOffline" onclick="alternarTemaOffline()" '
        'class="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-extrabold '
        'bg-slate-900 hover:bg-slate-800 text-slate-200 border border-slate-700 whitespace-nowrap cursor-pointer" '
        'style="min-height:32px;">&#127769; <span class="hidden sm:inline">Oscuro</span></button>'
    )
    target_badge = '<span id="badgeConexion"'
    if '<a href="/admin/"' in txt and target_badge in txt:
        txt = txt.replace(target_badge, btn_tema + target_badge, 1)
    elif target_badge in txt:
        idx_s = txt.find(target_badge)
        idx_e = txt.find("</span>", idx_s) + len("</span>")
        orig_span = txt[idx_s:idx_e]
        wrapped = (
            '<div class="flex items-center gap-1.5 shrink-0">'
            '<a href="/admin/" class="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] '
            'font-extrabold bg-slate-900 hover:bg-slate-800 text-slate-200 border border-slate-700 whitespace-nowrap" '
            'style="min-height:32px;">&#127968; <span class="hidden sm:inline">Inicio</span></a>'
            + btn_tema + orig_span + '</div>'
        )
        txt = txt[:idx_s] + wrapped + txt[idx_e:]

    if "</body>" in txt:
        txt = txt.replace("</body>", OFFLINE_TOGGLE_JS + "\n</body>", 1)
    else:
        txt = txt + "\n" + OFFLINE_TOGGLE_JS

    write_utf8(p, txt)
    print(f"[OK] {rel(p)} actualizado con modo claro nitido por defecto y boton Claro/Oscuro.")


def main():
    step_settings()
    step_base_site()
    step_admin_index()
    step_offline_html()
    print("\n=== LISTO ===")
    print("Archivos modificados:")
    for a in ARCHIVOS_MODIFICADOS:
        print("  -", a)
    if ARCHIVOS_MODIFICADOS:
        files_cmd = " ".join(f'"{a}"' for a in ARCHIVOS_MODIFICADOS)
        print("\nPara subir a GitHub / Render ejecuta:")
        print(f"git add -- {files_cmd}")
        print('git commit -m "Inicio blanco nitido con menu plegable y Control de Clase Claro/Oscuro"')
        print("git push origin main")


if __name__ == "__main__":
    main()
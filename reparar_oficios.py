import ast
from pathlib import Path

up = Path("cursos/urls.py")
content = up.read_text(encoding="utf-8")

# 1) Eliminar la linea rota (la que usa "cursos.oficios.")
lineas = [ln for ln in content.splitlines() if "cursos.oficios.generar_oficio_word" not in ln]
content = "\n".join(lineas) + "\n"

# 2) Anadir el bloque de registro siguiendo TU PATRON (igual que _registrar_rutas_nivelacion_3ero)
bloque = """

# === OFICIOS WORD (6 INSUMOS) ===
def _registrar_rutas_oficios():
    from django.urls import path as _p_of
    from cursos.oficios import generar_oficio_word as _vista_oficio
    rutas_ex = {str(getattr(getattr(p, "pattern", None), "_route", "")) for p in urlpatterns}
    if "docente/oficio/<int:estudiante_id>/" not in rutas_ex:
        urlpatterns.insert(0, _p_of("docente/oficio/<int:estudiante_id>/", _vista_oficio, name="vista_generar_oficio"))

_registrar_rutas_oficios()
"""

content = content.rstrip() + bloque
up.write_text(content, encoding="utf-8")

# 3) Validar sintaxis
try:
    ast.parse(content)
    print("[OK] cursos/urls.py reparado y sintacticamente valido")
except SyntaxError as e:
    print(f"[ERROR] urls.py sigue invalido -> linea {e.lineno}: {e.msg}")

# 4) Verificar que oficios.py existe y tiene la vista
of = Path("cursos/oficios.py")
if of.exists() and "generar_oficio_word" in of.read_text(encoding="utf-8"):
    print("[OK] cursos/oficios.py contiene generar_oficio_word")
else:
    print("[ERROR] Falta cursos/oficios.py o la vista no esta definida")

# 5) Verificar python-docx instalado localmente
try:
    import docx
    print(f"[OK] python-docx instalado (version {docx.__version__ if hasattr(docx, '__version__') else 'OK'})")
except ImportError:
    print("[AVISO] python-docx NO instalado localmente. Ejecuta: pip install python-docx")

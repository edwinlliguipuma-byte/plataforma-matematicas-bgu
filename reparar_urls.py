import ast
from pathlib import Path

# Reparar urls.py
up = Path('cursos/urls.py')
content = up.read_text(encoding='utf-8')

# Eliminar cualquier inserción previa de la ruta oficio
lineas = [ln for ln in content.splitlines() if 'docente/oficio/' not in ln]
content = '\n'.join(lineas) + '\n'

# Insertar la ruta antes del cierre de urlpatterns
try:
    tree = ast.parse(content)
    end_line = None
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.List):
            for t in node.targets:
                if getattr(t, 'id', '') == 'urlpatterns':
                    end_line = node.value.end_lineno
    
    if end_line is None:
        print('[ERROR] No se encontró urlpatterns = [...]')
        exit(1)
    
    lineas = content.splitlines()
    ruta = "    path('docente/oficio/<int:estudiante_id>/', cursos.oficios.generar_oficio_word, name='vista_generar_oficio'),"
    
    if ']' not in lineas[end_line - 1]:
        print(f'[ERROR] Línea {end_line} no contiene el cierre de la lista')
        exit(1)
    
    lineas.insert(end_line - 1, ruta)
    up.write_text('\n'.join(lineas) + '\n', encoding='utf-8')
    print(f'[OK] Ruta insertada correctamente (antes de urlpatterns, línea {end_line})')
    
    # Revalidar
    ast.parse(up.read_text(encoding='utf-8'))
    print('[OK] urls.py es sintácticamente válido')
except Exception as e:
    print(f'[ERROR] {e}')
    exit(1)

# Garantizar python-docx en requirements.txt
req = Path('requirements.txt')
if req.exists():
    txt = req.read_text(encoding='utf-8')
    if 'python-docx' not in txt:
        req.write_text(txt.rstrip('\n') + '\npython-docx>=1.1.0\n', encoding='utf-8')
        print('[OK] python-docx añadido a requirements.txt')
    else:
        print('[OK] python-docx ya está en requirements.txt')
else:
    print('[AVISO] No existe requirements.txt')

print('=== REPARACIÓN COMPLETA ===')

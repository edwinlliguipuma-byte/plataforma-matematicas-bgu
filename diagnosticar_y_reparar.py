import shutil
from pathlib import Path

html = Path("cursos/templates/cursos/panel_docente.html")
if not html.exists():
    print("[ERROR] No existe el archivo")
    raise SystemExit(1)

backup = html.with_suffix(".html.bak_diagnostico")
shutil.copy2(html, backup)
print("[OK] Backup: " + backup.name)

# Leer como bytes crudos
raw = html.read_bytes()

# Buscar secuencias mojibake comunes y mostrar contexto
print("\n=== DIAGNOSTICO: buscando secuencias mojibake ===")
secuencias_a_buscar = [
    (b"\xc3\x83\xe2\x80\xb0", "T?? -> ?"),
    (b"\xc3\x83\xc2\x89", "T?? -> ? (doble)"),
    (b"\xc3\xa2\xe2\x82\xac\xe2\x80\x9c", "??? -> comilla"),
    (b"\xc3\xa2\xe2\x82\xac\xe2\x80\x9d", "?? -> comilla"),
    (b"\xc3\xa2\xe2\x82\xac\xe2\x80\x98", "??? -> comilla"),
    (b"\xc3\xa2\xe2\x82\xac\xe2\x80\x99", "??? -> comilla"),
    (b"\xc3\xa2\xe2\x82\xac\xe2\x80\x94", "??" -> guion"),
    (b"\xc3\xa2\xe2\x82\xac\xe2\x80\x93", "??" -> guion"),
    (b"\xc3\xa2\xe2\x82\xac\xe2\x80\xa2", "??? -> bullet"),
    (b"\xc3\xa2\xe2\x82\xac\xe2\x84\xa2", "??? -> bullet alt"),
]

for sec, desc in secuencias_a_buscar:
    if sec in raw:
        count = raw.count(sec)
        print(f"  [{count}x] {desc} :: bytes {sec.hex()}")
        # Mostrar contexto (10 bytes antes y despu?s)
        idx = raw.find(sec)
        contexto = raw[max(0, idx-10):idx+len(sec)+10]
        print(f"       contexto: {contexto}")

# Tabla exhaustiva de reemplazos
replacements = [
    # Tildes may?sculas
    (b"\xc3\x83\xe2\x80\xb0", b"\xc3\x89"),  # ?? -> ?
    (b"\xc3\x83\xc2\x89", b"\xc3\x89"),      # ?? -> ? (doble codificaci?n)
    (b"\xc3\x83\xc2\x8d", b"\xc3\x8d"),      # ? -> ?
    (b"\xc3\x83\xc2\x93", b"\xc3\x93"),      # ?? -> ?
    (b"\xc3\x83\xc2\x9a", b"\xc3\x9a"),      # ?? -> ?
    (b"\xc3\x83\xc2\x91", b"\xc3\x91"),      # ? -> ?
    
    # Tildes min?sculas
    (b"\xc3\x83\xc2\xa9", b"\xc3\xa9"),      # ?? -> ?
    (b"\xc3\x83\xc2\xa1", b"\xc3\xa1"),      # ?? -> ?
    (b"\xc3\x83\xc2\xb3", b"\xc3\xb3"),      # ?? -> ?
    (b"\xc3\x83\xc2\xba", b"\xc3\xba"),      # ?? -> ?
    (b"\xc3\x83\xc2\xb1", b"\xc3\xb1"),      # ?? -> ?
    
    # Comillas y guiones mojibake
    (b"\xc3\xa2\xe2\x82\xac\xe2\x80\x9c", b"\xe2\x80\x9c"),  # ??? -> "
    (b"\xc3\xa2\xe2\x82\xac\xe2\x80\x9d", b"\xe2\x80\x9d"),  # ?? -> "
    (b"\xc3\xa2\xe2\x82\xac\xe2\x80\x98", b"\xe2\x80\x98"),  # ??? -> '
    (b"\xc3\xa2\xe2\x82\xac\xe2\x80\x99", b"\xe2\x80\x99"),  # ??? -> '
    (b"\xc3\xa2\xe2\x82\xac\xe2\x80\x94", b"\xe2\x80\x94"),  # ??" -> ?
    (b"\xc3\xa2\xe2\x82\xac\xe2\x80\x93", b"\xe2\x80\x93"),  # ??" -> ?
    
    # Bullet mojibake
    (b"\xc3\xa2\xe2\x82\xac\xe2\x80\xa2", b"\xe2\x80\xa2"),  # ??? -> ?
    (b"\xc3\xa2\xe2\x82\xac\xe2\x84\xa2", b"\xe2\x80\xa2"),  # ??? -> ? (alternativo)
    
    # Grados y otros
    (b"\xc3\x82\xc2\xb0", b"\xc2\xb0"),      # ?? -> ?
]

# Aplicar reemplazos
contador = 0
for old_bytes, new_bytes in replacements:
    if old_bytes in raw:
        count = raw.count(old_bytes)
        raw = raw.replace(old_bytes, new_bytes)
        contador += count
        print(f"  [REPARADO] {count}x {old_bytes.hex()} -> {new_bytes.hex()}")

if contador == 0:
    print("\n[AVISO] No se encontraron m?s secuencias mojibake conocidas")
    print("[INFO] Buscando manualmente 'T??' o similar...")
    # Buscar "T" seguido de bytes sospechosos
    idx_t = raw.find(b"T")
    while idx_t != -1:
        contexto = raw[idx_t:idx_t+10]
        if b"\xc3\x83" in contexto or b"\xe2\x80" in contexto:
            print(f"  Encontrado en posici?n {idx_t}: {contexto.hex()}")
        idx_t = raw.find(b"T", idx_t + 1)
else:
    print(f"\n[OK] Total: {contador} secuencias mojibake reparadas")

# Quitar BOM si existe
if raw.startswith(b"\xef\xbb\xbf"):
    raw = raw[3:]
    print("[OK] BOM eliminado")

# Guardar
html.write_bytes(raw)
print("[OK] Archivo guardado en UTF-8 sin BOM")

# Verificaci?n final
f = html.read_text(encoding="utf-8")
checks = {
    "bullet (u2022)": "\u2022" in f,
    "Tecnica tilde": "T\u00c9CNICA" in f,
    "cedula": "c\u00e9dula" in f,
    "Academico tilde": "Acad\u00e9mico" in f,
    "sin mojibake A-tilde (u00c3)": "\u00c3" not in f,
    "sin mojibake a-euro (e2+20ac)": ("\u00e2\u20ac" not in f),
    "sin BOM": not html.read_bytes().startswith(b"\xef\xbb\xbf"),
}
print("\n=== VERIFICACION FINAL ===")
todos_ok = True
for k, v in checks.items():
    estado = "OK" if v else "FALTA"
    if not v:
        todos_ok = False
    print(f"  [{estado}] {k}")

if todos_ok:
    print("\n[EXITO] Todos los checks pasaron. Listo para git push.")
else:
    print("\n[PENDIENTE] A?n hay problemas. Revisa el diagn?stico arriba.")

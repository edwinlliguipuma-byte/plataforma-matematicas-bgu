import shutil
from pathlib import Path

html = Path("cursos/templates/cursos/panel_docente.html")
if not html.exists():
    print("[ERROR] No existe el archivo")
    raise SystemExit(1)

backup = html.with_suffix(".html.bak_final")
shutil.copy2(html, backup)
print("[OK] Backup: " + backup.name)

# Leer como bytes crudos
raw = html.read_bytes()

# Tabla de reemplazos: bytes mojibake -> bytes correctos UTF-8
# Formato: (bytes_a_buscar, bytes_de_reemplazo)
replacements = [
    # Tildes y e?es (UTF-8 mal interpretado como CP1252)
    (b"\xc3\x89", b"\xc3\x89"),  # ? (ya correcto, no tocar)
    (b"\xc3\x89", b"\xc3\x89"),  # ?
    
    # Secuencias mojibake t?picas de CP1252 -> UTF-8
    (b"\xc3\x83\xe2\x80\xb0", b"\xc3\x89"),  # ?? -> ?
    (b"\xc3\x83\xc2\x89", b"\xc3\x89"),      # ?? -> ? (doble codificaci?n)
    (b"\xc3\x83\xe2\x80\x98", b"\xc3\xa9"),  # ?? -> ?
    (b"\xc3\x83\xc2\xa9", b"\xc3\xa9"),      # ?? -> ?
    (b"\xc3\x83\xe2\x80\x9c", b"\xc3\xa1"),  # ?? -> ?
    (b"\xc3\x83\xc2\xa1", b"\xc3\xa1"),      # ?? -> ?
    (b"\xc3\x83\xe2\x80\x9d", b"\xc3\xb3"),  # ?? -> ?
    (b"\xc3\x83\xc2\xb3", b"\xc3\xb3"),      # ?? -> ?
    (b"\xc3\x83\xe2\x80\x9a", b"\xc3\xba"),  # ?? -> ?
    (b"\xc3\x83\xc2\xba", b"\xc3\xba"),      # ?? -> ?
    (b"\xc3\x83\xe2\x80\x94", b"\xc3\xb1"),  # ?? -> ?
    (b"\xc3\x83\xc2\xb1", b"\xc3\xb1"),      # ?? -> ?
    (b"\xc3\x83\xe2\x80\x93", b"\xc3\x8d"),  # ? -> ?
    (b"\xc3\x83\xc2\x8d", b"\xc3\x8d"),      # ? -> ?
    (b"\xc3\x83\xe2\x80\x99", b"\xc3\x93"),  # ?? -> ?
    (b"\xc3\x83\xc2\x93", b"\xc3\x93"),      # ?? -> ?
    (b"\xc3\x83\xe2\x80\x9a\xc2\xba", b"\xc3\x9a"),  # ?? -> ?
    (b"\xc3\x83\xc2\x9a", b"\xc3\x9a"),      # ?? -> ?
    (b"\xc3\x83\xe2\x80\x94\xc2\xba", b"\xc3\x91"),  # ? -> ?
    (b"\xc3\x83\xc2\x91", b"\xc3\x91"),      # ? -> ?
    
    # Comillas y guiones
    (b"\xe2\x80\x9c", b"\xe2\x80\x9c"),  # " (ya correcto)
    (b"\xe2\x80\x9d", b"\xe2\x80\x9d"),  # " (ya correcto)
    (b"\xe2\x80\x98", b"\xe2\x80\x98"),  # ' (ya correcto)
    (b"\xe2\x80\x99", b"\xe2\x80\x99"),  # ' (ya correcto)
    (b"\xe2\x80\x94", b"\xe2\x80\x94"),  # ? (ya correcto)
    (b"\xe2\x80\x93", b"\xe2\x80\x93"),  # ? (ya correcto)
    
    # Mojibake de comillas (CP1252 -> UTF-8)
    (b"\xc3\xa2\xe2\x82\xac\xe2\x80\x9c", b"\xe2\x80\x9c"),  # ??? -> "
    (b"\xc3\xa2\xe2\x82\xac\xe2\x80\x9d", b"\xe2\x80\x9d"),  # ?? -> "
    (b"\xc3\xa2\xe2\x82\xac\xe2\x80\x98", b"\xe2\x80\x98"),  # ??? -> '
    (b"\xc3\xa2\xe2\x82\xac\xe2\x80\x99", b"\xe2\x80\x99"),  # ??? -> '
    (b"\xc3\xa2\xe2\x82\xac\xe2\x80\x94", b"\xe2\x80\x94"),  # ??" -> ?
    (b"\xc3\xa2\xe2\x82\xac\xe2\x80\x93", b"\xe2\x80\x93"),  # ??" -> ?
    
    # Bullet y otros s?mbolos
    (b"\xc3\xa2\xe2\x82\xac\xe2\x80\xa2", b"\xe2\x80\xa2"),  # ??? -> ?
    (b"\xc2\xb0", b"\xc2\xb0"),  # ? (ya correcto)
    (b"\xc3\x82\xc2\xb0", b"\xc2\xb0"),  # ?? -> ?
]

# Aplicar reemplazos
contador = 0
for old_bytes, new_bytes in replacements:
    if old_bytes in raw:
        count = raw.count(old_bytes)
        raw = raw.replace(old_bytes, new_bytes)
        contador += count
        print(f"  Reemplazados {count} x {old_bytes.hex()} -> {new_bytes.hex()}")

if contador == 0:
    print("[AVISO] No se encontraron secuencias mojibake conocidas")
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
for k, v in checks.items():
    print("  [" + ("OK" if v else "FALTA") + "] " + k)

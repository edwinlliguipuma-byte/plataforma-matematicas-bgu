import shutil
from pathlib import Path

html = Path("cursos/templates/cursos/panel_docente.html")
if not html.exists():
    print("[ERROR] No existe el archivo")
    raise SystemExit(1)

backup = html.with_suffix(".html.bak_mojibake3")
shutil.copy2(html, backup)
print("[OK] Backup: " + backup.name)

content = html.read_text(encoding="utf-8")
if content.startswith("\ufeff"):
    content = content[1:]

def revert_mojibake(s):
    out = []
    i = 0
    n = len(s)
    while i < n:
        replaced = False
        for L in (4, 3, 2, 1):
            if i + L > n:
                continue
            chunk = s[i:i + L]
            try:
                b = chunk.encode("cp1252")
            except UnicodeEncodeError:
                continue
            if all(x < 0x80 for x in b):
                continue
            try:
                dec = b.decode("utf-8")
            except UnicodeDecodeError:
                continue
            if len(dec) == 1 and dec != chunk:
                out.append(dec)
                i += L
                replaced = True
                break
        if not replaced:
            out.append(s[i])
            i += 1
    return "".join(out)

corregido = revert_mojibake(content)
print("[INFO] modificado = " + str(corregido != content))

html.write_text(corregido, encoding="utf-8", newline="\n")
print("[OK] guardado UTF-8 sin BOM")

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
print("=== VERIFICACION FINAL ===")
for k, v in checks.items():
    print("  [" + ("OK" if v else "FALTA") + "] " + k)

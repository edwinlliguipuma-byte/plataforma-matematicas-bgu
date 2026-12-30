# === INICIO SANITIZADOR MATEMATICO IA ===
import json as _json_orig_ia
import re as _re_ia
import unicodedata as _ud_ia

# === INICIO FALLBACK MULTIMODELO (GEMINI -> GROQ/QWEN -> CLAUDE -> OPENROUTER) ===
import json as _json_fb
import os as _os_fb
import re as _re_fb
import time as _time_fb
import urllib.request as _urlreq_fb



# === INICIO CONTEXTO PEDAGOGICO NEE ===
import threading as _thr_nee

_NEE_LOCAL = _thr_nee.local()

def set_contexto_nee(nivel_nee="REGULAR", nombre_estudiante=""):
    _NEE_LOCAL.nivel = (nivel_nee or "REGULAR").strip().upper()
    _NEE_LOCAL.estudiante = (nombre_estudiante or "").strip()

def get_contexto_nee():
    return (
        getattr(_NEE_LOCAL, "nivel", "REGULAR"),
        getattr(_NEE_LOCAL, "estudiante", ""),
    )

def _aplicar_instruccion_nee_a_llamada(args, kwargs):
    nivel, est_nombre = get_contexto_nee()
    if nivel not in ("GRADO_2", "GRADO_3"):
        return args, kwargs

    nl = chr(10)
    if nivel == "GRADO_2":
        prefijo = (
            "ADAPTACION CURRICULAR NEE GRADO 2 (METODOLOGICA - MINEDUC ECUADOR):" + nl +
            "- Conserva el mismo tema y objetivo de aprendizaje del curso, pero adapta la metodologia." + nl +
            "- Redacta enunciados cortos, claros, directos y sin ambiguedades." + nl +
            "- Divide cada explicacion y cada ejercicio guiado en pasos numerados muy sencillos." + nl +
            "- Usa numeros enteros pequenos y manejables (evita fracciones complejas o radicales anidados)." + nl +
            "- Incluye pistas de apoyo visuales/verbales en la Tarea Guiada y en el Deber." + nl +
            "- En la Evaluacion (20 preguntas de 0.5 pts), manten opciones claras sin distractores capciosos." + nl +
            "- OBLIGATORIO: Respeta exactamente la misma estructura JSON solicitada abajo." + nl + nl
        )
    else:
        prefijo = (
            "ADAPTACION CURRICULAR NEE GRADO 3 (SIGNIFICATIVA - MINEDUC ECUADOR):" + nl +
            "- Adapta significativamente el nivel de complejidad hacia destrezas fundamentales y accesibles." + nl +
            "- Usa lenguaje cotidiano, muy simple, con ejemplos concretos paso a paso." + nl +
            "- Emplea operaciones basicas y directas de un solo paso o identificacion guiada." + nl +
            "- Evita calculos largos, exponentes fraccionarios o expresiones algebraicas extensas." + nl +
            "- En la Evaluacion (20 preguntas de 0.5 pts), plantea preguntas directas de comprension basica." + nl +
            "- OBLIGATORIO: Respeta exactamente la misma estructura JSON solicitada abajo." + nl + nl
        )

    kwargs = dict(kwargs)
    if "contents" in kwargs and isinstance(kwargs["contents"], str):
        kwargs["contents"] = prefijo + kwargs["contents"]
    elif len(args) >= 2 and isinstance(args[1], str):
        args = list(args)
        args[1] = prefijo + args[1]
        args = tuple(args)
    return args, kwargs
# === FIN CONTEXTO PEDAGOGICO NEE ===

class _RespuestaIAFallback:
    def __init__(self, text, provider="fallback"):
        self.text = text
        self.provider = provider


def _extraer_prompt_y_sistema(args, kwargs):
    contents = kwargs.get("contents")
    if contents is None and len(args) >= 2:
        contents = args[1]
    elif contents is None and len(args) == 1 and not isinstance(args[0], str):
        contents = args[0]

    if isinstance(contents, list):
        partes = []
        for item in contents:
            if isinstance(item, str):
                partes.append(item)
            elif hasattr(item, "text") and item.text:
                partes.append(str(item.text))
            else:
                partes.append(str(item))
        prompt_text = chr(10).join(partes)
    else:
        prompt_text = str(contents or "")

    sys_text = ""
    cfg = kwargs.get("config")
    if isinstance(cfg, dict):
        sys_text = str(cfg.get("system_instruction") or "")
    elif cfg is not None and hasattr(cfg, "system_instruction"):
        sys_text = str(getattr(cfg, "system_instruction") or "")

    return prompt_text, sys_text


def _post_json_http(url, headers, payload, timeout=90):
    import os as _os_sw
    if _os_sw.environ.get('IA_HABILITADA', '0').strip().lower() not in ('1', 'true', 'si', 'yes', 'on'):
        raise RuntimeError('Llamada HTTP IA desactivada (IA_HABILITADA=0) para mantener costo $0.00.')
    data = _json_fb.dumps(payload).encode("utf-8")
    req = _urlreq_fb.Request(url, data=data, headers=headers, method="POST")
    with _urlreq_fb.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        return _json_fb.loads(raw)


def _llamar_groq_qwen_llama(prompt_text, sys_text):
    api_key = (_os_fb.environ.get("GROQ_API_KEY") or "").strip()
    if not api_key:
        return None
    modelos = [
        _os_fb.environ.get("GROQ_MODEL") or "qwen/qwen3-32b",
        "llama-3.3-70b-versatile",
    ]
    messages = []
    if sys_text:
        messages.append({"role": "system", "content": sys_text})
    messages.append({"role": "user", "content": prompt_text})

    for mod in modelos:
        try:
            payload = {
                "model": mod,
                "messages": messages,
                "temperature": 0.3,
            }
            if "json" in prompt_text.lower():
                payload["response_format"] = {"type": "json_object"}
            res = _post_json_http(
                "https://api.groq.com/openai/v1/chat/completions",
                {
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                    "User-Agent": "PlataformaMatematicas/1.0",
                },
                payload,
            )
            txt = res["choices"][0]["message"]["content"]
            txt = _re_fb.sub(r"<think>[\s\S]*?</think>\s*", "", txt).strip()
            if txt:
                return _RespuestaIAFallback(txt, provider=f"groq:{mod}")
        except Exception:
            continue
    return None


def _llamar_claude_directo(prompt_text, sys_text):
    api_key = (_os_fb.environ.get("ANTHROPIC_API_KEY") or "").strip()
    if not api_key:
        return None
    mod = (_os_fb.environ.get("CLAUDE_MODEL") or "claude-sonnet-4-20250514").strip()
    payload = {
        "model": mod,
        "max_tokens": 8192,
        "messages": [{"role": "user", "content": prompt_text}],
    }
    if sys_text:
        payload["system"] = sys_text
    res = _post_json_http(
        "https://api.anthropic.com/v1/messages",
        {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        },
        payload,
    )
    bloques = res.get("content") or []
    txt = "".join(b.get("text", "") for b in bloques if isinstance(b, dict)).strip()
    if txt:
        return _RespuestaIAFallback(txt, provider=f"claude:{mod}")
    return None


def _llamar_openrouter(prompt_text, sys_text):
    api_key = (_os_fb.environ.get("OPENROUTER_API_KEY") or "").strip()
    if not api_key:
        return None
    mod = (_os_fb.environ.get("OPENROUTER_MODEL") or "qwen/qwen-2.5-72b-instruct").strip()
    messages = []
    if sys_text:
        messages.append({"role": "system", "content": sys_text})
    messages.append({"role": "user", "content": prompt_text})
    payload = {
        "model": mod,
        "messages": messages,
        "temperature": 0.3,
    }
    res = _post_json_http(
        "https://openrouter.ai/api/v1/chat/completions",
        {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://plataforma-matematicas-bgu.onrender.com",
            "X-Title": "Plataforma Matematicas BGU",
        },
        payload,
    )
    txt = res["choices"][0]["message"]["content"].strip()
    return _RespuestaIAFallback(txt, provider=f"openrouter:{mod}")


def _llamar_gemini_con_reintentos(fn_llamada, *args, **kwargs):
    import os as _os_sw
    if _os_sw.environ.get('IA_HABILITADA', '0').strip().lower() not in ('1', 'true', 'si', 'yes', 'on'):
        raise RuntimeError('Generaci\u00f3n con IA desactivada temporalmente (IA_HABILITADA=0) para mantener costo $0.00.')
    args, kwargs = _aplicar_instruccion_nee_a_llamada(args, kwargs)
    esperas = [3, 6]
    ultimo_error = None
    for intento in range(len(esperas) + 1):
        try:
            return fn_llamada(*args, **kwargs)
        except Exception as exc:
            ultimo_error = exc
            msg = str(exc).lower()
            es_temporal = any(k in msg for k in (
                "503", "unavailable", "overloaded", "alta demanda",
                "429", "resource_exhausted", "quota", "timeout", "timed out"
            ))
            if not es_temporal:
                raise
            if intento < len(esperas):
                if intento >= 1 and "model" in kwargs and isinstance(kwargs["model"], str) and "pro" in kwargs["model"]:
                    kwargs = dict(kwargs)
                    kwargs["model"] = "gemini-2.5-flash"
                _time_fb.sleep(esperas[intento])

    import os as _os_sw
    if _os_sw.environ.get('IA_HABILITADA', '0').strip().lower() not in ('1', 'true', 'si', 'yes', 'on'):
        raise ultimo_error
    prompt_text, sys_text = _extraer_prompt_y_sistema(args, kwargs)
    for proveedor in (_llamar_groq_qwen_llama, _llamar_claude_directo, _llamar_openrouter):
        try:
            res_fb = proveedor(prompt_text, sys_text)
            if res_fb and getattr(res_fb, "text", "").strip():
                return res_fb
        except Exception:
            continue

    raise ultimo_error
# === FIN FALLBACK MULTIMODELO (GEMINI -> GROQ/QWEN -> CLAUDE -> OPENROUTER) ===


REGLAS_MATEMATICAS_Y_SUCESIONES_IA = (
    "\nREGLAS OBLIGATORIAS DE CONTENIDO, DIFICULTAD Y FORMATO MATEMATICO:\n"
    "1. CENTRARSE 100% EN EL TEMA SOLICITADO (PROHIBICION ESTRICTA):\n"
    "   - Todos los conceptos, ejemplos, tarea guiada, deber y las 20 preguntas de evaluacion deben centrarse EXCLUSIVAMENTE en el tema exacto indicado en el titulo/prompt.\n"
    "   - PROHIBICION ABSOLUTA: NO incluyas NINGUN ejercicio, formula, definicion ni mencion sobre sucesiones aritmeticas, progresiones aritmeticas, sucesiones geometricas ni progresiones geometricas.\n"
    "2. EVALUACION OBLIGATORIA DE EXACTAMENTE 20 EJERCICIOS SOBRE 10 PUNTOS (0.5 PTS C/U):\n"
    "   - El arreglo 'evaluacion' DEBE tener EXACTAMENTE 20 preguntas de opcion multiple (cada una vale 0.5 puntos para sumar 10 puntos en total):\n"
    "     * Preguntas 1 a 10 (nivel='Super Sencillo', dificultad='Super Sencilla'): 10 ejercicios SUPER SENCILLOS de resolucion directa en un solo paso o identificacion elemental del tema.\n"
    "     * Preguntas 11 a 20 (nivel='Basico', dificultad='Basica'): 10 ejercicios BASICOS fundamentales del mismo tema (sin ejercicios avanzados ni temas externos).\n"
    "3. FORMATO DE TEXTO Y LATEX:\n"
    "   - Escribe todas las palabras y oraciones en espanol normal FUERA de los signos de dolar ($ ... $), dejando un espacio antes y despues de cada expresion $ ... $.\n"
    "   - NUNCA uses \\text{...} para oraciones en espanol.\n"
)

_BANCO_SUCESIONES_SUPER_SENCILLAS = [
    {
        "tipo": "Sucesiones Reales",
        "categoria": "Sucesion Numerica Real",
        "nivel": "Super Sencillo",
        "dificultad": "Super Sencilla",
        "puntaje": 0.5,
        "pregunta": "Dada la sucesion real $a_n = 2n + 1$, \u00bfcual es el valor del primer termino $a_1$?",
        "enunciado": "Dada la sucesion real $a_n = 2n + 1$, \u00bfcual es el valor del primer termino $a_1$?",
        "opciones": ["$3$", "$2$", "$4$", "$1$"],
        "respuesta_correcta": 0,
        "correcta": 0,
        "explicacion": "Sustituimos $n = 1$: $a_1 = 2(1) + 1 = 3$."
    },
    {
        "tipo": "Sucesiones Reales",
        "categoria": "Sucesion Numerica Real",
        "nivel": "Super Sencillo",
        "dificultad": "Super Sencilla",
        "puntaje": 0.5,
        "pregunta": "En la sucesion real $a_n = n + 4$, \u00bfcual es el valor del segundo termino $a_2$?",
        "enunciado": "En la sucesion real $a_n = n + 4$, \u00bfcual es el valor del segundo termino $a_2$?",
        "opciones": ["$6$", "$5$", "$8$", "$4$"],
        "respuesta_correcta": 0,
        "correcta": 0,
        "explicacion": "Reemplazamos $n = 2$: $a_2 = 2 + 4 = 6$."
    },
    {
        "tipo": "Sucesiones Reales",
        "categoria": "Sucesion Numerica Real",
        "nivel": "Super Sencillo",
        "dificultad": "Super Sencilla",
        "puntaje": 0.5,
        "pregunta": "Si una sucesion real esta definida por $a_n = 3n$, \u00bfcual es el tercer termino $a_3$?",
        "enunciado": "Si una sucesion real esta definida por $a_n = 3n$, \u00bfcual es el tercer termino $a_3$?",
        "opciones": ["$9$", "$6$", "$3$", "$12$"],
        "respuesta_correcta": 0,
        "correcta": 0,
        "explicacion": "Para $n = 3$: $a_3 = 3(3) = 9$."
    },
    {
        "tipo": "Sucesiones Reales",
        "categoria": "Sucesion Numerica Real",
        "nivel": "Super Sencillo",
        "dificultad": "Super Sencilla",
        "puntaje": 0.5,
        "pregunta": "\u00bfCual es el primer termino $a_1$ de la sucesion real $a_n = n^2$?",
        "enunciado": "\u00bfCual es el primer termino $a_1$ de la sucesion real $a_n = n^2$?",
        "opciones": ["$1$", "$2$", "$0$", "$4$"],
        "respuesta_correcta": 0,
        "correcta": 0,
        "explicacion": "Para $n = 1$: $a_1 = 1^2 = 1$."
    },
    {
        "tipo": "Sucesiones Reales",
        "categoria": "Sucesion Numerica Real",
        "nivel": "Super Sencillo",
        "dificultad": "Super Sencilla",
        "puntaje": 0.5,
        "pregunta": "Dada la sucesion real $a_n = 10 - n$, \u00bfcual es el valor de $a_1$?",
        "enunciado": "Dada la sucesion real $a_n = 10 - n$, \u00bfcual es el valor de $a_1$?",
        "opciones": ["$9$", "$10$", "$8$", "$11$"],
        "respuesta_correcta": 0,
        "correcta": 0,
        "explicacion": "Sustituyendo $n = 1$: $a_1 = 10 - 1 = 9$."
    },
    {
        "tipo": "Sucesiones Reales",
        "categoria": "Sucesion Numerica Real",
        "nivel": "Super Sencillo",
        "dificultad": "Super Sencilla",
        "puntaje": 0.5,
        "pregunta": "En la sucesion constante $a_n = 5$, \u00bfcual es el valor del cuarto termino $a_4$?",
        "enunciado": "En la sucesion constante $a_n = 5$, \u00bfcual es el valor del cuarto termino $a_4$?",
        "opciones": ["$5$", "$4$", "$20$", "$9$"],
        "respuesta_correcta": 0,
        "correcta": 0,
        "explicacion": "En una sucesion constante todos los terminos valen $5$, por lo que $a_4 = 5$."
    },
    {
        "tipo": "Sucesiones Reales",
        "categoria": "Sucesion Numerica Real",
        "nivel": "Super Sencillo",
        "dificultad": "Super Sencilla",
        "puntaje": 0.5,
        "pregunta": "\u00bfCual es el segundo termino $a_2$ de la sucesion real $a_n = 2n$?",
        "enunciado": "\u00bfCual es el segundo termino $a_2$ de la sucesion real $a_n = 2n$?",
        "opciones": ["$4$", "$2$", "$6$", "$1$"],
        "respuesta_correcta": 0,
        "correcta": 0,
        "explicacion": "Para $n = 2$: $a_2 = 2(2) = 4$."
    },
    {
        "tipo": "Sucesiones Reales",
        "categoria": "Sucesion Numerica Real",
        "nivel": "Super Sencillo",
        "dificultad": "Super Sencilla",
        "puntaje": 0.5,
        "pregunta": "En una sucesion numerica real $a_n$, la letra $n$ representa un numero:",
        "enunciado": "En una sucesion numerica real $a_n$, la letra $n$ representa un numero:",
        "opciones": [
            "Natural ($1, 2, 3, \\dots$)",
            "Negativo ($-1, -2, -3, \\dots$)",
            "Irracional como $\\pi$",
            "Imaginario"
        ],
        "respuesta_correcta": 0,
        "correcta": 0,
        "explicacion": "El dominio de una sucesion real es el conjunto de los numeros naturales $\\mathbb{N} = \\{1, 2, 3, \\dots\\}$."
    },
    {
        "tipo": "Sucesiones Reales",
        "categoria": "Sucesion Numerica Real",
        "nivel": "Super Sencillo",
        "dificultad": "Super Sencilla",
        "puntaje": 0.5,
        "pregunta": "Dada la sucesion real $a_n = n^2$, \u00bfcual es el valor del segundo termino $a_2$?",
        "enunciado": "Dada la sucesion real $a_n = n^2$, \u00bfcual es el valor del segundo termino $a_2$?",
        "opciones": ["$4$", "$2$", "$6$", "$8$"],
        "respuesta_correcta": 0,
        "correcta": 0,
        "explicacion": "Reemplazamos $n = 2$: $a_2 = 2^2 = 4$."
    },
    {
        "tipo": "Sucesiones Reales",
        "categoria": "Sucesion Numerica Real",
        "nivel": "Super Sencillo",
        "dificultad": "Super Sencilla",
        "puntaje": 0.5,
        "pregunta": "En la sucesion real cuyos primeros terminos son $a_1 = 2$, $a_2 = 5$, $a_3 = 8$, \u00bfcuanto vale $a_2$?",
        "enunciado": "En la sucesion real cuyos primeros terminos son $a_1 = 2$, $a_2 = 5$, $a_3 = 8$, \u00bfcuanto vale $a_2$?",
        "opciones": ["$5$", "$2$", "$8$", "$3$"],
        "respuesta_correcta": 0,
        "correcta": 0,
        "explicacion": "El segundo termino indicado directamente es $a_2 = 5$."
    }
]

_BANCO_SUCESIONES_BASICAS = [
    {
        "tipo": "Sucesiones Reales",
        "categoria": "Sucesion Numerica Real",
        "nivel": "Basico",
        "dificultad": "Basica",
        "puntaje": 0.5,
        "pregunta": "Dada la sucesion real $a_n = 3n - 2$, \u00bfcual es el cuarto termino $a_4$?",
        "enunciado": "Dada la sucesion real $a_n = 3n - 2$, \u00bfcual es el cuarto termino $a_4$?",
        "opciones": ["$10$", "$12$", "$7$", "$14$"],
        "respuesta_correcta": 0,
        "correcta": 0,
        "explicacion": "Sustituimos $n = 4$: $a_4 = 3(4) - 2 = 12 - 2 = 10$."
    },
    {
        "tipo": "Sucesiones Reales",
        "categoria": "Sucesion Numerica Real",
        "nivel": "Basico",
        "dificultad": "Basica",
        "puntaje": 0.5,
        "pregunta": "Si el termino general de una sucesion real es $a_n = n^2 + 1$, \u00bfcual es el tercer termino $a_3$?",
        "enunciado": "Si el termino general de una sucesion real es $a_n = n^2 + 1$, \u00bfcual es el tercer termino $a_3$?",
        "opciones": ["$10$", "$7$", "$9$", "$6$"],
        "respuesta_correcta": 0,
        "correcta": 0,
        "explicacion": "Para $n = 3$: $a_3 = 3^2 + 1 = 9 + 1 = 10$."
    },
    {
        "tipo": "Sucesiones Reales",
        "categoria": "Sucesion Numerica Real",
        "nivel": "Basico",
        "dificultad": "Basica",
        "puntaje": 0.5,
        "pregunta": "Dada la sucesion real $a_n = \\frac{n}{n + 1}$, \u00bfcual es el valor de $a_3$?",
        "enunciado": "Dada la sucesion real $a_n = \\frac{n}{n + 1}$, \u00bfcual es el valor de $a_3$?",
        "opciones": ["$\\frac{3}{4}$", "$\\frac{2}{3}$", "$\\frac{3}{2}$", "$\\frac{4}{3}$"],
        "respuesta_correcta": 0,
        "correcta": 0,
        "explicacion": "Para $n = 3$: $a_3 = \\frac{3}{3 + 1} = \\frac{3}{4}$."
    },
    {
        "tipo": "Sucesiones Reales",
        "categoria": "Monotonia de Sucesiones",
        "nivel": "Basico",
        "dificultad": "Basica",
        "puntaje": 0.5,
        "pregunta": "La sucesion real $a_n = n + 2$ ($3, 4, 5, 6, \\dots$) es una sucesion:",
        "enunciado": "La sucesion real $a_n = n + 2$ ($3, 4, 5, 6, \\dots$) es una sucesion:",
        "opciones": ["Creciente", "Decreciente", "Constante", "Oscilante"],
        "respuesta_correcta": 0,
        "correcta": 0,
        "explicacion": "Cada termino es mayor que el anterior ($a_{n+1} > a_n$), por lo tanto es creciente."
    },
    {
        "tipo": "Sucesiones Reales",
        "categoria": "Monotonia de Sucesiones",
        "nivel": "Basico",
        "dificultad": "Basica",
        "puntaje": 0.5,
        "pregunta": "La sucesion real $a_n = \\frac{1}{n}$ ($1, \\frac{1}{2}, \\frac{1}{3}, \\dots$) es una sucesion:",
        "enunciado": "La sucesion real $a_n = \\frac{1}{n}$ ($1, \\frac{1}{2}, \\frac{1}{3}, \\dots$) es una sucesion:",
        "opciones": ["Decreciente", "Creciente", "Constante", "No monotona"],
        "respuesta_correcta": 0,
        "correcta": 0,
        "explicacion": "Al aumentar $n$, el valor de $\\frac{1}{n}$ disminuye ($a_{n+1} < a_n$), por lo que es decreciente."
    },
    {
        "tipo": "Sucesiones Reales",
        "categoria": "Sucesion Alternante",
        "nivel": "Basico",
        "dificultad": "Basica",
        "puntaje": 0.5,
        "pregunta": "En la sucesion real $a_n = (-1)^n$, \u00bfcual es el valor del tercer termino $a_3$?",
        "enunciado": "En la sucesion real $a_n = (-1)^n$, \u00bfcual es el valor del tercer termino $a_3$?",
        "opciones": ["$-1$", "$1$", "$-3$", "$3$"],
        "respuesta_correcta": 0,
        "correcta": 0,
        "explicacion": "Para $n = 3$ (impar), $a_3 = (-1)^3 = -1$."
    },
    {
        "tipo": "Sucesiones Reales",
        "categoria": "Sucesion por Recurrencia",
        "nivel": "Basico",
        "dificultad": "Basica",
        "puntaje": 0.5,
        "pregunta": "Dada la recurrencia $a_1 = 2$ y $a_n = a_{n-1} + 3$, \u00bfcual es el valor de $a_3$?",
        "enunciado": "Dada la recurrencia $a_1 = 2$ y $a_n = a_{n-1} + 3$, \u00bfcual es el valor de $a_3$?",
        "opciones": ["$8$", "$5$", "$11$", "$6$"],
        "respuesta_correcta": 0,
        "correcta": 0,
        "explicacion": "Calculamos: $a_1 = 2$, $a_2 = 2 + 3 = 5$, $a_3 = 5 + 3 = 8$."
    },
    {
        "tipo": "Sucesiones Reales",
        "categoria": "Termino General",
        "nivel": "Basico",
        "dificultad": "Basica",
        "puntaje": 0.5,
        "pregunta": "\u00bfCual es el termino general $a_n$ de la sucesion real $\\frac{1}{2}, \\frac{1}{3}, \\frac{1}{4}, \\frac{1}{5}, \\dots$?",
        "enunciado": "\u00bfCual es el termino general $a_n$ de la sucesion real $\\frac{1}{2}, \\frac{1}{3}, \\frac{1}{4}, \\frac{1}{5}, \\dots$?",
        "opciones": [
            "$a_n = \\frac{1}{n + 1}$",
            "$a_n = \\frac{1}{n}$",
            "$a_n = \\frac{n}{n + 1}$",
            "$a_n = \\frac{1}{2n}$"
        ],
        "respuesta_correcta": 0,
        "correcta": 0,
        "explicacion": "Para $n = 1$ da $\\frac{1}{2}$, para $n = 2$ da $\\frac{1}{3}$, luego $a_n = \\frac{1}{n + 1}$."
    },
    {
        "tipo": "Sucesiones Reales",
        "categoria": "Sucesion Numerica Real",
        "nivel": "Basico",
        "dificultad": "Basica",
        "puntaje": 0.5,
        "pregunta": "Dada la sucesion real $a_n = 2n^2 - 1$, \u00bfcual es el valor de $a_2$?",
        "enunciado": "Dada la sucesion real $a_n = 2n^2 - 1$, \u00bfcual es el valor de $a_2$?",
        "opciones": ["$7$", "$3$", "$8$", "$5$"],
        "respuesta_correcta": 0,
        "correcta": 0,
        "explicacion": "Sustituyendo $n = 2$: $a_2 = 2(2)^2 - 1 = 2(4) - 1 = 7$."
    },
    {
        "tipo": "Sucesiones Reales",
        "categoria": "Acotacion de Sucesiones",
        "nivel": "Basico",
        "dificultad": "Basica",
        "puntaje": 0.5,
        "pregunta": "La sucesion real $a_n = \\frac{1}{n}$ cumple $0 < a_n \\le 1$ para todo $n \\in \\mathbb{N}$, por lo tanto esta:",
        "enunciado": "La sucesion real $a_n = \\frac{1}{n}$ cumple $0 < a_n \\le 1$ para todo $n \\in \\mathbb{N}$, por lo tanto esta:",
        "opciones": [
            "Acotada superior e inferiormente",
            "No acotada",
            "Acotada solo por el numero $10$",
            "Indefinida para $n = 1$"
        ],
        "respuesta_correcta": 0,
        "correcta": 0,
        "explicacion": "Todos sus terminos estan entre $0$ y $1$, por lo que tiene cota inferior $0$ y cota superior $1$."
    }
]

_BANCO_SUCESIONES_REALES = _BANCO_SUCESIONES_SUPER_SENCILLAS + _BANCO_SUCESIONES_BASICAS


def _leer_grupo_llaves_ia(s, idx):
    if idx >= len(s) or s[idx] != "{":
        return idx
    depth = 1
    i = idx + 1
    while i < len(s) and depth > 0:
        if s[i] == "{":
            depth += 1
        elif s[i] == "}":
            depth -= 1
        i += 1
    return i


def _envolver_matematica_suelta_ia(txt):
    n = len(txt)
    out = []
    i = 0

    def _consumir_atomo(pos):
        p = pos
        if p >= n:
            return pos
        if txt[p] == "\\":
            m = _re_ia.match(r"\\[a-zA-Z]+", txt[p:])
            if m:
                p += len(m.group(0))
                if p < n and txt[p] == "[":
                    end_b = txt.find("]", p)
                    if end_b != -1:
                        p = end_b + 1
                while p < n and txt[p] == "{":
                    p = _leer_grupo_llaves_ia(txt, p)
                while p < n and txt[p] in "^_":
                    p += 1
                    if p < n and txt[p] == "{":
                        p = _leer_grupo_llaves_ia(txt, p)
                    elif p < n and _re_ia.match(r"[A-Za-z0-9\-]", txt[p]):
                        p += 1
                return p
            return pos

        if txt[p] in "([":
            cierre = ")" if txt[p] == "(" else "]"
            depth = 1
            q = p + 1
            while q < n and depth > 0:
                if txt[q] == txt[p]:
                    depth += 1
                elif txt[q] == cierre:
                    depth -= 1
                q += 1
            if depth == 0:
                interno = txt[p + 1:q - 1]
                tiene_math = bool(_re_ia.search(r"[\\^_=<>+\-*/]|[a-zA-Z]_[0-9a-zA-Z{]", interno))
                tiene_exp_post = q < n and txt[q] in "^_"
                if tiene_math or tiene_exp_post:
                    p = q
                    while p < n and txt[p] in "^_":
                        p += 1
                        if p < n and txt[p] == "{":
                            p = _leer_grupo_llaves_ia(txt, p)
                        elif p < n and _re_ia.match(r"[A-Za-z0-9\-]", txt[p]):
                            p += 1
                    return p
            return pos

        m_id = _re_ia.match(r"[A-Za-z0-9]+", txt[p:])
        if m_id:
            p2 = p + len(m_id.group(0))
            if p2 < n and txt[p2] in "^_":
                p = p2
                while p < n and txt[p] in "^_":
                    p += 1
                    if p < n and txt[p] == "{":
                        p = _leer_grupo_llaves_ia(txt, p)
                    elif p < n and _re_ia.match(r"[A-Za-z0-9\-]", txt[p]):
                        p += 1
                return p
            if len(m_id.group(0)) == 1 and _re_ia.match(r"\s*(?:=|<=|>=|!=|<|>|\\le|\\ge|\\neq|\\in)", txt[p2:]):
                return p2
        return pos

    while i < n:
        if i > 0 and _re_ia.match(r"[A-Za-z0-9_]", txt[i - 1]):
            out.append(txt[i])
            i += 1
            continue

        fin = _consumir_atomo(i)
        if fin > i:
            while fin < n:
                m_op = _re_ia.match(
                    r"\s*(?:=|<=|>=|!=|<|>|\\le|\\ge|\\neq|\\in|\\cdot|\\times|\+|-|\*|/)\s*",
                    txt[fin:],
                )
                if not m_op:
                    break
                despues_op = fin + len(m_op.group(0))
                fin_sig = _consumir_atomo(despues_op)
                if fin_sig == despues_op:
                    m_simple = _re_ia.match(r"(?:-?\d+(?:\.\d+)?|[a-zA-Z])(?![a-zA-Z]{2,})", txt[despues_op:])
                    if m_simple:
                        fin_sig = despues_op + len(m_simple.group(0))
                if fin_sig > despues_op:
                    fin = fin_sig
                else:
                    break

            expr = txt[i:fin].strip()
            if _re_ia.search(r"[\\^_=<>]", expr):
                out.append(f"${expr}$")
                i = fin
                continue

        out.append(txt[i])
        i += 1

    return "".join(out)


def limpiar_latex_esp_ia(texto):
    if not isinstance(texto, str) or not texto:
        return texto
    s = texto
    s = s.replace("\u2022", "•")
    s = s.replace("\x09ext{", "\\text{")
    s = s.replace("\x09imes", "\\times")
    s = s.replace("\x09heta", "\\theta")
    s = s.replace("\x09an", "\\tan")
    s = _re_ia.sub(r"\x09o(?![a-zA-Z])", r"\\to", s)
    s = s.replace("\x0crac{", "\\frac{")
    s = s.replace("\x0dight", "\\right")
    s = s.replace("\x08eta", "\\beta")
    s = s.replace("\x08ar{", "\\bar{")
    s = _re_ia.sub(r"(?:^|(?<=\s))ext\{", r"\\text{", s)
    s = _re_ia.sub(r"^xt\{", r"\\text{", s)
    s = s.replace("\\(", "$").replace("\\)", "$")
    s = s.replace("\\[", "$$").replace("\\]", "$$")

    partes = _re_ia.split(r"(\$\$[\s\S]*?\$\$|\$[^$\n]+?\$)", s)
    resultado = []
    for idx, parte in enumerate(partes):
        if idx % 2 == 1:
            resultado.append(parte)
            continue
        txt = parte.replace("\\;", " ")
        while "\\text{" in txt:
            m = _re_ia.search(r"\\text\{", txt)
            if not m:
                break
            start = m.start()
            end_grp = _leer_grupo_llaves_ia(txt, m.end() - 1)
            inner = txt[m.end():end_grp - 1] if end_grp > m.end() else txt[m.end():]
            txt = txt[:start] + inner + txt[end_grp:]
        txt = _envolver_matematica_suelta_ia(txt)
        resultado.append(txt)

    partes2 = _re_ia.split(r"(\$\$[\s\S]*?\$\$|\$[^$\n]+?\$)", "".join(resultado))
    for idx in range(0, len(partes2), 2):
        t = partes2[idx].replace("\\;", " ")
        if idx > 0 and t and _re_ia.match(r"^[A-Za-z\u00c1\u00c9\u00cd\u00d3\u00da\u00e1\u00e9\u00ed\u00f3\u00fa\u00d1\u00f10-9\(]", t):
            t = " " + t
        if idx + 1 < len(partes2) and t and _re_ia.search(r"[A-Za-z\u00c1\u00c9\u00cd\u00d3\u00da\u00e1\u00e9\u00ed\u00f3\u00fa\u00d1\u00f10-9\)\]]$", t):
            t = t + " "
        partes2[idx] = t

    final = "".join(partes2)
    final = _re_ia.sub(r"[ \t]{2,}", " ", final).strip()
    return final


def _es_progresion_prohibida(texto):
    if not isinstance(texto, str):
        return False
    norm = _ud_ia.normalize("NFKD", texto)
    norm = "".join(c for c in norm if not _ud_ia.combining(c)).lower()
    patrones = (
        "progresion aritmetica",
        "progresiones aritmeticas",
        "sucesion aritmetica",
        "sucesiones aritmeticas",
        "progresion geometrica",
        "progresiones geometricas",
        "sucesion geometrica",
        "sucesiones geometricas",
        "diferencia comun",
        "razon comun",
        "aritmetica",
        "geometrica",
    )
    return any(p in norm for p in patrones)


def _es_tema_sucesiones(tema_str, items):
    norm = _ud_ia.normalize("NFKD", str(tema_str or "")).encode("ascii", "ignore").decode("ascii").lower()
    if "sucesion" in norm:
        return True
    for it in items:
        if isinstance(it, dict):
            tx = str(it.get("pregunta", "")) + " " + str(it.get("enunciado", ""))
            if "sucesi" in tx.lower() or "a_n" in tx or "a_1" in tx:
                return True
    return False


def _normalizar_indice_correcto_item(q, opts):
    if not isinstance(q, dict) or not opts:
        return 0
    raw = None
    for k in ("indice_correcto", "respuesta_correcta", "correcta", "respuesta"):
        if q.get(k) is not None and str(q.get(k)).strip() != "":
            raw = q.get(k)
            break
    if isinstance(raw, bool):
        return 0
    if isinstance(raw, (int, float)):
        n = int(raw)
        if 0 <= n < len(opts):
            return n
        if 1 <= n <= len(opts):
            return n - 1
    if isinstance(raw, str):
        s = raw.strip()
        if s.isdigit():
            n = int(s)
            if 0 <= n < len(opts):
                return n
            if 1 <= n <= len(opts):
                return n - 1
        letras = {"A": 0, "B": 1, "C": 2, "D": 3, "E": 4}
        up = s.rstrip(").:").strip().upper()
        if up in letras and letras[up] < len(opts):
            return letras[up]
        norm = lambda v: str(v or "").replace("$", "").replace(" ", "").lower()
        target = norm(s)
        for idx_o, o in enumerate(opts):
            if norm(o) == target:
                return idx_o
    return 0

def asegurar_evaluacion_20_sobre_10(lista_eval, tema_hint=""):
    if not isinstance(lista_eval, list):
        lista_eval = []
    validas = []
    for item in lista_eval:
        if not isinstance(item, dict):
            continue
        limpio = sanitizar_contenido_modulo_ia(item, tema_hint)
        tx = f"{limpio.get('pregunta', '')} {limpio.get('enunciado', '')} {limpio.get('explicacion', '')}"
        if not _es_progresion_prohibida(tx):
            validas.append(limpio)

    if len(validas) >= 20:
        final_20 = validas[:20]
    elif _es_tema_sucesiones(tema_hint, validas):
        super_sencillas = [sanitizar_contenido_modulo_ia(dict(q), tema_hint) for q in _BANCO_SUCESIONES_SUPER_SENCILLAS]
        basicas = []
        for q in validas:
            if len(basicas) < 10:
                basicas.append(dict(q))
        for bq in _BANCO_SUCESIONES_BASICAS:
            if len(basicas) >= 10:
                break
            enun_b = bq["pregunta"]
            if not any(enun_b == x.get("pregunta") for x in basicas):
                basicas.append(sanitizar_contenido_modulo_ia(dict(bq), tema_hint))
        final_20 = (super_sencillas[:10] + basicas[:10])[:20]
    else:
        final_20 = validas

    for idx_q, q_obj in enumerate(final_20, start=1):
        q_obj["numero"] = idx_q
        q_obj["puntaje"] = 0.5
        if idx_q <= 10:
            q_obj["nivel"] = "Super Sencillo"
            q_obj["dificultad"] = "Super Sencilla"
        else:
            q_obj["nivel"] = "Basico"
            q_obj["dificultad"] = "Basica"
    return final_20


def sanitizar_contenido_modulo_ia(data, tema_hint=""):
    if isinstance(data, str):
        return limpiar_latex_esp_ia(data)
    if isinstance(data, list):
        return [sanitizar_contenido_modulo_ia(x, tema_hint) for x in data]
    if isinstance(data, dict):
        tema_actual = data.get("titulo") or data.get("tema") or tema_hint
        limpio = {}
        for k, v in data.items():
            if k == "evaluacion" and isinstance(v, list):
                _ev_tmp = asegurar_evaluacion_20_sobre_10(v, tema_actual)
                for _q_it in _ev_tmp:
                    if isinstance(_q_it, dict) and isinstance(_q_it.get('opciones'), list):
                        _ic = _normalizar_indice_correcto_item(_q_it, _q_it['opciones'])
                        _q_it['indice_correcto'] = _ic
                        _q_it['respuesta_correcta'] = _ic
                        _q_it['correcta'] = _ic
                limpio[k] = _ev_tmp
            else:
                limpio[k] = sanitizar_contenido_modulo_ia(v, tema_actual)

        if any(campo in limpio for campo in ("pregunta", "enunciado", "opciones")):
            if not limpio.get("tipo") or str(limpio.get("tipo")).strip().lower() == "undefined":
                limpio["tipo"] = str(tema_actual or "Sucesiones Reales")
            if not limpio.get("categoria") or str(limpio.get("categoria")).strip().lower() == "undefined":
                limpio["categoria"] = "Practica"
            if not limpio.get("nivel") or str(limpio.get("nivel")).strip().lower() == "undefined":
                limpio["nivel"] = "Basico"
            if not limpio.get("dificultad") or str(limpio.get("dificultad")).strip().lower() == "undefined":
                limpio["dificultad"] = "Basica"

            texto_q = f"{limpio.get('pregunta', '')} {limpio.get('enunciado', '')} {limpio.get('explicacion', '')}"
            if _es_progresion_prohibida(texto_q):
                idx_b = abs(hash(texto_q)) % len(_BANCO_SUCESIONES_REALES)
                reemplazo = dict(_BANCO_SUCESIONES_REALES[idx_b])
                for rk, rv in reemplazo.items():
                    limpio[rk] = sanitizar_contenido_modulo_ia(rv, tema_actual)

        return limpio
    return data


def _json_loads_sanitizado_ia(s, *args, **kwargs):
    obj = _json_orig_ia.loads(s, *args, **kwargs)
    if isinstance(obj, (dict, list)):
        return sanitizar_contenido_modulo_ia(obj)
    return obj


def _envolver_sanitizador_ia(fn):
    def _wrapped(*args, **kwargs):
        res = fn(*args, **kwargs)
        if isinstance(res, (dict, list)):
            return sanitizar_contenido_modulo_ia(res)
        return res
    _wrapped.__name__ = fn.__name__
    _wrapped.__doc__ = fn.__doc__
    return _wrapped
# === FIN SANITIZADOR MATEMATICO IA ===


from django.utils.dateparse import parse_datetime


def _nivel_bgu(n):
    u = (n or "").upper()
    if any(k in u for k in ("1RO", "1ERO", "PRIMERO")):
        return "1RO BGU"
    if any(k in u for k in ("2DO", "SEGUNDO")):
        return "2DO BGU"
    if any(k in u for k in ("3RO", "3ERO", "TERCERO")):
        return "3RO BGU"
    return u.strip()


import re
import os
import io
import csv
import json
import time
import base64
import urllib.request
import urllib.error
from collections import defaultdict
from urllib.parse import quote
from PIL import Image

from django.shortcuts import render, get_object_or_404, redirect
from django.http import JsonResponse, HttpResponse
from django.utils import timezone
from django.db.models import Avg, Q
from django.contrib.admin.views.decorators import staff_member_required
from django.views.decorators.http import require_POST

from .migracion_modulos import migrar_evaluaciones_sin_sobrescribir, reparar_registros_corruptos, limpiar_signos_utf8
from .models import (
    CursoBGU,
    EstudiantePerfil,
    Tarea,
    EntregaTarea,
    Evaluacion,
    ResultadoEvaluacion,
    ModuloInteractivo,
    EsquelaIncumplimiento,
    RegistroAsistencia,
    RegistroPizarra,
)

# === INICIO REGLAS ESQUELAS PERSONALIZADAS ===
def _esquela_permitida_por_reglas(tipo="", detalle="", motivo="", modulo=None, estudiante=None, **kwargs):
    from django.utils import timezone as _tz
    texto = f"{tipo} {detalle} {motivo}".upper()

    # 1. Deberes, materia y talleres: NADA (se suben al final del trimestre)
    if any(pal in texto for pal in ("TAREA", "DEBER", "MATERIA", "TALLER", "CUADERNO", "PORTAFOLIO")):
        return False

    # 2. Evaluaciones: solo cuando ya paso la fecha limite de entrega
    if "EVALUACION" in texto or "EVALUACIÓN" in texto or "EXAMEN" in texto or "LECCION" in texto or "LECCIÓN" in texto:
        if modulo is not None:
            ahora = _tz.now()
            hoy = _tz.localdate()
            fecha_lim = None
            for campo in ("fecha_limite", "fecha_limite_puntual", "fecha_entrega", "fecha_cierre", "fecha_fin"):
                val = getattr(modulo, campo, None)
                if val is not None:
                    fecha_lim = val
                    break
            if fecha_lim is None:
                return False
            if hasattr(fecha_lim, "hour"):
                if fecha_lim >= ahora:
                    return False
            else:
                if fecha_lim >= hoy:
                    return False

    # 3. Asistencia: solo cuando el estudiante promedie menos del 70%
    if "ASISTENCIA" in texto or "FALTA" in texto or "INASISTENCIA" in texto:
        if estudiante is not None:
            try:
                from cursos.models import RegistroAsistencia as _RegAsis
                regs = _RegAsis.objects.filter(estudiante=estudiante)
                total = regs.count()
                if total == 0:
                    return False
                asistidas = regs.filter(estado__in=["P", "A", "J"]).count()
                promedio = (asistidas * 100.0) / total
                if promedio >= 70.0:
                    return False
            except Exception:
                pass

    return True
# === FIN REGLAS ESQUELAS PERSONALIZADAS ===



def _normalizar_curso_bgu_post(request):
    if getattr(request, 'method', '') != 'POST':
        return
    raw = (request.POST.get('curso') or '').strip()
    if raw not in ('2DO BGU', '3ERO DE BGU', '2DO DE BGU'):
        return
    import re as _re
    pref = '2DO' if raw.startswith('2') else '3RO'
    esp = (request.POST.get('especialidad') or '').strip().lower()
    par = _re.sub(r'^paralelo\s+', '', (request.POST.get('paralelo') or '').strip().lower()).strip()
    cands = [
        c for c in CursoBGU.objects.all().order_by('id')
        if (_re.match(r'^(2do|2°|segundo)\b', (c.nombre or '').strip().lower()) if pref == '2DO'
            else _re.match(r'^(3ro|3ero|3°|tercero)\b', (c.nombre or '').strip().lower()))
    ]
    chosen = None
    for c in cands:
        cn = c.nombre.lower()
        par_ok = bool(par and _re.search(r'(?:^|[\s\'"])' + _re.escape(par) + r'(?:$|[\s\'"])', cn))
        if (esp and esp in cn) and par_ok:
            chosen = c
            break
    if not chosen and esp:
        for c in cands:
            if esp in c.nombre.lower():
                chosen = c
                break
    if not chosen and cands:
        chosen = cands[0]
    if chosen:
        mut = request.POST.copy()
        mut['curso'] = chosen.nombre
        request.POST = mut


def _optimizar_imagen_b64(archivo):
    img = Image.open(archivo)
    if img.mode in ("RGBA", "P"):
        img = img.convert("RGB")
    if max(img.size) > 1280:
        img.thumbnail((1280, 1280), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    img.save(buffer, format="JPEG", quality=85)
    return base64.b64encode(buffer.getvalue()).decode("utf-8")


def _detectar_especialidad_paralelo(nombre_curso):
    texto = (nombre_curso or "").lower()
    esp = "Informática"
    if "contab" in texto:
        esp = "Contabilidad"
    elif "inform" in texto:
        esp = "Informática"
    elif "venta" in texto:
        esp = "Ventas"
    elif "agrop" in texto:
        esp = "Agropecuaria"

    par = "A"
    for letra in ["A", "B", "C"]:
        if (
            f"'{letra.lower()}'" in texto
            or f'"{letra.lower()}"' in texto
            or texto.endswith(f" {letra.lower()}")
        ):
            par = letra
            break
    return esp, par


def _formatear_whatsapp_ec(telefono):
    limpio = "".join(c for c in (telefono or "") if c.isdigit())
    if not limpio:
        return ""
    if limpio.startswith("0") and len(limpio) == 10:
        return "593" + limpio[1:]
    if limpio.startswith("593"):
        return limpio
    return limpio


def _es_titulo_(titulo):
    t = (titulo or "").strip().upper()
    return t.startswith("") or t.startswith("[MÓDULO IA]") or t.startswith("[MODULO IA]") or "" in t


def _gemini_url(k):
    k = (k or "").strip().strip('"').strip("'")
    pref = [
        "models/gemini-2.5-flash",
        "models/gemini-2.5-flash-lite",
        "models/gemini-flash-latest",
        "models/gemini-2.5-pro",
    ]
    try:
        u = f"https://generativelanguage.googleapis.com/v1beta/models?key={k}"
        d = ({} if __import__('os').environ.get('IA_HABILITADA', '0').strip().lower() not in ('1', 'true', 'si', 'yes', 'on') else _json_loads_sanitizado_ia(urllib.request.urlopen(u, timeout=15).read().decode("utf-8")))
        ms = [
            m["name"] for m in d.get("models", [])
            if "generateContent" in m.get("supportedGenerationMethods", [])
            and "gemini" in m.get("name", "").lower()
            and not any(x in m.get("name", "").lower() for x in ("tts", "image", "audio", "embedding", "exp", "preview", "1.5", "2.0", "vision", "aqa", "veo", "3."))
        ]
        for m in pref:
            if m in ms:
                return f"https://generativelanguage.googleapis.com/v1beta/{m}:generateContent?key={k}"
        fl = sorted([m for m in ms if "flash" in m.lower()], reverse=True)
        if fl:
            return f"https://generativelanguage.googleapis.com/v1beta/{fl[0]}:generateContent?key={k}"
        if ms:
            return f"https://generativelanguage.googleapis.com/v1beta/{sorted(ms, reverse=True)[0]}:generateContent?key={k}"
    except Exception:
        pass
    return f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={k}"


def _extraer_json_de_texto_ia(raw_text):
    txt = (raw_text or "").strip()
    txt = re.sub(r"^```(?:json)?\s*", "", txt, flags=re.IGNORECASE)
    txt = re.sub(r"\s*```$", "", txt)
    try:
        return _json_loads_sanitizado_ia(txt)
    except Exception:
        m = re.search(r"\{[\s\S]*\}", txt)
        if m:
            return _json_loads_sanitizado_ia(m.group(0))
        raise


def _llamar_gemini_json(api_key, base_url, parts):
    import os as _os_sw
    if _os_sw.environ.get('IA_HABILITADA', '0').strip().lower() not in ('1', 'true', 'si', 'yes', 'on'):
        raise RuntimeError('Generaci\u00f3n con IA desactivada temporalmente (IA_HABILITADA=0) para mantener costo $0.00.')
    base_part, q_part = base_url.split("?", 1) if "?" in base_url else (base_url, "")
    k = ""
    for seg in q_part.split("&"):
        if seg.startswith("key="):
            k = seg[4:]

    cands = []
    if k:
        for mod in (
            "models/gemini-2.5-flash",
            "models/gemini-2.5-flash-lite",
            "models/gemini-flash-latest",
            "models/gemini-2.5-pro",
        ):
            u_alt = f"https://generativelanguage.googleapis.com/v1beta/{mod}:generateContent?key={k}"
            if u_alt not in cands:
                cands.append(u_alt)
    if base_url and base_url not in cands:
        cands.append(base_url)

    esperas_ciclo = [4, 8, 14, 20]
    last_err = None

    for ciclo in range(len(esperas_ciclo) + 1):
        for u_try in cands:
            es_25 = "2.5" in u_try
            thinking_cfg = {"thinkingBudget": 0} if es_25 else {"thinkingLevel": "LOW"}

            for usar_thinking in (True, False):
                gen_cfg = {
                    "responseMimeType": "application/json",
                    "temperature": 0.3,
                }
                if usar_thinking:
                    gen_cfg["thinkingConfig"] = thinking_cfg

                payload = {
                    "contents": [{"parts": parts}],
                    "generationConfig": gen_cfg,
                }
                req = urllib.request.Request(
                    u_try,
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                try:
                    with urllib.request.urlopen(req, timeout=120) as resp:
                        data = _json_loads_sanitizado_ia(resp.read().decode("utf-8"))
                    raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
                    return _extraer_json_de_texto_ia(raw_text)
                except urllib.error.HTTPError as he:
                    err_txt = ""
                    try:
                        err_txt = he.read().decode("utf-8", errors="ignore")
                    except Exception:
                        pass
                    last_err = Exception(f"HTTP {he.code} [{u_try.split('/')[-1].split('?')[0]}]: {err_txt[:220]}")
                    if he.code == 400 and "thinking" in err_txt.lower() and usar_thinking:
                        continue
                    if he.code in (404, 429, 500, 502, 503, 504):
                        time.sleep(0.5 if he.code == 404 else 1.5)
                        break
                    raise last_err
                except Exception as te:
                    last_err = Exception(f"{te} [{u_try.split('/')[-1].split('?')[0]}]")
                    break

        if ciclo < len(esperas_ciclo):
            time.sleep(esperas_ciclo[ciclo])

    prompt_solo_texto = "\n".join(p.get("text", "") for p in parts if isinstance(p, dict) and p.get("text"))
    if prompt_solo_texto.strip():
        for proveedor in (_llamar_groq_qwen_llama, _llamar_claude_directo, _llamar_openrouter):
            try:
                res_fb = proveedor(prompt_solo_texto, "Responde exclusivamente con JSON válido sin texto adicional.")
                if res_fb and getattr(res_fb, "text", "").strip():
                    return _extraer_json_de_texto_ia(res_fb.text)
            except Exception:
                continue

    if last_err:
        if "503" in str(last_err) or "429" in str(last_err):
            raise Exception("Los servidores de Gemini siguen saturados tras varios reintentos automáticos (503). Intenta de nuevo en 1 minuto o pega el enlace de GitHub Pages en el recuadro verde.")
        raise last_err
    raise Exception("No se pudo obtener respuesta de Gemini.")


def _desactivar_modulos_previos_curso(curso_obj):
    """Oculta/desactiva módulos anteriores del curso para que en el Aula Virtual solo aparezca el recién creado."""
    if not curso_obj:
        return
    try:
        mod_fields = {f.name for f in ModuloInteractivo._meta.fields}
        upd_mod = {}
        if "activo" in mod_fields:
            upd_mod["activo"] = False
        if "activa" in mod_fields:
            upd_mod["activa"] = False
        if "visible" in mod_fields:
            upd_mod["visible"] = False
        if "publicado" in mod_fields:
            upd_mod["publicado"] = False
        if upd_mod:
            ModuloInteractivo.objects.filter(curso=curso_obj).update(**upd_mod)
    except Exception:
        pass

    try:
        ev_fields = {f.name for f in Evaluacion._meta.fields}
        upd_ev = {}
        if "activa" in ev_fields:
            upd_ev["activa"] = False
        if "activo" in ev_fields:
            upd_ev["activo"] = False
        if "publicada" in ev_fields:
            upd_ev["publicada"] = False
        if "visible" in ev_fields:
            upd_ev["visible"] = False
        if upd_ev:
            Evaluacion.objects.filter(curso=curso_obj).update(**upd_ev)
    except Exception:
        pass


def _construir_kwargs_evaluacion(titulo_eval, curso_obj, fecha_limite_dt, asignatura="Matemática", instrucciones="", enlace_externo=""):
    ev_fields = {f.name for f in Evaluacion._meta.fields}
    kw = {
        "titulo": titulo_eval,
        "curso": curso_obj,
    }
    if "fecha_limite" in ev_fields:
        kw["fecha_limite"] = fecha_limite_dt
    if "asignatura" in ev_fields:
        kw["asignatura"] = asignatura
    if "descripcion" in ev_fields:
        kw["descripcion"] = instrucciones or f"Desarrolla la actividad interactiva: {titulo_eval}."
    if "instrucciones" in ev_fields:
        kw["instrucciones"] = instrucciones or f"Desarrolla la actividad interactiva: {titulo_eval}."
    if "enlace_externo" in ev_fields and enlace_externo:
        kw["enlace_externo"] = enlace_externo
    if "url_externa" in ev_fields and enlace_externo:
        kw["url_externa"] = enlace_externo
    if "link" in ev_fields and enlace_externo:
        kw["link"] = enlace_externo
    if "activa" in ev_fields:
        kw["activa"] = True
    if "activo" in ev_fields:
        kw["activo"] = True
    if "publicada" in ev_fields:
        kw["publicada"] = True
    if "visible" in ev_fields:
        kw["visible"] = True
    return kw


@staff_member_required
@require_POST
def api_actualizar_nota_sabana(request):
    try:
        data = json.loads(request.body.decode("utf-8"))
        est_id = int(data.get("estudiante_id"))
        tipo = str(data.get("tipo", "")).strip().upper()
        nota_raw = str(data.get("nota", "0")).replace(",", ".").strip()
        nota = round(max(0.0, min(10.0, float(nota_raw))), 2)

        est = get_object_or_404(EstudiantePerfil, id=est_id)
        filtro_ = (
            Q(evaluacion__titulo__startswith="")
            | Q(evaluacion__titulo__startswith="[Módulo IA]")
            | Q(evaluacion__titulo__startswith="[Modulo IA]")
            | Q(evaluacion__titulo__icontains="")
        )

        if tipo == "":
            return JsonResponse({"ok": False, "error": "La columna  fue eliminada"}, status=400)
        elif tipo == "EVALUACION":
            titulo_ev = "[Nota Manual T3] EVAL"
            ev_man = Evaluacion.objects.filter(curso=est.curso, titulo=titulo_ev).order_by("id").first()
            if not ev_man:
                ev_man = Evaluacion.objects.create(
                    curso=est.curso,
                    titulo=titulo_ev,
                    trimestre="III",
                    descripcion="Registro manual Tercer Trimestre (EVAL) - habilitado para ingreso sin internet.",
                    enlace_externo="",
                )
            elif getattr(ev_man, "trimestre", None) != "III":
                ev_man.trimestre = "III"
                ev_man.save(update_fields=["trimestre"])
            ResultadoEvaluacion.objects.update_or_create(
                evaluacion=ev_man,
                estudiante=est,
                defaults={"nota_obtenida": nota, "nota_original": nota},
            )
        else:
            return JsonResponse({"ok": False, "error": "Tipo de columna inválido"}, status=400)

        p_ent = defaultdict(float)
        for row in (
            EntregaTarea.objects.filter(estudiante=est)
            .values("tarea__tipo_tarea")
            .annotate(p=Avg("nota_calculada"))
        ):
            p_ent[row["tarea__tipo_tarea"]] = float(row["p"] or 0)

        trimestre_req = str(data.get("trimestre", "") or "").strip().upper()
        _filt_tr_eval = {"evaluacion__trimestre": trimestre_req} if trimestre_req in ("I", "II", "III") else {}
        p_eva_row = (
            ResultadoEvaluacion.objects.filter(estudiante=est, **_filt_tr_eval)
            .exclude(filtro_)
            .exclude(evaluacion__titulo__startswith="[Nota Manual")
            .aggregate(p=Avg("nota_obtenida"))
        )
        p_eva_online = float(p_eva_row["p"]) if p_eva_row["p"] is not None else None
        p_eva = round(max(p_eva_online, nota), 2) if p_eva_online is not None else nota

        PESOS_ASIST = {"P": 1.0, "J": 0.9, "A": 0.7, "F": 0.0, "FG": 0.0, "FUGA": 0.0}
        pts_a, marcadas = 0.0, 0
        for r_a in RegistroAsistencia.objects.filter(estudiante=est).values("estado"):
            c_a = (r_a["estado"] or "").strip().upper()
            if c_a in PESOS_ASIST:
                marcadas += 1
                pts_a += PESOS_ASIST[c_a]
        p_act = round((pts_a / marcadas) * 10.0, 2) if marcadas > 0 else 0.0

        p_piz_row = RegistroPizarra.objects.filter(estudiante=est).aggregate(p=Avg("nota_cuanti"))
        p_piz = float(p_piz_row["p"] or 0)

        activas = [
            n for n in (
                p_ent.get("MATERIA", 0.0),
                p_ent.get("DEBER", 0.0),
                p_ent.get("TALLER", 0.0),
                p_act,
                p_piz,
                p_eva,
            ) if n > 0
        ]
        promedio_nuevo = round(sum(activas) / len(activas), 2) if activas else 0.0

        return JsonResponse({
            "ok": True,
            "nota": p_eva,
            "nota_manual": nota,
            "nota_online": round(p_eva_online, 2) if p_eva_online is not None else None,
            "promedio": promedio_nuevo,
        })
    except Exception as e:
        return JsonResponse({"ok": False, "error": str(e)}, status=400)


@_envolver_sanitizador_ia
@staff_member_required
def panel_docente_institucional(request):
    cursos = list(CursoBGU.objects.all().order_by("nombre"))
    curso_id = request.GET.get("curso_id", "")
    exportar = request.GET.get("exportar", "")
    from .etapa2_trimestres import obtener_trimestre_vista
    trimestre_sel = obtener_trimestre_vista(request, permitir_todos=True)
    usar_filtro_trim = trimestre_sel in ("I", "II", "III")

    estudiantes_qs = EstudiantePerfil.objects.select_related("curso", "user").exclude(
        cedula='0912457215', retirado=False
    ).exclude(
        apellidos_nombres__icontains='PRUEBA DOCENTE', retirado=False
    ).order_by("curso__nombre", "apellidos_nombres", "user__last_name")
    if curso_id:
        estudiantes_qs = estudiantes_qs.filter(curso_id=curso_id)

    estudiantes = list(estudiantes_qs)
    est_ids = [e.id for e in estudiantes]

    prom_entregas = defaultdict(dict)
    for row in (
        EntregaTarea.objects.filter(estudiante_id__in=est_ids, **({"tarea__trimestre": trimestre_sel} if usar_filtro_trim else {}))
        .values("estudiante_id", "tarea__tipo_tarea")
        .annotate(p=Avg("nota_calculada"))
    ):
        prom_entregas[row["estudiante_id"]][row["tarea__tipo_tarea"]] = float(row["p"] or 0)

    filtro_ = (
        Q(evaluacion__titulo__startswith="")
        | Q(evaluacion__titulo__startswith="[Módulo IA]")
        | Q(evaluacion__titulo__startswith="[Modulo IA]")
        | Q(evaluacion__titulo__icontains="")
    )

    prom_evals_online_map = {}
    for row in (
        ResultadoEvaluacion.objects.filter(estudiante_id__in=est_ids, **({"evaluacion__trimestre": trimestre_sel} if usar_filtro_trim else {}))
        .exclude(filtro_)
        .exclude(evaluacion__titulo__startswith="[Nota Manual")
        .values("estudiante_id")
        .annotate(p=Avg("nota_obtenida"))
    ):
        prom_evals_online_map[row["estudiante_id"]] = float(row["p"] or 0)

    if trimestre_sel == "III" or not usar_filtro_trim:
        for _rm in (
            ResultadoEvaluacion.objects.filter(
                estudiante_id__in=est_ids,
                evaluacion__titulo__startswith="[Nota Manual T3]",
            )
            .select_related("evaluacion")
        ):
            _tk = _rm.evaluacion.titulo.replace("[Nota Manual T3]", "", 1).strip().upper()
            if _tk in ("EVAL", "EVALUACION"):
                _vm = round(float(_rm.nota_obtenida or 0.0), 2)
                _prev = prom_evals_online_map.get(_rm.estudiante_id, 0.0)
                if _vm > _prev:
                    prom_evals_online_map[_rm.estudiante_id] = _vm

    PESOS_ASISTENCIA = {
        "P": 1.0,
        "J": 0.9,
        "A": 0.7,
        "F": 0.0,
        "FG": 0.0,
        "FUGA": 0.0,
    }
    asist_stats = defaultdict(lambda: [0.0, 0])
    faltas_fugas_est = defaultdict(int)
    # ALERTAS_ESTRICTO_V1
    for row in RegistroAsistencia.objects.filter(estudiante_id__in=est_ids, **({"trimestre": trimestre_sel} if usar_filtro_trim else {})).values("estudiante_id", "estado"):
        est_code = (row["estado"] or "").strip().upper()
        if est_code in PESOS_ASISTENCIA:
            asist_stats[row["estudiante_id"]][1] += 1
            asist_stats[row["estudiante_id"]][0] += PESOS_ASISTENCIA[est_code]
        if est_code in ("F", "FG", "FUGA"):
            faltas_fugas_est[row["estudiante_id"]] += 1

    prom_pizarra_map = {}
    for row in (
        RegistroPizarra.objects.filter(estudiante_id__in=est_ids, **({"trimestre": trimestre_sel} if usar_filtro_trim else {}))
        .values("estudiante_id")
        .annotate(p=Avg("nota_cuanti"))
    ):
        prom_pizarra_map[row["estudiante_id"]] = float(row["p"] or 0)

    from datetime import date as _date_alerta, datetime as _dt_alerta
    from django.utils import timezone as _tz_alerta
    _ahora_alerta = _tz_alerta.now()
    _UMBRAL_ALERTA = 6.0
    def _ya_vencio(_fl):
        if _fl is None:
            return True
        if isinstance(_fl, _dt_alerta):
            if _tz_alerta.is_naive(_fl) and not _tz_alerta.is_naive(_ahora_alerta):
                _fl = _tz_alerta.make_aware(_fl, _tz_alerta.get_current_timezone())
            elif not _tz_alerta.is_naive(_fl) and _tz_alerta.is_naive(_ahora_alerta):
                _fl = _tz_alerta.make_naive(_fl)
            return _fl <= _ahora_alerta
        if isinstance(_fl, _date_alerta):
            return _fl <= _ahora_alerta.date()
        return True
    def _tiene_campo(_mdl, _nom):
        return any(getattr(_f, "name", None) == _nom for _f in _mdl._meta.fields)
    filtro_ev_ = Q(titulo__startswith="") | Q(titulo__startswith="[M\u00f3dulo IA]") | Q(titulo__startswith="[Modulo IA]") | Q(titulo__icontains="")
    tareas_curso_ids = defaultdict(list)
    tareas_vencidas_ids = defaultdict(list)
    tarea_titulo_map = {}
    _qs_t_al = Tarea.objects.filter(**({"trimestre": trimestre_sel} if usar_filtro_trim else {}))
    _campos_t = ["id", "curso_id", "titulo"] + (["fecha_limite"] if _tiene_campo(Tarea, "fecha_limite") else [])
    for _t in _qs_t_al.values(*_campos_t):
        tareas_curso_ids[_t["curso_id"]].append(_t["id"])
        tarea_titulo_map[_t["id"]] = (_t.get("titulo") or "Tarea")[:45]
        if _ya_vencio(_t.get("fecha_limite")):
            tareas_vencidas_ids[_t["curso_id"]].append(_t["id"])
    evals_curso_ids = defaultdict(list)
    evals_vencidas_ids = defaultdict(list)
    eval_titulo_map = {}
    _qs_e_al = Evaluacion.objects.filter(**({"trimestre": trimestre_sel} if usar_filtro_trim else {})).exclude(filtro_ev_).exclude(titulo__startswith="[Nota Manual")
    for _fn_s in [getattr(_f, "name", "") for _f in Evaluacion._meta.fields]:
        if _fn_s.startswith("solo_suplet"):
            _qs_e_al = _qs_e_al.exclude(**{_fn_s: True})
    _campos_e = ["id", "curso_id", "titulo"] + (["fecha_limite"] if _tiene_campo(Evaluacion, "fecha_limite") else [])
    for _ev in _qs_e_al.values(*_campos_e):
        evals_curso_ids[_ev["curso_id"]].append(_ev["id"])
        eval_titulo_map[_ev["id"]] = (_ev.get("titulo") or "Evaluacion")[:45]
        if _ya_vencio(_ev.get("fecha_limite")):
            evals_vencidas_ids[_ev["curso_id"]].append(_ev["id"])
    entregas_est_map = defaultdict(dict)
    for _re in EntregaTarea.objects.filter(estudiante_id__in=est_ids, **({"tarea__trimestre": trimestre_sel} if usar_filtro_trim else {})).values("estudiante_id", "tarea_id", "nota_calculada"):
        _k_e = _re["estudiante_id"]
        _k_t = _re["tarea_id"]
        _nv = float(_re["nota_calculada"]) if _re["nota_calculada"] is not None else None
        if _k_t not in entregas_est_map[_k_e]:
            entregas_est_map[_k_e][_k_t] = _nv
        elif _nv is not None and (entregas_est_map[_k_e][_k_t] is None or _nv > entregas_est_map[_k_e][_k_t]):
            entregas_est_map[_k_e][_k_t] = _nv
    evals_est_map = defaultdict(dict)
    for _rr in ResultadoEvaluacion.objects.filter(estudiante_id__in=est_ids, **({"evaluacion__trimestre": trimestre_sel} if usar_filtro_trim else {})).exclude(filtro_).exclude(evaluacion__titulo__startswith="[Nota Manual").values("estudiante_id", "evaluacion_id", "nota_obtenida"):
        _k_e = _rr["estudiante_id"]
        _k_v = _rr["evaluacion_id"]
        _nv = float(_rr["nota_obtenida"]) if _rr["nota_obtenida"] is not None else None
        if _k_v not in evals_est_map[_k_e]:
            evals_est_map[_k_e][_k_v] = _nv
        elif _nv is not None and (evals_est_map[_k_e][_k_v] is None or _nv > evals_est_map[_k_e][_k_v]):
            evals_est_map[_k_e][_k_v] = _nv

    filas = []
    total_con_pendientes = 0
    total_activos = 0

    _offline_ti_map = {}
    _offline_deb_map = {}
    _offline_tg_map = {}
    try:
        from .views_asistencia import _construir_datos_offline_curso
        _tri_raw = str(locals().get("trimestre_sel") or "I").upper()
        _tri_norm = "III" if "III" in _tri_raw or _tri_raw == "3" else ("II" if "II" in _tri_raw or _tri_raw == "2" else "I")
        _cid = str(locals().get("curso_id") or "").strip()
        _cursos_lista = locals().get("cursos") or []
        _est_lista = locals().get("estudiantes") or []
        _curso_ref = next((c for c in _cursos_lista if str(getattr(c, "id", "")) == _cid), None)
        if not _curso_ref and _est_lista:
            _curso_ref = getattr(_est_lista[0], "curso", None)
        _tri_arg = _tri_norm if locals().get("usar_filtro_trim", True) else None
        if _curso_ref and _est_lista:
            _off_data = _construir_datos_offline_curso(_curso_ref, _est_lista, _tri_arg, None)
            for _item in _off_data.get("filas_taller_ind", []):
                if _item.get("tiene_notas") and _item.get("estudiante"):
                    _offline_ti_map[_item["estudiante"].id] = _item.get("promedio_num", 0)
            for _item in _off_data.get("filas_deberes", []):
                if _item.get("tiene_notas") and _item.get("estudiante"):
                    _offline_deb_map[_item["estudiante"].id] = _item.get("promedio_num", 0)
            for _item in _off_data.get("filas_taller_grup", []):
                if _item.get("tiene_notas") and _item.get("estudiante"):
                    _offline_tg_map[_item["estudiante"].id] = _item.get("promedio_num", 0)
    except Exception:
        pass
    try:
        from django.db.models import Q
        from .models import (
            RegistroTallerIndividualOffline,
            RegistroDeberOffline,
            RegistroTallerGrupalOffline,
        )
        _est_ids = [getattr(e, "id", None) for e in (locals().get("estudiantes") or []) if getattr(e, "id", None)]
        _tri_q = Q()
        if locals().get("usar_filtro_trim", True):
            _t = str(locals().get("trimestre_sel") or "I").strip().upper()
            _rom = "III" if "III" in _t or _t == "3" else ("II" if "II" in _t or _t == "2" else "I")
            _tri_q = Q(trimestre__iexact=_rom) | Q(trimestre__istartswith=f"{_rom} ") | Q(trimestre__icontains=_rom)
        def _cargar_mapa(model, campo_nota, campo_alt=None):
            mapa = {}
            if not _est_ids:
                return mapa
            qs = model.objects.filter(estudiante_id__in=_est_ids)
            if _tri_q:
                qs_t = qs.filter(_tri_q)
                if qs_t.exists():
                    qs = qs_t
            acum = {}
            campos = [campo_nota] + ([campo_alt] if campo_alt else [])
            for r in qs.values("estudiante_id", *campos):
                val = r.get(campo_nota)
                if val is None and campo_alt:
                    val = r.get(campo_alt)
                if val is not None:
                    acum.setdefault(r["estudiante_id"], []).append(float(val))
            for eid, vals in acum.items():
                if vals:
                    mapa[eid] = round(sum(vals) / len(vals), 2)
            return mapa
        if not _offline_ti_map:
            _offline_ti_map.update(_cargar_mapa(RegistroTallerIndividualOffline, "nota"))
        if not _offline_deb_map:
            _offline_deb_map.update(_cargar_mapa(RegistroDeberOffline, "nota"))
        if not _offline_tg_map:
            _offline_tg_map.update(_cargar_mapa(RegistroTallerGrupalOffline, "nota", "nota_grupal"))
    except Exception as _exc_off:
        import logging
        logging.getLogger(__name__).warning("Fallback offline en modulo_ia: %s", _exc_off)
    for est in estudiantes:
        es_retirado = bool(est.retirado)
        if not es_retirado:
            total_activos += 1

        p_mat = prom_entregas[est.id].get("MATERIA", 0.0)
        p_deb = prom_entregas[est.id].get("DEBER", 0.0)
        p_tal = prom_entregas[est.id].get("TALLER", 0.0)
        p_eva = prom_evals_online_map.get(est.id, 0.0)

        puntos_asist, marcadas = asist_stats[est.id]
        p_actuacion = round((puntos_asist / marcadas) * 10.0, 2) if marcadas > 0 else 0.0
        p_pizarra = prom_pizarra_map.get(est.id, 0.0)

        notas_activas = [n for n in (p_mat, p_deb, p_tal, p_actuacion, p_pizarra, p_eva) if n > 0]
        promedio_final = round(sum(notas_activas) / len(notas_activas), 2) if notas_activas else 0.0

        motivo_alerta = ""
        if es_retirado:
            pendientes = 0
        else:
            _det_al = []
            _ent_e = entregas_est_map.get(est.id, {})
            _t_sin = [_tid for _tid in tareas_vencidas_ids.get(est.curso_id, ()) if _tid not in _ent_e]
            _t_baja = [_tid for _tid in tareas_curso_ids.get(est.curso_id, ()) if _tid in _ent_e and _ent_e[_tid] is not None and _ent_e[_tid] < _UMBRAL_ALERTA]
            _ev_e = evals_est_map.get(est.id, {})
            _e_sin = [_eid for _eid in evals_vencidas_ids.get(est.curso_id, ()) if _eid not in _ev_e]
            _e_baja = [_eid for _eid in evals_curso_ids.get(est.curso_id, ()) if _eid in _ev_e and _ev_e[_eid] is not None and _ev_e[_eid] < _UMBRAL_ALERTA]
            _n_ff = faltas_fugas_est.get(est.id, 0)
            _n_piz = 1 if (est.id in prom_pizarra_map and p_pizarra < _UMBRAL_ALERTA) else 0
            pendientes = len(_t_sin) + len(_t_baja) + len(_e_sin) + len(_e_baja) + _n_ff + _n_piz
            if _n_ff:
                _det_al.append(f"{_n_ff} falta/fuga")
            if _t_sin:
                _det_al.append(f"{len(_t_sin)} tarea sin entregar (" + ", ".join(tarea_titulo_map[_x] for _x in _t_sin[:2]) + ")")
            if _t_baja:
                _det_al.append(f"{len(_t_baja)} tarea < 6 (" + ", ".join(f"{tarea_titulo_map[_x]}={_ent_e[_x]:.1f}" for _x in _t_baja[:2]) + ")")
            if _e_sin:
                _det_al.append(f"{len(_e_sin)} eval. no rendida (" + ", ".join(eval_titulo_map[_x] for _x in _e_sin[:2]) + ")")
            if _e_baja:
                _det_al.append(f"{len(_e_baja)} eval. < 6 (" + ", ".join(f"{eval_titulo_map[_x]}={_ev_e[_x]:.1f}" for _x in _e_baja[:2]) + ")")
            if _n_piz:
                _det_al.append(f"Pizarra prom. {p_pizarra:.2f} (< 6)")
            motivo_alerta = " | ".join(_det_al)
            if pendientes > 0:
                total_con_pendientes += 1

        _off_ti = locals().get("_offline_ti_map", {})
        _off_deb = locals().get("_offline_deb_map", {})
        _off_tg = locals().get("_offline_tg_map", {})
        _val_mat = round(p_mat, 2)
        _val_deb = round(p_deb, 2)
        _val_tal = round(p_tal, 2)
        if (_val_mat in (0, 0.0, None)) and est.id in _off_ti:
            _val_mat = round(float(_off_ti[est.id]), 2)
        if (_val_deb in (0, 0.0, None)) and est.id in _off_deb:
            _val_deb = round(float(_off_deb[est.id]), 2)
        if (_val_tal in (0, 0.0, None)) and est.id in _off_tg:
            _val_tal = round(float(_off_tg[est.id]), 2)
        filas.append(
            {
                "estudiante": est,
                "retirado": es_retirado,
                "materia": _val_mat,
                "deberes": _val_deb,
                "talleres": _val_tal,
                "actuacion_clase": p_actuacion,
                "leccion_pizarra": round(p_pizarra, 2),
                "evaluaciones": round(p_eva, 2),
                "promedio": promedio_final,
                "pendientes": pendientes,
                "motivo_alerta": motivo_alerta,
            }
        )

    if exportar == "csv":
        response = HttpResponse(content_type="text/csv; charset=utf-8-sig")
        response["Content-Disposition"] = 'attachment; filename="Calificaciones_UE_Enrique_Noboa.csv"'
        writer = csv.writer(response, delimiter=";")
        writer.writerow(['UNIDAD EDUCATIVA TÉCNICA "DR. ENRIQUE NOBOA" - LA TRONCAL'])
        writer.writerow(
            [
                "Cédula",
                "Apellidos y Nombres",
                "Curso",
                "Estado",
                "Materia",
                "Deberes",
                "Talleres",
                "Actuación en Clase (/10)",
                "Lección / Pizarra",
                "Evaluación Online",
                "Promedio General",
                "Actividades Pendientes",
            ]
        )
        for f in filas:
            writer.writerow(
                [
                    f["estudiante"].cedula,
                    f["estudiante"].nombre_completo,
                    f["estudiante"].curso.nombre,
                    "RETIRADO" if f["retirado"] else "ACTIVO",
                    f["materia"],
                    f["deberes"],
                    f["talleres"],
                    f["actuacion_clase"],
                    f["leccion_pizarra"],
                    f["evaluaciones"],
                    f["promedio"],
                    "RETIRADO" if f["retirado"] else f["pendientes"],
                ]
            )
        return response

    try:
        total_modulos = ModuloInteractivo.objects.count()
    except Exception:
        total_modulos = 0

    notas_manuales_t3_json = {}
    if trimestre_sel == "III" or not usar_filtro_trim:
        try:
            from .tercer_trimestre import obtener_notas_manuales_t3
            notas_manuales_t3_json = obtener_notas_manuales_t3(est_ids) or {}
            for _eid in est_ids:
                _k_eid = str(int(_eid))
                _d_man = notas_manuales_t3_json.get(_k_eid)
                if isinstance(_d_man, dict) and "EVAL" in _d_man:
                    _v_on = round(float(prom_evals_online_map.get(_eid, 0.0) or 0.0), 2)
                    if _v_on > float(_d_man["EVAL"] or 0.0):
                        _d_man["EVAL"] = _v_on
        except Exception:
            notas_manuales_t3_json = {}

    return render(
        request,
        "cursos/panel_docente.html",
        {
            "cursos": cursos,
            "curso_id_actual": curso_id,
            "filas": filas,
            "total_estudiantes": total_activos,
            "total_modulos": total_modulos,
            "total_con_pendientes": total_con_pendientes,
            "trimestre_sel": trimestre_sel,
            "notas_manuales_t3_json": notas_manuales_t3_json,
        },
    )


def _parsear_fecha_limite_post(request):
    raw = (request.POST.get("fecha_limite") or "").strip()
    if not raw:
        return None
    dt = parse_datetime(raw)
    if dt and timezone.is_naive(dt):
        dt = timezone.make_aware(dt, timezone.get_current_timezone())
    return dt


def _limpiar_latex_profesional(val, forzar_math=False):
    if val is None:
        return ""
    s = str(val).strip()
    if not s:
        return ""
    s = re.sub(r"\\int\s*egral", "integral", s, flags=re.IGNORECASE)
    s = re.sub(r"\\int\s*ervalo", "intervalo", s, flags=re.IGNORECASE)
    s = re.sub(r"\\int\s*erpret", "interpret", s, flags=re.IGNORECASE)
    s = re.sub(r"\\int\s*roducci", "introducci", s, flags=re.IGNORECASE)
    reparaciones = [
        ("\x0crac", "\\frac"),
        ("\x09imes", "\\times"),
        ("\x09heta", "\\theta"),
        ("\x09au", "\\tau"),
        ("\x09ext", "\\text"),
        ("\x09o", "\\to"),
        ("\x08eta", "\\beta"),
        ("\x08inom", "\\binom"),
        ("\x08ar", "\\bar"),
        ("\x0dight", "\\right"),
        ("\x0dho", "\\rho"),
        ("\x07lpha", "\\alpha"),
        ("\x07pprox", "\\approx"),
    ]
    for roto, bien in reparaciones:
        s = s.replace(roto, bien)
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", s)
    s = re.sub(r"(?<![A-Za-z\\])rac\{", r"\\frac{", s)
    s = re.sub(r"(?<![A-Za-z\\])frac\{", r"\\frac{", s)
    s = re.sub(r"(?<![A-Za-z\\])sqrt\{", r"\\sqrt{", s)
    s = re.sub(r"(?<![A-Za-z\\])sqrt\[", r"\\sqrt[", s)
    s = re.sub(r"(?<![A-Za-z\\])int(?![A-Za-z])", r"\\int", s)
    s = re.sub(r"(?<![A-Za-z\\])quad(?![A-Za-z])", r"\\quad", s)
    s = re.sub(r"(?<![A-Za-z\\])cdot(?![A-Za-z])", r"\\cdot", s)
    s = re.sub(r"(?<![A-Za-z\\])times(?![A-Za-z])", r"\\times", s)
    s = re.sub(r"(?<![A-Za-z\\])pm(?![A-Za-z])", r"\\pm", s)
    s = re.sub(r"(?<![A-Za-z\\])leq(?![A-Za-z])", r"\\leq", s)
    s = re.sub(r"(?<![A-Za-z\\])geq(?![A-Za-z])", r"\\geq", s)
    s = re.sub(r"(?<![A-Za-z\\])neq(?![A-Za-z])", r"\\neq", s)
    s = re.sub(r"(?<![A-Za-z\\])infty(?![A-Za-z])", r"\\infty", s)
    s = s.replace("\\(", "$").replace("\\)", "$")
    s = s.replace("\\[", "$$").replace("\\]", "$$")
    s = re.sub(r"\\\\(frac|int|sqrt|sum|lim|left|right|cdot|times|pm|leq|geq|neq|infty|alpha|beta|theta|pi|sin|cos|tan|ln|log|text|quad)", r"\\\1", s)
    if s.count("$") % 2 == 1:
        if s.endswith("$") and not s.startswith("$"):
            if ":" in s:
                pref, rest = s.split(":", 1)
                s = f"{pref}: ${rest.lstrip()}"
            else:
                s = f"${s}"
        elif s.startswith("$") and not s.endswith("$"):
            s = f"{s}$"
        else:
            s = s.replace("$", "")
    if "$" not in s:
        sin_cmds = re.sub(r"\\[a-zA-Z]+", "", s)
        tiene_prosa = bool(re.search(r"[a-zA-Z\u00e1\u00e9\u00ed\u00f3\u00fa\u00c1\u00c9\u00cd\u00d3\u00da\u00f1\u00d1]{5,}", sin_cmds))
        if forzar_math and not tiene_prosa and any(tok in s for tok in ("\\", "^", "_", "=", "+", "-")) and len(s) <= 320:
            s = f"${s}$"
        elif any(cmd in s for cmd in ("\\frac", "\\int", "\\sqrt", "\\sum", "\\lim", "\\neq", "\\quad")):
            if not tiene_prosa:
                s = f"${s}$"
            elif ":" in s:
                pref, rest = s.split(":", 1)
                rest_st = rest.strip()
                if rest_st and any(cmd in rest_st for cmd in ("\\frac", "\\int", "\\sqrt", "\\sum", "\\lim")):
                    s = f"{pref}: ${rest_st}$"
    return s


def _normalizar_contenido_buho(parsed, titulo=""):
    if not isinstance(parsed, dict):
        parsed = {}
    buho = parsed.get("buho_guia")
    if not isinstance(buho, dict):
        buho = {}
    parsed["buho_guia"] = {
        "bienvenida": _limpiar_latex_profesional(buho.get("bienvenida") or f"Domina {titulo or 'este tema'} paso a paso."),
        "tip_infografia": _limpiar_latex_profesional(buho.get("tip_infografia") or "Estudia la materia esencial y analiza cada ejercicio resuelto."),
        "tip_juego": _limpiar_latex_profesional(buho.get("tip_juego") or "Resuelve cada ejercicio verificando signos y exponentes."),
        "animo_error": _limpiar_latex_profesional(buho.get("animo_error") or "Revisa el procedimiento paso a paso y vuelve a intentarlo."),
        "victoria": _limpiar_latex_profesional(buho.get("victoria") or "Excelente dominio del tema."),
    }

    formula_prin = _limpiar_latex_profesional(
        parsed.get("formula_principal") or parsed.get("notacion_general") or "",
        forzar_math=True,
    )
    parsed["formula_principal"] = formula_prin
    parsed["notacion_general"] = formula_prin

    raw_mat = parsed.get("materia_esencial")
    if not isinstance(raw_mat, list) or not raw_mat:
        raw_mat = parsed.get("anatomia_pasos") if isinstance(parsed.get("anatomia_pasos"), list) else []
    clean_mat = []
    for idx, m in enumerate(raw_mat):
        if isinstance(m, dict):
            clean_mat.append({
                "num": idx + 1,
                "titulo": _limpiar_latex_profesional(m.get("titulo") or f"Regla clave {idx + 1}"),
                "regla_latex": _limpiar_latex_profesional(m.get("regla_latex") or m.get("expresion") or "", forzar_math=True),
                "explicacion": _limpiar_latex_profesional(m.get("explicacion") or m.get("detalle") or ""),
                "nota_clave": _limpiar_latex_profesional(m.get("nota_clave") or ""),
            })
    parsed["materia_esencial"] = clean_mat

    raw_res = parsed.get("ejercicios_resueltos")
    if not isinstance(raw_res, list) or not raw_res:
        raw_res = parsed.get("tarjetas_infografia") if isinstance(parsed.get("tarjetas_infografia"), list) else []
    clean_res = []
    for idx, r in enumerate(raw_res):
        if isinstance(r, dict):
            pasos_raw = r.get("pasos") or r.get("ejemplo_pasos") or []
            if isinstance(pasos_raw, str):
                pasos_raw = [p.strip() for p in pasos_raw.splitlines() if p.strip()]
            pasos_clean = [_limpiar_latex_profesional(p) for p in pasos_raw if str(p).strip()]
            clean_res.append({
                "num": idx + 1,
                "nivel": _limpiar_latex_profesional(r.get("nivel") or ("Básico" if idx < 2 else ("Intermedio" if idx < 4 else "Avanzado"))),
                "titulo": _limpiar_latex_profesional(r.get("titulo") or f"Ejercicio Resuelto {idx + 1}"),
                "enunciado": _limpiar_latex_profesional(r.get("enunciado") or r.get("ejemplo_enunciado") or "", forzar_math=True),
                "pasos": pasos_clean,
                "resultado_final": _limpiar_latex_profesional(r.get("resultado_final") or r.get("ejemplo_resultado") or "", forzar_math=True),
            })
    parsed["ejercicios_resueltos"] = clean_res

    raw_dc = parsed.get("deber_casa") if isinstance(parsed.get("deber_casa"), list) else []
    clean_dc = []
    for idx, d in enumerate(raw_dc):
        if isinstance(d, dict):
            dif = d.get("tema") or d.get("dificultad") or ("Básico" if idx < 3 else ("Intermedio" if idx < 7 else "Avanzado"))
            clean_dc.append({
                "num": idx + 1,
                "tema": _limpiar_latex_profesional(dif),
                "enunciado": _limpiar_latex_profesional(d.get("enunciado") or d.get("pregunta") or ""),
            })
    parsed["deber_casa"] = clean_dc

    raw_deber = parsed.get("tarea_guiada") if isinstance(parsed.get("tarea_guiada"), list) else []
    clean_deber = []
    for idx, q in enumerate(raw_deber):
        if not isinstance(q, dict):
            continue
        dif = q.get("dificultad") or ("Básico" if idx < 2 else ("Intermedio" if idx < 4 else "Avanzado"))
        opts = [_limpiar_latex_profesional(o) for o in (q.get("opciones") or ["Opción A", "Opción B", "Opción C", "Opción D"])]
        c_val = _normalizar_indice_correcto_item(q, opts)
        clean_deber.append({
            "pregunta": _limpiar_latex_profesional(q.get("pregunta", f"Ejercicio guiado {idx+1}")),
            "opciones": opts,
            "indice_correcto": c_val,
            "correcta": c_val,
            "dificultad": _limpiar_latex_profesional(dif),
            "explicacion": _limpiar_latex_profesional(q.get("explicacion", "Aplica paso a paso las reglas estudiadas en la materia.")),
            "pista_buho": _limpiar_latex_profesional(q.get("pista_buho") or q.get("explicacion") or "Reescribe exponentes negativos o radicales antes de operar."),
        })
    parsed["tarea_guiada"] = clean_deber

    evs = parsed.get("evaluacion_20") if isinstance(parsed.get("evaluacion_20"), list) else []
    clean_evs = []
    for idx, q in enumerate(evs):
        if not isinstance(q, dict):
            continue
        c_val = q.get("indice_correcto") if q.get("indice_correcto") is not None else q.get("correcta", 0)
        opts = [_limpiar_latex_profesional(o) for o in (q.get("opciones") or ["Opción A", "Opción B", "Opción C", "Opción D"])]
        clean_evs.append({
            "pregunta": _limpiar_latex_profesional(q.get("pregunta", f"Pregunta {idx+1}")),
            "opciones": opts,
            "indice_correcto": c_val,
            "correcta": c_val,
            "explicacion": _limpiar_latex_profesional(q.get("explicacion", "Verifica cada paso algebraico.")),
            "pista_buho": _limpiar_latex_profesional(q.get("pista_buho") or q.get("explicacion") or "Identifica los datos y aplica la propiedad correspondiente."),
        })
    parsed["evaluacion_20"] = clean_evs
    return parsed


# === INICIO CONTEXTO MODULO SUPLETORIO ===
import threading as _thr_sup_mod
from django.db.models.signals import pre_save as _pre_save_sup

_SUP_MOD_LOCAL = _thr_sup_mod.local()

def _aplicar_flag_supletorio_modulo(sender, instance, **kwargs):
    if getattr(_SUP_MOD_LOCAL, "activo", False):
        instance.solo_supletorio = True

_pre_save_sup.connect(_aplicar_flag_supletorio_modulo, sender=ModuloInteractivo)
# === FIN CONTEXTO MODULO SUPLETORIO ===

@_envolver_sanitizador_ia
def crear_modulo_ia(request):
    try:
        migrar_evaluaciones_sin_sobrescribir()
    except Exception:
        pass
    cursos = CursoBGU.objects.all().order_by("nombre")
    tareas = Tarea.objects.all().order_by("-id")[:30]
    modulos_recientes = list(ModuloInteractivo.objects.select_related("curso", "evaluacion_vinculada")[:12])
    for m in modulos_recientes:
        tit_ev = m.evaluacion_vinculada.titulo if m.evaluacion_vinculada else m.titulo
        m.es_ = _es_titulo_(tit_ev)

    error_msg = None

    _SUP_MOD_LOCAL.activo = False
    if request.method == "POST":
        _SUP_MOD_LOCAL.activo = (request.POST.get("solo_supletorio") == "1")
        _normalizar_curso_bgu_post(request)
        _raw_curso = (request.POST.get("curso") or request.POST.get("curso_id") or "").strip()
        if _raw_curso in ("2DO_BGU", "3ERO_BGU"):
            _pref = "2DO" if _raw_curso == "2DO_BGU" else "3RO"
            _esp_in = (request.POST.get("especialidad") or "").strip().lower()
            _par_in = (request.POST.get("paralelo") or "").strip().lower()
            _par_letra = re.sub(r"^paralelo\s+", "", _par_in).strip()

            def _es_nivel(nom):
                low = (nom or "").strip().lower()
                if _pref == "2DO":
                    return bool(re.match(r"^(2do|2°|segundo)\b", low))
                return bool(re.match(r"^(3ro|3°|tercero)\b", low))

            _candidatos = [c for c in CursoBGU.objects.all().order_by("id") if _es_nivel(c.nombre)]
            _elegido = None
            for _c in _candidatos:
                _cn = _c.nombre.lower()
                if (_esp_in and _esp_in in _cn) and (_par_letra and re.search(rf"['\"\s]{re.escape(_par_letra)}(?:['\"\s]|$)", _cn)):
                    _elegido = _c
                    break
            if not _elegido and _esp_in:
                for _c in _candidatos:
                    if _esp_in in _c.nombre.lower():
                        _elegido = _c
                        break
            if not _elegido and _candidatos:
                _elegido = _candidatos[0]
            if _elegido:
                _post_mut = request.POST.copy()
                _post_mut["curso"] = str(_elegido.id)
                _post_mut["curso_id"] = str(_elegido.id)
                request.POST = _post_mut

        titulo = request.POST.get("titulo", "").strip()
        asignatura = request.POST.get("asignatura", "Matemática").strip()
        institucion = request.POST.get(
            "institucion", 'UNIDAD EDUCATIVA TÉCNICA "DR. ENRIQUE NOBOA" • LA TRONCAL'
        ).strip()
        curso_id = request.POST.get("curso_id")
        especialidad = request.POST.get("especialidad", "Informática")
        paralelo = request.POST.get("paralelo", "A")
        destreza = request.POST.get("destreza_indicadores", "").strip()
        tiempo_minutos = int(request.POST.get("tiempo_minutos") or 30)
        tarea_id = request.POST.get("tarea_id") or None
        destino_sabana = "EVALUACION"
        es_ = False
        enlace_github = (request.POST.get("enlace_github") or "").strip()
        fotos = request.FILES.getlist("fotos_texto")

        api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not titulo or not curso_id:
            error_msg = "Debes ingresar el tema del módulo y seleccionar el curso."
        elif enlace_github:
            curso = get_object_or_404(CursoBGU, id=curso_id)
            prefijo_eval = "" if es_ else "[Evaluación IA]"
            titulo_eval_vinculada = f"{prefijo_eval} {titulo}"
            fecha_limite_dt = _parsear_fecha_limite_post(request)
            inst_texto = destreza or f"Desarrolla la actividad interactiva sobre {titulo}."
            tarea_obj = Tarea.objects.filter(id=tarea_id).first() if tarea_id else None

            def _nivel_grupo_ext(nombre_curso):
                low = (nombre_curso or "").strip().lower()
                if re.match(r"^(2do|2°|segundo)\b", low):
                    return "2DO"
                if re.match(r"^(3ro|3°|tercero)\b", low):
                    return "3RO"
                return None

            aplicar_todos = (
                request.POST.get("aplicar_todos_nivel") == "1"
                if "aplicar_todos_nivel_presente" in request.POST
                else True
            )
            grupo = _nivel_grupo_ext(curso.nombre if curso else "")
            cursos_destino = [curso]
            if aplicar_todos and grupo:
                todos_nivel = [
                    c for c in CursoBGU.objects.all().order_by("id")
                    if _nivel_grupo_ext(c.nombre) == grupo
                ]
                if todos_nivel:
                    cursos_destino = [curso] + [c for c in todos_nivel if c.id != curso.id]

            contenido_ext = {
                "es_migrado_externo": True,
                "enlace_externo": enlace_github,
                "instrucciones": inst_texto,
            }
            json_ext = json.dumps(contenido_ext, ensure_ascii=False)
            modulo_principal = None

            for c_dest in cursos_destino:
                # Ocultar/desactivar los módulos anteriores del curso para que solo aparezca el recién creado
                _desactivar_modulos_previos_curso(c_dest)

                ev_kwargs = _construir_kwargs_evaluacion(
                    titulo_eval_vinculada,
                    c_dest,
                    fecha_limite_dt,
                    asignatura=asignatura,
                    instrucciones=inst_texto,
                    enlace_externo=enlace_github,
                )
                eval_dest = Evaluacion.objects.create(**ev_kwargs)

                if c_dest.id == curso.id:
                    tarea_dest = tarea_obj
                    esp_dest = especialidad
                    par_dest = paralelo
                else:
                    tarea_dest = None
                    esp_dest, par_dest = _detectar_especialidad_paralelo(c_dest.nombre)
                    esp_dest = esp_dest or especialidad
                    par_dest = par_dest or paralelo

                mod_creado = ModuloInteractivo.objects.create(
                    fecha_limite=fecha_limite_dt,
                    titulo=titulo,
                    asignatura=asignatura,
                    institucion=institucion,
                    curso=c_dest,
                    especialidad=esp_dest,
                    paralelo=par_dest,
                    destreza_indicadores=inst_texto,
                    tiempo_minutos=tiempo_minutos,
                    contenido_json=json_ext,
                    evaluacion_vinculada=eval_dest,
                    tarea_deber_vinculada=tarea_dest,
                )
                if modulo_principal is None:
                    modulo_principal = mod_creado

            return redirect("ver_modulo_interactivo", modulo_id=modulo_principal.id)
        elif not api_key:
            error_msg = "Falta configurar la variable GEMINI_API_KEY en Render."
        else:
            curso = get_object_or_404(CursoBGU, id=curso_id)
            destreza_txt = destreza if destreza else "Alineado al currículo vigente del Ministerio de Educación de Ecuador."
            curso_nombre = getattr(curso, "nombre", "") or ""
            instrucciones_docente = destreza_txt
            contexto_extra = ""

            prompt_parte1 = f"""
Actúa como un catedrático experto en Matemática de Bachillerato General Unificado (BGU - Ecuador) preparando una guía de estudio de excelencia académica.
Tema: "{titulo}". Curso: "{curso_nombre}".
Instrucciones adicionales del docente: "{instrucciones_docente}".
{contexto_extra}
- Analiza también los documentos PDF o imágenes adjuntas y extrae fielmente sus ejercicios y rigor matemático.

REGLAS ESTRICTAS DE NOTACIÓN MATEMÁTICA Y CALIDAD PEDAGÓGICA:
1. Toda fórmula, expresión algebraica, exponente, fracción o radical DEBE escribirse en LaTeX válido envuelto estrictamente entre signos de dólar `$ ... $` (o `$$ ... $$` para fórmulas principales).
2. En JSON debes escapar correctamente la barra invertida de LaTeX (`\\frac{{a}}{{b}}`, `\\int`, `\\sqrt{{x}}`, `\\sqrt[3]{{x^2}}`, `\\cdot`). Nunca dejes comandos sin barra ni símbolos rotos.
3. NO generes infografías decorativas. Genera únicamente MATERIA ESENCIAL (lo más importante, definiciones precisas, propiedades y reglas clave) y EJERCICIOS RESUELTOS PASO A PASO bien definidos.
4. RIGOR EN EJERCICIOS Y DEBER EN CASA:
   - Evita ejercicios triviales de un solo término.
   - Los 10 ejercicios de "deber_casa" deben tener expresiones de 3 a 5 términos e incluir obligatoriamente EXPONENTES NEGATIVOS (ej. $x^{{-3}}$, $\\frac{{5}}{{x^4}}$) y EXPONENTES FRACCIONARIOS / RADICALES (ej. $x^{{3/2}}$, $\\sqrt{{x}}$, $\\sqrt[3]{{x^2}}$, $\\frac{{2}}{{\\sqrt{{x}}}}$) adaptados al tema "{titulo}".

Devuelve ÚNICAMENTE un objeto JSON válido con esta estructura exacta:
{{
  "subtitulo": "Subtítulo académico claro del tema",
  "formula_principal": "$$\\text{{Fórmula o teorema central del tema en LaTeX}}$$",
  "materia_esencial": [
    {{
      "titulo": "Concepto o regla fundamental 1",
      "regla_latex": "$\\text{{Expresión simbólica o propiedad clave}}$",
      "explicacion": "Explicación clara, directa y rigurosa de cómo y cuándo se aplica esta regla.",
      "nota_clave": "Advertencia sobre errores comunes (signos, exponentes negativos o fraccionarios)."
    }}
  ],
  "ejercicios_resueltos": [
    {{
      "nivel": "Básico | Intermedio | Avanzado",
      "titulo": "Título descriptivo del caso resuelto",
      "enunciado": "$\\text{{Enunciado matemático completo del ejercicio}}$",
      "pasos": [
        "Paso 1: Reescribir radicales y potencias del denominador usando exponentes fraccionarios y negativos: $...$",
        "Paso 2: Aplicar la regla correspondiente término a término: $...$",
        "Paso 3: Simplificar coeficientes fraccionarios y expresar el resultado en forma ordenada: $...$"
      ],
      "resultado_final": "$\\text{{Respuesta final simplificada}}$"
    }}
  ],
  "tarea_guiada": [
    {{
      "dificultad": "Básico | Intermedio | Avanzado",
      "pregunta": "Enunciado con LaTeX entre $...$ (incluyendo varios términos, exponentes negativos y fraccionarios)",
      "opciones": ["$Opción A$", "$Opción B$", "$Opción C$", "$Opción D$"],
      "indice_correcto": 0,
      "explicacion": "Solución detallada paso a paso."
    }}
  ],
  "deber_casa": [
    {{
      "num": 1,
      "tema": "Básico | Intermedio | Avanzado",
      "enunciado": "Resolver: $...$ (Ejercicios 1-3: 3-4 términos; Ejercicios 4-7: 4 términos con exponentes negativos y fracciones; Ejercicios 8-10: 4-5 términos combinando exponentes negativos, fraccionarios y radicales)"
    }}
  ]
}}
CANTIDADES EXACTAS OBLIGATORIAS: "materia_esencial" (4 bloques esenciales), "ejercicios_resueltos" (6 ejercicios resueltos paso a paso: 2 Básico, 2 Intermedio, 2 Avanzado), "tarea_guiada" (6 ejercicios), "deber_casa" (10 ejercicios rigurosos).
"""

            prompt_parte2 = f"""
Eres docente de Bachillerato en Ecuador (U.E. Técnica "Dr. Enrique Noboa" - La Troncal).
Genera el paquete gamificado del Búho Matemático y una evaluación exacta de 10 preguntas (8 ejercicios prácticos + 2 problemas de razonamiento aplicados a la vida real o especialidad técnica) sobre:
- Tema: {titulo}
- Asignatura: {asignatura}
- Curso: {curso.nombre}
- Destreza e Indicadores: {destreza_txt}
{"- Toma en cuenta también los documentos PDF adjuntos del texto escolar." if fotos else ""}

REGLAS:
1. Usa LaTeX entre $...$ solo para fórmulas matemáticas (ej. $\\bar{{x}} = 12$). NUNCA pongas palabras en español ni \\text{{...}} dentro de $...$.
2. Preguntas y opciones concisas y directas.
3. Devuelve ÚNICAMENTE un JSON válido con "buho_guia", "juego_retos" (5 retos_relampago y 4 parejas_memoria) y "evaluacion_20" con EXACTAMENTE 10 preguntas (indices 0..7 tipo "ejercicio", indices 8..9 tipo "razonamiento" con "pista_buho"):
{{
  "evaluacion_20": [
    {{
      "numero": 1,
      "pregunta": "Enunciado de la pregunta",
      "opciones": ["Opción A", "Opción B", "Opción C", "Opción D"],
      "indice_correcto": 0
    }}
  ]
}}
"""

            archivos_adjuntos = []
            for arch in fotos[:3]:
                nombre_low = (getattr(arch, "name", "") or "").lower()
                ctype = (getattr(arch, "content_type", "") or "").lower()
                if nombre_low.endswith(".pdf") or "pdf" in ctype:
                    arch.seek(0)
                    b64_pdf = base64.b64encode(arch.read()).decode("utf-8")
                    archivos_adjuntos.append({"mime_type": "application/pdf", "data": b64_pdf})
                else:
                    archivos_adjuntos.append({"mime_type": "image/jpeg", "data": _optimizar_imagen_b64(arch)})

            parts_1 = [{"text": prompt_parte1}]
            parts_2 = [{"text": prompt_parte2}]
            for adj in archivos_adjuntos:
                inline = {"inline_data": adj}
                parts_1.append(inline)
                parts_2.append(inline)

            url = _gemini_url(api_key)
            try:
                res_1 = _llamar_gemini_json(api_key, url, parts_1)
                time.sleep(1.5)
                res_2 = _llamar_gemini_json(api_key, url, parts_2)

                parsed = {
                    "subtitulo": res_1.get("subtitulo", titulo),
                    "formula_principal": res_1.get("formula_principal") or res_1.get("notacion_general", ""),
                    "notacion_general": res_1.get("formula_principal") or res_1.get("notacion_general", ""),
                    "materia_esencial": res_1.get("materia_esencial") or res_1.get("anatomia_pasos", []),
                    "ejercicios_resueltos": res_1.get("ejercicios_resueltos") or res_1.get("tarjetas_infografia", []),
                    "tarea_guiada": res_1.get("tarea_guiada", []),
                    "deber_casa": res_1.get("deber_casa", []),
                    "evaluacion_20": res_2.get("evaluacion_20", []),
                }

                prefijo_eval = "" if es_ else "[Evaluación IA]"
                titulo_eval_vinculada = f"{prefijo_eval} {titulo}"

                parsed = _normalizar_contenido_buho(parsed, titulo)
                fecha_limite_dt = _parsear_fecha_limite_post(request)
                tarea_obj = Tarea.objects.filter(id=tarea_id).first() if tarea_id else None

                def _nivel_grupo(nombre_curso):
                    low = (nombre_curso or "").strip().lower()
                    if re.match(r"^(2do|2°|segundo)\b", low):
                        return "2DO"
                    if re.match(r"^(3ro|3°|tercero)\b", low):
                        return "3RO"
                    return None

                def _clonar_registro(obj, curso_dest):
                    if obj is None:
                        return None
                    if getattr(obj, "curso_id", None) == curso_dest.id:
                        return obj
                    cls = obj.__class__
                    kwargs = {}
                    for f in cls._meta.fields:
                        if f.primary_key:
                            continue
                        if f.name == "curso":
                            kwargs["curso"] = curso_dest
                        else:
                            kwargs[f.name] = getattr(obj, f.attname)
                    if cls.__name__ == "Tarea":
                        existente = cls.objects.filter(titulo=kwargs.get("titulo"), curso=curso_dest).first()
                        if existente:
                            return existente
                    return cls.objects.create(**kwargs)

                aplicar_todos = (
                    request.POST.get("aplicar_todos_nivel") == "1"
                    if "aplicar_todos_nivel_presente" in request.POST
                    else True
                )
                grupo = _nivel_grupo(curso.nombre if curso else "")
                cursos_destino = [curso] if curso else []
                if aplicar_todos and grupo:
                    todos_nivel = [
                        c for c in CursoBGU.objects.all().order_by("id")
                        if _nivel_grupo(c.nombre) == grupo
                    ]
                    if todos_nivel:
                        cursos_destino = [curso] + [c for c in todos_nivel if c.id != curso.id]

                modulo_principal = None
                json_base = json.dumps(parsed, ensure_ascii=False)
                for c_dest in cursos_destino:
                    _desactivar_modulos_previos_curso(c_dest)
                    ev_kw = _construir_kwargs_evaluacion(
                        titulo_eval_vinculada,
                        c_dest,
                        fecha_limite_dt,
                        asignatura=asignatura,
                        instrucciones=destreza_txt,
                    )
                    eval_dest = Evaluacion.objects.create(**ev_kw)

                    if c_dest.id == curso.id:
                        tarea_dest = tarea_obj
                        esp_dest = especialidad
                        par_dest = paralelo
                        json_dest = json_base
                    else:
                        tarea_dest = _clonar_registro(tarea_obj, c_dest)
                        esp_dest, par_dest = _detectar_especialidad_paralelo(c_dest.nombre)
                        esp_dest = esp_dest or especialidad
                        par_dest = par_dest or paralelo
                        json_dest = json_base
                        if curso and curso.nombre and c_dest.nombre:
                            json_dest = json_dest.replace(curso.nombre, c_dest.nombre)
                            json_dest = json_dest.replace(curso.nombre.upper(), c_dest.nombre.upper())

                    mod_creado = ModuloInteractivo.objects.create(
                        fecha_limite=fecha_limite_dt,
                        titulo=titulo,
                        asignatura=asignatura,
                        institucion=institucion,
                        curso=c_dest,
                        especialidad=esp_dest,
                        paralelo=par_dest,
                        destreza_indicadores=destreza_txt,
                        tiempo_minutos=tiempo_minutos,
                        contenido_json=json_dest,
                        evaluacion_vinculada=eval_dest,
                        tarea_deber_vinculada=tarea_dest,
                    )
                    if modulo_principal is None:
                        modulo_principal = mod_creado

                return redirect("ver_modulo_interactivo", modulo_id=modulo_principal.id)
            except Exception as e:
                error_msg = f"Ocurrió un inconveniente al generar con Gemini: {str(e)}"

    return render(
        request,
        "cursos/generar_modulo_ia.html",
        {
            "cursos": cursos,
            "tareas": tareas,
            "modulos_recientes": modulos_recientes,
            "error_msg": error_msg,
        },
    )


def _construir_nomina_modulo(modulo):
    evaluados_map = {}
    if getattr(modulo, "evaluacion_vinculada_id", None):
        for res in ResultadoEvaluacion.objects.filter(evaluacion_id=modulo.evaluacion_vinculada_id):
            evaluados_map[res.estudiante_id] = {
                "nota": f"{float(res.nota_obtenida):.2f}",
                "fecha": res.fecha_registro.strftime("%d/%m/%Y %H:%M") if getattr(res, "fecha_registro", None) else "",
            }

    tit_mod = (getattr(modulo, "titulo", "") or "").strip()
    if len(tit_mod) >= 5:
        for res in ResultadoEvaluacion.objects.filter(evaluacion__titulo__icontains=tit_mod):
            if res.estudiante_id not in evaluados_map:
                evaluados_map[res.estudiante_id] = {
                    "nota": f"{float(res.nota_obtenida):.2f}",
                    "fecha": res.fecha_registro.strftime("%d/%m/%Y %H:%M") if getattr(res, "fecha_registro", None) else "",
                }

    nomina_map = {}
    for est in EstudiantePerfil.objects.select_related("curso", "user").filter(retirado=False).exclude(cedula='0912457215').exclude(apellidos_nombres__icontains='PRUEBA DOCENTE'):
        ced = (est.cedula or "").strip()
        if not ced:
            continue
        c_nom = est.curso.nombre if est.curso else ""
        esp_e, par_e = _detectar_especialidad_paralelo(c_nom)
        ev_info = evaluados_map.get(est.id)
        nomina_map[ced] = {
            "nombre": next(
                (f"{(est.cedula or '').strip()} - {n}" for n in (
                    (getattr(est, "apellidos_nombres", None) or "").strip(),
                    (est.user.get_full_name() or "").strip() if getattr(est, "user", None) else "",
                    (getattr(est, "nombre_completo", None) or "").strip(),
                ) if n and n != (est.cedula or "").strip()),
                (est.cedula or "").strip(),
            ),
            "curso_id": est.curso_id,
            "curso": c_nom,
            "especialidad": esp_e,
            "paralelo": par_e,
            "ya_evaluado": bool(ev_info),
            "nota_obtenida": ev_info["nota"] if ev_info else "",
            "fecha_evaluacion": ev_info["fecha"] if ev_info else "",
        }
    return nomina_map


def ver_modulo_interactivo(request, modulo_id):
    try:
        reparar_registros_corruptos()
    except Exception:
        pass
    modulo = get_object_or_404(ModuloInteractivo, id=modulo_id)
    # GUARD_SEMAFORO_MODULO
    is_staff = getattr(request, 'user', None) and request.user.is_authenticated and request.user.is_staff
    if not getattr(modulo, 'habilitado', True) and not is_staff:
        p_url = f'/curso/{modulo.curso_id}/portal/' if getattr(modulo, 'curso_id', None) else '/'
        html_lock = (
            "<!DOCTYPE html><html lang='es'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'></head>"
            "<body style='font-family:sans-serif;background:#f1f5f9;display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0;padding:16px;'>"
            "<div style='background:#fff;max-width:440px;width:100%;border-radius:16px;padding:26px;text-align:center;border:2px solid #f59e0b;'>"
            "<div style='font-size:42px;'>🔒</div><h2 style='margin:8px 0;color:#0f172a;'>Módulo Próximamente</h2>"
            f"<p style='color:#475569;font-size:14px;'>El módulo <strong>{modulo.titulo}</strong> aún no ha sido habilitado por el docente.</p>"
            f"<a href='{p_url}' style='display:inline-block;margin-top:12px;background:#1d4ed8;color:#fff;text-decoration:none;font-weight:700;padding:10px 18px;border-radius:10px;'>Volver al Portal del Curso</a>"
            "</div></body></html>"
        )
        return HttpResponse(html_lock, status=403)

    raw_json = modulo.contenido_json
    if isinstance(raw_json, dict):
        contenido = sanitizar_contenido_modulo_ia(dict(raw_json), getattr(modulo, "titulo", ""))
    elif isinstance(raw_json, str) and raw_json.strip():
        try:
            parsed = _json_loads_sanitizado_ia(raw_json)
            contenido = parsed if isinstance(parsed, dict) else {}
        except Exception:
            contenido = {}
    else:
        contenido = {}

    contenido = _normalizar_contenido_buho(dict(contenido), getattr(modulo, "titulo", ""))
    nomina_map = _construir_nomina_modulo(modulo)
    nomina_json_str = json.dumps(nomina_map, ensure_ascii=False)
    cedula_inicial = request.GET.get("cedula", "").strip()
    ir_evaluacion = request.GET.get("ir", "").strip().lower() in ("1", "true", "evaluacion", "eval")

    if cedula_inicial and cedula_inicial != "0912457215":
        info_est = nomina_map.get(cedula_inicial)
        if info_est and info_est.get("ya_evaluado"):
            html_bloqueo = f"""
            <!DOCTYPE html>
            <html lang="es">
            <head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>Evaluación Ya Rendida</title></head>
            <body style="font-family:system-ui,-apple-system,sans-serif;background:#f8fafc;display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0;padding:16px;">
              <div style="background:#fff;border:2px solid #dc2626;border-radius:16px;padding:32px;max-width:480px;width:100%;text-align:center;box-shadow:0 10px 25px rgba(0,0,0,0.08);">
                <div style="font-size:44px;margin-bottom:10px;">🔒</div>
                <h2 style="color:#991b1b;margin:0 0 10px;">Evaluación Ya Rendida</h2>
                <p style="color:#334155;font-size:15px;line-height:1.5;margin:0 0 16px;">
                  El estudiante <strong>{info_est.get('nombre')}</strong> ya completó esta evaluación anteriormente.
                </p>
                <div style="background:#fef2f2;border:1px solid #fecaca;border-radius:10px;padding:14px;margin-bottom:18px;">
                  <div style="font-size:12px;color:#7f1d1d;text-transform:uppercase;font-weight:700;">Calificación Oficial Registrada</div>
                  <div style="font-size:28px;font-weight:800;color:#b91c1c;margin-top:4px;">{info_est.get('nota_obtenida')} / 10</div>
                  <div style="font-size:12px;color:#64748b;margin-top:4px;">Fecha: {info_est.get('fecha_evaluacion') or 'Registrada'}</div>
                </div>
                <p style="font-size:13px;color:#64748b;margin:0;">
                  Por disposición académica, solo se permite <strong>1 intento único</strong> por estudiante sin importar el dispositivo o lugar de conexión.
                </p>
              </div>
            </body>
            </html>
            """
            return HttpResponse(html_bloqueo, status=403)

    enlace_ext = (contenido.get("enlace_externo") or "").strip()
    if not enlace_ext and getattr(modulo, "evaluacion_vinculada", None):
        enlace_ext = (getattr(modulo.evaluacion_vinculada, "enlace_externo", None) or "").strip()

    if contenido.get("es_migrado_externo") or enlace_ext:
        raw_inst = limpiar_signos_utf8(contenido.get("instrucciones") or modulo.destreza_indicadores or "").strip()
        if not enlace_ext and raw_inst:
            m_u = re.search(r"https?://\S+", raw_inst)
            if m_u:
                enlace_ext = m_u.group(0).rstrip(".,;)")
        instrucciones_limpias = re.sub(r"https?://\S+", "", raw_inst).strip()
        if not instrucciones_limpias:
            instrucciones_limpias = "Revisa el material y desarrolla la actividad evaluativa del módulo."

        return render(
            request,
            "cursos/modulo_migrado.html",
            {
                "modulo": modulo,
                "esta_atrasado": bool(getattr(modulo, "fecha_limite", None) and timezone.now() > modulo.fecha_limite),
                "nota_maxima": "7.00" if (getattr(modulo, "fecha_limite", None) and timezone.now() > modulo.fecha_limite) else "10.00",
                "fecha_limite_str": timezone.localtime(modulo.fecha_limite).strftime("%d/%m/%Y %H:%M") if getattr(modulo, "fecha_limite", None) else "",
                "asignatura_limpia": limpiar_signos_utf8(modulo.asignatura or "Matemática"),
                "cedula_inicial": cedula_inicial,
                "instrucciones_limpias": instrucciones_limpias,
                "enlace_externo": enlace_ext,
                "estudiantes_nomina_json": nomina_json_str,
                "modulo_curso_id": modulo.curso_id or 0,
                "modulo_curso_nombre": modulo.curso.nombre if modulo.curso else "",
                "modulo_nivel_bgu": _nivel_bgu(modulo.curso.nombre) if modulo.curso else "",
                "ir_evaluacion": ir_evaluacion,
            },
        )

    estudiante_inicial = None
    if cedula_inicial:
        estudiante_inicial = EstudiantePerfil.objects.filter(cedula=cedula_inicial, retirado=False).first()

    return render(
        request,
        "cursos/modulo_interactivo.html",
        {
            "modulo": modulo,
            "contenido": contenido,
            "contenido_json_str": json.dumps(contenido, ensure_ascii=False),
            "cedula_inicial": cedula_inicial,
            "estudiante_inicial": estudiante_inicial,
            "estudiantes_nomina_json": nomina_json_str,
            "modulo_curso_id": modulo.curso_id or 0,
            "modulo_curso_nombre": modulo.curso.nombre if modulo.curso else "",
            "modulo_nivel_bgu": _nivel_bgu(modulo.curso.nombre) if modulo.curso else "",
            "ir_evaluacion": ir_evaluacion,
        },
    )


@_envolver_sanitizador_ia
def _buscar_est_cedula_flex(qs, cedula_raw):
    ced = re.sub(r"[^A-Za-z0-9]", "", str(cedula_raw or "")).upper()
    if not ced:
        return None
    est = qs.filter(cedula__iexact=ced).first()
    if est:
        return est
    dig = re.sub(r"\D", "", ced)
    if not dig:
        return None
    cands = {dig}
    if len(dig) == 9:
        cands.add("0" + dig)
    for d in list(cands):
        est = qs.filter(cedula__iexact=d).first()
        if est:
            return est
    for obj in qs.filter(cedula__endswith=dig[-8:]):
        db_alnum = re.sub(r"[^A-Za-z0-9]", "", str(getattr(obj, "cedula", "") or "")).upper()
        db_dig = re.sub(r"\D", "", db_alnum)
        if db_alnum == ced or db_dig in cands:
            return obj
    return None


def api_buscar_estudiante(request):
    cedula = request.GET.get("cedula", "").strip()
    modulo_id = request.GET.get("modulo_id", "").strip()
    evaluacion_id = request.GET.get("evaluacion_id", "").strip()

    est = _buscar_est_cedula_flex(EstudiantePerfil.objects.filter(retirado=False).select_related("curso"), cedula)  #.select_related("curso", "user").first()
    if not est:
        return JsonResponse({"encontrado": False})

    ya_evaluado = False
    nota_obtenida = ""
    if cedula != "0912457215":
        res_prev = None
        if evaluacion_id.isdigit():
            res_prev = ResultadoEvaluacion.objects.filter(estudiante=est, evaluacion_id=int(evaluacion_id)).first()
        elif modulo_id.isdigit():
            mod = ModuloInteractivo.objects.filter(id=int(modulo_id)).first()
            if mod and mod.evaluacion_vinculada_id:
                res_prev = ResultadoEvaluacion.objects.filter(estudiante=est, evaluacion_id=mod.evaluacion_vinculada_id).first()
            if not res_prev and mod and len((mod.titulo or "").strip()) >= 5:
                res_prev = ResultadoEvaluacion.objects.filter(estudiante=est, evaluacion__titulo__icontains=mod.titulo.strip()).first()
        if res_prev:
            ya_evaluado = True
            nota_obtenida = f"{float(res_prev.nota_obtenida):.2f}"

    esp, par = _detectar_especialidad_paralelo(est.curso.nombre if est.curso else "")
    return JsonResponse(
        {
            "encontrado": True,
            "cedula": (est.cedula or "").strip(),
            "ya_evaluado": ya_evaluado,
            "nota_obtenida": nota_obtenida,
            "nombre": next(
                (f"{(est.cedula or '').strip()} - {n}" for n in (
                    (getattr(est, "apellidos_nombres", None) or "").strip(),
                    (est.user.get_full_name() or "").strip() if getattr(est, "user", None) else "",
                    (getattr(est, "nombre_completo", None) or "").strip(),
                ) if n and n != (est.cedula or "").strip()),
                (est.cedula or "").strip(),
            ),
            "curso": est.curso.nombre if est.curso else "",
            "especialidad": esp,
            "paralelo": par,
        }
    )


from django.http import HttpResponse as _HttpResponseCors
from django.views.decorators.csrf import csrf_exempt as _csrf_exempt_cors

def _permitir_cors_github(view_func):
    @_csrf_exempt_cors
    def _wrapped(request, *args, **kwargs):
        if request.method == "OPTIONS":
            resp = _HttpResponseCors("", status=200)
        else:
            resp = view_func(request, *args, **kwargs)
        resp["Access-Control-Allow-Origin"] = "*"
        resp["Access-Control-Allow-Methods"] = "POST, OPTIONS"
        resp["Access-Control-Allow-Headers"] = "Content-Type, X-CSRFToken"
        return resp
    return _wrapped

@_permitir_cors_github
@_envolver_sanitizador_ia
@require_POST
def api_guardar_evaluacion_modulo(request, modulo_id):
    modulo = get_object_or_404(ModuloInteractivo, id=modulo_id)
    try:
        body = _json_loads_sanitizado_ia(request.body.decode("utf-8"))
        cedula = str(body.get("cedula", "")).strip()
        def _to_float(val, default=None):
            if val is None or str(val).strip() == "":
                return default
            try:
                return float(str(val).strip().replace(",", "."))
            except Exception:
                return default

        raw_nota = None
        for k_nota in ("nota", "nota_10", "calificacion", "puntaje", "score"):
            if k_nota in body and _to_float(body.get(k_nota)) is not None:
                raw_nota = _to_float(body.get(k_nota))
                break

        raw_aciertos = _to_float(body.get("aciertos"))
        raw_total = _to_float(body.get("total"))

        if raw_aciertos is not None and raw_total and raw_total > 0:
            aciertos = int(round(raw_aciertos))
            total = int(round(raw_total)) or 20
            nota_base_10 = round(min(10.0, max(0.0, (raw_aciertos / raw_total) * 10.0)), 2)
        elif raw_nota is not None:
            escala = raw_total if (raw_total and raw_total > 0) else (20.0 if raw_nota > 10.0 else 10.0)
            nota_base_10 = round(min(10.0, max(0.0, (raw_nota / escala) * 10.0)), 2)
            aciertos = int(round((nota_base_10 / 10.0) * 20))
            total = 20
        else:
            aciertos = int(round(raw_aciertos or 0))
            total = int(round(raw_total or 20)) or 20
            nota_base_10 = round(min(10.0, max(0.0, (aciertos / total) * 10.0)), 2)
        fecha_lim = getattr(modulo, 'fecha_limite', None) or (getattr(modulo.evaluacion_vinculada, 'fecha_limite', None) if modulo.evaluacion_vinculada else None)
        esta_atrasado = bool(fecha_lim and timezone.now() > fecha_lim)
        nota_10 = round(nota_base_10 * 0.70, 2) if esta_atrasado else nota_base_10
        xp_ganados = int(aciertos * 15 + (50 if nota_10 >= 7.0 else 15))

        est = _buscar_est_cedula_flex(EstudiantePerfil.objects.filter(retirado=False), cedula) if cedula else None
        if not est:
            nom_raw = str(body.get("nombre") or body.get("estudiante") or "").strip()
            if nom_raw:
                qs_nom = EstudiantePerfil.objects.filter(retirado=False)
                if getattr(modulo, "curso_id", None):
                    qs_nom = qs_nom.filter(curso_id=modulo.curso_id)
                est = qs_nom.filter(apellidos_nombres__icontains=nom_raw).first()
                if not est:
                    est = EstudiantePerfil.objects.filter(apellidos_nombres__icontains=nom_raw, retirado=False).first()
        estudiante = est
        if not est:
            return JsonResponse(
                {"ok": False, "mensaje": "Cédula no encontrada en la nómina del colegio."}, status=400
            )

        if not getattr(modulo, "evaluacion_vinculada", None):
            try:
                EvalModel = modulo._meta.get_field("evaluacion_vinculada").related_model
                ev_fields = {f.name for f in EvalModel._meta.fields}
                ev_kwargs = {}
                if "titulo" in ev_fields:
                    _tit_mod = (modulo.titulo or "").strip()
                    _pref_ev = "[Evaluacion IA]"
                    ev_kwargs["titulo"] = f"{_pref_ev} {_tit_mod}"[:180]
                    if "trimestre" in ev_fields and getattr(modulo, "trimestre", None):
                        ev_kwargs["trimestre"] = modulo.trimestre
                if "curso" in ev_fields:
                    ev_kwargs["curso"] = getattr(modulo, "curso", None) or getattr(est, "curso", None)
                if "asignatura" in ev_fields and getattr(modulo, "asignatura", None):
                    ev_kwargs["asignatura"] = modulo.asignatura
                if "parcial" in ev_fields:
                    ev_kwargs["parcial"] = getattr(modulo, "parcial", 1) or 1
                if "quimestre" in ev_fields:
                    ev_kwargs["quimestre"] = getattr(modulo, "quimestre", 1) or 1
                if "activa" in ev_fields:
                    ev_kwargs["activa"] = True
                if "publicada" in ev_fields:
                    ev_kwargs["publicada"] = True
                nueva_ev = EvalModel.objects.create(**ev_kwargs)
                modulo.evaluacion_vinculada = nueva_ev
                modulo.save(update_fields=["evaluacion_vinculada"])
            except Exception:
                pass

        if modulo.evaluacion_vinculada:
            if modulo.curso_id and estudiante.curso_id and _nivel_bgu(estudiante.curso.nombre) != _nivel_bgu(modulo.curso.nombre):
                return JsonResponse({"ok": False, "mensaje": "Este modulo no corresponde a tu curso."}, status=403)

            ya_existe = ResultadoEvaluacion.objects.filter(
                estudiante=est, evaluacion=modulo.evaluacion_vinculada
            ).first()
            if not ya_existe and len((modulo.titulo or "").strip()) >= 5:
                ya_existe = ResultadoEvaluacion.objects.filter(
                    estudiante=est, evaluacion__titulo__icontains=modulo.titulo.strip()
                ).first()

            if ya_existe and cedula != "0912457215":
                return JsonResponse(
                    {
                        "ok": False,
                        "ya_registrada": True,
                        "nota_20": aciertos,
                        "nota_10": float(ya_existe.nota_obtenida),
                        "mensaje": f"🔒 BLOQUEADO: Ya rendiste esta evaluación anteriormente y tu calificación oficial registrada es {ya_existe.nota_obtenida}/10.",
                    },
                    status=403,
                )

            ResultadoEvaluacion.objects.create(
                estudiante=est,
                evaluacion=modulo.evaluacion_vinculada,
                nota_obtenida=nota_10,
                nota_original=nota_base_10,
                entregado_atrasado=esta_atrasado,
                xp_ganados=xp_ganados,
            )
            if hasattr(est, 'xp_total'):
                est.xp_total = (est.xp_total or 0) + xp_ganados
                est.racha_modulos = (est.racha_modulos or 0) + 1
                est.save(update_fields=['xp_total', 'racha_modulos'])

        return JsonResponse(
            {
                "ok": True,
                "ya_registrada": False,
                "nota_20": aciertos,
                "nota_10": nota_10,
                "entregado_atrasado": esta_atrasado,
                "xp_ganados": xp_ganados,
                "mensaje": f"✅ ¡Evaluación registrada! {aciertos}/{total} aciertos -> Nota final: {nota_10}/10" + (" (Calificado sobre 7.00 por entrega fuera de fecha)." if esta_atrasado else f" (+{xp_ganados} XP Búho)."),
            }
        )
    except Exception as e:
        return JsonResponse({"ok": False, "mensaje": str(e)}, status=400)


@_envolver_sanitizador_ia
@staff_member_required
def centro_esquelas(request):
    cursos = list(CursoBGU.objects.all().order_by("nombre"))
    curso_id = request.GET.get("curso_id", "")

    if request.method == "POST":
        _normalizar_curso_bgu_post(request)
        accion = request.POST.get("accion")
        est_id = request.POST.get("estudiante_id")
        est = get_object_or_404(EstudiantePerfil, id=est_id)
        if accion == "guardar_telefono":
            est.telefono_representante = request.POST.get("telefono_representante", "").strip()
            est.save()
        elif accion == "registrar_esquela":
            detalle = request.POST.get("detalle_incumplimiento", "").strip()
            plazo = request.POST.get("plazo_entrega", "48 horas hábiles").strip()
            if _esquela_permitida_por_reglas(estudiante=est, modulo=locals().get('mod') or locals().get('modulo') or locals().get('evaluacion')):
                EsquelaIncumplimiento.objects.create(
                    estudiante=est,
                    detalle_incumplimiento=detalle,
                    plazo_entrega=plazo,
                    enviada_whatsapp=True,
                )
        return redirect(f"{request.path}?curso_id={curso_id}")

    estudiantes_qs = EstudiantePerfil.objects.select_related("curso", "user").filter(
        retirado=False
    ).exclude(cedula='0912457215').exclude(apellidos_nombres__icontains='PRUEBA DOCENTE').order_by(
        "curso__nombre", "apellidos_nombres", "user__last_name"
    )
    if curso_id:
        estudiantes_qs = estudiantes_qs.filter(curso_id=curso_id)

    estudiantes = list(estudiantes_qs)
    est_ids = [e.id for e in estudiantes]

    tareas_por_curso = defaultdict(list)
    for t in Tarea.objects.all():
        tareas_por_curso[t.curso_id].append(t)

    evals_por_curso = defaultdict(list)
    for ev in Evaluacion.objects.all():
        evals_por_curso[ev.curso_id].append(ev)

    entregas_map = {}
    for ent in EntregaTarea.objects.filter(estudiante_id__in=est_ids).order_by("nota_calculada"):
        entregas_map[(ent.estudiante_id, ent.tarea_id)] = ent

    resultados_map = {}
    for res in ResultadoEvaluacion.objects.filter(estudiante_id__in=est_ids).order_by(
        "nota_obtenida"
    ):
        resultados_map[(res.estudiante_id, res.evaluacion_id)] = res

    fugas_por_est = defaultdict(list)
    if est_ids:
        for _fg_obj in (
            RegistroAsistencia.objects.filter(estudiante_id__in=est_ids, estado="FG")
            .only("estudiante_id", "fecha")
            .order_by("fecha")
        ):
            fugas_por_est[_fg_obj.estudiante_id].append(_fg_obj)

    reporte = []
    for est in estudiantes:
        pendientes = []
        for t in tareas_por_curso.get(est.curso_id, []):
            ent = entregas_map.get((est.id, t.id))
            if not ent or ent.nota_calculada < 7:
                estado_txt = f"Nota baja ({ent.nota_calculada}/10)" if ent else "Sin entregar"
                pendientes.append(f"[{t.get_tipo_tarea_display()}] {t.titulo} ({estado_txt})")

        fugas_est = fugas_por_est.get(est.id, ())
        for fg in fugas_est:
            pendientes.append(f"[Fuga de Clase] Registró fuga en hora clase el {fg.fecha.strftime('%d/%m/%Y')}")

        for ev in evals_por_curso.get(est.curso_id, []):
            res = resultados_map.get((est.id, ev.id))
            if not res or res.nota_obtenida < 7:
                estado_txt = f"Nota baja ({res.nota_obtenida}/10)" if res else "No rendida"
                pendientes.append(f"[Lección/Evaluación] {ev.titulo} ({estado_txt})")

        faltas = len(pendientes)
        if faltas >= 3:
            semaforo = "rojo"
        elif faltas >= 1:
            semaforo = "amarillo"
        else:
            semaforo = "verde"

        detalle_texto = (
            "\n".join(f"• {p}" for p in pendientes) if pendientes else "Sin novedades académicas."
        )
        mensaje_wa = (
            f'UNIDAD EDUCATIVA TÉCNICA "DR. ENRIQUE NOBOA" - LA TRONCAL\n'
            f"ESQUELA DE NOTIFICACIÓN ACADÉMICA\n\n"
            f"Estimado/a Representante Legal de *{est.nombre_completo}* "
            f"(Curso: {est.curso.nombre}):\n"
            f"Le informamos que su representado/a registra las siguientes actividades académicas pendientes o por mejorar:\n\n"
            f"{detalle_texto}\n\n"
            f"Solicitamos su apoyo y seguimiento para regularizar estas actividades en un plazo máximo de 48 horas hábiles. "
            f"Atentamente, MSc. Edwin Lliguipuma - Docente de Matemática."
        )
        wa_num = _formatear_whatsapp_ec(est.telefono_representante)
        if wa_num:
            whatsapp_url = f"https://wa.me/{wa_num}?text={quote(mensaje_wa)}"
        else:
            whatsapp_url = f"https://api.whatsapp.com/send?text={quote(mensaje_wa)}"

        reporte.append(
            {
                "estudiante": est,
                "pendientes": pendientes,
                "detalle_texto": detalle_texto,
                "faltas": faltas,
                "semaforo": semaforo,
                "whatsapp_url": whatsapp_url,
            }
        )

    return render(
        request,
        "cursos/centro_esquelas.html",
        {
            "cursos": cursos,
            "curso_id_actual": curso_id,
            "reporte": reporte,
        },
    )


@_envolver_sanitizador_ia
@staff_member_required
def imprimir_esquela(request, estudiante_id):
    est = get_object_or_404(EstudiantePerfil, id=estudiante_id)
    tareas_curso = Tarea.objects.filter(curso=est.curso)
    evals_curso = Evaluacion.objects.filter(curso=est.curso)

    entregas_ok = set(
        EntregaTarea.objects.filter(estudiante=est, nota_calculada__gte=7).values_list(
            "tarea_id", flat=True
        )
    )
    evals_ok = set(
        ResultadoEvaluacion.objects.filter(estudiante=est, nota_obtenida__gte=7).values_list(
            "evaluacion_id", flat=True
        )
    )

    items_pendientes = []
    for t in tareas_curso:
        if t.id not in entregas_ok:
            ent = EntregaTarea.objects.filter(estudiante=est, tarea=t).first()
            items_pendientes.append(
                {
                    "tipo": t.get_tipo_tarea_display(),
                    "actividad": t.titulo,
                    "estado": f"Calificación insuficiente ({ent.nota_calculada}/10)"
                    if ent
                    else "No presentado / Sin entrega",
                }
            )
    for ev in evals_curso:
        if ev.id not in evals_ok:
            res = ResultadoEvaluacion.objects.filter(estudiante=est, evaluacion=ev).first()
            items_pendientes.append(
                {
                    "tipo": "Evaluación / Lección",
                    "actividad": ev.titulo,
                    "estado": f"Calificación insuficiente ({res.nota_obtenida}/10)"
                    if res
                    else "Evaluación no rendida",
                }
            )

    esp, par = _detectar_especialidad_paralelo(est.curso.nombre if est.curso else "")
    if _esquela_permitida_por_reglas(estudiante=est, modulo=locals().get('mod') or locals().get('modulo') or locals().get('evaluacion')):
        EsquelaIncumplimiento.objects.create(
            estudiante=est,
            detalle_incumplimiento="; ".join(
                f"{i['tipo']}: {i['actividad']}" for i in items_pendientes
            )
            or "Revisión general",
        )

    return render(
        request,
        "cursos/esquela_oficial.html",
        {
            "estudiante": est,
            "especialidad": esp,
            "paralelo": par,
            "items_pendientes": items_pendientes,
            "fecha_hoy": timezone.now(),
        },
    )

# === INICIO LIMPIADOR LABORATORIO PC COMPARTIDA ===
def _instalar_limpiador_laboratorio_modulo():
    import functools
    import json as _json_lab

    orig_ver = globals().get("ver_modulo_interactivo")
    if not orig_ver or getattr(orig_ver, "_lab_pc_wrapped", False):
        return

    @functools.wraps(orig_ver)
    def _wrapped_ver(request, modulo_id, *args, **kwargs):
        resp = orig_ver(request, modulo_id, *args, **kwargs)
        try:
            ctype = (resp.get("Content-Type") or "").lower()
            if getattr(resp, "status_code", 200) == 200 and "text/html" in ctype and hasattr(resp, "content"):
                html = resp.content.decode("utf-8", errors="ignore")
                if "lab-shared-device-cleaner" not in html:
                    ced_ini = (request.GET.get("cedula") or "").strip()
                    ced_js = _json_lab.dumps(ced_ini)
                    script = (
                        '<script id="lab-shared-device-cleaner">'
                        '(function(){'
                        'var cedUrl=' + ced_js + '.trim();'
                        'function esClave(k){return /mod|eval|intento|registr|complet|buho|quiz|nota|calif|exam|test|estudiante|ced/i.test(String(k||""));}'
                        'function limpiar(st){if(!st)return;try{var ks=[];for(var i=0;i<st.length;i++)ks.push(st.key(i));'
                        'ks.forEach(function(k){if(!esClave(k))return;var v="";try{v=String(st.getItem(k)||"");}catch(e){}'
                        'if(!cedUrl||cedUrl==="0912457215"||v.indexOf(cedUrl)===-1){try{st.removeItem(k);}catch(e){}}});}catch(e){}}'
                        'if(cedUrl){limpiar(window.localStorage);limpiar(window.sessionStorage);}'
                        'window.addEventListener("DOMContentLoaded",function(){'
                        'var t=document.body?document.body.innerText:"";'
                        'if(t.indexOf("ya registrada en este dispositivo")!==-1){'
                        'var box=null;document.querySelectorAll("div,section,p").forEach(function(el){'
                        'if(!box&&el.textContent&&el.textContent.indexOf("ya registrada en este dispositivo")!==-1&&el.querySelector("button,a")){box=el;}});'
                        'if(box&&!document.getElementById("btn-reset-lab-pc")){'
                        'var b=document.createElement("button");b.id="btn-reset-lab-pc";b.type="button";'
                        'b.textContent="\ud83d\udd04 \u00bfEres otro estudiante en esta PC? Limpiar sesi\u00f3n anterior";'
                        'b.style.cssText="display:inline-block;margin-top:10px;margin-left:8px;padding:10px 16px;border-radius:8px;border:none;background:#1d4ed8;color:#fff;font-weight:700;font-size:13.5px;cursor:pointer;";'
                        'b.onclick=function(){cedUrl="";limpiar(window.localStorage);limpiar(window.sessionStorage);window.location.reload();};'
                        'box.appendChild(b);}}});'
                        '})();</script>'
                    )
                    if "<head>" in html:
                        html = html.replace("<head>", "<head>\n" + script, 1)
                    elif "<body" in html:
                        html = html.replace("<body", script + "\n<body", 1)
                    resp.content = html.encode("utf-8")
                    if "Content-Length" in resp:
                        resp["Content-Length"] = str(len(resp.content))
        except Exception:
            pass
        return resp

    _wrapped_ver._lab_pc_wrapped = True
    globals()["ver_modulo_interactivo"] = _wrapped_ver

_instalar_limpiador_laboratorio_modulo()
# === FIN LIMPIADOR LABORATORIO PC COMPARTIDA ===


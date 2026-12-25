import io
import base64
from PIL import Image
from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone


class MuestraSelloFirma(models.Model):
    nombre = models.CharField(
        max_length=150,
        default="Sello y Firma Oficial del Docente",
        verbose_name="Nombre Identificador",
    )
    imagen_sello = models.ImageField(
        upload_to="sellos/",
        blank=True,
        null=True,
        verbose_name="Foto del Sello Oficial",
    )
    imagen_firma = models.ImageField(
        upload_to="firmas/",
        blank=True,
        null=True,
        verbose_name="Foto de la Firma a Mano (y ejemplo de marca 'A' si deseas)",
    )
    sello_base64 = models.TextField(blank=True, null=True)
    sello_mime = models.CharField(max_length=50, blank=True, null=True)
    firma_base64 = models.TextField(blank=True, null=True)
    firma_mime = models.CharField(max_length=50, blank=True, null=True)
    descripcion = models.TextField(
        blank=True,
        null=True,
        verbose_name="Descripción del Sello, Firma y Marca 'A'",
        help_text="Ej: Sello azul de la U.E. Dr. Enrique Noboa - Matemática y rúbrica con esfero azul. Cuando es atrasado escribo una letra 'A' junto al sello.",
    )
    activo = models.BooleanField(default=True, verbose_name="Activo para Calificación IA")
    fecha_actualizacion = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Muestra de Sello y Firma"
        verbose_name_plural = "Muestras de Sello y Firma"

    def __str__(self):
        return self.nombre

    @staticmethod
    def _convertir_a_base64(campo_imagen):
        img = Image.open(campo_imagen)
        if img.mode in ("RGBA", "P"):
            img = img.convert("RGB")
        if max(img.size) > 1024:
            img.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
        buffer = io.BytesIO()
        img.save(buffer, format="JPEG", quality=85)
        return base64.b64encode(buffer.getvalue()).decode("utf-8")

    def save(self, *args, **kwargs):
        if self.imagen_sello:
            try:
                self.sello_base64 = self._convertir_a_base64(self.imagen_sello)
                self.sello_mime = "image/jpeg"
            except Exception:
                pass
        if self.imagen_firma:
            try:
                self.firma_base64 = self._convertir_a_base64(self.imagen_firma)
                self.firma_mime = "image/jpeg"
            except Exception:
                pass
        super().save(*args, **kwargs)


TRIMESTRE_CHOICES = [
    ("I", "I Trimestre"),
    ("II", "II Trimestre"),
    ("III", "III Trimestre"),
]


def trimestre_actual_default():
    try:
        cfg = ConfiguracionAcademica.objects.first()
        if cfg and cfg.trimestre_activo in ("I", "II", "III"):
            return cfg.trimestre_activo
    except Exception:
        pass
    return "III"


class ConfiguracionAcademica(models.Model):
    anio_lectivo = models.CharField(
        max_length=30, default="2026-2027", verbose_name="A\u00f1o Lectivo Vigente"
    )
    trimestre_activo = models.CharField(
        max_length=5,
        choices=TRIMESTRE_CHOICES,
        default="III",
        verbose_name="Trimestre Activo para Nuevos Registros",
    )
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Configuraci\u00f3n Acad\u00e9mica (A\u00f1o / Trimestre)"
        verbose_name_plural = "Configuraci\u00f3n Acad\u00e9mica (A\u00f1o / Trimestre)"

    def __str__(self):
        return f"A\u00f1o {self.anio_lectivo} - {self.get_trimestre_activo_display()}"

    @classmethod
    def obtener(cls):
        obj = cls.objects.first()
        if obj is None:
            obj = cls.objects.create(anio_lectivo="2026-2027", trimestre_activo="III")
        return obj


class CursoBGU(models.Model):
    nombre = models.CharField(max_length=100, verbose_name="Nombre del Curso")

    class Meta:
        verbose_name = "Curso BGU"
        verbose_name_plural = "Cursos BGU"

    def __str__(self):
        return self.nombre


class EstudiantePerfil(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, null=True, blank=True)
    apellidos_nombres = models.CharField(
        max_length=200, blank=True, null=True, verbose_name="Apellidos y Nombres"
    )
    cedula = models.CharField(max_length=20, unique=True, verbose_name="Número de Cédula")
    curso = models.ForeignKey(CursoBGU, on_delete=models.CASCADE, verbose_name="Curso BGU")
    telefono_representante = models.CharField(
        max_length=20, blank=True, null=True, verbose_name="Celular del Representante"
    )
    correo_representante = models.EmailField(
        blank=True, null=True, verbose_name="Correo del Representante"
    )
    retirado = models.BooleanField(
        default=False, verbose_name="Retirado (Estático)"
    )

    class Meta:
        verbose_name = "Estudiante"
        verbose_name_plural = "Estudiantes"

    @property
    def nombre_completo(self):
        if self.apellidos_nombres and self.apellidos_nombres.strip():
            return self.apellidos_nombres.strip()
        if self.user:
            completo = f"{self.user.last_name} {self.user.first_name}".strip()
            if completo:
                return completo
            return self.user.username
        return f"Estudiante {self.cedula}"

    def __str__(self):
        estado = " [RETIRADO]" if self.retirado else ""
        return f"{self.nombre_completo} ({self.cedula}){estado}"

    xp_total = models.PositiveIntegerField(default=0, verbose_name="Puntos XP acumulados")
    racha_modulos = models.PositiveIntegerField(default=0, verbose_name="Racha de modulos")


class Tarea(models.Model):
    trimestre = models.CharField(
        max_length=5,
        choices=TRIMESTRE_CHOICES,
        default=trimestre_actual_default,
        db_index=True,
        verbose_name="Trimestre",
    )
    TIPO_CHOICES = [
        ("MATERIA", "Materia"),
        ("DEBER", "Deber"),
        ("TALLER", "Taller"),
    ]

    titulo = models.CharField(max_length=200, verbose_name="Título de la Tarea / Cuaderno")
    descripcion = models.TextField(blank=True, null=True, verbose_name="Instrucciones")
    curso = models.ForeignKey(CursoBGU, on_delete=models.CASCADE, verbose_name="Curso BGU")
    fecha_limite = models.DateTimeField(default=timezone.now, verbose_name="Fecha Límite")
    tipo_tarea = models.CharField(
        max_length=10, choices=TIPO_CHOICES, default="DEBER", verbose_name="Tipo"
    )
    total_sellos_esperados = models.PositiveIntegerField(
        default=10, verbose_name="Total de Sellos/Firmas Esperados"
    )
    enviado = models.BooleanField(default=False, verbose_name="Enviado (Visible al estudiante)")
    estudiante_muestra = models.ForeignKey(
        "EstudiantePerfil",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tareas_como_muestra",
        verbose_name="Estudiante Muestra (Cuaderno Modelo para Materia)",
    )
    archivo_muestra = models.FileField(
        upload_to="muestras_materia/",
        null=True,
        blank=True,
        verbose_name="Archivo Muestra Alternativo (PDF/Foto si el estudiante aún no sube)",
    )

    class Meta:
        verbose_name = "Tarea / Cuaderno"
        verbose_name_plural = "Tareas y Cuadernos"

    def __str__(self):
        return f"[{self.get_tipo_tarea_display()}] {self.titulo}"
    def save(self, *args, **kwargs):
        old_esperados = None
        if self.pk:
            old_esperados = Tarea.objects.filter(pk=self.pk).values_list('total_sellos_esperados', flat=True).first()
        super().save(*args, **kwargs)
        tipo = (self.tipo_tarea or '').lower().strip()
        new_esperados = max(1, int(self.total_sellos_esperados or 10))
        if tipo in ('deber', 'taller') and old_esperados is not None and int(old_esperados or 10) != new_esperados:
            import re as _re_mod
            entregas = list(EntregaTarea.objects.filter(tarea=self))
            if entregas:
                for ent in entregas:
                    obs = str(ent.observacion_ia or '')
                    items = {}
                    for m in _re_mod.finditer(r'#(\d+)\s*\(([\d.]+)([^)]*)\)', obs):
                        n = int(m.group(1))
                        f = float(m.group(2))
                        if n > 0 and f > 0:
                            items[n] = f
                    if items:
                        puntaje = round(sum(items.values()), 2)
                    else:
                        m_ps = _re_mod.search(r'Puntaje sellos:\s*([\d.]+)\s*/\s*\d+\s*esperados', obs)
                        if m_ps:
                            puntaje = round(float(m_ps.group(1)), 2)
                        else:
                            comp = (ent.sellos_deberes if tipo == 'deber' else ent.sellos_talleres) or 0
                            atr = ent.sellos_atrasados or 0
                            puntaje = round(comp * 1.0 + atr * 0.8, 2)
                    car_factor = 0.95 if 'Carátula/Separador: No' in obs else 1.0
                    ent.nota_calculada = round(min(10.0, (puntaje / new_esperados) * 10.0) * car_factor, 2)
                    obs_new = _re_mod.sub(r'(Acumulado:\s*\d+/)\d+', rf'\g<1>{new_esperados}', obs)
                    obs_new = _re_mod.sub(r'(Entrega acumulativa\s*\(\d+/)\d+(\))', rf'\g<1>{new_esperados}\g<2>', obs_new)
                    obs_new = _re_mod.sub(r'(Puntaje sellos:\s*[\d.]+\s*/\s*)\d+(\s*esperados)', rf'\g<1>{new_esperados}\g<2>', obs_new)
                    ent.observacion_ia = obs_new
                EntregaTarea.objects.bulk_update(entregas, ['nota_calculada', 'observacion_ia'])


class EntregaTarea(models.Model):
    tarea = models.ForeignKey(Tarea, on_delete=models.CASCADE)
    estudiante = models.ForeignKey(EstudiantePerfil, on_delete=models.CASCADE)
    archivo = models.FileField(upload_to="entregas/", blank=True, null=True)
    archivos_adicionales = models.TextField(blank=True, default="", editable=False)
    nota_calculada = models.DecimalField(max_digits=4, decimal_places=2, default=0)
    estado_materia = models.CharField(max_length=100, blank=True, null=True)
    sellos_deberes = models.PositiveIntegerField(default=0)
    sellos_talleres = models.PositiveIntegerField(default=0)
    sellos_atrasados = models.PositiveIntegerField(default=0)
    observacion_ia = models.TextField(blank=True, null=True)
    fecha_envio = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Registro de Tarea"
        verbose_name_plural = "Registros de Tareas"

    def __str__(self):
        return f"{self.estudiante.nombre_completo} - {self.tarea.titulo}"


class Evaluacion(models.Model):
    trimestre = models.CharField(
        max_length=5,
        choices=TRIMESTRE_CHOICES,
        default=trimestre_actual_default,
        db_index=True,
        verbose_name="Trimestre",
    )
    titulo = models.CharField(max_length=200, verbose_name="Título del Módulo / Evaluación")
    descripcion = models.TextField(blank=True, null=True)
    enlace_externo = models.URLField(blank=True, null=True)
    curso = models.ForeignKey(CursoBGU, on_delete=models.CASCADE, verbose_name="Curso BGU")
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    enviado = models.BooleanField(default=False, verbose_name="Enviado (Visible al estudiante)")

    class Meta:
        verbose_name = "Módulo de Clase y Lección"
        verbose_name_plural = "Módulos de Clase y Lecciones"

    def __str__(self):
        return f"{self.titulo} - {self.curso.nombre}"

    fecha_limite = models.DateTimeField(null=True, blank=True, verbose_name="Fecha limite puntual (sobre 10)")
    solo_supletorio = models.BooleanField(
        default=False,
        verbose_name="Solo para estudiantes en Supletorio",
    )
    juego_json = models.TextField(blank=True, default="", verbose_name="Configuracion Buho y Juegos (JSON)")


class ResultadoEvaluacion(models.Model):
    evaluacion = models.ForeignKey(Evaluacion, on_delete=models.CASCADE)
    estudiante = models.ForeignKey(EstudiantePerfil, on_delete=models.CASCADE)
    nota_obtenida = models.DecimalField(max_digits=4, decimal_places=2)
    fecha_registro = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Calificación de Lección"
        verbose_name_plural = "Evaluaciones Online"

    def __str__(self):
        return f"{self.estudiante.nombre_completo}: {self.nota_obtenida}"

    entregado_atrasado = models.BooleanField(default=False, verbose_name="Entregado fuera de fecha (sobre 7)")
    justificado_sobre_10 = models.BooleanField(default=False, verbose_name="Justificado (recalcular sobre 10)")
    nota_original = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, verbose_name="Nota original (base 10)")
    xp_ganados = models.PositiveIntegerField(default=0, verbose_name="Puntos XP Buho")

    def save(self, *args, **kwargs):
        if getattr(self, 'justificado_sobre_10', False) and getattr(self, 'nota_original', None) is not None:
            self.nota_obtenida = self.nota_original
            self.entregado_atrasado = False
        super().save(*args, **kwargs)


class ModuloInteractivo(models.Model):
    trimestre = models.CharField(
        max_length=5,
        choices=TRIMESTRE_CHOICES,
        default=trimestre_actual_default,
        db_index=True,
        verbose_name="Trimestre",
    )
    ESPECIALIDADES = [
        ("Contabilidad", "Contabilidad"),
        ("Informática", "Informática"),
        ("Ventas", "Ventas"),
        ("Agropecuaria", "Agropecuaria"),
        ("Tronco Común / BGU", "Tronco Común / BGU"),
    ]
    PARALELOS = [
        ("A", "Paralelo A"),
        ("B", "Paralelo B"),
        ("C", "Paralelo C"),
    ]

    titulo = models.CharField(max_length=200, verbose_name="Tema del Módulo")
    asignatura = models.CharField(
        max_length=120, default="Matemática", verbose_name="Asignatura"
    )
    institucion = models.CharField(
        max_length=200,
        default='UNIDAD EDUCATIVA TÉCNICA "DR. ENRIQUE NOBOA" • LA TRONCAL',
        verbose_name="Encabezado Institucional",
    )
    curso = models.ForeignKey(CursoBGU, on_delete=models.CASCADE, verbose_name="Curso")
    especialidad = models.CharField(
        max_length=60,
        choices=ESPECIALIDADES,
        default="Informática",
        verbose_name="Figura Profesional",
    )
    paralelo = models.CharField(
        max_length=5, choices=PARALELOS, default="A", verbose_name="Paralelo"
    )
    destreza_indicadores = models.TextField(
        blank=True, null=True, verbose_name="Destreza e Indicadores de Evaluación"
    )
    tiempo_minutos = models.PositiveIntegerField(
        default=30, verbose_name="Tiempo de Evaluación (min)"
    )
    contenido_json = models.TextField(verbose_name="Contenido Estructurado (JSON IA)")
    evaluacion_vinculada = models.ForeignKey(
        Evaluacion,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="Evaluación Vinculada en Notas",
    )
    tarea_deber_vinculada = models.ForeignKey(
        Tarea,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="Tarea/Deber Vinculado",
    )
    habilitado = models.BooleanField(
        default=True,
        verbose_name="Habilitado (Semáforo Verde = Visible / Desmarcado = Bloqueado)",
    )
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Módulo Interactivo IA"
        verbose_name_plural = "Módulos Interactivos IA"
        ordering = ["-fecha_creacion"]

    def __str__(self):
        return f"{self.titulo} ({self.curso})"

    fecha_limite = models.DateTimeField(null=True, blank=True, verbose_name="Fecha limite puntual (sobre 10)")

    # === CAMPOS OPCIONALES NEE GRADO 2 Y GRADO 3 ===
    NIVEL_NEE_CHOICES = [
        ('REGULAR', 'Regular (Todo el curso)'),
        ('GRADO_2', 'NEE Grado 2 (Adaptacion Metodologica)'),
        ('GRADO_3', 'NEE Grado 3 (Adaptacion Significativa)'),
    ]
    nivel_nee = models.CharField(
        max_length=15,
        choices=NIVEL_NEE_CHOICES,
        default='REGULAR',
        verbose_name='Nivel de Adaptacion Curricular',
    )
    estudiante_nee = models.ForeignKey(
        'EstudiantePerfil',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='modulos_nee',
        verbose_name='Estudiante NEE Destinatario',
    )


class EsquelaIncumplimiento(models.Model):
    estudiante = models.ForeignKey(
        EstudiantePerfil, on_delete=models.CASCADE, verbose_name="Estudiante"
    )
    fecha_emision = models.DateTimeField(auto_now_add=True)
    motivo_principal = models.CharField(
        max_length=200,
        default="Incumplimiento de Deberes, Talleres y Evaluaciones",
        verbose_name="Motivo",
    )
    detalle_incumplimiento = models.TextField(verbose_name="Detalle de Actividades Pendientes")
    plazo_entrega = models.CharField(
        max_length=100, default="48 horas hábiles", verbose_name="Plazo de Regularización"
    )
    enviada_whatsapp = models.BooleanField(default=False, verbose_name="Notificada por WhatsApp")
    observacion_docente = models.TextField(
        blank=True, null=True, verbose_name="Observación Adicional"
    )

    class Meta:
        verbose_name = "Esquela de Incumplimiento"
        verbose_name_plural = "Esquelas de Incumplimiento"
        ordering = ["-fecha_emision"]

    def __str__(self):
        return f"Esquela - {self.estudiante.nombre_completo} ({self.fecha_emision.strftime('%d/%m/%Y')})"


class RegistroAsistencia(models.Model):
    trimestre = models.CharField(
        max_length=5,
        choices=TRIMESTRE_CHOICES,
        default=trimestre_actual_default,
        db_index=True,
        verbose_name="Trimestre",
    )
    ESTADOS = [
        ("P", "Presente"),
        ("F", "Falta"),
        ("A", "Atraso"),
        ("J", "Justificado"),
        ("FG", "Fuga"),
    ]
    estudiante = models.ForeignKey(
        EstudiantePerfil, on_delete=models.CASCADE, related_name="asistencias"
    )
    fecha = models.DateField(verbose_name="Fecha de Sesión")
    estado = models.CharField(max_length=2, choices=ESTADOS, default="P")
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("estudiante", "fecha")
        verbose_name = "Registro de Asistencia"
        verbose_name_plural = "Registros de Asistencia"

    def __str__(self):
        return f"{self.estudiante.nombre_completo} - {self.fecha}: {self.estado}"


class RegistroPizarra(models.Model):
    trimestre = models.CharField(
        max_length=5,
        choices=TRIMESTRE_CHOICES,
        default=trimestre_actual_default,
        db_index=True,
        verbose_name="Trimestre",
    )
    CALIFICACIONES_CUALI = [
        ("10", "10 - Sobresaliente"),
        ("9", "9 - Muy Buena"),
        ("8", "8 - Buena"),
        ("7", "7 - Alcanza"),
        ("6", "6 - Regular"),
        ("5", "5 - Insuficiente"),
        ("2", "2 - Mínima"),
        ("EP", "Excelente Participación"),
        ("BP", "Buena Participación"),
        ("DP", "Débil Participación"),
        ("NP", "No Pasó / No Participó"),
    ]
    estudiante = models.ForeignKey(
        EstudiantePerfil, on_delete=models.CASCADE, related_name="pizarras"
    )
    fecha = models.DateField(verbose_name="Fecha de Sesión")
    codigo_cuali = models.CharField(max_length=10, choices=CALIFICACIONES_CUALI)
    nota_cuanti = models.DecimalField(max_digits=4, decimal_places=2)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("estudiante", "fecha")
        verbose_name = "Lección / Pizarra"
        verbose_name_plural = "Lecciones / Pizarra"

    def __str__(self):
        return f"{self.estudiante.nombre_completo} - {self.fecha}: {self.codigo_cuali} ({self.nota_cuanti})"


from django.db.models.signals import post_save
from django.dispatch import receiver
import re as _re_t

@receiver(post_save, sender=Tarea)
def recalcular_entregas_al_cambiar_total(sender, instance, created, **kwargs):
    if created or str(getattr(instance, 'tipo_tarea', '') or '').strip().upper() not in ('DEBER', 'TALLER'): return
    esp = max(1, int(instance.total_sellos_esperados or 10))
    for e in EntregaTarea.objects.filter(tarea=instance):
        obs = e.observacion_ia or ''
        mt = _re_t.search(r'Puntaje sellos:\s*([0-9]+(?:\.[0-9]+)?)\s*/\s*\d+\s*esperados', obs)
        if mt:
            pts = float(mt.group(1))
            nobs = _re_t.sub(r'(Puntaje sellos:\s*[0-9]+(?:\.[0-9]+)?\s*/\s*)\d+(\s*esperados)', rf'\g<1>{esp}\g<2>', obs, count=1)
        else:
            pts = float((e.sellos_deberes + e.sellos_talleres) * 1.0 + e.sellos_atrasados * 0.8)
            nobs = obs
        factor_car = 0.95 if 'Carátula/Separador: No (-5%)' in nobs else 1.0
        nnota = round(min(10.0, (pts / esp) * 10.0) * factor_car, 2)
        if float(e.nota_calculada) != nnota or nobs != obs:
            EntregaTarea.objects.filter(pk=e.pk).update(nota_calculada=nnota, observacion_ia=nobs)


@receiver(post_save, sender=Tarea)
def recalcular_materia_al_cambiar_muestra(sender, instance, created, **kwargs):
    if created or getattr(instance, 'tipo_tarea', '') != 'MATERIA':
        return
    if not (getattr(instance, 'estudiante_muestra_id', None) or getattr(instance, 'archivo_muestra', None)):
        return
    try:
        from .views import reevaluar_entregas_tarea_ia
        reevaluar_entregas_tarea_ia(instance)
    except Exception:
        pass


@receiver(post_save, sender=EntregaTarea)
def recalcular_nota_al_guardar_sellos_admin(sender, instance, **kwargs):
    try:
        tipo = str(getattr(instance.tarea, 'tipo_tarea', '') or '').strip().upper()
        if tipo not in ('DEBER', 'TALLER'):
            return
        total_s = (instance.sellos_deberes or 0) + (instance.sellos_talleres or 0) + (instance.sellos_atrasados or 0)
        if total_s > 0 and float(instance.nota_calculada or 0) == 0.0:
            esp = max(1, int(getattr(instance.tarea, 'total_sellos_esperados', None) or 10))
            pts = float(((instance.sellos_deberes or 0) + (instance.sellos_talleres or 0)) * 1.0 + (instance.sellos_atrasados or 0) * 0.8)
            nnota = round(min(10.0, (pts / esp) * 10.0), 2)
            EntregaTarea.objects.filter(pk=instance.pk).update(nota_calculada=nnota)
    except Exception:
        pass


class PromedioTrimestralMatematica(models.Model):
    curso = models.ForeignKey(
        CursoBGU,
        on_delete=models.CASCADE,
        related_name="promedios_trimestrales",
        verbose_name="Curso BGU",
    )
    estudiante = models.ForeignKey(
        EstudiantePerfil,
        on_delete=models.CASCADE,
        related_name="promedios_matematica",
        null=True,
        blank=True,
        verbose_name="Estudiante Vinculado",
    )
    orden_excel = models.PositiveIntegerField(default=0, verbose_name="N? Lista")
    apellidos_nombres = models.CharField(max_length=200, verbose_name="Apellidos y Nombres")
    asignatura = models.CharField(max_length=100, default="MATEMATICA", verbose_name="Asignatura")
    anio_lectivo = models.CharField(max_length=30, default="2026-2027", verbose_name="A?o Lectivo")
    trimestre_1 = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True, verbose_name="I Trimestre")
    trimestre_2 = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True, verbose_name="II Trimestre")
    trimestre_3 = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True, verbose_name="III Trimestre")
    promedio_final = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True, verbose_name="Promedio Final (100%)")
    nota_cualitativa = models.CharField(max_length=20, blank=True, default="", verbose_name="Equivalencia Cualitativa")
    observacion = models.CharField(max_length=50, blank=True, default="", verbose_name="Estado / Observaci?n")
    supletorio = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True, verbose_name="Supletorio")
    promedio_anual = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True, verbose_name="Promedio Final Anual")
    observacion_anual = models.CharField(max_length=50, blank=True, default="", verbose_name="Observaci?n Anual")
    archivo_origen = models.CharField(max_length=255, blank=True, default="", verbose_name="Archivo Cargado")
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Promedio Trimestral Matem?tica"
        verbose_name_plural = "Promedios Trimestrales Matem?tica"
        ordering = ["orden_excel", "apellidos_nombres"]
        unique_together = ("curso", "apellidos_nombres")

    def __str__(self):
        return f"{self.apellidos_nombres} ({self.curso.nombre}) - T1:{self.trimestre_1 or '-'} T2:{self.trimestre_2 or '-'} T3:{self.trimestre_3 or '-'}"

PARCIAL_CHOICES = [
    ("P1", "Parcial 1"),
    ("P2", "Parcial 2"),
    ("P3", "Parcial 3"),
]

DEBER_LETRAS_CHOICES = [
    ("A", "A - Excelente (10)"),
    ("B", "B - Muy Buena (9)"),
    ("C", "C - Buena (8)"),
    ("D", "D - Alcanza (7)"),
    ("E", "E - Regular (5)"),
    ("NP", "NP - No Present\u00f3 (0)"),
]

TALLER_IND_CHOICES = [
    ("HA", "HA - Hizo en aula (10)"),
    ("AT", "AT - Afuera / atrasado (7)"),
    ("NA", "NA - No hizo en aula (2)"),
    ("NH", "NH - No hizo / no pres. (0)"),
]

ESCALA_DEBERES = {
    "A": 10.0,
    "B": 9.0,
    "C": 8.0,
    "D": 7.0,
    "E": 5.0,
    "NP": 0.0,
}

ESCALA_TALLER_IND = {
    "HA": 10.0,
    "AT": 7.0,
    "NA": 2.0,
    "NH": 0.0,
}


class RegistroDeberOffline(models.Model):
    trimestre = models.CharField(
        max_length=5,
        choices=TRIMESTRE_CHOICES,
        default=trimestre_actual_default,
        db_index=True,
        verbose_name="Trimestre",
    )
    parcial = models.CharField(
        max_length=4,
        choices=PARCIAL_CHOICES,
        default="P1",
        db_index=True,
        verbose_name="Parcial",
    )
    estudiante = models.ForeignKey(
        EstudiantePerfil,
        on_delete=models.CASCADE,
        related_name="deberes_offline",
        verbose_name="Estudiante",
    )
    fecha = models.DateField(default=timezone.localdate, verbose_name="Fecha")
    titulo = models.CharField(
        max_length=200, blank=True, default="", verbose_name="T\u00edtulo del Deber"
    )
    letra = models.CharField(
        max_length=4,
        choices=DEBER_LETRAS_CHOICES,
        default="A",
        verbose_name="Calificaci\u00f3n (Letra)",
    )
    nota = models.DecimalField(
        max_digits=4, decimal_places=2, default=0, verbose_name="Calificaci\u00f3n"
    )
    clave = models.CharField(
        max_length=64,
        blank=True,
        default="",
        db_index=True,
        verbose_name="Clave de Actividad",
    )
    observacion = models.TextField(
        blank=True, default="", verbose_name="Observaci\u00f3n"
    )
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Registro de Deber Offline"
        verbose_name_plural = "Registros de Deberes Offline"
        ordering = ["-fecha", "-id"]

    def save(self, *args, **kwargs):
        l_up = (self.letra or "").strip().upper()
        if l_up in ESCALA_DEBERES:
            self.letra = l_up
            from decimal import Decimal as _Dec
            self.nota = _Dec(f"{ESCALA_DEBERES[l_up]:.2f}")
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.estudiante.nombre_completo} - {self.titulo or self.fecha}: {self.letra} ({self.nota})"


class RegistroTallerIndividualOffline(models.Model):
    trimestre = models.CharField(
        max_length=5,
        choices=TRIMESTRE_CHOICES,
        default=trimestre_actual_default,
        db_index=True,
        verbose_name="Trimestre",
    )
    parcial = models.CharField(
        max_length=4,
        choices=PARCIAL_CHOICES,
        default="P1",
        db_index=True,
        verbose_name="Parcial",
    )
    estudiante = models.ForeignKey(
        EstudiantePerfil,
        on_delete=models.CASCADE,
        related_name="talleres_individuales_offline",
        verbose_name="Estudiante",
    )
    fecha = models.DateField(default=timezone.localdate, verbose_name="Fecha")
    titulo = models.CharField(
        max_length=200, blank=True, default="", verbose_name="T\u00edtulo del Taller"
    )
    estado = models.CharField(
        max_length=4,
        choices=TALLER_IND_CHOICES,
        default="HA",
        verbose_name="Cumplimiento",
    )
    nota = models.DecimalField(
        max_digits=4, decimal_places=2, default=0, verbose_name="Calificaci\u00f3n"
    )
    clave = models.CharField(
        max_length=64,
        blank=True,
        default="",
        db_index=True,
        verbose_name="Clave de Actividad",
    )
    observacion = models.TextField(
        blank=True, default="", verbose_name="Observaci\u00f3n"
    )
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Registro de Taller Individual Offline"
        verbose_name_plural = "Registros de Talleres Individuales Offline"
        ordering = ["-fecha", "-id"]

    def save(self, *args, **kwargs):
        st = (self.estado or "").strip().upper()
        if st in ESCALA_TALLER_IND:
            self.estado = st
            from decimal import Decimal as _Dec
            self.nota = _Dec(f"{ESCALA_TALLER_IND[st]:.2f}")
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.estudiante.nombre_completo} - {self.titulo or self.fecha}: {self.estado} ({self.nota})"


class RegistroTallerGrupalOffline(models.Model):
    trimestre = models.CharField(
        max_length=5,
        choices=TRIMESTRE_CHOICES,
        default=trimestre_actual_default,
        db_index=True,
        verbose_name="Trimestre",
    )
    parcial = models.CharField(
        max_length=4,
        choices=PARCIAL_CHOICES,
        default="P1",
        db_index=True,
        verbose_name="Parcial",
    )
    estudiante = models.ForeignKey(
        EstudiantePerfil,
        on_delete=models.CASCADE,
        related_name="talleres_grupales_offline",
        verbose_name="Estudiante",
    )
    grupo = models.CharField(
        max_length=100, blank=True, default="", verbose_name="Grupo / Equipo"
    )
    fecha = models.DateField(default=timezone.localdate, verbose_name="Fecha")
    titulo = models.CharField(
        max_length=200, blank=True, default="", verbose_name="T\u00edtulo del Taller"
    )
    nota_grupal = models.DecimalField(
        max_digits=4,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name="Nota base del grupo",
    )
    nota = models.DecimalField(
        max_digits=4, decimal_places=2, default=0, verbose_name="Calificaci\u00f3n"
    )
    editada_individual = models.BooleanField(
        default=False, verbose_name="Ajuste individual"
    )
    clave = models.CharField(
        max_length=64,
        blank=True,
        default="",
        db_index=True,
        verbose_name="Clave de Actividad",
    )
    observacion = models.TextField(
        blank=True, default="", verbose_name="Observaci\u00f3n"
    )
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Registro de Taller Grupal Offline"
        verbose_name_plural = "Registros de Talleres Grupales Offline"
        ordering = ["-fecha", "-id"]

    def __str__(self):
        return f"{self.estudiante.nombre_completo} - G{self.grupo} {self.titulo or self.fecha}: {self.nota}"

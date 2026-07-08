from django.db import models

class Empleado(models.Model):
    ESTADO_CHOICES = [('A', 'Activo'), ('B', 'Baja')]
    TURNO_CHOICES = [('M', 'Matutino'), ('V', 'Vespertino')]
    SEXO_CHOICES = [('M', 'Masculino'), ('F', 'Femenino')]
    
    # Datos Personales e Identificadores
    no_empleado = models.CharField(max_length=20, unique=True, verbose_name="No. Empleado", null=True, blank=True)
    nombre = models.CharField(max_length=150, verbose_name="Nombre Completo")  # Ajustado al Excel
    apellido = models.CharField(max_length=100, blank=True, null=True) # Se deja opcional por si el nombre viene completo en una celda
    curp = models.CharField(max_length=18, unique=True, null=True, blank=True)
    rfc = models.CharField(max_length=13, unique=True, verbose_name="RFC", null=True, blank=True)
    sexo = models.CharField(max_length=1, choices=SEXO_CHOICES, verbose_name="Sexo", null=True, blank=True)
    
    # Datos de Seguridad Social y Tiempos
    imss = models.CharField(max_length=20, verbose_name="¿Tiene IMSS? / No. IMSS", null=True, blank=True) # Del Excel "IMSS" (SI/NO)
    semana_entrada = models.CharField(max_length=30, verbose_name="Semana de Entrada", null=True, blank=True) # Cambiado a CharField porque viene como "SEM 05 2020 G1"
    semana_baja = models.CharField(max_length=30, verbose_name="Baja Semanal", null=True, blank=True)
    fecha_ingreso = models.DateField(null=True, blank=True)
    
    # Datos Operativos del Puesto
    puesto = models.CharField(max_length=150, default="EJECUTIVO TELEFONICO", verbose_name="Puesto")
    campana = models.CharField(max_length=100, default="PREPAGO", verbose_name="Campaña")
    turno = models.CharField(max_length=20, default='MATUTINO', verbose_name="Turno") # Strings directos como el Excel
    supervisor = models.CharField(max_length=150, default="Sin asignar")
    estatus_operativo = models.CharField(max_length=50, default="PRESENCIAL", verbose_name="Estatus") # Del Excel "ESTATUS" (PRESENCIAL)
    
    # Jornada Laboral y Salario
    dias_laborar = models.CharField(max_length=100, default="LUNES A SABADO", verbose_name="Días a Laborar")
    horas = models.CharField(max_length=50, default="6 HORAS", verbose_name="Horas") # Cambiado a CharField porque viene como "6 HORAS"
    hora_entrada = models.TimeField(default="08:00:00", verbose_name="Hora de Entrada")
    hora_salida = models.TimeField(default="16:00:00", verbose_name="Hora de Salida")
    salario = models.DecimalField(max_digits=10, decimal_places=2, default=350.00, verbose_name="Salario")
    estado = models.CharField(max_length=1, choices=ESTADO_CHOICES, default='A')
    no_nomina = models.CharField(max_length=20, unique=True, verbose_name="No. Nómina", null=True, blank=True)

    @property
    def nombre_completo(self):
        """
        Une el nombre y el apellido de forma inteligente.
        Si el apellido es None o está vacío, no agregará el texto 'None' ni espacios extras.
        """
        partes = [self.nombre, self.apellido]
        # Filtra elementos vacíos, nulos o con el string literal 'None' por seguridad
        partes_limpias = [str(p).strip() for p in partes if p and str(p).strip().lower() != 'none']
        return " ".join(partes_limpias)

    def __str__(self):
        return f"{self.nombre_completo} ({self.no_empleado})"


class Asistencia(models.Model):
    ESTADO_ASISTENCIA = [
        ('AS', 'Asistencia'),
        ('RE', 'Retardo'),
        ('FXH', 'Falta por Hora'),  # <-- Agregamos la opción de 3 letras
        ('FJ', 'Falta Justificada'),
        ('FI', 'Falta Injustificada')
    ]
    
    empleado = models.ForeignKey(Empleado, on_delete=models.CASCADE)
    fecha = models.DateField()
    hora_entrada = models.TimeField(null=True, blank=True)
    hora_salida = models.TimeField(null=True, blank=True)
    # Cambiamos max_length de 2 a 5 para que admita 'FXH' sin errores
    estado = models.CharField(max_length=5, choices=ESTADO_ASISTENCIA, default='AS') 
    horas_extra = models.DecimalField(max_digits=4, decimal_places=2, default=0.00)

    class Meta:
        unique_together = ('empleado', 'fecha')

    def __str__(self):
        return f"{self.empleado} - {self.fecha} ({self.get_estado_display()})"


class PeriodoNomina(models.Model):
    fecha_inicio = models.DateField()
    fecha_fin = models.DateField()
    archivo_checador = models.FileField(upload_to='chequeos/', null=True, blank=True)
    procesado = models.BooleanField(default=False)

    def __str__(self):
        return f"Periodo del {self.fecha_inicio} al {self.fecha_fin}"


class ReciboNomina(models.Model):
    empleado = models.ForeignKey(Empleado, on_delete=models.PROTECT)
    periodo = models.ForeignKey(PeriodoNomina, on_delete=models.CASCADE)
    dias_trabajados = models.IntegerField(default=15)
    total_percepciones = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)
    total_deducciones = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)
    neto_a_pagar = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)

    def __str__(self):
        return f"Recibo {self.empleado} - {self.periodo}"


class DetalleNomina(models.Model):
    TIPO_CONCEPTO = [('P', 'Percepción'), ('D', 'Deducción')]
    
    recibo = models.ForeignKey(ReciboNomina, on_delete=models.CASCADE, related_name='detalles')
    concepto = models.CharField(max_length=150)
    tipo = models.CharField(max_length=1, choices=TIPO_CONCEPTO)
    monto = models.DecimalField(max_digits=10, decimal_places=2)

class EstadoAsistencia(models.Model):
    codigo = models.CharField(max_length=10, unique=True, verbose_name="Código (Ej: AS, VAC)")
    nombre = models.CharField(max_length=50, verbose_name="Nombre Completo (Ej: ASISTENCIA)")

    class Meta:
        verbose_name = "Estado de Asistencia"
        verbose_name_plural = "Estados de Asistencia"

    def __str__(self):
        return f"{self.codigo} - {self.nombre}"
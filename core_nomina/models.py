from django.db import models

class Empleado(models.Model):
    ESTADO_CHOICES = [('A', 'Activo'), ('B', 'Baja')]
    
    TURNO_CHOICES = [
        ('M', 'Matutino'),
        ('V', 'Vespertino'),
    ]
    
    # CAMPOS ORIGINALES MODIFICADOS
    nombre = models.CharField(max_length=100)
    apellido = models.CharField(max_length=100)
    curp = models.CharField(max_length=18, unique=True)
    fecha_ingreso = models.DateField()
    
    # Puesto ahora es texto libre y eliminamos departamento
    puesto = models.CharField(max_length=150, default="Agente Telefónico", verbose_name="Puesto")
    salario = models.DecimalField(max_digits=10, decimal_places=2, default=350.00, verbose_name="Salario")
    estado = models.CharField(max_length=1, choices=ESTADO_CHOICES, default='A')
    
    # -------------- CAMPOS OPERATIVOS INTEGRADOS --------------
    no_empleado = models.CharField(max_length=20, unique=True, verbose_name="No. Empleado", null=True, blank=True)
    no_nomina = models.CharField(max_length=20, unique=True, verbose_name="No. Nómina", null=True, blank=True)
    campana = models.CharField(max_length=100, default="General", verbose_name="Campaña")
    turno = models.CharField(max_length=3, choices=TURNO_CHOICES, default='M')
    supervisor = models.CharField(max_length=150, default="Sin asignar")
    dias_laborar = models.CharField(max_length=100, default="Lunes a Viernes", verbose_name="Días a Laborar")
    horas = models.IntegerField(default=8, verbose_name="Horas Diarias")
    
    # CORRECCIÓN: Separación del horario en dos campos de tiempo independientes
    hora_entrada = models.TimeField(default="08:00:00", verbose_name="Hora de Entrada")
    hora_salida = models.TimeField(default="16:00:00", verbose_name="Hora de Salida")
    
    def __str__(self):
        return f"{self.no_empleado} - {self.nombre} {self.apellido}"


class Asistencia(models.Model):
    ESTADO_ASISTENCIA = [
        ('AS', 'Asistencia'),
        ('RE', 'Retardo'),
        ('FJ', 'Falta Justificada'),
        ('FI', 'Falta Injustificada')
    ]
    
    empleado = models.ForeignKey(Empleado, on_delete=models.CASCADE)
    fecha = models.DateField()
    hora_entrada = models.TimeField(null=True, blank=True)
    hora_salida = models.TimeField(null=True, blank=True)
    estado = models.CharField(max_length=2, choices=ESTADO_ASISTENCIA, default='AS')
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
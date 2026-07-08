from django.contrib import admin
from django.utils.html import format_html
from django.urls import reverse
# CORREGIDO: Se añadió EstadoAsistencia a las importaciones de modelos
from .models import Empleado, Asistencia, PeriodoNomina, ReciboNomina, DetalleNomina, EstadoAsistencia
from .services import procesar_asistencia_y_nomina

# Registros simples complementarios
admin.site.register(Asistencia)

# 🔄 REGISTRO DEL CATÁLOGO DINÁMICO DE ESTADOS DE ASISTENCIA
@admin.register(EstadoAsistencia)
class EstadoAsistenciaAdmin(admin.ModelAdmin):
    list_display = ['codigo', 'nombre']
    search_fields = ['codigo', 'nombre']


class DetalleNominaInline(admin.TabularInline):
    model = DetalleNomina
    extra = 0
    readonly_fields = ['concepto', 'tipo', 'monto']
    can_delete = False

@admin.register(PeriodoNomina)
class PeriodoNominaAdmin(admin.ModelAdmin):
    list_display = ['id', 'fecha_inicio', 'fecha_fin', 'archivo_checador', 'procesado']
    list_filter = ['procesado']

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if obj.archivo_checador and not obj.procesado:
            resultado = procesar_asistencia_y_nomina(obj.id)
            self.message_user(request, resultado)

@admin.register(ReciboNomina)
class ReciboNominaAdmin(admin.ModelAdmin):
    list_display = ['id', 'empleado', 'periodo', 'neto_a_pagar', 'link_descarga_pdf']
    list_filter = ['periodo']
    search_fields = ['empleado__nombre', 'empleado__apellido']
    inlines = [DetalleNominaInline]
    readonly_fields = ['empleado', 'periodo', 'dias_trabajados', 'total_percepciones', 'total_deducciones', 'neto_a_pagar']

    def link_descarga_pdf(self, obj):
        url = reverse('descargar_recibo_pdf', args=[obj.id])
        return format_html(
            '<a class="button" href="{}" style="background-color: #2B6CB0; color: white; padding: 3px 10px; border-radius: 4px;">'
            ' Descargar PDF'
            '</a>', 
            url
        )
    link_descarga_pdf.short_description = 'Acciones'

@admin.register(Empleado)
class EmpleadoAdmin(admin.ModelAdmin):
    list_display = ['id', 'no_empleado', 'nombre', 'apellido', 'curp', 'puesto', 'salario', 'estado']
    list_filter = ['estado', 'turno', 'campana']
    search_fields = ['nombre', 'apellido', 'curp', 'no_empleado', 'no_nomina']
from django.urls import path
from . import views

urlpatterns = [
    # Ruta principal del Dashboard
    path('', views.dashboard_vista, name='dashboard'),

    path('gestion-personal/registrar/', views.registrar_empleado, name='registrar_empleado'),
    path('gestion-personal/', views.lista_empleados, name='lista_empleados'),
    path('gestion-personal/editar/<int:empleado_id>/', views.editar_empleado, name='editar_empleado'),
    path('empleado/eliminar/<int:empleado_id>/', views.eliminar_empleado, name='eliminar_empleado'),
    path('gestion-personal/cargar-excel/', views.cargar_personal_excel, name='cargar_personal_excel'),

    # Ruta para la descarga de recibos en PDF
    path('recibo/<int:recibo_id>/pdf/', views.descargar_recibo_pdf, name='descargar_recibo_pdf'),

    path('asistencia/cargar-excel/', views.cargar_asistencia_excel, name='cargar_asistencia_excel'),
    path('asistencia/limpiar-todo/', views.limpiar_toda_asistencia, name='limpiar_toda_asistencia'),
    path('asistencia-semanal/', views.generar_nomina_semanal, name='asistencia_semanal'),
    path('asistencia-semanal/actualizar/', views.actualizar_asistencia_inline, name='actualizar_asistencia_inline'),
    path('asistencia-semanal/excel/', views.descargar_asistencia_excel, name='descargar_asistencia_excel'),
]
from django.urls import path
from . import views

urlpatterns = [
    # Ruta principal del Dashboard
    path('', views.dashboard_vista, name='dashboard'),
    
    # Nueva ruta para la Asistencia Semanal
    path('asistencia-semanal/', views.asistencia_semanal, name='asistencia_semanal'),

    path('gestion-personal/registrar/', views.registrar_empleado, name='registrar_empleado'),
    path('gestion-personal/', views.lista_empleados, name='lista_empleados'),
    path('gestion-personal/editar/<int:empleado_id>/', views.editar_empleado, name='editar_empleado'),
    path('empleado/eliminar/<int:empleado_id>/', views.eliminar_empleado, name='eliminar_empleado'),

    # Ruta para la descarga de recibos en PDF
    path('recibo/<int:recibo_id>/pdf/', views.descargar_recibo_pdf, name='descargar_recibo_pdf'),

    path('asistencia/cargar-excel/', views.cargar_asistencia_excel, name='cargar_asistencia_excel'),
]
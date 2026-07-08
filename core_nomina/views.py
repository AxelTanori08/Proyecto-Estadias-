import io
import os
import pandas as pd
from datetime import date, timedelta, datetime, time
from django.http import FileResponse
from django.shortcuts import get_object_or_404, render, redirect
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.utils import timezone
from django.contrib import messages
from django.db.models.functions import Concat
from django.db.models import Value, CharField
from django.views.decorators.csrf import csrf_exempt
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
from django.http import HttpResponse
import json
from django.db.models import Q
from django.views.decorators.csrf import csrf_exempt
from django.http import JsonResponse
from .models import EstadoAsistencia
from .models import Empleado, Asistencia, EstadoAsistencia
# ReportLab imports
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors

from .models import ReciboNomina, Asistencia, Empleado, PeriodoNomina

@login_required
def descargar_recibo_pdf(request, recibo_id):
    recibo = get_object_or_404(ReciboNomina, id=recibo_id)
    detalles = recibo.detalles.all()

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=letter,
        rightMargin=40, leftMargin=40, topMargin=40, bottomMargin=40
    )
    
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'DocTitle', parent=styles['Heading1'], fontSize=18, leading=22, textColor=colors.HexColor("#1A365D"), alignment=1
    )
    subtitle_style = ParagraphStyle(
        'DocSubtitle', parent=styles['Normal'], fontSize=10, leading=14, textColor=colors.gray, alignment=1
    )
    section_style = ParagraphStyle(
        'SectionHeader', parent=styles['Heading2'], fontSize=12, leading=16, textColor=colors.HexColor("#2B6CB0"), spaceBefore=10, spaceAfter=5
    )
    body_style = styles['Normal']

    story = []

    story.append(Paragraph("<b>RECIBO DE NÓMINA</b>", title_style))
    story.append(Paragraph(f"{recibo.periodo}", subtitle_style))
    story.append(Spacer(1, 15))

    story.append(Paragraph("Información del Empleado", section_style))
    info_empleado = [
        [Paragraph(f"<b>Nombre:</b> {recibo.empleado}", body_style), Paragraph(f"<b>CURP:</b> {recibo.empleado.curp}", body_style)],
        [Paragraph(f"<b>Puesto:</b> {recibo.empleado.puesto}", body_style), Paragraph(f"<b>Días Trabajados:</b> {recibo.dias_trabajados}", body_style)],
    ]
    tabla_empleado = Table(info_empleado, colWidths=[260, 260])
    tabla_empleado.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor("#F7FAFC")),
        ('PADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(tabla_empleado)
    story.append(Spacer(1, 15))

    story.append(Paragraph("Desglose de Conceptos", section_style))
    tabla_datos = [["Concepto", "Tipo", "Monto"]]
    
    for detalle in detalles:
        tipo_texto = "Percepción" if detalle.tipo == 'P' else "Deducción"
        tabla_datos.append([detalle.concepto, tipo_texto, f"$ {detalle.monto:,.2f}"])
        
    tabla_datos.append(["", "Total Percepciones:", f"$ {recibo.total_percepciones:,.2f}"])
    tabla_datos.append(["", "Total Deducciones:", f"$ {recibo.total_deducciones:,.2f}"])
    tabla_datos.append(["", "NETO A PAGAR:", f"$ {recibo.neto_a_pagar:,.2f}"])

    tabla_conceptos = Table(tabla_datos, colWidths=[240, 140, 140])
    tabla_conceptos.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor("#2B6CB0")),
        ('TEXTCOLOR', (0,0), (-1,0), colors.white),
        ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
        ('GRID', (0,0), (-1,-4), 0.5, colors.lightgrey),
        ('PADDING', (0,1), (-1,-1), 5),
        ('BACKGROUND', (1,-1), (-1,-1), colors.HexColor("#E2E8F0")),
        ('FONTNAME', (1,-3), (-1,-1), 'Helvetica-Bold'),
    ]))
    story.append(tabla_conceptos)
    
    doc.build(story)
    buffer.seek(0)
    return FileResponse(buffer, as_attachment=True, filename=f"Recibo_{recibo.empleado.apellido}_{recibo.id}.pdf")


@login_required
def dashboard_vista(request):
    # MODIFICACIÓN: Capturamos si viene una fecha específica por la URL (ej: ?fecha=2026-07-05)
    fecha_param = request.GET.get('fecha')
    
    if fecha_param:
        try:
            # Intentamos convertir el texto de la URL en un objeto de fecha válido
            fecha_filtro = datetime.strptime(fecha_param, '%Y-%m-%d').date()
        except ValueError:
            # Si el formato falla, usamos tu lógica por defecto
            ultima_asistencia = Asistencia.objects.order_by('-fecha').first()
            fecha_filtro = ultima_asistencia.fecha if ultima_asistencia else date.today()
    else:
        # Lógica por defecto si no se pasa ninguna fecha en la URL
        ultima_asistencia = Asistencia.objects.order_by('-fecha').first()
        fecha_filtro = ultima_asistencia.fecha if ultima_asistencia else date.today()
    
    # 1. Filtramos las asistencias de la fecha seleccionada ignorando bajas
    asistencias_hoy = Asistencia.objects.filter(fecha=fecha_filtro).filter(
        empleado__semana_baja='---'
    ).select_related('empleado').only(
        'id', 'fecha', 'hora_entrada', 'hora_salida', 'estado', 'horas_extra',
        'empleado__id', 'empleado__nombre', 'empleado__apellido', 
        'empleado__no_empleado', 'empleado__puesto', 'empleado__campana', 'empleado__salario'
    )
    
    # 2. El total de empleados activos para esa fecha
    total_empleados = Empleado.objects.filter(estado='A', semana_baja='---').count()
    
    # Conteo de estados para la fecha seleccionada
    total_presentes = asistencias_hoy.filter(estado='AS').count()
    total_retardos = asistencias_hoy.filter(estado='RE').count()
    total_faltas_por_hora = asistencias_hoy.filter(estado='FXH').count()  
    total_faltas = asistencias_hoy.filter(estado='FI').count()
    
    porcentaje_asistencia = 0
    if total_empleados > 0:
        total_asistieron = total_presentes + total_retardos + total_faltas_por_hora
        porcentaje_asistencia = round((total_asistieron / total_empleados) * 100)

    contexto = {
        'asistencias_hoy': asistencias_hoy,
        'total_presentes': total_presentes,
        'total_retardos': total_retardos,
        'total_faltas_por_hora': total_faltas_por_hora,  
        'total_faltas': total_faltas,
        'porcentaje_asistencia': porcentaje_asistencia,
        'fecha_actual': fecha_filtro, # Esto pintará correctamente la fecha consultada en tu HTML
    }
    return render(request, 'core_nomina/dashboard.html', contexto)

@login_required
def asistencia_semanal(request):
    buscar = request.GET.get('buscar', '').strip()
    campana_seleccionada = request.GET.get('campana', '').strip()
    fecha_inicio_str = request.GET.get('fecha_inicio', '')
    fecha_fin_str = request.GET.get('fecha_fin', '')

    hoy = timezone.now().date()
    if fecha_inicio_str:
        fecha_inicio = timezone.datetime.strptime(fecha_inicio_str, '%Y-%m-%d').date()
    else:
        fecha_inicio = hoy - timedelta(days=6)

    if fecha_fin_str:
        fecha_fin = timezone.datetime.strptime(fecha_fin_str, '%Y-%m-%d').date()
    else:
        fecha_fin = hoy

    dias_rango = []
    fecha_aux = fecha_inicio
    while fecha_aux <= fecha_fin:
        dias_rango.append(fecha_aux)
        fecha_aux += timedelta(days=1)

    empleados_qs = Empleado.objects.all()
    if buscar:
        if buscar.isdigit():
            empleados_qs = empleados_qs.filter(no_empleado=buscar)
        else:
            empleados_qs = empleados_qs.filter(nombre__icontains=buscar)
            
    if campana_seleccionada:
        empleados_qs = empleados_qs.filter(campana=campana_seleccionada)

    todas_campanas = Empleado.objects.exclude(campana__isnull=True).values_list('campana', flat=True).distinct()

    lista_nomina = []
    for empleado in empleados_qs:
        cronograma_empleado = []
        for dia in dias_rango:
            estado_dia = '' 
            registro = Asistencia.objects.filter(empleado_id=empleado.id, fecha=dia).first()
            if registro and registro.estado: 
                estado_dia = registro.estado

            cronograma_empleado.append({
                'fecha': dia.strftime('%Y-%m-%d'),
                'estado': estado_dia
            })

        lista_nomina.append({
            'empleado': empleado,
            'cronograma': cronograma_empleado,
            'salario_detalle': empleado.salario if hasattr(empleado, 'salario') else 0.0
        })

    estados_db = EstadoAsistencia.objects.all().values('codigo', 'nombre')
    estados_disponibles = list(estados_db)

    context = {
        'fecha_inicio': fecha_inicio.strftime('%Y-%m-%d'),
        'fecha_fin': fecha_fin.strftime('%Y-%m-%d'),
        'buscar': buscar,
        'todas_campanas': todas_campanas,
        'campana_seleccionada': campana_seleccionada,
        'lista_nomina': lista_nomina,
        'dias_rango': dias_rango,
        'estados_disponibles': estados_disponibles, 
    }
    return render(request, 'core_nomina/asistencia_semanal.html', context)
@login_required
def registrar_empleado(request):
    if request.method == 'POST':
        # Captura de datos
        no_empleado = request.POST.get('no_empleado', '').strip()
        nombre = request.POST.get('nombre', '').strip().upper()
        semana_entrada = request.POST.get('semana_entrada', '').strip()
        semana_baja = request.POST.get('semana_baja', '').strip()
        curp = request.POST.get('curp', '').strip().upper()
        rfc = request.POST.get('rfc', '').strip().upper()
        puesto = request.POST.get('puesto', '').strip().upper()
        campana = request.POST.get('campana', '').strip().upper()
        turno = request.POST.get('turno', '').strip().upper()
        supervisor = request.POST.get('supervisor', '').strip().upper()
        estatus_operativo = request.POST.get('estatus_operativo', '').strip().upper()
        imss = request.POST.get('imss', '').strip().upper()
        sexo = request.POST.get('sexo')
        fecha_ingreso = request.POST.get('fecha_ingreso')
        dias_laborar = request.POST.get('dias_laborar', '').strip().upper()
        horas = request.POST.get('horas', '').strip().upper()
        hora_entrada = request.POST.get('hora_entrada')
        hora_salida = request.POST.get('hora_salida')
        salario = request.POST.get('salario', '').strip()

        # Controladores de unicidad
        if no_empleado and Empleado.objects.filter(no_empleado=no_empleado).exists():
            messages.error(request, f"El No. de Empleado '{no_empleado}' ya existe.")
            return render(request, 'core_nomina/registrar_empleado.html', {'datos': request.POST})
        
        # Corrección y Limpieza de la Baja Semanal con guiones
        if semana_baja == '---' or not semana_baja:
            semana_baja = None

        if curp and Empleado.objects.filter(curp=curp).exists():
            messages.error(request, f"La CURP '{curp}' ya existe.")
            return render(request, 'core_nomina/registrar_empleado.html', {'datos': request.POST})

        if rfc and Empleado.objects.filter(rfc=rfc).exists():
            messages.error(request, f"El RFC '{rfc}' ya existe.")
            return render(request, 'core_nomina/registrar_empleado.html', {'datos': request.POST})

        try:
            Empleado.objects.create(
                no_empleado=no_empleado if no_empleado else None,
                nombre=nombre,
                semana_entrada=semana_entrada if semana_entrada else None,
                semana_baja=semana_baja,  # <-- Simplificado (ya evaluamos arriba si es None)
                curp=curp if curp else None,
                rfc=rfc if rfc else None,
                puesto=puesto,
                campana=campana,
                turno=turno,
                supervisor=supervisor,
                estatus_operativo=estatus_operativo,
                imss=imss,
                sexo=sexo if sexo else None,
                fecha_ingreso=fecha_ingreso if fecha_ingreso else None,
                dias_laborar=dias_laborar,
                horas=horas,
                hora_entrada=hora_entrada if hora_entrada else None,
                hora_salida=hora_salida if hora_salida else None,
                salario=salario if salario else 0.00,
                estado='A'
            )
            messages.success(request, "¡Empleado registrado con toda la estructura del Excel!")
            return redirect('lista_empleados')
        except Exception as e:
            messages.error(request, f"Error interno al guardar: {e}")

    return render(request, 'core_nomina/registrar_empleado.html')


@login_required
def lista_empleados(request):
    empleados = Empleado.objects.all().only(
        'id', 'nombre', 'apellido', 'curp', 'fecha_ingreso', 'puesto', 
        'salario', 'estado', 'no_empleado', 'campana', 'turno', 
        'supervisor', 'dias_laborar', 'horas', 'hora_entrada', 'hora_salida'
    ).order_by('no_empleado')
    
    return render(request, 'core_nomina/lista_empleados.html', {'empleados': empleados})


@login_required
def editar_empleado(request, empleado_id):
    # Buscamos usando el nombre del parámetro correcto
    empleado = get_object_or_404(Empleado, id=empleado_id)

    if request.method == 'POST':
        # Captura de datos del formulario
        no_empleado = request.POST.get('no_empleado', '').strip()
        nombre = request.POST.get('nombre', '').strip().upper()
        semana_entrada = request.POST.get('semana_entrada', '').strip()
        semana_baja = request.POST.get('semana_baja', '').strip()
        curp = request.POST.get('curp', '').strip().upper()
        rfc = request.POST.get('rfc', '').strip().upper()
        puesto = request.POST.get('puesto', '').strip().upper()
        campana = request.POST.get('campana', '').strip().upper()
        turno = request.POST.get('turno', '').strip().upper()
        supervisor = request.POST.get('supervisor', '').strip().upper()
        estatus_operativo = request.POST.get('estatus_operativo', '').strip().upper()
        imss = request.POST.get('imss', '').strip().upper()
        sexo = request.POST.get('sexo')
        fecha_ingreso = request.POST.get('fecha_ingreso')
        dias_laborar = request.POST.get('dias_laborar', '').strip().upper()
        horas = request.POST.get('horas', '').strip().upper()
        hora_entrada = request.POST.get('hora_entrada')
        hora_salida = request.POST.get('hora_salida')
        salario = request.POST.get('salario', '').strip()

        # Validaciones de unicidad (excluyendo al empleado actual usando empleado_id)
        if no_empleado and Empleado.objects.filter(no_empleado=no_empleado).exclude(id=empleado_id).exists():
            messages.error(request, f"El No. de Empleado '{no_empleado}' ya está asignado a otro colaborador.")
            return render(request, 'core_nomina/editar_empleado.html', {'empleado': empleado})

        if curp and Empleado.objects.filter(curp=curp).exclude(id=empleado_id).exists():
            messages.error(request, f"La CURP '{curp}' ya pertenece a otro colaborador.")
            return render(request, 'core_nomina/editar_empleado.html', {'empleado': empleado})

        if rfc and Empleado.objects.filter(rfc=rfc).exclude(id=empleado_id).exists():
            messages.error(request, f"El RFC '{rfc}' ya pertenece a otro colaborador.")
            return render(request, 'core_nomina/editar_empleado.html', {'empleado': empleado})

        try:
            # Actualización de propiedades del objeto
            empleado.no_empleado = no_empleado if no_empleado else None
            empleado.nombre = nombre
            empleado.semana_entrada = semana_entrada if semana_entrada else None
            
            # REGLA DE CONTROL: Estandariza la baja si se limpia o se usan guiones
            if semana_baja == '---' or not semana_baja or semana_baja.strip() == '':
                empleado.semana_baja = '---'
            else:
                empleado.semana_baja = semana_baja

            empleado.curp = curp if curp else None
            empleado.rfc = rfc if rfc else None
            empleado.puesto = puesto
            empleado.campana = campana
            empleado.turno = turno
            empleado.supervisor = supervisor
            empleado.estatus_operativo = estatus_operativo
            empleado.imss = imss
            empleado.sexo = sexo if sexo else None
            empleado.fecha_ingreso = fecha_ingreso if fecha_ingreso else None
            empleado.dias_laborar = dias_laborar
            empleado.horas = horas
            empleado.hora_entrada = hora_entrada
            empleado.hora_salida = hora_salida
            empleado.salario = salario if salario else 0.00
            
            empleado.save()
            messages.success(request, f"¡Colaborador {empleado.nombre} actualizado con éxito!")
            return redirect('lista_empleados')
        except Exception as e:
            messages.error(request, f"Error al actualizar los datos: {e}")

    # Formatear las horas para pasarlas al input tipo time (HH:MM)
    hora_entrada_formato = empleado.hora_entrada.strftime('%H:%M') if empleado.hora_entrada else ""
    hora_salida_formato = empleado.hora_salida.strftime('%H:%M') if empleado.hora_salida else ""
    
    # Formatear la fecha para el input tipo date (YYYY-MM-DD)
    fecha_formato = empleado.fecha_ingreso.strftime('%Y-%m-%d') if empleado.fecha_ingreso else ""

    context = {
        'empleado': empleado,
        'hora_entrada_formato': hora_entrada_formato,
        'hora_salida_formato': hora_salida_formato,
        'fecha_formato': fecha_formato,
    }
    return render(request, 'core_nomina/editar_empleado.html', context)
@require_POST
def eliminar_empleado(request, empleado_id):
    empleado = get_object_or_404(Empleado, id=empleado_id) 
    empleado.delete()
    return redirect('lista_empleados')

@login_required
def limpiar_toda_asistencia(request):
    if request.method == 'POST':
        try:
            # Borra absolutamente todos los registros de la tabla Asistencia
            Asistencia.objects.all().delete()
            messages.success(request, "Se ha limpiado por completo todo el historial de asistencias del sistema.")
        except Exception as e:
            messages.error(request, f"Error al limpiar la base de datos: {e}")
            
    return redirect('dashboard') # Te regresa a la pantalla principal

@login_required
def cargar_personal_excel(request):
    if request.method == 'POST' and request.FILES.get('archivo_excel'):
        file = request.FILES['archivo_excel']
        
        try:
            # Leer el archivo dependiendo de la extensión
            if file.name.endswith('.xlsx') or file.name.endswith('.xls'):
                df = pd.read_excel(file)
            elif file.name.endswith('.csv'):
                df = pd.read_csv(file)
            else:
                messages.error(request, "Formato no soportado. Por favor sube un archivo .xlsx, .xls o .csv")
                return redirect('cargar_personal_excel')

            # Reemplazar valores NaN (vacíos) por strings vacíos para evitar errores
            df = df.fillna('')

            creados = 0
            actualizados = 0

            for index, row in df.iterrows():
                # Extracción y limpieza del nombre
                nombre = str(row.get('NOMBRE COMPLETO', '')).strip().upper()
                if not nombre or nombre == '':
                    continue

                # Identificador por Número de Empleado
                no_empleado = str(row.get('NO. EMPLEADO', '')).strip()
                if no_empleado.endswith('.0'):
                    no_empleado = no_empleado[:-2]
                no_empleado = no_empleado if no_empleado else None

                # Buscar si el empleado ya existe en el sistema para decidir si se CREA o se ACTUALIZA
                empleado_obj = None
                if no_empleado:
                    empleado_obj = Empleado.objects.filter(no_empleado=no_empleado).first()
                if not empleado_obj:
                    empleado_obj = Empleado.objects.filter(nombre=nombre).first()

                # Limpieza de Semanas
                semana_entrada = str(row.get('SEMANA DE ENTRADA', '')).strip()
                semana_baja = str(row.get('BAJA SEMANAL', '')).strip()
                if not semana_baja or semana_baja == '':
                    semana_baja = '---'

                # Datos Operativos
                puesto = str(row.get('PUESTO', 'EJECUTIVO TELEFONICO')).strip().upper()
                campana = str(row.get('CAMPAÑA', 'PREPAGO')).strip().upper()
                turno = str(row.get('TURNO', '')).strip().upper()
                supervisor = str(row.get('SUPERVISOR', '')).strip().upper()
                dias_laborar = str(row.get('DÍAS A LABORAR', 'LUNES A SABADO')).strip().upper()
                horas = str(row.get('HORAS', '')).strip().upper()
                sexo = str(row.get('SEXO', '')).strip().upper()
                estatus_operativo = str(row.get('ESTATUS', 'PRESENCIAL')).strip().upper()
                imss = str(row.get('IMSS', '')).strip().upper()

                # --- LIMPIEZA ULTRA SEGURA DE RFC ---
                rfc = str(row.get('RFC', '')).strip().upper()
                if not rfc or rfc in ['SI', 'NO', 'NAN', 'N/A', '---']:
                    rfc = None
                else:
                    # Validar si el RFC ya existe en la Base de Datos para evitar errores de duplicado (Unique Constraint)
                    filtro_rfc = Empleado.objects.filter(rfc=rfc)
                    if empleado_obj:
                        # Si estamos actualizando, ignoramos el RFC si le pertenece a este mismo empleado
                        filtro_rfc = filtro_rfc.exclude(id=empleado_obj.id)
                    if filtro_rfc.exists():
                        rfc = None # Si ya le pertenece a alguien más, lo dejamos en None para que no rompa la carga

                # --- LIMPIEZA ULTRA SEGURA DE CURP ---
                curp = str(row.get('CURP', '')).strip().upper()
                if not curp or curp in ['SI', 'NO', 'NAN', 'N/A', '---']:
                    curp = None
                else:
                    filtro_curp = Empleado.objects.filter(curp=curp)
                    if empleado_obj:
                        filtro_curp = filtro_curp.exclude(id=empleado_obj.id)
                    if filtro_curp.exists():
                        curp = None

                # Salario
                salario = row.get('SALARIO', 0.0)
                try:
                    salario = float(salario) if salario else 0.0
                except ValueError:
                    salario = 0.0

                # Procesar Fecha de Ingreso
                fecha_ingreso = None
                fecha_raw = row.get('FECHA DE INGRESO', '')
                if fecha_raw:
                    try:
                        fecha_ingreso = pd.to_datetime(fecha_raw).strftime('%Y-%m-%d')
                    except Exception:
                        fecha_ingreso = None

                # Procesar Horarios
                hora_entrada = None
                hora_salida = None
                horario_raw = str(row.get('HORARIO', '')).strip().upper()
                
                if horario_raw and 'A' in horario_raw:
                    try:
                        partes = horario_raw.split('A')
                        h_entrada_str = partes[0].strip()
                        h_salida_str = partes[1].strip()
                        hora_entrada = datetime.strptime(pd.to_datetime(h_entrada_str).strftime('%H:%M'), '%H:%M').time()
                        hora_salida = datetime.strptime(pd.to_datetime(h_salida_str).strftime('%H:%M'), '%H:%M').time()
                    except Exception:
                        if "MATUTINO" in turno:
                            hora_entrada = "06:45"
                            hora_salida = "13:00"
                        elif "VESPERTINO" in turno:
                            hora_entrada = "13:45"
                            hora_salida = "20:00"

                # Diccionario con toda la información nueva/actualizada del Excel
                valores_defecto = {
                    'no_empleado': no_empleado,
                    'nombre': nombre,
                    'semana_entrada': semana_entrada if semana_entrada else None,
                    'semana_baja': semana_baja,
                    'puesto': puesto,
                    'campana': campana,
                    'turno': turno,
                    'supervisor': supervisor,
                    'dias_laborar': dias_laborar,
                    'horas': horas,
                    'sexo': sexo if sexo in ['M', 'F'] else None,
                    'fecha_ingreso': fecha_ingreso,
                    'estatus_operativo': estatus_operativo,
                    'imss': imss,
                    'rfc': rfc,
                    'curp': curp,
                    'salario': salario,
                    'hora_entrada': hora_entrada,
                    'hora_salida': hora_salida,
                    'estado': 'A'  # Se mantiene Activo
                }

                if empleado_obj:
                    # AUTOMATIZACIÓN: Si ya existe, sobreescribimos todos los campos con lo nuevo del Excel
                    for key, value in valores_defecto.items():
                        setattr(empleado_obj, key, value)
                    empleado_obj.save()
                    actualizados += 1
                else:
                    # Si es completamente nuevo, se registra por primera vez
                    Empleado.objects.create(**valores_defecto)
                    creados += 1

            messages.success(request, f"Sincronización exitosa. Registros nuevos: {creados}. Registros actualizados: {actualizados}.")
            return redirect('lista_empleados')

        except Exception as e:
            messages.error(request, f"Ocurrió un error crítico al procesar el archivo: {e}")
            return redirect('cargar_personal_excel')

    return render(request, 'core_nomina/cargar_personal_excel.html')

@login_required
def cargar_asistencia_excel(request):
    if request.method == 'POST' and request.FILES.get('archivo_excel'):
        archivo = request.FILES['archivo_excel']

        try:
            try:
                df = pd.read_excel(archivo, engine="xlrd")
            except Exception:
                archivo.seek(0)
                df = pd.read_csv(archivo)

            df.columns = df.columns.str.strip()

            columnas_requeridas = ['ID de Usuario', 'fecha', 'Tiempo']
            if not all(col in df.columns for col in columnas_requeridas):
                messages.error(
                    request,
                    "El archivo no tiene el formato correcto. Columnas requeridas: ID de Usuario, fecha, Tiempo"
                )
                return redirect('dashboard')

            df['ID de Usuario'] = pd.to_numeric(df['ID de Usuario'], errors='coerce').fillna(0).astype(int)
            df['fecha'] = pd.to_datetime(df['fecha'], errors='coerce').dt.date

            # MODIFICACIÓN: Ya no filtramos por "fecha_hoy = date.today()". 
            # Dejamos que procese cualquier fecha válida que venga dentro del archivo Excel.
            if df.empty:
                messages.error(request, "El archivo no contiene registros válidos.")
                return redirect('dashboard')

            df["hora_limpia"] = df["Tiempo"].apply(
                lambda x: (
                    x.time() if hasattr(x, "time")
                    else x if isinstance(x, time)
                    else datetime.strptime(str(x).strip(), "%H:%M:%S").time()
                )
            )

            df_filtrado = df[
                (df["ID de Usuario"] > 0)
                & (df["hora_limpia"].notna())
                & (df["fecha"].notna())
            ].copy()

            if df_filtrado.empty:
                messages.error(request, "No se detectaron registros válidos en las columnas.")
                return redirect('dashboard')

            fechas_en_excel = df_filtrado["fecha"].unique()
            Asistencia.objects.filter(fecha__in=fechas_en_excel).delete()

            agrupado = (
                df_filtrado
                .groupby(["ID de Usuario", "fecha"])
                .agg(
                    primer_checado=("hora_limpia", "min"),
                    ultimo_checado=("hora_limpia", "max")
                )
                .reset_index()
            )

            registros_creados = 0
            empleados_con_asistencia_por_fecha = {}

            for _, fila in agrupado.iterrows():
                id_excel = str(int(fila["ID de Usuario"])).strip()
                fecha_fila = fila["fecha"]
                h_entrada_real = fila["primer_checado"]
                h_salida_real = fila["ultimo_checado"]

                if h_entrada_real == h_salida_real:
                    h_salida_real = None

                empleado = Empleado.objects.filter(no_empleado__iexact=id_excel).first()
                if not empleado:
                    continue

                if fecha_fila not in empleados_con_asistencia_por_fecha:
                    empleados_con_asistencia_por_fecha[fecha_fila] = set()
                empleados_con_asistencia_por_fecha[fecha_fila].add(empleado.id)

                estado_calculado = "FI" 

                if h_entrada_real:
                    if empleado.hora_entrada:
                        dt_entrada_teorica = datetime.combine(fecha_fila, empleado.hora_entrada)
                        dt_entrada_real = datetime.combine(fecha_fila, h_entrada_real)
                        diferencia_entrada = (dt_entrada_real - dt_entrada_teorica).total_seconds() / 60.0

                        if diferencia_entrada > 15:
                            estado_calculado = "FXH"  
                        elif 11 <= diferencia_entrada <= 15:
                            estado_calculado = "RE"   
                        elif diferencia_entrada < 11:
                            estado_calculado = "AS"   
                    else:
                        estado_calculado = "AS"

                    if h_salida_real and empleado.hora_salida:
                        dt_salida_teorica = datetime.combine(fecha_fila, empleado.hora_salida)
                        dt_salida_real = datetime.combine(fecha_fila, h_salida_real)
                        
                        minutos_antes_de_salir = (dt_salida_teorica - dt_salida_real).total_seconds() / 60.0

                        if minutos_antes_de_salir > 5:
                            estado_calculado = "FXH"  

                Asistencia.objects.create(
                    empleado=empleado,
                    fecha=fecha_fila,
                    hora_entrada=h_entrada_real,
                    hora_salida=h_salida_real,
                    estado=estado_calculado,
                )
                registros_creados += 1

            for fecha_procesada in fechas_en_excel:
                empleados_activos = Empleado.objects.filter(estado='A', semana_baja='---')
                ids_presentes = empleados_con_asistencia_por_fecha.get(fecha_procesada, set())

                for emp in empleados_activos:
                    if emp.id not in ids_presentes:
                        Asistencia.objects.create(
                            empleado=emp,
                            fecha=fecha_procesada,
                            hora_entrada=None,
                            hora_salida=None,
                            estado="FI",
                        )

            if registros_creados > 0:
                messages.success(request, "Se procesó el archivo con éxito contemplando retardos y salidas anticipadas.")
                
                # MODIFICACIÓN DE REDIRECCIÓN: Redireccionamos al dashboard pero forzando la fecha del Excel procesado
                fecha_destino = fechas_en_excel[0].strftime('%Y-%m-%d')
                url_con_parametro = reverse('dashboard') + f'?fecha={fecha_destino}'
                return redirect(url_con_parametro)
            else:
                messages.error(request, "No se detectaron registros válidos.")

        except Exception as e:
            messages.error(request, f"Error al procesar el archivo: {e}")

    return redirect("dashboard")

@login_required
def generar_nomina_semanal(request):
    fecha_inicio_str = request.GET.get('fecha_inicio')
    fecha_fin_str = request.GET.get('fecha_fin')
    
    # Nuevos parámetros de filtrado desde el frontend
    buscar_texto = request.GET.get('buscar', '').strip()
    campana_seleccionada = request.GET.get('campana', '').strip()
    
    # Rango por defecto para Julio 2026
    fecha_inicio = date(2026, 7, 6)
    fecha_fin = date(2026, 7, 11)
    
    if fecha_inicio_str and fecha_fin_str:
        for fmt in ('%Y-%m-%d', '%d/%m/%Y'):
            try:
                fecha_inicio = datetime.strptime(fecha_inicio_str, fmt).date()
                fecha_fin = datetime.strptime(fecha_fin_str, fmt).date()
                break
            except ValueError:
                continue

    # Crear lista de días evaluados para las columnas
    dias_rango = []
    fecha_aux = fecha_inicio
    while fecha_aux <= fecha_fin:
        dias_rango.append(fecha_aux)
        fecha_aux += timedelta(days=1)
        
    # Obtener base de empleados con asistencias en el rango
    empleados_qs = Empleado.objects.filter(
        asistencia__fecha__range=[fecha_inicio, fecha_fin]
    )
    
    # Aplicar filtro por buscador de texto (Nombre o No. de Empleado) si existe
    if buscar_texto:
        empleados_qs = empleados_qs.filter(
            Q(nombre__icontains=buscar_texto) | 
            Q(apellido__icontains=buscar_texto) |
            Q(no_empleado__icontains=buscar_texto)
        )
        
    # Aplicar filtro por campaña si se seleccionó una concreta
    if campana_seleccionada:
        empleados_qs = empleados_qs.filter(campana__iexact=campana_seleccionada)
        
    # Obtener el catálogo final único
    empleados = empleados_qs.distinct()
    
    # Obtener todas las campañas existentes para llenar el filtro dinámicamente
    todas_campanas = Empleado.objects.exclude(campana__isnull=True).values_list('campana', flat=True).distinct()
    todas_campanas = [c.strip() for c in todas_campanas if c.strip()]

    lista_nomina = []
    for emp in empleados:
        asistencias_emp = Asistencia.objects.filter(
            empleado=emp, 
            fecha__range=[fecha_inicio, fecha_fin]
        )
        
        asistencias_dict = {}
        for asist in asistencias_emp:
            f_campo = asist.fecha
            if isinstance(f_campo, datetime):
                f_clave = f_campo.date()
            elif isinstance(f_campo, date):
                f_clave = f_campo
            else:
                try:
                    f_clave = datetime.strptime(str(f_campo), '%Y-%m-%d').date()
                except ValueError:
                    f_clave = f_campo
            
            if asist.estado:
                asistencias_dict[f_clave] = str(asist.estado).strip()
        
        cronograma_dias = []
        for dia in dias_rango:
            estado_original = asistencias_dict.get(dia, '')
            cronograma_dias.append({
                'fecha': dia.strftime('%Y-%m-%d'), # Formato string para facilitar manejo en HTML/JS
                'estado': estado_original
            })
            
        lista_nomina.append({
            'empleado': emp,
            'cronograma': cronograma_dias,
            'salario_detalle': getattr(emp, 'salario', 1460.00) or 1460.00
        })

    contexto = {
        'fecha_inicio': fecha_inicio.strftime('%Y-%m-%d'),
        'fecha_fin': fecha_fin.strftime('%Y-%m-%d'),
        'buscar': buscar_texto,
        'campana_seleccionada': campana_seleccionada,
        'todas_campanas': todas_campanas,
        'dias_rango': dias_rango,
        'lista_nomina': lista_nomina,
    }
    return render(request, 'core_nomina/asistencia_semanal.html', contexto)


@login_required
def actualizar_asistencia_inline(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            accion = data.get('accion', 'guardar_asistencia')

            if accion == 'crear_estado':
                codigo = data.get('codigo', '').strip().upper()
                nombre = data.get('nombre', '').strip().upper()
                
                if not codigo or not nombre:
                    return JsonResponse({'status': 'error', 'message': 'Faltan campos obligatorios.'}, status=400)
                
                estado_nuevo, creado = EstadoAsistencia.objects.get_or_create(
                    codigo=codigo,
                    defaults={'nombre': nombre}
                )
                return JsonResponse({
                    'status': 'success', 
                    'codigo': estado_nuevo.codigo, 
                    'nombre': estado_nuevo.nombre
                })

            else:
                empleado_id = data.get('empleado_id')
                fecha_str = data.get('fecha')
                nuevo_estado = data.get('estado', '').strip().upper()

                if not empleado_id or not fecha_str:
                    return JsonResponse({'status': 'error', 'message': 'Faltan parámetros requeridos.'}, status=400)

                try:
                    fecha_obj = datetime.strptime(fecha_str, '%Y-%m-%d').date()
                except ValueError:
                    return JsonResponse({'status': 'error', 'message': 'Formato de fecha inválido.'}, status=400)

                if nuevo_estado == '-':
                    nuevo_estado = ''

                asistencia, creado = Asistencia.objects.update_or_create(
                    empleado_id=empleado_id,
                    fecha=fecha_obj,
                    defaults={'estado': nuevo_estado}
                )
                return JsonResponse({'status': 'success', 'message': 'Asistencia guardada con éxito.'})

        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)
            
    return JsonResponse({'status': 'error', 'message': 'Método no permitido.'}, status=405)

@login_required
def descargar_asistencia_excel(request):
    # 1. CAPTURAR MISMOS FILTROS DE LA PANTALLA
    buscar = request.GET.get('buscar', '').strip()
    campana_seleccionada = request.GET.get('campana', '').strip()
    fecha_inicio_str = request.GET.get('fecha_inicio', '')
    fecha_fin_str = request.GET.get('fecha_fin', '')

    hoy = timezone.now().date()
    if fecha_inicio_str:
        fecha_inicio = timezone.datetime.strptime(fecha_inicio_str, '%Y-%m-%d').date()
    else:
        fecha_inicio = hoy - timedelta(days=6)

    if fecha_fin_str:
        fecha_fin = timezone.datetime.strptime(fecha_fin_str, '%Y-%m-%d').date()
    else:
        fecha_fin = hoy

    dias_rango = []
    fecha_aux = fecha_inicio
    while fecha_aux <= fecha_fin:
        dias_rango.append(fecha_aux)
        fecha_aux += timedelta(days=1)

    # 2. CONSULTAR INFORMACIÓN FILTRADA
    empleados_qs = Empleado.objects.all()
    if buscar:
        if buscar.isdigit():
            empleados_qs = empleados_qs.filter(no_empleado=buscar)
        else:
            empleados_qs = empleados_qs.filter(nombre__icontains=buscar)
            
    if campana_seleccionada:
        empleados_qs = empleados_qs.filter(campana=campana_seleccionada)

    # 3. CREAR EL LIBRO DE EXCEL
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Asistencias Semanales"

    # Estilos profesionales
    fuente_titulo = Font(name="Arial", size=11, bold=True, color="FFFFFF")
    relleno_azul = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid") # Azul Indigo
    alineacion_centro = Alignment(horizontal="center", vertical="center")
    alineacion_izquierda = Alignment(horizontal="left", vertical="center")

    # Definir Encabezados Dinámicos
    columnas_fijas = [
        "SEMANA INGRESO", "BAJA SEMANAL", "PUESTO", "CAMPAÑA", 
        "TURNO", "SUPERVISOR", "NO. EMP", "NOMBRE COMPLETO", "SUELDO"
    ]
    
    # Combinar columnas fijas con las fechas del rango
    encabezados = columnas_fijas + [dia.strftime('%d/%m/%Y') for dia in dias_rango]
    ws.append(encabezados)

    # Aplicar estilos a la fila de encabezados
    for cell in ws[1]:
        cell.font = fuente_titulo
        cell.fill = relleno_azul
        cell.alignment = alineacion_centro

    # 4. LLENAR LOS DATOS DE LOS EMPLEADOS
    for empleado in empleados_qs:
        salario = empleado.salario if hasattr(empleado, 'salario') and empleado.salario else 0.0
        
        # Datos del perfil del empleado
        fila_datos = [
            getattr(empleado, 'semana_entrada', 'SEM 01') or 'SEM 01',
            getattr(empleado, 'baja_semanal', '---') or '---',
            getattr(empleado, 'puesto', 'EJECUTIVO TELEFONICO') or 'EJECUTIVO TELEFONICO',
            getattr(empleado, 'campana', 'PREPAGO') or 'PREPAGO',
            getattr(empleado, 'turno', 'MATUTINO') or 'MATUTINO',
            getattr(empleado, 'supervisor', 'ALAN MENDOZA') or 'ALAN MENDOZA',
            f"#{empleado.no_empleado}" if hasattr(empleado, 'no_empleado') else f"#{empleado.id}",
            f"{empleado.nombre} {getattr(empleado, 'apellido', '') or ''}".strip(),
            salario
        ]

        # Agregar los estados de asistencia diarios en su respectiva fecha
        for dia in dias_rango:
            # Reutiliza el nombre real de tu modelo aquí (Asistencia, AsistenciaDiaria, etc.)
            registro = Asistencia.objects.filter(empleado_id=empleado.id, fecha=dia).first()
            fila_datos.append(registro.estado if registro and registro.estado else "-")

        ws.append(fila_datos)

    # Ajustar de forma automática el ancho de las celdas para que no se corte el texto
    for col in ws.columns:
        max_len = max(len(str(cell.value or '')) for cell in col)
        col_letter = openpyxl.utils.get_column_letter(col[0].column)
        ws.column_dimensions[col_letter].width = max(max_len + 3, 11)

    # 5. CONFIGURAR RESPUESTA DE DESCARGA
    response = HttpResponse(content_type="application/vnd.openpyxlsworksheet")
    response["Content-Disposition"] = f'attachment; filename="Reporte_Asistencias_{fecha_inicio}_al_{fecha_fin}.xlsx"'
    wb.save(response)
    return response
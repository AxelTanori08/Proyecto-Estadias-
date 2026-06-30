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
    ultima_asistencia = Asistencia.objects.order_by('-fecha').first()
    fecha_filtro = ultima_asistencia.fecha if ultima_asistencia else date.today()
    
    asistencias_hoy = Asistencia.objects.filter(fecha=fecha_filtro).select_related('empleado').only(
        'id', 'fecha', 'hora_entrada', 'hora_salida', 'estado', 'horas_extra',
        'empleado__id', 'empleado__nombre', 'empleado__apellido', 
        'empleado__no_empleado', 'empleado__puesto', 'empleado__campana', 'empleado__salario'
    )
    
    total_empleados = Empleado.objects.filter(estado='A').count()
    
    total_presentes = asistencias_hoy.filter(estado='AS').count()
    total_retardos = asistencias_hoy.filter(estado='RE').count()
    total_faltas = asistencias_hoy.filter(estado='FI').count()
    
    porcentaje_asistencia = 0
    if total_empleados > 0:
        porcentaje_asistencia = round(((total_presentes + total_retardos) / total_empleados) * 100)

    contexto = {
        'asistencias_hoy': asistencias_hoy,
        'total_presentes': total_presentes,
        'total_retardos': total_retardos,
        'total_faltas': total_faltas,
        'porcentaje_asistencia': porcentaje_asistencia,
        'fecha_actual': fecha_filtro,
    }
    return render(request, 'core_nomina/dashboard.html', contexto)


@login_required
def asistencia_semanal(request):
    hoy = date.today()
    inicio_semana = hoy - timedelta(days=hoy.weekday())
    fin_semana = inicio_semana + timedelta(days=6)
    
    asistencias_semana = Asistencia.objects.filter(
        fecha__range=[inicio_semana, fin_semana]
    ).select_related('empleado').only(
        'id', 'fecha', 'hora_entrada', 'hora_salida', 'estado', 'horas_extra',
        'empleado__id', 'empleado__nombre', 'empleado__apellido', 
        'empleado__no_empleado', 'empleado__puesto', 'empleado__campana', 'empleado__estado'
    ).order_by('-fecha', 'empleado__nombre')

    contexto = {
        'asistencias_semana': asistencias_semana,
        'inicio_semana': inicio_semana,
        'fin_semana': fin_semana,
    }
    return render(request, 'core_nomina/asistencia_semanal.html', contexto)


@login_required
def registrar_empleado(request):
    if request.method == 'POST':
        nombre = request.POST.get('nombre')
        apellido = request.POST.get('apellido')
        curp = request.POST.get('curp')
        fecha_ingreso = request.POST.get('fecha_ingreso')
        puesto = request.POST.get('puesto')
        salario = request.POST.get('salario')
        no_empleado = request.POST.get('no_empleado')
        campana = request.POST.get('campana')
        turno = request.POST.get('turno')
        supervisor = request.POST.get('supervisor')
        dias_laborar = request.POST.get('dias_laborar')
        horas = request.POST.get('horas')
        hora_entrada = request.POST.get('hora_entrada')
        hora_salida = request.POST.get('hora_salida')

        if no_empleado and Empleado.objects.filter(no_empleado=no_empleado).exists():
            messages.error(request, f"El No. de Empleado '{no_empleado}' ya se encuentra registrado.")
            return render(request, 'core_nomina/registrar_empleado.html', {'datos': request.POST})

        if curp:
            curp = curp.upper().strip()
            if Empleado.objects.filter(curp=curp).exists():
                messages.error(request, f"La CURP '{curp}' ya pertenece a un colaborador registrado.")
                return render(request, 'core_nomina/registrar_empleado.html', {'datos': request.POST})

        try:
            Empleado.objects.create(
                nombre=nombre,
                apellido=apellido,
                curp=curp,
                fecha_ingreso=fecha_ingreso,
                puesto=puesto,
                no_empleado=no_empleado,
                campana=campana,
                turno=turno,
                supervisor=supervisor,
                dias_laborar=dias_laborar,
                horas=horas,
                hora_entrada=hora_entrada,
                hora_salida=hora_salida,
                salario=salario,
                estado='A'
            )
            messages.success(request, "¡Empleado registrado correctamente!")
            return redirect('lista_empleados')
        except Exception as e:
            messages.error(request, f"Ocurrió un error al guardar: {e}")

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
    empleado = Empleado.objects.only(
        'id', 'nombre', 'apellido', 'curp', 'fecha_ingreso', 'puesto', 
        'salario', 'estado', 'no_empleado', 'campana', 'turno', 
        'supervisor', 'dias_laborar', 'horas', 'hora_entrada', 'hora_salida'
    ).get(id=empleado_id)
    
    if request.method == 'POST':
        nombre_post = request.POST.get('nombre')
        apellido_post = request.POST.get('apellido')
        curp_post = request.POST.get('curp')
        no_empleado_post = request.POST.get('no_empleado')

        if no_empleado_post and Empleado.objects.filter(no_empleado=no_empleado_post).exclude(id=empleado_id).exists():
            messages.error(request, f"El No. de Empleado '{no_empleado_post}' ya lo tiene otro colaborador.")
            return render(request, 'core_nomina/editar_empleado.html', {'empleado': empleado})

        if curp_post:
            curp_post = curp_post.upper().strip()
            if Empleado.objects.filter(curp=curp_post).exclude(id=empleado_id).exists():
                messages.error(request, f"La CURP '{curp_post}' ya pertenece a otro colaborador registrado.")
                return render(request, 'core_nomina/editar_empleado.html', {'empleado': empleado})

        empleado.nombre = nombre_post
        empleado.apellido = apellido_post
        empleado.curp = curp_post
        empleado.no_empleado = no_empleado_post
        empleado.fecha_ingreso = request.POST.get('fecha_ingreso')
        empleado.puesto = request.POST.get('puesto')
        empleado.salario = request.POST.get('salario')
        empleado.campana = request.POST.get('campana')
        empleado.turno = request.POST.get('turno')
        empleado.supervisor = request.POST.get('supervisor')
        empleado.dias_laborar = request.POST.get('dias_laborar')
        empleado.horas = request.POST.get('horas')
        empleado.hora_entrada = request.POST.get('hora_entrada')
        empleado.hora_salida = request.POST.get('hora_salida')
        empleado.estado = request.POST.get('estado', 'A')

        try:
            empleado.save()
            messages.success(request, f"¡Colaborador {empleado.nombre} actualizado con éxito!")
            return redirect('lista_empleados')
        except Exception as e:
            messages.error(request, f"Error al actualizar: {e}")
    
    return render(request, 'core_nomina/editar_empleado.html', {'empleado': empleado})


@require_POST
def eliminar_empleado(request, empleado_id):
    empleado = get_object_or_404(Empleado, id=empleado_id) 
    empleado.delete()
    return redirect('lista_empleados')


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

            df['ID de Usuario'] = pd.to_numeric(
                df['ID de Usuario'],
                errors='coerce'
            ).fillna(0).astype(int)

            df['fecha'] = pd.to_datetime(
                df['fecha'],
                errors='coerce'
            ).dt.date

            df["hora_limpia"] = df["Tiempo"].apply(
                lambda x: (
                    x.time() if hasattr(x, "time")
                    else x if isinstance(x, time)
                    else datetime.strptime(str(x), "%H:%M:%S").time()
                )
            )

            df_filtrado = df[
                (df["ID de Usuario"] > 0)
                & (df["hora_limpia"].notna())
                & (df["fecha"].notna())
            ]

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
            ids_omitidos = []

            for _, fila in agrupado.iterrows():
                id_excel = str(int(fila["ID de Usuario"])).strip()
                fecha_fila = fila["fecha"]
                h_entrada_real = fila["primer_checado"]
                h_salida_real = fila["ultimo_checado"]

                if h_entrada_real == h_salida_real:
                    h_salida_real = None

                empleado = Empleado.objects.filter(no_empleado__iexact=id_excel).first()

                if not empleado:
                    if id_excel not in ids_omitidos:
                        ids_omitidos.append(id_excel)
                    continue

                estado_calculado = "FI"

                if h_entrada_real:
                    if empleado.hora_entrada:
                        hora_limite = (
                            datetime.combine(
                                fecha_fila,
                                empleado.hora_entrada
                            ) + timedelta(minutes=15)
                        ).time()

                        if h_entrada_real > hora_limite:
                            estado_calculado = "RE"
                        else:
                            estado_calculado = "AS"
                    else:
                        estado_calculado = "AS"

                Asistencia.objects.update_or_create(
                    empleado=empleado,
                    fecha=fecha_fila,
                    defaults={
                        "hora_entrada": h_entrada_real,
                        "hora_salida": h_salida_real,
                        "estado": estado_calculado,
                    },
                )
                registros_creados += 1

            if registros_creados > 0:
                if ids_omitidos:
                    messages.warning(
                        request,
                        f"Se importaron {registros_creados} asistencias. "
                        f"Los siguientes IDs no existen: {', '.join(ids_omitidos)}"
                    )
                else:
                    messages.success(
                        request,
                        f"Se importaron correctamente {registros_creados} asistencias."
                    )
            else:
                messages.error(
                    request,
                    "No se registró ninguna asistencia. Revisa que los números de empleado del Excel existan en el sistema."
                )

        except Exception as e:
            messages.error(
                request,
                f"Error al procesar el archivo: {e}"
            )

    return redirect("dashboard")
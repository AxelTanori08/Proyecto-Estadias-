import csv
from datetime import datetime
from decimal import Decimal
from django.db import transaction
from django.db.models import Sum
from .models import Empleado, Asistencia, PeriodoNomina, ReciboNomina, DetalleNomina

def procesar_asistencia_y_nomina(periodo_id):
    try:
        periodo = PeriodoNomina.objects.get(id=periodo_id, procesado=False)
        if not periodo.archivo_checador:
            return "Error: No se ha subido ningún archivo de chequeos."
    except PeriodoNomina.DoesNotExist:
        return "El periodo no existe o ya fue procesado."

    with transaction.atomic():
        path_archivo = periodo.archivo_checador.path
        
        with open(path_archivo, mode='r', encoding='utf-8') as archivo_csv:
            lector = csv.DictReader(archivo_csv)
            
            for fila in lector:
                try:
                    empleado = Empleado.objects.get(id=fila['empleado_id'], estado='A')
                    fecha_chequeo = datetime.strptime(fila['fecha'], '%Y-%m-%d').date()
                    
                    if periodo.fecha_inicio <= fecha_chequeo <= periodo.fecha_fin:
                        formato_hora = '%H:%M:%S'
                        entrada = datetime.strptime(fila['entrada'], formato_hora).time()
                        salida = datetime.strptime(fila['salida'], formato_hora).time()
                        
                        dt_entrada = datetime.combine(fecha_chequeo, entrada)
                        dt_salida = datetime.combine(fecha_chequeo, salida)
                        horas_trabajadas = (dt_salida - dt_entrada).total_seconds() / 3600
                        
                        horas_extra = Decimal('0.00')
                        if horas_trabajadas > 8:
                            horas_extra = Decimal(str(horas_trabajadas - 8))

                        Asistencia.objects.update_or_create(
                            empleado=empleado,
                            fecha=fecha_chequeo,
                            defaults={
                                'hora_entrada': entrada,
                                'hora_salida': salida,
                                'estado': 'AS',
                                'horas_extra': horas_extra
                            }
                        )
                except (Empleado.DoesNotExist, ValueError, KeyError):
                    continue

        # --- CÁLCULO DE NÓMINA CORREGIDO ---
        empleados = Empleado.objects.filter(estado='A')
        for empleado in empleados:
            asistencias = Asistencia.objects.filter(
                empleado=empleado, fecha__range=[periodo.fecha_inicio, periodo.fecha_fin]
            )
            
            dias_asistidos = asistencias.filter(estado__in=['AS', 'RE']).count()
            if dias_asistidos == 0:
                continue
                
            total_horas_extra = asistencias.aggregate(Sum('horas_extra'))['horas_extra__sum'] or Decimal('0.00')

            # CORREGIDO: Como ya no hay modelo Puesto, asignamos una tarifa base manual 
            # Puedes ajustar el valor de 'salario_diario' según las reglas de tu negocio.
            salario_diario = empleado.salario_diario # <-- ¡Ahora lee el salario real de cada quien!
            
            sueldo_base = salario_diario * dias_asistidos
            valor_hora = salario_diario / Decimal('8.00')
            monto_horas_extra = total_horas_extra * (valor_hora * Decimal('2.00'))
            
            percepciones = [
                {'concepto': 'Sueldo Base', 'monto': sueldo_base},
                {'concepto': 'Horas Extra', 'monto': monto_horas_extra}
            ]
            deducciones = [
                {'concepto': 'Retención IMSS', 'monto': sueldo_base * Decimal('0.025')},
                {'concepto': 'Retención ISR', 'monto': sueldo_base * Decimal('0.10')}
            ]
            
            total_p = sum(p['monto'] for p in percepciones)
            total_d = sum(d['monto'] for d in deducciones)
            
            recibo = ReciboNomina.objects.create(
                empleado=empleado, periodo=periodo, dias_trabajados=dias_asistidos,
                total_percepciones=total_p, total_deducciones=total_d, neto_a_pagar=total_p - total_d
            )
            
            for p in percepciones:
                if p['monto'] > 0: 
                    DetalleNomina.objects.create(recibo=recibo, concepto=p['concepto'], tipo='P', monto=p['monto'])
            for d in deducciones:
                if d['monto'] > 0: 
                    DetalleNomina.objects.create(recibo=recibo, concepto=d['concepto'], tipo='D', monto=d['monto'])

        periodo.procesado = True
        periodo.save()
        
    return "Archivo de huellas procesado y nóminas generadas exitosamente."
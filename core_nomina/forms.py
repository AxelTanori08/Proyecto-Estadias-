from django import forms
from django.core.exceptions import ValidationError
from .models import Empleado

class EmpleadoForm(forms.ModelForm):
    class Meta:
        model = Empleado
        fields = [
            'nombre', 'apellido', 'no_empleado', 'curp', 
            'fecha_ingreso', 'puesto', 'salario', 'campana', 
            'turno', 'hora_entrada', 'hora_salida', 'supervisor'
        ]
        # ... conserva tus widgets o estilos de Tailwind que ya tengas ...

    # VALIDACIÓN PARA EL NO. DE EMPLEADO
    def clean_no_empleado(self):
        no_empleado = self.cleaned_data.get('no_empleado')
        
        # Comprobamos si ya existe en la base de datos (excluyendo el empleado actual si es edición)
        if Empleado.objects.filter(no_empleado=no_empleado).exclude(pk=self.instance.pk).exists():
            raise ValidationError(f"El No. de Empleado '{no_empleado}' ya se encuentra registrado en el sistema.")
            
        return no_empleado

    # VALIDACIÓN PARA LA CURP
    def clean_curp(self):
        curp = self.cleaned_data.get('curp')
        if curp:
            curp = curp.upper() # Opcional: Forzar a mayúsculas para evitar errores de tipeo
            
        # Comprobamos si ya existe en la base de datos
        if Empleado.objects.filter(curp=curp).exclude(pk=self.instance.pk).exists():
            raise ValidationError(f"La CURP '{curp}' ya pertenece a un colaborador registrado.")
            
        return curp
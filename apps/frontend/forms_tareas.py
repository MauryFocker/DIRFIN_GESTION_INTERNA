import calendar
import re
from datetime import date, datetime, timedelta

from django import forms

from apps.tareas.models import HorarioTarea, Tarea
from apps.trabajadores.models import Trabajador

from .permisos import secciones_permitidas

CTRL = {"class": "form-control"}
SEL = {"class": "form-select"}


def _hora(txt):
    try:
        return datetime.strptime(txt, "%H:%M").time()
    except ValueError:
        raise forms.ValidationError(f"«{txt}» no es una hora válida (use HH:MM, ej. 08:30).")


class TareaForm(forms.ModelForm):
    horarios = forms.CharField(
        required=False, label="Horarios de revisión", widget=forms.TextInput(attrs={**CTRL, "placeholder": "08:00, 11:00, 14:00, 17:00"}),
        help_text="Horas del día en que hay que revisar la tarea, separadas por coma. Cada una queda como casilla marcable en la tarjeta.")
    rev_desde = forms.TimeField(required=False, label="Desde", widget=forms.TimeInput(attrs={**CTRL, "type": "time"}, format="%H:%M"))
    rev_hasta = forms.TimeField(required=False, label="Hasta", widget=forms.TimeInput(attrs={**CTRL, "type": "time"}, format="%H:%M"))
    rev_cada = forms.TypedChoiceField(
        required=False, coerce=int, empty_value=None, label="Cada", widget=forms.Select(attrs=SEL),
        choices=[("", "—")] + [(m, f"{m // 60} h" if m % 60 == 0 else f"{m} min") for m in (30, 60, 120, 180, 240, 360)])

    mensual = forms.BooleanField(
        required=False, label="Tarea Mensual", widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
        help_text="En vez de aparecer todos los días, se asigna una vez al mes en el día que elijas.")
    fecha_mensual = forms.DateField(
        required=False, label="Día en que se asigna", widget=forms.DateInput(attrs={**CTRL, "type": "date"}, format="%Y-%m-%d"),
        help_text="Se usa solo el día del mes (ej. el 15 → se asigna el 15 de cada mes; el 31 → el último día en meses más cortos).")

    class Meta:
        model = Tarea
        fields = ["titulo", "descripcion", "seccion", "prioridad", "hora_limite", "responsable_principal", "responsable_secundario", "activa"]
        widgets = {
            "titulo": forms.TextInput(attrs=CTRL),
            "descripcion": forms.Textarea(attrs={**CTRL, "rows": 3}),
            "seccion": forms.Select(attrs=SEL), "prioridad": forms.Select(attrs=SEL),
            "hora_limite": forms.TimeInput(attrs={**CTRL, "type": "time"}, format="%H:%M"),
            "activa": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "responsable_principal": forms.Select(attrs=SEL), "responsable_secundario": forms.Select(attrs=SEL),
        }
        labels = {"seccion": "Departamento (sección)"}
        help_texts = {"responsable_secundario": "Reemplaza al principal cuando este no está. Se mantienen cada día hasta que se cambien."}

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        secciones = secciones_permitidas(user)
        if self.instance.pk:  # edición: la sección no cambia (las tarjetas ya generadas pertenecen a ella)
            self.fields["seccion"].disabled = True
            if self.instance.dia_mes:
                hoy = date.today()
                self.fields["mensual"].initial = True
                self.fields["fecha_mensual"].initial = hoy.replace(day=min(self.instance.dia_mes, calendar.monthrange(hoy.year, hoy.month)[1]))
            self.fields["horarios"].initial = ", ".join(f"{h:%H:%M}" for h in self.instance.horarios.values_list("hora", flat=True))
        else:
            del self.fields["activa"]
        self.fields["seccion"].queryset = secciones
        self.fields["seccion"].empty_label = None
        if secciones.count() == 1:
            self.fields["seccion"].initial = secciones.first()
        for campo in ("responsable_principal", "responsable_secundario"):
            self.fields[campo].queryset = Trabajador.en_secciones(secciones).filter(activo=True)
            self.fields[campo].empty_label = "Sin responsable"

    def clean(self):
        d = super().clean()
        horas = {_hora(x) for x in re.split(r"[,;\s]+", d.get("horarios") or "") if x} if not self.errors.get("horarios") else set()
        desde, hasta, cada = d.get("rev_desde"), d.get("rev_hasta"), d.get("rev_cada")
        if desde or hasta or cada:
            if not (desde and hasta and cada) or hasta < desde:
                raise forms.ValidationError("Para generar horarios indica Desde, Hasta (posterior) y Cada.")
            t = datetime.combine(datetime.today(), desde)
            while t.time() <= hasta and t.date() == datetime.today().date():
                horas.add(t.time())
                t += timedelta(minutes=cada)
        if d.get("mensual") and not d.get("fecha_mensual"):
            self.add_error("fecha_mensual", "Selecciona el día en el calendario.")
        d["_horas"] = sorted(h.replace(second=0, microsecond=0) for h in horas)
        return d

    def save(self, commit=True):
        tarea = super().save(commit=False)
        if not tarea.pk:
            tarea.creada_por = self.user
        d = self.cleaned_data
        tarea.dia_mes = d["fecha_mensual"].day if d.get("mensual") and d.get("fecha_mensual") else None
        tarea.save()
        horas = self.cleaned_data["_horas"]
        tarea.horarios.exclude(hora__in=horas).delete()
        tiene = set(tarea.horarios.values_list("hora", flat=True))
        HorarioTarea.objects.bulk_create([HorarioTarea(tarea=tarea, hora=h) for h in horas if h not in tiene])
        return tarea


class FiltroHistorialForm(forms.Form):
    desde = forms.DateField(required=False, label="Desde", widget=forms.DateInput(attrs={**CTRL, "type": "date"}, format="%Y-%m-%d"))
    hasta = forms.DateField(required=False, label="Hasta", widget=forms.DateInput(attrs={**CTRL, "type": "date"}, format="%Y-%m-%d"))
    tarea = forms.ModelChoiceField(Tarea.objects.none(), required=False, empty_label="Todas", widget=forms.Select(attrs=SEL))

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.secciones = secciones_permitidas(user)
        self.fields["tarea"].queryset = Tarea.objects.filter(seccion__in=self.secciones)

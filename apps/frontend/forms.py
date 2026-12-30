import re
from datetime import date, timedelta

from django import forms
from django.db import transaction
from django.db.models import Count, Q

from apps.parametros.models import CategoriaTicket, Entidad, EstadoTicket, Grado, Modulo, Seccion, SubCategoria, Unidad
from django.core.exceptions import ValidationError

from apps.tickets.models import AdjuntoTicket, HistorialTicket, Ticket
from apps.trabajadores.models import Trabajador

from . import periodos
from .permisos import es_global, perfil, puede_administrar_tickets, secciones_permitidas


def etiquetar_categorias(campo, user):
    """Operadores ven solo el nombre; Jefe DAI/administrador ven 'Sección - Nombre'."""
    campo.label_from_instance = (lambda c: f"{c.seccion.nombre} - {c.nombre}") if es_global(user) else (lambda c: c.nombre)

CTRL = {"class": "form-control"}
SEL = {"class": "form-select"}
FECHA = forms.DateInput(attrs={"class": "form-control", "type": "date"}, format="%Y-%m-%d")


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleFileInput(attrs={"class": "d-none", "multiple": True}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        limpiar = super().clean
        if isinstance(data, (list, tuple)):
            return [limpiar(d, initial) for d in data if d]
        return [limpiar(data, initial)] if data else []


class CategoriaSelect(forms.Select):
    """Agrega data-extra a cada opción para mostrar/ocultar campos en el formulario."""
    extras = {}
    secciones = {}

    def create_option(self, name, value, *args, **kwargs):
        opt = super().create_option(name, value, *args, **kwargs)
        clave = str(getattr(value, "value", value))
        opt["attrs"]["data-extra"] = self.extras.get(clave, "")
        opt["attrs"]["data-seccion"] = self.secciones.get(clave, "")
        return opt


class TicketForm(forms.ModelForm):
    archivos = MultipleFileField(required=False, label="Documentos de respaldo")
    finalizado = forms.BooleanField(
        required=False, label="Crear como finalizado",
        help_text="Marcar si el requerimiento ya fue resuelto: el ticket queda terminado de inmediato. "
                  "Si no, ingresa a la bandeja como «Creado» para que un administrador lo asigne.",
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
    )

    class Meta:
        model = Ticket
        fields = ["unidad", "entidad", "categoria", "subcategoria", "modulo", "nombre_programa", "asignado_a", "prioridad", "grado_solicitante", "solicitante", "descripcion", "observacion"]
        widgets = {
            "unidad": forms.Select(attrs=SEL), "entidad": forms.Select(attrs=SEL),
            "modulo": forms.Select(attrs=SEL), "subcategoria": forms.Select(attrs=SEL), "nombre_programa": forms.TextInput(attrs=CTRL),
            "solicitante": forms.TextInput(attrs={**CTRL, "placeholder": "Nombre del solicitante"}),
            "grado_solicitante": forms.Select(attrs=SEL),
            "descripcion": forms.Textarea(attrs={**CTRL, "rows": 4}),
            "observacion": forms.Textarea(attrs={**CTRL, "rows": 3}),
        }
        labels = {"grado_solicitante": "Grado", "subcategoria": "Sub-categoría (tipo de trabajo)", "unidad": "Unidad solicitante", "entidad": "Fuente de Financiamiento", "observacion": "Observación"}

    def __init__(self, *args, user, cierre=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        cats = CategoriaTicket.objects.filter(activa=True, seccion__in=secciones_permitidas(user, cierre)).select_related("seccion")
        widget = CategoriaSelect(attrs=SEL)
        widget.extras = {str(c.pk): c.dato_extra for c in cats}
        widget.secciones = {str(c.pk): c.seccion_id for c in cats}
        self.fields["categoria"] = forms.ModelChoiceField(cats, widget=widget, label="Categoría")
        etiquetar_categorias(self.fields["categoria"], user)
        if cierre:  # las sub-categorías (tipo de trabajo) solo aplican a Contabilidad
            self.fields["subcategoria"].queryset = SubCategoria.objects.filter(activa=True, seccion__in=secciones_permitidas(user, cierre))
            self.fields["subcategoria"].required = True
            self.fields["subcategoria"].empty_label = "Seleccione…"
        else:
            del self.fields["subcategoria"]
        if puede_administrar_tickets(user):  # solo el administrador puede crear el ticket ya asignado
            self.trabajadores = list(
                Trabajador.en_secciones(secciones_permitidas(user, cierre)).filter(activo=True)
                .annotate(abiertos=Count("tickets", filter=~Q(tickets__estado__tipo_estado=EstadoTicket.TERMINADO), distinct=True))
                .order_by("nombre"))
            for t in self.trabajadores:
                t.sec = ",".join(map(str, sorted(t.secciones_ids)))
            self.fields["asignado_a"].queryset = Trabajador.en_secciones(secciones_permitidas(user, cierre)).filter(activo=True)
            self.fields["asignado_a"].widget = forms.RadioSelect()
            self.fields["asignado_a"].required = False
            self.fields["prioridad"] = forms.ChoiceField(choices=Ticket.PRIORIDADES, initial=Ticket.MEDIA, required=False, label="Importancia", widget=forms.Select(attrs=SEL))
        else:
            del self.fields["asignado_a"], self.fields["prioridad"]
        self.fields["grado_solicitante"].queryset = Grado.objects.filter(activo=True)
        self.fields["grado_solicitante"].required = True  # en la BD es opcional por los tickets antiguos
        self.fields["grado_solicitante"].empty_label = "Grado…"
        self.fields["unidad"].queryset = Unidad.objects.filter(activa=True)
        self.fields["entidad"].queryset = Entidad.objects.filter(activa=True)
        self.fields["modulo"].queryset = Modulo.objects.filter(activo=True)
        self.fields["modulo"].required = cierre  # en Contabilidad siempre se indica el módulo
        self.fields["entidad"].required = False  # la fuente de financiamiento es opcional en ambas secciones
        for campo in ("unidad", "entidad", "categoria", "modulo"):
            self.fields[campo].empty_label = "Seleccione…"

    def clean_archivos(self):
        for f in self.cleaned_data["archivos"]:
            AdjuntoTicket(archivo=f).full_clean(exclude=["ticket", "subido_por"])
        return self.cleaned_data["archivos"]

    @transaction.atomic
    def save(self, commit=True):
        ticket = super().save(commit=False)
        ticket._usuario = self.user
        if self.cleaned_data["finalizado"]:
            ticket.estado = EstadoTicket.objects.get(tipo_estado=EstadoTicket.TERMINADO)
            p = perfil(self.user)
            if not ticket.asignado_a_id and p and ticket.categoria.seccion_id in p.secciones_ids:
                ticket.asignado_a = p
            ticket._obs_historial = "Creado como finalizado."
        elif ticket.asignado_a_id:  # creado con asignación: nace en estado Asignado
            ticket.estado = EstadoTicket.objects.get(tipo_estado=EstadoTicket.ASIGNADO)
            ticket._obs_historial = "Creado con asignación."
        if ticket.asignado_a_id and not ticket.prioridad:
            ticket.prioridad = Ticket.MEDIA
        ticket.save()
        for f in self.cleaned_data["archivos"]:
            AdjuntoTicket.objects.create(ticket=ticket, archivo=f, descripcion=f.name[:200], subido_por=self.user)
        return ticket


class AsignarForm(forms.Form):
    """Asigna (o reasigna) un ticket y fija su importancia. Solo administradores de departamento."""
    asignado_a = forms.ModelChoiceField(Trabajador.objects.none(), label="Asignar a", empty_label="Seleccione…", widget=forms.Select(attrs=SEL))
    prioridad = forms.ChoiceField(choices=Ticket.PRIORIDADES, label="Importancia", widget=forms.Select(attrs=SEL), initial=Ticket.MEDIA)
    observacion = forms.CharField(required=False, label="Observación", widget=forms.Textarea(attrs={**CTRL, "rows": 2}))

    def __init__(self, *args, ticket, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.ticket, self.user = ticket, user
        self.fields["asignado_a"].queryset = Trabajador.en_secciones([ticket.seccion_id]).filter(activo=True)
        if ticket.prioridad:
            self.fields["prioridad"].initial = ticket.prioridad
        if ticket.asignado_a_id:
            self.fields["asignado_a"].initial = ticket.asignado_a_id

    def clean(self):
        if self.ticket.estado.tipo_estado == EstadoTicket.TERMINADO:
            raise forms.ValidationError("El ticket está terminado: reábrelo antes de asignarlo.")
        return super().clean()

    @transaction.atomic
    def save(self):
        t, d = self.ticket, self.cleaned_data
        t.asignado_a, t.prioridad = d["asignado_a"], d["prioridad"]
        if t.estado.tipo_estado in (EstadoTicket.CREADO, EstadoTicket.REABIERTO):
            t.estado = EstadoTicket.objects.get(tipo_estado=EstadoTicket.ASIGNADO)
        t._usuario, t._obs_historial = self.user, d["observacion"]
        t.save()
        return t


class AnexarForm(forms.Form):
    """Crea un ticket anexo en otra sección, heredando los datos del ticket de origen (trazabilidad)."""
    categoria = forms.ModelChoiceField(CategoriaTicket.objects.none(), label="Anexar a (sección - categoría)", empty_label="Seleccione…", widget=forms.Select(attrs=SEL))
    descripcion = forms.CharField(label="Trabajo que se solicita a esa sección", widget=forms.Textarea(attrs={**CTRL, "rows": 3}))
    nombre_programa = forms.CharField(required=False, max_length=100, label="Programa / reporte (si la categoría lo pide)", widget=forms.TextInput(attrs=CTRL))

    def __init__(self, *args, ticket, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.ticket, self.user = ticket, user
        cats = CategoriaTicket.objects.filter(activa=True, seccion__activa=True).exclude(seccion_id=ticket.seccion_id).select_related("seccion")
        self.fields["categoria"].queryset = cats
        self.fields["categoria"].label_from_instance = lambda c: f"{c.seccion.nombre} - {c.nombre}"

    def clean(self):
        d = super().clean()
        if self.ticket.estado.tipo_estado == EstadoTicket.TERMINADO:
            raise forms.ValidationError("El ticket está terminado: no se puede anexar.")
        if d.get("categoria"):
            self.anexo = Ticket(
                unidad=self.ticket.unidad, entidad=self.ticket.entidad, categoria=d["categoria"], origen=self.ticket,
                modulo=self.ticket.modulo, nombre_programa=d.get("nombre_programa", ""), grado_solicitante=self.ticket.grado_solicitante,
                solicitante=self.ticket.solicitante, descripcion=d.get("descripcion", ""),
            )
            try:
                self.anexo.clean()
            except ValidationError as e:
                raise forms.ValidationError(e.messages)
        return d

    @transaction.atomic
    def save(self):
        a, t = self.anexo, self.ticket
        a._usuario, a._obs_historial = self.user, f"Anexado desde {t.codigo} ({t.seccion})."
        a.save()
        HistorialTicket.objects.create(
            ticket=t, estado_anterior=t.estado, estado_nuevo=t.estado, asignado_a=t.asignado_a, usuario=self.user,
            observacion=f"Anexado a {a.seccion}: ticket {a.codigo}.")
        return a


class ReabrirForm(forms.Form):
    """Reingresa (reabre) un ticket terminado; el motivo queda en la trazabilidad."""
    observacion = forms.CharField(label="Motivo del reingreso", widget=forms.Textarea(attrs={**CTRL, "rows": 3}))

    def __init__(self, *args, ticket, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.ticket, self.user = ticket, user

    def clean(self):
        if self.ticket.estado.tipo_estado != EstadoTicket.TERMINADO:
            raise forms.ValidationError("Solo se pueden reingresar tickets terminados.")
        return super().clean()

    @transaction.atomic
    def save(self):
        t = self.ticket
        t.estado = EstadoTicket.objects.get(tipo_estado=EstadoTicket.REABIERTO)
        t._usuario, t._obs_historial = self.user, self.cleaned_data["observacion"]
        t.save()
        return t


class _Base(forms.Form):
    def __init__(self, *args, user, cierre=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.secciones = secciones_permitidas(user, cierre)
        if es_global(user) and not cierre:
            self.fields["seccion"] = forms.ModelChoiceField(
                self.secciones, required=False, empty_label="Ambas secciones", label="Sección", widget=forms.Select(attrs=SEL))
        self.fields["categoria"].queryset = CategoriaTicket.objects.filter(seccion__in=self.secciones).select_related("seccion")
        etiquetar_categorias(self.fields["categoria"], user)


class FiltroTicketsForm(_Base):
    q = forms.CharField(required=False, label="Buscar", widget=forms.TextInput(attrs={**CTRL, "placeholder": "N°, solicitante, descripción, programa…"}))
    estado = forms.ModelChoiceField(EstadoTicket.objects.all(), required=False, empty_label="Todos", widget=forms.Select(attrs=SEL))
    categoria = forms.ModelChoiceField(CategoriaTicket.objects.none(), required=False, empty_label="Todas", widget=forms.Select(attrs=SEL))
    unidad = forms.ModelChoiceField(Unidad.objects.all(), required=False, empty_label="Todas", widget=forms.Select(attrs=SEL))
    entidad = forms.ModelChoiceField(Entidad.objects.all(), required=False, empty_label="Todas", label="Fuente de Financiamiento", widget=forms.Select(attrs=SEL))
    asignado_a = forms.ModelChoiceField(Trabajador.objects.none(), required=False, empty_label="Todos", label="Asignado a", widget=forms.Select(attrs=SEL))
    desde = forms.DateField(required=False, widget=FECHA, label="Creado desde")
    hasta = forms.DateField(required=False, widget=FECHA, label="Creado hasta")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["asignado_a"].queryset = Trabajador.en_secciones(self.secciones)

    def filtrar(self, qs):
        if not self.is_valid():
            return qs
        d = self.cleaned_data
        if d.get("q"):
            q = d["q"].strip()
            from django.db.models import Q
            cond = Q(solicitante__icontains=q) | Q(grado_solicitante__abreviacion__icontains=q) | Q(descripcion__icontains=q) | Q(nombre_programa__icontains=q) | Q(observacion__icontains=q)
            m = re.fullmatch(r"([A-Za-z]{1,4})-?(\d+)", q.lstrip("#"))
            if m:  # BD-012 / bd012
                cond |= Q(seccion__codigo__iexact=m[1], numero=int(m[2]))
            elif q.lstrip("#").isdigit():
                cond |= Q(numero=int(q.lstrip("#")))
            qs = qs.filter(cond)
        for campo in ("estado", "categoria", "unidad", "entidad", "asignado_a", "seccion"):
            if d.get(campo):
                qs = qs.filter(**{campo: d[campo]})
        if d.get("desde"):
            qs = qs.filter(creado_en__gte=periodos.a_datetime(d["desde"]))
        if d.get("hasta"):
            qs = qs.filter(creado_en__lt=periodos.a_datetime(d["hasta"] + timedelta(days=1)))
        return qs


class FiltroGraficasForm(_Base):
    desde = forms.DateField(required=False, widget=FECHA, label="Desde")
    hasta = forms.DateField(required=False, widget=FECHA, label="Hasta")
    categoria = forms.ModelChoiceField(CategoriaTicket.objects.none(), required=False, empty_label="Todas (general)", widget=forms.Select(attrs=SEL))

    def rango(self):
        """(desde, hasta_exclusivo) por defecto: últimos 12 meses."""
        hoy = date.today()
        d = self.cleaned_data.get("desde") if self.is_valid() else None
        h = self.cleaned_data.get("hasta") if self.is_valid() else None
        if not d:
            d = periodos._mes(hoy.year, hoy.month - 11)
        return d, (h + timedelta(days=1)) if h else hoy + timedelta(days=1)

    def filtrar(self, qs):
        desde, hasta = self.rango()
        qs = qs.filter(creado_en__gte=periodos.a_datetime(desde), creado_en__lt=periodos.a_datetime(hasta))
        if self.is_valid():
            if self.cleaned_data.get("seccion"):
                qs = qs.filter(seccion=self.cleaned_data["seccion"])
            if self.cleaned_data.get("categoria"):
                qs = qs.filter(categoria=self.cleaned_data["categoria"])
        return qs


class ReporteForm(forms.Form):
    CONTENIDOS = [
        ("resumen", "Indicadores generales"),
        ("estado", "Tickets por estado"),
        ("categoria", "Tickets por categoría"),
        ("unidad", "Tickets por unidad solicitante"),
        ("trabajador", "Carga por trabajador"),
        ("evolucion", "Evolución en el tiempo"),
        ("listado", "Listado detallado de tickets"),
    ]
    tipo = forms.ChoiceField(choices=periodos.TIPOS, label="Tipo de reporte", widget=forms.Select(attrs=SEL), initial="mensual")
    referencia = forms.DateField(widget=FECHA, label="Fecha dentro del período", initial=date.today,
                                 help_text="Se reporta la semana, mes, trimestre, semestre o año que contiene esta fecha.")
    alcance = forms.ChoiceField(label="Departamento", widget=forms.RadioSelect(attrs={"class": "form-check-input"}), initial="ambas")
    incluir = forms.MultipleChoiceField(
        choices=CONTENIDOS, label="Contenido del reporte", widget=forms.CheckboxSelectMultiple(attrs={"class": "form-check-input"}),
        initial=[c for c, _ in CONTENIDOS],
    )

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.secciones = list(secciones_permitidas(user))
        opciones = [(str(s.pk), f"Solo {s.nombre}") for s in self.secciones]
        if len(self.secciones) > 1:
            opciones.append(("ambas", "Ambas (consolidado + detalle por sección)"))
        else:
            self.fields["alcance"].initial = str(self.secciones[0].pk) if self.secciones else ""
        self.fields["alcance"].choices = opciones

    def secciones_elegidas(self):
        a = self.cleaned_data["alcance"]
        return self.secciones if a == "ambas" else [s for s in self.secciones if str(s.pk) == a]

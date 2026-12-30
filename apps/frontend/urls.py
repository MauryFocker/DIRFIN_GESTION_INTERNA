from django.contrib.auth import views as auth_views
from django.urls import path

from . import views
from .forms_cuenta import LoginForm

app_name = "frontend"
urlpatterns = [
    path("login/", auth_views.LoginView.as_view(template_name="frontend/login.html", authentication_form=LoginForm, redirect_authenticated_user=True), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("cuenta/", views.CuentaView.as_view(), name="cuenta"),
    path("cuenta/password/", views.CambiarPasswordView.as_view(), name="cambiar_password"),
    path("", views.BandejaView.as_view(), name="bandeja"),
    path("tickets/nuevo/", views.TicketNuevoView.as_view(), name="nuevo"),
    path("tickets/<int:pk>/", views.TicketDetalleView.as_view(), name="detalle"),
    path("tickets/<int:pk>/asignar/", views.TicketAsignarView.as_view(), name="asignar"),
    path("tickets/<int:pk>/anexar/", views.TicketAnexarView.as_view(), name="anexar"),
    path("tickets/<int:pk>/reabrir/", views.TicketReabrirView.as_view(), name="reabrir"),
    path("notificaciones/", views.HistorialNotificacionesView.as_view(), name="notificaciones"),
    path("notificaciones/contador/", views.ContadorView.as_view(), name="notif_contador"),
    path("notificaciones/panel/", views.PanelView.as_view(), name="notif_panel"),
    path("notificaciones/leer/", views.LeerView.as_view(), name="notif_leer"),
    path("tareas/", views.TableroView.as_view(), name="tablero"),
    path("tareas/nueva/", views.TareaNuevaView.as_view(), name="tarea_nueva"),
    path("tareas/<int:pk>/editar/", views.TareaEditarView.as_view(), name="tarea_editar"),
    path("tareas/<int:pk>/eliminar/", views.TareaEliminarView.as_view(), name="tarea_eliminar"),
    path("tareas/historial/", views.HistorialTareasView.as_view(), name="tareas_historial"),
    path("tareas/ejecucion/<int:pk>/", views.DetalleEjecucionView.as_view(), name="ejecucion_detalle"),
    path("tareas/ejecucion/<int:pk>/mover/", views.MoverTareaView.as_view(), name="ejecucion_mover"),
    path("tareas/revision/<int:pk>/marcar/", views.MarcarRevisionView.as_view(), name="revision_marcar"),
    path("graficas/", views.GraficasView.as_view(), name="graficas"),
    path("cierre-contable/", views.CierreBandejaView.as_view(), name="cierre_bandeja"),
    path("cierre-contable/nuevo/", views.CierreTicketNuevoView.as_view(), name="cierre_nuevo"),
    path("cierre-contable/graficas/", views.CierreGraficasView.as_view(), name="cierre_graficas"),
    path("archivos/", views.AnalizadorView.as_view(), name="archivos"),
    path("archivos/reglas/agregar/", views.AgregarReglaView.as_view(), name="regla_agregar"),
    path("archivos/reglas/<int:pk>/eliminar/", views.EliminarReglaView.as_view(), name="regla_eliminar"),
    path("archivos/version/<int:pk>/corregir/", views.CorregirView.as_view(), name="archivo_corregir"),
    path("archivos/historial/", views.HistorialView.as_view(), name="archivos_historial"),
    path("archivos/<int:pk>/", views.DetalleArchivoView.as_view(), name="archivo_detalle"),
    path("archivos/<int:pk>/renombrar/", views.RenombrarView.as_view(), name="archivo_renombrar"),
    path("archivos/<int:pk>/reemplazar/", views.ReemplazarView.as_view(), name="archivo_reemplazar"),
    path("archivos/version/<int:pk>/restaurar/", views.RestaurarView.as_view(), name="archivo_restaurar"),
    path("archivos/version/<int:pk>/descargar/", views.DescargarView.as_view(), name="archivo_descargar"),
    path("reportes/", views.ReportesView.as_view(), name="reportes"),
    path("reportes/pdf/", views.ReportePDFView.as_view(), name="reporte_pdf"),
]

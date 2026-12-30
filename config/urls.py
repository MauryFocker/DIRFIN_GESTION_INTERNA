from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("parametros/", include("apps.parametros.urls")),
    path("trabajadores/", include("apps.trabajadores.urls")),
    path("tickets/", include("apps.tickets.urls")),
    path("", include("apps.frontend.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

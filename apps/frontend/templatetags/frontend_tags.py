from django import template

register = template.Library()


@register.filter
def texto_sobre(color):
    """Blanco u oscuro según la luminosidad del fondo (#RRGGBB)."""
    try:
        r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    except (ValueError, TypeError, IndexError):
        return "#fff"
    return "#041E42" if (0.299 * r + 0.587 * g + 0.114 * b) > 160 else "#fff"


@register.simple_tag(takes_context=True)
def qs_sin_pagina(context, **extra):
    """Querystring actual sin 'page', para los enlaces de paginación."""
    q = context["request"].GET.copy()
    q.pop("page", None)
    for k, v in extra.items():
        q[k] = v
    return q.urlencode()

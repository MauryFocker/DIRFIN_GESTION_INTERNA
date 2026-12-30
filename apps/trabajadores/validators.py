import re

from django.core.exceptions import ValidationError

# 9 caracteres: 9 dígitos, o 8 dígitos y una K (dígito verificador), mayúscula o minúscula.
RUT_RE = re.compile(r"^(\d{9}|\d{8}[kK])$")


class NueveDigitosValidator:
    """Contraseña: 9 caracteres (dígitos; el último puede ser K) y no trivial (puede ser igual al RUT)."""

    def validate(self, password, user=None):
        if not RUT_RE.match(password):
            raise ValidationError("La contraseña debe tener 9 caracteres: solo dígitos, salvo el último que puede ser K.", code="nueve_digitos")
        if len(set(password.upper())) == 1 or password in ("123456789", "987654321"):
            raise ValidationError("La contraseña es demasiado simple (dígitos repetidos o consecutivos).", code="trivial")

    def get_help_text(self):
        return "Debe tener 9 caracteres: dígitos, y el último puede ser K. No puede ser simple (repetidos o consecutivos)."

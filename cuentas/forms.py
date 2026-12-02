from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.forms import AuthenticationForm

from .models import Tienda, Usuario

MAX_INTENTOS = 3
MINUTOS_DE_BLOQUEO = 15


class LoginForm(AuthenticationForm):
    """Ingreso con usuario y contraseña. Tres fallos bloquean el acceso 15 minutos."""

    error_messages = {
        **AuthenticationForm.error_messages,
        "invalid_login": "Usuario o contraseña incorrectos.",
        "inactive": "Esta cuenta está inactiva.",
        "bloqueado": "Acceso bloqueado por demasiados intentos. "
        "Inténtalo de nuevo en %(minutos)s minuto(s).",
        "tienda_baja": "La tienda de este usuario está dada de baja.",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "Usuario o correo"
        self.fields["username"].help_text = "Escribe tu nombre de usuario o correo."
        self.fields["password"].label = "Contraseña"
        self.fields["password"].help_text = "Mínimo 8 caracteres, con letras y números."
        for campo in self.fields.values():
            campo.widget.attrs.setdefault("class", "form-control")

    def _error_bloqueado(self, usuario):
        return forms.ValidationError(
            self.error_messages["bloqueado"],
            code="bloqueado",
            params={"minutos": usuario.minutos_de_bloqueo()},
        )

    def clean(self):
        username = self.cleaned_data.get("username")
        password = self.cleaned_data.get("password")
        if username is None or not password:
            return self.cleaned_data

        # 1. Si está bloqueado, ni siquiera se revisa la contraseña.
        usuario = Usuario.objects.filter(username__iexact=username).first()
        if usuario is not None and usuario.esta_bloqueado():
            raise self._error_bloqueado(usuario)

        # 2. Contraseña incorrecta: se cuenta el fallo; al tercero, se bloquea.
        self.user_cache = authenticate(self.request, username=username, password=password)
        if self.user_cache is None:
            if usuario is not None:
                usuario.registrar_fallo(MAX_INTENTOS, MINUTOS_DE_BLOQUEO)
                if usuario.esta_bloqueado():
                    raise self._error_bloqueado(usuario)
            # El mismo mensaje para usuario o contraseña: no revela qué usuarios existen.
            raise self.get_invalid_login_error()

        # 3. Contraseña correcta: se valida la tienda y se reinicia el contador.
        self.confirm_login_allowed(self.user_cache)
        self.user_cache.limpiar_fallos()
        return self.cleaned_data

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if user.tienda is not None and user.tienda.estado == Tienda.Estado.BAJA:
            raise forms.ValidationError(
                self.error_messages["tienda_baja"], code="tienda_baja"
            )

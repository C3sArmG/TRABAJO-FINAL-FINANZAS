from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.validators import UnicodeUsernameValidator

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


def estilo_bootstrap(form):
    """Clases de Bootstrap para los campos de un formulario (t7)."""
    for campo in form.fields.values():
        widget = campo.widget
        if isinstance(widget, forms.CheckboxInput):
            clase = "form-check-input"
        elif isinstance(widget, forms.Select):
            clase = "form-select"
        else:
            clase = "form-control"
        widget.attrs.setdefault("class", clase)


class TiendaForm(forms.ModelForm):
    """Datos de la tienda (alta y edición). El estado se cambia con la baja."""

    class Meta:
        model = Tienda
        fields = ["ruc", "nombre_comercial", "giro", "direccion"]
        labels = {"direccion": "Dirección de la tienda"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        estilo_bootstrap(self)


class AdministradorTiendaForm(forms.Form):
    """Credenciales del administrador del negocio que se crea con la tienda."""

    username = forms.CharField(
        label="Usuario del administrador",
        max_length=50,
        help_text="Con este usuario el dueño ingresa a su negocio. Letras, números y @ . + - _",
    )
    password1 = forms.CharField(
        label="Contraseña",
        widget=forms.PasswordInput,
        help_text="Mínimo 8 caracteres, con letras y números.",
    )
    password2 = forms.CharField(
        label="Repite la contraseña",
        widget=forms.PasswordInput,
        help_text="Escríbela igual que arriba.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        estilo_bootstrap(self)

    def clean_username(self):
        username = self.cleaned_data["username"]
        UnicodeUsernameValidator()(username)
        if Usuario.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("Ya existe un usuario con ese nombre.")
        return username

    def clean(self):
        datos = super().clean()
        clave, repetida = datos.get("password1"), datos.get("password2")
        if clave and repetida and clave != repetida:
            self.add_error("password2", "Las contraseñas no coinciden.")
        elif clave:
            usuario = Usuario(username=datos.get("username", ""), rol=Usuario.Rol.ADMIN_NEGOCIO)
            try:
                validate_password(clave, usuario)
            except forms.ValidationError as error:
                self.add_error("password1", error)
        return datos

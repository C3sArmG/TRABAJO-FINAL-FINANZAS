"""Registro de operaciones. Lo usan todas las tareas que escriben datos."""
from .models import Auditoria

_CAMPOS_SECRETOS = ("password", "contrasena", "contraseña", "clave", "token")


def _limpiar(datos):
    """Nunca se guardan contraseñas ni claves en la bitácora."""
    if not isinstance(datos, dict):
        return datos
    return {
        k: _limpiar(v)
        for k, v in datos.items()
        if not any(secreto in str(k).lower() for secreto in _CAMPOS_SECRETOS)
    }


def registrar(usuario, tabla, operacion, id_registro=None, antes=None, despues=None):
    """Guarda una fila de auditoría.

    `operacion` es una de Auditoria.Operacion (LOGIN, INSERT, UPDATE, DELETE,
    CONSULTA). `antes` y `despues` son diccionarios con los datos del registro.
    """
    if usuario is not None and not getattr(usuario, "is_authenticated", False):
        usuario = None
    return Auditoria.objects.create(
        usuario=usuario,
        tabla=tabla,
        operacion=operacion,
        id_registro=id_registro,
        datos_anteriores=_limpiar(antes),
        datos_nuevos=_limpiar(despues),
    )

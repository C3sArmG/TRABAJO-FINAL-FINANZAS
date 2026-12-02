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


def instantanea(objeto, campos):
    """Valores de `campos` de un objeto como texto, para `antes` y `despues`.

    Las claves foráneas van como su id (`tienda` -> `tienda_id`); los archivos,
    como su nombre; None, como texto vacío. Así la bitácora se puede leer y
    comparar sin depender del modelo.
    """
    datos = {}
    for campo in campos:
        id_foraneo = f"{campo}_id"
        valor = getattr(objeto, id_foraneo) if hasattr(objeto, id_foraneo) else getattr(objeto, campo)
        if hasattr(valor, "name"):  # FieldFile
            valor = valor.name or ""
        datos[campo] = "" if valor is None else str(valor)
    return datos

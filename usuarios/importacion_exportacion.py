import io

import pandas as pd
from django.contrib.auth import get_user_model
from django.db import transaction

from convenios.models import CategoriaConvenio

from .models import EmpresaExterna, PerfilUsuario

User = get_user_model()


COLUMNAS_IMPORTACION = [
    "username", "email", "password",
    "nombre", "apellidos", "dni_nie", "telefono", "direccion",
    "tipo", "rol", "empresa_externa_cif", "categoria_convenio",
    "fecha_alta", "horas_semanales_contrato", "horas_anuales_override",
]


def generar_plantilla_importacion_personal():
    """
    Genera un archivo Excel en memoria con las cabeceras esperadas y una
    fila de ejemplo, para que administración pueda rellenarlo y subirlo.
    """
    ejemplo = {
        "username": "jperez",
        "email": "jperez@empresa.com",
        "password": "CambiarEnPrimerAcceso123",
        "nombre": "Juan",
        "apellidos": "Pérez García",
        "dni_nie": "12345678A",
        "telefono": "600111222",
        "direccion": "Calle Mayor 1, Valencia",
        "tipo": "interno",
        "rol": "trabajador",
        "empresa_externa_cif": "",
        "categoria_convenio": "Oficial 1ª",
        "fecha_alta": "2024-01-15",
        "horas_semanales_contrato": 40,
        "horas_anuales_override": "",
    }
    df = pd.DataFrame([ejemplo], columns=COLUMNAS_IMPORTACION)

    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Personal")
    buffer.seek(0)
    return buffer


def importar_personal_desde_excel(archivo):
    """
    Importa altas masivas de personal desde un archivo Excel con las
    columnas de COLUMNAS_IMPORTACION.

    Devuelve un dict con:
        - creados: lista de usernames creados correctamente
        - errores: lista de dicts {fila, error}

    Cada fila se procesa en su propia transacción: un error en una fila
    no afecta a las demás.
    """
    df = pd.read_excel(archivo, dtype=str).fillna("")

    columnas_faltantes = set(COLUMNAS_IMPORTACION) - set(df.columns)
    if columnas_faltantes:
        return {
            "creados": [],
            "errores": [{
                "fila": 0,
                "error": f"Faltan columnas obligatorias: {', '.join(sorted(columnas_faltantes))}",
            }],
        }

    creados = []
    errores = []

    for idx, fila in df.iterrows():
        numero_fila = idx + 2  # +1 por índice 0-based, +1 por la cabecera

        try:
            with transaction.atomic():
                _crear_perfil_desde_fila(fila)
            creados.append(fila["username"])
        except Exception as exc:
            errores.append({"fila": numero_fila, "error": str(exc)})

    return {"creados": creados, "errores": errores}


def _crear_perfil_desde_fila(fila):
    username = fila["username"].strip()
    email = fila["email"].strip()
    dni_nie = fila["dni_nie"].strip()

    if not username or not email or not dni_nie:
        raise ValueError("username, email y dni_nie son obligatorios")

    if User.objects.filter(username=username).exists():
        raise ValueError(f"Ya existe un usuario con username '{username}'")
    if User.objects.filter(email__iexact=email).exists():
        raise ValueError(f"Ya existe un usuario con email '{email}'")
    if PerfilUsuario.objects.filter(dni_nie=dni_nie).exists():
        raise ValueError(f"Ya existe un perfil con DNI/NIE '{dni_nie}'")

    tipo = fila["tipo"].strip().lower()
    if tipo not in PerfilUsuario.TipoTrabajador.values:
        raise ValueError(f"Tipo inválido: '{tipo}' (debe ser 'interno' o 'externo')")

    rol = (fila["rol"].strip().lower() or PerfilUsuario.RolSistema.TRABAJADOR)
    if rol not in PerfilUsuario.RolSistema.values:
        raise ValueError(f"Rol inválido: '{rol}'")

    empresa_externa = None
    cif = fila.get("empresa_externa_cif", "").strip()
    if tipo == PerfilUsuario.TipoTrabajador.EXTERNO:
        if not cif:
            raise ValueError("empresa_externa_cif es obligatorio para trabajadores externos")
        try:
            empresa_externa = EmpresaExterna.objects.get(cif=cif)
        except EmpresaExterna.DoesNotExist:
            raise ValueError(f"No existe ninguna empresa externa con CIF '{cif}'")

    categoria_convenio = None
    nombre_categoria = fila.get("categoria_convenio", "").strip()
    if nombre_categoria:
        categoria_convenio = CategoriaConvenio.objects.filter(
            nombre__iexact=nombre_categoria
        ).first()
        if categoria_convenio is None:
            raise ValueError(f"No existe ninguna categoría de convenio llamada '{nombre_categoria}'")

    fecha_alta_raw = fila["fecha_alta"].strip()
    if not fecha_alta_raw:
        raise ValueError("fecha_alta es obligatoria")
    fecha_alta = pd.to_datetime(fecha_alta_raw).date()

    horas_semanales = fila.get("horas_semanales_contrato", "").strip() or "40"
    horas_anuales_override = fila.get("horas_anuales_override", "").strip() or None

    password = fila.get("password", "").strip() or User.objects.make_random_password()

    user = User.objects.create_user(
        username=username,
        email=email,
        password=password,
        must_change_password=True,
    )

    PerfilUsuario.objects.create(
        user=user,
        nombre=fila["nombre"].strip(),
        apellidos=fila["apellidos"].strip(),
        dni_nie=dni_nie,
        telefono=fila.get("telefono", "").strip(),
        direccion=fila.get("direccion", "").strip(),
        tipo=tipo,
        rol=rol,
        empresa_externa=empresa_externa,
        categoria_convenio=categoria_convenio,
        fecha_alta=fecha_alta,
        horas_semanales_contrato=horas_semanales,
        horas_anuales_override=horas_anuales_override,
    )


def exportar_personal_a_excel(queryset):
    """
    Exporta un queryset de PerfilUsuario a un archivo Excel en memoria,
    con una columna por cada campo relevante de gestión de personal.
    """
    filas = []
    for perfil in queryset.select_related("user", "empresa_externa", "categoria_convenio"):
        filas.append({
            "ID": perfil.id,
            "Usuario": perfil.user.username,
            "Email": perfil.user.email,
            "Nombre": perfil.nombre,
            "Apellidos": perfil.apellidos,
            "DNI/NIE": perfil.dni_nie,
            "Teléfono": perfil.telefono,
            "Tipo": perfil.get_tipo_display(),
            "Rol": perfil.get_rol_display(),
            "Empresa externa": perfil.empresa_externa.nombre if perfil.empresa_externa else "",
            "Categoría convenio": perfil.categoria_convenio.nombre if perfil.categoria_convenio else "",
            "Horas anuales convenio": perfil.horas_anuales_convenio,
            "Horas semanales contrato": perfil.horas_semanales_contrato,
            "Fecha alta": perfil.fecha_alta,
            "Fecha baja": perfil.fecha_baja,
            "Bloqueado": "Sí" if perfil.bloqueado else "No",
            "Motivo bloqueo": perfil.motivo_bloqueo,
        })

    df = pd.DataFrame(filas)

    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Personal")
        _autoajustar_columnas(writer.sheets["Personal"], df)
    buffer.seek(0)
    return buffer


def _autoajustar_columnas(worksheet, df):
    """
    Ajusta el ancho de las columnas de una hoja openpyxl al contenido,
    con un máximo razonable para no generar columnas excesivamente anchas.
    """
    for i, columna in enumerate(df.columns, start=1):
        longitud_max = max(
            [len(str(columna))] + [len(str(v)) for v in df[columna].astype(str)]
        )
        worksheet.column_dimensions[worksheet.cell(row=1, column=i).column_letter].width = min(
            longitud_max + 2, 40
        )

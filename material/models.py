from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class CategoriaMaterial(models.Model):
    """
    Categoría de material, derivada del prefijo de referencia interna
    habitual en inventarios de producción (AV, AU, COM, ILUM, RED...).
    Se crea/usa de forma flexible; no es obligatorio categorizar todo.
    """
    nombre = models.CharField(max_length=80, unique=True)

    class Meta:
        verbose_name = "Categoría de material"
        verbose_name_plural = "Categorías de material"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class Material(models.Model):
    """
    Ítem de inventario propio de la empresa (cámaras, micros, cables,
    switches de red, etc.). La cantidad real es la que físicamente se
    posee; la cantidad pronosticada permite reflejar compras o bajas
    en curso sin alterar todavía el disponible real.
    """
    nombre = models.TextField()
    referencia_interna = models.CharField(max_length=255, blank=True)
    categoria = models.ForeignKey(
        CategoriaMaterial, on_delete=models.SET_NULL, null=True, blank=True, related_name="materiales"
    )
    unidad_medida = models.CharField(max_length=30, default="Unidades")

    cantidad_real = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    cantidad_pronosticada = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    precio_venta = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    coste = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    favorito = models.BooleanField(default=False)
    activo = models.BooleanField(default=True)

    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Material"
        verbose_name_plural = "Material"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre

    @property
    def cantidad_disponible_ahora(self):
        """
        Cantidad real menos lo ya asignado a eventos futuros/en curso
        que se solapan con el momento actual (sin contar lo ya cubierto
        con alquiler, que no consume stock propio).
        """
        from django.utils import timezone

        asignado = AsignacionMaterial.objects.filter(
            material=self,
            evento__fecha_fin__gte=timezone.now(),
            cubierto_con_alquiler=False,
        ).aggregate(total=models.Sum("cantidad"))["total"] or 0
        return self.cantidad_real - asignado


class ProveedorAlquiler(models.Model):
    """
    Proveedor externo de alquiler de material. Se registra la primera
    vez que se necesita alquilar algo y queda disponible para que el
    sistema lo recuerde y lo sugiera en futuras ocasiones que falte
    ese mismo material.
    """
    nombre = models.CharField(max_length=150)
    contacto_nombre = models.CharField(max_length=150, blank=True)
    telefono = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    notas = models.TextField(blank=True)
    activo = models.BooleanField(default=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Proveedor de alquiler"
        verbose_name_plural = "Proveedores de alquiler"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class ProveedorHabitualMaterial(models.Model):
    """
    Recuerda de qué proveedor se suele alquilar un material concreto
    cuando no hay suficiente en stock propio. Permite que el sistema
    sugiera automáticamente "la última vez este material se alquiló
    de X" en lugar de empezar de cero cada vez.
    """
    material = models.ForeignKey(Material, on_delete=models.CASCADE, related_name="proveedores_habituales")
    proveedor = models.ForeignKey(ProveedorAlquiler, on_delete=models.CASCADE, related_name="materiales_habituales")
    precio_alquiler_referencia = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    notas = models.CharField(max_length=255, blank=True)
    ultima_vez_usado = models.DateField(null=True, blank=True)

    class Meta:
        verbose_name = "Proveedor habitual de material"
        verbose_name_plural = "Proveedores habituales de material"
        unique_together = ("material", "proveedor")
        ordering = ["-ultima_vez_usado"]

    def __str__(self):
        return f"{self.material} -> {self.proveedor}"


class AsignacionMaterial(models.Model):
    """
    Material asignado a un evento concreto, con la cantidad necesaria.
    Si la cantidad supera lo disponible en stock propio para esas
    fechas, se marca cubierto_con_alquiler=True y se vincula el
    proveedor usado, dejando constancia para previsión futura.
    """
    evento = models.ForeignKey(
        "calendario.EventoTrabajo", on_delete=models.CASCADE, related_name="material_asignado"
    )
    material = models.ForeignKey(Material, on_delete=models.CASCADE, related_name="asignaciones_evento")
    cantidad = models.DecimalField(max_digits=10, decimal_places=2)

    cubierto_con_alquiler = models.BooleanField(default=False)
    proveedor_alquiler = models.ForeignKey(
        ProveedorAlquiler, on_delete=models.SET_NULL, null=True, blank=True, related_name="alquileres_evento"
    )
    coste_alquiler = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    notas = models.CharField(max_length=255, blank=True)

    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Material asignado a evento"
        verbose_name_plural = "Material asignado a eventos"
        unique_together = ("evento", "material")
        ordering = ["material__nombre"]

    def __str__(self):
        return f"{self.material} x{self.cantidad} en {self.evento}"

    def clean(self):
        if self.cantidad <= 0:
            raise ValidationError("La cantidad debe ser mayor que cero.")
        if self.cubierto_con_alquiler and not self.proveedor_alquiler_id:
            raise ValidationError(
                "Si el material se cubre con alquiler, debes indicar el proveedor."
            )

from decimal import Decimal

from rest_framework import serializers

from .models import (
    AsignacionMaterial,
    CategoriaMaterial,
    Material,
    ProveedorAlquiler,
    ProveedorHabitualMaterial,
)


class CategoriaMaterialSerializer(serializers.ModelSerializer):
    class Meta:
        model = CategoriaMaterial
        fields = ["id", "nombre"]


class MaterialSerializer(serializers.ModelSerializer):
    categoria_nombre = serializers.CharField(source="categoria.nombre", read_only=True, default=None)
    cantidad_disponible_ahora = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model = Material
        fields = [
            "id", "nombre", "referencia_interna", "categoria", "categoria_nombre",
            "unidad_medida", "cantidad_real", "cantidad_pronosticada",
            "precio_venta", "coste", "favorito", "activo",
            "cantidad_disponible_ahora", "creado_en", "actualizado_en",
        ]
        read_only_fields = ["creado_en", "actualizado_en"]


class ProveedorAlquilerSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProveedorAlquiler
        fields = [
            "id", "nombre", "contacto_nombre", "telefono",
            "email", "notas", "activo", "creado_en",
        ]
        read_only_fields = ["creado_en"]


class ProveedorHabitualMaterialSerializer(serializers.ModelSerializer):
    proveedor_nombre = serializers.CharField(source="proveedor.nombre", read_only=True)
    material_nombre = serializers.CharField(source="material.nombre", read_only=True)

    class Meta:
        model = ProveedorHabitualMaterial
        fields = [
            "id", "material", "material_nombre", "proveedor", "proveedor_nombre",
            "precio_alquiler_referencia", "notas", "ultima_vez_usado",
        ]


class AsignacionMaterialSerializer(serializers.ModelSerializer):
    material_nombre = serializers.CharField(source="material.nombre", read_only=True)
    proveedor_alquiler_nombre = serializers.CharField(
        source="proveedor_alquiler.nombre", read_only=True, default=None
    )

    class Meta:
        model = AsignacionMaterial
        fields = [
            "id", "evento", "material", "material_nombre", "cantidad",
            "cubierto_con_alquiler", "proveedor_alquiler", "proveedor_alquiler_nombre",
            "coste_alquiler", "notas", "creado_por", "creado_en",
        ]
        read_only_fields = ["creado_por", "creado_en"]

    def validate(self, data):
        cantidad = data.get("cantidad") or getattr(self.instance, "cantidad", None)
        if cantidad is not None and cantidad <= 0:
            raise serializers.ValidationError({"cantidad": "Debe ser mayor que cero."})

        cubierto = data.get("cubierto_con_alquiler", getattr(self.instance, "cubierto_con_alquiler", False))
        proveedor = data.get("proveedor_alquiler", getattr(self.instance, "proveedor_alquiler", None))
        if cubierto and not proveedor:
            raise serializers.ValidationError(
                {"proveedor_alquiler": "Obligatorio si el material se cubre con alquiler."}
            )
        return data


class AsignarMaterialSerializer(serializers.Serializer):
    """
    Usado por la vista que asigna material a un evento comprobando
    disponibilidad: si no hay suficiente stock propio, devuelve el
    déficit y el proveedor sugerido en lugar de fallar directamente,
    para que el frontend pueda decidir cómo proceder (alquilar,
    reducir cantidad, etc.).
    """
    material = serializers.PrimaryKeyRelatedField(queryset=Material.objects.filter(activo=True))
    cantidad = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0.01"))
    confirmar_con_alquiler = serializers.BooleanField(default=False)
    proveedor_alquiler = serializers.PrimaryKeyRelatedField(
        queryset=ProveedorAlquiler.objects.filter(activo=True), required=False, allow_null=True
    )
    coste_alquiler = serializers.DecimalField(max_digits=10, decimal_places=2, required=False, allow_null=True)
    notas = serializers.CharField(required=False, allow_blank=True)

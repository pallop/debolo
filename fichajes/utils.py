from math import asin, cos, radians, sin, sqrt


def distancia_metros(lat1, lon1, lat2, lon2):
    """
    Distancia entre dos puntos geográficos usando la fórmula de
    Haversine. Devuelve la distancia en metros.
    """
    radio_tierra_m = 6371000

    lat1, lon1, lat2, lon2 = map(radians, [float(lat1), float(lon1), float(lat2), float(lon2)])

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    c = 2 * asin(sqrt(a))

    return radio_tierra_m * c


def fichaje_dentro_de_geozona(latitud, longitud, geozona):
    """
    Comprueba si un punto (latitud, longitud) está dentro del radio
    permitido de una GeoZona. Devuelve True si está dentro, o si no hay
    geozona/coordenadas que comprobar (en cuyo caso no se penaliza al
    trabajador por falta de configuración).
    """
    if geozona is None or latitud is None or longitud is None:
        return True

    distancia = distancia_metros(latitud, longitud, geozona.latitud, geozona.longitud)
    return distancia <= geozona.radio_metros

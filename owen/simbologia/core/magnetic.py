"""Declinación magnética con el Modelo Magnético Mundial WMM2025 (NOAA/NCEI y BGS, dominio público).

Sirve para las flechas de norte con declinación: el valor depende del lugar y de la fecha.
"""

import math
from datetime import date

EPOCH = 2025.0
#: Años en que el modelo es válido.
VALID = (2024.87, 2030.0)
# g, h y su cambio por año (nT) para n = 1..12 y m = 0..n, en ese orden: archivo WMM.COF del 13-nov-2024.
_COEFFICIENTS = """
-29351.8 0.0 12.0 0.0; -1410.8 4545.4 9.7 -21.5; -2556.6 0.0 -11.6 0.0; 2951.1 -3133.6 -5.2 -27.7; 1649.3 -815.1 -8.0 -12.1;
1361.0 0.0 -1.3 0.0; -2404.1 -56.6 -4.2 4.0; 1243.8 237.5 0.4 -0.3; 453.6 -549.5 -15.6 -4.1; 895.0 0.0 -1.6 0.0; 799.5 278.6 -2.4
-1.1; 55.7 -133.9 -6.0 4.1; -281.1 212.0 5.6 1.6; 12.1 -375.6 -7.0 -4.4; -233.2 0.0 0.6 0.0; 368.9 45.4 1.4 -0.5; 187.2 220.2 0.0
2.2; -138.7 -122.9 0.6 0.4; -142.0 43.0 2.2 1.7; 20.9 106.1 0.9 1.9; 64.4 0.0 -0.2 0.0; 63.8 -18.4 -0.4 0.3; 76.9 16.8 0.9 -1.6;
-115.7 48.8 1.2 -0.4; -40.9 -59.8 -0.9 0.9; 14.9 10.9 0.3 0.7; -60.7 72.7 0.9 0.9; 79.5 0.0 -0.0 0.0; -77.0 -48.9 -0.1 0.6; -8.8
-14.4 -0.1 0.5; 59.3 -1.0 0.5 -0.8; 15.8 23.4 -0.1 0.0; 2.5 -7.4 -0.8 -1.0; -11.1 -25.1 -0.8 0.6; 14.2 -2.3 0.8 -0.2; 23.2 0.0
-0.1 0.0; 10.8 7.1 0.2 -0.2; -17.5 -12.6 0.0 0.5; 2.0 11.4 0.5 -0.4; -21.7 -9.7 -0.1 0.4; 16.9 12.7 0.3 -0.5; 15.0 0.7 0.2 -0.6;
-16.8 -5.2 -0.0 0.3; 0.9 3.9 0.2 0.2; 4.6 0.0 -0.0 0.0; 7.8 -24.8 -0.1 -0.3; 3.0 12.2 0.1 0.3; -0.2 8.3 0.3 -0.3; -2.5 -3.3 -0.3
0.3; -13.1 -5.2 0.0 0.2; 2.4 7.2 0.3 -0.1; 8.6 -0.6 -0.1 -0.2; -8.7 0.8 0.1 0.4; -12.9 10.0 -0.1 0.1; -1.3 0.0 0.1 0.0; -6.4 3.3
0.0 0.0; 0.2 0.0 0.1 -0.0; 2.0 2.4 0.1 -0.2; -1.0 5.3 -0.0 0.1; -0.6 -9.1 -0.3 -0.1; -0.9 0.4 0.0 0.1; 1.5 -4.2 -0.1 0.0; 0.9 -3.8
-0.1 -0.1; -2.7 0.9 -0.0 0.2; -3.9 -9.1 -0.0 -0.0; 2.9 0.0 0.0 0.0; -1.5 0.0 -0.0 -0.0; -2.5 2.9 0.0 0.1; 2.4 -0.6 0.0 -0.0; -0.6
0.2 0.0 0.1; -0.1 0.5 -0.1 -0.0; -0.6 -0.3 0.0 -0.0; -0.1 -1.2 -0.0 0.1; 1.1 -1.7 -0.1 -0.0; -1.0 -2.9 -0.1 0.0; -0.2 -1.8 -0.1
0.0; 2.6 -2.3 -0.1 0.0; -2.0 0.0 0.0 0.0; -0.2 -1.3 0.0 -0.0; 0.3 0.7 -0.0 0.0; 1.2 1.0 -0.0 -0.1; -1.3 -1.4 -0.0 0.1; 0.6 -0.0
-0.0 -0.0; 0.6 0.6 0.1 -0.0; 0.5 -0.1 -0.0 -0.0; -0.1 0.8 0.0 0.0; -0.4 0.1 0.0 -0.0; -0.2 -1.0 -0.1 -0.0; -1.3 0.1 -0.0 0.0; -0.7
0.2 -0.1 -0.1
"""
_A, _B, _RADIUS = 6378.137, 6356.7523142, 6371.2  # elipsoide WGS84 y radio de referencia del modelo (km)


def _table():
    values = iter([float(v) for v in row.split()] for row in _COEFFICIENTS.replace("\n", " ").split(";"))
    return {(n, m): next(values) for n in range(1, 13) for m in range(n + 1)}


_TABLE = _table()


def decimal_year(day=None):
    day = day or date.today()
    start = date(day.year, 1, 1)
    return day.year + (day - start).days / ((date(day.year + 1, 1, 1) - start).days)


def declination(longitude, latitude, year=None):
    """Grados de declinación (este positivo) a nivel del mar, en grados WGS84 y año decimal."""
    year = decimal_year() if year is None else year
    lat, lon = math.radians(max(-89.999, min(89.999, latitude))), math.radians(longitude)
    # De latitud geodésica a geocéntrica.
    normal = _A * _A / math.hypot(_A * math.cos(lat), _B * math.sin(lat))
    x, z = normal * math.cos(lat), normal * (_B / _A) ** 2 * math.sin(lat)
    radius, inner = math.hypot(x, z), math.atan2(z, x)
    s, c = math.sin(inner), math.cos(inner)
    # Polinomios de Legendre de Schmidt P[n, m](sin) y su derivada respecto a la latitud.
    p, d = {(0, 0): 1.0}, {(0, 0): 0.0}
    north = east = down = 0.0
    for n in range(1, 13):
        for m in range(n + 1):
            if n == m:
                k = 1.0 if n == 1 else math.sqrt(1 - 1 / (2 * n))
                p[n, m] = k * c * p[n - 1, m - 1]
                d[n, m] = k * (c * d[n - 1, m - 1] - s * p[n - 1, m - 1])
            else:
                a, b = (2 * n - 1) / math.sqrt(n * n - m * m), math.sqrt(((n - 1) ** 2 - m * m) / (n * n - m * m))
                p[n, m] = a * s * p[n - 1, m] - b * p.get((n - 2, m), 0.0)
                d[n, m] = a * (s * d[n - 1, m] + c * p[n - 1, m]) - b * d.get((n - 2, m), 0.0)
            g, h, dg, dh = _TABLE[n, m]
            g, h = g + dg * (year - EPOCH), h + dh * (year - EPOCH)
            scale = (_RADIUS / radius) ** (n + 2)
            wave = g * math.cos(m * lon) + h * math.sin(m * lon)
            north -= scale * wave * d[n, m]
            east += scale * m * (g * math.sin(m * lon) - h * math.cos(m * lon)) * p[n, m] / c
            down -= scale * (n + 1) * wave * p[n, m]
    turn = inner - lat  # de vuelta a la vertical del elipsoide
    return math.degrees(math.atan2(east, north * math.cos(turn) - down * math.sin(turn)))


def annual_change(longitude, latitude, year=None):
    """Grados por año que cambia la declinación (este positivo)."""
    year = decimal_year() if year is None else year
    change = declination(longitude, latitude, year + 0.5) - declination(longitude, latitude, year - 0.5)
    return (change + 180) % 360 - 180

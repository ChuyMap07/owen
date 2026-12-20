"""Práctica local adaptativa. Sólo se conserva el nivel de cada tema."""
import json
import random

KEY = "practice/levels_v11"
TOPICS = {"scale": "Escala del mapa", "cells": "Superficie de ráster", "ndvi": "Cobertura de NDVI",
          "joins": "Uniones de tablas", "distance": "Distancias de buffer"}


def read(raw):
    try:
        data = json.loads(raw or "{}")
        if isinstance(data, dict):
            return {k: v for k, v in data.items() if k in TOPICS and type(v) is int and 0 <= v <= 3}
    except (TypeError, ValueError, RecursionError):
        pass
    return {}


def update(levels, topic, correct):
    delta = 1 if correct else -1
    return {**levels, topic: min(3, max(0, levels.get(topic, 0)+delta))}


def recommend(levels, previous=None):
    return min(TOPICS, key=lambda k: (levels.get(k, 0), k == previous))


def exercise(topic, level, rng=random):
    n = rng.randint(2, 8) * (level+1)
    if topic == "scale":
        scale = rng.choice([10000, 25000, 50000, 100000][:level+1])
        return ("En un mapa 1 a %d, ¿cuántos metros representan %d cm?", (scale, n),
                n*scale/100, "Multiplica los centímetros por el denominador y divide entre 100.")
    if topic == "cells":
        size = rng.choice([10, 20, 30, 60][:level+1])
        return ("Hay %d píxeles cuadrados de %d m de lado. ¿Cuántas hectáreas cubren?", (n*10, size),
                n*10*size**2/10000, "Multiplica el número de píxeles por el lado al cuadrado y divide entre 10 000.")
    if topic == "ndvi":
        total = (n+10)*10
        each = rng.randint(1, 6)*(level+1)
        return ("De %d píxeles, en tres fechas faltan %d en cada una, todos distintos. ¿Cuántos sirven para la tendencia?",
                (total, each), total-3*each, "Resta los tres grupos sin datos. Aquí los grupos no se superponen.")
    if topic == "joins":
        copies = level+2
        return ("Hay %d claves únicas. Cada una coincide con %d filas. ¿Cuántas filas genera la unión uno a muchos?",
                (n, copies), n*copies, "Cada coincidencia genera una fila. Comprueba las claves antes de sumar.")
    km = n/(1 if not level else 10 if level == 1 else 100)
    return ("Quieres un buffer de %g km. ¿Qué distancia en metros introduces?", (km,), km*1000,
            "Multiplica los kilómetros por 1000 y revisa el SRC antes de medir.")

"""Consultas de resumen de PostgreSQL. Sólo identificadores del catálogo y opciones fijas."""

OPS = {"count": "Contar registros", "group": "Contar por categoría",
       "stats": "Resumen numérico", "geometry": "Revisar geometrías"}
NUMERIC = {"int2", "int4", "int8", "smallint", "integer", "bigint", "decimal", "numeric", "float4", "float8",
           "double precision", "real", "serial", "bigserial"}
CATEGORIES = NUMERIC | {"text", "character", "varchar", "char", "bpchar", "character varying", "uuid",
                        "bool", "boolean", "date"}


def quote(name):
    if not isinstance(name, str) or not name or not name.isprintable() or len(name.encode("utf-8")) > 63:
        raise ValueError
    return '"' + name.replace('"', '""') + '"'


def choices(op, columns, geometry):
    if op == "geometry":
        return list(geometry)
    if op not in ("group", "stats"):
        return []
    allowed = NUMERIC if op == "stats" else CATEGORIES
    return [col for col, typ in columns.items() if typ.lower().split("(")[0].strip() in allowed]


def build(schema, table, columns, geometry, op, field=None):
    target = quote(schema) + "." + quote(table)
    if op == "count":
        return "SELECT COUNT(*) AS total\nFROM " + target  # nosec B608
    if op not in OPS or field not in choices(op, columns, geometry):
        raise ValueError
    col = quote(field)
    if op == "group":
        return (f"SELECT {col} AS categoria, COUNT(*) AS total\nFROM {target}\n"  # nosec B608
                "GROUP BY 1\nORDER BY 2 DESC, 1 ASC NULLS LAST\nLIMIT 25")
    if op == "stats":
        return (f"SELECT COUNT(*) AS total, COUNT(*) - COUNT({col}) AS nulos,\n"  # nosec B608
                f"       MIN({col}) AS minimo, MAX({col}) AS maximo,\n"
                f"       AVG({col}) AS media\nFROM {target}")
    return (f"SELECT ST_SRID({col}) AS srid, COUNT(*) AS total,\n"  # nosec B608
            f"       COUNT(*) FILTER (WHERE {col} IS NULL) AS nulas,\n"
            f"       COUNT(*) FILTER (WHERE ST_IsEmpty({col})) AS vacias,\n"
            f"       COUNT(*) FILTER (WHERE NOT ST_IsValid({col}, 0)) AS invalidas\n"
            f"FROM {target}\nGROUP BY 1\nORDER BY 2 DESC, 1 ASC NULLS LAST\nLIMIT 25")

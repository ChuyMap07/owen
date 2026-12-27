---
titulo: Carbono forestal
icono: layers
grupo: Estudios completos
resumen: De un inventario de árboles a biomasa, carbono y CO₂e, en Excel y en el mapa.
herramientas: forest_carbon
---
## Qué necesitas

Una capa o tabla con **un renglón por árbol**, con dos datos: su **diámetro** a 1.30 m, en centímetros, y la **clave de su parcela**. Si además tiene especie, altura, densidad de la madera o si está vivo o muerto, Owen lo usa.

## Pregunta directa

- `Calcula el carbono forestal de mis árboles, parcelas de 400 m², selva seca`
- `Calcula el carbono forestal, parcelas de radio 11.28 m, ecuación «0.084*D^2.475»`
- `Calcula el carbono forestal, parcelas de 1000 m², ecuación «Pinus: 0.084*D^2.475; otras: 0.1*D^2.4»`
- `Calcula el carbono forestal, parcelas de 400 m², selva húmeda, 1,250 ha`

Las ecuaciones de estos ejemplos muestran **cómo se escriben**. Usa la publicada para tus especies y tu región.

Si falta el tamaño de la parcela o la ecuación, Owen los pregunta. No los supone, porque cambian todo el resultado.

## Qué ecuación usa

- En **selva húmeda, subhúmeda o seca**, la de Chave y colaboradores (2014). Necesita altura y densidad de la madera.
- En **cualquier otro bosque**, la que tú escribas. **D** es el diámetro en cm, **H** la altura en m y **R** la densidad en g/cm³. El resultado debe salir en **kilos por árbol**.

Si faltan algunas alturas, Owen las estima con los árboles que sí la tienen y te dice cuántas fueron.

## Qué entrega

- Un **Excel** con cuatro hojas: Resumen, Parcelas, Árboles y Método. Todo va con fórmulas: si cambias una celda amarilla, se recalcula.
- Una capa con el carbono de cada **parcela** y, si tienes polígonos con los tipos de bosque, otra por **estrato** con su total.
- El **margen de error** del muestreo, al 95 %.

## Los cinco reservorios

El IPCC separa biomasa aérea, raíces, madera muerta, hojarasca y suelo. Owen dice cuáles incluyó y cuáles no.

- **Raíces:** se calculan si dices el tipo de bosque, con valores del IPCC para bosque natural de América.
- **Madera caída, hojarasca y suelo:** se leen de una capa de parcelas, en toneladas de carbono por hectárea. El dato debe estar en todas.
- **Parcelas sin árboles:** inclúyelas en esa capa. Si no aparecen, el carbono sale de más.

> El margen no incluye el error de las ecuaciones ni de las mediciones. Para un proyecto de bonos de carbono, además hay que seguir la metodología de quien lo certifica.

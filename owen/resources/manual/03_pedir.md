---
titulo: Cómo pedir las cosas
icono: send
grupo: Empezar
resumen: Escribir peticiones claras, revisar el plan, corregir y deshacer.
herramientas: list_layers, inspect_layer, find_features, undo_last_change, project_next_steps, suggest_next_tools, describe_tools
---
No hay comandos que aprender. Escribe como se lo dirías a una persona, en español, inglés, portugués o francés. Owen contesta en el idioma en que le escribas.

## Una buena petición

Di **qué quieres**, **sobre qué capa** y **los datos que importan**: distancia, campo, color o fecha.

| En vez de | Escribe |
|---|---|
| «haz un buffer» | `Haz un buffer de 500 m a las escuelas` |
| «ponle colores» | `Pinta los municipios por el campo POBTOT en 5 clases` |
| «descarga la carta» | `Descarga la carta F14B24` |

También puedes juntar varias cosas:

- `Descarga la carta F14B24 y carga las curvas de nivel y los ríos`

Si no dices la capa, Owen usa la que está activa en el panel de capas. Si hay varias posibles, pregunta.

## Revisar antes de aplicar

![Un plan esperando tu aprobación](img/plan.png)

Las consultas se contestan de inmediato. Cuando algo cambia tu proyecto aparece un plan con sus pasos:

- **Aplicar** lo ejecuta.
- **Cancelar** lo descarta sin tocar nada.

## Si Owen pregunta

Contesta con pocas palabras: «la segunda», «Colima», «5 km». Owen completa la petición anterior.

## Cambiar un detalle de lo último

No hace falta repetir toda la petición. Después de un buffer escribe **ahora de 1 km**; después de pintar una capa, **mejor de verde**; después de calcular una pendiente, **la quiero en porcentaje**; después de contar primarias, **¿y secundarias?**

Owen repite el último paso con ese cambio. Lo que ya había creado se queda: si no lo quieres, bórralo o pide **deshaz**.

## Corregir

| Quiero | Escribe |
|---|---|
| Quitar lo último que hizo | `Deshaz` |
| Repetir un paso que falló | `Reintenta` |
| Detenerlo | Pulsa Esc o el botón de detener |
| Saber qué sigue | `¿Qué puedo hacer con mi proyecto?` |
| Saber qué capas hay | `¿Qué capas tengo?` |

> Deshacer retira lo que Owen hizo en el proyecto. Los archivos que se descargaron o exportaron se quedan en su carpeta.

## Por qué a veces contesta al instante y a veces tarda

Las peticiones comunes las resuelven reglas, en segundos. Las demás las piensa el modelo de tu computadora, que puede tardar de unos segundos a un par de minutos según el equipo.

## Cuidado con los resultados

Owen se puede equivocar. Revisa el plan, mira el mapa y comprueba las cifras antes de usarlas en un trabajo importante.

- `Verifica el último resultado`

## Cálculos encadenados

Para comparar cambios porcentuales especifica la capa y los dos años. Owen busca un único par de columnas numéricas comparables, crea una copia, calcula el cambio y ordena las filas. Una base cero o nula queda fuera del cálculo. Comprueba los campos, la distancia y la unidad antes de confirmar.

También puedes combinar una condición de población con una distancia a otra capa. Owen filtra una copia de los puntos, crea un área de influencia disuelta y extrae los puntos interiores o exteriores. La aproximación poligonal del buffer puede afectar puntos muy cercanos al límite. Para una media de elevación por zona indica la capa de polígonos y el modelo de elevación.

En Acciones con la API 2, la primera consulta local prioriza un grupo pequeño de herramientas y busca referencias en la ayuda incluida. Tras un rechazo o una primera operación vuelve al catálogo amplio. La revisión del diseño avisa si se superponen los recuadros de textos, leyendas, escalas o flechas de norte. Comprueba esos avisos a la escala de salida.

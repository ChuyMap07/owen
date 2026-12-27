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
- `¿Qué significa SRC en QGIS?`

## Cálculos encadenados

Para comparar cambios porcentuales especifica la capa y los dos años. Owen busca un único par de columnas numéricas comparables, crea una copia, calcula el cambio y ordena las filas. Una base cero o nula queda fuera del cálculo. Comprueba los campos, la distancia y la unidad antes de confirmar.

Para una media de elevación por zona indica la capa de polígonos y el modelo de elevación.

### Combinar filtros, distancias y zonas

En **Acciones**, escribe el nombre completo de la capa de puntos y, si hace falta, añade los filtros numéricos. Después indica las distancias y las zonas. Une las condiciones con «y». Owen toma los puntos que quedan en cada paso y aplica el siguiente criterio a ese conjunto.

Por ejemplo, Caseríos tiene campos POBTOT y altura, Acequias y Veredas son líneas y Humedal es una capa de polígonos.

- `Extrae Caseríos con más de 150 habitantes y altura menor a 200 a menos de 500 m de Acequias`
- `¿Cuántos Caseríos con POBTOT > 150 y altura <= 200 hay a más de 0.5 km de Acequias?`
- `Lista Caseríos con altura menor a 200 a menos de 500 m de Acequias`
- `Extrae Caseríos con POBTOT > 150 y altura <= 200 dentro de Humedal y a menos de 500 m de Acequias y a más de 25 m de Veredas`
- `¿Cuántos Caseríos hay a menos de 500 m de Acequias y fuera de Humedal?`

Revisa el SRC y las unidades de cada campo. «Altura menor a 200» usa las unidades de la tabla. Para la distancia, usa metros o kilómetros sin separador de miles. «Más de» y «menos de» excluyen el límite. El área de influencia es un polígono aproximado y puede afectar puntos muy próximos al borde.

Para delimitar una zona, usa «dentro de» o «fuera de» y una capa de polígonos. Si un punto está justo sobre el borde de un polígono aislado, ambas condiciones lo excluyen. Esta regla combina condiciones con «y». Si quieres alternativas con «o», pide cada análisis por separado.

Puedes nombrar una zona guardada en la tabla. Si Escuelas contiene puntos y Estados contiene un polígono cuyo nombre es Colima, pregunta «¿Cuántas escuelas hay dentro de Colima?». Owen crea una copia temporal de ese polígono, extrae los puntos interiores y los cuenta. Si el nombre también aparece en Municipios, añade «de la capa Estados» o responde «Estados» cuando Owen pregunte. Para contar por separado en todos los estados, pide «¿Cuántas escuelas hay dentro de cada estado?».

También puedes preguntar «¿Qué escuelas con más de 100 alumnos quedan a más de 100 m de cualquier acequia?». Si tienes una sola capa llamada Acequias, Owen la usa como referencia, crea una capa con las escuelas que cumplen ambas condiciones y muestra hasta 50 resultados. Si el nombre es ambiguo, te pide que indiques la capa.

Puedes empezar por la distancia. Por ejemplo, pide «Crea un radio de 90 metros en Acequias y extrae los puntos de Escuelas que caen dentro». En el plan verás primero el área de influencia y después la extracción de puntos. Al unir las áreas superpuestas, cada escuela se cuenta una sola vez.

Owen solo identifica valores que pudo leer en las capas locales. Si la tabla es grande o falta el dato, comprueba el campo y el nombre de la zona. También puedes usar una capa que contenga únicamente el polígono de interés.

### Preparar un mapa del resultado

Con Localidades de puntos, Ríos de líneas y Zonas inundables de polígonos, prueba «Identifica las localidades con más de 500 habitantes que estén a menos de 2 km de Ríos, tengan pendientes inferiores al 15 %, estén fuera de Zonas inundables y genera un mapa para imprimir».

En este ejemplo, Localidades ya contiene POBTOT y pendiente_pct. La pendiente debe estar expresada en porcentaje. Owen reconoce los campos numéricos pendiente_pct, pendiente_porcentaje y pend_pct. Si falta esa información, comprueba las unidades antes de continuar. El plan crea un diseño con los puntos filtrados. Revisa la escala y el contenido del diseño antes de imprimir.

Al extraer, la última capa temporal contiene los puntos que cumplen todas las condiciones. Al contar o listar, la última capa intermedia muestra los puntos que cumplen los criterios espaciales y el chat aplica los filtros de la tabla. La lista muestra hasta 50 filas. Puedes deshacer las capas temporales una por una.

Después de completar la extracción con Acequias y Veredas, puedes escribir «Ahora a 510 m de Acequias». Owen vuelve a proponer el análisis completo y mantiene el límite de 25 m de Veredas, la zona y los filtros. Si solo escribes «Ahora a 510 m», te preguntará de qué capa se trata. Responde «Acequias» y revisa el plan antes de confirmar. El resultado anterior se conserva.

Si detienes el plan entre dos pasos, puedes revisar lo pendiente en el mismo chat. Owen reutiliza las capas temporales que ya creó. Comprueba las entradas y confirma para seguir. Si cambiaste el proyecto o falló una operación que pudo crear una capa, revisa el mapa y pide un plan nuevo.

### Herramientas del modelo

En Acciones con la API 2, la primera consulta local prioriza un grupo pequeño de herramientas y busca referencias en la ayuda incluida. Tras un rechazo o una primera operación vuelve al catálogo amplio. La revisión del diseño avisa si se superponen los recuadros de textos, leyendas, escalas o flechas de norte. Comprueba esos avisos a la escala de salida.

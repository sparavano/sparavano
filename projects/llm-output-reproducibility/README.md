# ¿Se puede reproducir lo que dijo un chatbot?

Segundo ejercicio de la serie **evidencia digital e inteligencia artificial**.

Artículo completo: [Le hice la misma pregunta veinte veces](https://santiagoparavano.substack.com/p/le-hice-la-misma-pregunta-veinte)
El primero fue [chatbot-evidence-preservation](../chatbot-evidence-preservation/README.md): cómo preservar una conversación con una IA.

## La pregunta

Una parte afirma en un expediente que un modelo de lenguaje "dijo X". La otra lo niega.
¿Puede un perito verificarlo repitiendo la misma pregunta al mismo modelo?

Este laboratorio mide cuánto cambian las respuestas de un modelo cuando se le hace **exactamente la misma pregunta** muchas veces, y separa dos niveles:

1. **El texto**: ¿la respuesta es idéntica, letra por letra (mismo hash SHA-256)?
2. **La conclusión**: aunque cambie la redacción, ¿la respuesta de fondo es la misma?

## Diseño

| Elemento | Valor |
|---|---|
| Prompts | 10, todos ficticios (`prompts.json`): 3 cerrados con respuesta única, 7 con margen de juicio |
| Modelos | `claude-haiku-5-5`, `claude-sonnet-5-6`, `claude-haiku-4-5-20251001`, `claude-sonnet-4-6` (`config.json`) |
| Condiciones | `temp0` (temperature = 0) y `default` (sin fijar temperature) |
| Repeticiones | 20 por celda |
| Total previsto | 10 × 4 × 2 × 20 = 1600 llamadas; las celdas que la API rechaza se registran una vez y se saltean |

Cada llamada es independiente: sin historial, sin prompt de sistema, sin herramientas.
Cada prompt pide terminar con una línea `RESPUESTA: <valor>`. Esa línea se extrae de forma mecánica, sin usar otro modelo como juez.

## Qué se mide

- **P(texto idéntico)**: probabilidad de que dos corridas del mismo prompt devuelvan el mismo texto exacto.
- **Similitud media**: parecido textual promedio entre pares de respuestas (0 a 1).
- **P(misma respuesta)**: probabilidad de que dos corridas coincidan en la línea final.
- **Distribución de respuestas** por prompt.

## Cómo correrlo

Requiere Python 3.9 o superior. No instala nada: usa solo la biblioteca estándar.

```
python run.py --name prueba --mock      # simulación sin API, para probar el flujo
python analyze.py --name prueba --mock

copy .env.example .env                  # pegar la clave de la API en .env
python run.py --name ronda1             # corrida real; se puede interrumpir y retomar con el mismo comando
python analyze.py --name ronda1
```

El reporte queda en `results/<corrida>/reporte.html`.

## Evidencia que se guarda

Por cada llamada: la respuesta cruda de la API (`raw/`), fecha y hora UTC, modelo pedido y modelo devuelto, identificador de la respuesta, hash del prompt y hash del texto (`runs.jsonl`). Al terminar se genera `SHA256SUMS.txt` con el hash de cada archivo de la corrida.

## Límites

- Mide modelos por API. Una aplicación de chat agrega prompt de sistema, memoria, herramientas y versiones que el usuario no controla: ahí la reproducción es más difícil, no más fácil.
- 20 repeticiones por celda dan una estimación, no una certeza.
- Una corrida es una foto de un día. No mide el cambio entre versiones de un modelo ni entre fechas.
- Los prompts son pocos y están en español. No se generaliza a cualquier consulta.
- Que un modelo repita una respuesta no prueba que la respuesta sea correcta.

## Resultados (ronda 1, 2 de enero de 2027)

1.400 respuestas válidas y 3 rechazos de la API, todo en `results/`.

**1. En los modelos actuales no se puede fijar la temperatura.** La API rechazó `temperature = 0` en `claude-haiku-5-5` y `claude-sonnet-5-6` con el error "`temperature` is deprecated for this model". Los dos modelos anteriores sí lo aceptaron. Quien quiera reproducir una salida de un modelo actual no tiene cómo pedirle que sea determinista.

**2. Con temperatura 0, los modelos que la admiten repitieron el texto exacto.** 400 de 400 respuestas: en cada uno de los 10 prompts, las 20 repeticiones dieron el mismo hash. Vale para una misma sesión de unos 20 minutos; no se midió entre días ni entre versiones.

**3. Con la configuración por defecto, el texto casi nunca se repite, pero la conclusión casi siempre sí.**

| Modelo (condición por defecto) | P(texto idéntico) | Similitud media | P(misma respuesta) | Prompts con más de una respuesta |
|---|---|---|---|---|
| claude-haiku-4-5-20251001 | 0,2% | 0,51 | 87% | 3 de 10 |
| claude-sonnet-4-6 | 1,5% | 0,61 | 96% | 1 de 10 |
| claude-haiku-5-5 (ronda 1b) | 0,7% | 0,57 | 94% | 2 de 10 |
| claude-sonnet-5-6 | 0,0% | 0,59 | 91% | 2 de 10 |

**4. La conclusión cambia donde el caso tiene margen de juicio.** En los tres prompts cerrados (año, plazo, monto) y en cuatro de los de juicio (P05, P08, P09, P10), los cuatro modelos dieron siempre la misma respuesta final. La variación se concentró en tres prompts:

- P04 (clasificar un correo): `claude-sonnet-5-6` respondió LEGITIMO 14 veces y DUDOSO 6; `claude-haiku-4-5` 13 y 7.
- P06 (nivel de riesgo): osciló entre 3 y 4 en tres modelos.
- P07 (qué priorizar): `claude-haiku-5-5` eligió B en 10 corridas y A en las otras 10.

Un detalle: en P06, `claude-haiku-4-5` respondió 5 las 20 veces con temperatura 0, un valor que no apareció ninguna vez en sus 20 corridas por defecto (3 o 4). Repetible no significa representativo.

### Lectura

- Repetir la pregunta **no sirve para verificar el texto** de una respuesta: con la configuración por defecto, la probabilidad de obtener el mismo texto fue de 0% a 1,5%.
- Repetirla **sí informa sobre la conclusión**, pero como distribución y no como confirmación: una sola repetición puede coincidir o no con la original cuando el caso es opinable.
- La prueba de lo que un chatbot dijo tiene que salir de la preservación del registro original, no de volver a preguntar.

### Nota de método

En la ronda 1, 19 de las 200 respuestas de `claude-haiku-5-5` se cortaron por el tope de 700 tokens de salida y quedaron sin línea final. Ese modelo se volvió a correr completo con tope de 2.000 (`ronda1b_haiku55_max2000`, 0 cortes) y la tabla usa esa corrida. Las 200 originales se conservan en `ronda1`. En los demás modelos no hubo cortes.

Los dos modelos actuales devuelven, además del texto, bloques de razonamiento interno (`thinking`): `claude-haiku-5-5` en todas sus respuestas y `claude-sonnet-5-6` en 107 de 200. Quedan guardados en `raw/`, pero todas las métricas se calculan solo sobre el texto visible de la respuesta.

El manifiesto `SHA256SUMS.txt` cubre la evidencia cruda (`raw/`, `runs.jsonl`, `meta.json`); el resumen y el reporte se generan después y se pueden rehacer con `analyze.py`.

## Alcance

- Todos los casos son ficticios. No se usaron datos personales ni información de terceros.
- Las llamadas se hicieron con una cuenta y una clave propias, dentro de los términos de uso de la API. La clave no forma parte del repositorio.
- No es asesoramiento legal ni un protocolo pericial.

---

Proyecto desarrollado con asistencia de IA (código, ejecución de las corridas y redacción), bajo la dirección y revisión del autor.

*Este repositorio expresa exclusivamente reflexiones personales realizadas desde una perspectiva académica y de divulgación. No representa la posición de ningún organismo o institución en la que el autor se desempeñe o haya desempeñado funciones. Su publicación se realiza en el marco de los deberes y principios previstos por la Ley 25.188 de Ética en el Ejercicio de la Función Pública.*

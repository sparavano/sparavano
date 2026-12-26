# ¿Cómo se prueba lo que dijo un chatbot?

Ejercicio académico de preservación de evidencia digital sobre una conversación propia con un asistente de IA. Compara dos caminos: una captura de pantalla y la exportación oficial de la plataforma, sellada con un hash y documentada en una cadena de custodia.

Artículo completo: [¿Cómo se prueba lo que dijo un chatbot?](https://santiagoparavano.substack.com/p/como-se-prueba-lo-que-dijo-un-chatbot)

![Dos recreaciones del mismo fragmento: una coincide con la exportación y la otra fue alterada](img/captura-real-y-alterada.png)

## La idea central

El hash SHA-256 prueba que un archivo no cambió desde que se le calculó la huella. No prueba que la conversación sea auténtica ni que lo que respondió la IA sea cierto. Para eso hace falta mostrar de dónde salió el archivo, quién lo descargó y con qué controles.

## Qué se hizo

1. Una conversación corta con Claude (10 mensajes), en cuenta propia.
2. Pedido de exportación de datos a la plataforma.
3. Descarga del archivo de conversaciones.
4. Hash SHA-256 del archivo antes de abrirlo.
5. Copia de trabajo con el mismo hash. El original no se tocó más.
6. Una versión alterada a propósito: se cambió "9–11 km" por "3–4 km".
7. Cotejo de las dos frases contra el archivo sellado.

## Resultados

| Prueba | Resultado |
|---|---|
| Frase real buscada en la exportación | Figura |
| Frase alterada buscada en la exportación | No figura |
| Hash de la copia de trabajo | Igual al del original |
| Hash del archivo alterado | Distinto |
| Hash de la imagen después de copiarla a la PC | Distinto: se le había agregado una etiqueta de procedencia (C2PA), aunque se veía igual |

Otros hallazgos:

- La exportación guarda más que la pantalla: la hora exacta de cada mensaje, las búsquedas que hizo el asistente y lo que leyó de su memoria sobre el usuario. Sirve para un peritaje y también puede exponer datos personales.
- Buscar una frase en el archivo crudo puede dar un falso negativo. Algunos caracteres, como la raya "–", están guardados como `\u2013`. Hay que interpretar el JSON antes de buscar.
- Una hora dicha de memoria (19:55) resultó imposible: el sistema ya había generado el archivo a las 19:53. Se corrigió con el correo de la plataforma (19:51) y el error quedó anotado.

## Archivos

| Archivo | Para qué sirve |
|---|---|
| `verificar_evidencia.py` | Calcula el hash de un archivo y busca una frase dentro de la exportación |
| `cadena-de-custodia-plantilla.txt` | Plantilla vacía para anotar cada paso |
| `cadena-de-custodia-ejemplo.txt` | La cadena de custodia del ejercicio, en versión pública |
| `img/captura-real-y-alterada.png` | Recreación gráfica de la comparación |

## Cómo usar el script

Necesita Python 3. No instala nada ni modifica archivos.

```
python verificar_evidencia.py hash conversations-000.zip
python verificar_evidencia.py buscar conversations-000.zip "frase a buscar"
```

Está probado con una exportación de Claude de diciembre de 2026, que trae un archivo `conversations.json` dentro del zip. Otras plataformas, u otras versiones, pueden usar un formato distinto.

## Qué no se publica

El zip de la exportación, su índice y los archivos de la conversación quedan fuera del repositorio. Contienen datos personales y enlaces de descarga. De esos archivos solo se publican los hashes.

## Límites

- Una sola conversación, de una sola plataforma, en cuenta y equipo propios. No se accedió a sistemas ni a datos de terceros.
- La descarga del archivo de conversaciones, los hashes, la versión alterada y la imagen se hicieron con asistencia de Claude. En un caso real, esa tarea debería quedar en manos de alguien independiente.
- No se comprobó si la plataforma conserva o entrega registros que permitan verificar una exportación desde afuera.
- No es asesoramiento legal ni un protocolo pericial.

---

*Este material expresa exclusivamente reflexiones personales realizadas desde una perspectiva académica y de divulgación. No representa la posición de ningún organismo o institución en la que el autor se desempeñe o haya desempeñado funciones. Su publicación se realiza en el marco de los deberes y principios previstos por la Ley 25.188 de Ética en el Ejercicio de la Función Pública.*

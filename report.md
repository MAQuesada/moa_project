# Accidentes de Madrid como stream con cambios reales

Trabajo final de Aprendizaje Online, grupo 4. Diciembre de 2026.

La Policía Municipal de Madrid registró 153646 accidentes de tráfico entre enero de 2019 y septiembre de 2026, y cada uno de ellos llega con una información que ya se conoce en el momento del aviso: la hora, el distrito, el tipo de accidente, el tiempo y los vehículos implicados. En este trabajo esos accidentes se tratan como un flujo de datos (*stream*), ordenados por fecha y hora, y se analizan con MOA (*Massive Online Analysis*), la plataforma de aprendizaje en línea de la Universidad de Waikato (Bifet et al., 2010), en su versión 2024.07.

El análisis se divide en tres partes. En primer lugar, se plantea una clasificación *prequential* con dos etiquetas: si el accidente tendrá víctimas y si tendrá algún fallecido o herido grave (KSI, por sus siglas en inglés, *killed or seriously injured*). En segundo lugar, se estudia la detección de cambios, tomando el confinamiento de 2020 como cambio brusco y la bajada lenta de la tasa de víctimas como cambio gradual. Finalmente, se aplican los algoritmos de agrupamiento CluStream y DenStream a las coordenadas de cada accidente, a fin de localizar las zonas donde se concentran los accidentes y de seguir cómo cambian esas zonas con el tiempo.

En la Sección 1 se describen el proceso seguido y los modelos empleados, y en la Sección 2 los datos y su preparación. Posteriormente, las Secciones 3 y 4 presentan los resultados de clasificación de cada etiqueta, la Sección 5 la detección de cambios, la Sección 6 el efecto de añadir el alcohol como atributo y la Sección 7 los puntos negros. Finalmente, las Secciones 8 y 9 recogen las conclusiones y las limitaciones del trabajo. Las tablas, las figuras y las cifras de este informe se obtienen en el notebook `final_project.ipynb` a partir de las salidas de MOA guardadas en la carpeta `results/`, y el fichero `README.md` describe cómo reproducir el proceso completo desde la descarga de los datos.

## 1. Metodología

El proceso consta de seis pasos, que van desde el portal de datos abiertos del Ayuntamiento hasta las tablas y figuras de este informe, tal y como se resume en el siguiente diagrama:

```mermaid
flowchart TD
    A[1- Portal<br/>datos.madrid.es] --> B[2- download_data.py<br/>CSV por año]
    B --> C[3- accident_features.py<br/>un accidente por fila]
    C --> D[4- build_streams.py<br/>ARFF e índices]
    D --> E[5- experiments.sh<br/>MOA y clases Java]
    E --> F[6- final_project.ipynb<br/>tablas y figuras]
```

1. **Portal de datos abiertos.** El conjunto de datos 300228 de datos.madrid.es publica un fichero de valores separados (CSV) por año, con una fila por cada persona implicada en un accidente.
2. **`src/download_data.py`.** Este script descarga los ficheros de 2019 a 2026 sin modificarlos y los guarda en `data/raw/`.
3. **`src/accident_features.py`.** Este módulo reúne las personas de cada expediente en un único accidente, con sus atributos y sus dos etiquetas.
4. **`src/build_streams.py`.** Este script escribe los cuatro ficheros en formato *Attribute-Relation File Format* (ARFF), que es el formato de entrada de MOA: `victims`, `ksi`, `victims_alcohol` y `coordinates`, junto con un índice que asigna su fecha a cada instancia.
5. **`experiments.sh`.** Este script lanza todas las tareas de MOA y dos clases Java propias que llaman directamente a las clases de MOA (`LabelDetectors` y `HotspotSnapshots`), y deja las salidas en `results/`.
6. **`final_project.ipynb`.** El notebook lee `results/`, asigna a cada muestra su fecha mediante el índice y genera las tablas y las figuras.

### 1.1. Evaluación prequential y métricas

En la evaluación *prequential* cada accidente se usa primero para probar el modelo y después para entrenarlo (*test-then-train*), de modo que todos los accidentes cuentan como prueba y el modelo nunca conoce la etiqueta antes de predecirla (Gama et al., 2013). Para evaluar, se usa la tarea `EvaluatePrequential` de MOA sobre el flujo completo, con un evaluador en ventana de 1000 accidentes (entre dos y tres semanas). Además del porcentaje de aciertos y las tres variantes de Kappa, que son las métricas que usa MOA por defecto, se evalúan la precisión, la exhaustividad y la puntuación F1 de cada clase. MOA registra una muestra de las métricas cada 500 accidentes (aproximadamente 9 días) y guarda además la predicción del modelo para cada accidente, a partir de la cual se calculan las métricas del flujo completo que recogen las tablas.

Las tres variantes de Kappa comparan el porcentaje de aciertos del modelo, $p_0$, con el de un clasificador de referencia, $p_{ref}$, mediante la siguiente expresión:

$$\kappa = \frac{p_0 - p_{ref}}{1 - p_{ref}} = 1 - \frac{1 - p_0}{1 - p_{ref}}$$

La segunda forma muestra que la Kappa es la reducción relativa del error del modelo respecto a su referencia. MOA da las tres en porcentaje, multiplicadas por 100, y así se presentan en todas las tablas. En esta escala, un 0 significa no mejorar a la referencia y un 100 significa acertar siempre. Las tres variantes se diferencian en la referencia que emplean:

- **Kappa:** la referencia es un clasificador aleatorio que predice cada clase con la misma frecuencia que el modelo, tal y como se define en Cohen (1960), y su valor está entre −100 y 100.
- **Kappa temporal:** la referencia es el clasificador No Change, que repite la etiqueta del accidente anterior, por lo que un valor negativo indica que copiar la última etiqueta acierta más que el modelo.
- **Kappa M:** la referencia es el clasificador Majority Class, que predice la clase mayoritaria vista hasta ese momento, por lo que un valor negativo indica que predecir siempre esa clase acierta más que el modelo.

Las demás métricas que se emplean son la precisión (*precision*), que mide qué fracción de los accidentes predichos como KSI lo son, la exhaustividad (*recall*), que mide qué fracción de los KSI reales detecta el modelo, y el F1, que es la media armónica de ambas.

El tiempo de cada configuración es el tiempo de procesador (CPU) que mide MOA. El tamaño del modelo, en megabytes (MB), se mide en otra ejecución de la misma configuración, con una muestra cada 10000 accidentes, ya que medir un conjunto grande de modelos cuesta más que entrenarlo y MOA sumaría ese coste al tiempo de la ejecución principal.

### 1.2. Detectores de cambio

En un flujo real, la relación entre los atributos y la etiqueta puede cambiar con el tiempo (*concept drift*), y entonces un modelo entrenado con el concepto anterior empieza a equivocarse. Los clasificadores incrementales se adaptan poco a poco, pero siguen arrastrando lo que aprendieron antes del cambio, por lo que tardan en recuperarse. Los detectores de cambio sirven para saber cuándo se ha producido ese cambio, ya sea para reaccionar a tiempo, por ejemplo sustituyendo el modelo por uno nuevo, o solo para situar en el tiempo los cambios del flujo, como el confinamiento de 2020.

Como el concepto real no se conoce, el cambio se detecta normalmente de forma indirecta, a través del error del clasificador (Gama et al., 2004). Cada instancia aporta un 1 si el clasificador falla y un 0 si acierta, de modo que la media de esa secuencia es la tasa de error. Mientras el concepto se mantiene, esa tasa permanece estable o baja a medida que el modelo aprende, y si sube de forma significativa lo más probable es que el concepto haya cambiado. Cada detector decide de una manera distinta cuándo una subida es lo bastante grande para no deberse al azar. En este trabajo se emplean tres, con la configuración por defecto de MOA:

- **ADaptive WINdowing (ADWIN):** guarda los valores recientes en una ventana que crece mientras no hay cambios. Cada vez que llega un valor, compara la parte antigua de la ventana con la parte reciente y, si sus medias son demasiado distintas, descarta la parte antigua y da un cambio. La diferencia necesaria es mayor cuantos menos datos hay y cuanto menor es el parámetro de confianza δ, que en MOA vale 0.002, de modo que ADWIN solo avisa cuando hay mucha evidencia de que la media ha cambiado (Bifet & Gavaldà, 2007).
- **Drift Detection Method (DDM):** sigue la tasa de error $p$ y su desviación $s = \sqrt{\frac{p(1-p)}{n}}$ desde el último cambio, donde $n$ es el número de instancias vistas, y recuerda el momento en que $p + s$ fue mínimo, que corresponde al mejor momento del modelo. El detector da un aviso cuando $p + s$ supera $p_{min} + 2 s_{min}$ y un cambio cuando supera $p_{min} + 3 s_{min}$, es decir, cuando el error actual se aleja dos o tres desviaciones de ese mejor momento, siempre a partir de 30 instancias. El aviso permite empezar a preparar un modelo nuevo antes de que el cambio se confirme (Gama et al., 2004).
- **Page-Hinkley:** compara cada valor $x_t$ con la media $\bar{x}_t$ de todos los valores desde el último cambio y va sumando en $m_t$ cuánto la supera, descontando en cada paso una pequeña tolerancia δ = 0.005 para que los excesos mínimos no cuenten:

    $$\bar{x}_t = \bar{x}_{t-1} + \frac{x_t - \bar{x}_{t-1}}{t} \qquad\qquad m_t = \alpha\, m_{t-1} + \left(x_t - \bar{x}_t - \delta\right)$$

    El factor α = 0.9999 hace que la suma olvide poco a poco los valores antiguos, y el detector da un cambio cuando $m_t$ supera el umbral λ = 50, es decir, cuando el error se mantiene un tiempo por encima de su media (Page, 1954).

Estos detectores se usan de dos formas. Por un lado, se aplican sobre el error del clasificador, que es lo que hace el envoltorio `SingleClassifierDrift` (SCD) descrito en la Sección 1.3. Por otro lado, se aplican sobre la etiqueta mediante la clase propia `java/LabelDetectors.java`, que pasa a cada detector la etiqueta de cada accidente codificada con 1 = «sí». De este modo, con la etiqueta tal cual el detector ve si sube la tasa de «sí», y con 1 − etiqueta, si baja.

Cabe destacar que los tres detectores están pensados para el error, por lo que en MOA solo avisan cuando su entrada sube. ADWIN corta su ventana en los dos sentidos, pero `ADWINChangeDetector` solo lo considera un cambio si la media nueva es mayor, lo cual condiciona los resultados de la Sección 5.

### 1.3. Clasificadores

En un flujo, el clasificador recibe los accidentes de uno en uno y no puede guardarlos, por lo que debe aprender de forma incremental, es decir, actualizando el modelo con cada accidente sin volver a ver los anteriores. Los clasificadores de este trabajo cubren tres niveles de complejidad. Las dos líneas base no usan los atributos y marcan el mínimo que cualquier modelo debería superar. Naive Bayes y el Hoeffding Tree son los modelos incrementales más sencillos, mientras que el resto incorpora algún mecanismo para adaptarse a los cambios o combina varios modelos en un conjunto (*ensemble*), cuya predicción es el voto de todos ellos. Los clasificadores empleados se definen a continuación:

- **No Change:** predice para cada accidente la etiqueta del accidente anterior, y sirve como línea base y como referencia de la Kappa temporal.
- **Majority Class:** predice la clase más frecuente vista hasta ese momento, y sirve como línea base y como referencia de la Kappa M.
- **Naive Bayes:** estima por conteo la probabilidad de cada clase y la de cada valor de atributo dentro de cada clase, suponiendo que los atributos son independientes dada la clase, y actualiza esos conteos con cada accidente.
- **Hoeffding Tree:** es un árbol de decisión incremental, también conocido como VFDT (*Very Fast Decision Tree*). Como cada accidente se ve una sola vez, el árbol acumula estadísticas en sus hojas y solo divide una hoja cuando ha visto suficientes accidentes para que la cota de Hoeffding garantice, con una confianza de 1 − 10⁻⁷, que el mejor atributo para dividir seguiría siéndolo con más datos (Domingos & Hulten, 2000). En MOA cada hoja predice por defecto con Naive Bayes o con su clase mayoritaria, según cuál de los dos acierte más en esa hoja.
- **Hoeffding Adaptive Tree (HAT):** es un Hoeffding Tree con un detector ADWIN en cada nodo que vigila el error de esa rama, de modo que, cuando detecta un cambio, crece un subárbol alternativo y lo pone en lugar del antiguo si acierta más (Bifet & Gavaldà, 2009). Así, solo se reemplaza la parte del árbol que ha dejado de funcionar.
- **Adaptive Random Forest (ARF):** es un bosque de 100 Hoeffding Trees. Para que los árboles sean distintos entre sí, cada uno recibe cada accidente un número aleatorio de veces, 6 de media (pesos de una distribución de Poisson, como en un *bagging* en línea), y en cada nodo considera solo un subconjunto aleatorio del 60 % de los atributos (Gomes et al., 2017). Además, cada árbol lleva dos detectores ADWIN, uno de aviso que empieza a entrenar un árbol de fondo y otro de cambio que pone ese árbol en su lugar.
- **Leveraging Bagging:** es un conjunto de 10 Hoeffding Trees entrenados con los mismos pesos de Poisson y con un detector ADWIN por modelo, de modo que, cuando un ADWIN detecta un cambio, el peor modelo del conjunto se sustituye por uno nuevo (Bifet, Holmes & Pfahringer, 2010).
- **Under-Over Bagging (`OnlineUnderOverBagging`):** es un conjunto pensado para clases desequilibradas que remuestrea cada instancia con un peso que depende de su clase, a fin de dar más peso a la clase minoritaria (Wang & Pineau, 2016). Por defecto usa 10 modelos ARF, es decir, 1000 árboles, con una tasa de muestreo de 2.
- **SMOTE Bagging (`OnlineSMOTEBagging`):** es un conjunto similar al anterior que, además, genera ejemplos sintéticos de la clase minoritaria interpolando entre vecinos, como la técnica *Synthetic Minority Over-sampling Technique* (SMOTE) de Chawla et al. (2002). Por defecto usa también 10 modelos ARF, con una tasa de muestreo de 1.
- **`SingleClassifierDrift` (SCD):** envuelve un clasificador y un detector de cambios (Sección 1.2), al que pasa el error de cada predicción. Cuando el detector da aviso, empieza a entrenar un modelo nuevo en paralelo, y cuando da cambio, el modelo nuevo sustituye al antiguo, por lo que, si no hubo aviso previo (ADWIN y Page-Hinkley no lo tienen), el modelo nuevo empieza de cero.

Con estos clasificadores se evaluaron 30 configuraciones, resumidas en la Tabla 1, todas con los valores por defecto de MOA. Dado que MOA es determinista con sus semillas por defecto, cada configuración se ejecutó una sola vez.

**Tabla 1.** Configuraciones evaluadas.

| Grupo | Clasificadores |
| --- | --- |
| Líneas base | No Change y Majority Class |
| Clasificadores en línea | Naive Bayes, Hoeffding Tree, HAT, ARF (100 árboles) y Leveraging Bagging (10 árboles) |
| Con detector de cambios | SCD con Naive Bayes o Hoeffding Tree y con ADWIN, DDM o Page-Hinkley |
| Clase desequilibrada, solo en KSI | Under-Over Bagging y SMOTE Bagging, con 10 ARF cada uno |
| Variable extra | Hoeffding Tree y ARF con `alcohol_any` |

### 1.4. Agrupamiento

El agrupamiento (*clustering*) busca grupos de accidentes cercanos entre sí sin usar ninguna etiqueta, lo que permite localizar las zonas de la ciudad donde se concentran los accidentes. Se aplica sobre las coordenadas UTM (Universal Transversal de Mercator) de cada accidente, expresadas en km. Como en un flujo no es posible guardar todos los accidentes para agruparlos al final, los dos algoritmos empleados resumen el flujo en *micro-clusters*, que son pequeños grupos descritos solo por su centro, su radio y su peso y que se actualizan con cada accidente. Los clusters finales se obtienen después agrupando esos micro-clusters. Los dos algoritmos se diferencian en la forma de mantenerlos:

- **CluStream:** mantiene un número fijo de micro-clusters, 100 por defecto (Aggarwal et al., 2003). Cada accidente entra en el micro-cluster más cercano si cae dentro de su frontera, que es su radio multiplicado por 2, y en caso contrario abre uno nuevo. Para seguir en 100, el algoritmo elimina uno que lleve un horizonte completo (1000 accidentes por defecto) sin apenas recibir accidentes o, si no hay ninguno así, fusiona los dos más cercanos, de modo que el horizonte controla cuánto tarda en olvidarse una zona sin accidentes. Su peso es el número de accidentes que ha absorbido, sin olvido.
- **DenStream:** limita el tamaño de los micro-clusters en lugar de su número: cada uno tiene un radio máximo ε, de modo que su número depende de cómo se reparten los accidentes (Cao et al., 2006). El peso de cada micro-cluster se desvanece con el tiempo a un ritmo λ = 0.25, por lo que cuentan más los accidentes recientes y una zona que deja de recibir accidentes acaba desapareciendo. Solo los micro-clusters con peso suficiente (β·μ = 0.2) se consideran *potenciales* y forman parte del resultado, mientras que el resto se tratan como candidatos a ruido. Los clusters finales se obtienen aplicando DBSCAN (*Density-Based Spatial Clustering of Applications with Noise*) sobre los micro-clusters potenciales (Ester et al., 1996).

La tarea `EvaluateClustering` calcula cada 1000 accidentes, con los accidentes de ese tramo, la suma de las distancias al cuadrado de cada accidente a su centro más cercano (SSQ, *sum of squared distances*), en km², que es menor cuanto más cerca queda cada accidente de un centro. Además, calcula la silueta, que compara para cada accidente la distancia media a los accidentes de su cluster con la distancia media a los del cluster vecino más cercano, de modo que va de −1 a 1 y es más alta cuanto más compactos y mejor separados están los clusters (Rousseeuw, 1987). Al no existir una clase de referencia, solo son aplicables estas métricas internas, que miden la forma de los grupos. Por otro lado, la clase propia `java/HotspotSnapshots.java` entrena el mismo algoritmo a través de las clases de MOA y guarda sus micro-clusters cada 2000 accidentes (aproximadamente 5 semanas), lo que permite seguirlos en el tiempo.

## 2. Datos y preprocesado

Los ficheros de 2019 a 2026 suman 360136 filas de personas, que se agrupan en 153646 accidentes, es decir, unas 2.3 personas por accidente. La fecha, la hora y el distrito de cada accidente son los de la fila más temprana de su expediente. En estos ficheros todas las filas de un expediente comparten fecha, hora y distrito, y ningún expediente aparece en dos ficheros anuales, aunque 10 llevan el número de un año anterior (el fichero de 2019, por ejemplo, contiene uno `2018S…` con fecha de 2019).

Las dos etiquetas se obtienen del código de lesividad (`cod_lesividad`) de los implicados. Un accidente tiene víctimas (`has_victims`) cuando algún implicado tiene un código del 1 al 7, que abarca desde la asistencia sanitaria en el lugar hasta el fallecimiento. Este accidente es además KSI (`is_ksi`) cuando algún implicado tiene el código 3 (ingreso superior a 24 horas) o el 4 (fallecido en 24 horas).

Como atributos solo se emplean los que se conocen al recibir el aviso, con las siguientes agrupaciones:

- **Franja horaria:** se distinguen la madrugada (de 0 a 6 h), la mañana (de 7 a 14 h), la tarde (de 15 a 20 h) y la noche (de 21 a 23 h).
- **Día de la semana y mes:** se toman de la fecha del accidente.
- **Distrito:** se emplean los 21 distritos de Madrid.
- **Tipo de accidente:** se distinguen el alcance, la colisión lateral (que incluye la fronto-lateral), la colisión frontal, la colisión múltiple, el choque contra obstáculo fijo, el atropello a persona, la caída y el tipo «otro», que reúne el vuelco, la salida de la vía, el atropello a animal, el despeñamiento y los accidentes apuntados como «otro».
- **Tiempo:** se distinguen despejado, nublado, lluvia (débil o intensa) y nieve o granizo.
- **Número de personas:** es el número de implicados en el accidente.
- **Marcas de peatón y de vehículo:** siete marcas indican si en el accidente hay algún peatón o algún conductor o pasajero de bici (incluida la de pedaleo asistido), moto, ciclomotor, vehículo de movilidad personal (VMP), que reúne el patinete y el vehículo de movilidad urbana (VMU), autobús o camión. Estas marcas proceden de agrupar en 10 grupos los 40 tipos de vehículo del fichero.

Con estos mismos datos de 2021 a 2026 se trabajó en otra asignatura del máster, con las mismas agrupaciones. La tabla por accidente de este trabajo coincide con la obtenida entonces: los mismos 117540 expedientes, uno a uno, con las mismas tasas de víctimas y de KSI por año. Los años 2019 y 2020 se incorporan en este trabajo, y su volumen y el de los demás años se resumen en la Tabla 2.

**Tabla 2.** Accidentes por año, con las dos etiquetas, dos marcas de vehículo y el tiempo desconocido.

| Año | Filas del fichero | Accidentes | % con víctimas | % KSI | % con bici | % con VMP | % tiempo desconocido |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2019 | 51811 | 21934 | 48.75 | 2.42 | 3.63 | 0.32 | 11.61 |
| 2020 | 32433 | 14172 | 48.09 | 3.00 | 6.03 | 1.16 | 11.77 |
| 2021 | 41783 | 17952 | 46.29 | 3.09 | 4.40 | 2.98 | 11.92 |
| 2022 | 47053 | 20212 | 45.99 | 2.41 | 3.94 | 3.05 | 12.49 |
| 2023 | 48830 | 20672 | 44.21 | 2.68 | 4.01 | 3.48 | 12.96 |
| 2024 | 49340 | 20698 | 43.74 | 2.67 | 4.77 | 3.18 | 13.30 |
| 2025 | 51067 | 21688 | 42.26 | 2.18 | 5.51 | 2.39 | 13.21 |
| 2026 | 37819 | 16318 | 40.55 | 2.27 | 6.21 | 2.30 | 13.32 |

En todo el flujo, un 44.97 % de los accidentes tiene víctimas y un 2.57 % es KSI. El año 2020 tiene muchos menos accidentes debido al confinamiento, mientras que 2026 solo llega hasta septiembre.

### 2.1. El tiempo desconocido como valor ausente

El tiempo es el único atributo con una categoría de desconocidos grande, y su relación con las víctimas se resume en la Tabla 3.

**Tabla 3.** Accidentes y tasa de víctimas según el tiempo.

| Tiempo | Accidentes | % con víctimas | % de los accidentes |
| --- | ---: | ---: | ---: |
| desconocido | 19346 | 3.40 | 12.59 |
| nieve o granizo | 153 | 39.22 | 0.10 |
| nublado | 9578 | 50.01 | 6.23 |
| despejado | 112618 | 50.92 | 73.30 |
| lluvia | 11951 | 52.20 | 7.78 |

En el 12.59 % de los accidentes el tiempo está vacío o figura como «se desconoce», y de esos accidentes solo un 3.40 % tiene víctimas, frente al 39–52 % del resto. Este patrón refleja la forma en que se rellena el parte, y no algo que se conozca en el momento del aviso. Sin embargo, el modelo lo aprovecha cuando el desconocido se trata como una categoría más, ya que la Kappa del Hoeffding Tree en «con víctimas» subía así de 53.53 a 56.32 sin añadir ninguna otra información del accidente. Se trata de una fuga de información (*data leakage*), ya que el modelo aprende de cómo se rellena el parte después del accidente y no del propio accidente. Por ello, el tiempo, el distrito y el tipo de accidente desconocidos se escriben en el ARFF como valor ausente (`?`), que los clasificadores de MOA ignoran tanto al entrenar como al predecir.

### 2.2. El alcohol fuera del modelo principal

La prueba de alcohol se realiza en el lugar del accidente, después del aviso, por lo que no se conoce en el momento en que hay que decidir qué aviso atender primero, y usarla para predecir supondría de nuevo una fuga de información (*data leakage*). Además, su relación con las víctimas va en sentido contrario al esperado, ya que los accidentes con positivo tienen menos víctimas (33.73 %) que los negativos (45.79 %). Esta diferencia probablemente se deba a que el tipo de accidente actúa como variable de confusión (*confounding variable*), es decir, una variable relacionada a la vez con el alcohol y con las víctimas: un 36.64 % de los positivos son choques contra un obstáculo fijo, frente al 13.26 % de los negativos, y esos choques tienen víctimas en solo un 14.57 % de los casos. El alcohol no reduce las víctimas, sino que se asocia a un tipo de accidente que rara vez las tiene. Por ello, el alcohol se evalúa aparte, en la Sección 6.

### 2.3. El cambio gradual

La Figura 1 permite comprobar si los datos contienen los dos tipos de cambio que se estudian en este trabajo, uno gradual y otro brusco. La figura tiene dos paneles que comparten el eje horizontal, con los meses de enero de 2019 a septiembre de 2026. El panel superior muestra el porcentaje de accidentes de cada mes con alguna víctima, con un eje vertical que empieza por debajo del 35 % para que se aprecien las variaciones. Por su parte, el panel inferior muestra el porcentaje de accidentes de cada mes en los que hay alguna bici (en azul) o algún VMP (en naranja). En ambos paneles, la banda gris marca el estado de alarma.

![Figura 1. Tasa de víctimas y accidentes con bici o VMP, por mes](figures/gradual_change.png)

**Figura 1.** Porcentaje mensual de accidentes con víctimas (arriba) y de accidentes con bici o con VMP (abajo), de enero de 2019 a septiembre de 2026. La banda gris es el estado de alarma, del 14 de marzo al 21 de junio de 2020.

Se observa que la tasa de víctimas baja año a año, del 48.75 % en 2019 al 40.55 % en 2026, lo que constituye el cambio gradual del flujo. Sobre esa bajada se superpone un ciclo anual con mínimos en invierno y máximos en verano, es decir, una estacionalidad en la que cada año reaparecen distribuciones parecidas (conceptos recurrentes, *recurrent concepts*). Por el contrario, el confinamiento aparece como un cambio brusco (*abrupt change*): abril de 2020 tiene solo 258 accidentes, con un 32.95 % de víctimas, el valor mensual más bajo de toda la serie, y en mayo y junio la tasa rebota por encima del 50 %.

En cuanto a los vehículos, los accidentes con bici pasan del 3.63 % en 2019 al 6.21 % en 2026, y los de VMP del 0.32 % en 2019 a un máximo del 3.48 % en 2023, para bajar después al 2.30 % en 2026. En la curva mensual, la bici alcanza el 15.37 % en mayo de 2020 y el VMP un máximo del 5.24 % en agosto de 2024. Este pico de la bici se debe tanto a la caída del total como a un aumento de los accidentes con bici, ya que mayo de 2020 tuvo 107 accidentes con bici de 696, frente a 76 de 1880 en mayo de 2019.

En conjunto, la figura muestra que el flujo combina un cambio gradual, la bajada de la tasa de víctimas con su ciclo anual, y un cambio brusco, el confinamiento, que son los dos cambios que se analizan en la Sección 5. Además, el panel inferior muestra un tercer cambio, también gradual, en la distribución de los atributos (*covariate shift*): cada vez hay más accidentes con bici y con VMP. Este cambio no altera por sí solo la relación entre los atributos y las víctimas, pero sí la frecuencia con la que el modelo ve cada combinación de atributos.

## 3. Accidentes con víctimas

La Tabla 4 recoge los resultados de las 13 configuraciones sobre la etiqueta «con víctimas». Las métricas corresponden al flujo completo y el tamaño es el del modelo al final del flujo.

**Tabla 4.** Resultados en «con víctimas». Las tres Kappa van multiplicadas por 100, como las da MOA, y el tamaño de las filas SCD es el de su clasificador interno, sin contar el detector.

| Clasificador | Aciertos (%) | Kappa | Kappa temporal | Kappa M | CPU (s) | Modelo final (MB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| No Change | 51.29 | 1.58 | 0.00 | -8.32 | 0.59 | 0.01 |
| Majority Class | 55.03 | 0.00 | 7.68 | 0.00 | 0.59 | 0.01 |
| Naive Bayes | 77.97 | 55.02 | 54.78 | 51.02 | 0.64 | 0.01 |
| Hoeffding Tree | 77.22 | 53.53 | 53.24 | 49.34 | 0.90 | 0.92 |
| HAT | 76.61 | 52.27 | 51.98 | 47.98 | 1.32 | 1.15 |
| ARF | 72.97 | 44.98 | 44.50 | 39.88 | 662.57 | 1343.00 |
| Leveraging Bagging | 73.90 | 46.61 | 46.42 | 41.96 | 9.93 | 11.19 |
| SCD: Naive Bayes + ADWIN | 77.97 | 55.02 | 54.78 | 51.02 | 0.74 | 0.00 |
| SCD: Naive Bayes + DDM | 77.97 | 55.02 | 54.78 | 51.02 | 0.72 | 0.00 |
| SCD: Naive Bayes + Page-Hinkley | 77.97 | 55.02 | 54.78 | 51.02 | 0.71 | 0.00 |
| SCD: Hoeffding Tree + ADWIN | 77.22 | 53.53 | 53.24 | 49.34 | 1.12 | 0.92 |
| SCD: Hoeffding Tree + DDM | 77.22 | 53.53 | 53.24 | 49.34 | 1.07 | 0.92 |
| SCD: Hoeffding Tree + Page-Hinkley | 77.22 | 53.53 | 53.24 | 49.34 | 1.07 | 0.92 |

En primer lugar, Naive Bayes obtiene los mejores resultados y es, sin contar las líneas base, el clasificador más barato, con una Kappa de 55.02 y un 77.97 % de aciertos en 0.64 s de CPU, mientras que el Hoeffding Tree (53.53) y HAT (52.27) quedan cerca. En segundo lugar, los conjuntos de modelos quedan por debajo, con una Kappa de 46.61 en Leveraging Bagging y de 44.98 en ARF. Además, ARF tarda 662.57 s, unas 1000 veces más que Naive Bayes, y su modelo final ocupa 1343 MB, frente a los 0.92 MB del Hoeffding Tree, lo que indica que, con estos atributos, los conjuntos no mejoran a los modelos sencillos y tienen un coste mucho mayor.

En cuanto a las líneas base, un accidente apenas informa sobre el siguiente, es decir, las etiquetas consecutivas apenas presentan dependencia temporal (*temporal dependence*), ya que No Change acierta menos que predecir siempre «sin víctimas» (51.29 % frente a 55.03 %). Por ello, la Kappa temporal de los clasificadores es casi igual a su Kappa.

En cuanto a las filas con SCD (Sección 1.3), ninguno de los detectores llega a saltar, de modo que las seis configuraciones producen exactamente las mismas predicciones, accidente a accidente, que su clasificador base, tal y como se analiza en la Sección 5.

La Figura 2 permite comprobar si el orden de los clasificadores de la Tabla 4 se mantiene a lo largo del tiempo o depende de un periodo concreto. Cada línea corresponde a un clasificador y cada punto a una de las 308 muestras de MOA, tomadas cada 500 accidentes, en las que la Kappa se calcula sobre los últimos 1000 accidentes. El eje vertical es la Kappa en la escala de MOA, es decir, multiplicada por 100, y la banda gris marca el estado de alarma. Las líneas base no se dibujan, ya que su Kappa en el flujo completo es de 1.58 (No Change) y 0 (Majority Class), y tampoco las configuraciones con SCD, que coinciden con su clasificador base.

![Figura 2. Kappa en ventana de los cinco clasificadores en «con víctimas»](figures/victims_window_kappa.png)

**Figura 2.** Kappa en ventana de 1000 accidentes de los cinco clasificadores en «con víctimas», en las 308 muestras del flujo. La banda gris es el estado de alarma.

Los cinco clasificadores evolucionan de forma similar, casi siempre con una Kappa entre 40 y 60. Naive Bayes es el más alto en 209 de las 308 muestras y ARF el más bajo en 213, aunque las curvas se cruzan con frecuencia. ARF parte además de un valor muy bajo, con una Kappa de 6.68 en la primera muestra. Durante el estado de alarma hay pocas muestras, debido al reducido número de accidentes, y en ellas la Kappa no cae. Por lo tanto, la ventaja de Naive Bayes y la desventaja de ARF que recoge la Tabla 4 se mantienen en la mayor parte del flujo, y el confinamiento no empeora la capacidad de predicción de ningún clasificador.

## 4. Accidentes KSI

La Tabla 5 presenta los mismos resultados para la etiqueta KSI, a los que se añaden la precisión, la exhaustividad y el F1 de la clase «sí».

**Tabla 5.** Resultados en KSI. Las tres Kappa van multiplicadas por 100, y la precisión y el F1 de Majority Class no están definidos porque nunca predice «sí». El tamaño de las filas SCD es el de su clasificador interno, sin contar el detector.

| Clasificador | Aciertos (%) | Kappa | Kappa temporal | Kappa M | Precisión sí (%) | Exhaustividad sí (%) | F1 sí (%) | CPU (s) | Modelo final (MB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| No Change | 94.98 | -0.27 | 0.00 | -95.39 | 2.31 | 2.31 | 2.31 | 0.59 | 0.01 |
| Majority Class | 97.43 | 0.00 | 48.82 | 0.00 | — | 0.00 | — | 0.57 | 0.01 |
| Naive Bayes | 96.92 | 6.44 | 38.61 | -19.94 | 16.45 | 4.89 | 7.54 | 0.65 | 0.01 |
| Hoeffding Tree | 97.33 | 1.05 | 46.85 | -3.85 | 13.11 | 0.68 | 1.30 | 0.91 | 0.74 |
| HAT | 97.31 | 0.41 | 46.39 | -4.74 | 6.51 | 0.35 | 0.67 | 1.25 | 1.21 |
| ARF | 97.36 | 0.57 | 47.48 | -2.61 | 11.28 | 0.38 | 0.74 | 254.22 | 1031.53 |
| Leveraging Bagging | 97.32 | 0.52 | 46.61 | -4.31 | 7.92 | 0.41 | 0.77 | 8.31 | 37.52 |
| Under-Over Bagging | 97.40 | 0.46 | 48.17 | -1.27 | 15.28 | 0.28 | 0.55 | 994.13 | 4100.67 |
| SMOTE Bagging | 97.42 | 0.35 | 48.50 | -0.63 | 19.51 | 0.20 | 0.40 | 1454.71 | 6616.07 |
| SCD: Naive Bayes + ADWIN | 96.92 | 6.44 | 38.61 | -19.94 | 16.45 | 4.89 | 7.54 | 0.76 | 0.00 |
| SCD: Naive Bayes + DDM | 96.87 | 6.63 | 37.69 | -21.74 | 16.06 | 5.14 | 7.79 | 0.73 | 0.00 |
| SCD: Naive Bayes + Page-Hinkley | 96.92 | 6.44 | 38.61 | -19.94 | 16.45 | 4.89 | 7.54 | 0.73 | 0.00 |
| SCD: Hoeffding Tree + ADWIN | 97.29 | 1.14 | 46.03 | -5.45 | 11.19 | 0.79 | 1.47 | 1.10 | 0.75 |
| SCD: Hoeffding Tree + DDM | 97.30 | 1.43 | 46.25 | -5.02 | 13.60 | 0.94 | 1.75 | 1.15 | 0.75 |
| SCD: Hoeffding Tree + Page-Hinkley | 97.33 | 1.05 | 46.85 | -3.85 | 13.11 | 0.68 | 1.30 | 1.06 | 0.74 |

La etiqueta KSI presenta un fuerte desequilibrio de clases (*class imbalance*), ya que solo un 2.57 % de los accidentes es positivo. En esta situación la tasa de aciertos no es informativa, ya que Majority Class acierta el 97.43 % sin detectar ningún KSI, con una Kappa de 0. Todos los clasificadores, sin contar las líneas base, aciertan entre el 96.87 % y el 97.42 %, es decir, menos que predecir siempre «no», por lo que su Kappa M es negativa.

En cuanto a la Kappa, es muy baja en todos los casos. El mejor sin detector es Naive Bayes, con 6.44 (6.63 con DDM), que encuentra un 4.89 % de los KSI con una precisión del 16.45 %, mientras que los árboles y los conjuntos se quedan entre 0.35 y 1.43 de Kappa y encuentran menos del 1 % de los KSI.

Por el contrario, la Kappa temporal de los clasificadores es alta, entre 37.69 y 48.50. Este valor solo refleja que No Change es muy malo con una clase tan rara, ya que al repetir la última etiqueta falla casi todos los KSI y además predice como KSI otros tantos accidentes que no lo son. En conjunto, con la información disponible en el aviso, KSI apenas se puede predecir, ya que ningún clasificador alcanza un F1 del 8 %.

A fin de valorar lo que aportan los dos clasificadores de clase desequilibrada, la Tabla 6 cuenta cuántos accidentes predice cada clasificador como KSI en cada año.

**Tabla 6.** Accidentes KSI reales y accidentes predichos como KSI por cada clasificador, por año.

| Año | KSI reales | Naive Bayes | Hoeffding Tree | HAT | ARF | Leveraging Bagging | Under-Over Bagging | SMOTE Bagging |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2019 | 530 | 230 | 17 | 35 | 23 | 65 | 22 | 21 |
| 2020 | 425 | 114 | 21 | 25 | 8 | 41 | 7 | 3 |
| 2021 | 554 | 154 | 43 | 36 | 19 | 20 | 14 | 2 |
| 2022 | 487 | 163 | 43 | 25 | 15 | 17 | 10 | 2 |
| 2023 | 554 | 151 | 28 | 26 | 18 | 14 | 7 | 5 |
| 2024 | 553 | 135 | 25 | 26 | 26 | 16 | 6 | 5 |
| 2025 | 472 | 146 | 20 | 29 | 13 | 16 | 3 | 0 |
| 2026 | 371 | 80 | 9 | 13 | 11 | 13 | 3 | 3 |

Under-Over Bagging y SMOTE Bagging se encuentran entre los que menos KSI predicen, con 22 y 21 en 2019 y casi ninguno desde 2023, frente a unos 500 KSI reales al año. Por lo tanto, con su configuración por defecto, el remuestreo no consigue que predigan más KSI que los demás clasificadores. Además, son los más costosos, con 994.13 y 1454.71 s de CPU y modelos finales de 4100.67 y 6616.07 MB, aunque solo se han probado con su tasa de muestreo por defecto. Naive Bayes es, con diferencia, el clasificador que más KSI predice, lo que se traduce en que sea también el que más encuentra.

## 5. Detección de cambios

En esta sección se comprueba si los detectores de la Sección 1.2 identifican los cambios que muestra la Figura 1. Primeramente, se aplican sobre el error del clasificador, que es su uso habitual, y se analiza por qué no reaccionan al confinamiento. Posteriormente, se aplican sobre la etiqueta. Finalmente, se comprueba si cambiar de modelo tras una detección mejora los resultados.

### 5.1. Detectores sobre el error del clasificador

Cada muestra de MOA cubre 500 accidentes, por lo que de cada cambio de modelo se conoce el intervalo y no el día exacto. De las 12 configuraciones con SCD, solo las tres de la Tabla 7 cambian alguna vez de modelo.

**Tabla 7.** Configuraciones con SCD que cambian de modelo, con los intervalos de 500 accidentes en los que se produce cada cambio.

| Flujo | Clasificador | Detector | Cambios | Intervalos de 500 accidentes con cambio |
| --- | --- | --- | ---: | --- |
| KSI | Naive Bayes | DDM | 5 | 1–11 ene, 5–13 feb, 13–20 feb (2) y 21–28 feb de 2019 |
| KSI | Hoeffding Tree | ADWIN | 1 | 29 may – 7 jun de 2021 |
| KSI | Hoeffding Tree | DDM | 7 | 1–11 ene de 2019; 16 ago – 3 sep (2), 8–20 oct, 20–30 oct y 30 oct – 10 nov (2) de 2020 |

En «con víctimas» no salta ningún detector en los casi 8 años del flujo, ni con Naive Bayes ni con el Hoeffding Tree. En KSI, DDM salta en las primeras semanas de 2019 con ambos clasificadores, lo que corresponde a falsas alarmas (*false alarms*) causadas por un efecto de arranque: con tan pocos fallos al principio, el mínimo de $p + s$ queda muy cerca de 0 y cualquier fallo lo supera. Con el Hoeffding Tree, DDM vuelve a saltar entre agosto y noviembre de 2020, después del confinamiento, y ADWIN lo hace una vez a principios de junio de 2021, pero ninguno salta durante el estado de alarma.

### 5.2. Por qué los detectores no ven el confinamiento

El estado de alarma se extendió del 14 de marzo al 21 de junio de 2020. La Tabla 8 compara este periodo con los que lo rodean y con las mismas fechas de 2019.

**Tabla 8.** El estado de alarma frente a los periodos que lo rodean.

| Periodo | Accidentes | Accidentes por día | % con víctimas | % contra obstáculo fijo | % error Naive Bayes | % error Hoeffding Tree |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Mismas fechas de 2019 | 6178 | 61.78 | 49.48 | 13.50 | 22.13 | 22.63 |
| 1-ene a 13-mar de 2020 | 4054 | 55.53 | 47.29 | 15.71 | 22.18 | 24.10 |
| Estado de alarma | 1871 | 18.71 | 48.37 | 22.29 | 20.42 | 21.59 |
| 22-jun a 31-dic de 2020 | 8247 | 42.73 | 48.42 | 17.56 | 22.12 | 23.62 |

Durante el estado de alarma cambian tanto el número como el tipo de accidentes. Hay muchos menos (18.71 al día, frente a 61.78 en las mismas fechas de 2019) y los choques contra un obstáculo fijo pasan del 13.50 % al 22.29 %. La tasa de víctimas, en cambio, apenas varía en el periodo completo (48.37 %), aunque por dentro baja al 32.95 % en abril y rebota por encima del 50 % en mayo y junio.

Sin embargo, el error de los clasificadores baja, del 22.13 % en las mismas fechas de 2019 al 20.42 % con Naive Bayes, y del 22.63 % al 21.59 % con el Hoeffding Tree. La mezcla de tipos de accidente explica esa bajada. Si se aplica el error que tenía cada tipo de accidente en las mismas fechas de 2019 a la mezcla de tipos del estado de alarma, el error esperado de Naive Bayes es del 20.46 %, casi igual al real (20.42 %), y el del Hoeffding Tree del 21.09 %, frente a un 21.59 % real. Este cálculo indica que el cambio afecta sobre todo a qué accidentes ocurren, algo que los modelos ya observan a través de los atributos. Se trata, por tanto, sobre todo de un cambio virtual (*virtual change*), en el que varía la distribución de los atributos (*covariate shift*), y no de un cambio real (*real change*) en la relación entre los atributos y la etiqueta. Un cambio virtual no tiene por qué aumentar el error.

A esto se suman dos factores. Por un lado, los detectores de MOA solo avisan cuando el error sube, de modo que un error que baja no los activa. Por otro lado, aunque el error subiera, el confinamiento pesa poco en el flujo, ya que sus 1871 accidentes son el 1.22 % del total. DDM, por ejemplo, considera la tasa de error desde el último cambio, que aquí es el principio del flujo, y la de Naive Bayes solo pasa del 22.63 % al 22.48 % entre el principio y el final del estado de alarma. En conjunto, un detector sobre el error solo reacciona a los cambios que empeoran al modelo, y el confinamiento no lo empeoró.

La Figura 3 permite ver por qué los detectores sobre el error no reaccionan al confinamiento, ya que sitúa en el mismo eje de tiempo lo que cambia en los datos y lo que le ocurre al error. El eje horizontal va de enero de 2019 a diciembre de 2021, de modo que el confinamiento queda con un año de datos antes y un año y medio después. El panel superior muestra la media semanal de accidentes por día, el central el porcentaje de accidentes con víctimas de cada semana y el inferior el error mensual de Naive Bayes (en azul) y del Hoeffding Tree (en naranja) en «con víctimas», con un punto por mes. La banda gris ancha es el estado de alarma y la estrecha, en enero de 2021, la borrasca Filomena.

![Figura 3. Accidentes por día, tasa de víctimas y error del clasificador, de 2019 a 2021](figures/lockdown_error_vs_label.png)

**Figura 3.** Accidentes por día (media semanal), tasa semanal de víctimas y error mensual de Naive Bayes y del Hoeffding Tree en «con víctimas», de enero de 2019 a diciembre de 2021. Las bandas grises son el estado de alarma y la borrasca Filomena.

Los accidentes por día caen de 55.53 en lo que iba de 2020 a 6 en la semana que termina el 12 de abril. Esa misma semana la tasa semanal de víctimas se hunde hasta el 19.05 %, para rebotar al 54.71 % en la semana que termina el 24 de mayo. Dado que las semanas de abril tienen entre 42 y 72 accidentes, la tasa semanal varía mucho de una semana a otra. Al mismo tiempo, el error de los dos clasificadores baja, y Naive Bayes alcanza en mayo de 2020 un 18.97 %, su valor mensual más bajo de los tres años, mientras que el Hoeffding Tree llega a un 20.69 %. Esta imagen resume por qué no salta ningún detector, ya que la etiqueta cambia mucho mientras el error disminuye. La borrasca Filomena reproduce el mismo patrón a menor escala, con menos accidentes por día, una tasa de víctimas más baja y un error que no sube.

### 5.3. Detectores sobre la etiqueta

Un detector aplicado sobre la etiqueta vigila la proporción de accidentes con víctimas en lugar del error del modelo, por lo que detecta los cambios en la distribución de la clase (*prior probability shift*) con independencia de lo que acierte el clasificador. Aplicados de este modo, los mismos detectores sí identifican el confinamiento, tal y como se recoge en la Tabla 9.

**Tabla 9.** Alarmas sobre la etiqueta de «con víctimas» durante el estado de alarma.

| Detector | Sentido | Fecha | Accidentes desde el 14-mar-2020 |
| --- | --- | --- | ---: |
| ADWIN | baja | 15-abr-2020 | 252 |
| ADWIN | baja | 17-abr-2020 | 284 |
| ADWIN | baja | 24-abr-2020 | 348 |
| DDM | baja | 25-abr-2020 | 364 |
| Page-Hinkley | baja | 26-abr-2020 | 370 |
| ADWIN | sube | 10-jun-2020 | 1436 |
| ADWIN | sube | 19-jun-2020 | 1756 |

ADWIN es el primero en avisar de la bajada de víctimas, el 15 de abril de 2020, con un tiempo hasta la detección (*time to detection*) de 252 accidentes desde el inicio del estado de alarma, mientras que DDM avisa el 25 de abril (364 accidentes) y Page-Hinkley el 26 (370). Además, ADWIN es el único que detecta la vuelta, con dos subidas de la tasa el 10 y el 19 de junio.

En cuanto a la borrasca Filomena, también aparece en las alarmas, ya que DDM avisa el 14 de enero de 2021 y ADWIN el 15, en un mes con la tasa mensual de víctimas más baja desde el confinamiento (41.86 %). Page-Hinkley se adelanta y avisa de una bajada el 23 de diciembre de 2020, con la tasa semanal ya en descenso durante la Navidad (del 51.04 % en la semana que termina el 13 de diciembre al 42.23 % en la que termina el 27).

Fuera de 2020 los detectores sobre la etiqueta emiten más alarmas, tal y como se resume en la Tabla 10.

**Tabla 10.** Alarmas de los detectores sobre la etiqueta, en 2020 y fuera de 2020.

| Flujo | Detector | En 2020 | Fuera de 2020 |
| --- | --- | ---: | ---: |
| Con víctimas | ADWIN | 5 | 13 |
| Con víctimas | DDM | 1 | 2 |
| Con víctimas | Page-Hinkley | 2 | 6 |
| KSI | ADWIN | 0 | 2 |
| KSI | DDM | 0 | 9 |
| KSI | Page-Hinkley | 0 | 0 |

En «con víctimas», casi todas las alarmas fuera de 2020 son bajadas en invierno o a principios de la primavera (marzo de 2022, febrero de 2023, marzo de 2024, abril de 2025 y enero y febrero de 2026). Esta coincidencia con el invierno sugiere que las alarmas responden al cambio gradual sumado al ciclo anual, ya que la tasa baja un poco cada año y los detectores saltan en los mínimos de invierno. Las pocas subidas (junio de 2019, agosto de 2024 y agosto de 2026) caen en verano, cuando la tasa aumenta.

En KSI, DDM salta 9 veces entre enero y marzo de 2019 y ninguna después, por el mismo efecto de arranque descrito en la Sección 5.1. Con un 2.57 % de positivos, las primeras decenas de accidentes a menudo no contienen ningún KSI, el mínimo de $p + s$ se queda en 0 y el primer KSI ya parece un cambio. Por su parte, ADWIN detecta en KSI una subida en septiembre de 2021 y una bajada en junio de 2026, que concuerdan con la tasa anual, del 3.00–3.09 % en 2020–2021 y del 2.18–2.27 % en 2025–2026.

La Figura 4 reúne en un solo gráfico todas las alarmas de los detectores, tanto sobre la etiqueta como sobre el error, a fin de comparar los dos usos. Cada fila corresponde a una combinación de flujo, entrada y detector, con su número de alarmas a la derecha, y la línea horizontal separa las nueve filas de «con víctimas», arriba, de las nueve de KSI, abajo. En las filas de la etiqueta, cada triángulo es una alarma, rojo y hacia arriba cuando sube la tasa de «sí» y azul y hacia abajo cuando baja. En las filas del error, cada barra negra es un intervalo de 500 accidentes en el que un SCD cambió de modelo, ya que MOA solo permite saber en qué muestra se produjo el cambio, y una barra más ancha indica varios intervalos seguidos.

![Figura 4. Dónde salta cada detector, sobre la etiqueta y sobre el error](figures/detections_timeline.png)

**Figura 4.** Alarmas de los detectores sobre la etiqueta (triángulos) y cambios de modelo de los SCD sobre el error (barras negras), por flujo, entrada y detector, con el número de alarmas de cada fila a la derecha. La banda gris es el estado de alarma.

Las seis filas de «con víctimas» sobre el error están vacías, mientras que las de la etiqueta acumulan 18 alarmas de ADWIN, 3 de DDM y 8 de Page-Hinkley. Este contraste es el resultado central de esta sección: el cambio está en la etiqueta y no en el error. Las tres filas de la etiqueta de «con víctimas» coinciden en abril de 2020, dentro de la banda gris, y fuera de 2020 las alarmas son casi todas bajadas (azules).

En KSI, 15 de las 24 alarmas son de DDM en los primeros meses de 2019, sobre el error y sobre la etiqueta, y corresponden a las falsas alarmas del arranque. El resto corresponde a los cambios de DDM con el Hoeffding Tree en otoño de 2020 y a tres alarmas aisladas de ADWIN.

La Figura 5 compara las alarmas sobre la etiqueta de «con víctimas» con la curva que vigilan los detectores, a fin de comprobar si cada alarma corresponde a un cambio visible en la tasa de víctimas. El panel superior muestra la tasa mensual de accidentes con víctimas, con un eje vertical que empieza en el 32.5 %, y el panel inferior las alarmas de cada detector en la misma escala de tiempo, con los mismos triángulos que la Figura 4. Los detectores trabajan accidente a accidente, por lo que la curva mensual sirve solo como referencia para situar las alarmas.

![Figura 5. Tasa mensual de víctimas y alarmas de los detectores sobre la etiqueta](figures/victims_rate_label_alarms.png)

**Figura 5.** Tasa mensual de accidentes con víctimas (arriba) y alarmas de ADWIN, DDM y Page-Hinkley sobre la etiqueta de «con víctimas» (abajo). La banda gris es el estado de alarma.

Casi todos los grupos de alarmas azules caen en mínimos de la curva: abril de 2020, enero de 2021, febrero de 2023, marzo de 2024, abril de 2025 y enero y febrero de 2026. La alarma de DDM de marzo de 2022 es la excepción, ya que no coincide con ningún mínimo. Desde 2024 los mínimos son más profundos (39.55 % en marzo de 2024, 39.01 % en diciembre de 2025 y 36.48 % en febrero de 2026), y cada uno es el más bajo hasta ese momento sin contar el confinamiento. En cuanto a los detectores, ADWIN es el que más avisa (18 alarmas) y DDM el que menos (3). Esta coincidencia entre las alarmas y los mínimos de la curva indica que, sobre la etiqueta, los detectores siguen tanto el cambio brusco del confinamiento como el cambio gradual de la tasa de víctimas.

### 5.4. Recuperación de la Kappa tras un cambio de modelo

Esta sección comprueba si el clasificador que reacciona al cambio recupera antes la Kappa. En «con víctimas» la comparación no es posible, ya que ningún SCD reacciona. En KSI, el Hoeffding Tree con DDM cambia de modelo 6 veces en 2020, en 4 intervalos de 500 accidentes, y en cada cambio pasa al modelo que venía entrenando desde el aviso. La Figura 6 compara su Kappa en ventana (en negro) con la del Hoeffding Tree sin detector (en naranja), de enero de 2020 a junio de 2021. En ella, las líneas verticales discontinuas marcan el final de cada intervalo de 500 accidentes en el que DDM cambió de modelo. Si reaccionar al cambio sirviera, la línea negra debería quedar por encima de la naranja después de esas líneas. Las bandas grises son el estado de alarma y la borrasca Filomena.

![Figura 6. Kappa en ventana del Hoeffding Tree en KSI, con y sin DDM](figures/ksi_ddm_recovery.png)

**Figura 6.** Kappa en ventana en KSI del Hoeffding Tree sin detector y con DDM, de enero de 2020 a junio de 2021. Las líneas discontinuas cierran los intervalos en los que DDM cambió de modelo.

A fin de medir lo que se ve en la figura, la Tabla 11 da la Kappa media en ventana de los 60 días siguientes a cada cambio.

**Tabla 11.** Kappa media en ventana en los 60 días siguientes a cada cambio de DDM.

| Final del intervalo con cambio | Hoeffding Tree | SCD: Hoeffding Tree + DDM |
| --- | ---: | ---: |
| 3-sep-2020 | -0.37 | -0.38 |
| 20-oct-2020 | -0.19 | -0.21 |
| 30-oct-2020 | -0.19 | -0.24 |
| 10-nov-2020 | -0.25 | -0.18 |

La Kappa se mantiene en torno a 0 antes y después de cada cambio, con y sin DDM, por lo que cambiar de modelo no supone ninguna recuperación. Los picos visibles en la figura, a finales de febrero de 2020, en enero y febrero de 2021 y el más alto, de 11.5 en el Hoeffding Tree sin detector a finales de abril de 2021, no coinciden con los cambios de DDM. Con unos 25 KSI en cada ventana de 1000 accidentes, unos pocos aciertos bastan para mover mucho la Kappa. Esta comparación tiene dos límites. En primer lugar, los dos modelos ya predicen de forma distinta desde el 2 de enero de 2019, por los cambios de DDM del arranque. En segundo lugar, cada media de 60 días se basa en solo 6 o 7 muestras que se solapan entre sí.

En el flujo completo, reaccionar aporta algo más de Kappa (1.43 frente a 1.05 con el Hoeffding Tree y 6.63 frente a 6.44 con Naive Bayes), pero la diferencia es pequeña y KSI sigue siendo casi impredecible.

## 6. Variable extra: alcohol

La Tabla 12 compara el Hoeffding Tree y ARF con y sin el atributo `alcohol_any`, que toma los valores positivo, negativo o sin dato.

**Tabla 12.** Resultados en «con víctimas» con y sin el alcohol como atributo. Las tres Kappa van multiplicadas por 100.

| Clasificador | Aciertos (%) | Kappa | Kappa temporal | Kappa M | CPU (s) | Modelo final (MB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Hoeffding Tree sin alcohol | 77.22 | 53.53 | 53.24 | 49.34 | 0.90 | 0.92 |
| Hoeffding Tree con alcohol | 77.22 | 53.55 | 53.23 | 49.33 | 0.95 | 0.97 |
| ARF sin alcohol | 72.97 | 44.98 | 44.50 | 39.88 | 662.57 | 1343.00 |
| ARF con alcohol | 73.41 | 45.90 | 45.41 | 40.86 | 655.96 | 1296.21 |

El alcohol apenas aporta información, ya que con el Hoeffding Tree la Kappa pasa de 53.53 a 53.55, y con ARF de 44.98 a 45.90. Esta pequeña aportación parece estar ya recogida en el tipo de accidente, la variable de confusión descrita en la Sección 2.2, de modo que dejarlo fuera del modelo principal no supone ninguna pérdida.

## 7. Puntos negros

En esta sección se buscan los puntos negros de la ciudad (las zonas en las que se concentran los accidentes) con los dos algoritmos de agrupamiento de la Sección 1.4. El flujo de coordenadas tiene 153605 accidentes, es decir, los 153646 menos 41 sin coordenadas válidas. Sobre él se prueban cuatro configuraciones con `EvaluateClustering`:

- **CluStream por defecto:** usa 100 micro-clusters y un horizonte de 1000 accidentes. Se evalúan los micro-clusters, ya que los clusters finales salen de un k-means con k igual al número de clases, que aquí es 1.
- **CluStream con horizonte de 5000 accidentes:** amplía el horizonte a unos 3 meses.
- **DenStream por defecto:** su ε de 0.02 está pensado para datos escalados entre 0 y 1, por lo que, con coordenadas en km, equivale a 20 m.
- **DenStream con ε = 0.3 km:** amplía el radio máximo de los micro-clusters a 300 m.

La Tabla 13 resume las métricas de las 153 muestras de cada configuración.

**Tabla 13.** Métricas de `EvaluateClustering` por configuración. En las muestras sin ningún cluster, el SSQ es infinito y MOA asigna una silueta de 0.5.

| Configuración | Clusters evaluados (mediana) | SSQ (mediana) | Muestras con SSQ infinito | Silueta (mediana) | Muestras con silueta 1 | CPU (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| CluStream | 100 | 360.11 | 0 | 0.70 | 0 | 8.50 |
| CluStream, horizonte 5000 | 100 | 420.13 | 0 | 0.69 | 0 | 9.30 |
| DenStream | 0 | 31729.57 | 83 | 0.50 | 31 | 1.07 |
| DenStream, ε = 0.3 km | 32 | 3621.54 | 0 | 0.80 | 0 | 7.37 |

CluStream evalúa siempre sus 100 micro-clusters, y con el horizonte de 5000 el SSQ sube ligeramente (de 360.11 a 420.13 de mediana), mientras que la silueta se mantiene casi igual (0.70 y 0.69). Por el contrario, DenStream por defecto apenas forma clusters con un ε de 20 m, ya que en 83 de las 153 muestras no hay ninguno. En esas muestras el SSQ es infinito y MOA asigna una silueta de 0.5, por lo que su mediana de silueta (0.50) no es informativa, y la mediana de su SSQ corresponde solo a las 70 muestras con algún cluster.

Con ε = 0.3 km, DenStream forma 32 clusters de mediana y obtiene la silueta mediana más alta, 0.80. Su SSQ es unas 10 veces el de CluStream. Estos dos valores, sin embargo, no son comparables, ya que DenStream se evalúa con sus clusters finales y CluStream con 100 micro-clusters, y el SSQ siempre baja con más centros. Ninguna configuración supera los 10 s de CPU.

La Figura 7 muestra cómo evolucionan las tres métricas a lo largo del flujo, lo que permite comprobar si las medianas de la Tabla 13 son representativas. Cada punto corresponde a una muestra de 1000 accidentes, y los tres paneles muestran, de arriba abajo, el número de clusters evaluados, el SSQ en escala logarítmica (cada marca del eje multiplica por 10 la anterior) y la silueta. El color distingue el algoritmo, azul para CluStream y naranja para DenStream, y el trazo distingue la configuración, continuo para las ajustadas (horizonte 5000 y ε = 0.3 km) y discontinuo para las de por defecto.

![Figura 7. Número de clusters, SSQ y silueta de las cuatro configuraciones](figures/clustering_metrics.png)

**Figura 7.** Número de clusters evaluados, SSQ y silueta de las cuatro configuraciones de agrupamiento en cada muestra de 1000 accidentes. La banda gris es el estado de alarma.

En cuanto al número de clusters, CluStream se mantiene siempre en 100, mientras que DenStream con ε = 0.3 km arranca con 85 clusters y desde abril de 2019 se queda entre 21 y 43. Por su parte, DenStream por defecto tiene entre 0 y 2 en 146 de las 153 muestras. El SSQ de CluStream se sitúa en unos cientos de km² y el de DenStream con ε = 0.3 km en unos miles, y la línea discontinua naranja aparece a trozos porque en las muestras sin clusters el SSQ es infinito y no se dibuja. Con respecto a la silueta, DenStream con ε = 0.3 km se mantiene entre 0.60 y 0.86 en todo el flujo y CluStream con horizonte 5000 entre 0.67 y 0.71. DenStream por defecto, en cambio, oscila entre 0.5 (sin clusters) y 1 (casi siempre con un solo cluster), y el 18 de abril de 2024 llega a 0, con 2 clusters.

Ninguna métrica reacciona al estado de alarma, aunque con una muestra cada 1000 accidentes solo dos caen dentro de él, el 14 de marzo y el 29 de mayo de 2020. En conjunto, la figura muestra que las dos configuraciones ajustadas son estables durante todo el flujo, de modo que sus medianas las representan bien, mientras que DenStream por defecto no forma clusters útiles con coordenadas en km.

### 7.1. Los micro-clusters a lo largo del tiempo

`EvaluateClustering` solo proporciona métricas, por lo que, para localizar los puntos negros, `java/HotspotSnapshots.java` entrena las dos configuraciones ajustadas y guarda sus micro-clusters cada 2000 accidentes (aproximadamente 5 semanas), lo que da 76 cortes por algoritmo. En el caso de DenStream se guardan los micro-clusters potenciales, es decir, los que tienen peso suficiente para no considerarse ruido.

Para seguir los micro-clusters de un corte al siguiente, se emplea un emparejamiento voraz (*greedy*), en el que los centros se emparejan uno a uno, del par más cercano al más lejano, siempre que estén a 0.5 km o menos. Un micro-cluster con pareja *sigue*, uno sin pareja es *nuevo* y uno del corte anterior que se queda sin pareja *desaparece*. Dado que MOA no guarda ningún identificador entre cortes, este emparejamiento es una aproximación, en la que un micro-cluster que se desplaza más de 500 m cuenta como uno que desaparece y otro nuevo. La Tabla 14 resume los cambios entre cortes.

**Tabla 14.** Micro-clusters nuevos y desaparecidos entre cortes, y el corte posterior al estado de alarma.

| Algoritmo | Micro-clusters (mediana) | Nuevos (mediana) | Desaparecidos (mediana) | Nuevos tras el estado de alarma | Desaparecidos tras el estado de alarma | Puesto de esos nuevos entre los 75 cortes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| CluStream | 100 | 22 | 22 | 25 | 25 | 16 |
| DenStream | 50 | 12 | 12 | 18 | 9 | 2 |

Los cortes 13 y 14 rodean justo el estado de alarma, ya que el 13 cae en su primer día, el 14 de marzo de 2020, y el 14 cae el 25 de junio, cuatro días después del final. Entre ambos queda, por tanto, todo el estado de alarma. CluStream cambia unos 22 de sus 100 micro-clusters en cada corte, y tras el estado de alarma cambian 25, el puesto 16 de 75, empatado con otros cuatro cortes, por lo que este corte no destaca. Como CluStream siempre tiene 100 micro-clusters, cada nuevo ocupa el lugar de uno que desaparece.

DenStream, por su parte, tiene unos 50 micro-clusters y cambia unos 12 por corte. Tras el estado de alarma aparecen 18 nuevos y desaparecen 9, y el número de micro-clusters pasa de 51 a 60, de modo que solo un corte de los 75 tiene más nuevos y otros cuatro tienen también 18. Además, los micro-clusters que siguen apenas se desplazan, ya que de un corte al siguiente su centro se mueve 88 m de mediana en CluStream y 4 m en DenStream (percentil 90 de 331 y 49 m). Esto indica que los puntos negros no se desplazan por la ciudad, y que lo que cambia es cuáles hay.

La Figura 8 muestra la renovación de los micro-clusters corte a corte, lo que permite ver si el corte que sigue al estado de alarma destaca respecto al resto. Cada punto es un corte de 2000 accidentes, desde el segundo, y los tres paneles muestran, de arriba abajo, cuántos micro-clusters tiene cada algoritmo, cuántos son nuevos respecto al corte anterior y cuántos del corte anterior han desaparecido. Como los cortes van por número de accidentes y no por fechas, los puntos se separan más en el tiempo cuando hay menos accidentes, lo que explica el hueco entre el corte 13 y el 14, que abarca todo el estado de alarma (banda gris).

![Figura 8. Micro-clusters, nuevos y desaparecidos en cada corte](figures/hotspot_changes.png)

**Figura 8.** Micro-clusters de CluStream (azul) y DenStream (naranja) en cada corte de 2000 accidentes, con los nuevos y los desaparecidos respecto al corte anterior. La banda gris es el estado de alarma.

Al tener siempre 100 micro-clusters, CluStream presenta el mismo número de nuevos y de desaparecidos en cada corte, mientras que DenStream varía entre 38 y 66 micro-clusters. El pico de 52 desaparecidos de DenStream al principio corresponde al final de su arranque, ya que en el primer corte tiene 98 micro-clusters y en el segundo 51. El punto situado justo después de la banda gris es el del estado de alarma, con 18 nuevos en DenStream, el segundo valor más alto, empatado con otros cuatro cortes, mientras que en CluStream ese punto no destaca. El resto de picos no coincide con ningún evento conocido y refleja la renovación habitual de los micro-clusters. Por lo tanto, el confinamiento solo deja una huella visible en DenStream, cuyo número de micro-clusters puede variar, mientras que en CluStream sus 25 cambios no se distinguen de los unos 22 que se producen en cualquier corte.

La Figura 9 sitúa los centros de los micro-clusters sobre el plano de Madrid, lo que permite ver qué representa cada algoritmo y si los puntos negros cambian de sitio. La figura tiene dos filas, CluStream arriba y DenStream abajo, y cuatro columnas, una por corte: los dos que rodean el estado de alarma (13 y 14), uno de principios de 2023 (38) y el último (76). Cada punto es el centro de un micro-cluster y su área crece con su peso, hasta el percentil 99 de los pesos. La escala es distinta para cada algoritmo, ya que en CluStream el peso es el número de accidentes absorbidos y en DenStream un peso que se desvanece con el tiempo. El fondo gris son todos los accidentes del flujo, que dibujan el callejero de la ciudad.

![Figura 9. Centros de los micro-clusters en cuatro cortes](figures/hotspot_maps.png)

**Figura 9.** Centros de los micro-clusters de CluStream (arriba) y DenStream (abajo) en los cortes 13, 14, 38 y 76, con un área que crece con su peso. El fondo gris son todos los accidentes del flujo.

CluStream reparte sus 100 micro-clusters por toda la ciudad, incluidas las afueras, con un radio de 0.78 km de mediana en los 76 cortes, por lo que representan barrios más que puntos negros. DenStream, en cambio, se queda con unos 50 micro-clusters de 0.21 km de radio mediano en las zonas más densas del centro, que sí se asemejan a puntos negros. Con un corte cada 2000 accidentes ninguno cae dentro de abril de 2020, de modo que el corte 14 resume el confinamiento completo: entre el 13 y el 14, DenStream pasa de 51 a 60 micro-clusters, mientras que en CluStream cambian 25, como en cualquier otro corte. El punto naranja grande al noreste del centro aparece en los cuatro cortes y corresponde al primer punto negro de DenStream en la Tabla 15, lo que ilustra que los puntos negros de DenStream se mantienen en el mismo sitio durante años.

### 7.2. Los 10 puntos negros con más peso al final

La Tabla 15 recoge, para cada algoritmo, los 10 micro-clusters con más peso del último corte, el 6 de septiembre de 2026. Los accidentes dentro del radio son los de todo el flujo, el distrito es el que más se repite entre ellos y las coordenadas x e y son UTM del huso 30, en km.

**Tabla 15.** Los 10 micro-clusters con más peso del último corte de cada algoritmo.

| Algoritmo | Puesto | x (km) | y (km) | Radio (km) | Peso | Accidentes dentro del radio | Distrito más repetido | % en ese distrito |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| CluStream | 1 | 445.43 | 4475.99 | 0.86 | 184.00 | 2783 | Ciudad Lineal | 92.81 |
| CluStream | 2 | 438.53 | 4476.21 | 1.11 | 179.00 | 3456 | Moncloa-Aravaca | 69.56 |
| CluStream | 3 | 443.32 | 4473.73 | 1.04 | 178.00 | 4790 | Retiro | 70.00 |
| CluStream | 4 | 441.59 | 4480.26 | 0.83 | 174.00 | 2503 | Chamartín | 45.94 |
| CluStream | 5 | 441.52 | 4478.26 | 0.85 | 170.00 | 3931 | Chamartín | 49.30 |
| CluStream | 6 | 437.58 | 4471.48 | 0.85 | 155.00 | 2361 | Carabanchel | 89.03 |
| CluStream | 7 | 439.05 | 4470.58 | 0.83 | 152.00 | 2317 | Carabanchel | 54.12 |
| CluStream | 8 | 441.31 | 4474.82 | 0.72 | 140.00 | 3993 | Centro | 40.12 |
| CluStream | 9 | 437.33 | 4469.44 | 0.97 | 138.00 | 1665 | Carabanchel | 98.74 |
| CluStream | 10 | 448.82 | 4475.83 | 0.83 | 129.00 | 1303 | San Blas-Canillejas | 99.08 |
| DenStream | 1 | 444.01 | 4477.07 | 0.54 | 497.80 | 1346 | Ciudad Lineal | 45.77 |
| DenStream | 2 | 441.48 | 4478.93 | 0.10 | 113.94 | 372 | Chamartín | 61.29 |
| DenStream | 3 | 442.42 | 4476.67 | 0.10 | 59.70 | 261 | Chamartín | 97.32 |
| DenStream | 4 | 439.09 | 4470.76 | 0.11 | 54.45 | 376 | Carabanchel | 58.24 |
| DenStream | 5 | 441.59 | 4474.59 | 0.09 | 51.73 | 336 | Retiro | 50.89 |
| DenStream | 6 | 440.31 | 4477.63 | 0.12 | 42.07 | 237 | Tetuán | 62.03 |
| DenStream | 7 | 438.52 | 4473.95 | 0.14 | 39.52 | 246 | Latina | 93.09 |
| DenStream | 8 | 443.20 | 4472.16 | 0.12 | 34.48 | 737 | Puente de Vallecas | 57.80 |
| DenStream | 9 | 441.20 | 4474.52 | 0.13 | 33.89 | 529 | Centro | 55.77 |
| DenStream | 10 | 441.06 | 4468.46 | 0.15 | 32.80 | 260 | Usera | 62.31 |

Los puntos negros de CluStream son zonas de 0.72 a 1.11 km de radio, con entre 1303 y 4790 accidentes dentro, y varias de ellas quedan a caballo entre dos distritos, ya que en tres el distrito más repetido no llega a la mitad de los accidentes. Los de DenStream, del segundo al décimo, son mucho más pequeños, de 0.09 a 0.15 km de radio, con entre 237 y 737 accidentes dentro en casi 8 años, lo que los acerca más a la idea de punto negro. En ambas listas aparecen Ciudad Lineal, Chamartín, Carabanchel, Retiro y Centro.

El primer punto negro de DenStream es la excepción, con 0.54 km de radio y un peso de 497.80, más de cuatro veces el del segundo. Este micro-cluster está presente en los 76 cortes, siempre a menos de 0.2 km del mismo sitio, y es el de más peso en 73 de ellos. Su radio es el máximo que permite DenStream, ya que un micro-cluster crece mientras su desviación sea de 0.3 km (ε) o menos, y el radio que da MOA es esa desviación multiplicada por 1.8.

## 8. Conclusiones

Los resultados indican que, con la información disponible en el momento del aviso, la etiqueta «con víctimas» se predice razonablemente bien y KSI no. Naive Bayes alcanzó una Kappa de 55.02 en «con víctimas», mientras que en KSI el mejor clasificador se quedó en 6.63, con un F1 por debajo del 8 %, y la tasa de aciertos del 97 % solo reflejó que un 2.57 % de los accidentes son KSI. Además, los modelos sencillos superaron a los conjuntos, ya que Naive Bayes y el Hoeffding Tree obtuvieron más Kappa que ARF y Leveraging Bagging en «con víctimas», y ARF tardó unas 1000 veces más y ocupó 1343 MB. Los dos clasificadores de clase desequilibrada, con su configuración por defecto, predijeron todavía menos KSI que Naive Bayes y fueron los más costosos, con hasta 1454.71 s y 6616.07 MB.

El confinamiento fue un cambio medible en los datos, aunque no en el error. Los accidentes por día cayeron de 61.78 a 18.71, la tasa de víctimas bajó al 32.95 % en abril de 2020 y los choques contra un obstáculo fijo pasaron del 13.50 % al 22.29 %. Sin embargo, el error de los clasificadores bajó, y la mezcla de tipos de accidente explica esa bajada. Con el error de cada tipo en 2019 y los tipos del estado de alarma, el error esperado de Naive Bayes fue del 20.46 %, frente a un 20.42 % real. Este resultado indica que se trató sobre todo de un cambio virtual, en la distribución de los atributos (*covariate shift*), y no de un cambio real, en la relación entre los atributos y la etiqueta (*concept drift*).

Por ello, ningún detector sobre el error identificó el confinamiento. Los detectores de MOA solo avisan cuando su entrada sube, y en este caso el error bajó, de modo que en «con víctimas» los seis SCD no cambiaron de modelo en ningún momento de los casi 8 años y dieron exactamente las mismas predicciones que su clasificador base. Por el contrario, sobre la etiqueta los tres detectores lo identificaron en abril de 2020, y ADWIN fue el más rápido (252 accidentes después del inicio del estado de alarma) y el único que detectó también la vuelta en junio. Fuera de 2020, las alarmas siguieron el cambio gradual, ya que casi todas fueron bajadas en invierno o a principios de la primavera, y desde 2024 cada año marcó un mínimo mensual nuevo. En KSI, reaccionar al cambio no mejoró los resultados, ya que DDM cambió de modelo varias veces en 2020 y la Kappa siguió en torno a 0 antes y después.

En el agrupamiento, la escala de los datos resultó determinante. Con coordenadas en km, DenStream necesitó un ε de cientos de metros, ya que con el valor por defecto (20 m) apenas formó clusters. CluStream identificó zonas amplias, de unos 0.8 km de radio, con una silueta mediana de 0.70, mientras que DenStream con ε = 0.3 km identificó sitios concretos, de unos 0.2 km, con la silueta mediana más alta, 0.80. El confinamiento también se reflejó en los puntos negros, aunque solo con DenStream, que tras el estado de alarma tuvo 18 micro-clusters nuevos, una cifra que solo un corte de los 75 superó, mientras que CluStream, que siempre mantiene 100 micro-clusters grandes, no lo notó. Finalmente, los puntos negros que se mantuvieron apenas se desplazaron (4 m de mediana entre cortes en DenStream), de modo que lo que cambió a lo largo del tiempo fue cuáles había.

## 9. Limitaciones

En primer lugar, los datos no incluyen la exposición. Los ficheros cuentan accidentes y no tráfico, por lo que, sin la intensidad de tráfico, no es posible saber si una zona tiene más accidentes porque es más peligrosa o porque pasan más vehículos. Esto implica que los puntos negros de la Sección 7 son zonas con muchos accidentes, no necesariamente zonas con mucho riesgo por vehículo, y tampoco se puede separar qué parte de la caída de accidentes del confinamiento corresponde a la reducción del tráfico.

En segundo lugar, los datos tienen huecos y algunas agrupaciones imperfectas. El tiempo es desconocido en un 12.59 % de los accidentes, del 11.61 % en 2019 al 13.32 % en 2026, y al tratarse como valor ausente el modelo no aprovecha la forma en que se rellena el parte, aunque tampoco sabe qué tiempo hacía en esos accidentes. Además, la marca de moto incluye a los 1282 conductores y pasajeros registrados como «otros vehículos con motor» o «sin motor», ya que la regla de agrupación busca el texto «moto» dentro del tipo de vehículo. Este error afecta a 1086 de los 34820 accidentes con moto (3.12 %).

Las agrupaciones de categorías se definieron con los datos de 2021 a 2026, aunque 2019 y 2020 tienen las mismas columnas y las mismas categorías, y el distrito y el tipo de accidente desconocidos son como mucho un 0.01 % de los accidentes de un año. Lo que cambia es la forma de apuntar algunos vehículos. La bici de pedaleo asistido pasa de 7 implicados en 2019 a 127 en 2020, aunque cuenta como bici igual que la convencional. Por su parte, el VMU eléctrico pasa de 75 implicados en 2019 a 577 en 2021, sin que estos datos permitan separar qué parte corresponde a un mayor uso del patinete y qué parte a un mejor registro.

En cuanto a KSI, hay pocos casos, un 2.57 % de los accidentes y entre 371 y 554 al año, de modo que la Kappa se mueve poco y en una ventana de 1000 accidentes hay unos 25 KSI. Asimismo, los clasificadores de clase desequilibrada solo se han probado con su configuración por defecto.

En lo que respecta al método, las fechas de los cambios son intervalos, ya que MOA da una muestra cada 500 accidentes (aproximadamente 9 días, aunque hasta 55 durante el confinamiento) y `EvaluateClustering` una cada 1000, de modo que solo dos caen dentro del estado de alarma. Además, se ha usado una sola configuración por clasificador, con los valores por defecto de MOA salvo las dos configuraciones ajustadas de agrupamiento, y cada configuración se ha ejecutado una vez, sin buscar la mejor configuración de cada clasificador. El seguimiento de los micro-clusters también es aproximado, ya que MOA no les asigna un identificador y se emparejan por distancia, con un máximo de 0.5 km.

Finalmente, el periodo de estudio es 2019–2026. Los ficheros de 2010 a 2018 tienen otro formato y habría que armonizarlos, por lo que se dejaron fuera, aunque se podrían incorporar en una ampliación del trabajo.

## Siglas

| Sigla | Significado |
| --- | --- |
| ADWIN | *ADaptive WINdowing*, detector de cambios con ventana adaptativa |
| ARF | *Adaptive Random Forest*, bosque aleatorio adaptativo |
| ARFF | *Attribute-Relation File Format*, formato de ficheros de entrada de MOA |
| CPU | Unidad central de procesamiento; aquí, el tiempo de procesador que mide MOA |
| CSV | Fichero de valores separados por un delimitador |
| DBSCAN | *Density-Based Spatial Clustering of Applications with Noise*, agrupamiento por densidad |
| DDM | *Drift Detection Method*, detector de cambios basado en la tasa de error |
| HAT | *Hoeffding Adaptive Tree*, árbol de Hoeffding adaptativo |
| KSI | *Killed or seriously injured*, accidente con algún fallecido o herido grave |
| MOA | *Massive Online Analysis*, plataforma de aprendizaje en línea |
| SCD | `SingleClassifierDrift`, clasificador con detector de cambios externo |
| SMOTE | *Synthetic Minority Over-sampling Technique*, generación de ejemplos sintéticos de la clase minoritaria |
| SSQ | *Sum of squared distances*, suma de las distancias al cuadrado de cada punto a su centro |
| UTM | Universal Transversal de Mercator, sistema de coordenadas en metros |
| VFDT | *Very Fast Decision Tree*, otro nombre del Hoeffding Tree |
| VMP | Vehículo de movilidad personal (patinetes y VMU) |
| VMU | Vehículo de movilidad urbana, la categoría del patinete eléctrico en los ficheros |

## Referencias

- Aggarwal, C. C., Han, J., Wang, J., & Yu, P. S. (2003). A framework for clustering evolving data streams. *Proceedings of the 29th International Conference on Very Large Data Bases (VLDB)*.
- Bifet, A., & Gavaldà, R. (2007). Learning from time-changing data with adaptive windowing. *Proceedings of the 2007 SIAM International Conference on Data Mining*.
- Bifet, A., & Gavaldà, R. (2009). Adaptive learning from evolving data streams. *Advances in Intelligent Data Analysis VIII (IDA 2009)*.
- Bifet, A., Holmes, G., Kirkby, R., & Pfahringer, B. (2010). MOA: Massive Online Analysis. *Journal of Machine Learning Research*, 11, 1601–1604.
- Bifet, A., Holmes, G., & Pfahringer, B. (2010). Leveraging bagging for evolving data streams. *Machine Learning and Knowledge Discovery in Databases (ECML PKDD 2010)*.
- Cao, F., Ester, M., Qian, W., & Zhou, A. (2006). Density-based clustering over an evolving data stream with noise. *Proceedings of the 2006 SIAM International Conference on Data Mining*.
- Chawla, N. V., Bowyer, K. W., Hall, L. O., & Kegelmeyer, W. P. (2002). SMOTE: Synthetic minority over-sampling technique. *Journal of Artificial Intelligence Research*, 16, 321–357.
- Cohen, J. (1960). A coefficient of agreement for nominal scales. *Educational and Psychological Measurement*, 20(1), 37–46.
- Domingos, P., & Hulten, G. (2000). Mining high-speed data streams. *Proceedings of the 6th ACM SIGKDD International Conference on Knowledge Discovery and Data Mining*.
- Ester, M., Kriegel, H.-P., Sander, J., & Xu, X. (1996). A density-based algorithm for discovering clusters in large spatial databases with noise. *Proceedings of the 2nd International Conference on Knowledge Discovery and Data Mining (KDD)*.
- Gama, J., Medas, P., Castillo, G., & Rodrigues, P. (2004). Learning with drift detection. *Advances in Artificial Intelligence (SBIA 2004)*.
- Gama, J., Sebastião, R., & Rodrigues, P. P. (2013). On evaluating stream learning algorithms. *Machine Learning*, 90(3), 317–346.
- Gomes, H. M., Bifet, A., Read, J., Barddal, J. P., Enembreck, F., Pfahringer, B., Holmes, G., & Abdessalem, T. (2017). Adaptive random forests for evolving data stream classification. *Machine Learning*, 106(9–10), 1469–1495.
- Page, E. S. (1954). Continuous inspection schemes. *Biometrika*, 41(1/2), 100–115.
- Rousseeuw, P. J. (1987). Silhouettes: A graphical aid to the interpretation and validation of cluster analysis. *Journal of Computational and Applied Mathematics*, 20, 53–65.
- Wang, B., & Pineau, J. (2016). Online bagging and boosting for imbalanced data streams. *IEEE Transactions on Knowledge and Data Engineering*, 28(12), 3353–3366.

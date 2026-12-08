# Grupo 4 · Accidentes de tráfico de Madrid como stream con cambios reales

Propuesta publicada en el foro de la asignatura y respuesta del profesor (José del Campo Ávila, 23-nov-2026). Es la especificación del trabajo final: el plan de [plan.md](plan.md) parte de aquí.

## Propuesta

**Datos.** Son los accidentes registrados por la Policía Municipal de Madrid de 2019 a 2026 (portal datos.madrid.es, dataset 300228). Cada accidente es una instancia del stream, en orden de fecha y hora. En total salen unos 152000 accidentes.

**Parte supervisada.** Con lo que se sabe en el momento del aviso, predecir si el accidente va a tener víctimas. Lo que se sabe es la hora, el día, el distrito, el tiempo, el tipo de accidente, los vehículos implicados y el número de personas. En la práctica serviría para decidir qué avisos atiende antes el SAMUR. Salen dos clasificaciones binarias:

- Con víctimas sí/no. La clase está bastante equilibrada, con en torno al 45 % de positivos.
- KSI sí/no (muertos o heridos graves). Está muy desequilibrada, en torno al 2.5 %. Aquí la accuracy engaña: un modelo que diga siempre "no" acierta el 97 %. Por eso se comparará con Kappa.

Los algoritmos a usar son Naive Bayes, Hoeffding Tree, HAT, ARF y Leveraging Bagging, con los detectores de cambio ADWIN, DDM y Page-Hinkley. La evaluación es prequential.

**Parte no supervisada.** Clustering en stream (CluStream y DenStream) sobre las coordenadas de cada accidente. La idea es ver cómo aparecen, se mueven y desaparecen los puntos negros de la ciudad.

**Por qué es un buen stream.** Los datos tienen cambios reales que se pueden medir:

- Abrupto. En abril de 2020, con el confinamiento, hubo 258 accidentes, frente a 1824 en abril de 2019 (−86 %). La proporción con víctimas bajó del 49 % al 33 %.
- Gradual. Los accidentes con víctimas pasan del 46 % en 2021 al 40 % en 2026. Los accidentes con bici suben del 4.4 % al 6.1 %.

**Relación con las tareas propuestas:**

- Dos tipos de aprendizaje, supervisado y no supervisado.
- Varios algoritmos y detectores de cambio.
- Preprocesamiento propio: grupos de vehículos, franjas horarias y niveles de gravedad.
- Si da tiempo, ampliar el periodo con 2010–2018, que viene en otro formato y hay que armonizar.

## Respuesta del profesor

> Me parece un buen trabajo por varias razones: temática, disponibilidad de datos, utilidad del conocimiento que se pretende extraer. Y la justificación me parece muy adecuada. También me parece correcto que se aborde en un primer momento la franja 2019-2026. En principio, con lo propuesto, descartaría ampliar el rango temporal (aunque está bien tenerlo como opción).

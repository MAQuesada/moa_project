# Trabajo final · Accidentes de Madrid como stream · Plan de implementación

> **Para agentes:** SUB-SKILL REQUERIDA: superpowers:subagent-driven-development (recomendada) o superpowers:executing-plans para ejecutar este plan tarea a tarea. Los pasos usan checkboxes (`- [ ]`) para el seguimiento.

**Objetivo:** montar el stream de accidentes de Madrid (2019 a septiembre de 2026), analizarlo en MOA y entregarlo en un notebook con su informe. El análisis tiene tres partes: clasificación prequential (con víctimas y KSI), detección de cambios y clustering de puntos negros.

**Arquitectura:**

- Python (pandas) descarga los CSV del portal y construye una tabla por accidente, en orden temporal. De esa tabla salen cuatro ARFF.
- Un script bash lanza todas las tareas de MOA con el binario 2024.07.0 y deja las salidas en `results/`.
- Una clase Java pequeña usa la API de MOA para volcar los micro-clusters cada cierto número de accidentes.
- El notebook lee los resultados, pone fecha a cada muestra y dibuja.

**Stack:** MOA 2024.07.0 (binario en `../moa-release-2024.07.0/lib`), Java 21 (`openjdk@21`, ya instalado) y Python 3.13 con uv (pandas, matplotlib, ipykernel, nbconvert, pytest).

**Spec:** [proposal.md](proposal.md), que recoge la propuesta del foro y la respuesta del profesor del 23-nov-2026.

## Restricciones globales

- **Periodo:** del 2019-01-01 al 2026-09-30. Septiembre es el último mes publicado (fichero del 5-nov-2026). 2010–2018 queda fuera: el profesor lo descarta «en principio», así que solo se recupera si sobra tiempo al final.
- **Instancia:** una instancia es un accidente (`num_expediente`), en orden de `fecha` + `hora`. Los empates se ordenan por `num_expediente`.
- **Etiquetas:**
  - `has_victims` = algún implicado con `cod_lesividad` ∈ {1, 2, 3, 4, 5, 6, 7}.
  - `is_ksi` = algún implicado con `cod_lesividad` 3 o 4.
  - Los códigos 14, vacío/`NULL` y 77 no cuentan como víctima.
- **Atributos:** solo los que se saben en el momento del aviso, y ninguno más:
  - `hour_band` (madrugada 0–6, mañana 7–14, tarde 15–20, noche 21–23), `weekday`, `month`, `district`, `accident_type`, `weather`, `n_persons`.
  - Las marcas de vehículo: `involves_pedestrian`, `involves_bicycle`, `involves_motorcycle`, `involves_moped`, `involves_pmv`, `involves_bus`, `involves_truck`.
  - `alcohol_any` va solo en el experimento extra: la prueba se hace en el lugar, después del aviso.
- **Categorías:** las mismas agrupaciones del EDA de Visual Data (`../../Visual Data analisis/visual-eda-copilot/notebooks/madrid_traffic_accidents_eda.ipynb`):
  - Celda 3: `norm`, `read_raw`.
  - Celda 5: `SEVERITY`, `ACCIDENT_TYPE`, `WEATHER`, `map_accident_type`, `map_vehicle`, `parse_coordinate`, `MADRID_BBOX_UTM`.
  - Celda 10: `involves_*`, que solo cuenta conductores y pasajeros.
- **Desconocidos como ausentes:** un `unknown` en `district`, `accident_type` o `weather` se escribe en el ARFF como `?` (valor ausente), no como categoría.
  - Motivo, medido el 2026-12-08: con el tiempo desconocido solo un 3 % de los accidentes tiene víctimas (n = 19346), frente a un ~50 % con el resto. Refleja cómo se rellena el parte, no algo que se sepa en el aviso.
  - Como categoría subía el Kappa de HT en `victims` de 53.53 a 56.32 sin que el modelo supiera nada más.
- **Coordenadas:** en km (UTM / 1000). Un 0 o un valor fuera de `MADRID_BBOX_UTM` cuenta como sin coordenadas.
- **MOA:** se usa el binario, sin Maven. Las rutas de los ARFF dentro de las tareas son relativas a `final_project/`, porque MOA parte la tarea por espacios y la ruta absoluta tiene espacios.
- **Idioma:**
  - Código, nombres de fichero, comentarios y logs, en inglés.
  - El notebook y el informe, en español, en forma impersonal y tono casual.
  - Números con 2 decimales como máximo, punto decimal y sin separador de miles.
- **Instalaciones:** todo lo que se instale se apunta en `../INSTALACIONES.md`, con cómo quitarlo.
- **Git:** la carpeta es un repositorio git. Al terminar cada tarea se propone un commit, que se hace cuando el usuario lo pide.

## Review Focus

1. **Expediente repetido en dos ficheros anuales.** El fichero de 2019 trae expedientes `2018S…`. Cada accidente debe salir una sola vez, con su fecha-hora más temprana. Test en la Tarea 2.
2. **Implicados de un accidente con distinta hora o distrito.** Se toman los datos de la fila con la fecha-hora más temprana, no de la primera que aparece en el fichero. Test en la Tarea 2.
3. **Una categoría que solo aparece al final del stream** (por ejemplo, un texto de tiempo nuevo en 2026). Debe estar declarada en la cabecera del ARFF; si no, MOA se para a mitad del stream. Test en la Tarea 3.
4. **Lanzar `experiments.sh` desde otra carpeta.** Debe dar lo mismo que lanzarlo desde la suya. Paso de verificación en la Tarea 4.
5. **Leer la columna de la clase equivocada en las métricas por clase.** `yes` es la clase 1 porque la cabecera declara `{no,yes}`. Test en la Tarea 5.

## Estructura de ficheros

```text
final_project/
  pyproject.toml, uv.lock          environment (uv)
  README.md                        how to reproduce from scratch
  docs/proposal.md                 spec
  docs/plan.md                     this plan
  src/download_data.py             portal CSVs 2019-2026 -> data/raw/<year>/accidents.csv + manifest
  src/accident_features.py         raw persons -> one row per accident (mappings, labels, order)
  src/build_streams.py             accidents -> data/streams/*.arff + *_index.csv
  src/moa_results.py               read MOA outputs, attach dates, per-class metrics
  src/hotspots.py                  match micro-clusters between snapshots
  java/HotspotSnapshots.java       MOA API: dump micro-clusters every N instances
  experiments.sh                   every MOA run -> results/
  tests/                           pytest
  final_project.ipynb              analysis notebook (deliverable)
  report.md -> report.pdf          report (deliverable)
  data/  results/  figures/  classes/   generated
```

## Reparto entre los dos

- **Primero, Tareas 1 a 3:** juntos, o una sola persona. Todo lo demás depende de ellas.
- **Después, en paralelo:**
  - Persona A: Tareas 4, 5 y 6 (parte supervisada y cambios).
  - Persona B: Tareas 7 y 8 (clustering).
- **Al final, Tarea 9:** juntos.

---

### Tarea 1: Entorno y descarga de 2019–2026

**Ficheros:**
- Crear: `pyproject.toml`, `src/download_data.py`, `README.md`
- Modificar: `../INSTALACIONES.md`

**Interfaces:**
- Produce: `data/raw/<year>/accidents.csv` para 2019…2026, tal cual vienen del portal, y `data/raw/manifest.csv` (`year, url, bytes, downloaded_at`).

- [ ] **Paso 1:** en `final_project/`, ejecutar `uv init --bare`, `uv add pandas matplotlib ipykernel nbconvert` y `uv add --dev pytest`. Apuntar en `INSTALACIONES.md` el `.venv` con su tamaño y que se quita con `rm -rf final_project/.venv`.
- [ ] **Paso 2:** implementar `download_accidents(years: list[int], raw_dir: Path) -> pd.DataFrame`, que devuelve el manifest.
  - Pide al CKAN `https://datos.madrid.es/api/3/action/package_show?id=300228-0-accidentes-trafico-detalle`.
  - Para cada año, elige el recurso con `format == "CSV"` y `description == f"Accidentes de tráfico {year}"`.
  - Puede partir de `fetch_package` de `visual-eda-copilot/src/download_data.py`.
  - CLI: `uv run python src/download_data.py --years 2019-2026`.
- [ ] **Paso 3:** ejecutarlo y comprobar:
  - Salen 8 ficheros.
  - Filas de datos sin la cabecera: 2019 = 51811 y 2020 = 32433 (medido el 2026-10-19).
  - El de 2026 es `accidentes-trafico-pmm-septiembre-2026.csv`.

### Tarea 2: Tabla por accidente

**Ficheros:**
- Crear: `src/accident_features.py`, `tests/test_accident_features.py`

**Interfaces:**
- Consume: `data/raw/<year>/accidents.csv`
- Produce:
  - `read_raw_year(path: Path) -> pd.DataFrame`: todo como `str`, con los nombres de columna normalizados como en `read_raw` del EDA.
  - `build_accidents(persons: pd.DataFrame) -> pd.DataFrame`: una fila por accidente, ordenada por `timestamp` y luego `accident_id`. Columnas: `accident_id, timestamp, hour_band, weekday, month, district, accident_type, weather, n_persons, involves_pedestrian, involves_bicycle, involves_motorcycle, involves_moped, involves_pmv, involves_bus, involves_truck, alcohol_any, x_km, y_km, has_victims, is_ksi`.
  - `load_accidents(raw_dir: Path, years: range) -> pd.DataFrame`: lee, concatena, construye y filtra del 2019-01-01 al 2026-09-30.

- [ ] **Paso 1:** escribir los tests. Cada uno parte de un DataFrame pequeño en formato raw, creado con un helper `make_persons(**columns)` dentro del propio fichero de test.

```python
def test_victim_labels_follow_injury_codes():
    acc = build_accidents(make_persons(cod_lesividad=["1", "7", "3", "4", "14", "NULL", "77"]))  # one accident each
    assert acc["has_victims"].tolist() == [True, True, True, True, False, False, False]
    assert acc["is_ksi"].tolist() == [False, False, True, True, False, False, False]

def test_one_row_per_accident_counts_persons():          # 3 persons, same expediente -> 1 row, n_persons == 3
def test_rows_sorted_by_timestamp_then_id():             # "23:00:00" and "9:10:00" same day -> 9:10 first
def test_duplicate_expediente_across_files_kept_once():  # same id in 2019 and 2020 files -> 1 row, earliest timestamp
def test_conflicting_rows_take_earliest_timestamp():     # district and hour_band come from the earliest person row
def test_involves_flags_ignore_pedestrians():            # pedestrian with tipo_vehiculo "Bicicleta" -> involves_bicycle False, involves_pedestrian True
def test_coordinates_in_km_and_outliers_missing():       # "440068,5" -> 440.0685; "0" -> NaN
```

- [ ] **Paso 2:** ejecutar `uv run pytest tests/test_accident_features.py -q`. Esperado: FAIL, porque el módulo no existe.
- [ ] **Paso 3:** implementar copiando los mapeos de las celdas 3, 5 y 10 del EDA. Un tiempo vacío o «Se desconoce» pasa a `unknown`, y un distrito vacío también.
- [ ] **Paso 4:** ejecutar `uv run pytest tests/test_accident_features.py -q`. Esperado: PASS.
- [ ] **Paso 5:** contrastar con el EDA, que es la línea base. Para 2021–2025, los accidentes por año y la tasa de `has_victims` deben coincidir con `visual-eda-copilot/data/processed/accidents_2021_2026.csv.gz`: conteos exactos y tasas a 3 decimales.
  - Si hay alguna diferencia, se explica antes de seguir.
  - Total esperado: en torno a 153600 accidentes. Son 21934 en 2019, 14172 en 2020 y 117540 de 2021 a septiembre de 2026, medidos el 2026-12-08.

### Tarea 3: ARFF para MOA

**Ficheros:**
- Crear: `src/build_streams.py`, `tests/test_build_streams.py`

**Interfaces:**
- Consume: `load_accidents` (Tarea 2)
- Produce:
  - `write_arff(frame: pd.DataFrame, path: Path, relation: str, nominal_domains: dict[str, list[str]], class_column: str | None) -> None`
  - `read_arff_header(path: Path) -> ArffHeader`, con `ArffHeader` como dataclass de `attributes: list[str]` y `domains: dict[str, list[str]]` (solo los nominales). La usan los tests.
  - En `data/streams/`:
    - Los ARFF `victims.arff`, `ksi.arff`, `victims_alcohol.arff` y `coordinates.arff`.
    - El índice `stream_index.csv` (`row, accident_id, timestamp`), que vale para los tres primeros ARFF.
    - El índice `coordinates_index.csv`, para el cuarto.
  - Codificación:
    - `n_persons` es numérico; el resto, nominal.
    - Los booleanos van como `{no,yes}`.
    - La clase es el último atributo, también `{no,yes}`.
    - `coordinates.arff` lleva `x_km, y_km` y una clase constante `class {all}`, y solo las filas con coordenadas.
      - La clase hace falta porque `EvaluateClustering` exige una clase nominal: sin ella falla con `Class attribute 'y_km' is not nominal!`.
      - Una constante no cambia ni la silueta ni el SSQ.
    - Los `unknown` de `district`, `accident_type` y `weather` van como `?` (ver «Desconocidos como ausentes»).
  - CLI: `uv run python src/build_streams.py`

- [ ] **Paso 1:** escribir los tests.

```python
def test_header_declares_every_value_in_data():         # a value present only in the last rows is declared
def test_victims_arff_has_no_label_or_outcome_columns():
    header = read_arff_header(streams_dir / "victims.arff")
    assert not {"n_victims", "n_ksi", "worst_severity", "is_ksi", "alcohol_any"} & set(header.attributes)
    assert header.attributes[-1] == "has_victims"
    assert header.domains["has_victims"] == ["no", "yes"]
def test_ksi_arff_excludes_has_victims():
def test_rows_follow_timestamp_order():
def test_coordinates_index_matches_arff_rows():          # same row count, same order
```

- [ ] **Paso 2:** ejecutar `uv run pytest tests/test_build_streams.py -q`. Esperado: FAIL.
- [ ] **Paso 3:** implementar `write_arff`, los cuatro ficheros y sus índices.
- [ ] **Paso 4:** ejecutar `uv run pytest -q`. Esperado: PASS, también los de la Tarea 2.
- [ ] **Paso 5:** comprobar que MOA lee el fichero entero. Desde `final_project/`:

  ```bash
  java -cp "../moa-release-2024.07.0/lib/*" moa.DoTask "EvaluatePrequential -l functions.MajorityClass -s (ArffFileStream -f data/streams/victims.arff) -f 10000"
  ```

  Esperado: en la última fila, `learning evaluation instances` es igual al número de filas de `stream_index.csv`, y la accuracy está en torno al 55 %.

### Tarea 4: Experimentos supervisados en MOA

**Ficheros:**
- Crear: `experiments.sh`

**Interfaces:**
- Consume: `data/streams/*.arff`
- Produce, con `<target>` ∈ {`victims`, `ksi`, `victims_alcohol`}:
  - `results/<target>/<run>.txt`: la línea `TASK: …` seguida de la salida CSV de MOA.
  - `results/<target>/<run>_predictions.csv`: lo que escribe la opción `-o`.

El patrón es el de `session7/lab7_experiments.sh`: `add_run NAME LEARNER` y `run_moa`, conserva los resultados que ya existen y admite nombres de corrida como argumentos. Hay tres diferencias:

- Se hace `cd "$SCRIPT_DIR"` antes de llamar a MOA, para que funcionen las rutas relativas.
- La carpeta de MOA sale de la variable `MOA_HOME`, que por defecto es `../moa-release-2024.07.0`. Así el compañero puede tenerlo en otro sitio.
- Java se lanza con `-javaagent:$MOA_HOME/lib/sizeofag-1.1.0.jar`. Sin él, `model serialized size (bytes)` y `model cost (RAM-Hours)` salen a 0 (medido el 2026-12-08).

La tarea es la misma en todas las corridas:

```text
EvaluatePrequential -l <learner> -s (ArffFileStream -f data/streams/<target>.arff)
  -e (WindowClassificationPerformanceEvaluator -w 1000 -p -r -f) -f 500
  -o results/<target>/<run>_predictions.csv
```

La ventana de 1000 accidentes son unas 2–3 semanas, y una muestra cada 500 es más o menos cada 9 días. Las opciones `-p -r -f` añaden precision, recall y F1 por clase; están comprobadas en MOA 2024.07.0.

| Grupo | Learners | Targets |
|---|---|---|
| Líneas base | `functions.NoChange`, `functions.MajorityClass` | victims, ksi |
| Modelos | `bayes.NaiveBayes`, `trees.HoeffdingTree`, `trees.HoeffdingAdaptiveTree`, `meta.AdaptiveRandomForest`, `meta.LeveragingBag` | victims, ksi |
| Detectores | `(drift.SingleClassifierDrift -l <NB o HT> -d <ADWINChangeDetector, DDM o PageHinkleyDM>)`: 6 combinaciones | victims, ksi |
| Clase desequilibrada | `meta.imbalanced.OnlineUnderOverBagging`, `meta.imbalanced.OnlineSMOTEBagging` | ksi |
| Variable extra | `trees.HoeffdingTree`, `meta.AdaptiveRandomForest` | victims_alcohol |

En total son 30 corridas. Cada una se llama `<target>_<learner>`, por ejemplo `victims_majority`, `ksi_ht` o `ksi_scd_ht_ddm`. MOA es determinista con las semillas por defecto, así que basta con una corrida por configuración, como en los labs.

**Memoria (añadido el 2026-12-09, tras la revisión de las Tareas 4–5).** Con Java 21, el agente `sizeofag` no ve dentro de los objetos de `java.util` y `java.lang`, y el tamaño del modelo sale de 4 a 36 veces más pequeño. Con `--add-opens java.base/java.util=ALL-UNNAMED --add-opens java.base/java.lang=ALL-UNNAMED` lo mide bien. El problema es que medir un conjunto grande cada 500 accidentes cuesta más que entrenarlo, y MOA lo suma al tiempo: ARF en `victims` pasa de 663 a 8252 s de CPU, con las mismas predicciones. Por eso hay un segundo grupo, `<run>_memory`, con las mismas 30 configuraciones, `--add-opens`, `BasicClassificationPerformanceEvaluator` y una muestra cada 10000 accidentes, que deja el tamaño en `results/memory/<run>.txt`. Las supervisadas siguen sin `--add-opens`: dan el tiempo y las métricas, y su columna de tamaño no se usa.

- [ ] **Paso 1:** escribir `experiments.sh` con esas 30 corridas.
- [ ] **Paso 2:** lanzar una corrida desde otra carpeta, por ejemplo `cd ~ && ".../final_project/experiments.sh" victims_majority`. Esperado: el mismo `.txt` que lanzándola desde `final_project/`.
- [ ] **Paso 3:** lanzar todas. Comprobar dos cosas en cada `.txt`: que tiene la cabecera `learning evaluation instances` y que su última fila llega al número de filas del ARFF. Apuntar el tiempo total.
- [ ] **Paso 4:** apuntar el formato de las líneas de `-o` (columnas y separador) y los nombres exactos de las columnas por clase que imprime MOA. La Tarea 5 los fija como constantes.

### Tarea 5: Lectura de resultados con fechas

**Ficheros:**
- Crear: `src/moa_results.py`, `tests/test_moa_results.py`

**Interfaces:**
- Consume: `results/**`, `data/streams/stream_index.csv`
- Produce:
  - `read_moa_output(path: Path) -> pd.DataFrame`: se salta la línea `TASK:`, el banner y los avisos de MOA, y deja las columnas tal cual.
  - `attach_dates(samples: pd.DataFrame, index: pd.DataFrame) -> pd.DataFrame`: añade a cada muestra el `timestamp` de la instancia número `learning evaluation instances`.
  - `change_dates(samples: pd.DataFrame, column: str = "Change detected") -> pd.DataFrame`: devuelve las muestras con un valor > 0, con `timestamp, n_changes`.
    - Ojo: en MOA esa columna cuenta los cambios dentro de cada intervalo de muestreo, no es un acumulado. Se ve en `session7/results/ex4_scd_nb.txt`, n = 200 muestras.
  - `class_metric(samples: pd.DataFrame, metric: str, class_index: int) -> pd.Series`: `metric` ∈ {`Precision`, `Recall`, `F1 Score`}.
    - Lee la columna `f"{metric} for class {class_index} (percent)"`, que es el nombre exacto que imprime MOA, por ejemplo `F1 Score for class 1 (percent)`.
    - MOA escribe `?` cuando la métrica no está definida (sin positivos en la ventana), así que se lee con `na_values="?"`.
    - `learning evaluation instances` sale como `153646.0`: hay que pasarlo a entero antes de buscar en el índice.
  - `read_predictions(path: Path) -> pd.DataFrame` con `predicted, actual`.

- [ ] **Paso 1:** escribir los tests. Los textos de MOA de prueba son líneas reales copiadas de `session7/results/ex4_scd_nb.txt` y de una salida de la Tarea 4.

```python
def test_reader_skips_task_line_banner_and_warnings():
def test_attach_dates_maps_instance_count_to_timestamp():  # sample at 500 -> timestamp of row 500 of the index
def test_change_dates_keeps_only_positive_counts():        # [0, 7, 1, 0, 2] -> 3 rows, n_changes [7, 1, 2]
def test_class_metric_reads_yes_column():                  # class_index=1 picks the column for "yes", not "no"
def test_read_predictions_parses_moa_format():
```

- [ ] **Paso 2:** ejecutar `uv run pytest tests/test_moa_results.py -q`. Esperado: FAIL.
- [ ] **Paso 3:** implementar.
- [ ] **Paso 4:** ejecutar `uv run pytest -q`. Esperado: PASS.

### Tarea 6: Notebook, parte supervisada y cambios

**Ficheros:**
- Crear: `final_project.ipynb` (secciones 1 a 6), `figures/`

**Interfaces:**
- Consume: `src/moa_results.py`, `results/{victims,ksi,victims_alcohol}/`, `data/streams/stream_index.csv`

Los eventos de referencia se dibujan como bandas sombreadas en todas las figuras con eje de fechas:

- Estado de alarma: del 2020-03-14 al 2020-06-21.
- Filomena: del 2021-01-08 al 2021-01-10.

Secciones:

1. **Conceptos básicos.** Evaluación prequential y ventana; accuracy frente a Kappa, Kappa temporal y Kappa M; ADWIN, DDM y Page-Hinkley; qué hace `SingleClassifierDrift`; cómo se adaptan HAT y ARF por dentro; por qué la clase desequilibrada cambia la forma de medir.
2. **Datos y preprocesado.**
   - De personas a accidentes.
   - Por qué se deja fuera el alcohol.
   - La tabla de contraste con el EDA (Tarea 2, paso 5).
   - El artefacto del tiempo desconocido: por qué va como valor ausente y cuánto inflaba el Kappa.
   - La tasa de víctimas y de bicis por año: es el cambio gradual de la propuesta.
3. **Con víctimas.**
   - Tabla final por learner: accuracy, Kappa, Kappa temporal, tiempo y memoria.
   - Kappa en ventana a lo largo del tiempo, con eje de fechas.
4. **KSI.**
   - La misma tabla, más recall, precision y F1 de la clase `yes`.
   - `MajorityClass` como ejemplo de que la accuracy engaña: en torno al 97 %, con Kappa 0.
   - Qué aportan los dos learners para clase desequilibrada.
5. **Cambios.**
   - Fechas en las que salta cada detector con cada learner, frente a los eventos.
   - Qué detector ve antes el confinamiento.
   - Cuántas alarmas da fuera de 2020.
   - Si el learner que reacciona recupera Kappa antes que el que no reacciona.
6. **Variable extra.** Kappa con y sin `alcohol_any`, con HT y con ARF.

**Detectores sobre la etiqueta (añadido el 2026-12-09).** En `victims` ningún `SingleClassifierDrift` salta en todo el stream: durante el confinamiento el error del clasificador baja, y los detectores de MOA solo avisan cuando el error sube. Para la sección 5 se decidió explicarlo con una figura de 2019–2021 (accidentes por día, tasa de víctimas y error mensual) y, además, pasar los mismos detectores sobre la etiqueta:

- `java/LabelDetectors.java` lee un ARFF con `ArffFileStream` y le pasa a `ADWINChangeDetector`, `DDM` y `PageHinkleyDM`, con su configuración por defecto, la etiqueta `y` (para ver si sube la tasa de «sí») y `1 − y` (para ver si baja).
- Escribe `detector,direction,row` en `results/drift/<target>_labels.csv`. `experiments.sh` lo compila en `classes/` y lo lanza con las corridas `victims_labels` y `ksi_labels`.
- `src/moa_results.py` añade `read_label_detections(path, index)`, que pone la fecha a cada detección, y `period_means(values, index, freq)`, para las medias por semana o por mes.

- [ ] **Paso 1:** escribir las secciones 1 a 6.
- [ ] **Paso 2:** ejecutar `uv run jupyter nbconvert --to notebook --execute --inplace final_project.ipynb`. Esperado: termina sin errores y las figuras quedan en `figures/`.

### Tarea 7: Clustering con métricas en MOA

**Ficheros:**
- Modificar: `experiments.sh` (grupo `clustering`)

**Interfaces:**
- Consume: `data/streams/coordinates.arff`
- Produce: `results/clustering/<run>.csv`

La tarea es esta:

```text
EvaluateClustering -l <clusterer> -s (FileStream -f data/streams/coordinates.arff) -i -1 -q -h -d results/clustering/<run>.csv
```

Así se miden SSQ y silueta. Son métricas internas, porque no hay clase de referencia.

Tres cosas medidas el 2026-12-08:

- **Sin `-c`.** La clase constante es el último atributo, que es lo que `FileStream` toma por defecto.
- **CluStream va con `-M`**, para evaluar los micro-clusters.
  - Sin `-M`, MOA hace k-means sobre ellos con k igual al número de clases, que es 1. Sale silueta 1.0 en todas las filas, y no significa nada.
  - Con `-M`, el SSQ va de 284 a 396 y la silueta está en torno a 0.70.
- **El fichero de salida** tiene el formato `Nr;Event;SSQ;SilhCoeff;`: separado por `;`, con un `;` al final.
  - Hay una fila cada 1000 instancias (el `-h` de `FileStream`), así que salen 153 filas para 153605 accidentes.
  - Las últimas 605 instancias no se evalúan.
  - La salida solo está en ese fichero: redirigir con `>` no sirve.

Los clusterers son `clustream.Clustream` y `denstream.WithDBSCAN`:

- **Primera pasada:** con los valores por defecto.
- **Segunda pasada:** con dos ajustes.
  - El horizonte de CluStream, para que cubra unos 3 meses de accidentes (≈ 5000 instancias).
  - El radio de DenStream (`epsilon`), en 0.3 km, porque las coordenadas van en km.
- Antes de lanzar la segunda pasada, sacar los nombres exactos de las opciones con `jshell`, con `new moa.clusterers.clustream.Clustream().getOptions().getHelpString()`. Es lo mismo que se hizo para `EvaluateClustering` el 2026-12-08.

- [ ] **Paso 1:** añadir las 4 corridas, 2 clusterers por 2 configuraciones.
- [ ] **Paso 2:** lanzarlas. Comprobar que cada CSV tiene las columnas `SSQ` y `SilhCoeff` y 153 filas (153605 // 1000).
  - Con los valores por defecto, DenStream da `Infinity` en el SSQ de algunas filas y silueta 1.0 en 31 de 153. Se comenta en el notebook.

### Tarea 8: Puntos negros a lo largo del tiempo, con la API de MOA

**Ficheros:**
- Crear: `java/HotspotSnapshots.java`, `src/hotspots.py`, `tests/test_hotspots.py`
- Modificar: `experiments.sh` (compilar y lanzar), `final_project.ipynb` (sección 7)

**Interfaces:**
- Consume: `data/streams/coordinates.arff`, `data/streams/coordinates_index.csv`
- Produce:
  - La clase Java:
    - Uso: `java -cp "classes:../moa-release-2024.07.0/lib/*" HotspotSnapshots <arff> "<clusterer cli>" <every> <out.csv>`.
    - Escribe el CSV `snapshot, instances, cluster, x_km, y_km, radius_km, weight` con los micro-clusters de `getMicroClusteringResult()` cada `<every>` instancias.
    - Antes de entrenar, cada instancia pierde la clase constante con `inst.deleteAttributeAt(inst.classIndex())`, como hace `BatchCmd`.
      - Si no, CluStream toma 3 dimensiones (`Clustream.java:80`) y el radio sale encogido a 2/3.
    - Crea el clusterer con `ClassOption.cliStringToObject(cli, Clusterer.class, null)`, así se usan las mismas cadenas que en la Tarea 7.
    - Se compila con `javac -cp "../moa-release-2024.07.0/lib/*" -d classes java/HotspotSnapshots.java`, como en `session5/lab5_experiments.sh`.
  - `match_snapshots(previous: pd.DataFrame, current: pd.DataFrame, max_distance_km: float = 0.5) -> pd.DataFrame`.
    - Cada cluster de `current` sale como `persists` o `new`.
    - Los de `previous` que se quedan sin pareja salen como `gone`.
    - El emparejamiento es 1 a 1, del par más cercano al más lejano.
  - Las corridas son CluStream y DenStream con su segunda configuración de la Tarea 7, con `every = 2000` (unas 5 semanas).

- [ ] **Paso 1:** escribir los tests.

```python
def test_identical_centres_persist():
def test_centre_moved_600m_is_new_and_old_is_gone():   # max_distance_km=0.5
def test_matching_is_one_to_one():                       # two current near one previous -> one persists, one new
```

- [ ] **Paso 2:** ejecutar `uv run pytest tests/test_hotspots.py -q`. Esperado: FAIL.
- [ ] **Paso 3:** implementar `match_snapshots`.
- [ ] **Paso 4:** ejecutar `uv run pytest -q`. Esperado: PASS.
- [ ] **Paso 5:** escribir `HotspotSnapshots.java`, compilarlo y lanzarlo desde `experiments.sh`. Esperado: un CSV por clusterer, con `instances` creciendo de 2000 en 2000.
- [ ] **Paso 6:** escribir la sección 7 del notebook:
  - Mapas de los centros, con el tamaño del punto según el peso, en 4 cortes: enero de 2020, abril de 2020, enero de 2023 y septiembre de 2026.
  - Serie del número de micro-clusters y de los nuevos y desaparecidos en cada corte, con las bandas de eventos.
  - Los 10 puntos negros con más peso en el último corte, con el distrito que más se repite entre los accidentes a menos de su radio.
  - Comparación de CluStream y DenStream con SSQ y silueta (Tarea 7).

### Tarea 9: Conclusiones y entrega

**Ficheros:**
- Modificar: `final_project.ipynb` (sección 8), `README.md`
- Crear: `report.md` y `report.pdf`

- [ ] **Paso 1:** escribir la sección 8 del notebook, de conclusiones y limitaciones:
  - Las categorías de 2019–2020 frente a las de 2021 en adelante.
  - No hay exposición real: falta la intensidad de tráfico.
  - El tiempo meteorológico es desconocido en un 12–13 % de los accidentes.
  - Hay pocos KSI positivos.
  - 2010–2018 se queda como opción, como dijo el profesor.
- [ ] **Paso 2:** escribir `report.md` a partir del notebook y pasarlo a PDF con la skill `md-to-pdf`.
- [ ] **Paso 3:** escribir en `README.md` cómo reproducir todo desde cero: `uv sync`, descarga, `build_streams`, `experiments.sh` y notebook.
- [ ] **Paso 4:** reproducir en limpio. Borrar `data/`, `results/`, `figures/` y `classes/` y repetir los pasos del README. Esperado: las mismas cifras en el notebook.

# Accidentes de Madrid como stream con cambios reales

Trabajo final de Aprendizaje Online (grupo 4). Los accidentes de tráfico de Madrid de 2019 a septiembre de 2026 se tratan como un stream en MOA:

- **Clasificación prequential:** ¿el accidente tendrá víctimas? ¿Algún herido grave o fallecido (KSI)?
- **Detección de cambios:** el confinamiento de 2020 y los cambios graduales.
- **Clustering de puntos negros.**

La propuesta aprobada está en [docs/proposal.md](docs/proposal.md) y el plan de trabajo en [docs/plan.md](docs/plan.md).

## Qué hace falta en el ordenador antes de empezar

| Qué | Versión | Para qué | Cómo comprobarlo |
|---|---|---|---|
| [git](https://git-scm.com) | cualquiera reciente | clonar y versionar | `git --version` |
| [uv](https://docs.astral.sh/uv/getting-started/installation/) | reciente (probado con 0.11) | crea el entorno con Python 3.13 (fijado en `.python-version`) e instala las librerías de `uv.lock`; si no hay Python 3.13, lo descarga solo | `uv --version` |
| Java **JDK** (no basta el JRE: hace falta `javac`) | 21 o superior | ejecutar MOA y compilar la clase Java del clustering | `java -version` y `javac -version` |
| bash | la del sistema | los scripts de experimentos (`experiments.sh`) | `bash --version` |
| MOA | 2024.07.0, el binario ([zip de 67 MB](https://github.com/Waikato/moa/releases/download/2024.07.0/moa-release-2024.07.0-bin.zip)) | los experimentos | `ls ../moa-release-2024.07.0/lib/moa.jar` |
| Conexión a internet | — | descargar los datos de [datos.madrid.es](https://datos.madrid.es/dataset/300228-0-accidentes-trafico-detalle) | — |

**Dónde va MOA.** El zip se descomprime **al lado** de esta carpeta, no dentro:

```text
aprendizaje online/
  moa-release-2024.07.0/   <- MOA binary (bin/, lib/, ...)
  final_project/           <- this repository
```

**Cómo instalar Java:**

- **macOS (Homebrew):** `brew install openjdk@21`. Esta versión no se enlaza sola en el `PATH`, así que hay que añadir estas dos líneas a `~/.zshrc` y abrir una terminal nueva:

  ```bash
  export JAVA_HOME="$(brew --prefix openjdk@21)/libexec/openjdk.jdk/Contents/Home"
  export PATH="$JAVA_HOME/bin:$PATH"
  ```

- **Linux (Debian/Ubuntu):** `sudo apt install openjdk-21-jdk`.
- **Windows:** usar [WSL 2](https://learn.microsoft.com/windows/wsl/install) con Ubuntu y seguir los pasos de Linux dentro de WSL. Los scripts son de bash, y el classpath de Java usa `:`, que en Windows nativo sería `;`.

**Espacio en disco:** unos 215 MB para el entorno de Python (`.venv/`) y unos 70 MB para los datos descargados (`data/raw/`).

Las rutas con espacios no son un problema: todos los comandos usan rutas relativas a esta carpeta.

## Puesta en marcha

Desde esta carpeta:

```bash
uv sync                                            # create .venv with the exact versions in uv.lock
uv run python src/download_data.py --years 2019-2026   # data/raw/<year>/accidents.csv + manifest.csv
uv run python src/build_streams.py                # data/streams/*.arff + index files (153646 accidents)
uv run pytest -q                                   # tests
./experiments.sh                                   # MOA runs -> results/ (only the missing ones; see below)
```

**Experimentos.** `experiments.sh` lanza las 30 corridas supervisadas de MOA.

- Cada corrida deja dos ficheros en `results/<target>/`: `<run>.txt` con las muestras y `<run>_predictions.csv` con la predicción de cada accidente.
- `results/` sí está versionado, así que no hace falta repetirlas. El script se salta las que ya tienen resultado.
- Para repetir una corrida concreta: `./experiments.sh victims_ht`.
- Todas juntas tardan unos 70 minutos (medido el 2026-12-08). Casi todo ese tiempo se lo llevan cinco: SMOTE Bagging (24 min), Under-Over Bagging (17 min) y las tres de Adaptive Random Forest (11 min cada una). El resto tardan segundos.
- Si MOA no está al lado del repositorio: `MOA_HOME=/ruta/a/moa-release-2024.07.0 ./experiments.sh`.

`data/` no se versiona: cada uno la regenera con los comandos de arriba. Los streams salen en `data/streams/`. Hay tres ARFF de clasificación (`victims`, `ksi` y `victims_alcohol`) y uno de coordenadas para el clustering, cada uno con un índice que da la fecha de cada instancia. El fichero de 2026 que hay en el portal cambia cada mes. Para que los resultados coincidan, el stream se corta el 2026-09-30.

## Estado

| Tarea del plan | Estado |
|---|---|
| 1. Entorno y descarga de 2019–2026 | Hecha |
| 2. Tabla por accidente | Hecha: coincide con el EDA en 2021–2026 |
| 3. ARFF para MOA | Hecha: MOA lee los 153646 accidentes |
| 4. Experimentos supervisados en MOA | Hecha: 30 corridas en `results/`, todas llegan a 153646 instancias |
| 5. Lectura de resultados con fechas | Hecha: `src/moa_results.py` |
| 6. Notebook, parte supervisada y cambios | Pendiente |
| 7–8. Clustering y puntos negros | Pendiente |
| 9. Conclusiones y entrega | Pendiente |

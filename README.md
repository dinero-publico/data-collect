# Dinero Público · datos

Descarga los datos oficiales del gasto público en España **tal como los publica cada fuente, sin ningún tratamiento**.

> **Datos personales.** Los originales de subvenciones, concesiones y contratos contienen nombres y NIF de personas físicas: **no se deben publicar**. `originales/` está en `.gitignore`.

## Uso

Necesita Python 3.12 o posterior.

```bash
pip install requests beautifulsoup4
python -m recoleccion pge entregas                    # se guardan en originales/
python -m recoleccion estado --carpeta /otra/carpeta  # o con la variable ORIGINALES
```

| Tipo | Qué descarga | Fuente |
|---|---|---|
| `estado` | Ejecución mensual del Estado, un Excel por año | IGAE |
| `pge` | Presupuestos Generales del Estado consolidados, la edición más reciente | SEPG |
| `entregas` | Entregas a cuenta a las comunidades, un Excel por año. Solo responde desde España | SGFAL |
| `ccaa` | Presupuestos de cada comunidad, dos Excel por comunidad y año | SGCIEF |
| `cofog` | Gasto por función de cada administración y detalle anual por comunidad | IGAE |
| `poblacion` | Población por comunidad | INE |
| `subvenciones` | Grandes beneficiarios y subvenciones a partidos, por año | BDNS |
| `concesiones` | Concesiones de los 1.000 mayores beneficiarios de cada año y sus convocatorias. Necesita `subvenciones` | BDNS |
| `contratos` | Licitaciones, un ZIP de 110-300 MB por mes desde enero de 2025 | Plataforma de Contratación |

## Cómo funciona

- **Solo se guarda la última versión** de cada fichero, y nunca se modifica su contenido.
- **Una copia buena no se pierde.** La nueva la sustituye cuando ha llegado entera y es del tipo esperado (Excel, ZIP o JSON), no una página de error.
- **Lo que ya no cambia no se repite:** los años cerrados en `ccaa`, `subvenciones` y `concesiones`, y los meses cerrados en `contratos`. En las subvenciones es imprescindible, porque la BDNS retira los datos a los cuatro años.
- **`concesiones` se completa en varias ejecuciones**, para no abusar de la API: cada una sigue donde se quedó la anterior.
- **Si algo falla, el resto continúa** y el comando termina con error, para que el CronJob aparezca como fallido.

## Código

```
recoleccion/
  __main__.py                  línea de comandos y qué función descarga cada tipo de dato
  hacienda.py                  estado, cofog, pge y entregas
  ine.py                       poblacion
  presupuestos_autonomicos.py  ccaa
  subvenciones.py              subvenciones y concesiones
  contratos.py                 contratos
  comun.py                     lo que comparten varias fuentes: fechas y lectura de JSON y páginas web
  descarga.py                  cómo se descarga y se guarda un fichero
deploy/
  Dockerfile          imagen
  recursos.yaml       un CronJob por tipo de dato, el disco y la red
  kustomization.yaml  lo común a todos los CronJobs y el nombre de la imagen
```

**Añadir un tipo de dato:** su función en el módulo de su fuente, su entrada en `FUENTES` (`__main__.py`) y su CronJob en `deploy/recursos.yaml`.

## Despliegue en Kubernetes

Construye la imagen, súbela a tu registro y pon su nombre y etiqueta en `deploy/kustomization.yaml`:

```bash
docker build -f deploy/Dockerfile -t recoleccion .
kubectl create namespace dinero-publico    # solo la primera vez
kubectl diff -k deploy/                    # qué cambiaría
kubectl apply -k deploy/
kubectl -n dinero-publico create job --from=cronjob/descargar-poblacion prueba-poblacion    # lanzar uno a mano
```

Los originales se guardan en un disco del clúster (PVC `originales`). `kubectl delete -k deploy/` también lo borra.

## La web actual

[La web](https://dinero-publico.github.io/) no usa todavía estos originales. Lee los JSON que genera la herramienta anterior, que sigue en la rama [`main`](https://github.com/dinero-publico/data-collect/tree/main). **No fusiones esta rama con `main` hasta sustituirla:** aquí esa herramienta ya no está y la web dejaría de actualizarse.

## Licencia

Código: MIT (ver [LICENSE](LICENSE)). Datos: de cada organismo, según sus condiciones de reutilización ([Hacienda](https://www.hacienda.gob.es/es-ES/Paginas/Avisolegal.aspx), [INE](https://www.ine.es/aviso_legal), [BDNS](https://www.infosubvenciones.es/bdnstrans/GE/es/avisolegal)).

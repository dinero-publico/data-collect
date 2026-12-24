"""Envío de las fuentes al servidor propio. Necesita requirements-plataforma.txt.

  carga.py      una carga: originales a Garage, registros brutos a Kafka y su control
  poblacion.py  registros brutos del INE
  contratos.py  registros brutos de la Plataforma de Contratación

Los registros brutos llevan los valores tal como vienen: sin convertir importes ni
interpretar códigos. Las personas físicas se disocian aquí, antes de salir de la recolección.
"""
# Fuentes que se pueden emitir. Cada una tiene su CronJob en deploy/cronjobs/.
FUENTES = ("poblacion", "contratos")

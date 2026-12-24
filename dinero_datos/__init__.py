"""Dinero Público · recolección de los datos oficiales del gasto público.

  fuentes/      recopilar: descarga, lectura y comprobaciones de cada fuente
  plataforma/   envío al servidor propio: originales a Garage y registros a Kafka
  publicacion/  publicación actual en GitHub Pages (JSON, catálogo y Parquet)

fuentes/ no sabe adónde van los datos, y plataforma/ y publicacion/ no dependen entre sí.
"""

"""Contratos públicos: licitaciones de la Plataforma de Contratación del Sector Público.

Fuente: datos abiertos de la Plataforma (PLACSP, Ministerio de Hacienda). Cada mes se publica
un ZIP con los ficheros ATOM (formato CODICE) de todas las licitaciones alojadas en la
Plataforma que cambiaron ese mes: una misma licitación aparece en cada mes en que cambió y
vale su última versión.

  https://www.hacienda.gob.es/es-ES/GobiernoAbierto/Datos%20Abiertos/Paginas/LicitacionesContratante.aspx

Cubre los perfiles del contratante alojados en la Plataforma (Administración General del
Estado, buena parte de las entidades locales y algunas comunidades). No incluye las
plataformas autonómicas agregadas ni los contratos menores, que se publican aparte.

  descarga.py  ZIP mensuales → raw/contratos/
  codice.py    lectura de los ATOM y listas de códigos
"""

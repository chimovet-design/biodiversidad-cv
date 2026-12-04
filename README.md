# BIODIVERSIDAD CV — versión 0.3

Añade exportación de un expediente único JSON para interoperabilidad con una aplicación externa.

## Contenido JSON
- Identificación del coto y geometría GeoJSON (WGS84).
- Cuadrículas UTM de 1 km y 10 km.
- Inventarios de taxones por resolución.
- Registros BDB asociados a cada nivel de cuadrícula.
- Datos agregados para gráficos.
- Fuentes, metodología y limitaciones.
- Campos de categorías legales y distribución de especies protegidas reservados, pendientes de integración y validación de fuentes.

## Actualización
Sustituye `app.py` y `requirements.txt` en GitHub. Archivo principal Streamlit: `app.py`.
No subas el archivo Darwin Core ni las cartografías al repositorio.

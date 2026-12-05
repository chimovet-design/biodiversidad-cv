# BIODIVERSIDAD CV · versión 0.5.1

Actualización de la aplicación para trabajar con archivos oficiales almacenados en Google Drive mediante el conector de Apps Script.

## Contenido
- `app.py`: aplicación Streamlit.
- `drive_connector.py`: cliente del conector de Google Drive.
- `requirements.txt`: dependencias.

## Configuración en Streamlit Cloud
En Settings → Secrets deben existir `DRIVE_CONNECTOR_URL` y `DRIVE_ACCESS_TOKEN`. No incluir estos valores en GitHub ni compartirlos en capturas.

## Importante
Antes de publicar esta versión, actualizar la función `downloadChunk_` del proyecto Apps Script con el parche `PARCHE_DESCARGA_PARCIAL.gs.txt`. La nueva función utiliza descargas parciales HTTP Range para no cargar el archivo BDBCV completo en memoria en cada petición. Después, guardar y crear una nueva versión de la implementación web.

Los datos de BDBCV, cartografía y expedientes no deben subirse al repositorio público.

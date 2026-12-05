# BIODIVERSIDAD CV — versión 0.4.0

## Novedades
- Carga de cartografía de cotos, cuadrículas UTM 1 km y UTM 10 km.
- Clasificación automática con los campos `kingdom`, `phylum`, `class`, `order` y `family` del Darwin Core BDBCV.
- Apartados independientes de flora y fauna, con taxones destacados y fauna por clase.
- UTM 1 km y 10 km calculados y exportados por separado.
- Exportación de JSON completo, CSV de ocurrencias y anexo PDF.
- Listado Excel opcional para cruzar referencias de estado legal.
- No se guardan los archivos cargados en el repositorio.

## Instalación / despliegue
En Streamlit Community Cloud, el repositorio debe contener `app.py` y `requirements.txt` en la raíz. Sustituye esos archivos por los de esta versión y reinicia la aplicación.

## Archivos de entrada
1. GeoPackage oficial de espacios cinegéticos.
2. GeoPackage de cuadrículas UTM 1 × 1 km.
3. GeoPackage de cuadrículas UTM 10 × 10 km.
4. ZIP Darwin Core Archive BDBCV con `occurrence.txt`.
5. Opcional: Excel de especies con columnas de nombre científico y estado legal.

## Precauciones
Los registros asociados a cuadrículas que intersectan el perímetro no prueban presencia dentro del coto. Los recuentos son registros de ocurrencia, no abundancia. Las categorías legales deben contrastarse con la normativa vigente. Revisar licencia y restricciones del BDBCV antes de redistribuir resultados.

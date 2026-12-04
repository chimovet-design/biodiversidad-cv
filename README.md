# BIODIVERSIDAD CV — prototipo 0.1

Prototipo inicial para cruzar una matrícula de espacio cinegético con cuadrículas UTM de 10 km y registros del BDB en formato Darwin Core Archive.

## Ejecución

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Archivos que debe aportar el usuario
- GeoPackage oficial de espacios cinegéticos.
- GeoPackage oficial de cuadrículas UTM 10 x 10 km.
- ZIP Darwin Core Archive del BDB con `occurrence.txt`.

## Limitaciones
- Esta versión cruza por prefijo del código UTM de 10 km (`verbatimCoordinates`).
- No prueba presencia dentro del perímetro del coto.
- No determina categorías legales de protección; estas deben incorporarse desde fuentes normativas oficiales independientes.
- No filtra automáticamente datos sensibles ni sustituye una validación técnica.
- Deben comprobarse las condiciones de licencia del conjunto de datos antes de publicar o reutilizar resultados.

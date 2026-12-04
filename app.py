import streamlit as st
import geopandas as gpd
import pandas as pd
import zipfile, csv, io, re
from collections import Counter

st.set_page_config(page_title='BIODIVERSIDAD CV', page_icon='🌿', layout='wide')
st.title('BIODIVERSIDAD CV')
st.caption('Consulta territorial de biodiversidad por matrícula de espacio cinegético')
st.warning('Versión experimental. Los resultados por cuadrícula indican registros asociados a esa unidad territorial; no acreditan por sí solos presencia dentro del perímetro del coto.')

st.header('1. Cargar cartografía oficial')
c1, c2 = st.columns(2)
with c1:
    coto_file = st.file_uploader('Espacios cinegéticos (GeoPackage)', type=['gpkg'], key='coto')
with c2:
    grid_file = st.file_uploader('Cuadrículas UTM 10 × 10 km (GeoPackage)', type=['gpkg'], key='grid')
matricula = st.text_input('Matrícula del coto', placeholder='Ej. CS-10161')
bdb_file = st.file_uploader('Archivo BDB Darwin Core Archive (.zip)', type=['zip'])

if st.button('Analizar coto', type='primary', disabled=not all([coto_file, grid_file, bdb_file, matricula.strip()])):
    try:
        cotos = gpd.read_file(coto_file)
        grids = gpd.read_file(grid_file)
        if cotos.crs is None or grids.crs is None:
            st.error('Alguna capa no declara sistema de coordenadas. No se puede continuar con seguridad.')
            st.stop()
        cotos = cotos.to_crs('EPSG:25830')
        grids = grids.to_crs('EPSG:25830')
        cols = {x.lower(): x for x in cotos.columns}
        key = next((cols[x] for x in ['matri_deno','matricula','matrícula','matricula_coto'] if x in cols), None)
        if key is None:
            st.error('No se identifica el campo de matrícula en la capa de cotos.')
            st.stop()
        selected = cotos[cotos[key].astype(str).str.strip().str.upper() == matricula.strip().upper()]
        if selected.empty:
            st.error('No se encuentra esa matrícula en la cartografía cargada.')
            st.stop()
        poly = selected.geometry.union_all()
        intersect = grids[grids.geometry.intersects(poly)].copy()
        gridcol = next((x for x in ['utm10','id_utm_10'] if x in intersect.columns), None)
        if not gridcol:
            st.error('No se identifica el identificador UTM de 10 km.')
            st.stop()
        grid_ids = set(intersect[gridcol].dropna().astype(str).str.strip())
        st.subheader('2. Resultado cartográfico')
        st.metric('Cuadrículas UTM 10 × 10 km intersectadas', len(grid_ids))
        st.write(', '.join(sorted(grid_ids)))
        st.subheader('3. Procesamiento de registros BDB')
        z = zipfile.ZipFile(bdb_file)
        if 'occurrence.txt' not in z.namelist():
            st.error('El ZIP no contiene occurrence.txt.')
            st.stop()
        counts = Counter(); taxa = {}; records=[]
        with z.open('occurrence.txt') as raw:
            reader = csv.DictReader((line.decode('utf-8', 'replace') for line in raw), delimiter='\t')
            required = {'verbatimCoordinates','scientificName','occurrenceID'}
            if not required.issubset(set(reader.fieldnames or [])):
                st.error('El archivo de ocurrencias no contiene los campos mínimos esperados.')
                st.stop()
            for row in reader:
                vc = (row.get('verbatimCoordinates') or '').strip().upper()
                # El código UTM de 10 km es el prefijo de los códigos de cuadrícula más detallados.
                match = next((g for g in grid_ids if vc.startswith(g)), None)
                if not match:
                    continue
                name = (row.get('scientificName') or '').strip()
                if not name:
                    continue
                counts[match] += 1
                taxa.setdefault(match, set()).add(name)
                records.append({k: row.get(k,'') for k in ['occurrenceID','scientificName','year','municipality','verbatimCoordinates','decimalLatitude','decimalLongitude','coordinateUncertaintyInMeters'] } | {'utm10_intersectada':match})
        df = pd.DataFrame(records)
        st.metric('Registros BDB asociados a las cuadrículas', len(df))
        st.metric('Nombres científicos distintos', df['scientificName'].nunique() if not df.empty else 0)
        if not df.empty:
            st.dataframe(df.groupby('utm10_intersectada').agg(registros=('occurrenceID','count'), taxones=('scientificName','nunique')).reset_index(), use_container_width=True)
            st.download_button('Descargar registros coincidentes (CSV)', df.to_csv(index=False).encode('utf-8-sig'), file_name='bdb_registros_coto.csv', mime='text/csv')
            inv = df[['scientificName']].drop_duplicates().sort_values('scientificName')
            st.download_button('Descargar inventario de taxones (CSV)', inv.to_csv(index=False).encode('utf-8-sig'), file_name='inventario_taxones.csv', mime='text/csv')
        st.info('Control de interpretación: la coincidencia se realiza por cuadrícula UTM de 10 km. No equivale a una observación dentro del polígono del coto. La incertidumbre y la fecha deben revisarse antes de utilizar el resultado en un informe técnico.')
    except Exception as e:
        st.exception(e)

st.divider()
st.caption('Fuentes esperadas: cartografía oficial de espacios cinegéticos y cuadrículas UTM de la Generalitat Valenciana; Darwin Core Archive del BDB. Verificar licencia, fecha de actualización y restricciones de datos antes de cualquier reutilización.')

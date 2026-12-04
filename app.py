import streamlit as st
import geopandas as gpd
import pandas as pd
import zipfile, csv, re, json
from collections import Counter

st.set_page_config(page_title="BIODIVERSIDAD CV", page_icon="🌿", layout="wide")
st.title("BIODIVERSIDAD CV")
st.caption("Consulta territorial de biodiversidad por matrícula de espacio cinegético")
st.warning(
    "Versión experimental. La coincidencia por cuadrícula identifica registros asociados "
    "a una unidad territorial; no acredita por sí sola presencia dentro del perímetro del coto."
)

st.header("1. Cargar cartografía oficial")
c1, c2 = st.columns(2)
with c1:
    coto_file = st.file_uploader("Espacios cinegéticos (GeoPackage)", type=["gpkg"], key="coto")
with c2:
    grid10_file = st.file_uploader("Cuadrículas UTM 10 × 10 km (GeoPackage)", type=["gpkg"], key="grid10")

grid1_file = st.file_uploader("Cuadrículas UTM 1 × 1 km (GeoPackage)", type=["gpkg"], key="grid1")
matricula = st.text_input("Matrícula del coto", placeholder="Ej. CS-10161")
bdb_file = st.file_uploader("Archivo BDB Darwin Core Archive (.zip)", type=["zip"], key="bdb")

if st.button("Analizar coto", type="primary", disabled=not all([coto_file, grid10_file, grid1_file, bdb_file, matricula.strip()])):
    try:
        cotos = gpd.read_file(coto_file)
        grids10 = gpd.read_file(grid10_file)
        grids1 = gpd.read_file(grid1_file)

        for label, layer in [("cotos", cotos), ("UTM 10 km", grids10), ("UTM 1 km", grids1)]:
            if layer.crs is None:
                st.error(f"La capa {label} no declara sistema de coordenadas. No se puede continuar con seguridad.")
                st.stop()

        cotos = cotos.to_crs("EPSG:25830")
        grids10 = grids10.to_crs("EPSG:25830")
        grids1 = grids1.to_crs("EPSG:25830")

        cols = {x.lower(): x for x in cotos.columns}
        key = next((cols[x] for x in ["matri_deno", "matricula", "matrícula", "matricula_coto"] if x in cols), None)
        if key is None:
            st.error("No se identifica el campo de matrícula en la capa de cotos.")
            st.stop()

        selected = cotos[cotos[key].astype(str).str.strip().str.upper() == matricula.strip().upper()]
        if selected.empty:
            st.error("No se encuentra esa matrícula en la cartografía cargada.")
            st.stop()

        coto = selected.iloc[0]
        poly = selected.geometry.union_all()
        intersect10 = grids10[grids10.geometry.intersects(poly)].copy()
        intersect1 = grids1[grids1.geometry.intersects(poly)].copy()

        col10 = next((x for x in ["utm10", "id_utm_10"] if x in intersect10.columns and x.lower() == "utm10"), None)
        if col10 is None:
            col10 = next((x for x in intersect10.columns if x.lower() == "utm10"), None)
        col1 = next((x for x in ["utm1", "id_utm_1"] if x in intersect1.columns and x.lower() == "utm1"), None)
        if col1 is None:
            col1 = next((x for x in intersect1.columns if x.lower() == "utm1"), None)
        if not col10 or not col1:
            st.error("No se identifican los campos utm10 y utm1 en las capas cargadas.")
            st.stop()

        ids10 = set(intersect10[col10].dropna().astype(str).str.strip().str.upper())
        ids1 = set(intersect1[col1].dropna().astype(str).str.strip().str.upper())

        st.subheader("2. Identificación del coto")
        a, b, c = st.columns(3)
        a.metric("Matrícula", str(coto.get(key, matricula)))
        b.metric("Denominación", str(coto.get("denominacion", "No disponible")))
        try:
            b.metric("Superficie declarada (ha)", f"{float(coto.get('sup_ha')):,.2f}")
        except Exception:
            pass
        st.write("Municipios:", ", ".join(str(coto.get(f"tm{i}")) for i in range(1,5) if pd.notna(coto.get(f"tm{i}")) and str(coto.get(f"tm{i}")).strip()))
        st.subheader("3. Cuadrículas intersectadas")
        x, y = st.columns(2)
        x.metric("UTM 1 × 1 km", len(ids1))
        y.metric("UTM 10 × 10 km", len(ids10))
        with st.expander("Ver identificadores de cuadrículas"):
            st.write("**1 × 1 km**")
            st.write(", ".join(sorted(ids1)))
            st.write("**10 × 10 km**")
            st.write(", ".join(sorted(ids10)))

        st.subheader("4. Cruce con los registros del BDB")
        z = zipfile.ZipFile(bdb_file)
        occurrence_name = next((n for n in z.namelist() if n.lower().endswith("occurrence.txt")), None)
        if not occurrence_name:
            st.error("El ZIP no contiene occurrence.txt.")
            st.stop()

        records1, records10 = [], []
        required = {"verbatimCoordinates", "scientificName", "occurrenceID"}
        with z.open(occurrence_name) as raw:
            reader = csv.DictReader((line.decode("utf-8", "replace") for line in raw), delimiter="\t")
            fields = set(reader.fieldnames or [])
            if not required.issubset(fields):
                st.error("El archivo de ocurrencias no contiene los campos mínimos esperados.")
                st.stop()

            for row in reader:
                vc = (row.get("verbatimCoordinates") or "").strip().upper()
                name = (row.get("scientificName") or "").strip()
                if not vc or not name:
                    continue

                # Coincidencia exacta con identificador UTM 1 km.
                # La referencia de 10 km se analiza por separado y nunca se presenta como 1 km.
                hit1 = next((g for g in ids1 if vc == g or re.search(rf"(?<![A-Z0-9]){re.escape(g)}(?![A-Z0-9])", vc)), None)
                hit10 = next((g for g in ids10 if vc.startswith(g) or re.search(rf"(?<![A-Z0-9]){re.escape(g)}(?![A-Z0-9])", vc)), None)

                base = {k: row.get(k, "") for k in [
                    "occurrenceID", "scientificName", "year", "month", "day", "municipality",
                    "verbatimCoordinates", "decimalLatitude", "decimalLongitude",
                    "coordinateUncertaintyInMeters"
                ]}
                if hit1:
                    records1.append(base | {"utm1_intersectada": hit1})
                if hit10:
                    records10.append(base | {"utm10_intersectada": hit10})

        df1 = pd.DataFrame(records1)
        df10 = pd.DataFrame(records10)

        p, q = st.columns(2)
        p.metric("Registros asociados a UTM 1 km", len(df1))
        p.metric("Taxones distintos en UTM 1 km", df1["scientificName"].nunique() if not df1.empty else 0)
        q.metric("Registros asociados a UTM 10 km", len(df10))
        q.metric("Taxones distintos en UTM 10 km", df10["scientificName"].nunique() if not df10.empty else 0)

        if not df1.empty:
            st.markdown("#### Resultados de cuadrícula 1 × 1 km")
            st.dataframe(
                df1.groupby("utm1_intersectada").agg(
                    registros=("occurrenceID", "count"),
                    taxones=("scientificName", "nunique")
                ).reset_index(),
                use_container_width=True
            )
            st.download_button("Descargar registros UTM 1 km (CSV)", df1.to_csv(index=False).encode("utf-8-sig"),
                               "bdb_registros_utm1_coto.csv", "text/csv")
            inv1 = df1[["scientificName"]].drop_duplicates().sort_values("scientificName")
            st.download_button("Descargar inventario UTM 1 km (CSV)", inv1.to_csv(index=False).encode("utf-8-sig"),
                               "inventario_taxones_utm1.csv", "text/csv")
        else:
            st.info("No se han encontrado registros cuya referencia coincida con los identificadores UTM de 1 km intersectados.")

        if not df10.empty:
            st.markdown("#### Resultados de cuadrícula 10 × 10 km")
            st.dataframe(
                df10.groupby("utm10_intersectada").agg(
                    registros=("occurrenceID", "count"),
                    taxones=("scientificName", "nunique")
                ).reset_index(),
                use_container_width=True
            )
            st.download_button("Descargar registros UTM 10 km (CSV)", df10.to_csv(index=False).encode("utf-8-sig"),
                               "bdb_registros_utm10_coto.csv", "text/csv")
            inv10 = df10[["scientificName"]].drop_duplicates().sort_values("scientificName")
            st.download_button("Descargar inventario UTM 10 km (CSV)", inv10.to_csv(index=False).encode("utf-8-sig"),
                               "inventario_taxones_utm10.csv", "text/csv")


        # Exportación interoperable JSON: expediente estructurado para aplicación externa.
        def clean_records(frame):
            if frame.empty:
                return []
            return json.loads(frame.where(pd.notna(frame), None).to_json(orient="records", force_ascii=False))

        def grid_summary(frame, grid_col):
            if frame.empty:
                return []
            grouped = frame.groupby(grid_col).agg(
                registros=("occurrenceID", "count"),
                taxones=("scientificName", "nunique")
            ).reset_index()
            return clean_records(grouped)

        try:
            geom_geojson = json.loads(gpd.GeoSeries([poly], crs="EPSG:25830").to_crs("EPSG:4326").to_json())["features"][0]["geometry"]
        except Exception:
            geom_geojson = None

        json_report = {
            "schema": "biodiversidad-cv.report",
            "schema_version": "1.0.0",
            "application": {"name": "BIODIVERSIDAD CV", "version": "0.3.0"},
            "generated_at_utc": pd.Timestamp.now(tz="UTC").isoformat(),
            "case": {
                "coto_matricula": str(coto.get(key, matricula)),
                "denominacion": str(coto.get("denominacion", "")),
                "superficie_declarada_ha": float(coto.get("sup_ha")) if pd.notna(coto.get("sup_ha")) and str(coto.get("sup_ha")).replace(".", "", 1).replace(",", "", 1).isdigit() else None,
                "geometry": {"type": "Feature", "properties": {"matricula": str(coto.get(key, matricula))}, "geometry": geom_geojson}
            },
            "territorial_analysis": {
                "crs": "EPSG:25830",
                "utm_1km": {"grid_count": len(ids1), "grid_ids": sorted(ids1), "records_count": len(df1), "distinct_taxa_count": int(df1["scientificName"].nunique()) if not df1.empty else 0, "records_by_grid": grid_summary(df1, "utm1_intersectada")},
                "utm_10km": {"grid_count": len(ids10), "grid_ids": sorted(ids10), "records_count": len(df10), "distinct_taxa_count": int(df10["scientificName"].nunique()) if not df10.empty else 0, "records_by_grid": grid_summary(df10, "utm10_intersectada")}
            },
            "taxon_inventories": {
                "utm_1km": sorted(df1["scientificName"].dropna().astype(str).unique().tolist()) if not df1.empty else [],
                "utm_10km": sorted(df10["scientificName"].dropna().astype(str).unique().tolist()) if not df10.empty else []
            },
            "occurrence_records": {
                "utm_1km": clean_records(df1),
                "utm_10km": clean_records(df10)
            },
            "charts": {
                "species_richness_by_utm1_grid": grid_summary(df1, "utm1_intersectada"),
                "legal_protection_and_threat_categories": [],
                "protected_species_territorial_distribution": []
            },
            "sources": [
                {"name": "Banco de Datos de Biodiversidad de la Comunitat Valenciana", "dataset": "Darwin Core Archive", "source_file": occurrence_name},
                {"name": "Cartografía de espacios cinegéticos y cuadrículas UTM", "crs": "EPSG:25830"}
            ],
            "methodology": {
                "matching": "Coincidencia textual de verbatimCoordinates con identificadores de cuadrícula UTM.",
                "warning": "La pertenencia de una cuadrícula al ámbito del coto no acredita por sí sola presencia de la especie dentro del perímetro.",
                "legal_status": "No clasificado en esta versión: requiere incorporar y validar las fuentes normativas y campos específicos."
            },
            "limitations": [
                "Los registros UTM 10 km y UTM 1 km se mantienen separados; no se infiere una cuadrícula de 1 km desde una referencia de 10 km.",
                "La incertidumbre de coordenadas, antigüedad, sensibilidad y calidad taxonómica requieren evaluación.",
                "Los apartados de categorías legales y distribución de especies protegidas quedan pendientes de validación e integración."
            ]
        }
        json_bytes = json.dumps(json_report, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8")
        st.subheader("5. Exportación interoperable")
        st.download_button(
            "Descargar expediente completo en JSON",
            data=json_bytes,
            file_name=f"biodiversidad_{matricula.strip().replace('-', '_')}.json",
            mime="application/json",
            type="primary"
        )
        st.caption("El JSON contiene identificación del coto, geometría GeoJSON, cuadrículas, inventarios, registros y datos para gráficos. Los campos legales aún no se rellenan hasta validar sus fuentes.")

        st.warning(
            "Interpretación: los resultados de 1 km y 10 km son dos niveles territoriales distintos. "
            "Un registro de 10 km no se asigna automáticamente a una cuadrícula de 1 km. "
            "La intersección de una cuadrícula con el coto tampoco demuestra que la observación esté dentro "
            "del perímetro. Deben revisarse fecha, incertidumbre, coordenadas y restricciones de sensibilidad."
        )
    except Exception as e:
        st.exception(e)

st.divider()
st.caption(
    "Fuentes: cartografía oficial de espacios cinegéticos y cuadrículas UTM de la Generalitat Valenciana; "
    "Darwin Core Archive del BDB. Verificar licencia, fecha de actualización y restricciones antes de reutilizar."
)

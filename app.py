import streamlit as st
import geopandas as gpd
import pandas as pd
import zipfile, csv, io, json, re
from drive_connector import list_drive_files, download_drive_file, upload_drive_file, DriveConnectorError
from collections import Counter, defaultdict
from datetime import datetime, timezone
import matplotlib.pyplot as plt
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image as RLImage, PageBreak
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm

st.set_page_config(page_title="BIODIVERSIDAD CV", page_icon="🌿", layout="wide")
st.title("BIODIVERSIDAD CV")
st.caption("VERSIÓN 0.5.1")
st.caption("Análisis territorial de flora y fauna por matrícula de espacio cinegético")
st.warning("Los registros asociados a cuadrículas UTM que intersectan el coto no acreditan por sí solos que la observación se produjera dentro del perímetro.")

def find_col(df, candidates):
    lookup={str(c).strip().lower():c for c in df.columns}
    for c in candidates:
        if c.lower() in lookup: return lookup[c.lower()]
    return None

def classify(row):
    kingdom=(row.get("kingdom") or "").strip()
    cls=(row.get("class") or "").strip()
    if kingdom=="Plantae": return "Flora"
    if kingdom=="Animalia":
        return {
            "Mammalia":"Mamíferos","Aves":"Aves","Reptilia":"Reptiles","Amphibia":"Anfibios",
            "Insecta":"Insectos","Arachnida":"Arácnidos","Gastropoda":"Moluscos","Bivalvia":"Moluscos",
            "Malacostraca":"Crustáceos","Actinopterygii":"Peces","Chondrichthyes":"Peces"
        }.get(cls,"Otros animales")
    if kingdom=="Fungi": return "Hongos"
    return "Otros organismos"

def read_occurrences(upload, grid_ids, resolution):
    wanted={"occurrenceID","scientificName","verbatimCoordinates"}
    rows=[]
    with zipfile.ZipFile(upload) as z:
        if "occurrence.txt" not in z.namelist():
            raise ValueError("El ZIP BDB no contiene occurrence.txt.")
        with z.open("occurrence.txt") as raw:
            reader=csv.DictReader((line.decode("utf-8","replace") for line in raw),delimiter="\t")
            fields=set(reader.fieldnames or [])
            missing=wanted-fields
            if missing: raise ValueError("Faltan campos Darwin Core: "+", ".join(sorted(missing)))
            for row in reader:
                vc=(row.get("verbatimCoordinates") or "").strip().upper()
                # Coincidencia por prefijo del identificador UTM; nunca se deduce 1 km desde 10 km.
                match=next((g for g in grid_ids if vc.startswith(g)),None)
                if not match: continue
                rec={k:(row.get(k) or "").strip() for k in [
                    "occurrenceID","scientificName","kingdom","phylum","class","order","family",
                    "year","month","day","municipality","verbatimCoordinates",
                    "decimalLatitude","decimalLongitude","coordinateUncertaintyInMeters"
                ]}
                rec["biological_group"]=classify(rec)
                rec[f"utm{resolution}_intersectada"]=match
                rows.append(rec)
    return pd.DataFrame(rows)

def summarize(df):
    if df.empty: return {},pd.DataFrame(columns=["scientificName","registros","kingdom","class","biological_group"]),pd.DataFrame(columns=["scientificName","registros","kingdom","class","biological_group"]),pd.DataFrame(columns=["class","registros","taxones"])
    kingdom=df["kingdom"].replace("", "Sin clasificar").value_counts().to_dict()
    group=df["biological_group"].value_counts().to_dict()
    tax=df.groupby(["scientificName","kingdom","class","biological_group"],dropna=False).agg(registros=("occurrenceID","count")).reset_index()
    flora=tax[tax.kingdom=="Plantae"].sort_values(["registros","scientificName"],ascending=[False,True])
    fauna=tax[tax.kingdom=="Animalia"].sort_values(["registros","scientificName"],ascending=[False,True])
    by_class=fauna.groupby("class").agg(registros=("registros","sum"),taxones=("scientificName","nunique")).reset_index().sort_values("registros",ascending=False)
    return {"registros":len(df),"taxones":tax.scientificName.nunique(),"reinos":kingdom,"grupos":group},flora,fauna,by_class

def chart_bytes(data, title, xlabel="Registros"):
    fig,ax=plt.subplots(figsize=(9,4.8))
    if len(data):
        d=data.sort_values("registros").tail(15)
        ax.barh(d["scientificName"],d["registros"])
    ax.set_title(title); ax.set_xlabel(xlabel); ax.grid(axis="x",alpha=.25); ax.set_axisbelow(True)
    fig.tight_layout(); b=io.BytesIO(); fig.savefig(b,format="png",dpi=160,bbox_inches="tight"); plt.close(fig); b.seek(0)
    return b

st.header("1. Archivos de entrada")
source_mode = st.radio("Origen de los archivos", ["Google Drive", "Carga manual"], horizontal=True)
legal_file = None
if source_mode == "Google Drive":
    try:
        if st.button("Actualizar listado de archivos de Drive") or "drive_files" not in st.session_state:
            with st.spinner("Consultando las carpetas autorizadas de Google Drive..."):
                st.session_state["drive_files"] = list_drive_files()
        drive_files = st.session_state.get("drive_files", [])
        if not drive_files:
            st.warning("No se han encontrado archivos. Compruebe que los cuatro archivos oficiales están en las carpetas previstas de Google Drive.")
        else:
            def choose_file(label, folder, suffixes, key):
                options = [f for f in drive_files if f.get("folder") == folder and f.get("name", "").lower().endswith(suffixes)]
                if not options:
                    st.error(f"No se encuentra ningún archivo compatible en {folder}.")
                    return None
                selected = st.selectbox(label, options, format_func=lambda f: f["name"], key=key)
                return selected
            coto_info = choose_file("Espacios cinegéticos (GeoPackage)", "02_CARTOGRAFIA", (".gpkg",), "drive_coto")
            grid1_info = choose_file("Cuadrículas UTM 1 × 1 km (GeoPackage)", "02_CARTOGRAFIA", (".gpkg",), "drive_grid1")
            grid10_info = choose_file("Cuadrículas UTM 10 × 10 km (GeoPackage)", "02_CARTOGRAFIA", (".gpkg",), "drive_grid10")
            bdb_info = choose_file("BDBCV Darwin Core Archive (.zip)", "01_BASE_DATOS_OFICIAL", (".zip",), "drive_bdb")
            legal_info = choose_file("Listado de especies con estado legal (Excel, opcional)", "03_LISTADOS_LEGALES", (".xlsx",), "drive_legal") if any(f.get("folder") == "03_LISTADOS_LEGALES" and f.get("name", "").lower().endswith(".xlsx") for f in drive_files) else None
            coto_file = grid1_file = grid10_file = bdb_file = None
            if st.button("Cargar archivos seleccionados desde Drive", type="secondary", disabled=not all([coto_info, grid1_info, grid10_info, bdb_info])):
                prog = st.progress(0.0, text="Preparando descarga desde Google Drive...")
                infos = [("coto_file", coto_info), ("grid1_file", grid1_info), ("grid10_file", grid10_info), ("bdb_file", bdb_info)]
                if legal_info: infos.append(("legal_file", legal_info))
                loaded = {}
                for i, (key, info) in enumerate(infos):
                    st.write(f"Descargando: {info['name']}")
                    loaded[key] = download_drive_file(info)
                    prog.progress((i + 1) / len(infos), text=f"Descargados {i + 1} de {len(infos)} archivos")
                st.session_state["drive_loaded"] = loaded
                st.success("Archivos recuperados de Google Drive para esta sesión.")
            loaded = st.session_state.get("drive_loaded", {})
            coto_file = loaded.get("coto_file")
            grid1_file = loaded.get("grid1_file")
            grid10_file = loaded.get("grid10_file")
            bdb_file = loaded.get("bdb_file")
            legal_file = loaded.get("legal_file")
    except DriveConnectorError as exc:
        st.error(str(exc))
        coto_file = grid1_file = grid10_file = bdb_file = None
else:
    c1,c2=st.columns(2)
    with c1:
        coto_file=st.file_uploader("Espacios cinegéticos (GeoPackage)",type=["gpkg"],key="coto")
        grid1_file=st.file_uploader("Cuadrículas UTM 1 × 1 km (GeoPackage)",type=["gpkg"],key="grid1")
    with c2:
        grid10_file=st.file_uploader("Cuadrículas UTM 10 × 10 km (GeoPackage)",type=["gpkg"],key="grid10")
        bdb_file=st.file_uploader("BDBCV Darwin Core Archive (.zip)",type=["zip"],key="bdb")
    legal_file=st.file_uploader("Listado de especies con estado legal (Excel, opcional)",type=["xlsx"],key="legal")
matricula=st.text_input("Matrícula del coto",placeholder="Ej. CS-10161")
if st.button("Analizar coto",type="primary",disabled=not all([coto_file,grid1_file,grid10_file,bdb_file,matricula.strip()])):
    try:
        cotos=gpd.read_file(coto_file); g1=gpd.read_file(grid1_file); g10=gpd.read_file(grid10_file)
        if any(x.crs is None for x in [cotos,g1,g10]): raise ValueError("Todas las capas deben declarar su sistema de coordenadas.")
        cotos=cotos.to_crs("EPSG:25830"); g1=g1.to_crs("EPSG:25830"); g10=g10.to_crs("EPSG:25830")
        matcol=find_col(cotos,["matri_deno","matricula","matrícula","matricula_coto"])
        if not matcol: raise ValueError("No se identifica el campo de matrícula en la capa de cotos.")
        selected=cotos[cotos[matcol].astype(str).str.strip().str.upper()==matricula.strip().upper()]
        if selected.empty: raise ValueError("No se encuentra la matrícula indicada.")
        poly=selected.geometry.union_all()
        def grid_ids(gdf,candidates):
            col=find_col(gdf,candidates)
            if not col: raise ValueError("No se identifica el campo UTM: "+", ".join(candidates))
            hit=gdf[gdf.geometry.intersects(poly)]
            return set(hit[col].dropna().astype(str).str.strip().str.upper()),hit,col
        ids1,hit1,col1=grid_ids(g1,["utm1","utm_1km","id_utm_1","utm_1"])
        ids10,hit10,col10=grid_ids(g10,["utm10","utm_10km","id_utm_10","utm_10"])
        with st.spinner("Procesando el archivo BDBCV y clasificando los registros..."):
            df1=read_occurrences(bdb_file,ids1,1)
            bdb_file.seek(0)
            df10=read_occurrences(bdb_file,ids10,10)
        s1,flora,fauna,classes=summarize(df1)
        s10,flora10,fauna10,classes10=summarize(df10)
        st.session_state["result"]={
            "matricula":matricula.strip().upper(),"selected":selected,"poly":poly,
            "df1":df1,"df10":df10,"s1":s1,"s10":s10,"flora":flora,"fauna":fauna,"classes":classes,
            "flora10":flora10,"fauna10":fauna10,"classes10":classes10,
            "ids1":sorted(ids1),"ids10":sorted(ids10)
        }
        st.success("Análisis completado.")
    except Exception as e:
        st.exception(e)

r=st.session_state.get("result")
if r:
    st.header("2. Resumen territorial")
    a,b,c,d=st.columns(4)
    a.metric("Cuadrículas 1 km",len(r["ids1"])); b.metric("Registros 1 km",r["s1"].get("registros",0))
    c.metric("Taxones 1 km",r["s1"].get("taxones",0)); d.metric("Registros 10 km",r["s10"].get("registros",0))
    st.caption("Las resoluciones UTM de 1 km y 10 km se calculan y presentan separadamente.")
    st.subheader("3. Flora")
    st.metric("Registros de flora · UTM 1 km",r["s1"].get("reinos",{}).get("Plantae",0))
    st.dataframe(r["flora"].head(30),use_container_width=True,hide_index=True)
    st.image(chart_bytes(r["flora"],"Flora · taxones con más registros"),use_container_width=True)
    st.subheader("4. Fauna")
    st.metric("Registros de fauna · UTM 1 km",r["s1"].get("reinos",{}).get("Animalia",0))
    st.dataframe(r["fauna"].head(30),use_container_width=True,hide_index=True)
    st.image(chart_bytes(r["fauna"],"Fauna · taxones con más registros"),use_container_width=True)
    st.markdown("**Registros por clase taxonómica**")
    st.dataframe(r["classes"],use_container_width=True,hide_index=True)
    st.subheader("5. Otros organismos")
    st.write({k:v for k,v in r["s1"].get("reinos",{}).items() if k not in ["Plantae","Animalia"]})
    st.subheader("6. Contexto territorial UTM 10 km")
    st.write({"cuadrículas":len(r["ids10"]),"registros":r["s10"].get("registros",0),"taxones":r["s10"].get("taxones",0)})
    st.caption("Los registros de 10 km constituyen contexto territorial amplio y no se mezclan con el análisis de 1 km.")

    legal_rows=[]
    if legal_file is not None:
        legal_file.seek(0); legal=pd.read_excel(legal_file)
        sp=find_col(legal,["Especie","scientificName","Nombre científico"])
        status=find_col(legal,["Estado legal","Estado de conservación","Protección"])
        if sp and status:
            legal=legal[[sp,status]].dropna()
            present=set(r["df1"]["scientificName"])
            legal_rows=legal[legal[sp].astype(str).str.strip().isin(present)].to_dict("records")
            st.subheader("7. Referencias legales del listado aportado")
            st.dataframe(pd.DataFrame(legal_rows),use_container_width=True,hide_index=True)
            st.caption("La coincidencia con un listado municipal no acredita presencia dentro del perímetro ni sustituye la comprobación de vigencia normativa.")

    def make_json():
        def rows(df): return df.where(pd.notna(df),None).to_dict(orient="records")
        payload={
            "schema":"biodiversidad-cv.report","schema_version":"1.0.0",
            "application":{"name":"BIODIVERSIDAD CV","version":"0.5.1"},
            "generated_at_utc":datetime.now(timezone.utc).isoformat(),
            "case":{"coto_matricula":r["matricula"],"denominacion":str(r["selected"].iloc[0].get("denominacion",""))},
            "territorial_analysis":{"utm_1km":{"grid_count":len(r["ids1"]),"grid_ids":r["ids1"]},
                                    "utm_10km":{"grid_count":len(r["ids10"]),"grid_ids":r["ids10"]}},
            "taxonomic_analysis":{"utm_1km":{"summary":r["s1"],"flora":rows(r["flora"]),"fauna":rows(r["fauna"]),"fauna_by_class":rows(r["classes"])},
                                  "utm_10km":{"summary":r["s10"],"flora":rows(r["flora10"]),"fauna":rows(r["fauna10"]),"fauna_by_class":rows(r["classes10"])}},
            "occurrence_records":{"utm_1km":rows(r["df1"]),"utm_10km":rows(r["df10"])},
            "legal_status_matches":legal_rows,
            "methodology":{"classification":"Campos kingdom, phylum, class, order y family del Darwin Core BDBCV.",
                           "matching":"Coincidencia por identificador UTM en verbatimCoordinates.",
                           "warning":"La cuadrícula intersecta el coto, pero ello no acredita que el punto de observación esté dentro del perímetro."},
            "limitations":["Los registros son ocurrencias, no abundancia ni número de individuos.",
                           "La cuadrícula UTM que intersecta el coto no acredita presencia dentro del perímetro.",
                           "Los resultados de 1 km y 10 km se mantienen separados.",
                           "La ausencia de registros no acredita ausencia de especies."]
        }
        return json.dumps(payload,ensure_ascii=False,indent=2).encode("utf-8")
    json_bytes=make_json()
    st.subheader("8. Exportaciones")
    st.download_button("Descargar JSON completo",json_bytes,file_name=f"biodiversidad_{r['matricula']}_v0.5.1.json",mime="application/json")
    st.download_button("Descargar registros UTM 1 km (CSV)",r["df1"].to_csv(index=False).encode("utf-8-sig"),file_name=f"registros_utm1_{r['matricula']}.csv",mime="text/csv")
    st.download_button("Descargar registros UTM 10 km (CSV)",r["df10"].to_csv(index=False).encode("utf-8-sig"),file_name=f"registros_utm10_{r['matricula']}.csv",mime="text/csv")

    def make_pdf():
        buf=io.BytesIO(); styles=getSampleStyleSheet()
        styles.add(ParagraphStyle(name="T",parent=styles["Title"],fontSize=16,leading=20,alignment=1))
        story=[Paragraph("ANEXO TÉCNICO · BIODIVERSIDAD, FLORA Y FAUNA",styles["T"]),
               Paragraph(f"<b>Acotado:</b> {r['matricula']} · <b>Superficie:</b> {r['selected'].geometry.area.sum()/10000:,.2f} ha",styles["BodyText"]),
               Spacer(1,8),Paragraph("1. Alcance y metodología",styles["Heading2"]),
               Paragraph("Análisis de registros BDBCV asociados a cuadrículas UTM de 1 km que intersectan el perímetro. La clasificación procede de los campos Darwin Core kingdom, phylum, class, order y family. Los recuentos son registros, no abundancia ni número de ejemplares.",styles["BodyText"])]
        data=[["Indicador","Resultado"],["Cuadrículas UTM 1 km",str(len(r["ids1"]))],
              ["Registros UTM 1 km",str(r["s1"].get("registros",0))],["Taxones UTM 1 km",str(r["s1"].get("taxones",0))],
              ["Registros de flora",str(r["s1"].get("reinos",{}).get("Plantae",0))],
              ["Registros de fauna",str(r["s1"].get("reinos",{}).get("Animalia",0))],
              ["Registros UTM 10 km (contexto)",str(r["s10"].get("registros",0))]]
        t=Table(data,colWidths=[9*cm,5*cm]); t.setStyle(TableStyle([
            ("BACKGROUND",(0,0),(-1,0),colors.HexColor("#24445c")),("TEXTCOLOR",(0,0),(-1,0),colors.white),
            ("GRID",(0,0),(-1,-1),.3,colors.grey),("PADDING",(0,0),(-1,-1),5)]))
        story += [t,Paragraph("2. Flora",styles["Heading2"]),Paragraph("Taxones vegetales con mayor número de registros:",styles["BodyText"])]
        fchart=chart_bytes(r["flora"],"Flora · taxones con más registros"); story.append(RLImage(fchart,width=16*cm,height=8.5*cm))
        story += [PageBreak(),Paragraph("3. Fauna",styles["Heading2"]),Paragraph("Taxones animales con mayor número de registros:",styles["BodyText"])]
        achart=chart_bytes(r["fauna"],"Fauna · taxones con más registros"); story.append(RLImage(achart,width=16*cm,height=8.5*cm))
        story += [Paragraph("Registros por clase taxonómica",styles["Heading2"])]
        if len(r["classes"]):
            clsdata=[["Clase","Registros","Taxones"]]+[[str(x["class"]),str(x["registros"]),str(x["taxones"])] for _,x in r["classes"].iterrows()]
            ct=Table(clsdata,colWidths=[7*cm,3*cm,3*cm],repeatRows=1); ct.setStyle(TableStyle([
                ("BACKGROUND",(0,0),(-1,0),colors.HexColor("#24445c")),("TEXTCOLOR",(0,0),(-1,0),colors.white),
                ("GRID",(0,0),(-1,-1),.3,colors.grey),("FONTSIZE",(0,0),(-1,-1),8),("PADDING",(0,0),(-1,-1),4)])); story.append(ct)
        story += [Paragraph("4. Consideraciones y limitaciones",styles["Heading2"]),
                  Paragraph("Los registros asociados a cuadrículas que intersectan el coto no acreditan por sí solos presencia dentro del perímetro. Los recuentos no equivalen a abundancia. La información debe interpretarse junto con la incertidumbre espacial, antigüedad de las observaciones y normativa aplicable. Este anexo no sustituye un inventario de campo ni una validación pericial.",styles["BodyText"])]
        SimpleDocTemplate(buf,pagesize=A4,rightMargin=1.5*cm,leftMargin=1.5*cm,topMargin=1.5*cm,bottomMargin=1.5*cm).build(story)
        buf.seek(0); return buf.getvalue()
    pdf_bytes = make_pdf()
    st.download_button("Descargar anexo PDF",pdf_bytes,file_name=f"anexo_biodiversidad_{r['matricula']}_v0.5.1.pdf",mime="application/pdf")
    st.markdown("**Guardar expediente en Google Drive**")
    if st.button("Guardar JSON y PDF en la carpeta de expedientes", key="save_drive_report"):
        try:
            json_name = f"biodiversidad_{r['matricula']}_v0.5.1.json"
            pdf_name = f"anexo_biodiversidad_{r['matricula']}_v0.5.1.pdf"
            with st.spinner("Guardando los resultados en Google Drive..."):
                up1 = upload_drive_file("04_EXPEDIENTES_COTOS", json_name, json_bytes, "application/json")
                up2 = upload_drive_file("04_EXPEDIENTES_COTOS", pdf_name, pdf_bytes, "application/pdf")
            st.success(f"Expediente guardado en Drive: {up1.get('name')} y {up2.get('name')}.")
        except DriveConnectorError as exc:
            st.error(f"No se pudo guardar el expediente en Drive: {exc}")

st.divider()
st.caption("Fuentes: cartografía oficial de espacios cinegéticos y cuadrículas UTM de la Generalitat Valenciana; BDBCV Darwin Core Archive. Los archivos cargados se procesan en la sesión y no se incorporan al repositorio.")

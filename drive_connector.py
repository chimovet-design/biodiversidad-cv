import base64
import io
import requests
import streamlit as st

CHUNK_SIZE = 3_000_000

class DriveConnectorError(RuntimeError):
    pass

def _settings():
    try:
        url = str(st.secrets["DRIVE_CONNECTOR_URL"]).strip()
        token = str(st.secrets["DRIVE_ACCESS_TOKEN"]).strip()
    except Exception as exc:
        raise DriveConnectorError("Falta configurar DRIVE_CONNECTOR_URL y DRIVE_ACCESS_TOKEN en Streamlit → Settings → Secrets.") from exc
    if not url.startswith("https://script.google.com/macros/s/") or not url.endswith("/exec"):
        raise DriveConnectorError("La URL del conector no parece una URL válida de Google Apps Script terminada en /exec.")
    if not token:
        raise DriveConnectorError("La clave de acceso de Google Drive está vacía.")
    return url, token

def _post(payload, timeout=180):
    url, token = _settings()
    body = {"token": token, **payload}
    try:
        response = requests.post(url, json=body, timeout=timeout, allow_redirects=True)
        response.raise_for_status()
        data = response.json()
    except Exception as exc:
        raise DriveConnectorError(f"No se pudo comunicar con Google Drive: {exc}") from exc
    if not data.get("ok"):
        raise DriveConnectorError(data.get("error", "El conector ha devuelto un error sin descripción."))
    return data

def list_drive_files():
    return _post({"action": "list"}, timeout=120).get("files", [])

def download_drive_file(file_info, progress=None):
    file_id = str(file_info["id"])
    first = _post({"action": "download_chunk", "file_id": file_id, "chunk_index": 0, "chunk_size": CHUNK_SIZE}, timeout=240)
    total_chunks = int(first["total_chunks"])
    total_size = int(first["size"])
    chunks = [base64.b64decode(first["data"])]
    for index in range(1, total_chunks):
        part = _post({"action": "download_chunk", "file_id": file_id, "chunk_index": index, "chunk_size": CHUNK_SIZE}, timeout=240)
        chunks.append(base64.b64decode(part["data"]))
        if progress:
            progress(index + 1, total_chunks)
    content = b"".join(chunks)
    if len(content) != total_size:
        raise DriveConnectorError(f"Descarga incompleta de {file_info.get('name', file_id)}: {len(content)} de {total_size} bytes.")
    return io.BytesIO(content)

def upload_drive_file(folder, name, content, mime_type="application/octet-stream"):
    data = base64.b64encode(content).decode("ascii")
    return _post({"action": "upload", "folder": folder, "name": name, "mime_type": mime_type, "data": data}, timeout=300)

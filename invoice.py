
import streamlit as st
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build

# Credencials existents
credentials = {
    "type": st.secrets["type"],
    "project_id": st.secrets["project_id"],
    "private_key_id": st.secrets["private_key_id"],
    "private_key": st.secrets["private_key"].replace("\\n", "\n"),
    "client_email": st.secrets["client_email"],
    "client_id": st.secrets["client_id"],
    "auth_uri": st.secrets["auth_uri"],
    "token_uri": st.secrets["token_uri"],
    "auth_provider_x509_cert_url": st.secrets["auth_provider_x509_cert_url"],
    "client_x509_cert_url": st.secrets["client_x509_cert_url"],
}

drive_credentials = Credentials.from_service_account_info(
    credentials,
    scopes=["https://www.googleapis.com/auth/drive.readonly"]
)

service = build("drive", "v3", credentials=drive_credentials)
root_id = st.secrets["DRIVE_FOLDER_ID"]

FOLDER_MIME = "application/vnd.google-apps.folder"
PDF_MIME = "application/pdf"


def get_children(folder_id):
    """Retorna tots els elements d'una carpeta, gestionant la paginació."""
    files = []
    page_token = None

    while True:
        response = service.files().list(
            q=f"'{folder_id}' in parents and trashed=false",
            fields="nextPageToken,files(id,name,mimeType,modifiedTime,size)",
            pageSize=1000,
            pageToken=page_token,
            supportsAllDrives=True,
            includeItemsFromAllDrives=True,
            corpora="allDrives"
        ).execute()

        files.extend(response.get("files", []))
        page_token = response.get("nextPageToken")

        if not page_token:
            break

    return files


# Llegir carpetes de companyies
company_folders = [
    item for item in get_children(root_id)
    if item["mimeType"] == FOLDER_MIME
]

st.write(f"Carpetes de companyies trobades: {len(company_folders)}")

total_pdfs = 0

for company_folder in sorted(company_folders, key=lambda x: x["name"]):
    st.write(f"\n{'=' * 60}")
    st.write(f"CARPETA: {company_folder['name']}")

    # Recorregut recursiu per si hi ha subcarpetes
    pending = [company_folder]
    company_pdfs = []

    while pending:
        current_folder = pending.pop()
        children = get_children(current_folder["id"])

        for item in children:
            if item["mimeType"] == FOLDER_MIME:
                pending.append(item)

            elif item["mimeType"] == PDF_MIME:
                company_pdfs.append(item)

    st.write(f"PDFs trobats: {len(company_pdfs)}")

    for pdf in sorted(company_pdfs, key=lambda x: x["name"]):
        st.write(f"  - {pdf['name']}")

    total_pdfs += len(company_pdfs)

st.write(f"\n{'=' * 60}")
st.write(f"TOTAL DE PDFS: {total_pdfs}")

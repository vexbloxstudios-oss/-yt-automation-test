import json, os, io
from google.oauth2.credentials import Credentials
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload

# --- YouTube client ---
yt_creds = Credentials(
    None,
    refresh_token=os.environ["YT_REFRESH_TOKEN"],
    client_id=os.environ["YT_CLIENT_ID"],
    client_secret=os.environ["YT_CLIENT_SECRET"],
    token_uri="https://oauth2.googleapis.com/token",
)
yt = build("youtube", "v3", credentials=yt_creds)

# --- Drive client (service account) ---
sa_info = json.loads(os.environ["GDRIVE_SA_JSON"])
drive_creds = service_account.Credentials.from_service_account_info(
    sa_info, scopes=["https://www.googleapis.com/auth/drive.readonly"]
)
drive = build("drive", "v3", credentials=drive_creds)

FOLDER_ID = os.environ["GDRIVE_FOLDER_ID"]

def find_file(name):
    q = f"name = '{name}' and '{FOLDER_ID}' in parents and trashed = false"
    res = drive.files().list(q=q, fields="files(id,name,size)").execute()
    files = res.get("files", [])
    if not files:
        raise FileNotFoundError(f"{name} not found in Drive folder")
    return files[0]

def download(file_id, dest):
    req = drive.files().get_media(fileId=file_id)
    with io.FileIO(dest, "wb") as fh:
        dl = MediaIoBaseDownload(fh, req)
        done = False
        while not done:
            status, done = dl.next_chunk()
            if status:
                print(f"  download {int(status.progress()*100)}%")

def upload(meta, path):
    body = {
        "snippet": {
            "title": meta["title"],
            "description": meta.get("description", ""),
            "tags": meta.get("tags", []),
            "categoryId": meta.get("categoryId", "22"),
        },
        "status": {
            "privacyStatus": meta.get("privacy", "private"),
            "selfDeclaredMadeForKids": False,
        },
    }
    media = MediaFileUpload(path, chunksize=-1, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        status, resp = req.next_chunk()
        if status:
            print(f"  upload {int(status.progress()*100)}%")
    return resp["id"]

# --- main loop ---
for meta_file in os.listdir("ready"):
    if not meta_file.endswith(".json"):
        continue
    meta_path = os.path.join("ready", meta_file)
    meta = json.load(open(meta_path))
    drive_name = meta["drive_filename"]
    local = f"/tmp/{drive_name}"

    print(f"→ {meta['title']}  (Drive: {drive_name})")
    f = find_file(drive_name)
    download(f["id"], local)
    vid = upload(meta, local)
    print(f"✓ uploaded: https://youtu.be/{vid}")
    os.remove(local)
    os.rename(meta_path, os.path.join("uploaded", meta_file))
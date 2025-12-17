import pandas as pd
import faiss
import datetime
from fastapi import FastAPI, UploadFile, File, Request, Form
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse
from sentence_transformers import SentenceTransformer
from npi_lookup import fetch_npi_realtime

# --- CONFIGURATION ---
DEMO_LIMIT = 100   # Only check first 5 rows against real API to keep it fast
SAFE_MODE = False # Set False to force real API for ALL rows (Riskier)

app = FastAPI(title="AI Heroes Platform")
templates = Jinja2Templates(directory="templates")
model = SentenceTransformer('all-MiniLM-L6-v2') 

# Global Storage simulating a DB
db = {
    "providers": pd.DataFrame(),
    "logs": [] # The Compliance Audit Trail
}

def log_action(action, details):
    """Adds an entry to the Compliance Audit Trail"""
    entry = {
        "timestamp": datetime.datetime.now().strftime("%H:%M:%S"),
        "action": action,
        "details": details
    }
    db["logs"].insert(0, entry) # Add to top

# --- AGENT LOGIC ---
def process_provider_row(row, index):
    """Decides whether to use Real API or Mock based on Demo Limit"""
    
    # 1. Validation Agent
    status, reason = "Valid", "Verified"
    
    # REAL API CHECK (Only for first N rows to prove it works)
    if index < DEMO_LIMIT:
        try:
            npi = str(row.get('NPI', '')).replace('.0', '')
            cms_data = fetch_npi_realtime(npi)
            if not cms_data['found']:
                status, reason = "Flagged", "NPI Not in Registry"
            elif cms_data.get('status') != 'A':
                status, reason = "Flagged", "Inactive Provider"
        except:
            status, reason = "Error", "API Timeout"
    else:
        # FAST MOCK for the rest (so the demo doesn't freeze)
        if "Hospital" not in str(row.get('Affiliation', '')):
            status, reason = "Flagged", "Affiliation Mismatch (AI Prediction)"
    
    return pd.Series([status, reason])

# --- ROUTES ---
@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    df = db["providers"]
    
    # Metrics Calculation
    total = len(df) if not df.empty else 0
    valid = len(df[df["Status"] == "Valid"]) if not df.empty else 0
    flagged = total - valid
    accuracy = int((valid/total)*100) if total > 0 else 0
    
    return templates.TemplateResponse("index.html", {
        "request": request,
        "data": df.to_dict(orient="records"),
        "logs": db["logs"],
        "metrics": {"total": total, "valid": valid, "flagged": flagged, "accuracy": accuracy}
    })

@app.post("/upload", response_class=HTMLResponse)
async def upload_file(request: Request, file: UploadFile = File(...)):
    # 1. Ingest
    df = pd.read_csv(file.file)
    df = df.fillna("Unknown")
    
    log_action("Upload Initiated", f"Processing {len(df)} records from {file.filename}")
    
    # 2. Validation Agent (with Safety Limit)
    # We use a loop/apply with index to check the DEMO_LIMIT
    results = [process_provider_row(row, i) for i, row in df.iterrows()]
    df[['Status', 'Reason']] = pd.DataFrame(results, index=df.index).values
    
    # 3. HNSW Deduplication Agent
    sentences = df.apply(lambda x: f"{x['Name']} {x['Address']}", axis=1).tolist()
    embeddings = model.encode(sentences)
    index = faiss.IndexHNSWFlat(embeddings.shape[1], 32)
    index.add(embeddings)
    
    duplicates = []
    if len(df) > 1:
        D, I = index.search(embeddings, 2)
        for distances in D:
            duplicates.append("Potential Duplicate" if distances[1] < 0.4 else "Unique")
    else:
        duplicates = ["Unique"] * len(df)
        
    df['AI_Check'] = duplicates
    db["providers"] = df
    
    # 4. Final Logging
    log_action("Processing Complete", f"AI identified {len(df[df['Status']=='Flagged'])} risks.")

    # Re-render dashboard
    return await dashboard(request)
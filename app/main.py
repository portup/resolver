import os
import shutil
import uuid
import threading
from typing import Dict
from fastapi import FastAPI, Depends, UploadFile, HTTPException, Header, BackgroundTasks
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from app.worker import process_massdns

app = FastAPI()

# Configuration
AUTH_TOKEN = os.getenv("AUTH_TOKEN", "secure-token-123")
UPLOAD_DIR = "/app/uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

# In-memory job store: { job_id: { status: "queued" | "in_progress" | "done", error: str, files: dict } }
jobs: Dict[str, dict] = {}

class JobStatus(BaseModel):
    id: str
    status: str
    result: dict = None
    error: str = None

async def verify_token(x_auth_token: str = Header(...)):
    if x_auth_token != AUTH_TOKEN:
        raise HTTPException(status_code=401, detail="Invalid Auth Token")

@app.post("/upload", response_model=JobStatus)
async def upload_file(file: UploadFile, background_tasks: BackgroundTasks, token: str = Depends(verify_token)):
    job_id = str(uuid.uuid4())
    filename = f"{job_id}_{file.filename}"
    file_path = os.path.join(UPLOAD_DIR, filename)
    
    # Save uploaded file
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    
    # Initialize job status
    jobs[job_id] = {
        "status": "queued",
        "file_path": file_path,
        "original_filename": file.filename
    }
    
    # Trigger background processing
    background_tasks.add_task(run_worker, job_id, file_path)
    
    return {"id": job_id, "status": "queued"}

@app.get("/status/{job_id}", response_model=JobStatus)
async def get_status(job_id: str, token: str = Depends(verify_token)):
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="Job not found")
    
    job = jobs[job_id]
    response = {
        "id": job_id,
        "status": job["status"],
        "error": job.get("error")
    }
    
    if job["status"] == "done":
        base_url = "/download"
        # Assuming original filename "domains.txt" -> "domains.txt.resolved", "domains.txt.unresolved"
        # But we saved it as "{job_id}_domains.txt"
        # The user wants the download link to return a file with the suffix.
        # We will expose the internal path mapping via the download endpoint.
        resolved_name = f"{job['original_filename']}.resolved"
        unresolved_name = f"{job['original_filename']}.unresolved"
        
        response["result"] = {
            "resolved_url": f"{base_url}/{job_id}/resolved",
            "unresolved_url": f"{base_url}/{job_id}/unresolved"
        }
        
    return response

@app.get("/download/{job_id}/{file_type}")
async def download_file(job_id: str, file_type: str, token: str = Depends(verify_token)):
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="Job not found")
    
    job = jobs[job_id]
    if job["status"] != "done":
        raise HTTPException(status_code=400, detail="Job not completed")

    # Construct paths based on how worker will output them
    # Worker should produce: {input_path}.resolved and {input_path}.unresolved
    base_path = job["file_path"]
    
    if file_type == "resolved":
        path = f"{base_path}.resolved"
        filename = f"{job['original_filename']}.resolved"
    elif file_type == "unresolved":
        path = f"{base_path}.unresolved"
        filename = f"{job['original_filename']}.unresolved"
    else:
        raise HTTPException(status_code=400, detail="Invalid file type")
    
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="Result file not found")
        
    return FileResponse(path, filename=filename)

def run_worker(job_id: str, file_path: str):
    """Bridge to the worker module logic."""
    try:
        jobs[job_id]["status"] = "in_progress"
        process_massdns(file_path)
        jobs[job_id]["status"] = "done"
    except Exception as e:
        jobs[job_id]["status"] = "error"
        jobs[job_id]["error"] = str(e)

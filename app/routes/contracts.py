from fastapi import APIRouter, UploadFile, File, HTTPException, Depends
import os
import uuid
from app.config import ALLOWED_EXTENSIONS, MAX_FILE_SIZE_MB, UPLOAD_DIR
from app.models.models import ContractDB
from app.service.document_parser import extract_text
from sqlmodel import Session, select
from database import get_db

# file upload router


router = APIRouter(
    prefix="/contract",
    tags=["Contract Upload"],
)

@router.post("/upload")
async def upload_contract(
    file: UploadFile = File(...),
    session: Session = Depends(get_db),
):

    """
    Upload a contract file (PDF or TXT) for analysis.
    """
    # Use the original name only to validate the supported file extension.
    filename = file.filename or ""
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Invalid file type. Only PDF and TXT files are allowed.")

    # Read the upload and reject it if it exceeds the configured size limit.
    content = await file.read()
    if len(content) > MAX_FILE_SIZE_MB * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File size exceeds the 10 MB limit.")

    # Save under a generated name so different uploads cannot overwrite each other.
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    unique_filename = f"{uuid.uuid4()}{ext}"
    file_path = os.path.join(UPLOAD_DIR, unique_filename)
    with open(file_path, "wb") as f:
        f.write(content)

    # Extract the document text and its page/word counts for the database record.
    parsed = extract_text(file_path)

    # Prepare a contract row, supporting both detailed parser results and plain text.
    contract = ContractDB(
        filename=unique_filename,
        original_name=filename,
        text_content=parsed["text"] if isinstance(parsed, dict) else parsed,
        page_count=(
            int(parsed["page_count"])
            if isinstance(parsed, dict)
            else len(parsed.splitlines())
        ),
        word_count=(
            int(parsed["word_count"])
            if isinstance(parsed, dict)
            else len(parsed.split())
        ),
    )

    # Persist the new contract, then refresh it to load database-generated fields.
    session.add(contract)
    session.commit()
    session.refresh(contract)

    return contract


@router.get("/contracts")        
async def list_contracts(session: Session = Depends(get_db)):
    """
    Retrieve a list of all uploaded contracts.
    """
    contracts = session.exec(
        select(
            ContractDB.id,
            ContractDB.filename,
            ContractDB.original_name,
            ContractDB.upload_date,
            ContractDB.page_count,
            ContractDB.word_count,
            ContractDB.status,
        )
    ).all()
    return [dict(contract._mapping) for contract in contracts]

@router.get("/{contract_id}")

async def get_contract(contract_id: int, session: Session = Depends(get_db)):
    """
    Retrieve details of a specific contract by ID.
    """
    contract = session.get(ContractDB, contract_id)
    if not contract:
        raise HTTPException(status_code=404, detail="Contract not found")
    return contract
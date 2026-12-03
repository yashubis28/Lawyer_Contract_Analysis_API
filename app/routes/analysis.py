from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.models.models import AnalysisDB, ContractDB
from app.service.gemini_analysis import (
    AnalysisProvidersUnavailableError,
    analyze_contract as run_analysis,
)
from database import get_db

router = APIRouter(
    prefix="/analysis",
    tags=["Contract Analysis"],
)


def serialize_analysis(analysis: AnalysisDB) -> dict[str, object]:
    """Convert a database analysis model into JSON-ready data."""
    return analysis.model_dump(mode="json")


@router.post("/analyse/{contract_id}")
async def analyse_contract(
    contract_id: int,
    session: Session = Depends(get_db),
):
    """Analyze and persist a contract's results."""
    # Load the requested contract and reject missing or empty documents.
    contract = session.get(ContractDB, contract_id)
    if contract is None:
        raise HTTPException(status_code=404, detail="Contract not found.")
    if not contract.text_content:
        raise HTTPException(
            status_code=400,
            detail="Contract has no text content to analyze.",
        )

    # Run the AI providers; report a service error if none can produce a valid result.
    try:
        result = await run_analysis(contract_id, contract.text_content)
    except AnalysisProvidersUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    # Map the validated result to the database model, converting nested models to JSON.
    analysis = AnalysisDB(
        contract_id=contract_id,
        summary=result.summary,
        contract_type=result.contract_type,
        key_clauses=[
            clause.model_dump(mode="json") for clause in result.key_clauses
        ],
        risk_flags=[
            risk.model_dump(mode="json") for risk in result.risk_flags
        ],
        overall_risk_level=result.overall_risk_level.value,
        recommendations=result.recommendations,
    )

    # Save the analysis and refresh it to include database-generated fields.
    session.add(analysis)
    session.commit()
    session.refresh(analysis)

    # Return the saved record in a JSON-friendly response.
    return {"analysis": serialize_analysis(analysis)}


@router.get("/{analysis_id}")
def get_analysis(
    analysis_id: int,
    session: Session = Depends(get_db),
):
    """Return one saved analysis, or 404 when its ID does not exist."""
    analysis = session.get(AnalysisDB, analysis_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail="Analysis not found.")

    return {"analysis": serialize_analysis(analysis)}


@router.get("/")
def list_analyses(session: Session = Depends(get_db)):
    """Return all saved analyses, newest first."""
    # Order by descending ID so the latest saved analyses appear first.
    analyses = session.exec(
        select(AnalysisDB).order_by(AnalysisDB.id.desc())
    ).all()

    # Convert each database model to JSON-ready data for the API response.
    return {
        "analyses": [serialize_analysis(analysis) for analysis in analyses]
    }


@router.get("/contract/{contract_id}")
def get_analyses_for_contract(
    contract_id: int,
    session: Session = Depends(get_db),
):
    """Return all saved analyses for a contract and their count."""
    # Confirm the contract exists before searching for its analyses.
    contract = session.get(ContractDB, contract_id)
    if contract is None:
        raise HTTPException(status_code=404, detail="Contract not found.")

    # Fetch only this contract's analyses, with the newest result first.
    analyses = session.exec(
        select(AnalysisDB)
        .where(AnalysisDB.contract_id == contract_id)
        .order_by(AnalysisDB.id.desc())
    ).all()

    # Include both the serialized results and the number of matches.
    return {
        "analyses": [serialize_analysis(analysis) for analysis in analyses],
        "total": len(analyses),
    }

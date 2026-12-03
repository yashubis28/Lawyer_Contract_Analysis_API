from fastapi import FastAPI
from database import init_db
from app.routes.analysis import router as analysis_router
from app.routes.contracts import router as contracts_router

app = FastAPI(
    title="Lawyer contract api",
    description="Ai-Powered analysis using gemini",
    version="1.0.0"
)

app.include_router(contracts_router)
app.include_router(analysis_router)

@app.on_event("startup")
async def startup_event():
    """Create the database tables when the API starts."""
    init_db()


@app.get("/")
async def root():
    return{
        "app":"Lawyer contract api",
        "version":"1.0.0",
        "endpoint":{
            "POST/contract/upload":"Uploada pdf or txt contract for analysis",
            "GET/contracts/":"Retrieve all the list of uploaded contracts",
            "Get/contracts/{id}":"Retrieve details of a specific contract by ID",
            "POST /analysis/analyse/{contract_id}": "Analyze a contract using AI and return insights",
            "GET /analysis/{analysis_id}": "Retrieve the results of a specific analysis by ID",
            "GET /analysis/contract/{contract_id}": "Retrieve a list of all analyses performed for a specific contract by ID"
        }
    }
import unicodedata
from pydantic import BaseModel, Field
from fastapi import APIRouter

# PLACEHOLDER: this red-flag list must be reviewed and approved by the medical
# committee (spec 2.4, Critical) before any real user sees the chatbot.
RED_FLAG_TERMS = [
    "douleur thoracique", "chest pain",
    "difficulte a respirer", "difficulte respiratoire", "shortness of breath",
    "ne peut pas respirer", "perte de connaissance", "unconscious",
    "saignement abondant", "heavy bleeding",
    "convulsion", "seizure",
    "paralysie", "paralysis",
    "avc", "stroke",
]

DISCLAIMER = "Cet outil fournit une orientation et ne remplace pas un avis ou un diagnostic medical."
EMERGENCY_MESSAGE = (
    "Vos symptomes peuvent etre graves. Appelez immediatement le SAMU "
    "(190 en Tunisie, a verifier) ou rendez-vous aux urgences les plus proches."
)
ORIENTATION_MESSAGE = (
    "Merci pour votre description. Pour un avis adapte, consultez un medecin generaliste "
    "ou un pharmacien. Si vos symptomes s'aggravent, contactez les urgences."
)

def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))

def evaluate(message: str) -> dict:
    text = _normalize(message)
    if any(term in text for term in RED_FLAG_TERMS):
        return {"level": "emergency", "message": EMERGENCY_MESSAGE, "disclaimer": DISCLAIMER}
    return {"level": "orientation", "message": ORIENTATION_MESSAGE, "disclaimer": DISCLAIMER}

router = APIRouter(prefix="/chatbot", tags=["chatbot"])

class TriageIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)

class TriageOut(BaseModel):
    level: str
    message: str
    disclaimer: str

@router.post("/triage", response_model=TriageOut)
def triage(payload: TriageIn):
    # The message is not stored or logged (patient data).
    return evaluate(payload.message)


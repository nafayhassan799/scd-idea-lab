from fastapi import FastAPI

from contracts.challenge import CheckClaim, ClaimReview
from contracts.discovery import DuplicateObjection, ObjectionReview
from services.critic.review import load_rules, review_claim

rules = load_rules()
app = FastAPI(title="Idea Generator Critic")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "alive"}


@app.get("/ready")
def ready() -> dict[str, str]:
    return {"status": "ready", "reviewer_version": rules.version}


@app.post("/check")
def check(body: CheckClaim) -> ClaimReview:
    return review_claim(body, rules)


@app.post("/check/objection")
def check_objection(body: DuplicateObjection) -> ObjectionReview:
    quote = body.evidence.quote.casefold()
    terms = [body.product, body.audience_term, *body.feature_terms]
    supported = len({term.casefold() for term in terms}) == len(terms) and all(
        term.casefold() in quote for term in terms
    )
    return ObjectionReview(
        supported=supported,
        reason=(
            f"The recorded citation shows that {body.product} serves the same audience with both core features."
            if supported
            else "The recorded citation does not substantiate the same audience and core features."
        ),
    )

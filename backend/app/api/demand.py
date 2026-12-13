from fastapi import APIRouter, HTTPException

from app.api.dependencies import DB, CurrentUser
from app.models import Product
from app.services.demand import demand_overview, product_demand

router = APIRouter(prefix="/demand", tags=["market demand"])


@router.get("")
def overview(db: DB, user: CurrentUser):
    """Demand level per product, so the strongest opportunities are visible at a glance."""
    return demand_overview(db)


@router.get("/{product_id}")
def product_report(product_id: str, db: DB, user: CurrentUser):
    """Demand for one product by country, by industry, and by country x industry."""
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(404, "Product not found.")
    return product_demand(db, product)

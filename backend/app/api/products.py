from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.api.dependencies import DB, CurrentUser, Editor
from app.api.schemas import ProductInput
from app.core.database import now
from app.models import Product
from app.services.audit import audit
from app.services.buyers import columns

router = APIRouter(prefix="/products", tags=["products"])


@router.get("")
def list_products(db: DB, user: CurrentUser):
    return [columns(p) for p in db.scalars(select(Product).order_by(Product.name).limit(500))]


@router.post("", status_code=201)
def create_product(payload: ProductInput, db: DB, user: Editor):
    product = Product(**payload.model_dump())
    db.add(product)
    db.flush()
    audit(db, user.id, "product.created", "product", product.id)
    db.commit()
    return columns(product)


@router.patch("/{product_id}")
def update_product(product_id: str, payload: ProductInput, db: DB, user: Editor):
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(404, "Product not found.")
    for key, value in payload.model_dump().items():
        setattr(product, key, value)
    product.updated_at = now()
    audit(db, user.id, "product.updated", "product", product.id)
    db.commit()
    return columns(product)
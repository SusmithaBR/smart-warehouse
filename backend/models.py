"""
OOP entity classes (see Section 8.3 Class Diagram).
Each model validates its own data; services build them from request JSON.
"""
from dataclasses import dataclass, asdict
from typing import Optional

PO_STATUSES = ("PENDING", "COMPLETED", "CANCELLED")
ORDER_STATUSES = ("PLACED", "SHIPPED", "DELIVERED", "CANCELLED")
PAYMENT_METHODS = ("UPI", "Credit Card", "Debit Card", "Net Banking", "Cash")


class ValidationError(Exception):
    status = 400


class NotFoundError(Exception):
    status = 404


class ConflictError(Exception):
    status = 409


def _text(data, key, label=None, required=True):
    val = data.get(key)
    val = "" if val is None else str(val).strip()
    if required and not val:
        raise ValidationError(f"{label or key} is required")
    return val


def _int(data, key, label=None, minimum=None, required=True):
    val = data.get(key)
    if val in (None, ""):
        if required:
            raise ValidationError(f"{label or key} is required")
        return None
    try:
        num = int(val)
    except (TypeError, ValueError):
        raise ValidationError(f"{label or key} must be a whole number")
    if minimum is not None and num < minimum:
        raise ValidationError(f"{label or key} must be at least {minimum}")
    return num


def _float(data, key, label=None, minimum=None):
    try:
        num = float(data.get(key))
    except (TypeError, ValueError):
        raise ValidationError(f"{label or key} must be a number")
    if minimum is not None and num < minimum:
        raise ValidationError(f"{label or key} must be at least {minimum}")
    return round(num, 2)


class Entity:
    def to_dict(self):
        return asdict(self)


@dataclass
class Product(Entity):
    name: str
    sku: str
    price: float
    product_id: Optional[int] = None

    @classmethod
    def from_dict(cls, d):
        return cls(name=_text(d, "name", "Product name"),
                   sku=_text(d, "sku", "SKU").upper(),
                   price=_float(d, "price", "Price", 0))


@dataclass
class Warehouse(Entity):
    name: str
    city: str
    warehouse_id: Optional[int] = None

    @classmethod
    def from_dict(cls, d):
        return cls(name=_text(d, "name", "Warehouse name"), city=_text(d, "city", "City"))


@dataclass
class Supplier(Entity):
    name: str
    contact: str
    supplier_id: Optional[int] = None

    @classmethod
    def from_dict(cls, d):
        return cls(name=_text(d, "name", "Supplier name"), contact=_text(d, "contact", "Contact"))


@dataclass
class Customer(Entity):
    name: str
    contact: str
    customer_id: Optional[int] = None

    @classmethod
    def from_dict(cls, d):
        return cls(name=_text(d, "name", "Customer name"), contact=_text(d, "contact", "Contact"))


@dataclass
class InventoryItem(Entity):
    product_id: int
    warehouse_id: int
    quantity: int
    inventory_id: Optional[int] = None

    @classmethod
    def from_dict(cls, d):
        return cls(product_id=_int(d, "product_id", "Product"),
                   warehouse_id=_int(d, "warehouse_id", "Warehouse"),
                   quantity=_int(d, "quantity", "Quantity", 0))


@dataclass
class PurchaseOrder(Entity):
    supplier_id: int
    warehouse_id: int
    product_id: int
    quantity: int
    order_date: str = ""
    status: str = "PENDING"
    order_id: Optional[int] = None

    @classmethod
    def from_dict(cls, d):
        return cls(supplier_id=_int(d, "supplier_id", "Supplier"),
                   warehouse_id=_int(d, "warehouse_id", "Warehouse"),
                   product_id=_int(d, "product_id", "Product"),
                   quantity=_int(d, "quantity", "Quantity", 1))


@dataclass
class CustomerOrder(Entity):
    """One order line: a product fulfilled from one warehouse."""
    customer_id: Optional[int]
    product_id: int
    warehouse_id: int
    quantity: int
    order_date: str = ""
    status: str = "PLACED"
    order_id: Optional[int] = None


@dataclass
class Payment(Entity):
    order_id: int
    amount: float
    method: str
    payment_date: str = ""
    payment_id: Optional[int] = None

    @classmethod
    def from_dict(cls, d):
        method = _text(d, "method", "Payment method")
        if method not in PAYMENT_METHODS:
            raise ValidationError(f"Payment method must be one of: {', '.join(PAYMENT_METHODS)}")
        return cls(order_id=_int(d, "order_id", "Order"),
                   amount=_float(d, "amount", "Amount", 0.01),
                   method=method)

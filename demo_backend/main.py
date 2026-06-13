from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
import uvicorn

app = FastAPI(title="Order Service", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

orders_db = {}
order_counter = 0


class CreateOrderRequest(BaseModel):
    customerId: str
    amount: float


class ConfirmOrderRequest(BaseModel):
    pass


class CancelOrderRequest(BaseModel):
    reason: str


@app.post("/api/orders")
def create_order(request: CreateOrderRequest):
    global order_counter

    if not request.customerId:
        raise HTTPException(status_code=400, detail="Customer ID cannot be null")

    if request.amount <= 0:
        raise HTTPException(status_code=400, detail="Amount must be positive")

    order_counter += 1
    order_id = f"ORD-{order_counter:06d}"

    order = {
        "orderId": order_id,
        "customerId": request.customerId,
        "amount": request.amount,
        "status": "PENDING",
    }
    orders_db[order_id] = order
    return order


@app.get("/api/orders/{order_id}")
def get_order(order_id: str):
    if order_id not in orders_db:
        raise HTTPException(status_code=404, detail="Order not found")
    return orders_db[order_id]


@app.post("/api/orders/{order_id}/confirm")
def confirm_order(order_id: str):
    if order_id not in orders_db:
        raise HTTPException(status_code=404, detail="Order not found")

    order = orders_db[order_id]

    if order["status"] != "PENDING":
        raise HTTPException(status_code=400, detail=f"Cannot confirm order with status: {order['status']}")

    order["status"] = "CONFIRMED"
    return order


@app.delete("/api/orders/{order_id}")
def cancel_order(order_id: str, reason: Optional[str] = None):
    if order_id not in orders_db:
        raise HTTPException(status_code=404, detail="Order not found")

    order = orders_db[order_id]

    if order["status"] in ("SHIPPED", "DELIVERED"):
        raise HTTPException(status_code=400, detail="Order cannot be cancelled in current status")

    if not reason or not reason.strip():
        raise HTTPException(status_code=400, detail="Cancellation reason is required")

    order["status"] = "CANCELLED"
    order["cancelReason"] = reason
    return order


@app.get("/api/customers/{customer_id}/orders")
def get_customer_orders(customer_id: str):
    result = [o for o in orders_db.values() if o["customerId"] == customer_id]
    return {"orders": result, "total": len(result)}


@app.post("/api/orders/{order_id}/refund")
def refund_order(order_id: str, amount: Optional[float] = None):
    if order_id not in orders_db:
        raise HTTPException(status_code=404, detail="Order not found")

    order = orders_db[order_id]

    if order["status"] != "CONFIRMED":
        raise HTTPException(status_code=400, detail="Only confirmed orders can be refunded")

    refund_amount = amount if amount is not None else order["amount"]

    if refund_amount > order["amount"]:
        raise HTTPException(status_code=400, detail="Refund amount exceeds order amount")

    if refund_amount <= 0:
        raise HTTPException(status_code=400, detail="Refund amount must be positive")

    order["status"] = "REFUNDED"
    order["refundAmount"] = refund_amount
    return order


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=18080)

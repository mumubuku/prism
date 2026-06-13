from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import Optional
from datetime import date, timedelta
import uvicorn

app = FastAPI(title="Leave Service", version="1.0.0")

employees_db = {}
leaves_db = {}
leave_counter = 0
balance_db = {}

EMPLOYEE_ONBOARD = {
    "E001": {"name": "张三", "department": "技术部", "joinDate": "2023-01-15", "annualLeave": 10, "sickLeave": 5},
    "E002": {"name": "李四", "department": "产品部", "joinDate": "2023-06-01", "annualLeave": 7, "sickLeave": 5},
    "E003": {"name": "王五", "department": "技术部", "joinDate": "2024-01-01", "annualLeave": 5, "sickLeave": 3},
}

for eid, info in EMPLOYEE_ONBOARD.items():
    employees_db[eid] = info
    balance_db[eid] = {"annualLeave": info["annualLeave"], "sickLeave": info["sickLeave"]}


class LeaveRequest(BaseModel):
    employeeId: str
    leaveType: str
    startDate: str
    endDate: str
    reason: str


class ApproveRequest(BaseModel):
    approverId: str
    approved: bool
    comment: Optional[str] = None


class CancelRequest(BaseModel):
    reason: str


@app.get("/api/employees/{employee_id}")
def get_employee(employee_id: str):
    if employee_id not in employees_db:
        raise HTTPException(status_code=404, detail="Employee not found")
    emp = employees_db[employee_id]
    bal = balance_db[employee_id]
    return {**emp, "employeeId": employee_id, "balance": bal}


@app.get("/api/employees/{employee_id}/leave-balance")
def get_leave_balance(employee_id: str):
    if employee_id not in employees_db:
        raise HTTPException(status_code=404, detail="Employee not found")
    return {"employeeId": employee_id, "balance": balance_db[employee_id]}


@app.post("/api/leaves")
def create_leave(request: LeaveRequest):
    global leave_counter

    if request.employeeId not in employees_db:
        raise HTTPException(status_code=404, detail="Employee not found")

    valid_types = ["ANNUAL", "SICK", "PERSONAL"]
    if request.leaveType not in valid_types:
        raise HTTPException(status_code=400, detail=f"Invalid leave type: {request.leaveType}")

    if not request.reason or not request.reason.strip():
        raise HTTPException(status_code=400, detail="Reason is required")

    try:
        start = date.fromisoformat(request.startDate)
        end = date.fromisoformat(request.endDate)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format, use YYYY-MM-DD")

    if end < start:
        raise HTTPException(status_code=400, detail="End date must be after start date")

    days = (end - start).days + 1

    bal = balance_db[request.employeeId]

    if request.leaveType == "ANNUAL":
        if days > bal["annualLeave"]:
            raise HTTPException(status_code=400, detail=f"Insufficient annual leave: has {bal['annualLeave']}, requested {days}")
    elif request.leaveType == "SICK":
        if days > bal["sickLeave"]:
            raise HTTPException(status_code=400, detail=f"Insufficient sick leave: has {bal['sickLeave']}, requested {days}")
    elif request.leaveType == "PERSONAL":
        pass

    leave_counter += 1
    leave_id = f"LV-{leave_counter:06d}"

    leave = {
        "leaveId": leave_id,
        "employeeId": request.employeeId,
        "employeeName": employees_db[request.employeeId]["name"],
        "leaveType": request.leaveType,
        "startDate": request.startDate,
        "endDate": request.endDate,
        "days": days,
        "reason": request.reason,
        "status": "PENDING",
        "approverId": None,
        "approveComment": None,
    }
    leaves_db[leave_id] = leave

    if request.leaveType == "ANNUAL":
        bal["annualLeave"] -= days
    elif request.leaveType == "SICK":
        bal["sickLeave"] -= days

    return leave


@app.get("/api/leaves/{leave_id}")
def get_leave(leave_id: str):
    if leave_id not in leaves_db:
        raise HTTPException(status_code=404, detail="Leave not found")
    return leaves_db[leave_id]


@app.post("/api/leaves/{leave_id}/approve")
def approve_leave(leave_id: str, request: ApproveRequest):
    if leave_id not in leaves_db:
        raise HTTPException(status_code=404, detail="Leave not found")

    leave = leaves_db[leave_id]

    if leave["status"] != "PENDING":
        raise HTTPException(status_code=400, detail=f"Cannot approve leave with status: {leave['status']}")

    if not request.approverId:
        raise HTTPException(status_code=400, detail="Approver ID is required")

    if request.approved:
        leave["status"] = "APPROVED"
    else:
        leave["status"] = "REJECTED"
        bal = balance_db[leave["employeeId"]]
        if leave["leaveType"] == "ANNUAL":
            bal["annualLeave"] += leave["days"]
        elif leave["leaveType"] == "SICK":
            bal["sickLeave"] += leave["days"]

    leave["approverId"] = request.approverId
    leave["approveComment"] = request.comment

    return leave


@app.post("/api/leaves/{leave_id}/cancel")
def cancel_leave(leave_id: str, request: CancelRequest):
    if leave_id not in leaves_db:
        raise HTTPException(status_code=404, detail="Leave not found")

    leave = leaves_db[leave_id]

    if leave["status"] not in ("PENDING", "APPROVED"):
        raise HTTPException(status_code=400, detail=f"Cannot cancel leave with status: {leave['status']}")

    if not request.reason or not request.reason.strip():
        raise HTTPException(status_code=400, detail="Cancellation reason is required")

    leave["status"] = "CANCELLED"

    bal = balance_db[leave["employeeId"]]
    if leave["leaveType"] == "ANNUAL":
        bal["annualLeave"] += leave["days"]
    elif leave["leaveType"] == "SICK":
        bal["sickLeave"] += leave["days"]

    return leave


@app.get("/api/employees/{employee_id}/leaves")
def get_employee_leaves(employee_id: str):
    if employee_id not in employees_db:
        raise HTTPException(status_code=404, detail="Employee not found")
    result = [lv for lv in leaves_db.values() if lv["employeeId"] == employee_id]
    return {"leaves": result, "total": len(result)}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=18081)

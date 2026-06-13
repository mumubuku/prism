package com.example.leave.service;

import com.example.leave.model.Leave;
import com.example.leave.model.LeaveStatus;
import com.example.leave.model.LeaveType;
import org.springframework.stereotype.Service;

@Service
public class LeaveService {
    private final Map<String, Leave> leaveStore = new HashMap<>();
    private final Map<String, LeaveBalance> balanceStore = new HashMap<>();
    private long counter = 0;

    public Leave createLeave(String employeeId, String leaveType,
                             String startDate, String endDate, String reason) {
        if (employeeId == null || employeeId.isEmpty()) {
            throw new IllegalArgumentException("Employee ID is required");
        }
        if (!balanceStore.containsKey(employeeId)) {
            throw new IllegalArgumentException("Employee not found: " + employeeId);
        }
        if (leaveType == null || !EnumSet.of(LeaveType.ANNUAL, LeaveType.SICK, LeaveType.PERSONAL)
                .contains(LeaveType.valueOf(leaveType))) {
            throw new IllegalArgumentException("Invalid leave type: " + leaveType);
        }
        if (reason == null || reason.trim().isEmpty()) {
            throw new IllegalArgumentException("Reason is required");
        }

        LocalDate start = LocalDate.parse(startDate);
        LocalDate end = LocalDate.parse(endDate);
        if (end.isBefore(start)) {
            throw new IllegalArgumentException("End date must be after start date");
        }

        long days = ChronoUnit.DAYS.between(start, end) + 1;
        LeaveBalance balance = balanceStore.get(employeeId);

        if (leaveType.equals("ANNUAL") && days > balance.getAnnualLeave()) {
            throw new IllegalArgumentException(
                "Insufficient annual leave: has " + balance.getAnnualLeave() + ", requested " + days);
        }
        if (leaveType.equals("SICK") && days > balance.getSickLeave()) {
            throw new IllegalArgumentException(
                "Insufficient sick leave: has " + balance.getSickLeave() + ", requested " + days);
        }

        String leaveId = "LV-" + String.format("%06d", ++counter);
        Leave leave = new Leave(leaveId, employeeId, leaveType, startDate, endDate, (int) days, reason);
        leave.setStatus(LeaveStatus.PENDING);
        leaveStore.put(leaveId, leave);

        if (leaveType.equals("ANNUAL")) {
            balance.setAnnualLeave(balance.getAnnualLeave() - (int) days);
        } else if (leaveType.equals("SICK")) {
            balance.setSickLeave(balance.getSickLeave() - (int) days);
        }

        return leave;
    }

    public Leave approveLeave(String leaveId, String approverId,
                              boolean approved, String comment) {
        Leave leave = findLeave(leaveId);
        if (leave.getStatus() != LeaveStatus.PENDING) {
            throw new IllegalStateException("Cannot approve leave with status: " + leave.getStatus());
        }
        if (approverId == null || approverId.isEmpty()) {
            throw new IllegalArgumentException("Approver ID is required");
        }

        if (approved) {
            leave.setStatus(LeaveStatus.APPROVED);
        } else {
            leave.setStatus(LeaveStatus.REJECTED);
            LeaveBalance balance = balanceStore.get(leave.getEmployeeId());
            if (leave.getLeaveType().equals("ANNUAL")) {
                balance.setAnnualLeave(balance.getAnnualLeave() + leave.getDays());
            } else if (leave.getLeaveType().equals("SICK")) {
                balance.setSickLeave(balance.getSickLeave() + leave.getDays());
            }
        }
        leave.setApproverId(approverId);
        leave.setApproveComment(comment);
        return leave;
    }

    public Leave cancelLeave(String leaveId, String reason) {
        Leave leave = findLeave(leaveId);
        if (leave.getStatus() != LeaveStatus.PENDING &&
            leave.getStatus() != LeaveStatus.APPROVED) {
            throw new IllegalStateException("Cannot cancel leave with status: " + leave.getStatus());
        }
        if (reason == null || reason.trim().isEmpty()) {
            throw new IllegalArgumentException("Cancellation reason is required");
        }

        leave.setStatus(LeaveStatus.CANCELLED);
        LeaveBalance balance = balanceStore.get(leave.getEmployeeId());
        if (leave.getLeaveType().equals("ANNUAL")) {
            balance.setAnnualLeave(balance.getAnnualLeave() + leave.getDays());
        } else if (leave.getLeaveType().equals("SICK")) {
            balance.setSickLeave(balance.getSickLeave() + leave.getDays());
        }
        return leave;
    }

    public Leave findLeave(String leaveId) {
        Leave leave = leaveStore.get(leaveId);
        if (leave == null) {
            throw new IllegalArgumentException("Leave not found: " + leaveId);
        }
        return leave;
    }
}

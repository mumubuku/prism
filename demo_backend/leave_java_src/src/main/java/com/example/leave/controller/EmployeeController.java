package com.example.leave.controller;

import com.example.leave.model.Employee;
import com.example.leave.model.LeaveBalance;
import com.example.leave.service.LeaveService;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/employees")
public class EmployeeController {

    private final LeaveService leaveService;

    public EmployeeController(LeaveService leaveService) {
        this.leaveService = leaveService;
    }

    @GetMapping("/{employeeId}")
    public Employee getEmployee(@PathVariable String employeeId) {
        return leaveService.findEmployee(employeeId);
    }

    @GetMapping("/{employeeId}/leave-balance")
    public LeaveBalance getLeaveBalance(@PathVariable String employeeId) {
        return leaveService.getLeaveBalance(employeeId);
    }

    @GetMapping("/{employeeId}/leaves")
    public Object getEmployeeLeaves(@PathVariable String employeeId) {
        return leaveService.findLeavesByEmployee(employeeId);
    }
}

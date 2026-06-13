package com.example.leave.controller;

import com.example.leave.model.LeaveRequest;
import com.example.leave.model.Leave;
import com.example.leave.service.LeaveService;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/leaves")
public class LeaveController {

    private final LeaveService leaveService;

    public LeaveController(LeaveService leaveService) {
        this.leaveService = leaveService;
    }

    @PostMapping
    public Leave createLeave(@RequestBody LeaveRequest request) {
        return leaveService.createLeave(
            request.getEmployeeId(),
            request.getLeaveType(),
            request.getStartDate(),
            request.getEndDate(),
            request.getReason()
        );
    }

    @GetMapping("/{leaveId}")
    public Leave getLeave(@PathVariable String leaveId) {
        return leaveService.findLeave(leaveId);
    }

    @PostMapping("/{leaveId}/approve")
    public Leave approveLeave(@PathVariable String leaveId,
                              @RequestBody ApproveRequest request) {
        return leaveService.approveLeave(leaveId, request.getApproverId(),
                                         request.isApproved(), request.getComment());
    }

    @PostMapping("/{leaveId}/cancel")
    public Leave cancelLeave(@PathVariable String leaveId,
                             @RequestBody CancelRequest request) {
        return leaveService.cancelLeave(leaveId, request.getReason());
    }
}

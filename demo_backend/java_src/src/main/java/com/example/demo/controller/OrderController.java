package com.example.demo.controller;

import com.example.demo.model.Order;
import com.example.demo.service.OrderService;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/orders")
public class OrderController {
    private final OrderService orderService;

    public OrderController(OrderService orderService) {
        this.orderService = orderService;
    }

    @PostMapping
    public Order createOrder(@RequestBody CreateOrderRequest request) {
        return orderService.createOrder(request.getCustomerId(), request.getAmount());
    }

    @GetMapping("/{orderId}")
    public Order getOrder(@PathVariable String orderId) {
        return orderService.findOrder(orderId);
    }

    @PostMapping("/{orderId}/confirm")
    public Order confirmOrder(@PathVariable String orderId) {
        return orderService.confirmOrder(orderId);
    }

    @DeleteMapping("/{orderId}")
    public Order cancelOrder(@PathVariable String orderId, @RequestParam String reason) {
        return orderService.cancelOrder(orderId, reason);
    }

    @GetMapping("/customers/{customerId}/orders")
    public OrderList getCustomerOrders(@PathVariable String customerId) {
        return orderService.findOrdersByCustomer(customerId);
    }

    @PostMapping("/{orderId}/refund")
    public Order refundOrder(@PathVariable String orderId,
                             @RequestParam(required = false) Double amount) {
        return orderService.refundOrder(orderId, amount);
    }
}

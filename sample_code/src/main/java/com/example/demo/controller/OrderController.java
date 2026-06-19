package com.example.demo.controller;

import com.example.demo.model.Customer;
import com.example.demo.model.Order;
import com.example.demo.model.Order.OrderStatus;
import com.example.demo.service.OrderService;
import java.math.BigDecimal;
import java.util.List;
import java.util.Map;

public class OrderController {
    private final OrderService orderService;

    public OrderController(OrderService orderService) {
        this.orderService = orderService;
    }

    public Order createOrder(Map<String, Object> request) {
        String customerId = (String) request.get("customerId");
        BigDecimal amount = new BigDecimal(request.get("amount").toString());
        return orderService.createOrder(customerId, amount);
    }

    public Order confirmOrder(String orderId) {
        return orderService.confirmOrder(orderId);
    }

    public Order cancelOrder(String orderId, String reason) {
        return orderService.cancelOrder(orderId, reason);
    }

    public Order refundOrder(String orderId) {
        return orderService.refundOrder(orderId);
    }

    public List<Order> getCustomerOrders(String customerId) {
        return orderService.getCustomerOrders(customerId);
    }

    public Map<String, Object> getOrderSummary(String orderId) {
        Order order = orderService.getCustomerOrders("").stream()
            .filter(o -> o.getOrderId().equals(orderId))
            .findFirst()
            .orElse(null);

        if (order == null) {
            return Map.of("error", "Order not found");
        }

        BigDecimal shipping = orderService.calculateShipping(order);
        return Map.of(
            "orderId", order.getOrderId(),
            "status", order.getStatus().name(),
            "amount", order.getAmount(),
            "shipping", shipping,
            "total", order.getAmount().add(shipping)
        );
    }

    public Customer registerCustomer(Map<String, Object> request) {
        String customerId = (String) request.get("customerId");
        String name = (String) request.get("name");
        String email = (String) request.get("email");

        Customer customer = new Customer(customerId, name, email);
        orderService.registerCustomer(customer);
        return customer;
    }
}

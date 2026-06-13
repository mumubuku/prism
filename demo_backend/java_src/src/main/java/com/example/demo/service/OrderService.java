package com.example.demo.service;

import com.example.demo.model.Order;
import com.example.demo.model.OrderStatus;
import org.springframework.stereotype.Service;

@Service
public class OrderService {
    private final Map<String, Order> orderStore = new HashMap<>();
    private long counter = 0;

    public Order createOrder(String customerId, BigDecimal amount) {
        if (customerId == null || customerId.isEmpty()) {
            throw new IllegalArgumentException("Customer ID cannot be null");
        }
        if (amount.compareTo(BigDecimal.ZERO) <= 0) {
            throw new IllegalArgumentException("Amount must be positive");
        }
        String orderId = "ORD-" + String.format("%06d", ++counter);
        Order order = new Order(orderId, customerId, amount);
        orderStore.put(orderId, order);
        return order;
    }

    public Order confirmOrder(String orderId) {
        Order order = findOrder(orderId);
        if (order.getStatus() != OrderStatus.PENDING) {
            throw new IllegalStateException("Cannot confirm order with status: " + order.getStatus());
        }
        order.setStatus(OrderStatus.CONFIRMED);
        return order;
    }

    public Order cancelOrder(String orderId, String reason) {
        Order order = findOrder(orderId);
        if (order.getStatus() == OrderStatus.SHIPPED || order.getStatus() == OrderStatus.DELIVERED) {
            throw new IllegalStateException("Order cannot be cancelled in current status");
        }
        if (reason == null || reason.trim().isEmpty()) {
            throw new IllegalArgumentException("Cancellation reason is required");
        }
        order.setStatus(OrderStatus.CANCELLED);
        order.setCancelReason(reason);
        return order;
    }

    public Order refundOrder(String orderId, BigDecimal amount) {
        Order order = findOrder(orderId);
        if (order.getStatus() != OrderStatus.CONFIRMED) {
            throw new IllegalStateException("Only confirmed orders can be refunded");
        }
        BigDecimal refundAmount = (amount != null) ? amount : order.getAmount();
        if (refundAmount.compareTo(order.getAmount()) > 0) {
            throw new IllegalArgumentException("Refund amount exceeds order amount");
        }
        if (refundAmount.compareTo(BigDecimal.ZERO) <= 0) {
            throw new IllegalArgumentException("Refund amount must be positive");
        }
        order.setStatus(OrderStatus.REFUNDED);
        order.setRefundAmount(refundAmount);
        return order;
    }

    public Order findOrder(String orderId) {
        Order order = orderStore.get(orderId);
        if (order == null) {
            throw new IllegalArgumentException("Order not found: " + orderId);
        }
        return order;
    }

    public List<Order> findOrdersByCustomer(String customerId) {
        return orderStore.values().stream()
            .filter(o -> o.getCustomerId().equals(customerId))
            .collect(Collectors.toList());
    }
}

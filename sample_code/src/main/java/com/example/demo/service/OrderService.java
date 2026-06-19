package com.example.demo.service;

import com.example.demo.model.Customer;
import com.example.demo.model.Order;
import com.example.demo.model.Order.OrderStatus;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

public class OrderService {
    private final Map<String, Order> orderStore = new HashMap<>();
    private final Map<String, Customer> customerStore = new HashMap<>();
    private static final BigDecimal FREE_SHIPPING_THRESHOLD = new BigDecimal("50.00");
    private static final BigDecimal SHIPPING_FEE = new BigDecimal("9.99");

    public Order createOrder(String customerId, BigDecimal amount) {
        if (customerId == null || customerId.isEmpty()) {
            throw new IllegalArgumentException("Customer ID cannot be null or empty");
        }
        if (amount == null) {
            throw new IllegalArgumentException("Amount cannot be null");
        }
        if (amount.compareTo(BigDecimal.ZERO) <= 0) {
            throw new IllegalArgumentException("Amount must be positive");
        }

        Customer customer = customerStore.get(customerId);
        if (customer == null) {
            throw new IllegalArgumentException("Customer not found: " + customerId);
        }
        if (!customer.isActive()) {
            throw new IllegalStateException("Customer account is inactive");
        }

        BigDecimal discountRate = BigDecimal.valueOf(customer.getDiscountRate());
        BigDecimal discountAmount = amount.multiply(discountRate).setScale(2, RoundingMode.HALF_UP);
        BigDecimal finalAmount = amount.subtract(discountAmount);

        String orderId = "ORD-" + System.currentTimeMillis();
        Order order = new Order(orderId, customerId, finalAmount);
        orderStore.put(orderId, order);

        return order;
    }

    public Order confirmOrder(String orderId) {
        Order order = findOrder(orderId);
        if (order.getStatus() != OrderStatus.PENDING) {
            throw new IllegalStateException(
                "Order cannot be confirmed. Current status: " + order.getStatus()
            );
        }
        order.setStatus(OrderStatus.CONFIRMED);
        return order;
    }

    public Order cancelOrder(String orderId, String reason) {
        Order order = findOrder(orderId);
        if (!order.canBeCancelled()) {
            throw new IllegalStateException(
                "Order cannot be cancelled. Current status: " + order.getStatus()
            );
        }
        if (reason == null || reason.trim().isEmpty()) {
            throw new IllegalArgumentException("Cancellation reason is required");
        }
        order.setStatus(OrderStatus.CANCELLED);
        return order;
    }

    public Order refundOrder(String orderId) {
        Order order = findOrder(orderId);
        if (!order.canBeRefunded()) {
            throw new IllegalStateException(
                "Order cannot be refunded. Current status: " + order.getStatus()
            );
        }

        Customer customer = customerStore.get(order.getCustomerId());
        if (customer != null) {
            customer.addSpending(order.getAmount().negate());
        }

        order.setStatus(OrderStatus.REFUNDED);
        return order;
    }

    public BigDecimal calculateShipping(Order order) {
        if (order == null) {
            throw new IllegalArgumentException("Order cannot be null");
        }
        if (order.getAmount().compareTo(FREE_SHIPPING_THRESHOLD) >= 0) {
            return BigDecimal.ZERO;
        }
        return SHIPPING_FEE;
    }

    public List<Order> getCustomerOrders(String customerId) {
        List<Order> result = new ArrayList<>();
        for (Order order : orderStore.values()) {
            if (order.getCustomerId().equals(customerId)) {
                result.add(order);
            }
        }
        return result;
    }

    public BigDecimal calculateCustomerTotalSpent(String customerId) {
        List<Order> orders = getCustomerOrders(customerId);
        BigDecimal total = BigDecimal.ZERO;
        for (Order order : orders) {
            if (order.getStatus() != OrderStatus.CANCELLED) {
                total = total.add(order.getAmount());
            }
        }
        return total;
    }

    private Order findOrder(String orderId) {
        Order order = orderStore.get(orderId);
        if (order == null) {
            throw new IllegalArgumentException("Order not found: " + orderId);
        }
        return order;
    }

    public void registerCustomer(Customer customer) {
        if (customer == null) {
            throw new IllegalArgumentException("Customer cannot be null");
        }
        customerStore.put(customer.getCustomerId(), customer);
    }

    public Customer getCustomer(String customerId) {
        return customerStore.get(customerId);
    }
}

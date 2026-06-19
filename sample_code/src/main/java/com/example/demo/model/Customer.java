package com.example.demo.model;

import java.math.BigDecimal;

public class Customer {
    private String customerId;
    private String name;
    private String email;
    private CustomerTier tier;
    private BigDecimal totalSpent;
    private boolean active;

    public enum CustomerTier {
        BRONZE,
        SILVER,
        GOLD,
        PLATINUM
    }

    public Customer() {
        this.totalSpent = BigDecimal.ZERO;
        this.active = true;
        this.tier = CustomerTier.BRONZE;
    }

    public Customer(String customerId, String name, String email) {
        this.customerId = customerId;
        this.name = name;
        this.email = email;
        this.totalSpent = BigDecimal.ZERO;
        this.active = true;
        this.tier = CustomerTier.BRONZE;
    }

    public void addSpending(BigDecimal amount) {
        if (amount == null || amount.compareTo(BigDecimal.ZERO) < 0) {
            throw new IllegalArgumentException("Amount must be positive");
        }
        this.totalSpent = this.totalSpent.add(amount);
        updateTier();
    }

    private void updateTier() {
        if (totalSpent.compareTo(new BigDecimal("10000")) >= 0) {
            tier = CustomerTier.PLATINUM;
        } else if (totalSpent.compareTo(new BigDecimal("5000")) >= 0) {
            tier = CustomerTier.GOLD;
        } else if (totalSpent.compareTo(new BigDecimal("1000")) >= 0) {
            tier = CustomerTier.SILVER;
        } else {
            tier = CustomerTier.BRONZE;
        }
    }

    public double getDiscountRate() {
        return switch (tier) {
            case PLATINUM -> 0.15;
            case GOLD -> 0.10;
            case SILVER -> 0.05;
            case BRONZE -> 0.0;
        };
    }

    public String getCustomerId() { return customerId; }
    public void setCustomerId(String customerId) { this.customerId = customerId; }

    public String getName() { return name; }
    public void setName(String name) { this.name = name; }

    public String getEmail() { return email; }
    public void setEmail(String email) { this.email = email; }

    public CustomerTier getTier() { return tier; }
    public void setTier(CustomerTier tier) { this.tier = tier; }

    public BigDecimal getTotalSpent() { return totalSpent; }

    public boolean isActive() { return active; }
    public void setActive(boolean active) { this.active = active; }
}

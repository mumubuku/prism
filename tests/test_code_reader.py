from prism.tools.code_reader import JavaCodeReader
from prism.models.schemas import HttpMethod


CONTROLLER_CODE = '''package com.example.demo.controller;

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
    public Order createOrder(@RequestBody Map<String, Object> request) {
        String customerId = (String) request.get("customerId");
        BigDecimal amount = new BigDecimal(request.get("amount").toString());
        return orderService.createOrder(customerId, amount);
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
}
'''

SERVICE_CODE = '''package com.example.demo.service;

import com.example.demo.model.Order;
import org.springframework.stereotype.Service;

@Service
public class OrderService {
    private final Map<String, Order> orderStore = new HashMap<>();

    public Order createOrder(String customerId, BigDecimal amount) {
        if (customerId == null || customerId.isEmpty()) {
            throw new IllegalArgumentException("Customer ID cannot be null");
        }
        if (amount.compareTo(BigDecimal.ZERO) <= 0) {
            throw new IllegalArgumentException("Amount must be positive");
        }
        String orderId = "ORD-" + System.currentTimeMillis();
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
        if (!order.canBeCancelled()) {
            throw new IllegalStateException("Order cannot be cancelled");
        }
        if (reason == null || reason.trim().isEmpty()) {
            throw new IllegalArgumentException("Cancellation reason is required");
        }
        order.setStatus(OrderStatus.CANCELLED);
        return order;
    }

    public Order findOrder(String orderId) {
        Order order = orderStore.get(orderId);
        if (order == null) {
            throw new IllegalArgumentException("Order not found: " + orderId);
        }
        return order;
    }
}
'''


class TestJavaCodeReader:

    def setup_method(self):
        self.reader = JavaCodeReader()

    def test_read_project_extracts_files(self, tmp_path):
        src = tmp_path / "src" / "main" / "java" / "com" / "example"
        src.mkdir(parents=True)
        (src / "OrderController.java").write_text(CONTROLLER_CODE, encoding="utf-8")

        analysis = self.reader.read_project(tmp_path, ["src/main/java"])
        assert len(analysis.files) == 1
        assert "com.example.demo.controller" in analysis.files[0].package

    def test_read_project_extracts_endpoints(self, tmp_path):
        src = tmp_path / "src" / "main" / "java" / "com" / "example"
        src.mkdir(parents=True)
        (src / "OrderController.java").write_text(CONTROLLER_CODE, encoding="utf-8")

        analysis = self.reader.read_project(tmp_path, ["src/main/java"])
        assert len(analysis.endpoints) >= 1

        paths = [ep.path for ep in analysis.endpoints]
        assert any("/api/orders" in p for p in paths)

    def test_read_project_extracts_service_logic(self, tmp_path):
        src = tmp_path / "src" / "main" / "java" / "com" / "example"
        src.mkdir(parents=True)
        (src / "OrderService.java").write_text(SERVICE_CODE, encoding="utf-8")

        analysis = self.reader.read_project(tmp_path, ["src/main/java"])
        assert len(analysis.service_logic_map) > 0

    def test_endpoint_method_extraction(self, tmp_path):
        src = tmp_path / "src" / "main" / "java" / "com" / "example"
        src.mkdir(parents=True)
        (src / "OrderController.java").write_text(CONTROLLER_CODE, encoding="utf-8")

        analysis = self.reader.read_project(tmp_path, ["src/main/java"])
        methods = [ep.method for ep in analysis.endpoints]
        assert HttpMethod.POST in methods

    def test_business_rules_extraction(self, tmp_path):
        src = tmp_path / "src" / "main" / "java" / "com" / "example"
        src.mkdir(parents=True)
        (src / "OrderController.java").write_text(CONTROLLER_CODE, encoding="utf-8")
        (src / "OrderService.java").write_text(SERVICE_CODE, encoding="utf-8")

        analysis = self.reader.read_project(tmp_path, ["src/main/java"])
        has_rules = any(len(ep.business_rules) > 0 for ep in analysis.endpoints)
        has_service_logic = len(analysis.service_logic_map) > 0
        assert has_rules or has_service_logic

    def test_empty_project(self, tmp_path):
        analysis = self.reader.read_project(tmp_path, ["src/main/java"])
        assert len(analysis.files) == 0
        assert len(analysis.endpoints) == 0

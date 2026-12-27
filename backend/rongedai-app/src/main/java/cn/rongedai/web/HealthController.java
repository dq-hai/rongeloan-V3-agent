package cn.rongedai.web;

import io.swagger.v3.oas.annotations.Operation;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/v3")
public class HealthController {
    private final org.springframework.beans.factory.ObjectProvider<BusinessStore> stores;
    HealthController(org.springframework.beans.factory.ObjectProvider<BusinessStore> stores){this.stores=stores;}
    public record Health(String status, String mode, boolean requiresAuth, boolean businessReady) {}

    @GetMapping("/health")
    @Operation(summary = "连接探测，业务能力需另行确认")
    public Health health() {
        return new Health("ok", "server", true, stores.getIfAvailable()!=null && stores.getObject().db.queryForObject("SELECT 1",Integer.class)==1);
    }
}

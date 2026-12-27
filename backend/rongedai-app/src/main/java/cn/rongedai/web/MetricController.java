package cn.rongedai.web;

import io.micrometer.prometheusmetrics.PrometheusMeterRegistry;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;

@RestController
@org.springframework.context.annotation.Profile("db | prod")
public class MetricController {
    private final PrometheusMeterRegistry registry;
    private final String key;
    MetricController(PrometheusMeterRegistry registry,@Value("${RONG_METRICS_KEY:}") String key){
        this.registry=registry;
        this.key=key;
    }
    @GetMapping(value="/internal/metrics",produces="text/plain;version=0.0.4;charset=utf-8")
    public ResponseEntity<String> metrics(@RequestHeader(value="X-Metrics-Key",defaultValue="") String supplied){
        if(key.length()<32 || !MessageDigest.isEqual(key.getBytes(StandardCharsets.UTF_8),supplied.getBytes(StandardCharsets.UTF_8)))
            return ResponseEntity.status(403).build();
        return ResponseEntity.ok(registry.scrape());
    }
}

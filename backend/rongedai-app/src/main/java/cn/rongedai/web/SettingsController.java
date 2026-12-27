package cn.rongedai.web;

import cn.rongedai.common.*;
import cn.rongedai.security.DataScope;
import com.fasterxml.jackson.databind.*;
import jakarta.validation.Valid;
import jakarta.validation.constraints.*;
import java.math.BigDecimal;
import java.time.*;
import java.util.*;
import org.springframework.context.annotation.Profile;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import static cn.rongedai.web.BusinessStore.*;

@RestController
@Profile("db | prod")
@RequestMapping("/api/v3/settings")
@Transactional
public class SettingsController {
    private final BusinessStore store;
    SettingsController(BusinessStore s){store=s;}
    public record Settings(boolean approvalEnabled,@Min(1) @Max(100) int defaultPageSize,
        @DecimalMin("0") @DecimalMax("1") BigDecimal riskWarningThreshold,
        @Size(max=500) String announcement, @Positive long version) {}
    @GetMapping
    public Object get(){
        var row=store.one("SELECT version,CAST(payload AS CHAR) AS payload FROM sys_setting WHERE setting_key='workspace'");
        var payload=(com.fasterxml.jackson.databind.node.ObjectNode)store.read(row.get("payload").toString());
        return payload.put("version",((Number)row.get("version")).longValue());
    }
    @PutMapping
    @PreAuthorize("hasAuthority('settings.write')")
    public Object save(@Valid @RequestBody Settings s) {
        return store.write("settings.save",s,()->{
            unchanged(store.db.update("UPDATE sys_setting SET payload=?,version=version+1 WHERE setting_key='workspace' AND version=?",store.json(s),s.version)==1);
            return Map.of("id","workspace","version",s.version+1);
        });
    }
}

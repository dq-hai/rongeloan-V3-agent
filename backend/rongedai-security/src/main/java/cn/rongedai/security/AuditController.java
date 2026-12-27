package cn.rongedai.security;

import org.springframework.context.annotation.Profile;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.*;

@RestController
@Profile(SecurityConfig.DB)
@RequestMapping("/api/v3/audit")
@PreAuthorize("hasAuthority('audit.read')")
public class AuditController {
    private final JdbcTemplate db;
    public AuditController(JdbcTemplate db) {this.db=db;}

    @GetMapping
    public Object logs(@RequestParam(defaultValue="") String requestId, @RequestParam(defaultValue="0") int offset) {
        Accounts.require(offset>=0);
        return db.queryForList("""
            SELECT id,actor_id,request_id,action,target_id,result,created_at
            FROM audit_log WHERE (?='' OR request_id=?) ORDER BY id DESC LIMIT 100 OFFSET ?
            """,requestId,requestId,offset);
    }
}

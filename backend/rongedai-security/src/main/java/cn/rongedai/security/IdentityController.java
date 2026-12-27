package cn.rongedai.security;

import jakarta.validation.Valid;
import jakarta.validation.constraints.*;
import java.util.*;
import org.springframework.context.annotation.Profile;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import static cn.rongedai.security.Accounts.*;

@RestController
@Profile(SecurityConfig.DB)
@RequestMapping("/api/v3/identity")
@Transactional
public class IdentityController {
    private final Accounts accounts;
    private final JdbcTemplate db;
    private final SessionService sessions;
    private final String dummy;
    private final org.springframework.security.crypto.password.PasswordEncoder encoder;

    IdentityController(Accounts accounts,JdbcTemplate db,SessionService sessions, org.springframework.security.crypto.password.PasswordEncoder encoder) {
        this.encoder=encoder;
        this.accounts=accounts;this.db=db;this.sessions=sessions;
        dummy=encoder.encode(SessionService.random());
    }
    public record Registration(@NotBlank @Size(min=2,max=64) String name,@NotBlank String password) {}
    public record Login(@NotNull @Pattern(regexp="[0-9]{6}") String username,String userName,
                        @NotBlank @Size(max=72) String password) {}
    public record Change(String username,@NotBlank String oldPassword,@NotBlank String newPassword) {}
    public record Reset(@NotBlank String token,@NotBlank String newPassword) {}
    public record Refresh(@NotBlank String refreshToken) {}

    @PostMapping("/auth/register")
    public Object register(@Valid @RequestBody Registration r) {
        return Map.of("username",accounts.register(r.name.strip(),r.password),"status","PENDING");
    }
    @PostMapping("/admin/login")
    @Transactional(noRollbackFor=cn.rongedai.common.BusinessException.class)
    public Object login(@Valid @RequestBody Login body){
        var rows=db.queryForList("""
            SELECT id,password_hash,status,(locked_until>UTC_TIMESTAMP(3)) AS blocked
            FROM staff WHERE username=? FOR UPDATE
            """,body.username);
        var row=rows.isEmpty()?Map.<String,Object>of():rows.getFirst();
        Long uid=(Long)row.get("id");
        boolean matches=encoder.matches(body.password,(String)row.getOrDefault("password_hash",dummy));
        boolean locked="1".equals(String.valueOf(row.get("blocked")));
        if (uid==null || !matches || locked || !"ACTIVE".equals(row.get("status"))) {
            if(uid!=null && !locked && !matches) db.update("""
                UPDATE staff SET locked_until=IF(failed_attempts>=4,UTC_TIMESTAMP(3)+INTERVAL 15 MINUTE,NULL),
                failed_attempts=MOD(failed_attempts+1,5) WHERE id=?
                """,uid);
            accounts.audit(uid,"login",null,"DENIED");
            throw invalid();
        }
        db.update("UPDATE staff SET failed_attempts=0,locked_until=NULL WHERE id=?",uid);
        accounts.audit(uid,"login",null,"OK");
        return sessions.issue(uid);
    }

    @PostMapping("/refresh")
    public Object refresh(@Valid @RequestBody Refresh body) {
        String hash=SessionService.hash(body.refreshToken);
        var ids=db.queryForList("""
            SELECT u.id FROM login_session s JOIN staff u ON u.id=s.staff_id WHERE s.refresh_hash=?
            AND u.status='ACTIVE' AND s.revoked_at IS NULL AND s.expires_at>UTC_TIMESTAMP(3) FOR UPDATE
            """,Long.class,hash);
        if(ids.isEmpty()) throw invalid();
        db.update("UPDATE login_session SET revoked_at=UTC_TIMESTAMP(3) WHERE refresh_hash=?",hash);
        return sessions.issue(ids.getFirst());
    }
    @PostMapping("/logout")
    public Object logout(@AuthenticationPrincipal Jwt user) {
        db.update("UPDATE login_session SET revoked_at=UTC_TIMESTAMP(3) WHERE id=?",user.getClaimAsString("sid"));
        accounts.audit(Long.valueOf(user.getSubject()),"logout",null,"OK");
        return Map.of("success",true);
    }
    @PostMapping("/auth/change-password")
    public Object change(@AuthenticationPrincipal Jwt user,@Valid @RequestBody Change body) {
        long uid=Long.parseLong(user.getSubject());
        String hash=db.queryForObject("SELECT password_hash FROM staff WHERE id=? FOR UPDATE",String.class,uid);
        if(!encoder.matches(body.oldPassword,hash))throw invalid();
        accounts.change(uid,body.newPassword);
        sessions.revokeAll(uid);
        accounts.audit(uid,"password.change",uid,"OK");
        return Map.of("success",true);
    }
    @PostMapping("/auth/reset-password")
    public Object reset(@Valid @RequestBody Reset body) {
        var ids=db.queryForList("SELECT staff_id FROM password_reset WHERE token_hash=? AND expires_at>UTC_TIMESTAMP(3) FOR UPDATE",
            Long.class,SessionService.hash(body.token));
        if(ids.isEmpty())throw invalid();
        long uid=ids.getFirst();
        accounts.change(uid,body.newPassword);
        sessions.revokeAll(uid);
        accounts.audit(uid,"password.reset",uid,"OK");
        return Map.of("success",true);
    }
    @GetMapping("/logs")
    public Object logs(@AuthenticationPrincipal Jwt user){
        return db.queryForList("SELECT action AS kind,created_at AS time,result FROM audit_log WHERE actor_id=? ORDER BY id DESC LIMIT 50",
            Long.parseLong(user.getSubject()));
    }
    @GetMapping("/me")
    public Object me(@AuthenticationPrincipal Jwt user){
        return db.queryForMap("SELECT id,username AS userName,display_name AS name,department_id AS departmentId FROM staff WHERE id=?",
            Long.parseLong(user.getSubject()));
    }
}

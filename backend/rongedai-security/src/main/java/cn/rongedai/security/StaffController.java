package cn.rongedai.security;

import jakarta.validation.Valid;
import jakarta.validation.constraints.*;
import java.util.*;
import org.springframework.context.annotation.Profile;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import static cn.rongedai.security.Accounts.require;

@RestController
@Profile(SecurityConfig.DB)
@RequestMapping("/api/v3/staff")
@PreAuthorize("hasAuthority('staff.manage')")
@Transactional
public class StaffController {
    private final Accounts accounts;
    private final JdbcTemplate db;
    private final SessionService sessions;
    StaffController(Accounts accounts,JdbcTemplate db,SessionService sessions) {
        this.accounts=accounts;this.db=db;this.sessions=sessions;
    }
    public record Assignment(@NotNull @Pattern(regexp="ACTIVE|FROZEN") String status,
                             @Positive long departmentId,@NotBlank String role) {}
    public record Department(@NotBlank @Size(max=80) String name) {}
    @GetMapping
    public Object list(@RequestParam(defaultValue="0") int offset) {
        require(offset>=0);
        return db.queryForList("""
            SELECT s.id,s.username,s.display_name AS name,s.status,s.department_id AS departmentId,r.role_code AS roleCode
            FROM staff s LEFT JOIN staff_role r ON s.id=r.staff_id ORDER BY s.id DESC LIMIT 100 OFFSET ?
            """,offset);
    }
    @GetMapping("/options")
    public Object options(){
        return Map.of("departments",db.queryForList("SELECT id,name FROM department"),
            "roles",db.queryForList("SELECT * FROM app_role"),
            "permissions",db.queryForList("SELECT * FROM role_permission"));
    }
    @PostMapping("/departments")
    public Object department(@AuthenticationPrincipal Jwt user,@Valid @RequestBody Department body){
        db.update("INSERT INTO department(name) VALUES(?)",body.name.strip());
        accounts.audit(Long.valueOf(user.getSubject()),"department.create",null,"OK");
        return Map.of("success",true);
    }
    private void checkTarget(long actor,long uid) {
        require(actor!=uid && !db.queryForList("SELECT id FROM staff WHERE id=? FOR UPDATE",uid).isEmpty());
    }
    @PutMapping("/{id}")
    public Object assign(@AuthenticationPrincipal Jwt user,@PathVariable long id,@Valid @RequestBody Assignment body) {
        long actor=Long.parseLong(user.getSubject());
        checkTarget(actor,id);
        require(db.queryForObject("SELECT COUNT(*) FROM department WHERE id=?",Integer.class,body.departmentId)>0);
        require(db.queryForObject("SELECT COUNT(*) FROM app_role WHERE code=?",Integer.class,body.role)>0);
        db.update("UPDATE staff SET status=?,department_id=? WHERE id=?",body.status,body.departmentId,id);
        db.update("DELETE FROM staff_role WHERE staff_id=?",id);
        db.update("INSERT INTO staff_role VALUES(?,?)",id,body.role);
        sessions.revokeAll(id);
        accounts.audit(actor,"staff.assign",id,body.status);
        return Map.of("success",true);
    }
    @PostMapping("/{id}/revoke")
    public Object revoke(@AuthenticationPrincipal Jwt user,@PathVariable long id) {
        long actor=Long.parseLong(user.getSubject());
        checkTarget(actor,id);
        sessions.revokeAll(id);
        accounts.audit(actor,"staff.revoke",id,"OK");
        return Map.of("success",true);
    }
    @PostMapping("/{id}/reset-token")
    public Object reset(@AuthenticationPrincipal Jwt user,@PathVariable long id) {
        long actor=Long.parseLong(user.getSubject());
        checkTarget(actor,id);
        String token=SessionService.random();
        db.update("""
            INSERT INTO password_reset VALUES(?,?,UTC_TIMESTAMP(3)+INTERVAL 15 MINUTE) AS new
            ON DUPLICATE KEY UPDATE token_hash=new.token_hash,expires_at=new.expires_at
            """,id,SessionService.hash(token));
        accounts.audit(actor,"staff.issueReset",id,"OK");
        return Map.of("token",token);
    }
}

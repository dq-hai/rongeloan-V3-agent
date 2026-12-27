package cn.rongedai.security;

import java.util.*;
import org.springframework.context.annotation.Profile;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.stereotype.Service;

@Profile(SecurityConfig.DB)
@Service
public class DataScope {
    private final JdbcTemplate db;
    public DataScope(JdbcTemplate db) {this.db=db;}

    public void requireCustomer(long actor,long customer,String permission) {
        if(db.queryForObject("""
            SELECT COUNT(*) FROM staff s JOIN staff_role sr ON sr.staff_id=s.id
            JOIN app_role r ON r.code=sr.role_code
            JOIN role_permission p ON p.role_code=r.code
            JOIN customer c ON c.id=?
            WHERE s.id=? AND s.status='ACTIVE' AND p.permission_code=?
            AND (r.data_scope='ALL' OR (r.data_scope='DEPARTMENT' AND c.department_id=s.department_id)
                 OR (r.data_scope='SELF' AND c.owner_id=s.id AND c.department_id=s.department_id))
            """,Integer.class,customer,actor,permission)==0) throw new AccessDeniedException("Out of scope");
    }

    public void requireIndependentReviewer(long actor,String cid) {
        if(db.queryForObject("""
            SELECT COUNT(*) FROM loan_case c WHERE c.id=? AND c.creator_id<>?
            AND NOT EXISTS (SELECT 1 FROM approval_event e WHERE e.case_id=c.id AND e.actor_id=? AND e.to_state='REVIEW')
            """,Integer.class,cid,actor,actor)==0) throw new AccessDeniedException("Conflicting roles");
    }
}

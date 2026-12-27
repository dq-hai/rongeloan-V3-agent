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
@RequestMapping("/api/v3/collections")
@Transactional
public class CollectionController {
    final BusinessStore s;
    CollectionController(BusinessStore s){this.s=s;}

    @GetMapping
    @PreAuthorize("hasAnyAuthority('collection.write','collection.assign')")
    public Object reminders(@RequestParam(defaultValue="1") int page){
        valid(page>=1 && page<=100000,"页码无效");
        LocalDate today=LocalDate.now(ZoneId.of("Asia/Shanghai"));
        return s.db.queryForList("""
            SELECT c.id,c.customer_id,d.due,d.overdue_amount,GREATEST(0,DATEDIFF(?,d.due)) AS late,
                t.assignee,t.next_contact,t.promised_on,t.version
            FROM loan_case c JOIN customer u ON u.id=c.customer_id JOIN staff a ON a.department_id=u.department_id
            LEFT JOIN collection_task t ON t.case_id=c.id
            JOIN (SELECT case_id,MIN(due_date) AS due,
                SUM(IF(due_date<?,principal+interest-paid_principal-paid_interest,0)) AS overdue_amount
                FROM installment WHERE principal+interest>paid_principal+paid_interest GROUP BY case_id) d ON d.case_id=c.id
            WHERE a.id=? AND c.state='ACTIVE' AND (d.due<=? OR t.next_contact<=? OR t.promised_on<=?)
            ORDER BY d.due,c.id LIMIT 50 OFFSET ?
            """,today,today,actor(),today.plusDays(7),today,today,(page-1)*50);
    }
    public record Follow(@Positive Long assignee,@NotBlank @Size(max=500) String note,
                         @NotNull LocalDate nextContact,LocalDate promisedOn,@PositiveOrZero long version){}
    @PostMapping("/{id}")
    @PreAuthorize("hasAnyAuthority('collection.write','collection.assign')")
    public Object follow(@PathVariable String id,@Valid @RequestBody Follow f) {
        var customer=((Number)s.one("SELECT customer_id FROM loan_case WHERE id=?",id).get("customer_id")).longValue();
        boolean assign=f.assignee!=null;
        s.scope.requireCustomer(actor(),customer,assign?"collection.assign":"collection.write");
        long owner=assign?f.assignee:actor();
        s.scope.requireCustomer(owner,customer,"collection.write");
        return s.write(assign?"collection.assign":"collection.note",List.of(id,f),()->persist(s,id,f,owner,assign));
    }
    static Map<String,Object> persist(BusinessStore s,String id,Follow f,long owner,boolean assign) {
            unchanged("ACTIVE".equals(s.one("SELECT state FROM loan_case WHERE id=? FOR UPDATE",id).get("state")));
            if(f.version==0)s.db.update("INSERT INTO collection_task(case_id,assignee,next_contact,promised_on) VALUES(?,?,?,?)",
                id,owner,f.nextContact,f.promisedOn);
            else {
                if(!assign) allowed((Long)s.one("SELECT assignee FROM collection_task WHERE case_id=? FOR UPDATE",id).get("assignee")==actor());
                unchanged(s.db.update("""
                    UPDATE collection_task SET assignee=?,next_contact=?,promised_on=?,version=version+1 WHERE case_id=? AND version=?
                    """,owner,f.nextContact,f.promisedOn,id,f.version)==1);
            }
            s.db.update("INSERT INTO collection_note(case_id,actor_id,note,next_contact,promised_on) VALUES(?,?,?,?,?)",
                id,actor(),f.note,f.nextContact,f.promisedOn);
            return Map.of("id",id,"version",f.version+1,"assignee",owner);
    }
    @GetMapping("/{id}")
    @PreAuthorize("hasAnyAuthority('collection.write','collection.assign')")
    public Object notes(@PathVariable String id){
        var customer=((Number)s.one("SELECT customer_id FROM loan_case WHERE id=?",id).get("customer_id")).longValue();
        s.scope.requireCustomer(actor(),customer,"case.read");
        return s.db.queryForList("SELECT * FROM collection_note WHERE case_id=? ORDER BY id DESC",id);
    }
}
